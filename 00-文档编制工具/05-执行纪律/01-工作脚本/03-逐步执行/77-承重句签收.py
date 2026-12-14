#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""承重句签收：核承重句表、正文、来源标记与附录对照表四样互指。

用法：
    python 77-承重句签收.py --table <承重句表> --doc <正文> [--appendix <附录>]
        [--marker-regex <正则>] [--reading-regex <正则>]
        [--reason-min 10] [--report]

判据：00 号 7.4.9。

    T1 表到正文：承重句表第四列的定稿句子在正文逐字出现。
    T2 正文到标记：每句定稿句子之后有来源标记或本篇读法标记。
    T3 标记到附录：正文每个来源标记在附录对照表有一行。
    T4 附录到正文：附录每行指回真实节次与真实标记。
    T5 读法理由：本篇读法带理由，理由不少于 --reason-min 个汉字。

默认口径取 14 号手册：来源标记形如 `[S1 §3.1]`，附录列为
论断编号、论断所在节、来源编号、条款或页码。别的类型用参数覆盖。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

HAN = re.compile(r"[一-鿿]")
SENT_END = "。！？；"
DEFAULT_MARKER = r"\[(S\d+)\s*(§[0-9][0-9.]*)[^\]]*\]"
DEFAULT_READING = r"(?:本报告读法|本篇读法|项目读法|本报告认为)"
TABLE_COL = "定稿句子"
APP_ID = "论断编号"
APP_SECTION = "论断所在节"
APP_SOURCE = "来源编号"
APP_CLAUSE = "条款或页码"


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def cells(row: str) -> list[str]:
    body = row.strip().strip("|")
    return [c.strip().strip("*").strip() for c in body.split("|")]


def find_col(header: list[str], name: str) -> int:
    for i, h in enumerate(header):
        if name in h:
            return i
    return -1


def cell(row: list[str], idx: int) -> str:
    return row[idx].strip() if 0 <= idx < len(row) else ""


def load_table(path: Path, col: str) -> tuple[list[str], list[list[str]], int]:
    tables = parse_tables(read_text(path))
    for t in tables:
        i = find_col(t["header"], col)
        if i >= 0:
            return t["header"], [r for _, r in t["rows"]], i
    raise ValueError(f"找不到含「{col}」列的表：{path}")


class Doc:
    """正文与去空白索引，供逐字定位。"""

    def __init__(self, text: str):
        self.text = text
        self.map: list[int] = []
        buf: list[str] = []
        for i, ch in enumerate(text):
            if not ch.isspace():
                buf.append(ch)
                self.map.append(i)
        self.flat = "".join(buf)

    def find(self, sentence: str) -> list[int]:
        key = norm(sentence)
        if not key:
            return []
        out = []
        start = 0
        while True:
            j = self.flat.find(key, start)
            if j < 0:
                break
            tail = j + len(key)
            out.append(self.map[tail - 1] + 1 if tail else 0)
            start = j + 1
        return out

    def line_no(self, pos: int) -> int:
        return self.text.count("\n", 0, pos) + 1

    def tail(self, pos: int, n: int = 120) -> str:
        end = self.text.find("\n", pos)
        if end < 0:
            end = len(self.text)
        chunk = self.text[pos:end]
        if len(chunk) < 20:
            nxt = self.text.find("\n", end + 1)
            if nxt > end:
                chunk += "\n" + self.text[end + 1:nxt]
        return chunk[:n]


def find_table(doc_text: str) -> dict | None:
    for t in parse_tables(doc_text):
        if find_col(t["header"], APP_SOURCE) >= 0 and find_col(t["header"], APP_SECTION) >= 0:
            return t
    return None


def marker_pairs(text: str, pattern: re.Pattern) -> list[tuple[str, str, int]]:
    out = []
    for m in pattern.finditer(text):
        if m.lastindex and m.lastindex >= 2:
            src, clause = m.group(1), m.group(2)
        else:
            src, clause = m.group(1), ""
        out.append((src, clause, m.start()))
    return out


def row_matches(row: dict, src: str, clause: str = "") -> bool:
    if row["id"] != norm(src):
        return False
    if not clause or not row["clause"]:
        return True
    a, b = norm(clause), row["clause"]
    return a in b or b in a


