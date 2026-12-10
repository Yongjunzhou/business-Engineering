#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""九项回查核对：2.6 的九项必须逐字照指南第 468 行，不许自拟。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

NINE = [
    "内涵层次",
    "内涵的一句话",
    "目标",
    "气脉",
    "内容概要",
    "读者问题",
    "题面冻结项",
    "待裁事项的理由",
    "落选稿登记",
]


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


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
    tables = parse_tables(read_text(p))
    table = next((t for t in tables if "项" in t["header"] and "是否触发" in t["header"]), None)
    if table is None:
        print("缺九项回查表")
        return 1

    got = [get(cells, table["header"], "项") for _, cells in table["rows"]]
    fails = []
    if len(got) != 9:
        fails.append(f"九项应九行，实为 {len(got)} 行")
    for want in NINE:
        if not any(want in g or g in want for g in got):
            fails.append(f"缺项：{want}")
    for g in got:
        if g and not any(g in w or w in g for w in NINE):
            fails.append(f"自拟项：{g}")

    if args.report:
        print(f"九项行 {len(got)}，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
