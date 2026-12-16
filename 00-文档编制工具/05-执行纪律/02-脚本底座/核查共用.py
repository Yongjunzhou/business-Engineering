#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对脚本共用件：表格单元格切分与汉字计数。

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
