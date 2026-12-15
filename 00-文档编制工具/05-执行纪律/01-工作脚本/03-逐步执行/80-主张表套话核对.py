#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主张表套话核对：同栏取值高度雷同，按全表套话退回。

用法：
    python 80-主张表套话核对.py <主张表.md> [--threshold 0.8]

退出码：0 通过；1 有发现；2 用法或读取错误。
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

COLS = ("归类理由", "推理", "检索范围", "检索词", "结果", "强度")
PLACEHOLDERS = {
    "按本手册判据与条款推出", "本手册说明句，按手册判据陈述",
    "相关条款与判据", "未发现反例", "全文",
}


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("table")
    ap.add_argument("--threshold", type=float, default=0.8)
    args = ap.parse_args()
    p = Path(args.table)
    if not p.is_file():
        print(f"主张表不存在：{p}")
        return 2
    tables = parse_tables(read_text(p))
    tbl = None
    for t in tables:
        if any("类型" in h for h in t.get("header") or []) and any(
                "归类理由" in h or "推理" in h for h in t.get("header") or []):
            tbl = t
            break
    if tbl is None:
        print("找不到主张表：缺类型与归类理由栏")
        return 2
    header = [h.strip() for h in tbl["header"]]
    rows = [cells for _, cells in tbl["rows"] if any(c.strip() for c in cells)]
    if len(rows) < 3:
        print(f"主张表数据行 {len(rows)} 行，不足以判套话")
        return 0
    fails: list[str] = []
    for col in COLS:
        idx = next((i for i, h in enumerate(header) if col in h), None)
        if idx is None:
            continue
        vals = [cells[idx].strip() for cells in rows if idx < len(cells) and cells[idx].strip()]
        if len(vals) < 3:
            continue
        top, n = Counter(vals).most_common(1)[0]
        share = n / len(vals)
        if share >= args.threshold:
            fails.append(f"全表套话：{col} 栏「{top[:40]}」占 {n}/{len(vals)}（{share:.0%}）")
        if top in PLACEHOLDERS and share >= 0.5:
            fails.append(f"全表套话占位语：{col} 栏反复用「{top}」")
    for x in fails:
        print("FAIL " + x)
    print(f"80-主张表套话核对：发现 {len(fails)} 项")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
