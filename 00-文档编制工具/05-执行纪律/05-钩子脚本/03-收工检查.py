#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回合门：本步五查不过，不许收工。

连续三轮不过则冻结、放行，留给人工处置。无活动批次时放行。
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(TOOL_DIR / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio, is_under, marker_state, run_checks  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, exempted, new_run_id, parse_split_sheet, set_progress,
    split_sheet_ok, step_by_id,
)


def receipt_check(step_dir: str, task_root: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
         step_dir, "--task-root", task_root],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )


def save(path: Path, st: dict) -> None:
    path.write_text(json.dumps(st, ensure_ascii=False, indent=2),
                    encoding="utf-8")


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


def latest_task_root() -> Path | None:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or TOOL_DIR.parents[1])
    work = root / ".ai-agent" / "work"
    if not work.is_dir():
        return None
    entries = sorted(work.rglob("00-入口文件.md"),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    if entries:
        p = entries[0]
        return p.parent.parent if p.parent.name == "10-入口" else p.parent
    lists = sorted(work.rglob("停点动作清单.md"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for p in lists:
        if "测试" not in p.parts:
            return p.parent.parent if p.parent.name == "90-停点清单" else p.parent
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


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        # 因上一次拦截而续跑的再次停止不再重判，防两会话共用活动批次时互锁；
        # 每回合第一次停止仍过闸。
        return 0
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()
    state_path, st = active_state()
    if not st:
        mp, marker = marker_state()
        if marker:
            print("作业指南已开工但批次未激活；先跑 11-批次开工.py", file=sys.stderr)
            return 2
        if exempted(cwd):
            return 0
        task_root = latest_task_root()
        if (task_root and is_under(cwd, task_root)
                and ((task_root / "10-入口" / "00-入口文件.md").is_file()
                     or (task_root / "入口文件.md").is_file())):
            print("有入口文件但无活动批次；先跑 11-批次开工.py；"
                  "要按次豁免，请确认人答同意、好、OK 或继续。", file=sys.stderr)
            return 2
        if task_root:
            r = subprocess.run(
                [sys.executable, str(TOOL_DIR / "01-工作脚本" / "04-收口交付" / "17-偷懒监视.py"),
                 "检查", "--task-root", str(task_root)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120,
            )
            tail = [x for x in (r.stdout or "").splitlines() if x.strip()][-1:]
            if tail:
                print("默认监视：" + tail[0])
        return 0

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
        rt = subprocess.run(
            [sys.executable,
             str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "29-时间核对.py"),
             "--task-root", st["task_root"], "--step-dir", st["step_dir"]],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        if rt.returncode != 0:
            st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
            save(state_path, st)
            tail = [x for x in (rt.stdout or rt.stderr or "").splitlines() if x.strip()][-8:]
            print("时间核对未过，先改再收工：\n" + "\n".join(tail), file=sys.stderr)
            return 2
        receipt = Path(st["step_dir"]) / "语义审查回执.md"
        required = bool(st.get("semantic_review_required"))
        if receipt.is_file() or required:
            if not receipt.is_file():
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                print("要求语义审查，但缺回执；先补回执再收工。", file=sys.stderr)
                return 2
            r2 = receipt_check(st["step_dir"], st["task_root"])
            if r2.returncode != 0:
                st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
                save(state_path, st)
                lines = [x for x in (r2.stdout or "").splitlines() if x.strip()][-8:]
                print("语义审查回执未过，先改再收工：\n" + "\n".join(lines),
                      file=sys.stderr)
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
        st["passed"] = True
        st["stop_attempts"] = 0
        save(state_path, st)
        set_progress(st["task_root"], str(st.get("current_step")),
                     "passed", batch=st.get("batch", ""),
                     step_dir=st.get("step_dir", ""), run_id=new_run_id())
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
