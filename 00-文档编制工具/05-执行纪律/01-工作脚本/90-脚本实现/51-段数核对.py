#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""段数核对：逐段处理表一行一段，行数等于散文段数。

用法：
    python 51-段数核对.py <D-1-3-结果记录-6.6.md> --task-root <任务根>
        [--body 4.4/正文.md] [--report]

判据：
    1. 散文段数按 22 号文风量尺同一口径算。
    2. 逐段处理表（表头含「段号」与「处理」）行数等于散文段数。
    3. 段号按 1 至 N 排列。

退出码：0 相等；1 不等；2 用法或读取错误。--report 只报告。
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

TOOL = Path(__file__).resolve().parent / "22-文风量尺.py"


def ruler():
    spec = importlib.util.spec_from_file_location("ruler22", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def para_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "段号" in h and "处理" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("段号")
                rows.append(row[i].strip() if i < len(row) else "")
            return rows
    return None


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    body = Path(a.body) if a.body else Path(a.task_root) / "4.4" / "正文.md"
    d3 = Path(a.d3)
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2

    n = len(ruler().prose_lines(read_text(body)))
    rows = para_rows(d3)
    if rows is None:
        print(f"FAIL  {d3.name}：没有段号与处理两栏的逐段处理表")
        return 0 if a.report else 1

    def num(s: str) -> int | None:
        m = re.search(r"\d+", s)
        return int(m.group(0)) if m else None

    seq = [num(x) for x in rows]
    ok = len(rows) == n and seq == list(range(1, n + 1))
    print(f"{'PASS' if ok else 'FAIL'}  {d3.name}：处理表 {len(rows)} 行，散文段 {n} 段")
    if not ok:
        if len(rows) != n:
            print(f"差 {len(rows) - n:+d} 行；逐段表须一段一行")
        bad = [i + 1 for i, x in enumerate(seq) if x != i + 1]
        if bad:
            print(f"段号不按 1 至 {n} 排：第 {bad[:10]} 行")
    return 0 if (a.report or ok) else 1


if __name__ == "__main__":
    sys.exit(main())
