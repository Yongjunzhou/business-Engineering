#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具前置：PreToolUse 唯一入口，按阶段与工具名分派到首动作锁、子代理闸与写入前查。

分派规则：
- Agent 或 Task：走 04-子代理闸.py。
- 其余工具：先走 07-首动作锁.py；待审查阶段非 Agent/Task 一律拒。
- 首动作锁放行后，Write、Edit、NotebookEdit 与 Bash 再走 01-写入前查.py；其他工具放行。

三只既有脚本原样保留，输出通道与退出码由本脚本原样透传。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WRITE_TOOLS = ("Write", "Edit", "NotebookEdit", "Bash")


def run_script(name: str, payload: str) -> int:
    script = HERE / name
    if not script.is_file():
        print(f"工具前置：分派脚本不存在：{script}", file=sys.stderr)
        return 2
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(
        [sys.executable, str(script)],
        input=payload, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env,
    )
    if r.stdout:
        sys.stdout.write(r.stdout)
        sys.stdout.flush()
    if r.stderr:
        sys.stderr.write(r.stderr)
        sys.stderr.flush()
    return r.returncode


def main() -> int:
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    payload = sys.stdin.read()
    try:
        data = json.loads(payload) if payload.strip() else {}
    except Exception:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool in ("Agent", "Task"):
        return run_script("04-子代理闸.py", payload)
    rc = run_script("07-首动作锁.py", payload)
    if rc != 0:
        return rc
    if tool in WRITE_TOOLS:
        return run_script("01-写入前查.py", payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F6 工具前置：2026-12-16
