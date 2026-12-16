#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首动作锁：模型 3.0 进入待审查后，PreToolUse 只放行 Agent/Task。

其余工具一律拒绝，并给出下一路审查子代理的完整调用参数。
子代理自身调用工具时不锁；非 3.0 批次、不在待审查阶段或未激活均放行。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio  # noqa: E402
import 模型30  # noqa: E402


def deny(msg: str) -> int:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool in ("Agent", "Task"):
        return 0
    if str(data.get("agent_id") or "").strip() or str(data.get("agent_type") or "").strip():
        return 0
    cwd = Path(data.get("cwd") or ".").resolve()
    sid = str(data.get("session_id") or "")
    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if not st or not st.get("active"):
        return 0
    if str(st.get("model_version") or "") != "3.0":
        return 0
    if str(st.get("phase") or "") != "待审查":
        return 0
    msg = 模型30.next_review_instruction(
        st,
        prefix=(f"首动作锁：步 {st.get('current_step')} 处于待审查，"
                f"只许调用 Agent 起两类审查子代理；工具 {tool or '未知'} 被拒。"),
    )
    return deny(msg)


if __name__ == "__main__":
    sys.exit(main())
# F6 首动作锁：2026-12-16
