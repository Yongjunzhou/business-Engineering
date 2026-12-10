#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主线核对：1.4 主线与气脉不许写成项目计划和步骤推进。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

PLAN = ("先", "再", "然后", "随后", "接着", "00 号", "10/11", "逐关", "第一关", "后续关", "步骤")
STEP = ("00 号", "10/11", "步骤", "本步", "逐关", "第一关")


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
    mainline = section(text, "主线")
    qi = section(text, "气脉")
    fulfill = section(text, "兑现")
    fails: list[str] = []

    if not mainline:
        fails.append("缺主线节")
    else:
        one = mainline.splitlines()[0].strip()
        if any(w in one for w in PLAN):
            fails.append(f"主线含计划/步骤词：{one[:50]}")
        if re.search(r"\d", one):
            fails.append("主线含数字")
        if one.count("。") > 0 and len([x for x in one.split("。") if x.strip()]) > 1:
            fails.append("主线不止一句")

    if not qi:
        fails.append("缺气脉节")
    else:
        one = qi.splitlines()[0].strip()
        if not one.endswith(("？", "?")):
            fails.append("气脉不以问号结尾")
        if any(w in one for w in STEP):
            fails.append(f"气脉含步骤/项目词：{one[:50]}")

    for key in ("兑现形态", "各次兑现", "篇型"):
        if f"{key}：" not in fulfill and f"{key}:" not in fulfill:
            fails.append(f"兑现状缺 {key}")

    if args.report:
        print(f"主线核对：失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
