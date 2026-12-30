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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import ensure_stdio, run_hook_script  # noqa: E402

HERE = Path(__file__).resolve().parent
WRITE_TOOLS = ("Write", "Edit", "NotebookEdit", "Bash")


def main() -> int:
    ensure_stdio()
    payload = sys.stdin.read()
    try:
        data = json.loads(payload) if payload.strip() else {}
    except Exception:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool in ("Agent", "Task"):
        return run_hook_script(HERE / "04-子代理闸.py", payload)
    rc = run_hook_script(HERE / "07-首动作锁.py", payload)
    if rc != 0:
        return rc
    if tool in WRITE_TOOLS:
        return run_hook_script(HERE / "01-写入前查.py", payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F6 工具前置：2026-12-16
