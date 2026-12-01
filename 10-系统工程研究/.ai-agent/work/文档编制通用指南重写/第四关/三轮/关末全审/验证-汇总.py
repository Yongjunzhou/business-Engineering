# -*- coding: utf-8 -*-
"""核对 14b 汇总表、审查台账与计时台账的件数与数字。"""
import io
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, ".."))


def rows_between(path, start_marker, end_marker):
    lines = io.open(path, encoding="utf-8").read().splitlines()
    started = False
    out = []
    for line in lines:
        if start_marker in line:
            started = True
            continue
        if started and end_marker in line:
            break
        if started and line.strip().startswith("|"):
            out.append(line)
    return out


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def main():
    p14 = os.path.join(ROOT, "14b-展示件清单与关口记录.md")
    rows = rows_between(p14, "三.2 附：关末全审逐件回执汇总", "### 三.3")
    data = []
    for line in rows:
        c = cells(line)
        if len(c) == 10 and c[0].isdigit():
            data.append(c)
    totals = [sum(int(c[i]) for c in data) for i in range(3, 9)]
    print("14b 逐件行数：%d" % len(data))
    print("14b 合计：发现 %d、退回 %d、补正 %d、判留 %d、转裁定 %d、硬伤 %d" % tuple(totals))
    total_row = [line for line in rows if line.strip().startswith("| 合计")]
    print("14b 合计行：%s" % (cells(total_row[0]) if total_row else "缺"))

    pl = os.path.join(ROOT, "审查台账.md")
    lines = io.open(pl, encoding="utf-8").read().splitlines()
    ledger = []
    for line in lines:
        c = cells(line) if line.strip().startswith("|") else []
        if len(c) >= 6 and c[0].isdigit() and 26 <= int(c[0]) <= 49:
            ledger.append(c)
    print("审查台账 26—49 行数：%d" % len(ledger))
    finds = []
    for c in ledger:
        m = re.search(r"；(\d+) 条$", c[4])
        if m:
            finds.append(int(m.group(1)))
    print("审查台账发现合计：%d" % sum(finds))

    pt = os.path.join(ROOT, "计时台账.md")
    lines = io.open(pt, encoding="utf-8").read().splitlines()
    times = []
    for line in lines:
        c = cells(line) if line.strip().startswith("|") else []
        if len(c) >= 9 and c[0].isdigit() and 84 <= int(c[0]) <= 108:
            times.append(c)
    print("计时台账 84—108 行数：%d" % len(times))


if __name__ == "__main__":
    main()
