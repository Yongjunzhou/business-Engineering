#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交与并稿：文档级动作，按工作项排队。

用法：
    python 31-提交文档.py 提交 --task-root <根> --work-item <号> --document <路径> \
        --message <备注> [--base <基版本>] [--whole] [--patch <补丁稿>]
    python 31-提交文档.py 并稿 --task-root <根> --work-item <号> [--ttl <秒>]

整文件提交核发布回执与红牌；提交在文档提交锁内记 op id 与 pending/done，
提交后写快照与快照索引。管家只在首次登记时定，补丁提交不改管家。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, Ledger, ensure_utf8, sha8, session_id, 文件锁  # noqa: E402
from 工作项状态 import read_state, write_state  # noqa: E402


def resolve_doc(text: str, task_root: Path) -> Path:
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    return (ROOT / p).resolve()


def open_red_cards(task_root: Path) -> list[dict]:
    p = task_root / "红牌台账.jsonl"
    if not p.is_file():
        return []
    issued, closed = {}, set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued[rec.get("card_id")] = rec
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return [v for k, v in issued.items() if k not in closed]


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


def last_registered(task_root: Path, document: Path) -> str:
    last = ""
    for rec in Ledger(task_root / "文档登记.jsonl").load():
        if same_doc(rec.get("document"), document):
            last = str(rec.get("version") or "")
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
    if open_red_cards(task_root):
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
    p1.add_argument("--apply", action="store_true",
                    help="补丁为 JSON，含 anchor 与 replace；加此开关才实际写入")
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
