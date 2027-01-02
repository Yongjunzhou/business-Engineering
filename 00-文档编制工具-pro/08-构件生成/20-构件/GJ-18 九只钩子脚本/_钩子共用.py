#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钩子共用件：载荷读取、找当前批次、路径判定、运行五查、统一输出。

批次按三重锚定取：目标路径最近的任务根、当前会话归属、全仓唯一无主批次。
不按修改时间取最新，多会话并行时各认各的。
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    ROOT,
    active_state as _active_state,
    is_under,
    marker_at,
    marker_for_session,
    owner_session,
    run_checks,
    state_at,
)

PREWRITE_FILE = ROOT / ".ai-agent" / "work" / ".运行态" / "写入前态.json"


def _prewrite_load() -> dict:
    try:
        if PREWRITE_FILE.is_file():
            d = json.loads(PREWRITE_FILE.read_text(encoding="utf-8", errors="replace"))
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


def remember_prewrite(target: Path, sid: str, tool: str = "") -> None:
    """写入前查记写前指纹，供写入后查写入事件的 prev_fp。"""
    try:
        t = Path(target).resolve()
        fp = (hashlib.sha256(t.read_bytes()).hexdigest()[:8] if t.is_file() else "")
        d = _prewrite_load()
        d[f"{sid}|{t}"] = {"fp": fp, "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
                           "tool": tool}
        PREWRITE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PREWRITE_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    except Exception:
        pass


def pop_prewrite(target: Path, sid: str) -> dict | None:
    try:
        t = Path(target).resolve()
        key = f"{sid}|{t}"
        d = _prewrite_load()
        rec = d.pop(key, None)
        PREWRITE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PREWRITE_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        return rec if isinstance(rec, dict) else None
    except Exception:
        return None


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

def switched_root(anc) -> bool:
    """按已过切换门判任务根：事件日志含新核开工事件才算已切换；已导入未切换与已退回旧核按旧路。"""
    import json as _json
    p = Path(anc) / "事件日志.jsonl"
    if not p.is_file():
        return False
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                ev = _json.loads(line)
            except Exception:
                continue
            if isinstance(ev, dict) and ev.get("type") == "开工":
                return True
    except OSError:
        return False
    return False


def event_branch(data: dict, hook_name: str):
    """新核任务根薄适配分支：任务根已过切换门时经 GJ-40 薄适配处理，返回退出码；未切换返回 None。"""
    if not isinstance(data, dict) or not data:
        return None
    cands = []
    inp = data.get("tool_input") or {}
    if data.get("task_root"):
        cands.append(str(data.get("task_root")))
    for k in ("file_path", "notebook_path", "path"):
        v = inp.get(k)
        if v:
            cands.append(str(Path(str(v)).parent))
    if data.get("cwd"):
        cands.append(str(data.get("cwd")))
    root = None
    for c in cands:
        try:
            cur = Path(c).resolve()
            if cur.is_file():
                cur = cur.parent
        except Exception:
            continue
        for anc in [cur] + list(cur.parents):
            try:
                if switched_root(anc):
                    root = anc
                    break
            except OSError:
                continue
        if root is not None:
            break
    if root is None:
        return None
    try:
        gp = Path(__file__).resolve().parents[1] / "GJ-40 薄钩子适配脚本"
        if str(gp) not in sys.path:
            sys.path.insert(0, str(gp))
        import 钩子适配 as _HJ  # noqa: E402
        return int(_HJ.dispatch(hook_name, data))
    except Exception as exc:
        try:
            gp = Path(__file__).resolve().parents[1] / "GJ-40 薄钩子适配脚本"
            if str(gp) not in sys.path:
                sys.path.insert(0, str(gp))
            import 钩子适配 as _HJ  # noqa: E402
            _HJ.record_hook_error(root, hook_name, str(data.get("session_id") or ""),
                                  type(exc).__name__, str(exc))
        except Exception:
            pass
        return 0

