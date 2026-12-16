#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""节数核对：名实表一行一个三级标题，节数等于正文 H3 条数。

用法：
    python 50-节数核对.py <D-1-3-结果记录-6.1.md> --task-root <任务根>
        [--body 4.4/正文.md] [--report]

判据：
    1. 正文三级标题按出现次序成列。
    2. 名实表（表头含「节题」与「名实相符」）行数等于三级标题数。
    3. 表中节题次序与正文三级标题次序逐条相等。

退出码：0 相等；1 不等；2 用法或读取错误。--report 只报告。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

H3 = re.compile(r"^###\s+(.+?)\s*$")


def h3_titles(body: Path):
    out, fenced = [], False
    for line in body.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = H3.match(line)
        if m:
            out.append(m.group(1).strip())
    return out


def name_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "节题" in h and "名实相符" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("节题")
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

    titles = h3_titles(body)
    rows = name_rows(d3)
    if rows is None:
        print(f"FAIL  {d3.name}：没有节题与名实相符两栏的名实表")
        return 0 if a.report else 1

    ok = rows == titles
    print(f"{'PASS' if ok else 'FAIL'}  {d3.name}：名实表 {len(rows)} 行，正文 H3 {len(titles)} 条")
    if not ok:
        if len(rows) != len(titles):
            print(f"差 {len(rows) - len(titles):+d} 行；名实表须一个三级标题一行")
        for i in range(max(len(rows), len(titles))):
            r = rows[i] if i < len(rows) else "（缺）"
            t = titles[i] if i < len(titles) else "（多）"
            if r != t:
                print(f"- 第 {i + 1} 行：表 {r}；正文 {t}")
    return 0 if (a.report or ok) else 1


if __name__ == "__main__":
    sys.exit(main())
