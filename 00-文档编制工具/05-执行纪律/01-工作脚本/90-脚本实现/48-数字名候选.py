#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数字名候选：按数词加量词或名词抽候选，供 6.2 数字与喻体清单逐条处置。

用法：
    python 48-数字名候选.py <正文.md> [--report]
    python 48-数字名候选.py <D-1-3-结果记录-6.2.md> --task-root <任务根>
        [--body 4.4/正文.md] [--table <清单>] [--report]

口径：
    只扫散文行；标题、表格、引文块、代码块与分隔线不计。
    数词加量词或名词抽候选；年份、版本号与百分数不算。
    本脚本只报候选与核对覆盖，不判处置、不改文件。

覆盖：
    给了 --task-root 或 --table 时，核数字名表的行数与 (行号, 候选) 对，
    与候选表逐条相等；不等即退出 1。

退出码：0 覆盖相等或不核覆盖；1 覆盖不等；2 用法或读取错误。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

NUM = "一二三四五六七八九十百千两0-9"
UNIT = ("样项步章处条类件个种份张套级栏节册篇行轮层段块句词页本名位家次遍道路组批回字人天周月年"
        "版处")
PAT = re.compile(rf"([{NUM}]+)(样|项|步|章|处|条|类|件|个|种|份|张|套|级|栏|节|册|篇|行|轮|层|段|块|句|词|页|本|名|位|家|次|遍|道|路|组|批|回|字|人|天|周|月|年|版)")
YEAR = re.compile(r"^(19|20)\d{2}$")


def prose_lines(path: Path):
    in_code = False
    for no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s:
            continue
        if s.startswith("#") or s.startswith("|") or s.startswith(">") or s.startswith("---"):
            continue
        yield no, s


def candidates(body: Path):
    out = []
    for no, line in prose_lines(body):
        for m in PAT.finditer(line):
            num, unit = m.group(1), m.group(2)
            if YEAR.match(num) and unit == "年":
                continue
            if "%" in line[max(0, m.end() - 1):m.end() + 1]:
                continue
            lo = max(0, m.start() - 12)
            hi = min(len(line), m.end() + 12)
            out.append((no, m.group(0), line[lo:hi]))
    return out


def table_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "行号" in h and "候选" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                def cell(name):
                    return row[h.index(name)].strip() if name in h and h.index(name) < len(row) else ""
                rows.append((cell("行号"), cell("候选"), cell("处置")))
            return rows
    return None


def term_table(body: Path) -> set[str]:
    """正文术语表里的词条名。"""
    terms = set()
    for t in parse_tables(read_text(body)):
        h = t["header"]
        if "术语" in h and ("本文定义" in h or "定义" in h):
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("术语")
                if i < len(row):
                    terms.add(row[i].strip())
    return terms


def disp_fails(rows, body: Path) -> list[str]:
    """处置口径的机械核：术语表有定义、成员已点名、次序三类须有正文依据。"""
    fails = []
    text_lines = body.read_text(encoding="utf-8").splitlines()
    terms = term_table(body)
    for ln, cand, disp in rows:
        try:
            line = text_lines[int(ln) - 1]
        except (ValueError, IndexError):
            continue
        if "术语表有定义" in disp:
            if not any(cand in t or t in cand for t in terms):
                fails.append(f"第 {ln} 行「{cand}」称术语表有定义，术语表查不到")
        if "成员已在句中" in disp:
            if line.count("、") < 2 and "（" not in line:
                fails.append(f"第 {ln} 行「{cand}」称成员已在句中点名，行内没有成员列举")
        if "次序" in disp:
            if "第" not in line and "最后" not in line and "哪一版" not in line:
                fails.append(f"第 {ln} 行「{cand}」称次序用法，行内没有次序标记")
    return fails


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--table", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    src = Path(a.file)
    table = Path(a.table) if a.table else None
    if a.task_root:
        root = Path(a.task_root)
        table = table or src
        body = Path(a.body) if a.body else root / "4.4" / "正文.md"
    else:
        body = Path(a.body) if a.body else src
        table = table or None

    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    rows = candidates(body)
    print(f"候选 {len(rows)} 处")
    print("")
    print("| 行号 | 候选 | 上下文 |")
    print("|---|---|---|")
    for no, cand, ctx in rows:
        print(f"| {no} | {cand} | {ctx} |")

    if table is None:
        return 0
    if not table.is_file():
        print(f"清单不存在：{table}")
        return 2
    listed = table_rows(table)
    if listed is None:
        print(f"FAIL  {table.name}：没有行号与候选两栏的数字名表")
        return 0 if a.report else 1
    want = [(str(no), cand) for no, cand, _ in rows]
    listed_pairs = [(x[0], x[1]) for x in listed]
    ok = listed_pairs == want
    print("")
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {len(listed)}，候选 {len(want)}")
    if not ok:
        only_table = [x for x in listed_pairs if x not in want]
        only_body = [x for x in want if x not in listed_pairs]
        if len(listed) != len(want):
            print(f"差 {len(listed) - len(want):+d} 行")
        for x in only_table[:10]:
            print(f"- 表多：{x[0]} {x[1]}")
        for x in only_body[:10]:
            print(f"- 表漏：{x[0]} {x[1]}")
    for f in disp_fails(listed, body):
        print(f"- 处置不实：{f}")
        ok = False

    # 接 16 号覆盖核对：数字名表行数对候选数，并核稿指纹。
    r = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("16-覆盖核对.py")),
         "数字名", "--expect", str(len(want)), "--table", str(table),
         "--file", str(body)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    print(r.stdout.strip())
    ok = ok and r.returncode == 0
    return 0 if (a.report or ok) else 1


if __name__ == "__main__":
    sys.exit(main())
