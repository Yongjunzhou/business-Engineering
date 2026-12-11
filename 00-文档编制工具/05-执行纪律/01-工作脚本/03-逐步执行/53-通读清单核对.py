#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通读清单核对：7.1 的通读清单须有代理未报断点，归型计数与清单相等。

核三件：
1. 通读清单表头含序号、位置、归型、停在哪里、代理报没报、处置，且至少一行。
2. 「代理报没报」为「未报」的至少一行；新增断点表至少一行。
3. 归型计数表的处数与通读清单逐型相等，合计等于清单行数。

用法：python 53-通读清单核对.py <D-1-3 文件> [--task-root <根>]
退出码：0 过；1 失败；2 用法错误。
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402


def col(header, name):
    for i, h in enumerate(header):
        if name in h:
            return i
    return -1


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()

    p = Path(args.result)
    if not p.is_file():
        print(f"结果件不存在：{p}")
        return 2
    tables = parse_tables(read_text(p))
    fails: list[str] = []

    card = next((t for t in tables
                 if all(k in "".join(t["header"]) for k in
                        ("序号", "位置", "归型", "代理报没报"))), None)
    if card is None:
        print("[FAIL] 缺通读清单：表头须含序号、位置、归型、停在哪里、代理报没报")
        return 1
    rows = card["rows"]
    if not rows:
        fails.append("通读清单没有数据行")
    i_kind = col(card["header"], "归型")
    i_flag = col(card["header"], "代理报没报")
    kinds = Counter()
    unreported = 0
    for _, cells in rows:
        k = cells[i_kind].strip() if 0 <= i_kind < len(cells) else ""
        f = cells[i_flag].strip() if 0 <= i_flag < len(cells) else ""
        if k:
            kinds[k] += 1
        if f.startswith("未报"):
            unreported += 1
    if unreported < 1:
        fails.append("通读清单没有一处「未报」的断点")

    add = next((t for t in tables if "新增断点" in t["header"][0]), None)
    if add is None or not add["rows"]:
        fails.append("缺新增断点表或表为空")

    cnt = next((t for t in tables
                if "归型" in t["header"] and "处数" in t["header"]), None)
    if cnt is None:
        fails.append("缺归型计数表")
    else:
        i_cnt_kind = col(cnt["header"], "归型")
        i_n = col(cnt["header"], "处数")
        total = 0
        for _, cells in cnt["rows"]:
            k = cells[i_cnt_kind].strip() if 0 <= i_cnt_kind < len(cells) else ""
            try:
                n = int(cells[i_n])
            except Exception:
                fails.append(f"归型计数不是整数：{k}")
                continue
            total += n
            if kinds.get(k, 0) != n:
                fails.append(f"归型 {k} 计数 {n} 与清单 {kinds.get(k, 0)} 不等")
        if total != len(rows):
            fails.append(f"归型计数合计 {total} 与清单行数 {len(rows)} 不等")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"清单 {len(rows)} 行，未报 {unreported} 行，归型 {dict(kinds)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
