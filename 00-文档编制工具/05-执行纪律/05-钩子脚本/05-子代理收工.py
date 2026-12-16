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
from 脚本底座 import ROOT, Ledger, parse_prompt_header, sha8  # noqa: E402
import 模型30  # noqa: E402

REVIEW_MARKERS = ("审查结论", "发现清单", "退回", "补正", "判留", "转裁定", "不通过", "风险档")


def stamp_agent_id(text: str, agent_id: str) -> str | None:
    """回执 agent_id 栏由子代理留空时，按本次 SubagentStop 事件回填。"""
    lines = text.splitlines()
    out: list[str] = []
    hit = False
    for ln in lines:
        m = re.match(r"^(\|\s*agent_id\s*\|)([^|]*)(\|.*)$", ln.strip())
        if m and not m.group(2).strip():
            out.append(f"{m.group(1)} {agent_id} {m.group(3)}")
            hit = True
        else:
            out.append(ln)
    if not hit:
        return None
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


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
    state: dict = {}
    sp = task_root / "批次状态.json"
    if sp.is_file():
        try:
            state = json.loads(sp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            state = {}
    is_v3 = (str(state.get("model_version") or "") == "3.0"
             or bool(header.get("轮次") and (header.get("类别") or header.get("审查类别"))))
    if is_v3:
        pr = 模型30.parse_receipt_text(text)
        if not pr["agent_id"]:
            stamped = stamp_agent_id(text, agent_id)
            if stamped is None:
                print("子代理收工被拦：回执缺 agent_id 栏或栏未留空位", file=sys.stderr)
                return 2
            receipt.write_text(stamped, encoding="utf-8")
            text = stamped
            pr = 模型30.parse_receipt_text(text)
        probs = 模型30.receipt_problems(pr)
        want_class = str(header.get("类别") or header.get("审查类别") or "").strip()
        want_route = 模型30.parse_route_id(header.get("路次"))
        want_round = 模型30.parse_round(header.get("轮次"))
        if not want_route:
            probs.append("提示词缺路次")
        if want_class and pr["class"] != want_class:
            probs.append(f"回执类别 {pr['class'] or '空'} 与提示词 {want_class} 不符")
        if want_round and pr["round"] and pr["round"] != want_round:
            probs.append(f"回执轮次 R{pr['round']} 与提示词 R{want_round} 不符")
        if pr["route"] and want_route and pr["route"].upper() != want_route.upper():
            probs.append(f"回执路次 {pr['route']} 与提示词 {want_route} 不符")
        if pr["agent_id"] and pr["agent_id"] != agent_id:
            probs.append(f"回执 agent_id {pr['agent_id']} 与本次子代理 {agent_id} 不符")
        if probs:
            print("子代理收工被拦：" + "；".join(probs), file=sys.stderr)
            return 2
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ledger = task_root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        Ledger(ledger).append({
            "event": "done",
            "mode": mode or "单件",
            "route": want_route,
            "review_class": pr["class"],
            "round": pr["round"],
            "task_root": str(task_root),
            "receipt": str(receipt),
            "receipt_fp": sha8(receipt),
            "agent_id": agent_id,
            "conclusion": pr["conclusion"],
            "must_fix": pr["must_fix"],
            "ts": now,
        })
        Ledger(模型30.review_ledger_path(task_root)).append({
            "event": "review",
            "batch": str(state.get("batch") or ""),
            "step": str(state.get("current_step") or ""),
            "class": pr["class"],
            "route": want_route,
            "round": pr["round"],
            "receipt": str(receipt),
            "receipt_fp": sha8(receipt),
            "agent_id": agent_id,
            "conclusion": pr["conclusion"],
            "must_fix": pr["must_fix"],
            "ts": now,
        })
        return 0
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
        "review_class": str(header.get("类别") or header.get("审查类别") or ""),
        "task_root": str(task_root),
        "receipt": str(receipt),
        "agent_id": agent_id,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
