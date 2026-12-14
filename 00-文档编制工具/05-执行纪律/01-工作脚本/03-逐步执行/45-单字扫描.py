#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单字扫描：找出可能是单字代双字的候选，交主笔拿判据卡判。

用法：
    python 45-单字扫描.py <正文.md> [--report]
    python 45-单字扫描.py <D-1-3-结果记录-6.6.md> --task-root <任务根>
        [--body 4.4/正文.md] [--table <单字与指代处理表>] [--report]

口径：
    只扫散文行；标题、表格、引文块、代码块不计。
    目标字用 01 号规则集的单字表，加交、发。
    目标字左右邻字能组成下方允许词表的，跳过；
    其余报候选，附上下文，由主笔判是不是单字代双字。
    本脚本只报候选，不判对错，不改文件。

覆盖：
    给了 --task-root 或 --table 时，核单字表的行数与 (行号, 字) 对，
    与候选表逐条相等；不等即退出 1。
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import parse_tables, read_text  # noqa: E402

TARGETS = "管判带分持归缺写过记核交发"
ALLOW = {
    "管": ("管理", "管道", "管家", "管控", "管制"),
    "判": ("判断", "判定", "判据", "评判"),
    "带": ("带有", "带来", "带走", "带到"),
    "分": ("分为", "分别", "分工", "分开", "分析", "分支", "分钟", "总分", "评分", "得分"),
    "持": ("持有", "持续", "保持", "主持"),
    "归": ("归属", "归于", "归纳", "归到"),
    "缺": ("缺少", "缺失", "缺陷", "缺口"),
    "写": ("书写", "写下", "写明", "填写", "写作", "写坏", "写对", "写错"),
    "过": ("通过", "经过", "超过", "过后", "过不了", "走过", "做过", "试过", "学过", "看过"),
    "记": ("记录", "登记", "记住", "记载", "记下", "标记"),
    "核": ("核对", "核实", "核算", "核心", "复核"),
    "交": ("交付", "交办", "交给", "交齐", "交回", "提交", "交接"),
    "发": ("发放", "发生", "发现", "发送", "发布", "发起", "发出"),
}
PARTICLES = "的了着过吗呢吧啊"
ALLOW3 = {"过不了"}


def prose_lines(path: str):
    in_code = False
    for no, raw in enumerate(io.open(path, encoding="utf-8"), 1):
        line = raw.rstrip("\n")
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("|") or s.startswith(">") or s.startswith("---"):
            continue
        yield no, s


def table_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "行号" in h and "字" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                ln = row[h.index("行号")].strip() if h.index("行号") < len(row) else ""
                ch = row[h.index("字")].strip() if h.index("字") < len(row) else ""
                rows.append((ln, ch))
            return rows
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--table", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    table = Path(a.table) if a.table else None
    if a.task_root:
        root = Path(a.task_root)
        body = Path(a.body) if a.body else root / "4.4" / "正文.md"
        table = table or Path(a.file)
    else:
        body = Path(a.body) if a.body else Path(a.file)
        table = table or None
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2

    hits = []
    for no, line in prose_lines(str(body)):
        for i, ch in enumerate(line):
            if ch not in TARGETS:
                continue
            prev = line[i - 1] if i > 0 else ""
            nxt = line[i + 1] if i + 1 < len(line) else ""
            pair_next = ch + nxt
            pair_prev = prev + ch
            trio = line[i:i + 3]
            if (pair_next in ALLOW.get(ch, ()) or pair_prev in ALLOW.get(ch, ())
                    or trio in ALLOW3):
                continue
            if nxt in PARTICLES and ch == "过":
                continue
            lo = max(0, i - 12)
            hi = min(len(line), i + 13)
            hits.append((no, ch, line[lo:hi]))

    print(f"候选 {len(hits)} 处")
    print("")
    print("| 行号 | 字 | 上下文 |")
    print("|---|---|---|")
    for no, ch, ctx in hits:
        print(f"| {no} | {ch} | {ctx} |")

    if table is None:
        return 0
    if not table.is_file():
        print(f"单字表不存在：{table}")
        return 2
    listed = table_rows(table)
    if listed is None:
        print(f"FAIL  {table.name}：没有行号与字两栏的单字表")
        return 0 if a.report else 1
    want = [(str(no), ch) for no, ch, _ in hits]
    ok = listed == want
    print("")
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {len(listed)}，候选 {len(want)}")
    if not ok:
        only_table = [x for x in listed if x not in want]
        only_body = [x for x in want if x not in listed]
        if len(listed) != len(want):
            print(f"差 {len(listed) - len(want):+d} 行")
        for x in only_table[:10]:
            print(f"- 表多：{x[0]} {x[1]}")
        for x in only_body[:10]:
            print(f"- 表漏：{x[0]} {x[1]}")
    return 0 if (a.report or ok) else 1


if __name__ == "__main__":
    sys.exit(main())
