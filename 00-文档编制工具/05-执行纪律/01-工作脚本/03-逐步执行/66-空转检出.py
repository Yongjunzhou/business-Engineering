#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空转检出：判读理由同一占比超过五成即报；另核 6.7 断点对 6.8 冷读。

用法：
    python 66-空转检出.py <步目录> [--report]

判据：00 号 7.6.5、7.6.6、7.6.9「同一判读理由占比超过五成，按空转退回」；
04 号 2.2 批量形态。只扫白名单表，不扫 D-1 留痕件。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

WHITELIST = {
    "数字与喻体清单.md": "处置",
    "逐段处理表.md": "依据",
    "判留表.md": "处置",
    "功能句表.md": "功能句型",
}
MIN_ROWS = 5
LIMIT = 0.5


def reason_buckets(path: Path, column: str) -> tuple[int, str, float]:
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if column not in h:
            continue
        i = h.index(column)
        vals = [row[i].strip() for _, row in t["rows"]
                if i < len(row) and row[i].strip()]
        if not vals:
            return 0, "", 0.0
        counts: dict[str, int] = {}
        for v in vals:
            counts[v] = counts.get(v, 0) + 1
        top, n = max(counts.items(), key=lambda x: x[1])
        return len(vals), top, n / len(vals)
    return 0, "", 0.0


def check_cross(step: Path) -> list[str]:
    if step.name != "6.7":
        return []
    p = step / "断点清单.md"
    q = step.parent / "6.8" / "冷读回执.md"
    if not p.is_file() or not q.is_file():
        return []
    rows = [l for l in read_text(p).splitlines()
            if l.startswith("|") and not l.startswith("|---") and "序号" not in l]
    cold = [l for l in read_text(q).splitlines()
            if l.startswith("|") and not l.startswith("|---") and "序号" not in l]
    if len(rows) < len(cold):
        return [f"6.7 断点 {len(rows)} 少于 6.8 冷读 {len(cold)}，且未逐条报备"]
    return []


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    step = Path(args.step_dir).resolve()
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    fails = 0
    for name, col in WHITELIST.items():
        p = step / name
        if not p.is_file():
            continue
        n, top, ratio = reason_buckets(p, col)
        if n < MIN_ROWS:
            continue
        mark = "FAIL" if ratio > LIMIT else "PASS"
        print(f"[{mark}] {name}「{col}」{n} 行；最高「{top}」{ratio:.1%}")
        if ratio > LIMIT:
            fails += 1
    for x in check_cross(step):
        print(f"[FAIL] {x}")
        fails += 1
    print(f"{'FAIL' if fails else 'PASS'}  空转比例与跨步断点")
    return 0 if (args.report or not fails) else 1


if __name__ == "__main__":
    sys.exit(main())
