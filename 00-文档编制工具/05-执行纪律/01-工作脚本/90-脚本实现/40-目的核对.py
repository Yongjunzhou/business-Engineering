#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目的核对：1.3 的目的句、四件与目标不许写成项目编排。

这是筛子，不替语义审查；五条判据仍由回执判。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

PLAN = ("先", "再", "然后", "随后", "接着", "逐关", "第一关", "本步", "下一步", "后续关")
STEP = ("输入", "产出", "下一关", "判据是", "步骤", "本步", "下一步")
PROGRESS = ("只到", "还没", "尚未", "目前", "进度")


def section(text: str, head: str) -> str:
    m = re.search(rf"^## {re.escape(head)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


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
    text = read_text(p)
    purpose = section(text, "目的")
    goal = section(text, "目标")
    fails: list[str] = []

    if not purpose:
        fails.append("缺目的节")
    else:
        lines = [l.strip() for l in purpose.splitlines() if l.strip()]
        first = next((l for l in lines if not l.startswith("-")), "")
        if any(w in first for w in PLAN):
            fails.append(f"目的句含编排词：{first[:40]}")
        if purpose.count("缺口") != 1:
            fails.append(f"缺口应一处，实为 {purpose.count('缺口')} 处")
        for key in ("缺口", "不可替代", "解锁", "边界"):
            if f"{key}：" not in purpose and f"{key}:" not in purpose:
                fails.append(f"目的缺 {key}")
        gap = next((l for l in lines if l.startswith("- 缺口")), "")
        if any(w in gap for w in PROGRESS):
            fails.append(f"缺口写成项目进度：{gap[:40]}")
        if "证据" not in purpose and "现场" not in purpose and "书目" not in purpose:
            fails.append("缺口缺证据档（书目/现场）")
        boundary = next((l for l in lines if l.startswith("- 边界")), "")
        if any(w in boundary for w in ("本步", "下一步", "后续关")):
            fails.append(f"边界写成步骤边界：{boundary[:40]}")

    if not goal:
        fails.append("缺目标节")
    elif any(w in goal for w in STEP):
        fails.append("目标写成步骤输入/产出/下一关")

    if args.report:
        print(f"目的核对：失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
