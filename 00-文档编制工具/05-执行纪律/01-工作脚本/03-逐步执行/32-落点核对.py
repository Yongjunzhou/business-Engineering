#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""承重句落点核对：落点节次必须指得出目标文件里的真实标题。

写法：<步>/<标题>，例如 1.5/内容概要；找不到标题即失败。
写“未定”的，拟写句子必须注明“白话”或“删”，不许保留假节次。

用法：python 32-落点核对.py <D-1-3.md> [--task-root <根>] [--report]
退出码：0 全可核；1 有落点不成立；2 用法错误。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def has_heading(path: Path, heading: str) -> bool:
    if not path.is_file():
        return False
    for line in read_text(path).splitlines():
        if re.match(r"^#{1,6}\s*" + re.escape(heading) + r"\s*$", line):
            return True
    return False


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    p = Path(args.d3)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    step_dir = p.parent
    task_root = Path(args.task_root) if args.task_root else step_dir
    tables = parse_tables(read_text(p))
    table = next((t for t in tables if "落点节次" in t["header"]), None)
    if table is None:
        print("缺落点节次表")
        return 1

    fails = []
    rows = 0
    for _, cells in table["rows"]:
        cell = get(cells, table["header"], "落点节次")
        sentence = get(cells, table["header"], "拟写句子")
        rows += 1
        if "未定" in cell:
            if "白话" not in sentence and "删" not in sentence:
                fails.append(f"落点未定但句子未降为白话或删：{sentence[:40]}")
            continue
        if "/" not in cell:
            fails.append(f"落点格式不对：{cell or '空'}")
            continue
        step, heading = cell.split("/", 1)
        candidates = [task_root / step, step_dir / step]
        files = []
        for c in candidates:
            if c.is_file():
                files.append(c)
            elif c.is_dir():
                files.extend(sorted(c.glob("D-1-3-*.md")))
                files.extend(sorted(c.glob("D-1-*.md")))
        if not any(has_heading(f, heading) for f in files):
            fails.append(f"落点标题不存在：{cell}")

    if args.report:
        print(f"落点行 {rows}，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
