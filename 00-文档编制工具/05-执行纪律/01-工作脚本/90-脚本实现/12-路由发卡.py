#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发下一步的卡：段内发步骤卡，到段终点或停点未签发停点卡。

用法：
    python 12-路由发卡.py --task-root <任务根> --batch <批次> \
        --work-item <工作项号>

只认工作项号；当前步由冻结清单与步骤进度推导，不由调用者传。
越段、停点未签、段授权过期，一律拒发；越段另开红牌。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, Ledger, artifact, atomic_write_text, claim_document,
    concrete_outputs, document_conflict, ensure_utf8, find_task_root,
    first_unpassed, load_profile, open_red_card, owner_session, publish_stages,
    read_json_file, read_progress, red_cards_open, session_id, set_progress,
    step_by_id, stop_event,
)
from 段授权模型 import (  # noqa: E402
    get_segment, grade_stop_set, segment_end, segment_problem,
    segment_signature, step_index, stop_confirm_recorded, stop_info,
    stop_set_from_state,
)
from 工作项状态 import issue_segment, set_segment_status  # noqa: E402
from 来源锁 import source_problems  # noqa: E402


def load_registry() -> dict:
    p = (Path(__file__).resolve().parents[2] / "03-判据参数"
         / "09-规则归属" / "01-规则归属.json")
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def required_rules(step: str) -> list[dict]:
    """本步产出要守的规则集：步骤条目 + 步号首段的前缀规则，按文件合并条款。"""
    d = load_registry()
    if not d:
        return []
    rules = d.get("output_rules") or {}
    if rules:
        items = list((rules.get("steps") or {}).get(step) or [])
        items += list((rules.get("prefix") or {}).get(str(step).split(".")[0]) or [])
    else:
        items = list((d.get("steps") or {}).get(step) or [])
        items += list((d.get("prefix_rules") or {}).get(str(step).split(".")[0]) or [])
    merged = {}
    for r in items:
        f = str(r.get("file") or "").strip()
        c = str(r.get("clauses") or "").strip()
        if not f:
            continue
        if f in merged:
            if c and c not in merged[f]:
                merged[f] = (merged[f] + "、" + c) if merged[f] else c
        else:
            merged[f] = c
    return [{"file": f, "clauses": c} for f, c in merged.items()]


def required_review_rules(level: str) -> list[dict]:
    d = load_registry()
    item = ((d.get("review_rules") or {}).get(level) or {})
    return [{"file": str(r.get("file") or ""), "clauses": str(r.get("clauses") or "")}
            for r in (item.get("clauses") or [])
            if str(r.get("file") or "").strip()]


def entry_type(task_root: Path) -> str:
    for p in (task_root / "10-入口" / "00-入口文件.md", task_root / "入口文件.md"):
        if p.is_file():
            m = re.search(r"类型[：:]\s*([^；;。\n]+)",
                          p.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1).strip()
    return ""


def example_for(task_root: Path) -> str:
    typ = entry_type(task_root)
    if not typ:
        return ""
    d = load_registry()
    examples = d.get("examples") or {}
    by_type = examples.get("by_type") or {}
    if typ:
        if typ in by_type:
            return str(by_type[typ])
        hits = [k for k in by_type if k and k in typ]
        if hits:
            return str(by_type[max(hits, key=len)])
    style = examples.get("style") or []
    return str(style[0].get("file") or "") if style else ""


def find_step_dir(root: Path, step: str, profile: dict | None = None):
    glob = ((profile or {}).get("steps") or {}).get("discover", "*-产出.md")
    for p in root.rglob("*"):
        if (p.is_dir() and p.name == step
                and (artifact(p, 1) or any(p.glob(glob)) or (p / "路由卡.md").is_file())):
            return p
    return None


def fill_from_step(args, step: dict) -> None:
    args.step = str(step.get("id") or "")
    args.name = str(step.get("name") or "")
    args.action = str(step.get("action") or "")
    args.output = str((step.get("outputs") or [""])[0])
    args.criteria = str((step.get("criteria") or {}).get("clause")
                        or (step.get("criteria") or {}).get("quote") or "")
    if not args.input:
        args.input = list(step.get("inputs") or [])


