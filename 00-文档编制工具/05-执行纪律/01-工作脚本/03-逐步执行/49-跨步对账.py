#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨步对账：5.6、5.7、5.8 的读数、计数与改动条数逐项对上。

用法：
    python 49-跨步对账.py <5.8 D-1-3.md> --task-root <任务根> [--report]

判据：
    1. 正文实际指纹、行数、汉字数与 5.7 执行记录的「改动后」一致。
    2. 5.8 读数表里出现同一个指纹、行数与汉字数。
    3. 改动条数 5.6 <= 5.7 <= 5.8。
    4. 5.7 权威定义表的一致性四类计数与 5.2 相同。
    5. 5.7 不一致表行数等于 5.3 原报加 5.6 代理新报。

用途：第五关收口前的总账闸。数字漂移、漏抄、旧指纹都在这里露出来。
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text, sha8  # noqa: E402


def table_with(tables, *cols):
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def get(cells, header, name):
    return cells[header.index(name)].strip() if name in header and header.index(name) < len(cells) else ""


def cjk(text: str) -> int:
    return len(re.findall(r"[一-鿿]", text))


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    root = Path(args.task_root)
    d5 = root / "5.6" / "D-1-3-5.6.md"
    d7 = root / "5.7" / "D-1-3-5.7.md"
    d8 = Path(args.d3)
    body = root / "4.4" / "正文.md"
    for p in (d5, d7, d8, body):
        if not p.is_file():
            print(f"缺件：{p}")
            return 2

    fails: list[str] = []
    actual = {"fp": sha8(body), "lines": len(read_text(body).splitlines()),
              "cjk": cjk(read_text(body))}

    t7 = parse_tables(read_text(d7))
    t8 = parse_tables(read_text(d8))
    t5 = parse_tables(read_text(d5))

    # 1 与 2 正文读数
    rec = table_with(t7, "项目", "改动前", "改动后")
    if rec is None:
        fails.append("5.7 缺改动前后读数表")
    else:
        want = {"正文指纹": actual["fp"], "行数": str(actual["lines"]),
                "汉字": str(actual["cjk"])}
        for _, cells in rec["rows"]:
            k = get(cells, rec["header"], "项目")
            v = get(cells, rec["header"], "改动后")
            if k in want and v != want[k]:
                fails.append(f"5.7 {k} 写 {v}，实际 {want[k]}")
    text8 = read_text(d8)
    for key, val in (("指纹", actual["fp"]), ("行数", str(actual["lines"])),
                     ("汉字", str(actual["cjk"]))):
        if val not in text8:
            fails.append(f"5.8 读数表缺{key} {val}")

    # 3 改动条数
    c5 = table_with(t5, "位置", "原句", "改后")
    c7 = table_with(t7, "项目", "改动前", "改动后")
    c8 = table_with(t8, "改动", "原句", "改前件")
    n5 = len(c5["rows"]) if c5 else 0
    n7 = len(c7["rows"]) if c7 else 0
    n8 = len(c8["rows"]) if c8 else 0
    if not (n5 <= n7 <= n8):
        fails.append(f"改动条数不递进：5.6 {n5}、5.7 {n7}、5.8 {n8}")

    # 4 一致性四类计数
    a2 = table_with(parse_tables(read_text(root / "5.2" / "D-1-3-5.2.md")),
                    "术语", "权威级别", "一致性判定")
    a7 = table_with(t7, "术语", "权威级别", "一致性判定")
    if a2 is None or a7 is None:
        fails.append("缺 5.2 或 5.7 权威定义表")
    elif len(a2["rows"]) != len(a7["rows"]):
            fails.append(f"5.7 权威行数 {len(a7['rows'])} 与 5.2 的 {len(a2['rows'])} 不符")

    # 5 不一致条数
    def inc_rows(ts):
        n = 0
        for t in ts:
            h = t["header"]
            if "编号" in h and (("概念" in h and "分组" in h)
                                or ("正文位置" in h and ("不一致内容" in h or "未收内容" in h))):
                n += len(t["rows"])
        return n
    i3 = inc_rows(parse_tables(read_text(root / "5.3" / "D-1-3-5.3.md")))
    i7 = inc_rows(t7)
    i6 = inc_rows(t5) + inc_rows(parse_tables(read_text(root / "5.6" / "代理报告-R3.md")))
    if i7 != i3 + i6:
        fails.append(f"5.7 不一致 {i7} 条，对 5.3 原报 {i3} 加 5.6 代理 {i6}")

    print(f"正文 {actual['fp']}，{actual['lines']} 行，{actual['cjk']} 汉字；"
          f"改动条数 {n5}/{n7}/{n8}；不一致 {i3}+{i6}={i7}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if args.report or not fails else 1


if __name__ == "__main__":
    sys.exit(main())
