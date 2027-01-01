#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首动作锁：进入待审查后，PreToolUse 放行 Agent/Task 与只读工具（Read、Glob、Grep）。

其余工具一律拒绝，并给出下一路审查子代理的完整调用参数。
子代理自身调用工具时不锁，由写入前查限制为只许写本路回执；非 4.0 批次、不在待审查阶段或未激活均放行。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-07 步骤卡与提示渲染件"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import event_branch, active_state, deny_pre_tool as deny, read_payload  # noqa: E402
from 脚本底座 import ROOT  # noqa: E402
from 路径登记 import path_of  # noqa: E402
import json  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
from 提示词模型 import mechanism_enabled  # noqa: E402

_READ_SCOPE_FILE = path_of("checks.读件范围")


def _read_scope_violation(data: dict, cwd: Path, sid: str) -> str:
    """机制启用或活动批次期间，主会话读正本区目录拒；路由说明与 05-实现方案放行。"""
    tool = str(data.get("tool_name") or "")
    if tool not in ("Read", "Glob", "Grep"):
        return ""
    if str(data.get("agent_id") or "").strip() or str(data.get("agent_type") or "").strip():
        return ""
    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    active = bool(st and st.get("active"))
    if not active and not mechanism_enabled(sid):
        return ""
    inp = data.get("tool_input") or {}
    raw = str(inp.get("file_path") or inp.get("notebook_path")
              or inp.get("path") or "").strip()
    if not raw:
        return ""
    p = Path(raw)
    if not p.is_absolute():
        p = cwd / p
    try:
        target = p.resolve()
    except Exception:
        return ""
    try:
        cfg = json.loads(_READ_SCOPE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return ""
    for rel in cfg.get("allow_files") or []:
        try:
            if target == (ROOT / str(rel)).resolve():
                return ""
        except Exception:
            continue
    for rel in cfg.get("forbidden_dirs") or []:
        try:
            target.relative_to((ROOT / str(rel)).resolve())
        except ValueError:
            continue
        return ("运行期读件范围：只读路由说明与 05-实现方案、任务根；"
                "01 至 04 设计正本只在构建维护期读，运行期不读。")
    return ""


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    _eb = event_branch(data, '首动作锁')
    if _eb is not None:
        return _eb
    tool = str(data.get("tool_name") or "")
    if tool in ("Agent", "Task"):
        return 0
    if tool in ("Read", "Glob", "Grep"):
        cwd0 = Path(data.get("cwd") or ".").resolve()
        sid0 = str(data.get("session_id") or "")
        msg = _read_scope_violation(data, cwd0, sid0)
        if msg:
            return deny(msg)
        return 0
    if str(data.get("agent_id") or "").strip() or str(data.get("agent_type") or "").strip():
        return 0
    cwd = Path(data.get("cwd") or ".").resolve()
    sid = str(data.get("session_id") or "")
    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if not st or not st.get("active"):
        return 0
    if str(st.get("model_version") or "") != "4.0":
        return 0
    if 公共底座.uses_quality_policy(st) and str(st.get("final_review_phase") or "") == "过程末待修改":
        return 0
    if 公共底座.uses_quality_policy(st) and str(st.get("final_review_phase") or "") == "过程末待复核":
        msg = 公共底座.narrow_recheck_instruction(
            st,
            prefix=(f"首动作锁：批次处于过程末待必改复核，"
                    f"只许调用 Agent 起必改复核子代理；工具 {tool or '未知'} 被拒。"),
            final=True)
        return deny(msg)
    if 公共底座.uses_quality_policy(st) and str(st.get("final_review_phase") or "") == "过程末待审查":
        msg = 公共底座.final_review_instruction(
            st,
            prefix=(f"首动作锁：批次处于过程末待审查，"
                    f"只许调用 Agent 起过程末审核子代理；工具 {tool or '未知'} 被拒。"),
        )
        return deny(msg)
    if str(st.get("phase") or "") == "待复核":
        msg = 公共底座.narrow_recheck_instruction(
            st,
            prefix=(f"首动作锁：步 {st.get('current_step')} 处于待复核，"
                    f"只许调用 Agent 起必改复核子代理；工具 {tool or '未知'} 被拒。"))
        return deny(msg)
    if str(st.get("phase") or "") != "待审查":
        return 0
    msg = 公共底座.next_review_instruction(
        st,
        prefix=(f"首动作锁：步 {st.get('current_step')} 处于待审查，"
                f"只许调用 Agent 起本等级所需类别审查子代理；工具 {tool or '未知'} 被拒。"),
    )
    return deny(msg)


if __name__ == "__main__":
    sys.exit(main())
# F6 首动作锁：2026-12-16
