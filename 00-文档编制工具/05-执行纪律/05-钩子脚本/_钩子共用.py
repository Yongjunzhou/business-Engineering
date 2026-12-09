#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钩子共用件：找当前批次、路径判定、运行五查。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR / "02-脚本底座"))
from 脚本底座 import ROOT  # noqa: E402


def ensure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def active_state():
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)
    work = root / ".ai-agent" / "work"
    if not work.is_dir():
        return None, None
    candidates = sorted(
        work.rglob("批次状态.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for p in candidates:
        try:
            st = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if st.get("active"):
            return p, st
    return None, None


def marker_state():
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)
    work = root / ".ai-agent" / "work"
    if not work.is_dir():
        return None, None
    candidates = sorted(
        work.rglob("指南执行.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for p in candidates:
        try:
            st = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if st.get("monitor_mode"):
            return p, st
    return None, None


def is_under(path: Path, base: Path) -> bool:
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def run_checks(step_dir: str, mode: str = "strict",
               ledger: bool = False, role: str = "writer",
               batch: str = "", profile: str = "doc-authoring") -> subprocess.CompletedProcess:
    cmd = [
        sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-五查总跑.py"), step_dir,
        "--mode", mode, "--role", role, "--profile", profile,
    ]
    if not ledger:
        cmd.append("--no-ledger")
    if batch:
        cmd += ["--batch", batch]
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except Exception as exc:  # 钩子不许因自身故障卡住会话
        return subprocess.CompletedProcess(cmd, 0, "", str(exc))
