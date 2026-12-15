#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理收工：核回执路次与提示词，记 done。

回执不存在、缺路次行、路次与提示词不符，退 2，子代理不许停。
助力记 done，不核回执；转录含判断词记一条告警。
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
from _钩子共用 import ensure_stdio  # noqa: E402
from 脚本底座 import ROOT, Ledger, parse_prompt_header  # noqa: E402

REVIEW_MARKERS = ("审查结论", "发现清单", "退回", "补正", "判留", "转裁定", "不通过", "风险档")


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
        if (("拆分单" in blob and "路次" in blob and "回执" in blob)
                or ("模式" in blob and ("单件" in blob or "助力" in blob))):
            return blob
    return ""


def assistant_text(transcript: Path) -> str:
    if not transcript.is_file():
        return ""
    out = []
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        kind = str(rec.get("type") or (rec.get("message") or {}).get("role") or "")
        if kind == "assistant":
            out.append(texts_of(rec))
    return "\n".join(out)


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
    mode = str(header.get("模式") or "").strip()
    if mode not in ("单件", "助力") and not header.get("拆分单"):
        return 0

    agent_id = str(data.get("agent_id") or "").strip()
    if not agent_id:
        print("子代理收工被拦：缺 agent_id", file=sys.stderr)
        return 2

    cwd = Path(data.get("cwd") or ROOT).resolve()
    task_raw = str(header.get("任务根") or header.get("审阅根") or "").strip()
    task_root = (cwd / task_raw).resolve() if task_raw and not Path(task_raw).is_absolute() else (Path(task_raw).resolve() if task_raw else cwd)

    if mode == "助力":
        ledger = task_root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        Ledger(ledger).append({
            "event": "done",
            "mode": "助力",
            "route": "",
            "task_root": str(task_root),
            "receipt": "",
            "agent_id": agent_id,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        text = assistant_text(tp) or str(data.get("last_assistant_message") or "")
        hits = [w for w in REVIEW_MARKERS if w in text]
        if hits:
            Ledger(ledger).append({
                "event": "assist_warning",
                "mode": "助力",
                "task_root": str(task_root),
                "agent_id": agent_id,
                "hits": hits,
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            print("助力告警：转录含判断词 " + "、".join(hits)
                  + "；助力不得出判断，按 04 号规则集处置", file=sys.stderr)
        return 0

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
    want = str(header.get("路次") or "单件").strip()
    if mode != "单件":
        m = re.search(r"路次\s*[:：]\s*(\S+)", text)
        if not m:
            print("子代理收工被拦：回执缺路次行", file=sys.stderr)
            return 2
        got = m.group(1).strip()
        if got != want:
            print(f"子代理收工被拦：回执路次 {got} 与提示词 {want} 不符",
                  file=sys.stderr)
            return 2

    ledger = task_root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    Ledger(ledger).append({
        "event": "done",
        "mode": mode or "拆分",
        "route": want,
        "task_root": str(task_root),
        "receipt": str(receipt),
        "agent_id": agent_id,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
