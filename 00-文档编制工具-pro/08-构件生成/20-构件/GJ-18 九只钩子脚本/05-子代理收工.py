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
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-17 独立审查子代理提示与规程"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import event_branch, read_payload  # noqa: E402
from 脚本底座 import ROOT, Ledger, parse_prompt_header, sha8  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
from 子代理共用 import subagent_closeout  # noqa: E402
from 批次共用 import ledger_path  # noqa: E402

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
    data = read_payload()
    if not data:
        return 0
    _eb = event_branch(data, '子代理收工')
    if _eb is not None:
        return _eb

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
    if task_raw:
        p = Path(task_raw)
        task_root = p.resolve() if p.is_absolute() else (cwd / p).resolve()
    else:
        task_root = cwd

    if mode == "助力":
        ledger = ledger_path(task_root)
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
    check_receipt = (str(state.get("model_version") or "") == "4.0"
                     or bool(header.get("轮次") and (header.get("类别") or header.get("审查类别"))))
    if check_receipt:
        pr = 公共底座.parse_receipt_text(text)
        if not pr["agent_id"]:
            stamped = stamp_agent_id(text, agent_id)
            if stamped is None:
                print("子代理收工被拦：回执缺 agent_id 栏或栏未留空位", file=sys.stderr)
                return 2
            receipt.write_text(stamped, encoding="utf-8")
            text = stamped
            pr = 公共底座.parse_receipt_text(text)
        probs = 公共底座.receipt_problems(pr)
        want_class = str(header.get("类别") or header.get("审查类别") or "").strip()
        want_route = 公共底座.parse_route_id(header.get("路次"))
        want_round = 公共底座.parse_round(header.get("轮次"))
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
        ledger = ledger_path(task_root)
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
        is_final = (want_route.upper() == "F1"
                    or "过程末审核" in str(receipt).replace("\\", "/"))
        step_label = "过程末" if is_final else str(state.get("current_step") or "")
        Ledger(公共底座.review_ledger_path(task_root)).append({
            "event": "review",
            "batch": str(state.get("batch") or ""),
            "step": step_label,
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
        if is_final and str(state.get("model_version") or "") == "4.0":
            try:
                rel = receipt.resolve().relative_to(task_root.resolve()).as_posix()
            except Exception:
                rel = "过程末审核/" + receipt.name
            ev_kind = ("final_recheck_receipt"
                       if pr["class"] == 公共底座.NARROW_REVIEW_CLASS
                       else "final_review_receipt")
            fp = sha8(receipt)
            ev_path = task_root / "取证事件.jsonl"
            old = Ledger(ev_path).load() if ev_path.is_file() else []
            if not any(str(r.get("event") or "") == ev_kind
                       and str(r.get("file") or "") == rel
                       and str(r.get("fp") or "") == fp for r in old):
                Ledger(ev_path).append({
                    "event": ev_kind,
                    "file": rel,
                    "fp": fp,
                    "step": "过程末",
                    "agent_id": agent_id,
                    "session": str(state.get("batch") or ""),
                    "ts": now,
                })
        return 0
    return subagent_closeout(mode, header, task_root, receipt, text, agent_id)

if __name__ == "__main__":
    sys.exit(main())