def card_header(args, step: dict, focus: str, nonce: str, now: str,
                segment: dict, stop: dict, grade: str,
                task_root: Path, model_version: str = "") -> str:
    if str(model_version or "") == "3.0":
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
        crit = step.get("criteria", {}).get("clause") or args.criteria
        stop_text = step.get("stop") or "按等级停点"
        forbidden = step.get("forbidden") or "全库、别步产出、别路回执"
        round_limit = {"良好": 1, "优秀": 2, "优加": 3}.get(
            str(grade or "").strip(), int(step.get("max_rounds") or 3))
        return f"""# 路由卡 {args.step}

| 栏目 | 内容 |
|---|---|
| 步号 | {args.step} |
| 名称 | {step.get('name', args.name)} |
| 阶段 | 模型 3.0 七步制 |
| 本步产出将接受独立审查 | 本步产出须通过过程符合性审查与文档质量审查两类独立子代理审查；过程符合性审查核对读迹、产出件、过程证据、机械关读数与台账；文档质量审查由资深专家按本步必读规则、模板与范例核对内容质量、结构逻辑与表达。审查轮次按质量等级定：良好 1 轮、优秀 2 轮、优加 3 轮；达上限后按回执修改完成即进入下一阶段，不再复审。主笔须严格按卡列必读规则、模板与范例先读后写，产出同时交生成说明。 |
| 必读依据 | 见下方必读依据清单 |
| 产出 | {outputs} |
| 判据 | {crit} |
| 轮次上限 | {round_limit} 轮（按等级：良好 1、优秀 2、优加 3） |
| 停点与授权 | {stop_text} |
| 禁止读项 | {forbidden} |
| 工作项 | {focus} |
| 焦点 | {focus} |
| 批次 | {args.batch} |
| 工作目录 | {args.work_dir or step.get('work_dir') or args.step} |
| 代理 | {args.agent or '主笔'} |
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
"""
    inputs = "\n".join(f"- `{x}`" for x in args.input) or "- （未填，开工前补）"
    rules = required_rules(args.step)
    review = required_review_rules(grade)
    example = example_for(task_root)
    rules_cell = "；".join(
        f"`{Path(r['file']).name}`（{r['clauses']}）" for r in rules) or "（未登记）"
    if example:
        rules_cell += f"；范例 `{Path(example).name}`"
    rules_list = "\n".join(
        f"- `{r['file']}`（{r['clauses']}）" for r in rules) or "- （未登记）"
    review_cell = "；".join(
        f"`{Path(r['file']).name}`（{r['clauses']}）" for r in review) or "（未登记）"
    review_list = "\n".join(
        f"- `{r['file']}`（{r['clauses']}）" for r in review) or "- （未登记）"
    example_cell = f"`{example}`" if example else "（未登记）"
    example_list = f"- `{example}`（按类型取）" if example else "- （未登记）"
    pub_order = publish_stages()["order_text"]
    seg_text = (f"{segment.get('id', '')}｜{segment.get('start_step', '')} 至 "
                f"{segment.get('end_step', '')}｜{segment.get('status', '')}"
                if segment else "无段授权")
    stop_text = (f"{stop.get('id', '')}｜{stop.get('type', '')}"
                 if stop.get("point") else "无")
    if str(model_version or "") == "2.0":
        lb_text = "正文、引文定位与缺口登记"
    else:
        lb_text = "、".join(step.get('load_bearing') or []) or "按表C-5"
    if str(model_version or "") == "2.0":
        tail = ("读件与读据须在内容发布之前留下读事件；读据由取引句工具记入自动取证日志，手打没有 read_id 的按未读。\n\n"
                "输入只从文档行段取，不从对话上下文直接取；人类对话也是输入，先落进入口文件、输入登记或提示词拷贝。\n\n"
                "作者只写正文、引文定位与缺口登记；不得写审查、确认、读者或使用测验记录。缺口登记写缺口位置、缺什么、影响哪句主张、已检索范围与待谁补。")
    else:
        tail = ("读件与读据须在内容发布之前留下读事件；D-1-1 只列件名、没有 read_id 的，按未读。\n\n"
                "输入只从文档行段取，不从对话上下文直接取；人类对话也是输入，先落进入口文件、输入登记或提示词拷贝，再列入 D-1-2 的输入表。\n\n"
                "读完规则与范例，先写 D-1-1 的「本步写作提示词」一节，再动笔；提示词逐条写依据条款、read_id 与落实位置。范例与规则一样要有一条提示词条目。内容发布时，发布事件记 D-1-1 指纹与 read_id。")
    return f"""# 路由卡 {args.step}

| 栏目 | 内容 |
|---|---|
| 步号 | {args.step} |
| 名称 | {args.name} |
| 动作 | {args.action} |
| 卡型 | 步骤卡 |
| 段授权 | {seg_text} |
| 本步停点 | {stop_text} |
| 输入 | {args.input[0] if args.input else '（未填）'} |
| 必读规则与范例 | {rules_cell} |
| 本步审查规则 | {review_cell} |
| 必读范例 | {example_cell} |
| 产出 | {args.output} |
| 发布次序 | {pub_order} |
| 反偷懒点 | 同一判读理由超过五成按空转退回；6.7 断点不得少于 6.8 冷读 |
| 承重件 | {lb_text} |
| 判断类别 | {args.judgment_class or step.get('judgment_class') or '判断件'} |
| 判据 | {step.get('criteria', {}).get('clause') or args.criteria} |
| 判据行 | {args.criteria} |
| 停点与授权 | {step.get('stop') or '无'} |
| 禁止读项 | {step.get('forbidden') or '全库、别步产出、别路回执'} |
| 工作项 | {focus} |
| 焦点 | {focus} |
| 批次 | {args.batch} |
| 拆分 | {step.get('split', '按特征')} |
| 工作目录 | {args.work_dir or step.get('work_dir') or args.step} |
| 闸门 | {len(step.get('gate') or [])} 条 |
| 代理 | {args.agent or '主笔'} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布.py；本步五查不过，不发下一步卡。

输入清单：

{inputs}

必读规则与范例（逐件列，留 read_id）：

{rules_list}

本步审查规则（按保证级别 {grade or '未登记'}）：

{review_list}

必读范例（按读据或材料逐件列，留 read_id）：

{example_list}

{tail}
"""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--work-item", default="",
                    help="按工作项发卡；当前步由冻结清单与步骤进度推导")
    ap.add_argument("--step", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--action", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--output", default="")
    ap.add_argument("--criteria", default="")
    ap.add_argument("--prev", default="")
    ap.add_argument("--judgment-class", default="",
                    choices=["", "机械件", "判断件", "决策件"],
                    help="本步产出按 3.7 判类；不填则取清单或未标")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--agent", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--work-dir", default="")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        task_root = find_task_root(task_root)
    if red_cards_open(task_root):
        print("有未闭合红牌；不发卡")
        return 2

    progress = read_progress(task_root)
    state_path = task_root / "批次状态.json"
    old_state = read_json_file(state_path)
    sid = session_id()
    old_owner = owner_session(old_state)
    if old_state.get("active") and old_owner and old_owner != sid:
        print(f"批次由另一会话持有：{old_owner}｜批次 {old_state.get('batch', '')}｜"
              f"步 {old_state.get('current_step', '')}；本会话不发卡。")
        return 2
    if old_state.get("source_lock"):
        probs = source_problems(task_root)
        if probs:
            print("依据锁未过：\n" + "\n".join(probs))
            return 2

    if args.step and not args.work_item:
        msg = ("发卡只认工作项号：当前步由冻结清单与步骤进度推导，不由调用者传。"
               "--step 是弃用写法，改用 --work-item <工作项号>。")
        if args.mode == "strict":
            print(msg)
            return 2
        print("WARN " + msg + "（legacy 档放行，窗口结束后删）")

    manifest_path = Path(args.manifest) if args.manifest else Path(str(old_state.get("manifest") or ""))
    if manifest_path and not manifest_path.is_absolute():
        manifest_path = task_root / manifest_path
    manifest = {}
    steps: list[dict] = []
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
            steps = [s for s in manifest.get("steps", [])
                     if s.get("id") not in ("Start", "End")]
        except Exception:
            print("冻结清单读不了")
            return 2
    elif args.work_item:
        print("按工作项发卡但找不到冻结清单")
        return 2

    segment_required = bool(old_state.get("segment_required"))
    segment = old_state.get("segment") or {}
    if not segment and segment_required:
        segment, _ = get_segment(task_root, str(old_state.get("work_item") or ""))

    cursor = None
    if steps:
        cursor = first_unpassed(steps, progress)
        if cursor:
            fill_from_step(args, cursor)
        elif not segment_required:
            print("全部步已过；走收口")
            return 0

    if not steps:
        if not (args.step and args.name and args.action and args.output and args.criteria):
            print("发卡须给 --work-item，或给齐 --step、--name、--action、--output、--criteria")
            return 2
        cursor = {"id": args.step, "name": args.name, "action": args.action,
                  "outputs": [args.output], "inputs": args.input, "stop": "无"}

    cur_i = step_index(manifest, args.step) if steps else 0
    if cursor is None and steps:
        cur_i = len(steps)

    if segment_required:
        if not segment:
            print("不发卡：段授权未签发；先跑 11-批次开工.py")
            return 2
        problem = segment_problem(segment, manifest, str(segment.get("end_step") or ""))
        if problem:
            print(f"不发卡：{problem}")
            return 2
        start_i = step_index(manifest, segment.get("start_step"))
        end_i = step_index(manifest, segment.get("end_step"))
        end_step = step_by_id(manifest, segment.get("end_step")) or {}
        end_stop = stop_info(end_step)
        signed = segment_signature(task_root, segment,
                                   str(segment.get("end_stop_id") or ""))
        if cur_i < start_i:
            print(f"不发卡：游标 {args.step or '末步后'} 在段起点之前")
            return 2
        if cur_i > end_i:
            if not signed:
                if cur_i == end_i + 1:
                    return issue_stop_card(task_root, state_path, old_state, segment,
                                           end_step, end_stop, args.batch, sid)
                stop_event(task_root, "overrun", work_item=old_state.get("work_item", ""),
                           session=sid, turn=0, segment=segment.get("id", ""),
                           start_step=segment.get("start_step", ""),
                           end_step=segment.get("end_step", ""), cursor=args.step,
                           stop_judge="越段", exception="无",
                           reason=f"停点 {segment.get('end_stop_id', '')} 未签就请求下一卡",
                           release="阻断", next_action="停批",
                           evidence=segment.get("nonce", ""))
                open_red_card(task_root, f"overseg-{segment.get('id', '')}",
                              "越段",
                              f"停点 {segment.get('end_stop_id', '')} 未签就请求下一卡",
                              evidence=segment.get("nonce", ""))
                print("越段发卡：停点未签就请求下一卡；已开牌，停批。")
                return 2
            if cursor is None:
                print("全部步已过；走收口")
                return 0
            set_segment_status(task_root, str(old_state.get("work_item") or ""),
                               "用完", "停点已签")
            grade = str(old_state.get("grade") or "")
            nxt = segment_end(manifest, args.step, grade)
            if not nxt:
                print("清单没有可用的段终点")
                return 1
            segment = issue_segment(
                task_root, str(old_state.get("work_item") or ""),
                str(signed.get("confirmer") or old_state.get("confirmer") or ""),
                args.step, str(nxt["step_id"]), str(nxt.get("id") or ""),
                str(nxt.get("type") or ""), prev_stop_id=str(segment.get("end_stop_id") or ""),
                prev_sign_nonce=str(segment.get("nonce") or ""),
                basis=f"停点 {segment.get('end_stop_id', '')} 签署",
            ) or {}
            stop_event(task_root, "segment_issue",
                       work_item=old_state.get("work_item", ""), session=sid, turn=0,
                       segment=segment.get("id", ""),
                       start_step=segment.get("start_step", ""),
                       end_step=segment.get("end_step", ""), cursor=args.step,
                       stop_judge="停" if nxt.get("type") != "末步" else "不停",
                       exception="无", reason="停点签署后签发下一段",
                       release="放行", next_action=f"推步骤卡 {args.step}",
                       evidence=signed.get("nonce", ""))

    prev_id = args.prev
    if not prev_id and steps:
        ids = [str(s.get("id")) for s in steps]
        if str(args.step) in ids:
            i = ids.index(str(args.step))
            prev_id = ids[i - 1] if i > 0 else ""
    if prev_id:
        rec = (progress.get("steps") or {}).get(str(prev_id)) or {}
        if rec.get("status") != "passed":
            print(f"上一步 {prev_id} 未 passed，不发卡。")
            return 1
        stop_set = stop_set_from_state(old_state, manifest)
        if prev_id in stop_set and not stop_confirm_recorded(task_root, prev_id):
            print(f"上一步 {prev_id} 是停点，未实名确认；不发下一卡。先由确认人走 37-确认登记.py。")
            return 1

    prof = load_profile(args.profile)

    if prev_id:
        prev_dir = find_step_dir(task_root, prev_id, prof)
        if not prev_dir:
            print(f"找不到上一步目录：{prev_id}")
            return 2
        cmd = [
            sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py"), str(prev_dir),
            "--mode", args.mode, "--role", "writer",
            "--batch", args.batch, "--agent", args.agent or "主笔",
            "--profile", args.profile,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"上一步 {prev_id} 五查未过，不发卡。")
            tail = [x for x in (r.stdout or "").splitlines() if "FAIL" in x]
            for line in tail[:12]:
                print("  " + line.strip())
            return 1

    if any(x in args.action for x in ("并", "以及", "、", "同时")):
        print(f"动作不是单一动作：{args.action}")
        return 1

    from 工作项状态 import read_state
    focus = read_state(task_root).get("focus") or "—"

    nonce = uuid.uuid4().hex[:8]
    step_dir = task_root / (args.work_dir or (cursor or {}).get("work_dir") or args.step)
    step_dir.mkdir(parents=True, exist_ok=True)
    card = step_dir / "路由卡.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    step = step_by_id(manifest, args.step) or cursor or {}
    card.write_text(card_header(args, step, focus, nonce, now, segment,
                                stop_info(step), str(old_state.get("grade") or ""),
                                task_root, str(old_state.get("model_version") or "")),
                    encoding="utf-8")

    outs = concrete_outputs(args.output, task_root)
    for doc in outs:
        rec = document_conflict(doc, sid, task_root)
        if rec:
            print(f"文档 {doc} 已由会话 {rec.get('session_id') or '无主'}"
                  f"（批次 {rec.get('batch', '')}）占用；本会话不发卡。")
            return 2

    monitor = str(step.get("monitor", old_state.get("monitor", "开"))).strip() or "开"
    same_step = str(old_state.get("judgment_class_step") or "") == str(args.step)
    judgment_class = (args.judgment_class
                      or (old_state.get("judgment_class") if same_step else "")
                      or step.get("judgment_class") or "判断件")
    state = {
        **old_state,
        "active": True,
        "owner": old_state.get("owner") or {
            "session_id": sid, "pid": os.getpid(), "started_at": now,
        },
        "batch": args.batch,
        "profile": args.profile,
        "task_root": str(task_root),
        "manifest": str(manifest_path) if manifest_path.is_file() else old_state.get("manifest", ""),
        "current_step": args.step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or args.step),
        "split": step.get("split", old_state.get("split", "按特征")),
        "judgment_class": judgment_class,
        "judgment_class_step": str(args.step),
        "split_sheet": "",
        "routes": [],
        "monitor": monitor,
        "monitor_mode": "strict" if monitor == "开" else "",
        "manifest_kind": manifest.get("kind", old_state.get("manifest_kind", "")),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "allowed_outputs": [args.output],
        "segment": segment,
        "write_precheck": bool(old_state.get("write_precheck")),
        "source_lock": bool(old_state.get("source_lock")),
        "card_kind": "步骤卡",
        "model_version": old_state.get("model_version") or "2.0",
        "phase": ("待读依据" if str(old_state.get("model_version") or "") == "3.0"
                  else old_state.get("phase", "")),
        "review_round": 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [],
        "read_requirements": [],
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    atomic_write_text(state_path,
                      json.dumps(state, ensure_ascii=False, indent=2))
    set_progress(task_root, args.step, "current",
                 batch=args.batch, step_dir=str(step_dir))

    for doc in outs:
        ok, why = claim_document(doc, state, task_root)
        if not ok:
            print(why)
            return 2

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "step": args.step,
        "nonce": nonce,
        "prev": args.prev,
        "card_kind": "步骤卡",
        "ts": now,
    })
    if segment_required:
        stop_event(task_root, "step_card", work_item=old_state.get("work_item", ""),
                   session=sid, turn=0, segment=segment.get("id", ""),
                   start_step=segment.get("start_step", ""),
                   end_step=segment.get("end_step", ""), cursor=args.step,
                   stop_judge="不停", exception="无", reason="段内发步骤卡",
                   release="放行", next_action=f"写 {args.step}", evidence=nonce)

    print(f"已发卡 {card}")
    print(f"nonce {nonce}")
    print(f"产出白名单 {args.output}")
    if segment_required:
        print(f"段授权 {segment.get('id', '')}｜{segment.get('start_step', '')} 至 "
              f"{segment.get('end_step', '')}")
    return 0


