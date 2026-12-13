#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段不适用核对：七阶每一阶都停一次；无产出的写明不适用理由。

用法：
    python 61-阶段不适用核对.py --task-root <根> [--file <入口页>] [--report]

口径：
    入口页的阶段产出表一阶一行，表头含「阶段」与「交付内容」。
    缺阶、交付内容为空、写不适用却无理由，三种即 FAIL。
    不适用理由可写在交付内容里，也可写在同表的「理由」或「说明」列。
    判据见 3.4 表3-3 第 5 条与 8.5。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

STAGES = ("目的确立", "原料选取", "框架设计", "正文编写",
          "概念审查", "文字定稿", "成稿交付")
NA_WORDS = ("不适用", "无产出", "无交付", "无本阶段产出")
REASON_MIN = 4


def entry_file(task_root: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = task_root / p
        return p if p.is_file() else None
    for cand in (task_root / "10-入口" / "00-入口文件.md",
                 task_root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def cell(row: list[str], header: list[str], name: str) -> str:
    i = next((k for k, h in enumerate(header) if name in h), None)
    return row[i].strip() if i is not None and i < len(row) else ""


def stage_table(text: str):
    for t in parse_tables(text):
        h = t["header"]
        if any("阶段" in x for x in h) and any("交付" in x for x in h):
            return t
    return None


def reason_of(value: str, extra: str) -> str:
    for w in NA_WORDS:
        if w not in value:
            continue
        tail = value.split(w, 1)[1]
        tail = re.sub(r"^[\s：:，,。；;（(]+", "", tail)
        tail = re.sub(r"[）)]+$", "", tail).strip()
        return tail or extra
    return extra


def check(text: str) -> list[str]:
    table = stage_table(text)
    if table is None:
        return ["入口页缺阶段产出表：表头须含「阶段」与「交付内容」"]
    header = table["header"]
    rows = {cell(r, header, "阶段"): r for _, r in table["rows"]}
    fs: list[str] = []
    for stage in STAGES:
        row = next((r for name, r in rows.items() if stage in name), None)
        if row is None:
            fs.append(f"{stage} 未在阶段产出表出现；无产出的阶段也要停一次")
            continue
        value = cell(row, header, "交付")
        extra = cell(row, header, "理由") or cell(row, header, "说明")
        if not value:
            fs.append(f"{stage} 交付内容为空")
            continue
        if any(w in value for w in NA_WORDS):
            reason = reason_of(value, extra)
            if len(re.sub(r"\s+", "", reason)) < REASON_MIN:
                fs.append(f"{stage} 写不适用但未写理由")
    return fs


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--file", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    p = entry_file(task_root, args.file)
    if not p:
        print("缺入口页：读不到阶段产出表")
        return 0 if args.report else 1
    fs = check(read_text(p))
    print(f"阶段不适用核对：{p.name}，七阶")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  七阶停一次与不适用理由"
          + ("，有发现" if fs else "，齐"))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
