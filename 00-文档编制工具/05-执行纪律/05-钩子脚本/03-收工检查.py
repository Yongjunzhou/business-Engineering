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
import sys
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
)
from 段授权模型 import get_segment, registered_pause, step_index  # noqa: E402
from 来源锁 import source_problems  # noqa: E402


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
    ledger_path = Path(st.get("task_root", "")) / "子代理台账.jsonl"
    records = []
    if ledger_path.is_file():
        for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if str(rec.get("step")) == str(st.get("current_step")):
                records.append(rec)
    starts = [r for r in records if r.get("event") == "start"]
    raw = str(st.get("split_sheet") or (starts[-1].get("split_sheet") if starts else ""))
    sheet_path = Path(raw) if raw else None
    if not sheet_path or not sheet_path.is_file():
        return ["本步 split=必拆，但缺拆分单"] if policy == "必拆" else []
    sheet = parse_split_sheet(sheet_path)
    errors = split_sheet_ok(sheet, policy)
    done = {str(r.get("route")) for r in records if r.get("event") == "done"}
    for r in sheet.get("routes") or []:
        if str(r["route"]) not in done:
            errors.append(f"路 {r['route']} 缺回执")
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
        open_red_card(root, f"overseg-{seg.get('id', '')}", "红线5 跳过关口",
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
        if st.get("monitor_mode"):
            monitor = TOOL_DIR / "01-工作脚本" / "04-收口交付" / "17-偷懒监视.py"
            r3 = subprocess.run(
                [sys.executable, str(monitor), "检查",
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120,
            )
            if r3.returncode == 2:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (r3.stdout or "").splitlines() if x.strip()][-4:]
                print("偷懒监视红灯，先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                return 2
        split_errors = split_gate(st)
        if split_errors:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            print("子代理闸未闭合：\n" + "\n".join(f"- {e}" for e in split_errors),
                  file=sys.stderr)
            return 2
        if st.get("stage_exit"):
            cmd = [sys.executable,
                   str(TOOL_DIR / "01-工作脚本" / "04-收口交付" / "17-偷懒监视.py"),
                   "出口", "--task-root", st["task_root"],
                   "--stage", str(st["stage_exit"])]
            for key, flag in (("exit_file", "--exit-file"),
                              ("record", "--record"), ("plan", "--plan")):
                if st.get(key):
                    cmd += [flag, str(st[key])]
            r4 = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120,
            )
            if r4.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (r4.stdout or "").splitlines() if x.strip()][-8:]
                print("阶段出口未闭合：\n" + "\n".join(tail), file=sys.stderr)
                return 2
        tpl = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "03-模板核对.py"
        if tpl.is_file():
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
        if contract.is_file():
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
        cls = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "57-判断分类核对.py"
        if cls.is_file():
            rc = subprocess.run(
                [sys.executable, str(cls), "步",
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("判断分类核对未过（红线 7：判断件报成机械件），先改再收工：\n"
                      + "\n".join(tail), file=sys.stderr)
                return 2
        if str(st.get("current_step") or "") == "7.4":
            decl = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "59-完成声明核对.py"
            if decl.is_file():
                rc = subprocess.run(
                    [sys.executable, str(decl),
                     "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60,
                )
                if rc.returncode != 0:
                    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                    save(state_path, st)
                    tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                    print("完成声明核对未过（红线 6：假称完成或缺实名记录），"
                          "先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                    return 2
            stage = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "61-阶段不适用核对.py"
            if stage.is_file():
                rc = subprocess.run(
                    [sys.executable, str(stage),
                     "--task-root", st["task_root"]],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60,
                )
                if rc.returncode != 0:
                    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                    save(state_path, st)
                    tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                    print("阶段不适用核对未过（红线 5：缺阶或未写不适用理由），"
                          "先改再收工：\n" + "\n".join(tail), file=sys.stderr)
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
        disp = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "62-展示覆盖核对.py"
        if disp.is_file():
            rc = subprocess.run(
                [sys.executable, str(disp),
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("展示覆盖核对未过（红线 4：展示缺件或汇总替代），"
                      "先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                return 2
        ex = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "67-范例类型核对.py"
        if ex.is_file():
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
        chat = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "63-对话正文核对.py"
        if chat.is_file():
            tp = str(data.get("transcript_path") or data.get("agent_transcript_path") or "")
            rc = subprocess.run(
                [sys.executable, str(chat), "--transcript", tp,
                 "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60,
            )
            if rc.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                tail = [x for x in (rc.stdout or "").splitlines() if x.strip()][-8:]
                print("对话正文核对未过（红线 4：正文只在对话里），"
                      "先改再收工：\n" + "\n".join(tail), file=sys.stderr)
                return 2
        proc = TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "65-过程件核对.py"
        if proc.is_file():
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
        if st.get("write_precheck"):
            for tool in ("72-改动实质核对.py", "73-分支覆盖核对.py"):
                cmd = [
                    sys.executable,
                    str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / tool),
                    "--task-root", st["task_root"], "--step-dir", st["step_dir"],
                    "--step", str(st.get("current_step")),
                ]
                rp = subprocess.run(cmd, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace",
                                    timeout=120)
                if rp.returncode != 0:
                    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                    save(state_path, st)
                    tail = [x for x in (rp.stdout or rp.stderr or "").splitlines()
                            if x.strip()][-8:]
                    print(f"{tool} 未过，先改再收工：\n" + "\n".join(tail),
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
        st["passed"] = True
        st["stop_attempts"] = 0
        save(state_path, st)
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
