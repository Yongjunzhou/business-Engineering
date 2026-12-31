#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交文档引擎：提交与并稿（版本提交步）。

命令入口为 GJ-08 开工与批次管理程序的 02-批次管理.py；
本模块由命令分发按命令映射调入。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, dispatch_main, ensure_utf8, open_red_cards_list, session_id,
    sha8, 文件锁,
)
from 工作项状态 import read_state, write_state  # noqa: E402
from 批次共用 import last_registered  # noqa: E402


def resolve_doc(text: str, task_root: Path) -> Path:
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    return (ROOT / p).resolve()


def same_doc(a, b) -> bool:
    try:
        return Path(str(a)).resolve() == Path(str(b)).resolve()
    except Exception:
        return str(a) == str(b)


def last_publish(task_root: Path, document: Path) -> dict:
    last = {}
    for rec in Ledger(task_root / "发布回执.jsonl").load():
        if same_doc(rec.get("document"), document):
            last = rec
    return last


def last_manager(task_root: Path, document: Path) -> str:
    manager = ""
    for rec in Ledger(task_root / "文档登记.jsonl").load():
        if same_doc(rec.get("document"), document):
            manager = str(rec.get("manager") or "")
    return manager


def write_snapshot(task_root: Path, document: Path, version: str) -> str:
    snap_dir = task_root / "快照"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap = snap_dir / f"{document.stem}-{version}.md"
    shutil.copy2(document, snap)
    Ledger(task_root / "快照索引.jsonl").append({
        "event": "snapshot",
        "document": str(document),
        "version": version,
        "snapshot": str(snap),
        "fp": sha8(snap),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return str(snap)


def _提交_impl(args) -> int:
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
    if not args.whole:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for other in (state.get("work_items") or {}).values():
            lease = other.get("lease") or {}
            if (lease.get("mode") == "merge"
                    and str(lease.get("expires_at") or "") > now
                    and str(other.get("work_item") or "") != args.work_item):
                print("并稿租约内；补丁提交拒")
                return 2
    if open_red_cards_list(task_root):
        print("有未闭合红牌；提交拒")
        return 2
    new = sha8(doc)
    registered = last_registered(task_root, doc)
    base = (args.base.strip() or registered or new)
    if args.whole:
        if registered and base != registered:
            print(f"整文件提交基版本不符：基 {base}，登记 {registered}")
            return 2
    elif args.base.strip() and registered and base != registered:
        print(f"补丁提交基版本不符：基 {base}，登记 {registered}")
        return 2
    elif not args.whole and registered and new != registered:
        print(f"补丁提交前文件已变：现行 {new}，登记 {registered}；先处理外部改动")
        return 2
    manager = last_manager(task_root, doc)
    if args.whole and manager and manager != args.work_item:
        print(f"整文件权归管家：{doc} 的管家是 {manager}")
        return 2
    if args.whole and not manager:
        manager = args.work_item
    receipt: dict = {}
    if args.whole:
        receipt = last_publish(task_root, doc)
        if not receipt:
            print("整文件提交没有发布回执；先发布再提交")
            return 2
        allowed = [str(Path(a).resolve()) for a in args.allow]
        if not allowed and rec.get("document"):
            allowed = [str(Path(rec["document"]).resolve())]
        if allowed and not any(str(doc) == a or str(doc).startswith(a + "/") for a in allowed):
            print(f"整文件提交不在白名单：{doc}")
            return 2
    patch_data = None
    if args.patch:
        patch = resolve_doc(args.patch, task_root)
        if not patch.is_file():
            print(f"补丁稿不存在：{patch}")
            return 2
        if patch.suffix == ".json":
            try:
                patch_data = json.loads(patch.read_text(encoding="utf-8"))
            except Exception:
                print("补丁 JSON 读不了")
                return 2
    op_id = "op-" + uuid.uuid4().hex[:8]
    begin = {
        "event": "commit_begin",
        "op_id": op_id,
        "status": "pending",
        "work_item": args.work_item,
        "document": str(doc),
        "base": base,
        "kind": "whole" if args.whole else "patch",
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    Ledger(task_root / "提交历史.jsonl").append(begin)
    if args.apply:
        if not patch_data or "anchor" not in patch_data or "replace" not in patch_data:
            Ledger(task_root / "提交历史.jsonl").append({
                **begin, "event": "commit_void", "status": "void",
                "reason": "--apply 需要 JSON 补丁，含 anchor 与 replace",
            })
            print("--apply 需要 JSON 补丁，含 anchor 与 replace")
            return 2
        text = doc.read_text(encoding="utf-8")
        if patch_data["anchor"] not in text:
            Ledger(task_root / "提交历史.jsonl").append({
                **begin, "event": "commit_void", "status": "void",
                "reason": "补丁锚点未找到",
            })
            print(f"补丁锚点未找到：{patch_data['anchor'][:40]}")
            return 2
        doc.write_text(text.replace(patch_data["anchor"], patch_data["replace"], 1), encoding="utf-8")
        new = sha8(doc)
    event = {
        "event": "commit",
        "op_id": op_id,
        "status": "done",
        "work_item": args.work_item,
        "document": str(doc),
        "base": base,
        "new": new,
        "kind": "whole" if args.whole else "patch",
        "patch": str(args.patch or ""),
        "author_session": rec.get("author_session", ""),
        "execution_session": session_id(),
        "message": args.message,
        "publish_read_id": receipt.get("read_id", ""),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    Ledger(task_root / "提交历史.jsonl").append(event)
    Ledger(task_root / "文档登记.jsonl").append({
        "event": "register",
        "document": str(doc),
        "version": new,
        "manager": manager,
        "ts": event["ts"],
    })
    snap = write_snapshot(task_root, doc, new)
    print(f"已提交 {doc} 基 {base} 新 {new}（{event['kind']}）；快照 {snap}")
    return 0


def 提交(args) -> int:
    task_root = Path(args.task_root).resolve()
    try:
        with 文件锁(task_root / "提交.lock"):
            return _提交_impl(args)
    except TimeoutError as exc:
        print(f"取不到提交锁：{exc}")
        return 2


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


def _main_提交文档() -> int:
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
    p1.add_argument("--apply", action="store_true",
                    help="补丁为 JSON，含 anchor 与 replace；加此开关才实际写入")
    p1.add_argument("--allow", action="append", default=[],
                    help="整文件提交白名单路径；可多次")
    p2 = sub.add_parser("并稿")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--work-item", required=True)
    p2.add_argument("--ttl", type=int, default=300)
    args = ap.parse_args()
    return (提交 if args.cmd == "提交" else 并稿)(args)


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "提交": (_main_提交文档, "prefix"),
        "并稿": (_main_提交文档, "prefix"),
    }
    return dispatch_main("用法：批次管理 提交|并稿 ...", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