def section_ok(doc_text: str, section: str) -> bool:
    s = section.strip()
    m = re.match(r"(\d+(?:\.\d+)*)", s)
    if not m:
        return False
    num = re.escape(m.group(1))
    return re.search(rf"^#{{1,6}}\s*{num}(?![\d.])", doc_text, re.M) is not None


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--doc", required=True)
    ap.add_argument("--appendix", default="")
    ap.add_argument("--marker-regex", default=DEFAULT_MARKER)
    ap.add_argument("--reading-regex", default=DEFAULT_READING)
    ap.add_argument("--reason-min", type=int, default=10)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    try:
        table_path = Path(a.table)
        doc_path = Path(a.doc)
        if not table_path.is_file() or not doc_path.is_file():
            print("用法错误：table 或 doc 不是文件")
            return 2
        header, rows, col = load_table(table_path, TABLE_COL)
        doc_text = read_text(doc_path)
        doc = Doc(doc_text)
        marker = re.compile(a.marker_regex)
        reading = re.compile(a.reading_regex)
    except (ValueError, re.error) as exc:
        print(f"用法或读取错误：{exc}")
        return 2

    findings: list[str] = []
    sentences = []
    for idx, r in enumerate(rows, 1):
        s = cell(r, col)
        if s:
            sentences.append((s, idx))
    if not sentences:
        print("用法错误：承重句表没有定稿句子")
        return 2

    # T1/T2
    positions: dict[str, list[int]] = {}
    for s, row_no in sentences:
        hits = doc.find(s)
        if not hits:
            findings.append(f"T1 正文缺句 | 表第 {row_no} 行 | {s[:36]}")
            continue
        positions[s] = hits
        ok = False
        for pos in hits:
            tail = doc.tail(pos)
            if marker.search(tail) or reading.search(tail):
                ok = True
                break
        if not ok:
            findings.append(
                f"T2 未标 | 正文第 {doc.line_no(hits[0])} 行 | {s[:36]}")

    # 附录
    app_table = None
    if a.appendix:
        try:
            h, rs, _ = load_table(Path(a.appendix), APP_SOURCE)
            app_table = {"header": h, "rows": [(0, r) for r in rs]}
        except ValueError as exc:
            print(f"用法或读取错误：{exc}")
            return 2
    else:
        app_table = find_table(doc_text)
    if app_table is None:
        print("用法或读取错误：找不到附录对照表（需来源编号与论断所在节两列）")
        return 2

    h = app_table["header"]
    i_id, i_sec = find_col(h, APP_SOURCE), find_col(h, APP_SECTION)
    i_clause = find_col(h, APP_CLAUSE)
    app_rows = []
    for row_no, r in app_table["rows"]:
        app_rows.append({
            "line": row_no,
            "id": norm(cell(r, i_id)),
            "sec": cell(r, i_sec),
            "clause": norm(cell(r, i_clause)),
        })

    # T3
    markers = marker_pairs(doc_text, marker)
    for src, clause, pos in markers:
        if not any(row_matches(r, src, clause) for r in app_rows):
            findings.append(
                f"T3 附录缺行 | 正文第 {doc.line_no(pos)} 行 | {src} {clause}")

    # T4
    for r in app_rows:
        if not r["sec"]:
            findings.append(f"T4 附录节次空 | 附录表行 {r['line']}")
            continue
        if not section_ok(doc_text, r["sec"]):
            findings.append(f"T4 附录节次指空 | 附录表行 {r['line']} | {r['sec']}")
        if not any(row_matches(r, src, clause) for src, clause, _ in markers):
            findings.append(f"T4 附录指不到标记 | 附录表行 {r['line']} | {r['id']}")

    # T5
    for m in reading.finditer(doc_text):
        after = doc_text[m.end():m.end() + 160]
        for mark in SENT_END:
            after = after.split(mark)[0]
        reason = after
        if len(HAN.findall(reason)) < a.reason_min:
            findings.append(
                f"T5 读法无理由 | 正文第 {doc.line_no(m.start())} 行 | {m.group(0)}")

    print(f"承重句 {len(sentences)}；附录行 {len(app_rows)}；标记 {len(markers)}；发现 {len(findings)}")
    if findings:
        for f in findings:
            print(f)
        return 1
    if a.report:
        print("五项全过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
