#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 2.0 legacy 收口与旧口径辅助；旧批行为冻结，只修错不加功能。

本模块由 03-收工检查.py 等旧批路径调用；模型 3.0 主线不依赖本模块的判定。
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
import uuid
import sys
from datetime import datetime
from datetime import date
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, active_state, archived_step_table_anchor, atomic_write_text,
    find_process_doc, find_table, first_unpassed, is_under, load_profile,
    new_run_id, open_red_card, parse_split_sheet, parse_tables, range_targets,
    read_progress, read_text, resolve_location, row_get, run_checks,
    set_progress, sha8, split_sheet_ok, step_by_id, step_list_dir,
    step_table_anchor, stop_event, validate_ranges,
)
from 段授权模型 import (  # noqa: E402
    final_accept_step, get_segment, registered_pause, stop_confirm_recorded,
    stop_set_from_state, step_index,
)
from 来源锁 import source_problems  # noqa: E402
import 模型30  # noqa: E402


def result_started_before_batch(st: dict) -> bool:
    """D-1-3 的开始是否早于本批 issued_at；早于才按历史返工读全量事件。"""
    step = str(st.get("current_step") or "")
    d = find_process_doc(str(st.get("step_dir") or ""), "D-1-3", step)
    try:
        text = d.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return True
    m = re.search(r"开始\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", text)
    start = m.group(1) if m else ""
    issued = str(st.get("issued_at") or "")[:16]
    return bool(start and issued and start < issued)


def _clean_path_cell(v: str) -> str:
    v = (v or "").strip().strip("`").strip()
    m = re.search(r"\[[^\]]*\]\(([^)]+)\)", v)
    return m.group(1).strip() if m else v


def _entry_final_doc(task_root: Path) -> Path | None:
    for p in (task_root / "10-入口" / "00-入口文件.md", task_root / "入口文件.md"):
        if not p.is_file():
            continue
        for t in parse_tables(read_text(p)):
            hdr = t.get("header") or []
            if not any(("项目" in h or "栏目" in h) for h in hdr):
                continue
            for _, cells in t["rows"]:
                key = (row_get(cells, hdr, "项目") or row_get(cells, hdr, "栏目")).strip()
                if "目录位置" in key or "文档位置" in key:
                    val = _clean_path_cell(row_get(cells, hdr, "内容") or row_get(cells, hdr, "填写内容"))
                    if val:
                        q = Path(val)
                        if not q.is_absolute():
                            q = ROOT / q
                        return q.resolve()
    return None


def _find_named_artifact(task_root: Path, step_dir: Path, words: tuple[str, ...]) -> Path | None:
    for base in (step_dir, task_root):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if any(x in p.parts for x in ("读据快照", "临时", ".git")):
                continue
            if any(w in p.name for w in words) and not any(x in p.name for x in ("收口确认", "确认件")):
                return p
    return None


def _tail(cp: subprocess.CompletedProcess, n: int = 8) -> str:
    return "\n".join([x for x in ((cp.stdout or "") + "\n" + (cp.stderr or "")).splitlines() if x.strip()][-n:])


