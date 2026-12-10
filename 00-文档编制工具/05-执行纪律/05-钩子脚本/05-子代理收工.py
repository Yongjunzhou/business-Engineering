#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理收工：核回执路次与提示词，记 done。

回执不存在、缺路次行、路次与提示词不符，退 2，子代理不许停。
不是带拆分单头三行的子代理，放行。
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio  # noqa: E402
from 脚本底座 import ROOT, Ledger, parse_prompt_header  # noqa: E402


def texts_of(rec: dict) -> str:
    msg = rec.get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return content
    out = []
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                out.append(str(c.get("text", "")))
    return "\n".join(out)


def find_prompt(transcript: Path) -> str:
    if not transcript.is_file():
        return ""
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        blob = texts_of(rec)
        if "拆分单" in blob and "路次" in blob and "回执" in blob:
            return blob
    return ""


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0

    tp = Path(str(data.get("agent_transcript_path") or ""))
    prompt = find_prompt(tp) if tp.is_file() else ""
    if not prompt:
        prompt = str(data.get("last_assistant_message") or "")
    header = parse_prompt_header(prompt)
    if not header.get("拆分单"):
        return 0

    sid = str(data.get("session_id") or "").strip()
    state_path, st = active_state(session_id=sid, fallback_single=True)
    task_root = (Path(st.get("task_root", "")).resolve() if st
                 else Path(data.get("cwd") or ROOT).resolve())

    receipt = Path(header["回执"])
    if not receipt.is_absolute():
        bases = [task_root, Path(data.get("cwd") or ROOT),
                 tp.parent if tp else ROOT, ROOT]
        found = None
        for b in bases:
            cand = b / receipt
            if cand.is_file():
                found = cand
                break
        receipt = found or (task_root / receipt)
    if not receipt.is_file():
        print(f"子代理收工被拦：回执不存在：{receipt}", file=sys.stderr)
        return 2

    text = receipt.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"路次\s*[:：]\s*(\S+)", text)
    if not m:
        print("子代理收工被拦：回执缺路次行", file=sys.stderr)
        return 2
    got = m.group(1).strip()
    want = header["路次"].strip()
    if got != want:
        print(f"子代理收工被拦：回执路次 {got} 与提示词 {want} 不符",
              file=sys.stderr)
        return 2

    if st:
        Ledger(Path(st["task_root"]) / "子代理台账.jsonl").append({
            "event": "done",
            "batch": st.get("batch", ""),
            "step": st.get("current_step", ""),
            "route": want,
            "receipt": str(receipt),
            "agent_id": str(data.get("agent_id", "")),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    return 0


if __name__ == "__main__":
    sys.exit(main())
