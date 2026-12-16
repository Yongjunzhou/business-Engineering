#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对脚本共用件：表格切分、表格定位、单元格取值、散文行提取与汉字计数。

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


def prose_paragraphs(text, record_titles=("修订记录",)):
    """取散文段：返回 [(行号, 段文本)]，跳过代码块、标题、表行、引用、列表与标签行。

    record_titles 里命中的节整节豁免，到下一个同级或更高级标题为止。
    """
    out, fence, in_record, record_level = [], False, False, 0
    for i, raw in enumerate(text.split("\n"), 1):
        s = raw.strip()
        if s.startswith("```"):
            fence = not fence
            continue
        if fence or not s:
            continue
        if s.startswith("#"):
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                level, title = len(m.group(1)), m.group(2)
                if any(t in title for t in record_titles):
                    record_level, in_record = level, True
                elif in_record and level <= record_level:
                    in_record, record_level = False, 0
            continue
        if in_record:
            continue
        if s.startswith("|") or s.startswith(">"):
            continue
        if re.match(r"^([-*+]|\d+[.)])\s", s):
            continue
        if re.match(r"^\*\*[^*]{1,12}\*\*：", s):
            continue
        if re.match(r"^\*\*表\d+-\d+：", s):
            continue
        if (s.startswith("**版本**：") or s.startswith("版本：")
                or re.match(r"^v\d+\.\d+（", s) or s.startswith("更早的版本段移出")
                or re.match(r"^\*\*v\d+\.\d+", s)):
            continue
        out.append((i, s))
    return out


def prose_plain_lines(lines, require_cjk=False):
    """遍历无格式散文行，产出 (行号, 去空白文本)。

    跳过代码块、空行与 #、|、>、--- 起头的行；require_cjk 时只要含汉字的行。
    """
    in_code = False
    for no, raw in enumerate(lines, 1):
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if not s or s.startswith(("#", "|", ">", "---")):
            continue
        if require_cjk and not re.search(r"[一-鿿]", s):
            continue
        yield no, s
