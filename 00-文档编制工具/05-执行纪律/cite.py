#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取一句原文，落一条读事件，返回可粘贴的读据行。

用法：
    python cite.py --step 1.2 --file <源文件> --lines 573-577 \
        --for "内涵与道理" --task-root <任务根> [--match 关键词]

判据：引句从文件原样取出，不由模型生成；read_id 进取证事件台账。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    Ledger, ensure_utf8, new_run_id, parse_ranges, read_text, sha8,
)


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


def main() -> int:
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
    src = Path(args.file)
    if not src.is_absolute():
        src = (task_root / src).resolve()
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


if __name__ == "__main__":
    sys.exit(main())
