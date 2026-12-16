#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对脚本共用件：表格切分、表格定位、单元格取值与汉字计数。

只做纯函数，不带判据；判据在各查脚本与规则集。
"""

from __future__ import annotations

import re

HAN_RE = re.compile(r"[\u4e00-\u9fff]")


def han_count(text: str) -> int:
    return len(HAN_RE.findall(str(text or "")))


def cells_plain(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def cells_emphasis(row: str) -> list[str]:
    body = row.strip().strip("|")
    return [c.strip().strip("*").strip() for c in body.split("|")]


def cells_escaped(line: str) -> list[str]:
    s = line.strip().strip("|")
    parts = s.replace("\\|", "\x00").split("|")
    return [c.replace("\x00", "|").strip() for c in parts]


def table_blocks(lines):
    """按连续竖线行切表块，逐块产出原始行列表（含表头与分隔行）。"""
    block = []
    for line in lines:
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def table_with(tables, *cols):
    """在 parse_tables 结果里按表头全等含列取第一张表；没有给 None。"""
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def cell_exact(cells, header, name):
    """按列名全等取值：去空白，缺列或越界给空串。"""
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def col_index(header, name):
    """按列名包含找列序；没有给 -1。"""
    for i, h in enumerate(header):
        if name in h:
            return i
    return -1
