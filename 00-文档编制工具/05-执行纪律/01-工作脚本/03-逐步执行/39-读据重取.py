#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读据重取：上游 D-1-3 变了，重取下游 D-1-1 读它的行。

用法：python 39-读据重取.py --task-root <根> --step-dir <下游步目录> --upstream 3.1
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text,
)


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--upstream", required=True)
    args = ap.parse_args()

    root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    step = step_dir.name
    d1 = next(iter(sorted(step_dir.glob("D-1-1-*.md"))), None)
    if d1 is None:
        print("缺 D-1-1")
        return 2
    text = read_text(d1)
    tables = parse_tables(text)
    table = next((t for t in tables if "文件路径" in t["header"] and "检索记录" in t["header"]), None)
    if table is None:
        print("D-1-1 缺读据表")
        return 1

    tool = Path(__file__).resolve().parent / "15-取证工具.py"
    lines_out: list[str] = []
    changed = 0
    for ln, cells in table["rows"]:
        path_cell = get(cells, table["header"], "文件路径")
        if args.upstream not in path_cell:
            continue
        lines = get(cells, table["header"], "行号")
        quote = get(cells, table["header"], "原文引句")
        old_fp = get(cells, table["header"], "指纹")
        cmd = [sys.executable, str(tool), "取引句",
               "--step", step, "--file",
               str(find_process_doc(args.upstream, "D-1-3", args.upstream)),
               "--lines", lines, "--match", quote, "--for", f"{step} 重取 {args.upstream}",
               "--task-root", str(root)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if r.returncode != 0:
            print(f"15 号失败：{r.stdout or r.stderr}")
            return 1
        m_id = re.search(r"read_id\s+(\S+)", r.stdout)
        m_fp = re.search(r"fp\s+([0-9a-f]{8})", r.stdout)
        if not m_id or not m_fp:
            print(f"15 号输出解析不了：{r.stdout}")
            return 1
        new_id, new_fp = m_id.group(1), m_fp.group(1)
        cells = list(cells)
        cells[table["header"].index("指纹")] = new_fp
        cells[table["header"].index("检索记录")] = new_id
        lines_out.append((ln, cells))
        if old_fp:
            text = text.replace(old_fp, new_fp)
        changed += 1

    if not changed:
        print(f"{step} 没有读 {args.upstream} 的行")
        return 0
    rows = {ln: cells for ln, cells in lines_out}
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if i in rows:
            out.append("| " + " | ".join(rows[i]) + " |")
        else:
            out.append(line)
    d1.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{step} 重取 {changed} 行，来自 {args.upstream}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
