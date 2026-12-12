#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项管理：查看、聚焦、交接、关闭、收口工作项与文档占用；由确认人释放任务根。

用法：
    python3 30-工作项管理.py 查看 [--root <仓库根>]
    python3 30-工作项管理.py 聚焦 --task-root <任务根> --work-item <工作项>
    python3 30-工作项管理.py 交接 --task-root <任务根> --work-item <工作项> --new-session <会话号> --confirmer <名> --reason <由>
    python3 30-工作项管理.py 关闭 --task-root <任务根> --work-item <工作项>
    python3 30-工作项管理.py 收口 --task-root <任务根> --work-item <工作项> --confirmer <名> [--evidence <证据>]
    python3 30-工作项管理.py 释放 --task-root <任务根> --confirmer <名> --reason <由>

查看只读状态与占用登记，顺手清掉已失效的登记。
聚焦、交接、关闭、收口写工作项状态并记开关台账；收口前核步骤进度全过。
释放把任务根的 active 置假并记开关台账，再清掉该任务根名下的文档占用。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, active_states, atomic_write_text, ensure_utf8, owner_session,
    purge_claims, read_claims, read_json_file, read_progress,
    release_documents, session_id,
)
from 工作项状态 import close as close_item, complete as complete_item, handoff, set_focus  # noqa: E402


def 查看(args) -> int:
    root = Path(args.root).resolve() if args.root else ROOT
    actives = active_states(root)
    purge_claims(root)
    docs = read_claims(root).get("documents") or {}
    print("| 任务根 | 批次 | 当前步 | 会话 |")
    print("|---|---|---|---|")
    for _, st in actives:
        print(f"| {st.get('task_root', '')} | {st.get('batch', '')} | "
              f"{st.get('current_step', '')} | {owner_session(st) or '无主'} |")
    if not actives:
        print("| （无活动批次） | | | |")
    print("")
    print("| 文档 | 批次 | 会话 | 任务根 |")
    print("|---|---|---|---|")
    for doc, rec in sorted(docs.items()):
        print(f"| {doc} | {rec.get('batch', '')} | "
              f"{rec.get('session_id') or '无主'} | {rec.get('task_root', '')} |")
    if not docs:
        print("| （无文档占用） | | | |")
    return 0


def 释放(args) -> int:
    root = Path(args.task_root).resolve()
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    if not (args.confirmer.strip() and args.reason.strip()):
        print("释放须 --confirmer 与 --reason")
        return 2
    if not st.get("active"):
        marker = root / "指南执行.json"
        if marker.is_file():
            marker.unlink()
        removed = release_documents(root, root)
        print(f"批次已不活动；清文档占用 {removed} 条")
        return 0
    st["active"] = False
    st["released"] = {
        "by": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "session": session_id(),
    }
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    marker = root / "指南执行.json"
    if marker.is_file():
        marker.unlink()
    removed = release_documents(root, root)
    Ledger(root / "开关台账.jsonl").append({
        "event": "release",
        "batch": st.get("batch", ""),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "session": session_id(),
        "documents_removed": removed,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已释放 {root}；清文档占用 {removed} 条")
    return 0


def 聚焦(args) -> int:
    if not set_focus(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "focus", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已聚焦 {args.work_item}")
    return 0


def 交接(args) -> int:
    if not (args.confirmer.strip() and args.reason.strip() and args.new_session.strip()):
        print("交接须 --new-session、--confirmer 与 --reason")
        return 2
    if not handoff(args.task_root, args.work_item, args.new_session.strip(),
                   args.confirmer.strip(), args.reason.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "handoff", "work_item": args.work_item,
        "new_session": args.new_session.strip(),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已交接 {args.work_item} 到 {args.new_session.strip()}")
    return 0


def 收口(args) -> int:
    root = Path(args.task_root).resolve()
    progress = read_progress(root)
    steps = progress.get("steps") or {}
    if not steps:
        print("没有步骤进度；收口前先跑开工与发卡")
        return 1
    pending = [sid for sid, rec in steps.items() if rec.get("status") != "passed"]
    if pending:
        print("收口前仍有未过步：" + "、".join(sorted(pending)))
        return 1
    if not complete_item(root, args.work_item, args.confirmer.strip(),
                         args.evidence.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(root / "开关台账.jsonl").append({
        "event": "complete", "work_item": args.work_item,
        "confirmer": args.confirmer.strip(),
        "evidence": args.evidence.strip(),
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已收口 {args.work_item}")
    return 0


def 关闭(args) -> int:
    if not close_item(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "close", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已关闭 {args.work_item}")
    return 0


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("查看")
    p1.add_argument("--root", default="")
    p2 = sub.add_parser("释放")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--confirmer", required=True)
    p2.add_argument("--reason", required=True)
    p3 = sub.add_parser("聚焦")
    p3.add_argument("--task-root", required=True)
    p3.add_argument("--work-item", required=True)
    p4 = sub.add_parser("交接")
    p4.add_argument("--task-root", required=True)
    p4.add_argument("--work-item", required=True)
    p4.add_argument("--new-session", required=True)
    p4.add_argument("--confirmer", required=True)
    p4.add_argument("--reason", required=True)
    p5 = sub.add_parser("关闭")
    p5.add_argument("--task-root", required=True)
    p5.add_argument("--work-item", required=True)
    p6 = sub.add_parser("收口")
    p6.add_argument("--task-root", required=True)
    p6.add_argument("--work-item", required=True)
    p6.add_argument("--confirmer", required=True)
    p6.add_argument("--evidence", default="")
    args = ap.parse_args()
    if args.cmd == "查看":
        return 查看(args)
    if args.cmd == "释放":
        return 释放(args)
    if args.cmd == "聚焦":
        return 聚焦(args)
    if args.cmd == "交接":
        return 交接(args)
    if args.cmd == "收口":
        return 收口(args)
    return 关闭(args)


if __name__ == "__main__":
    sys.exit(main())