def final_anti_laziness_gate(st: dict) -> list[str]:
    """7.4 最终验收前：04 号防偷懒四件，另加 事实句核对、主张表锚核与收口五问 强制闸。"""
    if str(st.get("current_step") or "") != "7.4":
        return []
    root = Path(str(st.get("task_root") or ""))
    sd = Path(str(st.get("step_dir") or ""))
    errors: list[str] = []
    claim = _find_named_artifact(root, sd, ("主张表",))
    fact = _find_named_artifact(root, sd, ("事实句表",))
    shortcut = _find_named_artifact(root, sd, ("捷径日志",))
    usage = _find_named_artifact(root, sd, ("使用测验",))
    if claim is None:
        errors.append("04号防偷懒：缺主张表；先跑 证据核对 主张表锚核 骨架并填满")
    if fact is None:
        errors.append("04号防偷懒：缺事实句表；按 D-3-1-14 逐条写断言与来源")
    else:
        r06 = subprocess.run(
            [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
             "事实句核对", str(fact), "--root", str(ROOT)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        if r06.returncode != 0:
            errors.append("事实句核对未过：\n" + _tail(r06))
    if shortcut is None:
        errors.append("04号防偷懒：缺捷径日志；按机械件、判断件、决策件分列")
    else:
        stxt = read_text(shortcut)
        miss = [w for w in ("机械件", "判断件", "决策件") if w not in stxt]
        if miss:
            errors.append("捷径日志缺分列：" + "、".join(miss))
    if usage is None:
        errors.append("04号防偷懒：缺使用测验记录；按表5-1 十栏填")
    else:
        utxt = read_text(usage)
        miss = [w for w in ("记录号", "正文指纹", "主张表指纹", "测验人", "结果", "缺陷清单", "处置") if w not in utxt]
        if miss:
            errors.append("使用测验记录缺栏：" + "、".join(miss))
    if claim is not None:
        body = _entry_final_doc(root)
        if body is None or not body.is_file():
            errors.append("主张表锚核未跑：入口文件「目录位置」找不到定稿正文")
        else:
            r78 = subprocess.run(
                [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
                 "主张表锚核", "核对", "--body", str(body), "--table", str(claim)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120,
            )
            if r78.returncode != 0:
                errors.append("主张表锚核未过：\n" + _tail(r78))
    if str(st.get("model_version") or "") == "2.0":
        if claim is not None:
            chk80 = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
            if chk80.is_file():
                r80 = subprocess.run(
                    [sys.executable, str(chk80), "主张表套话", str(claim)],
                    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60,
                )
                if r80.returncode != 0:
                    errors.append("主张表套话核对未过：\n" + _tail(r80))
    else:
        d3 = find_process_doc(str(sd), "D-1-3", "7.4")
        if d3.is_file():
            r54 = subprocess.run(
                [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"),
                 "收口五问", str(d3), "--task-root", str(root)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if r54.returncode != 0:
                errors.append("收口五问核对未过：\n" + _tail(r54))
        else:
            errors.append("7.4 缺 D-1-3 结果记录，无法核收口五问")
    return errors


def reader_final_gate(st: dict) -> list[str]:
    """7.2 读者终读：实名读者不得占位，三问与实名记录要齐。"""
    step = str(st.get("current_step") or "")
    sobj = load_step(st) or {}
    name = str(sobj.get("name") or "")
    if step != "7.2" and "读者终读" not in name:
        return []
    p = Path(str(st.get("step_dir") or "")) / "读者回执.md"
    if not p.is_file():
        return ["读者终读缺汇总：读者回执.md"]
    t = read_text(p)
    errors: list[str] = []
    for k in ("会去请教别人", "会自己猜", "不敢照着做"):
        if k not in t:
            errors.append("读者回执缺第七关三问：" + k)
    rec: dict[str, str] = {}
    for tb in parse_tables(t):
        hdr = tb.get("header") or []
        if any("项目名称" in h for h in hdr) and any("填写内容" in h for h in hdr):
            for _, cells in tb["rows"]:
                k = row_get(cells, hdr, "项目名称").strip()
                v = row_get(cells, hdr, "填写内容").strip()
                if k:
                    rec[k] = v
    for k in ("事件类型", "目标", "读者", "读完时刻", "nonce", "答复", "回执指纹"):
        if not rec.get(k):
            errors.append("读者实名记录缺栏：" + k)
    reader = rec.get("读者", "")
    bad = ("甲", "乙", "丙", "丁", "外部读者", "读者A", "读者B", "匿名", "测试", "甲方", "乙方", "待", "无", "AI", "Claude", "主笔")
    if reader and any(x in reader for x in bad):
        errors.append("读者实名记录为占位名：" + reader)
    for k in ("读完时刻", "nonce", "回执指纹"):
        v = rec.get(k, "")
        if v and (v.strip() in ("-", "—", "无", "待") or "待" in v or "未填" in v):
            errors.append(f"读者实名记录「{k}」未填实：{v}")
    return errors


def receipt_check(step_dir: str, task_root: str, require_poison: bool = False,
                  poison_key: str = "", poison_dir: str = "",
                  require_evidence: bool = False,
                  require_independent: bool = False,
                  allowed_agent_ids: list[str] | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"),
           "回执核对", step_dir, "--task-root", task_root]
    if require_poison:
        cmd.append("--require-poison-key")
    if poison_key:
        cmd += ["--poison-key", poison_key]
    if poison_dir:
        cmd += ["--poison-dir", poison_dir]
    if require_evidence:
        cmd.append("--require-evidence")
    if require_independent:
        cmd.append("--require-independent")
        if allowed_agent_ids:
            cmd += ["--allowed-agent-ids", ",".join(allowed_agent_ids)]
    return subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )


def reader_check(step_dir: str, task_root: str, min_routes: int,
                 title_source: str = "", questions: bool = False) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"),
           "读者回执", step_dir, "--task-root", task_root, "--min-routes", str(min_routes),
           "--require-confirm-event"]
    if questions:
        cmd += ["--reader-questions"]
    if title_source:
        cmd += ["--title-source", title_source]
    return subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )


def backfill_check(step_dir: str, task_root: str, step: str, title_step: str,
                   form_artifact: str = "") -> subprocess.CompletedProcess:
    d3 = find_process_doc(step_dir, "D-1-3", step)
    if not d3.is_file():
        return subprocess.CompletedProcess([], 1, "", f"缺结果件：{d3.name}")
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"),
           "改题回填", str(d3), "--task-root", task_root, "--title-step", title_step]
    if form_artifact:
        cmd += ["--form-artifact", form_artifact]
    return subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )


def save(path: Path, st: dict) -> None:
    atomic_write_text(path, json.dumps(st, ensure_ascii=False, indent=2))


