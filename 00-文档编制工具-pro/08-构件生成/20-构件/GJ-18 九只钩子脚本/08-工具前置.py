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
    ev_root = None
    try:
        from _钩子共用 import event_branch
        probe = dict(data, tool_name="__probe__")
        # 工具前置只作分发适配，不持业务状态；事件根由下列分派脚本各自判定
        ev_root = None
    except Exception:
        event_branch = None
    try:
        if tool in ("Agent", "Task"):
            rc = run_hook_script(HERE / "04-子代理闸.py", payload)
        else:
            rc = run_hook_script(HERE / "07-首动作锁.py", payload)
            if rc == 0 and tool in WRITE_TOOLS:
                rc = run_hook_script(HERE / "01-写入前查.py", payload)
        return rc
    except Exception as exc:
        try:
            from _钩子共用 import event_branch as _eb
            import 钩子适配 as _HJ
            r = _HJ.find_event_root(Path(str(data.get("cwd") or ".")))
            if r is not None:
                _HJ.record_hook_error(r, "工具前置", str(data.get("session_id") or ""),
                                      type(exc).__name__, str(exc))
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
# F6 工具前置：2026-12-16
