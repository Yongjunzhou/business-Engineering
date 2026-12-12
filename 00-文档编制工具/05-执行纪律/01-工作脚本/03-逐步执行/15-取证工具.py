#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取证：取引句与发布产出。\n\n用法：\n    python 15-取证工具.py 取引句 --step 1.2 --file <源文件> --lines 573-577 --for "内涵与道理" --task-root <任务根> [--match 关键词]\n    python 15-取证工具.py 发布 --step 1.2 --from <暂存稿> --out <产出路径> --task-root <任务根>"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, active_state, atomic_write_text, claim_document, document_conflict,
    ensure_utf8, new_run_id, owner_session, parse_ranges, read_text,
    session_id, sha8, state_at,
)

REPO = Path(__file__).resolve().parents[4]


def resolve_input(text: str, task_root: Path) -> Path:
    """输入路径：先按任务根，找不到再按仓库根；输出路径不走这里。"""
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    alt = (REPO / p).resolve()
    return alt if alt.is_file() else cand


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令[name]()


# -------------------------------------------------------- -------- 取引句

def pick(lines: list[str], a: int, b: int, match: str | None) -> tuple[int, str]:
    segment = [(i, lines[i - 1]) for i in range(a, min(b, len(lines)) + 1)]
    if match:
        for i, s in segment:
            if match in s:
                return i, s.strip()
        return -1, ""
    for i, s in segment:
        t = s.strip()
        if t and not t.startswith("|") and not t.startswith("#"):
            return i, t
    for i, s in segment:
        if s.strip():
            return i, s.strip()
    return -1, ""


def 取引句_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--for", dest="intent", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--match", default=None)
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    src = resolve_input(args.file, task_root)
    if not src.is_file():
        print(f"文件不存在：{src}")
        return 2

    ranges = parse_ranges(args.lines)
    if not ranges:
        print(f"行号不可解析：{args.lines}")
        return 2
    a, b = ranges[0]

    lines = read_text(src).splitlines()
    if a < 1 or b > len(lines):
        print(f"行段越界：{a}-{b}，文件共 {len(lines)} 行")
        return 2

    ln, quote = pick(lines, a, b, args.match)
    if not quote:
        print("行段内没有可取的句子")
        return 1

    fp = sha8(src)
    read_id = new_run_id()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rel = src.relative_to(task_root) if src.is_relative_to(task_root) else src

    ledger = Ledger(task_root / "取证事件.jsonl")
    ledger.append({
        "event": "read",
        "read_id": read_id,
        "step": args.step,
        "file": str(rel).replace("\\", "/"),
        "lines": [a, b],
        "quote_line": ln,
        "quote": quote,
        "fp": fp,
        "intent": args.intent,
        "ts": now,
    })

    print(f"read_id {read_id}")
    print(f"file    {str(rel).replace(chr(92), '/')}")
    print(f"lines   {a}-{b}（引句在第 {ln} 行）")
    print(f"fp      {fp}")
    print(f"quote   {quote}")
    print("\n可粘贴的读据行（起止时间请当场填）：")
    print(f"| 1 | {str(rel).replace(chr(92), '/')} | {ln} | {fp} "
          f"|  |  | {quote} |")
    return 0


# -------------------------------------------------------- -------- 发布

def 发布_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--task-root", default=".")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()

    broker = Path(__file__).resolve().parents[2] / "08-发布broker" / "01-发布.py"
    if broker.is_file():
        payload = {
            "step": args.step,
            "from": args.src,
            "out": args.out,
            "task_root": str(task_root),
        }
        r = subprocess.run(
            [sys.executable, str(broker)],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r.stdout:
            sys.stdout.write(r.stdout)
        if r.stderr:
            sys.stderr.write(r.stderr)
        return r.returncode

    ledger = Ledger(task_root / "取证事件.jsonl")
    events = ledger.load()

    read_ids = [
        e.get("read_id") for e in events
        if e.get("event") == "read" and e.get("step") == args.step
    ]
    if not read_ids:
        print("本步还没有读事件；先跑 取引句.py，再发布产出。")
        return 1

    src = resolve_input(args.src, task_root)
    if not src.is_file():
        print(f"暂存稿不存在：{src}")
        return 2

    out = Path(args.out)
    if not out.is_absolute():
        out = (task_root / out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    sid = session_id()
    _, here = state_at(task_root)
    if here and here.get("active"):
        owner = owner_session(here)
        if owner and owner != sid:
            print(f"任务根由另一会话持有：{owner}；本会话不发布。")
            return 2
    _, st = active_state(anchor=task_root, session_id=sid, fallback_single=True)
    rec = document_conflict(out, sid, task_root)
    if rec:
        print(f"文档 {out} 已由会话 {rec.get('session_id') or '无主'}"
              f"（批次 {rec.get('batch', '')}）占用；本会话不发布。")
        return 2
    if st and st.get("active"):
        ok, why = claim_document(out, st, task_root)
        if not ok:
            print(why)
            return 2

    text = src.read_text(encoding="utf-8", errors="replace")
    atomic_write_text(out, text)
    fp = sha8(out)

    ledger.append({
        "event": "publish",
        "step": args.step,
        "out": str(out).replace("\\", "/"),
        "fp": fp,
        "read_id": read_ids[-1],
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })

    print(f"已发布 {out}")
    print(f"指纹 {fp}")
    print(f"绑定读事件 {read_ids[-1]}")
    return 0

子命令 = {
    "取引句": 取引句_main,
    "发布": 发布_main,
}


if __name__ == "__main__":
    sys.exit(main())
