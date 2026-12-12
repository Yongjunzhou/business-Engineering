#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交与并稿：文档级动作，按工作项排队。

用法：
    python 31-提交.py 提交 --task-root <根> --work-item <号> --document <路径> \
        --message <备注> [--base <基版本>] [--whole] [--patch <补丁稿>]
    python 31-提交.py 并稿 --task-root <根> --work-item <号> [--ttl <秒>]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, Ledger, ensure_utf8, sha8, session_id  # noqa: E402
from 工作项 import read_state, write_state  # noqa: E402


def resolve_doc(text: str, task_root: Path) -> Path:
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    return (ROOT / p).resolve()


def 提交(args) -> int:
    task_root = Path(args.task_root).resolve()
    state = read_state(task_root)
    rec = state["work_items"].get(args.work_item)
    if not rec:
        print(f"工作项不存在：{args.work_item}")
        return 2
    doc = resolve_doc(args.document, task_root).resolve()
    if not doc.is_file():
        print(f"文档不存在：{doc}")
        return 2
    new = sha8(doc)
    base = (args.base or new).strip()
    if args.whole and base != new:
        print(f"整文件提交基版本不符：基 {base}，现行 {new}")
        return 2
    if args.whole:
        allowed = [str(Path(a).resolve()) for a in args.allow]
        if not allowed and rec.get("document"):
            allowed = [str(Path(rec["document"]).resolve())]
        if allowed and not any(str(doc) == a or str(doc).startswith(a + "/") for a in allowed):
            print(f"整文件提交不在白名单：{doc}")
            return 2
    if args.patch:
        patch = resolve_doc(args.patch, task_root)
        if not patch.is_file():
            print(f"补丁稿不存在：{patch}")
            return 2
    event = {
        "event": "commit",
        "work_item": args.work_item,
        "document": str(doc),
        "base": base,
        "new": new,
        "kind": "whole" if args.whole else "patch",
        "patch": str(args.patch or ""),
        "author_session": rec.get("author_session", ""),
        "execution_session": session_id(),
        "message": args.message,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    Ledger(task_root / "提交历史.jsonl").append(event)
    Ledger(task_root / "文档登记.jsonl").append({
        "event": "register",
        "document": str(doc),
        "version": new,
        "manager": args.work_item,
        "ts": event["ts"],
    })
    print(f"已提交 {doc} 基 {base} 新 {new}（{event['kind']}）")
    return 0


def 并稿(args) -> int:
    task_root = Path(args.task_root).resolve()
    state = read_state(task_root)
    rec = state["work_items"].get(args.work_item)
    if not rec:
        print(f"工作项不存在：{args.work_item}")
        return 2
    ttl = max(1, int(args.ttl))
    now = datetime.now()
    rec["lease"] = {
        "mode": "merge",
        "work_item": args.work_item,
        "expires_at": (now + timedelta(seconds=ttl)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_state(task_root, state)
    Ledger(task_root / "开关台账.jsonl").append({
        "event": "merge",
        "work_item": args.work_item,
        "ttl": ttl,
        "session": session_id(),
        "ts": now.strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已并稿 {args.work_item}，租约 {ttl} 秒")
    return 0


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("提交")
    p1.add_argument("--task-root", required=True)
    p1.add_argument("--work-item", required=True)
    p1.add_argument("--document", required=True)
    p1.add_argument("--message", required=True)
    p1.add_argument("--base", default="")
    p1.add_argument("--whole", action="store_true")
    p1.add_argument("--patch", default="")
    p1.add_argument("--allow", action="append", default=[],
                    help="整文件提交白名单路径；可多次")
    p2 = sub.add_parser("并稿")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--work-item", required=True)
    p2.add_argument("--ttl", type=int, default=300)
    args = ap.parse_args()
    if args.cmd == "提交":
        return 提交(args)
    return 并稿(args)


if __name__ == "__main__":
    sys.exit(main())
