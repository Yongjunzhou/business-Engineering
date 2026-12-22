#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钩子共用件：载荷读取、找当前批次、路径判定、运行五查、统一输出。

批次按三重锚定取：目标路径最近的任务根、当前会话归属、全仓唯一无主批次。
不按修改时间取最新，多会话并行时各认各的。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TOOL_DIR / "10-运行程序" / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    active_state as _active_state,
    is_under,
    marker_at,
    marker_for_session,
    owner_session,
    run_checks,
    state_at,
)


def ensure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def read_payload() -> dict:
    """读全部标准输入并解析为 JSON 字典；空或坏载荷返回空字典。"""
    ensure_stdio()
    try:
        raw = sys.stdin.read()
    except Exception:
        return {}
    if not str(raw or "").strip():
        return {}
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def deny_pre_tool(msg: str) -> int:
    """PreToolUse 拒绝：JSON 给 harness，同时交退出码 2。"""
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def deny_stderr(msg: str) -> int:
    """写入门拒绝：提示写标准错误，退出码 2。"""
    print(msg, file=sys.stderr)
    return 2


def run_hook_script(script: Path, payload: str) -> int:
    """以子进程转发载荷到下一只钩子脚本，原样透传输出与退出码。"""
    if not script.is_file():
        print(f"工具前置：分派脚本不存在：{script}", file=sys.stderr)
        return 2
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(
            [sys.executable, str(script)],
            input=payload, capture_output=True, text=True,
            encoding="utf-8", errors="replace", env=env, timeout=300,
        )
    except Exception as exc:
        print(f"工具前置：分派脚本运行失败：{script}：{exc}", file=sys.stderr)
        return 2
    if r.stdout:
        sys.stdout.write(r.stdout)
        sys.stdout.flush()
    if r.stderr:
        sys.stderr.write(r.stderr)
        sys.stderr.flush()
    return r.returncode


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
