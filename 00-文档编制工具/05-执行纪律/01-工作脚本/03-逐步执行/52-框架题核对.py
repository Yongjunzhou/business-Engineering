#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""框架题核对：框架结构表的块题、节题逐条对正文 H2、H3。

用法：
    python 52-框架题核对.py <D-1-3-结果记录-6.1.md> --task-root <任务根>
        [--framework 3.1/D-1-3-结果记录-3.1.md] [--body 4.4/正文.md] [--report]

判据：
    1. 正文 H2 为块题集合，H3 为节题集合。
    2. 框架结构表（表头含「块题」与「节题」）的块题须在 H2 集合内。
    3. 节题栏按分号拆开，逐项须在 H3 集合内。
    4. 任何一项不在集合内，判为旧题或错题，退出 1。

用途：6.1 与 6.3 的框架旧题闸。框架里混着旧题而名实表只扫正文，这里露出来。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text,
)

H2 = re.compile(r"^##\s+(.+?)\s*$")
H3 = re.compile(r"^###\s+(.+?)\s*$")


def titles(path: Path):
    h2, h3, fenced = [], [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = H3.match(line)
        if m:
            h3.append(m.group(1).strip())
            continue
        m = H2.match(line)
        if m:
            h2.append(m.group(1).strip())
    return h2, h3


def structure_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "块题" in h and "节题" in h:
            out = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                def cell(name):
                    return row[h.index(name)].strip() if h.index(name) < len(row) else ""
                out.append((cell("块题"), cell("节题")))
            return out
    return []


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--framework", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    root = Path(a.task_root)
    body = Path(a.body) if a.body else root / "4.4" / "正文.md"
    frame = (Path(a.framework) if a.framework
             else find_process_doc(root / "3.1", "D-1-3", "3.1"))
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    if not frame.is_file():
        print(f"框架不存在：{frame}")
        return 2

    h2, h3 = titles(body)
    rows = structure_rows(frame)
    if not rows:
        print(f"FAIL  {frame.name}：没有块题与节题两栏的结构表")
        return 0 if a.report else 1

    fails = []
    for block, sections in rows:
        if block not in h2:
            fails.append(f"块题不在正文 H2：{block}")
        for sec in re.split(r"[；;]", sections):
            sec = sec.strip()
            if sec and sec not in h3:
                fails.append(f"节题不在正文 H3：{sec}")

    print(f"{'PASS' if not fails else 'FAIL'}  {frame.name}：{len(rows)} 块，块题 {len(h2)} 条，节题 {len(h3)} 条")
    for f in fails:
        print(f"- {f}")
    return 0 if (a.report or not fails) else 1


if __name__ == "__main__":
    sys.exit(main())
