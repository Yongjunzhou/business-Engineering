#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从冻结步骤执行清单开工：核指南指纹、发首张卡、立批次状态。

用法：
    python 11-批次开工.py --guide <指南路径> --profile <档型> \
        --batch <批次> --task-root <任务根> --output <首步产出> \
        [--step <步号>] [--input "文件:行段"] [--manifest <步骤执行清单>] [--force]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, Ledger, active_states, atomic_write_text, claim_document,
    clause_anchor, concrete_outputs, document_conflict, ensure_utf8,
    first_unpassed, is_under, load_profile, manifest_path_for, owner_session,
    parse_tables, process_doc_path, read_json_file, read_progress, read_text,
    release_documents, session_id, set_progress, sha8, step_table_anchor, archived_step_table_anchor,
    stop_event, execution_discipline_hash,
)
from 工作项状态 import issue_segment, new_work_item  # noqa: E402
from 段授权模型 import (  # noqa: E402
    GRADE_STOP_LEVELS, grade_stop_set, map_stop_rows, read_grade,
    read_stop_list, segment_end, stop_list_gaps, write_stop_list,
)
from 来源锁 import source_problems  # noqa: E402


def open_red_cards(task_root: Path) -> bool:
    p = task_root / "红牌台账.jsonl"
    if not p.is_file():
        return False
    issued, closed = set(), set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued.add(rec.get("card_id"))
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return bool(issued - closed)


BUDGET_ITEMS = ("可用时间", "可验证步数", "质量上限")


