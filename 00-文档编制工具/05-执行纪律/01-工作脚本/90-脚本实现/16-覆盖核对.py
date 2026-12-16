#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""覆盖核对：逐段表对散文段数；判留表对量具命中数；数字名清单对候选数。

用法：
    python 16-覆盖核对.py 逐段 --expect 385 --table <逐段处理表.md> [--report]
    python 16-覆盖核对.py 判留 --scan <量具输出> [--scan <量具输出> ...] --table <判留表.md> [--report]
    python 16-覆盖核对.py 数字名 --expect <候选数> --table <数字与喻体清单.md> [--report]
    python 16-覆盖核对.py 签收 --table <步骤执行清单.md> [--report]
    python 16-覆盖核对.py 表行 --table <表行处理表.md> --source <被改表.md> [--report]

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


def table_rows_with(path: Path, *cols) -> int:
    """只数表头含指定列的那张表；没有就回 0。"""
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
                header = [c.strip() for c in block[0].strip().strip("|").split("|")]
                if all(c in header for c in cols):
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


def read_rows(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            header = [c.strip() for c in block[0].strip().strip("|").split("|")]
            if all(h in header for h in ("步号", "输入", "产出")):
                rows = []
                for line in block[2:]:
                    cs = [c.strip() for c in line.strip().strip("|").split("|")]
                    if len(cs) < len(header):
                        cs += [""] * (len(header) - len(cs))
                    rows.append(dict(zip(header, cs)))
                return rows
            i = j
        else:
            i += 1
    return []


def items(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[；;]", s) if x.strip()]


def refs(s: str) -> list[str]:
    return re.findall(r"\d+\.\d+", s)


def hit(name: str, pool: list[str]) -> bool:
    n = name.strip()
    if not n:
        return False
    return any(n in p or p in n for p in pool)


def sign_check(table: Path, report: bool) -> int:
    rows = read_rows(table)
    if not rows:
        print("签收：没有步号、输入、产出三栏的表")
        return 2
    outs = [(r.get("步号", ""), items(r.get("产出", ""))) for r in rows]
    ins = [(r.get("步号", ""), items(r.get("输入", ""))) for r in rows]
    ids = [sid for sid, _ in outs]
    orphans, undefined = [], []
    for idx, (sid, os_) in enumerate(outs):
        later = [x for j in range(idx + 1, len(ins)) for x in ins[j][1]]
        for o in os_:
            if any(sid in refs(x) for x in later) or hit(o, later):
                continue
            orphans.append((sid, o))
    for idx, (sid, is_) in enumerate(ins):
        if idx == 0:
            continue
        earlier_ids = set(ids[:idx])
        earlier = [x for j in range(idx) for x in outs[j][1]]
        for x in is_:
            if any(r in earlier_ids for r in refs(x)):
                continue
            if hit(x, earlier):
                continue
            undefined.append((sid, x))
    print(f"签收：孤儿产出 {len(orphans)}，无来历输入 {len(undefined)}")
    for sid, x in orphans[:20]:
        print(f"- 孤儿产出：{sid} {x}")
    for sid, x in undefined[:20]:
        print(f"- 无来历输入：{sid} {x}")
    if report:
        return 0
    return 1 if orphans or undefined else 0


def row_check(table: Path, source: Path, report: bool) -> int:
    if not source.is_file():
        print(f"被改表不存在：{source}")
        return 2
    n = table_rows(table)
    m = table_rows(source)
    print(f"表行：处理表 {n} 行，被改表 {m} 行")
    ok = n == m
    print("结论：相等" if ok else "结论：不等")
    if report:
        return 0
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("逐段", "判留", "数字名", "签收", "表行"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--expect", type=int, default=0)
    ap.add_argument("--scan", action="append", default=[])
    ap.add_argument("--file", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    table = Path(args.table)
    if not table.is_file():
        print(f"表不存在：{table}")
        return 2
    if mode == "表行":
        if not args.source:
            print("表行要 --source")
            return 2
        return row_check(table, Path(args.source), args.report)
    if mode == "签收":
        return sign_check(table, args.report)
    rows = table_rows(table)
    if mode == "数字名":
        rows = table_rows_with(table, "行号", "候选")
        if rows == 0:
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
