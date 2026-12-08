#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""覆盖核对：逐段表对散文段数；判留表对量具命中数；数字名清单对候选数。

用法：
    python 16-覆盖核对.py 逐段 --expect 385 --table <逐段处理表.md> [--report]
    python 16-覆盖核对.py 判留 --scan <量具输出> [--scan <量具输出> ...] --table <判留表.md> [--report]
    python 16-覆盖核对.py 数字名 --expect <候选数> --table <数字与喻体清单.md> [--report]

退出码：0 相等；1 不等；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

SEP = re.compile(r"^\|?[\s:|-]+\|?$")


def table_rows(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    n = 0
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            if len(block) >= 2 and SEP.match(block[1].strip()):
                n += len(block) - 2
            i = j
        else:
            i += 1
    return n


def scan_hits(paths: list[Path]) -> int:
    total = 0
    for p in paths:
        t = p.read_text(encoding="utf-8")
        m = re.search(r"合计命中\s*(\d+)\s*处", t)
        if m:
            total += int(m.group(1))
            continue
        total += sum(1 for line in t.splitlines() if "<== " in line)
    return total


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("逐段", "判留", "数字名"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--expect", type=int, default=0)
    ap.add_argument("--scan", action="append", default=[])
    ap.add_argument("--file", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    table = Path(args.table)
    if not table.is_file():
        print(f"表不存在：{table}")
        return 2
    rows = table_rows(table)

    if mode in ("逐段", "数字名"):
        if not args.expect:
            print(f"{mode}要 --expect <应有多少行>")
            return 2
        want = args.expect
        label = "散文段" if mode == "逐段" else "候选"
    else:
        if not args.scan:
            print("判留要 --scan <量具输出>")
            return 2
        want = scan_hits([Path(p) for p in args.scan])
        label = "命中"

    fp_ok = True
    if args.file:
        src = Path(args.file)
        if not src.is_file():
            print(f"稿件不存在：{src}")
            return 2
        fp = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
        m = re.search(r"稿指纹[：:]\s*`?([0-9a-f]{8})`?", table.read_text(encoding="utf-8"))
        if not m:
            print(f"FAIL  {table.name}：表缺稿指纹行")
            fp_ok = False
        elif m.group(1) != fp:
            print(f"FAIL  {table.name}：稿指纹 {m.group(1)} 对现行 {fp}，表已过期，须重生成")
            fp_ok = False

    ok = rows == want and fp_ok
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {rows}，{label} {want}")
    if rows != want:
        print(f"差 {rows - want:+d}；逐段表须一段一行，判留表须一命中一行")
    if args.report:
        return 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
