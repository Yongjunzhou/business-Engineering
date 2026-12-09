#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回合门：本步五查不过，不许收工。

连续三轮不过则冻结、放行，留给人工处置。无活动批次时放行。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import active_state, ensure_stdio, marker_state, run_checks  # noqa: E402

TOOL_DIR = Path(__file__).resolve().parents[1]


def receipt_check(step_dir: str, task_root: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL_DIR / "01-工作脚本" / "04-回执核对.py"),
         step_dir, "--task-root", task_root],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )


def save(path: Path, st: dict) -> None:
    path.write_text(json.dumps(st, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def main() -> int:
    ensure_stdio()
    state_path, st = active_state()
    if not st:
        mp, marker = marker_state()
        if marker:
            print("作业指南已开工但批次未激活；先跑 11-批次开工.py", file=sys.stderr)
            return 2
        return 0

    r = run_checks(
        st["step_dir"], mode="strict", ledger=True,
        role="writer", batch=st.get("batch", ""),
        profile=st.get("profile", "doc-authoring"),
    )

    if r.returncode == 0:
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
        monitor = TOOL_DIR / "01-工作脚本" / "17-偷懒监视.py"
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
        st["passed"] = True
        st["stop_attempts"] = 0
        save(state_path, st)
        return 0

    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
    if st["stop_attempts"] >= 3:
        st["frozen"] = True
        save(state_path, st)
        print("本步连续三轮五查未过，已冻结，等人工解冻。", file=sys.stderr)
        return 2

    save(state_path, st)
    fails = [x for x in (r.stdout or "").splitlines() if "[FAIL]" in x][:10]
    print("本步五查未过，先改再收工：\n" + "\n".join(fails), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
