#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行号核对：概念不一致与同词同义表引的行，逐行回正文核。

用法：
    python 47-行号核对.py <D-1-3.md> --task-root <任务根> [--body 4.4/正文.md] [--report]

两种表各按表头认：
    不一致表 编号 | 概念 | 分组 | 位置 | 依据
        位置写 文件:行；该行须含概念的第一个词。
    同词表   词 | 本篇用法 | 前序用法 | 再次用法
        再次用法写「第 N 行」的，该行须含这个词；写「仅一次」而正文出现不止一次的，判失败。

用途：5.3 与 5.5 的落行闸。引错行、写「仅一次」而实际多次，都会在这里露出来。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402


def resolve(spec: str, task_root: Path):
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", spec)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", spec)
    if not m:
        return None, None
    p = Path(m.group(1))
    if not p.is_absolute():
        p = task_root / p
    return (p if p.is_file() else None), int(m.group(2))


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="4.4/正文.md")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2
    root = Path(args.task_root)
    body_path = Path(args.body)
    if not body_path.is_absolute():
        body_path = root / body_path
    if not body_path.is_file():
        print(f"正文打不开：{body_path}")
        return 2
    body = read_text(body_path)
    lines = body.splitlines()
    fails: list[str] = []
    checked = 0

    for t in parse_tables(read_text(d3)):
        h = t["header"]
        if all(c in h for c in ("编号", "概念", "位置")):
            ci, li = h.index("概念"), h.index("位置")
            for _, cells in t["rows"]:
                if ci >= len(cells) or li >= len(cells):
                    continue
                concept, loc = cells[ci].strip(), cells[li].strip()
                checked += 1
                path, line = resolve(loc, root)
                if path is None:
                    fails.append(f"不一致表位置打不开：{loc}")
                    continue
                text = read_text(path).splitlines()
                if line < 1 or line > len(text):
                    fails.append(f"不一致表行号越界：{loc}")
                    continue
                token = re.split(r"[、，,/]", concept)[0].strip()
                if token and token not in text[line - 1]:
                    fails.append(f"不一致表该行没有「{token}」：{loc}")
        elif all(c in h for c in ("词", "再次用法")):
            wi, ai = h.index("词"), h.index("再次用法")
            for _, cells in t["rows"]:
                if wi >= len(cells) or ai >= len(cells):
                    continue
                word, again = cells[wi].strip(), cells[ai].strip()
                checked += 1
                count = body.count(word)
                m = re.search(r"第\s*(\d+)\s*行", again)
                if "仅一次" in again:
                    if count > 1:
                        fails.append(f"「{word}」写仅一次，正文出现 {count} 次")
                    continue
                if m:
                    n = int(m.group(1))
                    if n < 1 or n > len(lines):
                        fails.append(f"「{word}」再次用法行号越界：{n}")
                    elif word not in lines[n - 1]:
                        fails.append(f"「{word}」不在第 {n} 行")

    print(f"核对 {checked} 行，失败 {len(fails)} 条")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if args.report or not fails else 1


if __name__ == "__main__":
    sys.exit(main())
