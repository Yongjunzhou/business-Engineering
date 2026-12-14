#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钩子共用件：找当前批次、路径判定、运行五查。

批次按三重锚定取：目标路径最近的任务根、当前会话归属、全仓唯一无主批次。
不按修改时间取最新，多会话并行时各认各的。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    active_state as _active_state,
    is_under,
    marker_at,
    marker_for_session,
    owner_session,
    session_id as current_session,
    state_at,
)


def ensure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def active_state(anchor=None, session_id: str = "", fallback_single: bool = True):
    return _active_state(anchor=anchor, session_id=session_id,
                         fallback_single=fallback_single)


def marker_state(anchor=None, session_id: str = ""):
    if anchor is not None:
        p, m = marker_at(anchor)
        if p:
            return p, m
    if session_id:
        return marker_for_session(session_id)
    return None, None


def run_checks(step_dir: str, mode: str = "strict",
               ledger: bool = False, role: str = "writer",
               batch: str = "", profile: str = "doc-authoring",
               timeout: float = 60) -> subprocess.CompletedProcess:
    cmd = [
        sys.executable,
        str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py"),
        step_dir, "--mode", mode, "--role", role, "--profile", profile,
    ]
    if not ledger:
        cmd.append("--no-ledger")
    if batch:
        cmd += ["--batch", batch]
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except Exception as exc:  # 钩子不许因自身故障卡住会话
        return subprocess.CompletedProcess(cmd, 0, "", str(exc))
