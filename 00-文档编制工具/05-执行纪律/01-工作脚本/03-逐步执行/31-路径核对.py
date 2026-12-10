#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""点检表路径核对：D-1-3 里“路径”列必须逐条打不开就失败。

底本与边界澄清行必须有可打开的路径；库外与不用行可写“库外”或“无”。
路径按任务根或步目录解析，任一可开即通过。

用法：python 31-路径核对.py <D-1-3.md> [--task-root <根>] [--report]
退出码：0 全开；1 有打不开；2 用法错误。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402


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
    step_dir = p.parent
    task_root = Path(args.task_root) if args.task_root else step_dir
    tables = parse_tables(read_text(p))
    table = next((t for t in tables if "路径" in t["header"] and "判定" in t["header"]), None)
    if table is None:
        print("缺路径与判定表")
        return 1

    fails = []
    rows = 0
    for _, cells in table["rows"]:
        judge = get(cells, table["header"], "判定")
        raw = get(cells, table["header"], "路径")
        if not raw:
            fails.append("路径为空")
            continue
        if judge in ("库外", "不用") or "库外" in raw or raw.startswith("无"):
            continue
        rows += 1
        q = Path(raw)
        if q.is_absolute():
            candidates = [q]
        else:
            candidates = [task_root / q, step_dir / q, p.parent / q]
        if not any(c.exists() for c in candidates):
            fails.append(f"打不开：{raw}")

    if args.report:
        print(f"路径行 {rows}，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
