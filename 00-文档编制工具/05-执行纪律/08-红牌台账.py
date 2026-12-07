#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""红牌台账：整批作废，不是退回。

用法：
    python 08-红牌台账.py issue --task-root <根> --batch <批次> \
        --trigger T3 --evidence "..." --scope "..." --root-cause "..." --upgrade "..."
    python 08-红牌台账.py list --task-root <根>
    python 08-红牌台账.py close --task-root <根> --id <卡号>
    python 08-红牌台账.py gate --task-root <根>
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import Ledger, ensure_utf8, new_run_id  # noqa: E402


def ledger(task_root: Path) -> Ledger:
    return Ledger(task_root / "红牌台账.jsonl")


def open_cards(task_root: Path) -> list[dict]:
    rows = ledger(task_root).load()
    issued = {r["card_id"]: r for r in rows if r.get("event") == "issue"}
    closed = {r["card_id"] for r in rows if r.get("event") == "close"}
    return [r for cid, r in issued.items() if cid not in closed]


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["issue", "list", "close", "gate"])
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", default="")
    ap.add_argument("--trigger", default="")
    ap.add_argument("--evidence", default="")
    ap.add_argument("--scope", default="")
    ap.add_argument("--root-cause", dest="root_cause", default="")
    ap.add_argument("--upgrade", default="")
    ap.add_argument("--id", dest="card_id", default="")
    args = ap.parse_args()

    root = Path(args.task_root).resolve()
    led = ledger(root)

    if args.action == "issue":
        card_id = new_run_id()
        led.append({
            "event": "issue",
            "card_id": card_id,
            "batch": args.batch,
            "trigger": args.trigger,
            "evidence": args.evidence,
            "scope": args.scope,
            "root_cause": args.root_cause,
            "upgrade": args.upgrade,
            "ts": datetime.now().isoformat(timespec="seconds"),
        })
        print(f"已开红牌 {card_id}；批次 {args.batch} 整批作废")
        return 0

    if args.action == "list":
        cards = open_cards(root)
        if not cards:
            print("无未闭合红牌")
            return 0
        for c in cards:
            print(f"{c['card_id']}  {c.get('trigger')}  {c.get('batch')}  "
                  f"{c.get('evidence')}")
        return 0

    if args.action == "close":
        if not args.card_id:
            print("缺 --id")
            return 2
        led.append({
            "event": "close",
            "card_id": args.card_id,
            "ts": datetime.now().isoformat(timespec="seconds"),
        })
        print(f"已闭合 {args.card_id}；重跑须换代理并先过毒样")
        return 0

    # gate
    cards = open_cards(root)
    if cards:
        print(f"有未闭合红牌 {len(cards)} 张，拒绝通行：")
        for c in cards:
            print(f"  {c['card_id']} {c.get('trigger')} {c.get('evidence')}")
        return 1
    print("无未闭合红牌")
    return 0


if __name__ == "__main__":
    sys.exit(main())
