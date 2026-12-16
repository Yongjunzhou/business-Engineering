#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回合门：本步五查不过，不许收工。

连续三轮不过则冻结、放行，留给人工处置。无活动批次时放行。
"""

from __future__ import annotations

import json
import os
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
sys.path.insert(0, str(TOOL_DIR / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio, marker_state, run_checks  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, atomic_write_text, exempted, find_process_doc, find_table,
    first_unpassed, load_profile, new_run_id, open_red_card, parse_split_sheet,
    parse_tables, read_progress, read_text, resolve_location, row_get,
    set_progress, sha8, split_sheet_ok, step_by_id, stop_event,
    execution_discipline_hash,
)
from 段授权模型 import (  # noqa: E402
    final_accept_step, get_segment, grade_stop_set, registered_pause,
    stop_confirm_recorded, stop_set_from_state, step_index,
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
    """7.4 最终验收前：04 号防偷懒四件 + 06/78/54 强制闸。"""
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
        errors.append("04号防偷懒：缺主张表；先跑 78-主张表锚核.py 骨架并填满")
    if fact is None:
        errors.append("04号防偷懒：缺事实句表；按 D-3-1-14 逐条写断言与来源")
    else:
        r06 = subprocess.run(
            [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "06-事实句表核对.py"),
             str(fact), "--root", str(ROOT)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        if r06.returncode != 0:
            errors.append("06-事实句表核对未过：\n" + _tail(r06))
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
                [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "78-主张表锚核.py"),
                 "核对", "--body", str(body), "--table", str(claim)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120,
            )
            if r78.returncode != 0:
                errors.append("78-主张表锚核未过：\n" + _tail(r78))
    if str(st.get("model_version") or "") == "2.0":
        if claim is not None:
            chk80 = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "80-主张表套话核对.py"
            if chk80.is_file():
                r80 = subprocess.run(
                    [sys.executable, str(chk80), str(claim)],
                    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60,
                )
                if r80.returncode != 0:
                    errors.append("80-主张表套话核对未过：\n" + _tail(r80))
    else:
        d3 = find_process_doc(str(sd), "D-1-3", "7.4")
        if d3.is_file():
            r54 = subprocess.run(
                [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "54-收口五问核对.py"),
                 str(d3), "--task-root", str(root)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if r54.returncode != 0:
                errors.append("54-收口五问核对未过：\n" + _tail(r54))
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
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
           step_dir, "--task-root", task_root]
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
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "34-读者回执核对.py"),
           step_dir, "--task-root", task_root, "--min-routes", str(min_routes),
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
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "35-改题回填核对.py"),
           str(d3), "--task-root", task_root, "--title-step", title_step]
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
        return False, 2, "段授权未签发；先跑 11-批次开工.py"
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
                      "跑 12 取卡，不问继续。")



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

本卡只展示，不推进。确认人答后，用 37-确认登记.py 登记：
```bash
python 00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/37-确认登记.py \\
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
            f"直接跑 12-路由发卡.py 取卡并推进，不等用户回复；只在最终验收或例外停点停下。\n"
            f"命令：python 00-文档编制工具/05-执行纪律/01-工作脚本/02-开工发卡/12-路由发卡.py "
            f"--task-root \"{root}\" --batch \"{batch}\" --work-item \"{wi}\" --manifest \"{mp}\"")


def v3_closeout(st: dict, state_path: Path, data: dict) -> int:
    """模型 3.0 收工门：按六阶段推进；读迹、机械关、拆分方案、两类回执与轮次逐关核。"""
    task_root = Path(str(st.get("task_root") or ""))
    step_dir = Path(str(st.get("step_dir") or ""))
    step = str(st.get("current_step") or "")
    phase = str(st.get("phase") or "待读依据")

    def review_round_limit(st: dict) -> int:
        """按质量等级定独立审查轮次：良好 1 轮，优秀 2 轮，优加 3 轮；其余按 3 轮。"""
        grade = str(st.get("grade") or "").strip()
        return {"良好": 1, "优秀": 2, "优加": 3}.get(grade, 3)

    limit = review_round_limit(st)

    def block(msg: str) -> int:
        st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
        save(state_path, st)
        print(msg, file=sys.stderr)
        return 2

    def allow(msg: str = "") -> int:
        save(state_path, st)
        if msg:
            print(msg, file=sys.stderr)
        return 0

    def send_next_card() -> int:
        """过步后发下一步卡；到末步或清单读不了时退回续跑提示或放行。"""
        mp = Path(str(st.get("manifest") or ""))
        if not mp.is_absolute():
            mp = task_root / mp
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
        except Exception:
            manifest = {}
        steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
        nxt = first_unpassed(steps, read_progress(task_root)) if steps else None
        if nxt:
            wi = f"{st.get('batch', '')}-{nxt.get('id', '')}"
            cmd = [sys.executable,
                   str(TOOL_DIR / "01-工作脚本" / "02-开工发卡" / "12-路由发卡.py"),
                   "--task-root", str(task_root), "--batch", str(st.get("batch", "")),
                   "--work-item", wi, "--manifest", str(mp)]
            env = dict(os.environ)
            env["CLAUDE_CODE_SESSION_ID"] = str(data.get("session_id") or "")
            try:
                cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", env=env, timeout=120)
                if cp.returncode == 0:
                    print("已自动发下一步卡：\n" + (cp.stdout or "").strip(), file=sys.stderr)
                    return 2
                print("自动发卡失败：\n" + ((cp.stdout or "") + (cp.stderr or "")).strip()[-400:],
                      file=sys.stderr)
            except Exception as exc:
                print(f"自动发卡未跑：{exc}", file=sys.stderr)
            return 2
        cont = auto_continue_next(st)
        if cont:
            print(cont, file=sys.stderr)
            return 2
        return 0

    card = step_dir / "路由卡.md"
    if not card.is_file():
        return block(f"步 {step} 缺路由卡；先按 11/12 发卡")
    if "本步产出将接受独立审查" not in read_text(card):
        return block(f"步 {step} 路由卡缺「本步产出将接受独立审查」栏；按 00 号附录 E.6 重发步骤卡")

    if phase == "已通过":
        cont = auto_continue_next(st)
        if cont:
            print(cont, file=sys.stderr)
            return 2
        return 0

    if phase == "冻结升级":
        print(f"步 {step} 已冻结升级：审查轮次达上限后仍有必改项；交确认人裁定接受挂账、重做或降级。",
              file=sys.stderr)
        return 0

    if phase not in ("待读依据", "可产出", "待审查", "待修改"):
        return block(f"步 {step} 阶段写法不合：{phase}；应为 待读依据/可产出/待审查/待修改/已通过/冻结升级")

    if phase in ("待读依据", "可产出"):
        res = 模型30.check_read_gate(st)
        if not res.get("ok"):
            return block(f"步 {step} 必读依据读迹未齐：\n"
                         + 模型30.format_read_missing(res)
                         + "\n先按路由卡必读依据清单用 15-取证工具 取引句留读迹与 read_id，"
                           "写研读记录后再收工。")
        if phase == "待读依据":
            st["phase"] = "可产出"
            st["read_requirements"] = 模型30.read_requirements_summary(st)
            return allow(f"步 {step} 必读依据读迹与研读记录齐；阶段转 可产出。")

    if phase in ("可产出", "待修改"):
        r = run_checks(str(step_dir), mode="strict", ledger=True, role="writer",
                       batch=str(st.get("batch") or ""),
                       profile=str(st.get("profile") or "doc-authoring"))
        if r.returncode != 0:
            tail = [x for x in (r.stdout or r.stderr or "").splitlines() if x.strip()][-8:]
            return block("步 %s 五查未过，先改再收工：\n%s" % (step, "\n".join(tail)))
        plan = 模型30.review_plan_path(st)
        if plan is None:
            return block(f"步 {step} 缺审查拆分方案（模板 D-5-5）；先写审查拆分方案并随快照冻结再收工。")
        perr = 模型30.validate_review_plan(st)
        if perr:
            return block(f"步 {step} 审查拆分方案未过：\n- " + "\n- ".join(perr))
        limit = review_round_limit(st)
        if phase == "待修改":
            reason = str(st.get("rework_reason") or "")
            at_cap = int(st.get("review_round") or 0) >= limit
            if at_cap and reason != "快照失效":
                # 达本等级审查轮次上限：须按回执修改审核问题、冻结快照已变、
                # 修改处置表逐条覆盖本轮必改项，修改完成后进入下一阶段，不再复审。
                items = st.get("rework_items") or 模型30.cap_rework_items(st)
                if not items:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "但未找到本轮必改项记录；不能按上限放行。")
                prev_fp = str(st.get("rework_from_fp") or st.get("snapshot_fp") or "")
                cur_fp = 模型30.compute_snapshot_fp(st)
                if prev_fp and cur_fp == prev_fp:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "冻结快照未变化：未见按回执修改审核问题；"
                                 "修改产出或生成说明并写修改处置表后再收工。")
                rerr = 模型30.validate_cap_rework(st, items)
                if rerr:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "修改处置表未过：\n- " + "\n- ".join(rerr))
                set_progress(str(task_root), step, "passed",
                             batch=str(st.get("batch") or ""), step_dir=str(step_dir),
                             run_id=new_run_id(), outputs=planned_outputs(st))
                rp = 模型30.rework_table_path(step_dir)
                st["phase"] = "已通过"
                st["passed"] = True
                st["stop_attempts"] = 0
                st["cap_closure"] = {
                    "round": int(st.get("review_round") or 0),
                    "items": len(items),
                    "rework_table": str(rp) if rp else "",
                    "from_fp": prev_fp,
                    "to_fp": cur_fp,
                }
                for k in ("rework_reason", "rework_from_fp", "rework_round", "rework_items"):
                    st.pop(k, None)
                save(state_path, st)
                hold = grade_stop_gate(st, data)
                if hold:
                    print(hold, file=sys.stderr)
                    return 0
                print(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                      f"已按回执修改审核问题（{len(items)} 项）并附修改处置表，进入下一阶段。",
                      file=sys.stderr)
                return send_next_card()
            next_round = int(st.get("review_round") or 1) + 1
        else:
            next_round = max(1, int(st.get("review_round") or 0))
        round_problem = 模型30.plan_round_problem(st, next_round)
        if round_problem:
            return block(f"步 {step} {round_problem}")
        st["review_round"] = next_round
        st["snapshot_fp"] = 模型30.compute_snapshot_fp(st)
        st["review_plan"] = str(plan)
        st["phase"] = "待审查"
        for k in ("rework_reason", "rework_from_fp", "rework_round", "rework_items"):
            st.pop(k, None)
        save(state_path, st)
        return block(模型30.next_review_instruction(
            st,
            prefix=(f"步 {step} 机械关已过，冻结快照 {st['snapshot_fp']}，"
                    f"进入待审查（第 {st['review_round']} 轮）。")))

    if phase == "待审查":
        if st.get("snapshot_fp") and st["snapshot_fp"] != 模型30.compute_snapshot_fp(st):
            st["phase"] = "待修改"
            st["rework_reason"] = "快照失效"
            st["rework_from_fp"] = st.get("snapshot_fp", "")
            return block(f"步 {step} 冻结快照与现行产出或生成说明不符：审查期间改动过产出；"
                         "旧回执作废，回待修改重冻再审。")
        summary = 模型30.review_closure(st)
        if summary["plan_errors"]:
            return block(f"步 {step} 审查未闭合，拆分方案未过：\n- "
                         + "\n- ".join(summary["plan_errors"]))
        if summary["pending"]:
            lines = []
            for s in summary["pending"]:
                lines.append(f"- {s['route']}（{s['class']}）：{'；'.join(s['problems'])}")
            return block(f"步 {step} 待审查未闭合：\n" + "\n".join(lines) + "\n"
                         + 模型30.next_review_instruction(st))
        if summary["fails"]:
            detail = "\n".join(
                f"- {s['route']}（{s['class']}）：{'；'.join(s['problems'])}"
                for s in summary["fails"])
            st["phase"] = "待修改"
            st["rework_reason"] = "审查必改"
            st["rework_from_fp"] = st.get("snapshot_fp", "")
            st["rework_round"] = int(st.get("review_round") or 1)
            st["rework_items"] = 模型30.cap_rework_items(st)
            if int(st.get("review_round") or 1) >= limit:
                save(state_path, st)
                nitems = len(st["rework_items"])
                return block(f"步 {step} 第 {st.get('review_round')} 轮审查有不合格或必改项：\n"
                             + detail
                             + f"\n达本等级审查轮次上限（{limit} 轮），转待修改；按回执逐条修改审核问题"
                               f"（必改项 {nitems} 项），写修改处置表，收工核过即进入下一阶段，不再复审。")
            save(state_path, st)
            return block(f"步 {step} 审查有不合格或必改项，转待修改：\n" + detail
                         + "\n按回执修改并同步生成说明，重跑机械关后收工进入下一轮复审。")
        if not summary["closed"]:
            return block(f"步 {step} 审查未闭合：缺路或无有效回执。\n"
                         + 模型30.next_review_instruction(st))
        set_progress(str(task_root), step, "passed",
                     batch=str(st.get("batch") or ""), step_dir=str(step_dir),
                     run_id=new_run_id(), outputs=planned_outputs(st))
        st["phase"] = "已通过"
        st["passed"] = True
        st["final_receipts"] = summary["receipts"]
        st["stop_attempts"] = 0
        for k in ("rework_reason", "rework_from_fp", "rework_round", "rework_items"):
            st.pop(k, None)
        save(state_path, st)
        hold = grade_stop_gate(st, data)
        if hold:
            print(hold, file=sys.stderr)
            return 0
        return send_next_card()
    return 0


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if not data:
        print("收工检查未接钩子输入（cwd、session_id）；本次结果不作收工凭证。",
              file=sys.stderr)
        return 3
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()
    sid = str(data.get("session_id") or "").strip()
    state_path, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if not st:
        mp, _ = marker_state(anchor=cwd, session_id=sid)
        if mp:
            print("作业指南已开工但批次未激活；先跑 11-批次开工.py", file=sys.stderr)
            return 2
        if exempted(cwd):
            return 0
        task_root = task_root_from(cwd)
        if task_root and not (task_root / "批次状态.json").is_file():
            print("有入口文件但无活动批次；先跑 11-批次开工.py；"
                  "要按次豁免，请确认人答同意、好、OK 或继续。", file=sys.stderr)
            return 2
        return 0

    if st.get("exec_hash") and execution_discipline_hash() != str(st.get("exec_hash")):
        print("执行纪律文件哈希已变：冻结值不符，收工拒；停批等确认人", file=sys.stderr)
        return 2
    if str(st.get("model_version") or "") == "3.0":
        return v3_closeout(st, state_path, data)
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
                 str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "29-时间核对.py"),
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
                     str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "70-断言核对.py"),
                     str(arts[0]),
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
        tpl = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "03-模板核对.py"
        if tpl.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(tpl), st["step_dir"],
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
        contract = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "33-承重件核对.py"
        if contract.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(contract),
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
        rule = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "60-规则对账.py"
        if rule.is_file():
            rc = subprocess.run(
                [sys.executable, str(rule)],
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
        ex = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "67-范例类型核对.py"
        if ex.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(ex), "--task-root", st["task_root"],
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
        proc = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "65-过程件核对.py"
        if proc.is_file() and str(st.get("model_version") or "") != "2.0":
            rc = subprocess.run(
                [sys.executable, str(proc),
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
        newchk = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "79-外部证据与模板核对.py"
        if newchk.is_file():
            cmd79 = [sys.executable, str(newchk), "--task-root", st["task_root"],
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
        idle = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "66-空转检出.py"
        if idle.is_file():
            rc = subprocess.run(
                [sys.executable, str(idle), st["step_dir"]],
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


if __name__ == "__main__":
    sys.exit(main())
# F2 段位置核：2026-12-14 定稿
