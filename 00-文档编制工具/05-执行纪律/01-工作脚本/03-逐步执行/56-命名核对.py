#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对 00-文档编制工具 下的目录名与文件名。

规则：去掉编号前缀与扩展名，汉字四到六个；`00-指南手册/` 下文件名、
README、`eos-wft06*` 与生成缓存不核。同一目录内文件编号 00 可重，其他不许重；
目录编号不许重。`NN-文档编制-*` 是同一指南的参数族，不按重号处理。

用法：
    python3 56-命名核对.py [--root 00-文档编制工具] [--report]
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count  # noqa: E402

SKIP_DIRS = {"__pycache__", ".git"}
FIXED_FILES: set[str] = set()


def stem_of(p: Path) -> str:
    if p.is_dir():
        return p.name
    return p.stem if p.suffix else p.name


def exempt_file(p: Path, root: Path) -> bool:
    rel = p.relative_to(root)
    if rel.as_posix() in FIXED_FILES:
        return True
    if len(rel.parts) == 2 and rel.parts[0] == "00-指南手册":
        return True
    name = p.name
    return name.startswith("README") or name.startswith("eos-wft06")


def exempt_module(p: Path) -> bool:
    """P-12：可导入代码模块不能以数字开头，不带号。"""
    if p.suffix != ".py" or re.match(r"^\d+-", p.name):
        return False
    return "02-脚本底座" in p.parts or "05-钩子脚本" in p.parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="00-文档编制工具")
    ap.add_argument("--report", action="store_true", help="只报告，不以违规退出")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"目录不存在：{root}")
        return 2

    problems: list[str] = []
    missing: list[str] = []
    free: list[str] = []
    for d in sorted([root] + [p for p in root.rglob("*") if p.is_dir()]):
        if any(x in SKIP_DIRS for x in d.parts):
            continue
        kids = [p for p in d.iterdir()
                if p.name not in SKIP_DIRS and not p.name.startswith(".")]
        dir_nums: dict[int, list[str]] = defaultdict(list)
        file_nums: dict[int, list[str]] = defaultdict(list)
        for p in kids:
            name = stem_of(p)
            m = re.match(r"^(\d+)-(.*)$", name)
            if not m:
                if p.is_file() and exempt_file(p, root):
                    continue
                if p.is_file() and exempt_module(p):
                    free.append(str(p.relative_to(root)))
                    continue
                missing.append(str(p.relative_to(root)))
                continue
            num = int(m.group(1))
            core = m.group(2)
            if p.is_dir():
                dir_nums[num].append(p.name)
            else:
                file_nums[num].append(p.name)
                if exempt_file(p, root):
                    continue
                n = han_count(core)
                if not (4 <= n <= 6):
                    problems.append(f"{p.relative_to(root)} | 汉字 {n} | {core}")
        for num, names in dir_nums.items():
            if len(names) > 1:
                problems.append(f"{d.relative_to(root)} | 目录重号 {num:02d} | {'、'.join(names)}")
        for num, names in file_nums.items():
            if len(names) < 2 or num == 0:
                continue
            if all(re.match(r"^\d+-文档", x) for x in names):
                continue
            problems.append(f"{d.relative_to(root)} | 文件重号 {num:02d} | {'、'.join(names)}")

    print(f"命名核对：{root}")
    print(f"违规 {len(problems)} 项；缺号 {len(missing)} 项；免号 {len(free)} 项")
    for x in problems:
        print("  违规 | " + x)
    for x in missing:
        print("  缺号 | " + x)
    for x in free:
        print("  免号 | " + x)
    if problems and not args.report:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