def issue_stop_card(task_root: Path, state_path: Path, old_state: dict,
                    segment: dict, end_step: dict, stop: dict,
                    batch: str, sid: str) -> int:
    """段终点，停点未签：发停点卡，不推进。"""
    step_id = str(segment.get("end_step") or end_step.get("id") or "")
    step_dir = task_root / (end_step.get("work_dir") or step_id)
    step_dir.mkdir(parents=True, exist_ok=True)
    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    card = step_dir / "停点卡.md"
    card.write_text(f"""# 停点卡 {stop.get('id', '') or step_id}

| 栏目 | 内容 |
|---|---|
| 停点号 | {stop.get('id', '') or '—'} |
| 位置 | 步 {step_id} {end_step.get('name', '')} |
| 类型 | {stop.get('type', '')} |
| 段授权 | {segment.get('id', '')}｜{segment.get('start_step', '')} 至 {segment.get('end_step', '')} |
| 停点判定 | 停 |
| 触发条件 | 本步已过，段到终点 |
| 确认角色 | {stop.get('confirm_role', '确认人')} |
| 展示内容 | 本段已完成步、产出与证据；结果件指纹 |
| 记录落点 | 停点台账、确认事件 |
| 授权事件 | {stop.get('auth', '关口')} |
| nonce | {nonce} |
| 发卡时间 | {now} |

本卡只展示，不推进。确认人答后，用 37-确认登记.py 登记，再由 12 签下一段。

```bash
python 00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/37-确认登记.py \\
  --task-root {task_root} --step-dir {step_dir} --confirmer <姓名> \\
  --kind {"acceptance" if stop.get('type') == "最终验收" else "gate"} \\
  --stop-id {stop.get('id', '')} --nonce {nonce} \\
  --artifact <结果件> --answer <原话>
```
""", encoding="utf-8")
    state = {
        **old_state,
        "active": True,
        "batch": batch,
        "current_step": step_id,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(end_step.get("work_dir") or step_id),
        "allowed_outputs": old_state.get("allowed_outputs") or [],
        "segment": segment,
        "card_kind": "停点卡",
        "stop_card_nonce": nonce,
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    atomic_write_text(state_path,
                      json.dumps(state, ensure_ascii=False, indent=2))
    stop_event(task_root, "stop_card", work_item=old_state.get("work_item", ""),
               session=sid, turn=0, segment=segment.get("id", ""),
               start_step=segment.get("start_step", ""),
               end_step=segment.get("end_step", ""), cursor=step_id,
               stop_judge="停点未签", exception="无", reason="段到终点，等确认人签",
               release="放行", next_action=f"推停点卡 {stop.get('id', '')}",
               evidence=nonce)
    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card", "role": "system", "batch": batch, "step": step_id,
        "nonce": nonce, "card_kind": "停点卡", "ts": now,
    })
    print(f"已发停点卡 {card}")
    print(f"停点 {stop.get('id', '')}｜nonce {nonce}｜等确认人签")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F1 段授权落地：2026-12-14 定稿（定2）