def entry_file(task_root: Path) -> Path | None:
    for cand in (task_root / "10-入口" / "00-入口文件.md",
                 task_root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def read_budget(task_root: Path) -> tuple[str, str]:
    """读入口页表A-1 的预算与范围栏；缺栏或未填实际值即不开工（5.7、表A-1）。"""
    p = entry_file(task_root)
    if not p:
        return "", "缺入口文件，读不到表A-1 的预算与范围栏；补入口文件再开工"
    text = read_text(p)
    value = ""
    for t in parse_tables(text):
        for _, row in t["rows"]:
            if row and row[0].strip().startswith(("预算与范围", "预算和范围")):
                value = row[1].strip() if len(row) > 1 else ""
                break
        if value:
            break
    if not value:
        m = re.search(r"预算与范围[：:]\s*([^\n]+)", text)
        value = m.group(1).strip() if m else ""
    if not value:
        return "", "表A-1 缺「预算与范围」栏；按 5.7 补可用时间、可验证步数、质量上限再开工"
    parsed = {}
    for k in BUDGET_ITEMS:
        m = re.search(rf"{k}\s*[：:、,，\s]\s*([^；;、]+)", value)
        v = m.group(1).strip() if m else ""
        if any(x in v for x in BUDGET_ITEMS):
            v = ""                      # 下一项的名字被当成了这一项的值
        parsed[k] = v
    blank = [k for k, v in parsed.items() if not v]
    if blank:
        return "", f"预算与范围缺 {'、'.join(blank)} 的实际内容；三项写全再开工"
    placeholders = ("按 5.7", "按5.7", "缺这一栏", "待填", "填写", "见 5.7", "见5.7")
    if any(w in value for w in placeholders):
        return "", f"预算与范围仍是模板或占位文字：{value}；填实际值再开工"
    if not re.search(r"[0-9一二三四五六七八九十百千万两]", value):
        return "", f"预算与范围只有栏目名、没有实际值：{value}；填实际值再开工"
    return value, ""


def last_registered(task_root: Path, doc: Path) -> str:
    p = task_root / "文档登记.jsonl"
    if not p.is_file():
        return ""
    last = ""
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        try:
            same = Path(str(rec.get("document"))).resolve() == Path(str(doc)).resolve()
        except Exception:
            same = str(rec.get("document")) == str(doc)
        if same:
            last = str(rec.get("version") or "")
    return last



def stale_steps(manifest: dict, guide: Path) -> dict[str, str]:
    """逐步核条款锚；返回 步号 → 条款号。缺锚的步不列，按旧法办。"""
    out: dict[str, str] = {}
    for s in manifest.get("steps") or []:
        crit = s.get("criteria") or {}
        anchor = str(crit.get("anchor") or "").strip()
        if not anchor:
            continue
        cids = re.findall(r"\d+(?:\.\d+)+", str(crit.get("clause") or ""))
        if not cids:
            continue
        src = str(s.get("source") or (manifest.get("guide") or {}).get("path") or "")
        p = Path(src)
        p = p if p.is_absolute() else ROOT / p
        if not p.is_file():
            p = guide
        if clause_anchor(read_text(p), cids[0]) != anchor:
            out[str(s.get("id"))] = cids[0]
    return out

def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--step", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--manifest", default="")
    ap.add_argument("--agent", default="主笔")
    ap.add_argument("--mode", default="编制型", choices=["编制型", "编辑型", "审阅型"],
                    help="工作项模式；编制型建任务根，编辑型与审阅型不建")
    ap.add_argument("--action", default="",
                    help="路由卡动作；覆盖清单里的动作，用于清单动作非单一动词短语时")
    ap.add_argument("--primary-action", default="",
                    help="本步主动作；须为单一动作，齐查按它判原子性")
    ap.add_argument("--judgment-class", default="",
                    choices=["", "机械件", "判断件", "决策件"],
                    help="本步产出按 3.7 判类")
    ap.add_argument("--steps", default="",
                    help="返工范围，如 5.1-5.5；一次签字放开连续几步，每步仍各自收工")
    ap.add_argument("--confirmer", default="确认人")
    ap.add_argument("--open-nonce", default="",
                    help="开工确认的登记号；签发首段时写入 prev_sign_nonce")
    ap.add_argument("--reason", default="", help="跳步理由；与确认人一起才放行")
    ap.add_argument("--semantic-review", action="store_true",
                    help="本批要求语义审查回执；收工与门禁都核")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--takeover", action="store_true",
                    help="接管另一会话占用的任务根或文档；须 --confirmer 与 --reason")
    ap.add_argument("--legacy20", action="store_true",
                    help="显式 legacy 开关：只为旧批收口、维护或回归新开 2.0 批次")
    args = ap.parse_args()

    if args.mode in ("编辑型", "审阅型"):
        task_root = Path(args.task_root).resolve()
        if open_red_cards(task_root):
            print("有未闭合红牌；不开工")
            return 2
        sid = session_id()
        work_item_id = f"{args.batch}-{args.mode}"
        new_work_item(task_root, work_item_id, args.output, args.mode, args.batch, sid)
        state = {
            "active": True,
            "owner": {"session_id": sid, "pid": os.getpid(),
                      "started_at": datetime.now().strftime("%Y-%m-%d %H:%M")},
            "batch": args.batch,
            "work_item": work_item_id,
            "focus": work_item_id,
            "mode": args.mode,
            "task_root": str(task_root),
            "current_step": "",
            "step_dir": "",
            "allowed_outputs": [],
            "stop_attempts": 0,
            "passed": False,
            "model_version": "2.0",
            "exec_hash": execution_discipline_hash("2.0"),
        }
        atomic_write_text(task_root / "批次状态.json",
                          json.dumps(state, ensure_ascii=False, indent=2))
        print(f"已轻量开工：{args.batch}；工作项 {work_item_id}（{args.mode}）；不建步骤卡")
        return 0

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    try:
        profile = load_profile(args.profile)
    except ValueError as exc:
        print(f"档型不合规：{exc}")
        return 2
    if profile.get("pilot"):
        if not str(profile.get("pilot_reason") or "").strip():
            print("pilot 档型必须写 pilot_reason：说明为什么跳过事件对齐、何时退出 pilot")
            return 2
        until = str(profile.get("pilot_until") or "").strip()
        try:
            expired = date.today() > date.fromisoformat(until)
        except ValueError:
            expired = True
        if expired:
            print(f"pilot 已过期或未写 pilot_until：{until or '空'}；请退出 pilot 或续期")
            return 2
    if args.manifest:
        raw_manifest = Path(args.manifest)
        if not raw_manifest.is_absolute():
            cand_cwd = (Path.cwd() / raw_manifest)
            cand_root = ROOT / raw_manifest
            raw_manifest = cand_cwd if cand_cwd.is_file() else cand_root
        manifest_path = raw_manifest.resolve()
    else:
        local = Path(args.task_root).resolve() / "清单" / "执行清单.json"
        manifest_path = (local if local.is_file()
                         else manifest_path_for(guide, TOOL_DIR, profile.get("mode", "base")))
    if not manifest_path.is_file():
        print(f"步骤执行清单不存在：{manifest_path}；"
              f"主笔跑 13 两次与 28，确认人签 02 与 03；11 只核不编")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not str(manifest.get("confirmed_by") or "").strip():
        print("步骤执行清单未签：先由确认人跑 13/28 的 --confirm；11 不认未签清单")
        return 1
    import legacy20  # noqa: E402
    if not legacy20.allows_new_batch(str(manifest.get("model_version") or "2.0"), args.legacy20):
        print("模型 2.0 已冻结：不再新开批次；旧批只收口，维护或回归须显式加 --legacy20")
        return 2

    mguide = manifest.get("guide") or {}
    section_anchor = str(mguide.get("section_anchor") or "").strip()
    if section_anchor:
        if (step_table_anchor(read_text(guide)) or archived_step_table_anchor()) != section_anchor:
            print("步骤表锚与步骤执行清单不符；"
                  "重跑 13 两次与 28，确认人重签；11 只核不编")
            return 1
    elif mguide.get("fp") != sha8(guide):
        print("指南指纹与步骤执行清单不符；"
              "主笔重跑 13 两次与 28，确认人重签；11 只核不编")
        return 1
    if manifest.get("profile") != profile.get("name", args.profile):
        print(f"步骤执行清单档型 {manifest.get('profile')} 与 {args.profile} 不符")
        return 1
    if (manifest.get("mode") and manifest.get("mode") != "extend"
            and manifest.get("mode") != profile.get("mode", "base")):
        print("档型 mode 与清单 mode 不符；"
              "主笔重跑 13 两次与 28，确认人重签；11 只核不编")
        return 1

    binding = manifest.get("binding") or {}
    for key in ("base", "owner"):
        src = binding.get(key) or {}
        if not src:
            continue
        p = Path(str(src.get("path", "")))
        p = p if p.is_absolute() else ROOT / p
        if not p.is_file() or sha8(p) != str(src.get("fp", "")):
            print(f"合成清单的 {key} 指纹不符；重跑 13 与 28")
            return 1

    steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
    if not steps:
        print("步骤执行清单没有步骤")
        return 1

    if profile.get("admission_required"):
        tool71 = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
                  / "05-现行命令" / "01-清单接入.py")
        checklist = manifest_path.parent / "准入清单.json"
        if not checklist.is_file():
            print(f"档型要求准入清单，{checklist.name} 不在；第二至六条与第八条按未查，拒开工")
            return 1
        r71 = subprocess.run(
            [sys.executable, str(tool71), "准入", "--guide", str(guide),
             "--manifest", str(manifest_path), "--checklist", str(checklist)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        if r71.returncode != 0:
            tail71 = [x for x in (r71.stdout or r71.stderr or "").splitlines() if x.strip()][-6:]
            print("准入核对未过，拒开工：\n" + "\n".join(tail71))
            return 1

    rework_range: list[str] = []
    if args.steps:
        if not (args.reason.strip() and args.confirmer.strip()):
            print("返工范围须 --confirmer 与 --reason；不签不放")
            return 2
        ids = [str(s["id"]) for s in steps]
        for part in [p.strip() for p in args.steps.split(",") if p.strip()]:
            if "-" in part:
                a, b = [x.strip() for x in part.split("-", 1)]
                if a not in ids or b not in ids:
                    print(f"返工范围端点不在清单里：{a} 或 {b}")
                    return 1
                i, j = ids.index(a), ids.index(b)
                rework_range.extend(ids[min(i, j):max(i, j) + 1])
            else:
                if part not in ids:
                    print(f"返工步不在清单里：{part}")
                    return 1
                rework_range.append(part)
        rework_range = list(dict.fromkeys(rework_range))

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    budget, why = read_budget(task_root)
    if not budget:
        print(f"不开工：{why}")
        return 1
    sid = session_id()
    if open_red_cards(task_root):
        print("有未闭合红牌；不开工")
        return 2
    if profile.get("source_lock"):
        probs = source_problems(task_root)
        if probs:
            print("依据锁未过：\n" + "\n".join(probs))
            return 1
    state_file = task_root / "批次状态.json"
    old_state = read_json_file(state_file)
    taken: list[str] = []
    if old_state.get("active") and owner_session(old_state) != sid:
        taken.append(
            f"任务根已有活动批次｜会话 {owner_session(old_state) or '无主'}｜"
            f"批次 {old_state.get('batch', '')}｜步 {old_state.get('current_step', '')}")
    for osp, ost in active_states(task_root):
        oroot = Path(str(ost.get("task_root", ""))).resolve()
        if not str(oroot) or oroot == task_root:
            continue
        if is_under(task_root, oroot) or is_under(oroot, task_root):
            taken.append(f"任务根与另一会话的活动批次嵌套：{oroot}")
    outs = concrete_outputs(args.output, task_root)
    base_versions: dict[str, str] = {}
    for doc in outs:
        pdoc = Path(doc)
        base = last_registered(task_root, pdoc)
        base_versions[doc] = base
        if base and pdoc.is_file() and sha8(pdoc) != base:
            print(f"基线不符：{pdoc} 现行 {sha8(pdoc)}，登记 {base}；"
                  "先处理外部改动，再开工")
            return 1
        rec = document_conflict(doc, sid, task_root)
        if rec:
            taken.append(f"文档 {doc} 已由会话 {rec.get('session_id') or '无主'}"
                         f"（批次 {rec.get('batch', '')}）占用")
    if taken:
        if not args.takeover:
            print("任务根或文档已被占用：")
            for x in taken:
                print("  - " + x)
            print("要接管，加 --takeover --confirmer <名> --reason <由>；"
                  "先跑 30-工作项管理.py 查看。")
            return 2
        if not (args.confirmer.strip() and args.reason.strip()):
            print("接管须 --confirmer 与 --reason")
            return 2
        Ledger(task_root / "开关台账.jsonl").append({
            "event": "takeover", "batch": args.batch, "session": sid,
            "conflicts": taken, "confirmer": args.confirmer.strip(),
            "reason": args.reason.strip(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    progress = read_progress(task_root)
    first = first_unpassed(steps, progress)
    if args.step:
        step = next((s for s in steps if str(s["id"]) == str(args.step)), None)
        if not step:
            print(f"步骤执行清单里没有步 {args.step}")
            return 1
        if first and str(step["id"]) != str(first["id"]):
            if not (args.reason.strip() and args.confirmer.strip()):
                print(f"步 {step['id']} 不是第一个未过的步 {first['id']}；"
                      f"跳步须 --confirmer 与 --reason")
                return 2
            Ledger(task_root / "开关台账.jsonl").append({
                "event": "skip", "batch": args.batch, "from": str(first["id"]),
                "to": str(step["id"]), "confirmer": args.confirmer.strip(),
                "reason": args.reason.strip(),
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    else:
        step = first or steps[0]

    if rework_range and not args.step:
        step = next(s for s in steps if str(s["id"]) == rework_range[0])

    stale = stale_steps(manifest, guide)
    if stale:
        print("以下步的条款锚已变，待重确认："
              + "、".join(f"{k}（{v}）" for k, v in sorted(stale.items())))
        if str(step["id"]) in stale:
            print(f"当前步 {step['id']} 的条款锚已变；"
                  "重跑 13 两次与 28，确认人重签本步后再开工")
            return 1
    if rework_range:
        Ledger(task_root / "开关台账.jsonl").append({
            "event": "rework_range", "batch": args.batch,
            "steps": rework_range, "confirmer": args.confirmer.strip(),
            "reason": args.reason.strip(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    primary_action = (args.primary_action or step.get("primary_action")
                      or args.action or step.get("action", ""))
    inputs = args.input or step.get("inputs", [])
    if not inputs and not args.force:
        print(f"步 {step['id']} 没有输入行段；补 --input 或加 --force")
        return 1

    step_dir = task_root / (args.work_dir or step.get("work_dir") or str(step["id"]))
    step_dir.mkdir(parents=True, exist_ok=True)
    if profile.get("monitor_required") and "monitor" not in step:
        print(f"步 {step['id']} 的清单缺 monitor 栏；档型要求监控，拒开工")
        return 2
    step_monitor = str(step.get("monitor", "开")).strip() or "开"
    (task_root / "临时").mkdir(exist_ok=True)

    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    inputs_text = "\n".join(f"- `{x}`" for x in inputs) or "- （未填）"
    card = step_dir / "路由卡.md"
    model_version = str((manifest or {}).get("model_version") or "2.0") if isinstance(manifest, dict) else "2.0"
    lb_text = "正文、引文定位与缺口登记"
    card.write_text(f"""# 路由卡 {step['id']}

| 栏目 | 内容 |
|---|---|
| 步号 | {step['id']} |
| 名称 | {step.get('name', '')} |
| 动作 | {args.action or step.get('action', '')} |
| 本步主动作 | {primary_action} |
| 输入 | {inputs[0] if inputs else '（未填）'} |
| 产出 | {args.output} |
| 承重件 | {lb_text} |
| 判断类别 | {args.judgment_class or '判断件'} |
| 判据 | {step.get('criteria', {}).get('clause') or step.get('criteria', {}).get('quote', '')} |
| 判据行 | {guide.name} 第 {step.get('criteria', {}).get('line', '')} 行 |
| 停点与授权 | {step.get('stop') or '无'} |
| 禁止读项 | {step.get('forbidden') or '全库、别步产出、别路回执'} |
| 批次 | {args.batch} |
| 监控 | {step_monitor} |
| 拆分 | {step.get('split', '按特征')} |
| 工作目录 | {args.work_dir or step.get('work_dir') or step['id']} |
| 闸门 | {len(step.get('gate') or [])} 条 |
| 代理 | {args.agent} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布.py；本步五查不过，不发下一步卡。

输入清单：

{inputs_text}
""", encoding="utf-8")

    if model_version == "3.0":
        substeps = step.get("substeps") or []
        sub_text = "\n".join(
            f"- {s.get('id', '')} {s.get('name', '')}（原步 {s.get('orig_steps', '')}）："
            f"{'；'.join(s.get('outputs') or []) or '（未列产出）'}"
            for s in substeps) or "- （清单未列工序）"
        readings = step.get("required_reading") or []
        reading_lines = []
        for r in readings:
            if isinstance(r, dict):
                reading_lines.append(
                    f"- {r.get('kind', '依据')} `{r.get('path', '')}` 行 "
                    f"{r.get('start', '')}-{r.get('end', '')}：{r.get('purpose', '')}")
            else:
                reading_lines.append(f"- {r}")
        reading_text = "\n".join(reading_lines) or "- （按本步必读规则、模板与范例；发卡前补必读范围）"
        outputs = "；".join(step.get("outputs") or []) or args.output or "（未填）"
        crit = step.get("criteria", {}).get("clause") or step.get("criteria", {}).get("quote", "")
        grade0 = read_grade(task_root)
        round_limit = {"良好": 1, "优秀": 2, "优加": 3}.get(str(grade0 or ""), int(step.get("max_rounds") or 3))
        card.write_text(f"""# 路由卡 {step['id']}

| 栏目 | 内容 |
|---|---|
| 步号 | {step['id']} |
| 名称 | {step.get('name', '')} |
| 阶段 | 模型 3.0 七步制 |
| 本步产出将接受独立审查 | 本步产出须通过过程符合性审查与文档质量审查两类独立子代理审查；过程符合性审查核对读迹、产出件、过程证据、机械关读数与台账；文档质量审查由资深专家按本步必读规则、模板与范例核对内容质量、结构逻辑与表达。审查轮次按质量等级定：良好 1 轮、优秀 2 轮、优加 3 轮；达上限后按回执修改完成即进入下一阶段，不再复审。主笔须严格按卡列必读规则、模板与范例先读后写，产出同时交生成说明。 |
| 必读依据 | 见下方必读依据清单 |
| 产出 | {outputs} |
| 判据 | {crit} |
| 轮次上限 | {round_limit} 轮（按等级：良好 1、优秀 2、优加 3） |
| 停点与授权 | {step.get('stop') or '按等级停点'} |
| 禁止读项 | {step.get('forbidden') or '全库、别步产出、别路回执'} |
| 批次 | {args.batch} |
| 工作目录 | {args.work_dir or step.get('work_dir') or step['id']} |
| 代理 | {args.agent} |
| nonce | {nonce} |
| 发卡时间 | {now} |

## 审查预告

本步产出将被两类独立子代理审查：过程符合性审查查读前与引据、件齐与模板、证据与台账、生成说明与产出一致性；文档质量审查由资深专家查规则忠实性、内容准确完整、结构逻辑与表达可读性。审查轮次按质量等级定：良好 1 轮、优秀 2 轮、优加 3 轮；达上限后按回执修改完成即进入下一阶段，不再复审。请严格按必读规则、模板与范例先读后写，产出同时写生成说明。

## 必读依据清单

{reading_text}

## 工序清单

{sub_text}

## 要求

读前留读迹与 read_id 并写研读记录；未读全不许写正式产出。产出须附生成说明，按产出位置逐项写依据类别、依据来源、落实方式、取舍与未落项。进入待审查后只可调用 Agent 起审查子代理；两类全部合格且必改清零才发下一步卡。
""", encoding="utf-8")

    monitor_file = step_dir / "停点动作清单.md"
    if not monitor_file.is_file():
        monitor_file.write_text(
            f"""# 步骤 {step['id']} 停点动作清单

| 执行类别 | 动作名称 | 办理状态 | 证据位置 |
|---|---|---|---|
| 机械 | 本步停点确认 | 不适用 | 路由卡「停点与授权」栏 |
| 机械 | 本步产出 | 待办 | {step_dir.name}/ |
| 留痕 | 执行记录与展示 | 待办 | {step_dir.name}/ |

本清单由 11 号建步时生成骨架；主笔按本步实际补动作、状态与证据位置。
""",
            encoding="utf-8",
        )

    work_item_id = f"{args.batch}-{step['id']}"
    new_work_item(task_root, work_item_id, args.output, args.mode, args.batch, sid)

    segment_required = bool(profile.get("segment_auth_required"))
    segment = None
    grade = read_grade(task_root)
    if not grade:
        print("入口页缺质量等级/保证级别；不开工")
        return 1
    if grade not in ("一般", "合格", "良好", "优秀", "优加", "草稿", "AI 审过稿"):
        print(f"入口页等级写法不合：{grade}；不开工")
        return 1
    stop_list_path = ""
    stop_set: list[str] = []
    if grade in GRADE_STOP_LEVELS:
        stop_data = read_stop_list(task_root)
        if stop_data["errors"]:
            print("停点清单不可用：" + "；".join(stop_data["errors"]))
            return 1
        mapped = map_stop_rows(manifest, stop_data["rows"])
        stop_set = grade_stop_set(manifest, grade)
        listed = {
            str(r.get("step_id") or "") for r in mapped
            if r.get("step_id") and "停" in str(r.get("停点判定") or "")
            and str(r.get("类型") or "") not in ("开工确认", "例外")
        }
        missing = [x for x in stop_set if x not in listed]
        if missing:
            print(f"停点清单缺{grade}级停点步：" + "、".join(missing))
            return 1
        stop_list_path = str(write_stop_list(
            task_root, mapped, stop_data["source"], stop_data["source_fp"], grade))
    if segment_required:
        if not args.confirmer.strip() or args.confirmer.strip() == "确认人":
            print("段授权须实名确认人；--confirmer 写姓名再开工")
            return 1
        if not grade:
            print("入口页缺质量等级；段授权算不出停点")
            return 1
        stop_data = read_stop_list(task_root)
        if stop_data["errors"]:
            print("停点清单不可用：" + "；".join(stop_data["errors"]))
            return 1
        mapped = map_stop_rows(manifest, stop_data["rows"])
        gaps = stop_list_gaps(manifest, mapped, grade)
        if gaps:
            print("停点清单与清单对不上：" + "；".join(gaps))
            return 1
        stop_list_path = stop_list_path or str(write_stop_list(
            task_root, mapped, stop_data["source"], stop_data["source_fp"], grade))
        end = segment_end(manifest, str(step["id"]), grade)
        if not end:
            print("清单没有可用的段终点")
            return 1
        segment = issue_segment(
            task_root, work_item_id, args.confirmer.strip(), str(step["id"]),
            str(end["step_id"]), str(end.get("id") or ""),
            str(end.get("type") or ""), prev_stop_id="开工",
            prev_sign_nonce=args.open_nonce.strip(), basis="开工确认",
        )
        if not segment:
            print("段授权写入失败：工作项不在")
            return 1
        stop_event(task_root, "segment_issue",
                   work_item=work_item_id, session=sid, turn=0,
                   segment=segment["id"], start_step=segment["start_step"],
                   end_step=segment["end_step"], cursor=str(step["id"]),
                   stop_judge="停" if end.get("type") != "末步" else "不停",
                   exception="无", reason="开工签发首段", release="放行",
                   next_action=f"推步骤卡 {step['id']}",
                   evidence=stop_data["source_fp"])

    owner = {"session_id": sid, "pid": os.getpid(), "started_at": now}
    mv = str(manifest.get("model_version") or "2.0")
    state = {
        "active": True,
        "owner": owner,
        "batch": args.batch,
        "work_item": work_item_id,
        "focus": work_item_id,
        "mode": args.mode,
        "profile": profile.get("name", args.profile),
        "guide": str(guide),
        "budget": budget,
        "judgment_class": args.judgment_class.strip() or "判断件",
        "judgment_class_step": str(step["id"]),
        "manifest": str(manifest_path),
        "task_root": str(task_root),
        "current_step": str(step["id"]),
        "draft_step": str(profile.get("draft_step") or step.get("draft_step") or "4.4"),
        "monitor": step_monitor,
        "monitor_mode": "strict" if step_monitor == "开" else "",
        "monitor_required": bool(profile.get("monitor_required")),
        "laziness_types": list(profile.get("laziness_types") or []),
        "poison_kind": str(profile.get("poison_kind") or ""),
        "poison_count": int(profile.get("poison_count") or 0),
        "review_role": str(profile.get("review_role") or ""),
        "allowed_agent_ids": list(profile.get("allowed_agent_ids") or []),
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or step["id"]),
        "split": step.get("split", "按特征"),
        "split_sheet": "",
        "routes": [],
        "rework_range": rework_range,
        "manifest_kind": manifest.get("kind", ""),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "segment": segment,
        "segment_required": segment_required,
        "write_precheck": bool(profile.get("write_precheck")),
        "read_before_write": bool(profile.get("read_before_write")),
        "source_lock": bool(profile.get("source_lock")),
        "grade": grade,
        "stop_set": stop_set,
        "stop_list": stop_list_path,
        "turn_seq": 0,
        "early_stop_streak": 0,
        "early_stop_cursor": "",
        "allowed_outputs": [args.output],
        "base_versions": base_versions,
        "target_files": list(profile.get("target_files") or step.get("target_files") or []),
        "stop_attempts": 0,
        "model_version": mv,
        "phase": "待读依据" if mv == "3.0" else "",
        "review_round": 0 if mv == "3.0" else 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [] if mv == "3.0" else [],
        "read_requirements": [],
        "exec_hash": execution_discipline_hash(mv),
        "semantic_review_required": bool(args.semantic_review or step.get("semantic_items")),
        "reader_receipt_required": bool(step.get("reader_receipt_required")),
        "reader_test": bool(profile.get("reader_test") or step.get("reader_test")),
        "agent_events": bool(profile.get("agent_events") or step.get("agent_events")),
        "reader_min_routes": int(profile.get("reader_min_routes") or step.get("reader_min_routes") or 2),
        "reader_source": str(profile.get("reader_source") or step.get("reader_source") or ""),
        "reader_backfill_step": str(profile.get("reader_backfill_step") or step.get("reader_backfill_step") or ""),
        "reader_form_artifact": str(profile.get("reader_form_artifact") or step.get("reader_form_artifact") or ""),
        "evidence_required": bool(profile.get("evidence_required") or step.get("evidence_required")),
        "independent_review_required": bool(profile.get("independent_review_required") or step.get("independent_review_required")),
        "pilot": bool(profile.get("pilot")),
        "passed": False,
        "issued_at": now,
    }
    marker = {
        "guide": str(guide),
        "profile": state["profile"],
        "task_root": str(task_root),
        "step_dir": str(step_dir),
        "monitor_mode": "strict" if step_monitor == "开" else "",
        "confirmer": args.confirmer,
        "started_at": now,
        "owner": owner,
    }
    atomic_write_text(task_root / "指南执行.json",
                      json.dumps(marker, ensure_ascii=False, indent=2))
    atomic_write_text(state_file,
                      json.dumps(state, ensure_ascii=False, indent=2))
    set_progress(task_root, str(step["id"]), "current",
                 batch=args.batch, step_dir=str(step_dir))

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "profile": state["profile"],
        "step": str(step["id"]),
        "nonce": nonce,
        "guide_fp": manifest["guide"]["fp"],
        "ts": now,
    })

    for doc in outs:
        ok, why = claim_document(doc, state, task_root, force=args.takeover)
        if not ok:
            state["active"] = False
            atomic_write_text(state_file,
                              json.dumps(state, ensure_ascii=False, indent=2))
            release_documents(task_root, task_root)
            print(why)
            return 2

    print(f"已开工：{args.batch}；工作项 {work_item_id}（{args.mode}）")
    print(f"预算与范围 {budget}")
    print(f"首步 {step['id']} {step.get('name', '')}")
    print(f"路由卡 {card}")
    print(f"nonce {nonce}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F1 段授权落地：2026-12-14 定稿（定2）
