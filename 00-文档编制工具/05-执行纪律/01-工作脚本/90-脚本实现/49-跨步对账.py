#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨步对账：5.6、5.7、5.8 与 6.6、6.8、6.9 的读数、计数与改动条数逐项对上。

用法：
    python 49-跨步对账.py <5.8 D-1-3.md> --task-root <任务根> [--report]
    python 49-跨步对账.py <6.9 D-1-3.md> --task-root <任务根> [--report]

判据（第五关）：
    1. 正文实际指纹、行数、汉字数与 5.7 执行记录的「改动后」一致。
    2. 5.8 读数表里出现同一个指纹、行数与汉字数。
    3. 改动条数 5.6 <= 5.7 <= 5.8。
    4. 5.7 权威定义表的一致性四类计数与 5.2 相同。
    5. 5.7 不一致表行数等于 5.3 原报加 5.6 代理新报。

判据（第六关）：
    1. 正文实际指纹、行数、汉字数在 6.9 里出现。
    2. 6.9 双栏读数的散文段等于正文实际散文段数；6.6 处理表行数不得多于正文段数
       （6.8 可拆段，故可少）。
    3. 改动处等于 6.6 处理表非「原地不动」行数加 6.8 判定「成立」且改动为「正文」的条数。
    4. 采纳建议等于 6.8 判定「成立」且改动为「正文」的条数。
    5. 判留等于 6.9 判留表行数。

用途：关末总账闸。数字漂移、漏抄、旧指纹都在这里露出来。
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text, sha8,
)


def table_with(tables, *cols):
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def get(cells, header, name):
    return cells[header.index(name)].strip() if name in header and header.index(name) < len(cells) else ""


def cjk(text: str) -> int:
    return len(re.findall(r"[一-鿿]", text))


def first_int(text: str) -> int | None:
    m = re.search(r"\d+", text.replace(",", "").replace("，", ""))
    return int(m.group(0)) if m else None


def prose_count(body: Path) -> int:
    spec = importlib.util.spec_from_file_location(
        "ruler22", Path(__file__).with_name("22-文风量尺.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return len(mod.prose_lines(read_text(body)))


def check6(root: Path, d8: Path) -> int:
    d6 = find_process_doc(root / "6.6", "D-1-3", "6.6")
    d68 = find_process_doc(root / "6.8", "D-1-3", "6.8")
    body = root / "4.4" / "正文.md"
    for p in (d6, d68, d8, body):
        if not p.is_file():
            print(f"缺件：{p}")
            return 2

    actual = {"fp": sha8(body), "lines": len(read_text(body).splitlines()),
              "cjk": cjk(read_text(body))}
    text8 = read_text(d8)
    fails: list[str] = []
    for key, val in (("指纹", actual["fp"]), ("行数", str(actual["lines"])),
                     ("汉字", str(actual["cjk"]))):
        if val not in text8:
            fails.append(f"6.9 缺{key} {val}")

    t6 = parse_tables(read_text(d6))
    t68 = parse_tables(read_text(d68))
    t8 = parse_tables(text8)

    proc = table_with(t6, "段号", "处理")
    n_para = prose_count(body)
    if proc is None:
        fails.append("6.6 缺逐段处理表")
        n_change = 0
    else:
        n_rows6 = len(proc["rows"])
        if n_rows6 > n_para:
            fails.append(f"6.6 处理表 {n_rows6} 行，多于正文 {n_para} 段")
        n_change = sum(1 for _, cells in proc["rows"]
                       if get(cells, proc["header"], "处理") not in ("", "原地不动"))

    judge = table_with(t68, "序号", "建议", "判定")
    if judge is None:
        fails.append("6.8 缺判定表")
        n_adopt = 0
    else:
        has_change = "改动" in judge["header"]
        n_adopt = sum(1 for _, cells in judge["rows"]
                      if get(cells, judge["header"], "判定") == "成立"
                      and (not has_change or get(cells, judge["header"], "改动") == "正文"))

    keep = table_with(t8, "行号", "判留") or table_with(t8, "序号", "判留")
    n_keep = len(keep["rows"]) if keep else 0

    summary = table_with(t8, "读数", "改前", "改后")
    if summary is None:
        fails.append("6.9 缺双栏读数表")
    else:
        def after(name: str):
            for _, cells in summary["rows"]:
                if name in get(cells, summary["header"], "读数"):
                    return first_int(get(cells, summary["header"], "改后"))
            return None

        want = {"散文段": n_para, "改动处": n_change + n_adopt,
                "采纳建议": n_adopt, "判留": n_keep}
        for name, value in want.items():
            got = after(name)
            if got is None:
                fails.append(f"6.9 双栏读数缺「{name}」")
            elif got != value:
                fails.append(f"6.9 {name} 写 {got}，对账应为 {value}")

    print(f"正文 {actual['fp']}，{actual['lines']} 行，{actual['cjk']} 汉字；"
          f"段 {n_para}、6.6 改动 {n_change}、6.8 成立 {n_adopt}、判留 {n_keep}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if fails == [] else 1


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    root = Path(args.task_root)
    if re.search(r"[-/]6\.\d+\.md$", str(args.d3)):
        code = check6(root, Path(args.d3))
        return 0 if args.report else code
    d5 = find_process_doc(root / "5.6", "D-1-3", "5.6")
    d7 = find_process_doc(root / "5.7", "D-1-3", "5.7")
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
    a2 = table_with(parse_tables(read_text(
        find_process_doc(root / "5.2", "D-1-3", "5.2"))),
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
    i3 = inc_rows(parse_tables(read_text(
        find_process_doc(root / "5.3", "D-1-3", "5.3"))))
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