def manifest_monitor(st: dict) -> str | None:
    mf = Path(st.get("manifest", ""))
    if not mf.is_file():
        return None
    try:
        data = json.loads(mf.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    step = next((s for s in data.get("steps", [])
                 if str(s.get("id")) == str(st.get("current_step"))), None)
    if step is None:
        return None
    return str(step.get("monitor", "开")).strip() or "开"


def task_root_from(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if ((anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "入口文件.md").is_file()):
            return anc
    return None


def load_step(st: dict) -> dict | None:
    p = Path(st.get("manifest", ""))
    if not p.is_file():
        return None
    try:
        m = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    return step_by_id(m, st.get("current_step"))


def run_gate(gate: list, st: dict):
    vals = {
        "step_dir": st.get("step_dir", ""),
        "task_root": st.get("task_root", ""),
        "profile": st.get("profile", "doc-authoring"),
        "guide": st.get("guide", ""),
        "batch": st.get("batch", ""),
    }
    last = None
    for tmpl in gate:
        argv = shlex.split(str(tmpl))
        argv = [
            _subst(tok, vals) for tok in argv
        ]
        if argv and argv[0] in ("python", "python3"):
            argv[0] = sys.executable
        last = subprocess.run(
            argv, cwd=str(ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300,
        )
        if last.returncode != 0:
            return last
    return last or subprocess.CompletedProcess([], 0, "", "")


def _subst(tok: str, vals: dict) -> str:
    for k, v in vals.items():
        tok = tok.replace("{" + k + "}", str(v))
    return tok


def split_gate(st: dict) -> list[str]:
    step = load_step(st)
    policy = str(st.get("split") or (step or {}).get("split") or "按特征")
    tr = Path(str(st.get("task_root") or ""))
    ledger_paths = [
        tr / "子代理台账.jsonl",
        tr / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl",
        ROOT / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl",
    ]
    records = []
    seen_rec = set()
    ledger_exists = False
    for ledger_path in ledger_paths:
        if not ledger_path.is_file():
            continue
        ledger_exists = True
        for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            same_step = str(rec.get("step") or "") == str(st.get("current_step"))
            same_root = str(rec.get("task_root") or "") == str(tr)
            if not (same_step or same_root):
                continue
            key = (str(rec.get("event")), str(rec.get("route")), str(rec.get("ts")),
                   str(rec.get("agent_id")))
            if key in seen_rec:
                continue
            seen_rec.add(key)
            records.append(rec)
    starts = [r for r in records if r.get("event") == "start"]
    raw = str(st.get("split_sheet") or (starts[-1].get("split_sheet") if starts else ""))
    sheet_path = Path(raw) if raw else None
    if (not sheet_path or not sheet_path.is_file()):
        cand = Path(str(st.get("step_dir") or "")) / "审查拆分单.md"
        sheet_path = cand if cand.is_file() else None
    if not sheet_path or not sheet_path.is_file():
        return ["本步 split=必拆，但缺拆分单"] if policy == "必拆" else []
    sheet = parse_split_sheet(sheet_path)
    errors = split_sheet_ok(sheet, policy)
    routes = sheet.get("routes") or []
    if routes and not ledger_exists:
        errors.append("缺子代理台账：起子代理须先落台账")
        return errors
    for r in routes:
        rt = str(r["route"])
        srecs = [x for x in records
                 if x.get("event") == "start" and str(x.get("route")) == rt]
        drecs = [x for x in records
                 if x.get("event") == "done" and str(x.get("route")) == rt]
        if not srecs:
            errors.append(f"路 {rt} 缺子代理台账 start 记录")
        if not drecs:
            errors.append(f"路 {rt} 缺子代理台账 done 记录")
        elif all(not str(x.get("agent_id") or "").strip() for x in drecs):
            errors.append(f"路 {rt} 缺独立代理来源：子代理台账 done 无 agent_id")
        rcpt = Path(str(st.get("step_dir") or "")) / f"审查回执-{rt}.md"
        if not rcpt.is_file():
            rcpt = Path(str(st.get("step_dir") or "")) / "审查回执.md"
        if not rcpt.is_file() or not rcpt.read_text(encoding="utf-8", errors="replace").strip():
            errors.append(f"路 {rt} 缺回执")
            continue
        for d in drecs:
            recp = str(d.get("receipt") or "").strip()
            if recp:
                rpp = Path(recp)
                if not rpp.is_absolute():
                    rpp = tr / rpp
                try:
                    if rpp.resolve() != rcpt.resolve():
                        errors.append(f"路 {rt} 子代理台账回执与实交回执不符")
                        break
                except Exception:
                    errors.append(f"路 {rt} 子代理台账回执路径打不开")
                    break
    return errors


def planned_outputs(st: dict) -> list[dict]:
    """从本步 D-1-2 的产出文档列取计划落点与指纹，供前步保护用。"""
    step = str(st.get("current_step") or "")
    step_dir = Path(str(st.get("step_dir") or ""))
    p = find_process_doc(step_dir, "D-1-2", step)
    if not p.is_file():
        return []
    t = find_table(parse_tables(read_text(p)), "产出文档")
    if not t:
        return []
    root = Path(str(st.get("task_root") or ""))
    out = []
    for _, cells in t["rows"]:
        raw = row_get(cells, t["header"], "产出文档")
        for v in re.split(r"[、，;；]", raw):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            path = Path(loc["path"]).resolve() if loc else (root / v).resolve()
            if path.is_file():
                out.append({"path": str(path), "fp": sha8(path)})
    return out


def segment_gate(st: dict, data: dict) -> tuple[bool, int, str]:
    """段位置核：段内阻断，段终点放行，登记交接或例外放行，越段开牌。"""
    if not st.get("segment_required"):
        return True, 0, ""
    root = Path(str(st.get("task_root") or ""))
    manifest_path = Path(str(st.get("manifest") or ""))
    if not manifest_path.is_file():
        return False, 2, "段授权核：找不到冻结清单"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return False, 2, "段授权核：冻结清单读不了"
    steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
    seg = st.get("segment") or {}
    if not seg:
        seg, _ = get_segment(root, str(st.get("work_item") or ""))
    if not seg:
        return False, 2, "段授权未签发；先跑 批次管理 开工"
    if str(seg.get("status") or "") != "有效":
        return False, 2, f"段授权状态是 {seg.get('status', '空')}；不推下一卡"
    cursor = first_unpassed(steps, read_progress(root))
    cursor_id = str(cursor.get("id")) if cursor else ""
    current = str(st.get("current_step") or "")
    end_id = str(seg.get("end_step") or "")
    current_i = step_index(manifest, current)
    end_i = step_index(manifest, end_id)
    cur_i = step_index(manifest, cursor_id) if cursor_id else len(steps)
    if current_i < 0 or end_i < 0:
        return False, 2, "段授权或当前步不在清单里"
    pause = registered_pause(root, str(st.get("batch") or ""),
                             str(seg.get("issued_at") or ""))
    if pause:
        stop_event(root, "forced_pause", work_item=st.get("work_item", ""),
                   session=str(data.get("session_id") or ""),
                   turn=int(st.get("turn_seq", 0)), segment=seg.get("id", ""),
                   start_step=seg.get("start_step", ""), end_step=end_id,
                   cursor=cursor_id or current, stop_judge="停",
                   exception=str(pause.get("event") or "例外"),
                   reason=str(pause.get("reason") or "登记过的交接或例外"),
                   release="放行", next_action="搬同一段",
                   evidence=str(pause.get("nonce") or pause.get("ts") or ""))
        return True, 0, ""
    if current_i > end_i:
        stop_event(root, "overrun", work_item=st.get("work_item", ""),
                   session=str(data.get("session_id") or ""),
                   turn=int(st.get("turn_seq", 0)), segment=seg.get("id", ""),
                   start_step=seg.get("start_step", ""), end_step=end_id,
                   cursor=current, stop_judge="越段", exception="无",
                   reason="当前步越过段终点", release="阻断", next_action="停批",
                   evidence=seg.get("nonce", ""))
        open_red_card(root, f"overseg-{seg.get('id', '')}", "越段",
                      f"当前步 {current} 越过段终点 {end_id}",
                      evidence=seg.get("nonce", ""))
        return False, 2, f"越段：当前步 {current} 越过段终点 {end_id}；已开牌，停批。"
    if current_i == end_i:
        stop_event(root, "stop_reached", work_item=st.get("work_item", ""),
                   session=str(data.get("session_id") or ""),
                   turn=int(st.get("turn_seq", 0)), segment=seg.get("id", ""),
                   start_step=seg.get("start_step", ""), end_step=end_id,
                   cursor=cursor_id or current, stop_judge="停",
                   exception="无", reason="到段终点", release="放行",
                   next_action="推停点卡", evidence=seg.get("nonce", ""))
        return True, 0, ""
    last = str(st.get("early_stop_cursor") or "")
    streak = int(st.get("early_stop_streak") or 0)
    if cursor_id and cursor_id == last:
        streak += 1
    else:
        streak = 1
    st["early_stop_streak"] = streak
    st["early_stop_cursor"] = cursor_id
    frozen = streak >= 3
    stop_event(root, "early_stop", work_item=st.get("work_item", ""),
               session=str(data.get("session_id") or ""),
               turn=int(st.get("turn_seq", 0)), segment=seg.get("id", ""),
               start_step=seg.get("start_step", ""), end_step=end_id,
               cursor=cursor_id or current, stop_judge="不停", exception="无",
               reason=f"段内早停第 {streak} 次",
               release="冻结" if frozen else "阻断",
               next_action=f"推步骤卡 {cursor_id}" if cursor_id else "无下一步",
               evidence=seg.get("nonce", ""))
    if frozen:
        st["frozen"] = True
        return False, 2, (f"段内早停连续三次，已冻结；下一张步骤卡：{cursor_id or '无'}。")
    return False, 2, (f"段内不停：下一张步骤卡 {cursor_id or '无'}；"
                      "跑 批次管理 发卡 取卡，不问继续。")



def grade_stop_gate(st: dict, data: dict) -> str:
    """等级停点核：当前步在 stop_set 且未实名确认时发停点卡，返回等待说明；已确认或非停点返回空串。"""
    manifest_path = Path(str(st.get("manifest") or ""))
    manifest = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            manifest = {}
    stop_set = stop_set_from_state(st, manifest)
    cur = str(st.get("current_step") or "")
    if not stop_set or cur not in stop_set:
        return ""
    conf = stop_confirm_recorded(st.get("task_root") or "", cur)
    if conf:
        stop_event(st["task_root"], "stop_signed",
                   work_item=st.get("work_item", ""),
                   session=str(data.get("session_id") or ""),
                   turn=int(st.get("turn_seq", 0)),
                   segment=str((st.get("segment") or {}).get("id") or ""),
                   start_step="", end_step=cur, cursor=cur, stop_judge="签",
                   exception="无", reason="停点已有实名确认", release="放行",
                   next_action="推下一步", evidence=str(conf.get("nonce") or ""))
        return ""
    if str(st.get("model_version") or "") == "4.0":
        return _grade_stop_gate_v4(st, data, manifest, cur)
    step_dir = Path(str(st.get("step_dir") or ""))
    step_dir.mkdir(parents=True, exist_ok=True)
    nonce = str(st.get("stop_card_nonce") or uuid.uuid4().hex[:8])
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    is_final = cur == final_accept_step(manifest)
    typ = "最终验收" if is_final else "中间停点"
    sid = f"S-{cur}"
    card = step_dir / "停点卡.md"
    card.write_text(f"""# 停点卡 {sid}

| 栏目 | 内容 |
|---|---|
| 停点号 | {sid} |
| 位置 | 步 {cur} |
| 类型 | {typ} |
| 等级 | {st.get('grade', '')} |
| 停点判定 | 停 |
| 触发条件 | 本步产出齐并过关 |
| 确认角色 | 确认人 |
| 展示内容 | 本步产出与证据；结果件指纹 |
| 记录落点 | 入口文件、确认事件、停点台账 |
| 授权事件 | {"验收" if is_final else "关口"} |
| nonce | {nonce} |
| 发卡时间 | {now} |

本卡只展示，不推进。确认人答后，用 02-批次管理.py 确认 登记：
```bash
python 00-文档编制工具/05-执行纪律/01-工作脚本/01-命令入口/02-批次管理.py 确认 \\
  --task-root {st.get("task_root", "")} --step-dir {step_dir} --confirmer <姓名> \\
  --kind {"acceptance" if is_final else "gate"} --stop-id {sid} --nonce {nonce} \\
  --artifact <结果件> --answer <原话>
```
""", encoding="utf-8")
    st["card_kind"] = "停点卡"
    st["stop_card_nonce"] = nonce
    st["stop_waiting"] = True
    stop_event(st["task_root"], "stop_card", work_item=st.get("work_item", ""),
               session=str(data.get("session_id") or ""),
               turn=int(st.get("turn_seq", 0)),
               segment=str((st.get("segment") or {}).get("id") or ""),
               start_step="", end_step=cur, cursor=cur, stop_judge="停",
               exception="无", reason=f"{st.get('grade', '')}级停点，等确认人签",
               release="阻断", next_action=f"等签 {sid}",
               evidence=nonce)
    return (f"步 {cur} 是{st.get('grade', '')}级{typ}，已发停点卡 {card}；"
            f"等确认人签，未签不发下一卡。登记命令已写入停点卡。")


def _grade_stop_gate_v4(st: dict, data: dict, manifest: dict, cur: str) -> str:
    """模型 4.0 停点卡：带停点议单指针、议项数、轮次与停点状态，区分待答复、待处置与待签。"""
    from 停点议单 import agenda_path, parse_agenda, render_stop_card

    task_root = str(st.get("task_root") or "")
    step_dir = Path(str(st.get("step_dir") or ""))
    step_dir.mkdir(parents=True, exist_ok=True)
    sid = f"S-{cur}"
    is_final = cur == final_accept_step(manifest)
    typ = str(st.get("stop_type") or ("最终验收" if is_final else "中间停点"))

    # 已在停点等待：不改卡、不换 nonce，只按当前停点状态回报。
    if st.get("card_kind") == "停点卡" and st.get("stop_state"):
        state = str(st.get("stop_state") or "")
        rnd = int(st.get("stop_round") or 1)
        if state == "待处置":
            return (f"停点 {sid} 第 {rnd} 轮答复待处置：主笔按停点议单逐条处置后运行 "
                    f"批次管理 发卡 回送，未闭不发下一卡。")
        if state in ("待答复", "待签"):
            tail = "答复或签字" if state == "待答复" else "签字"
            return (f"停点 {sid} 第 {rnd} 轮（{state}）：已发停点卡，等确认人{tail}，"
                    f"未签不发下一卡。")
        if state == "已签":
            return f"停点 {sid} 已签但确认事件未见：核对确认登记。"

    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    agenda = parse_agenda(agenda_path(step_dir))
    card = step_dir / "停点卡.md"
    card.write_text(render_stop_card(
        task_root=task_root, step_dir=step_dir, step_id=cur, sid=sid, typ=typ,
        grade=str(st.get("grade") or ""), nonce=nonce, now=now, round_no=1,
        state_label="待答复", agenda=agenda), encoding="utf-8")
    st["card_kind"] = "停点卡"
    st["stop_card_nonce"] = nonce
    st["stop_waiting"] = True
    st["stop_state"] = "待答复"
    st["stop_round"] = 1
    st["stop_type"] = typ
    st["stop_agenda_fp"] = str(agenda.get("fp") or "")
    stop_event(task_root, "stop_card", work_item=st.get("work_item", ""),
               session=str(data.get("session_id") or ""),
               turn=int(st.get("turn_seq", 0)),
               segment=str((st.get("segment") or {}).get("id") or ""),
               start_step="", end_step=cur, cursor=cur, stop_judge="停",
               exception="无", reason=f"{st.get('grade', '')}级停点，等确认人答复或签",
               release="阻断", next_action=f"等答复或签 {sid}",
               evidence=nonce, round=1, stop_id=sid,
               agenda_fp=str(agenda.get("fp") or ""),
               agenda_items=len(agenda.get("items") or []))
    return (f"步 {cur} 是{st.get('grade', '')}级{typ}，已发停点卡 {card}；"
            f"等确认人答复或签字，未签不发下一卡。")

def auto_continue_next(st: dict) -> str:
    """本步通过后若还有未过步，返回续跑提示；到末步或清单读不了时返回空串放行。"""
    root = Path(str(st.get("task_root") or ""))
    mp = Path(str(st.get("manifest") or ""))
    if not mp.is_absolute():
        mp = root / mp
    if not mp.is_file():
        return ""
    try:
        manifest = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:
        return ""
    steps = [s for s in manifest.get("steps", [])
             if s.get("id") not in ("Start", "End")]
    nxt = first_unpassed(steps, read_progress(root))
    if not nxt:
        return ""
    nid = str(nxt.get("id") or "")
    if not nid:
        return ""
    batch = str(st.get("batch") or "")
    wi = f"{batch}-{nid}"
    return (f"步 {st.get('current_step', '')} 已过步。下一未过步 {nid} {nxt.get('name', '')} 自动续跑："
            f"直接跑 批次管理 发卡 取卡并推进，不等用户回复；只在最终验收或例外停点停下。\n"
            f"命令：python 00-文档编制工具/05-执行纪律/01-工作脚本/01-命令入口/02-批次管理.py 发卡 "
            f"--task-root \"{root}\" --batch \"{batch}\" --work-item \"{wi}\" --manifest \"{mp}\"")


def legacy_closeout(st: dict, state_path: Path, data: dict) -> int:
    """模型 2.0 旧批收口：行为冻结，只修错不加功能。"""
    st["turn_seq"] = int(st.get("turn_seq", 0)) + 1
    mm = manifest_monitor(st)
    if mm == "开" and st.get("monitor") != "开":
        print("步骤执行清单写开，批次状态写关；先按清单改状态再收工", file=sys.stderr)
        return 2

    step = load_step(st)
    gate = (step or {}).get("gate") or []
    if gate:
        r = run_gate(gate, st)
    else:
        r = run_checks(
            st["step_dir"], mode="strict", ledger=True,
            role="writer", batch=st.get("batch", ""),
            profile=st.get("profile", "doc-authoring"),
        )

    if r.returncode == 0:
        try:
            prof = load_profile(st.get("profile", "doc-authoring"))
        except ValueError as exc:
            print(f"档型不合规：{exc}", file=sys.stderr)
            return 2
        if prof.get("pilot"):
            until = str(prof.get("pilot_until") or "").strip()
            try:
                expired = date.today() > date.fromisoformat(until)
            except ValueError:
                expired = True
            if expired:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print(f"pilot 已过期或未写 pilot_until：{until or '空'}", file=sys.stderr)
                return 2
        cmd29 = [sys.executable,
                 str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"),
                 "时间核对",
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]]
        if st.get("agent_events"):
            cmd29 += ["--pilot", "--reader-events", "--tolerance-minutes", "2"]
        elif prof.get("pilot"):
            cmd29 += ["--pilot", "--require-events", "--tolerance-minutes", "2"]
        elif prof.get("read_id_required"):
            cmd29.append("--require-events")
        if st.get("rework_range") and result_started_before_batch(st):
            cmd29.append("--all-events")
        cmd29.append("--require-ledger-fields")
        if (str(st.get("model_version") or "") == "2.0"
                and not find_process_doc(str(st["step_dir"]), "D-1-3",
                                         str(st.get("current_step") or "")).is_file()):
            rt = subprocess.CompletedProcess(cmd29, 0, "", "")
        else:
            rt = subprocess.run(
                cmd29,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
        if rt.returncode != 0:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            tail = [x for x in (rt.stdout or rt.stderr or "").splitlines() if x.strip()][-8:]
            print("时间核对未过，先改再收工：\n" + "\n".join(tail), file=sys.stderr)
            return 2
        if prof.get("claim_required"):
            step_dir = Path(st["step_dir"])
            arts = [p for p in sorted(step_dir.glob("*.md"))
                    if "断言与引句" in p.read_text(encoding="utf-8", errors="replace")]
            if not arts:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("档型要求断言与引句表，本步产出稿里没有；补写再收工。",
                      file=sys.stderr)
                return 2
            cmd70 = [sys.executable,
                     str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
                     "断言核对", str(arts[0]),
                     "--ledger", str(Path(st["task_root"]) / "取证事件.jsonl")]
            r70 = subprocess.run(cmd70, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=60)
            if r70.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail70 = [x for x in (r70.stdout or r70.stderr or "").splitlines() if x.strip()][-8:]
                print("断言核对未过，先改再收工：\n" + "\n".join(tail70), file=sys.stderr)
                return 2
        receipt = Path(st["step_dir"]) / "语义审查回执.md"
        required = bool(st.get("semantic_review_required"))
        if receipt.is_file() or required:
            if not receipt.is_file():
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("要求语义审查，但缺回执；先补回执再收工。", file=sys.stderr)
                return 2
            pkey = Path(st["step_dir"]) / "语义毒样" / "毒样凭证.json"
            r2 = receipt_check(
                st["step_dir"], st["task_root"],
                require_poison=bool(st.get("semantic_review_required")),
                poison_key=str(pkey) if pkey.is_file() else "",
                poison_dir=str(Path(st["step_dir"]) / "语义毒样"),
                require_evidence=bool(st.get("evidence_required")),
                require_independent=bool(st.get("independent_review_required")),
                allowed_agent_ids=list(st.get("allowed_agent_ids") or []),
            )
            if r2.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                lines = [x for x in (r2.stdout or "").splitlines() if x.strip()][-8:]
                print("语义审查回执未过，先改再收工：\n" + "\n".join(lines),
                      file=sys.stderr)
                return 2
        if st.get("reader_test"):
            title_src = ("" if prof.get("reader_kind") == "body"
                         else str(st.get("reader_source") or ""))
            r_reader = reader_check(st["step_dir"], st["task_root"],
                                    int(st.get("reader_min_routes") or 2),
                                    title_src,
                                    questions=(prof.get("reader_kind") == "body"))
            if r_reader.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (r_reader.stdout or r_reader.stderr or "").splitlines() if x.strip()][-6:]
                print("读者回执未闭合，先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                return 2
            title_step = str(st.get("reader_backfill_step") or "").strip()
            if title_step:
                r_back = backfill_check(st["step_dir"], st["task_root"],
                                        str(st.get("current_step")), title_step,
                                        str(st.get("reader_form_artifact") or ""))
                if r_back.returncode != 0:
                    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                    save(state_path, st)
                    tail = [x for x in (r_back.stdout or r_back.stderr or "").splitlines() if x.strip()][-6:]
                    print("改题未回填，先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                    return 2
        elif st.get("reader_receipt_required"):
            rr = Path(st["step_dir"]) / "读者回执.md"
            if not rr.is_file() or not rr.read_text(encoding="utf-8", errors="replace").strip():
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("展示步缺读者回执：读者回执.md", file=sys.stderr)
                return 2
        split_errors = split_gate(st)
        if split_errors:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            print("子代理闸未闭合：\n" + "\n".join(f"- {e}" for e in split_errors),
                  file=sys.stderr)
            return 2
        tpl = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
        if tpl.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(tpl), "模板核对", st["step_dir"],
                 "--profile", st.get("profile", "doc-authoring"),
                 "--only", "D-1-1,D-1-2", "--mode", "auto"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("模板核对未过，先改再收工：\n" + "\n".join(tail),
                      file=sys.stderr)
                return 2
        contract = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
        if contract.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(contract), "承重件核对",
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"],
                 "--profile", st.get("profile", "doc-authoring")],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("承重件核对未过，先改再收工：\n" + "\n".join(tail),
                      file=sys.stderr)
                return 2
        rule = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"
        if rule.is_file():
            rc = subprocess.run(
                [sys.executable, str(rule), "规则对账"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("规则模型未闭合，先改再收工：\n" + "\n".join(tail),
                      file=sys.stderr)
                return 2
        ex = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
        if ex.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(ex), "范例类型核对", "--task-root", st["task_root"],
                 "--step-dir", st["step_dir"], "--strict"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("范例类型核对未过（缺按类型范例），先改再收工：\n"
                      + "\n".join(tail), file=sys.stderr)
                return 2
        proc = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
        if proc.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(proc), "过程件核对",
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("过程件核对未过（次序、审核指纹或例证），先改再收工：\n"
                      + "\n".join(tail), file=sys.stderr)
                return 2
        newchk = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
        if newchk.is_file():
            cmd79 = [sys.executable, str(newchk), "外部证据核对", "--task-root", st["task_root"],
                     "--step-dir", st["step_dir"]]
            if str(st.get("model_version") or "") == "2.0":
                cmd79.append("--require-external")
            r79 = subprocess.run(cmd79, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=120)
            if r79.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in ((r79.stdout or "") + "\n" + (r79.stderr or "")).splitlines() if x.strip()][-8:]
                print("外部证据与模板核对未过，先改再收工：\n" + "\n".join(tail),
                      file=sys.stderr)
                return 2
        idle = TOOL_DIR / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
        if idle.is_file():
            rc = subprocess.run(
                [sys.executable, str(idle), "空转检出", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in ((rc.stdout or "") + (rc.stderr or "")).splitlines()
                        if x.strip()][-8:]
                print("空转检出未过（同一判读理由超过五成或断点少于冷读），"
                      "先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                return 2
        if str(st.get("current_step") or "") in ("1.9", "3.5", "7.4"):
            sheet = Path(st["step_dir"]) / "审查拆分单.md"
            if not sheet.is_file():
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("关末审查缺拆分单：审查拆分单.md；先立单再起审查",
                      file=sys.stderr)
                return 2
            text_sheet = sheet.read_text(encoding="utf-8", errors="replace")
            routes = [
                ln for ln in text_sheet.splitlines()
                if ln.strip().startswith("| S") or ln.strip().startswith("| A-")
            ]
            receipts = list(Path(st["step_dir"]).glob("*审查回执.md"))
            if len(receipts) < len(routes):
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print(f"关末审查回执不齐：拆 {len(routes)} 路，回执 {len(receipts)} 份",
                      file=sys.stderr)
                return 2
        if st.get("source_lock"):
            probs = source_problems(Path(st["task_root"]))
            if probs:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("依据锁未过，先改再收工：\n" + "\n".join(probs),
                      file=sys.stderr)
                return 2
        rgate = reader_final_gate(st)
        if rgate:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            print("读者终读核验未过：\n" + "\n".join("- " + e for e in rgate),
                  file=sys.stderr)
            return 2
        agate = final_anti_laziness_gate(st)
        if agate:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            print("防偷懒核验未过，先补再收工：\n" + "\n".join("- " + e for e in agate),
                  file=sys.stderr)
            return 2
        set_progress(st["task_root"], str(st.get("current_step")),
                     "passed", batch=st.get("batch", ""),
                     step_dir=st.get("step_dir", ""), run_id=new_run_id(),
                     outputs=planned_outputs(st))
        ok, code, msg = segment_gate(st, data)
        if not ok:
            st["stop_attempts"] = 0
            save(state_path, st)
            print(msg, file=sys.stderr)
            return code
        hold = grade_stop_gate(st, data)
        st["passed"] = True
        st["stop_attempts"] = 0
        save(state_path, st)
        if hold:
            print(hold, file=sys.stderr)
            return 0
        cont = auto_continue_next(st)
        if cont:
            print(cont, file=sys.stderr)
            return 2
        return 0

    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
    if st["stop_attempts"] >= 3:
        st["frozen"] = True
        save(state_path, st)
        print("本步连续三轮闸门未过，已冻结，等人工解冻。", file=sys.stderr)
        return 2

    save(state_path, st)
    fails = [x for x in (r.stdout or "").splitlines() if "[FAIL]" in x][:10]
    if not fails:
        fails = [x for x in (r.stderr or "").splitlines() if x.strip()][:10]
    if not fails:
        fails = [f"闸门退出码 {r.returncode}：{' '.join(map(str, r.args))}"]
    print("本步闸门未过，先改再收工：\n" + "\n".join(fails), file=sys.stderr)
    return 2

def allows_new_batch(model_version: str, legacy_flag: bool = False) -> bool:
    """模型 2.0 不再新开批次；仅显式 legacy 开关放行维护与回归。"""
    return str(model_version or "2.0") != "2.0" or bool(legacy_flag)


def legacy_anchor_ok(guide_path: Path, recorded_anchor: str = "") -> bool:
    """2.0 旧清单指纹与新指南不符时，按步骤表锚兼容。"""
    try:
        cur = step_table_anchor(read_text(guide_path)) or archived_step_table_anchor()
    except Exception:
        return False
    if not cur:
        return False
    if recorded_anchor:
        return recorded_anchor == cur
    sm = step_list_dir(guide_path) / "01-来源清单.json"
    if not sm.is_file():
        return False
    try:
        d = json.loads(sm.read_text(encoding="utf-8"))
    except Exception:
        return False
    old = str((d.get("guide") or {}).get("section_anchor") or "")
    return bool(old and old == cur)


def legacy_read_before_write(task_root: Path, step_dir: Path, step_id: str) -> tuple[str, str] | None:
    """模型 2.0 发布前核：引文定位.md 在且过 证据核对 读据核对；不过返 (code, msg)。"""
    cite = step_dir / "引文定位.md"
    if not cite.is_file():
        return ("read_before_write", "读前于写未过：模型 2.0 缺引文定位.md；先取引句再写")
    r18 = subprocess.run(
        [sys.executable,
         str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
         "读据核对", str(cite), "--task-root", str(task_root), "--require-read-id"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if r18.returncode != 0:
        tail = [x for x in (r18.stdout or "").splitlines() if x.strip()][-6:]
        return ("read_before_write",
                "读前于写未过：引文定位未过 证据核对 读据核对；" + "；".join(tail))
    return None


def legacy_subagent_closeout(mode: str, header: dict, task_root: Path,
                             receipt: Path, text: str, agent_id: str) -> int:
    """模型 2.0 子代理收工旧口径：核路次并记 done 台账。"""
    want = str(header.get("路次") or "单件").strip()
    if mode != "单件":
        m = re.search(r"路次\s*[:：]\s*(\S+)", text)
        if not m:
            print("子代理收工被拦：回执缺路次行", file=sys.stderr)
            return 2
        got = m.group(1).strip()
        if got != want:
            print(f"子代理收工被拦：回执路次 {got} 与提示词 {want} 不符",
                  file=sys.stderr)
            return 2

    ledger = task_root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    Ledger(ledger).append({
        "event": "done",
        "mode": mode or "拆分",
        "route": want,
        "review_class": str(header.get("类别") or header.get("审查类别") or ""),
        "task_root": str(task_root),
        "receipt": str(receipt),
        "agent_id": agent_id,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return 0



def _deny(msg: str) -> int:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def resolve(raw: str, bases: list[Path], must_exist: bool = False) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    for base in bases:
        cand = (Path(base) / raw).resolve()
        if cand.exists():
            return cand
    cand = (Path(bases[0]) / raw).resolve()
    return cand


def task_ok(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    prefixes = ("工作项", "批次", "用户指令", "确认人", "任务单")
    return any(s.startswith(p) and len(s) > len(p) for p in prefixes)


def independent_ok(text: str) -> bool:
    s = (text or "").strip().lower()
    if not s:
        return False
    return not any(n in s for n in ("不独立", "否", "无", "no"))


def ledger_path(root: Path) -> Path:
    p = root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def record(root: Path, mode: str, header: dict, receipt: Path | None,
           target: Path | None, route: str, prompt: str, sid: str) -> None:
    Ledger(ledger_path(root)).append({
        "event": "start",
        "mode": mode,
        "route": route,
        "task_root": str(root),
        "target": str(target) if target else "",
        "receipt": str(receipt) if receipt else "",
        "task": header.get("任务", "") or header.get("授权", ""),
        "output": header.get("产出", ""),
        "independent": header.get("独立", ""),
        "review_class": header.get("类别", "") or header.get("审查类别", ""),
        "round": 模型30.parse_round(header.get("轮次")) or "",
        "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "session": sid,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


def single_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("current_step") or "") in ("1.9", "3.5", "7.4"):
        return _deny("关末审查须走拆分模式；单件只用于非关末审查。"
                    "先立审查拆分单，再按路次起子代理。")

    target_raw = str(header.get("目标") or "").strip()
    receipt_raw = str(header.get("回执") or "").strip()
    task = str(header.get("任务") or header.get("授权") or "").strip()
    indep = str(header.get("独立") or "").strip()
    root_raw = str(header.get("审阅根") or "").strip()

    if not target_raw:
        errors.append("单件缺目标：目标: <文件或目录>")
    if not receipt_raw:
        errors.append("单件缺回执：回执: <路径>")
    if not task:
        errors.append("单件缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("单件任务来源写法不合：以工作项、批次、用户指令或确认人开头")
    if not independent_ok(indep):
        errors.append("单件缺独立声明或声明为否：独立: 是")

    target = resolve(target_raw, [cwd, ROOT]) if target_raw else None
    if target is not None and not target.exists():
        errors.append(f"单件目标打不开：{target_raw}")

    review_root = resolve(root_raw, [cwd, ROOT]) if root_raw else cwd
    receipt = None
    if receipt_raw:
        receipt = resolve(receipt_raw, [review_root, cwd, ROOT])
        if not is_under(receipt, review_root):
            errors.append(f"单件回执不在审阅根内：{receipt}")
        if target is not None and receipt == target:
            errors.append("单件回执不能是被审目标本身")
        if ".git" in receipt.parts:
            errors.append("单件回执不许落在 .git 内")

    if errors:
        return _deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(review_root, "单件", header, receipt, target, "单件", prompt, sid)
    return 0


def split_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    missing = [k for k in ("拆分单", "路次", "回执") if not header.get(k)]
    if missing:
        return _deny("拆分模式缺头：" + "、".join(missing)
                    + "。写成：模式: 拆分 ／ 拆分单: <路径> ／ 路次: <N> ／ 回执: <路径> ／ 任务: <工作项/批次/用户指令>")

    task = str(header.get("任务") or header.get("授权") or "").strip()
    if not task:
        errors.append("拆分缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("拆分任务来源写法不合：以工作项、批次、用户指令或确认人开头")

    task_raw = str(header.get("任务根") or "").strip()
    task_root = resolve(task_raw, [cwd, ROOT]) if task_raw else cwd

    sheet_path = resolve(str(header["拆分单"]), [cwd, task_root, ROOT])
    sheet = parse_split_sheet(sheet_path)
    policy = str(header.get("拆分策略") or "按特征").strip()
    # 每路至少三条检查项；覆盖核对是硬门槛。
    errors += split_sheet_ok(sheet, policy, min_checks=3)

    route = str(header["路次"]).strip()
    routes = {str(r["route"]) for r in sheet.get("routes") or []}
    if route not in routes:
        errors.append(f"路次 {route} 不在拆分单内")

    receipt = resolve(str(header["回执"]), [task_root, cwd, ROOT])
    if not is_under(receipt, task_root):
        errors.append(f"回执路径不在任务根内：{receipt}")

    errors += validate_ranges(sheet, [sheet_path.parent, task_root, cwd, ROOT])

    # 读者路（R-*）只许读读者源；读者源由头部给，不再依赖批次状态。
    reader_source = str(header.get("读者源") or "").strip()
    is_reader_route = route.upper().startswith("R-")
    if is_reader_route:
        if not reader_source:
            errors.append("读者路缺读者源：读者源: <路径>")
        else:
            src = resolve(reader_source, [task_root, cwd, ROOT])
            if not src.is_file():
                errors.append(f"读者源打不开：{reader_source}")
            else:
                for r in sheet.get("routes") or []:
                    for raw, _, _ in range_targets(r.get("ranges", "")):
                        cand = resolve(raw, [sheet_path.parent, task_root, cwd, ROOT])
                        if not cand.is_file():
                            errors.append(f"路 {r['route']} 读入文件打不开：{raw}")
                        elif cand != src:
                            errors.append(f"路 {r['route']} 读入越界：{raw}，读者只许读 {reader_source}")

    if errors:
        return _deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(task_root, "拆分", header, receipt, None, route, prompt, sid)
    return 0

def legacy_card_header(args, step, focus, nonce, now, segment, stop, grade,
                       task_root, model_version, required_rules,
                       required_review_rules, example_for, publish_stages) -> str:
    """模型 2.0 旧卡面：原 12-路由发卡 的 2.0 路由卡。"""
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

开工只读上面输入行段；写产出只走 发布代理 正本；本步五查不过，不发下一步卡。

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

