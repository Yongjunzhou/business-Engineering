#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语法解析：Markdown 表与标题的统一适配层。

由 markdown-it-py 识别标题、表格与代码围栏，保留 1 起行号映射；单元格按转义规则切分。
行号口径与旧行扫一致：表头行号为表块首行，行内不丢转义竖线；围栏与缩进代码块内的
井号与竖线不再当成标题或表格。markdown-it-py 未装时抛 依赖缺失，由命令入口退 2。
"""
from __future__ import annotations

import re
from functools import lru_cache

from 依赖守卫 import load_optional, 依赖缺失

_TABLE_SEP_RE = re.compile(r"^\|[\s:\-|]+\|$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@lru_cache(maxsize=1)
def _markdown():
    mod = load_optional("markdown_it")
    try:
        md = mod.MarkdownIt("commonmark").enable("table")
    except Exception as exc:
        raise 依赖缺失("markdown-it-py") from exc
    return md


def split_cells(line: str) -> list[str]:
    """切一行表格：去首尾竖线，\\| 还原为 |，逐格去空白。"""
    s = str(line or "").strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    parts = s.replace("\\|", "\x00").split("|")
    return [c.replace("\x00", "|").strip() for c in parts]


def is_separator(cells: list[str]) -> bool:
    """分隔行判定：每格只含 - : 与空白（与旧 parse_tables 口径一致）。"""
    return all(set(c) <= set("-: ") for c in cells)


def is_separator_line(line: str) -> bool:
    """表格回填用严格分隔行：每格非空且只含 - : 与空白。"""
    cells = split_cells(line)
    return bool(cells) and all(c and set(c) <= set("-: ") for c in cells)


def heading_level(line: str) -> int:
    m = re.match(r"^(#{1,6})\s", str(line or ""))
    return len(m.group(1)) if m else 0


def _scan(lines: list[str]) -> dict:
    """扫一遍结构：围栏行、标题与 markdown-it 识别的表块区间（均 1 起行号）。"""
    if not lines:
        return {"fenced": set(), "headings": [], "token_tables": []}
    md = _markdown()
    toks = md.parse("\n".join(lines))
    fenced: set[int] = set()
    headings: list[tuple[int, str, int]] = []
    token_tables: list[tuple[int, int]] = []
    for tok in toks:
        t = getattr(tok, "type", "")
        mp = getattr(tok, "map", None)
        if t in ("fence", "code_block") and mp:
            for i in range(mp[0] + 1, mp[1] + 1):
                fenced.add(i)
        elif t == "heading_open" and mp:
            ln = mp[0] + 1
            raw = lines[ln - 1] if 1 <= ln <= len(lines) else ""
            m = _HEADING_RE.match(raw)
            if m:
                headings.append((len(m.group(1)), m.group(2).strip(), ln))
        elif t == "table_open" and mp:
            s, e = mp[0] + 1, mp[1]
            if (1 <= s <= e <= len(lines)
                    and all(lines[k - 1].lstrip().startswith("|") for k in range(s, e + 1))):
                token_tables.append((s, e))
    headings.sort(key=lambda x: x[2])
    return {"fenced": fenced, "headings": headings, "token_tables": token_tables}


def _block_table(block: list[tuple[int, str]], is_token: bool) -> dict:
    header_cells = split_cells(block[0][1])
    rows: list[tuple[int, list[str]]] = []
    sep_line = None
    for idx, (ln, line) in enumerate(block[1:], 1):
        cells = split_cells(line)
        if is_separator(cells):
            if idx == 1:
                sep_line = ln
            continue
        rows.append((ln, cells))
    if sep_line is None and len(block) > 1 and _TABLE_SEP_RE.match(block[1][1].strip()):
        sep_line = block[1][0]
    return {"header": header_cells, "rows": rows, "line": block[0][0],
            "start": block[0][0], "end": block[-1][0], "sep_line": sep_line,
            "_token": is_token}


def parse_tables_full(lines: list[str]) -> list[dict]:
    """解析全部表块：先取 markdown-it 表，再补围栏外的旧式连续竖线块；按行号排序。"""
    info = _scan(lines)
    out: list[dict] = []
    covered: set[int] = set()
    for s, e in info["token_tables"]:
        block = [(ln, lines[ln - 1]) for ln in range(s, e + 1)]
        out.append(_block_table(block, True))
        covered.update(range(s, e + 1))
    excluded = set(info["fenced"]) | covered
    cur: list[tuple[int, str]] = []

    def flush() -> None:
        nonlocal cur
        if len(cur) >= 2:
            out.append(_block_table(cur, False))
        cur = []

    for ln, line in enumerate(lines, 1):
        if ln not in excluded and line.lstrip().startswith("|"):
            cur.append((ln, line))
        elif cur:
            flush()
    if cur:
        flush()
    out.sort(key=lambda t: t["line"])
    return out


def parse_tables(text: str) -> list[dict]:
    """把 Markdown 表格解析成 header/rows；rows 每行带 1 起原始行号。"""
    full = parse_tables_full(str(text or "").splitlines())
    return [{"header": t["header"], "rows": t["rows"], "line": t["line"]} for t in full]


def parse_tables_with_lines(lines: list[str]) -> list[dict]:
    """规则集视图口径：只认 markdown-it 表且分隔行合旧正则；rows 带 1 起行号。"""
    info = _scan(lines)
    out: list[dict] = []
    for s, e in sorted(info["token_tables"]):
        if s + 1 > e:
            continue
        sep = lines[s].strip() if s < len(lines) else ""
        if not _TABLE_SEP_RE.match(sep):
            continue
        header = split_cells(lines[s - 1])
        rows: list[tuple[int, list[str]]] = []
        for ln in range(s + 2, e + 1):
            rows.append((ln, split_cells(lines[ln - 1])))
        out.append({"header": header, "rows": rows, "start": s, "end": e})
    return out


def table_blocks(lines: list[str]):
    """按连续竖线行切表块，产出原始行列表；围栏与代码块内的竖线不算。"""
    info = _scan(lines)
    fenced = info["fenced"]
    block: list[str] = []
    for ln, line in enumerate(lines, 1):
        if ln not in fenced and line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def headings(text: str) -> list[tuple[int, str, int]]:
    """ATX 标题列表 [(级, 题面, 1 起行号)]；围栏内井号不算。"""
    return _scan(str(text or "").splitlines())["headings"]


def headings_from_lines(lines: list[str]) -> list[tuple[int, int, str]]:
    """[(行下标 0 起, 级, 题面)]；按行号升序。"""
    return [(ln - 1, lv, title) for lv, title, ln in _scan(lines)["headings"]]


def find_heading(lines: list[str], prefix: str) -> int | None:
    """按行首前缀找标题（围栏外），返回 0 起下标；与旧口径一样只看行首文本。"""
    prefix = str(prefix or "").strip()
    info = _scan(lines)
    fenced = info["fenced"]
    for i, line in enumerate(lines, 1):
        if i in fenced:
            continue
        if line.strip().startswith(prefix):
            return i - 1
    return None


def section_range(lines: list[str], prefix: str) -> tuple[int, int] | None:
    """返回章节行下标区间 [start, end)；标题行来自围栏外 ATX 标题。"""
    i = find_heading(lines, prefix)
    if i is None:
        return None
    level = heading_level(lines[i])
    hs = {idx: lv for idx, lv, _ in headings_from_lines(lines)}
    j = i + 1
    while j < len(lines):
        lv = hs.get(j, 0)
        if lv and lv <= level:
            break
        j += 1
    return i, j


def section_range_by_name(lines: list[str], name: str) -> tuple[int, int] | None:
    """表格回填口径：按标题含名称找第一节，到下一个同级或更高级标题为止。"""
    hs = headings_from_lines(lines)
    start = level = None
    for idx, lv, title in hs:
        if start is None:
            if name in title:
                start, level = idx, lv
        elif lv <= level:
            return start, idx
    if start is None:
        return None
    return start, len(lines)


def heading_map(lines: list[str]) -> dict[int, str]:
    """行号（1 起）→ 最近的上一个标题文字；围栏内井号不算。"""
    hs = headings_from_lines(lines)
    out: dict[int, str] = {}
    cur = ""
    pos = 0
    for ln in range(1, len(lines) + 1):
        while pos < len(hs) and hs[pos][0] == ln - 1:
            cur = hs[pos][2].strip()
            pos += 1
        out[ln] = cur
    return out


def find_table_info(lines: list[str], header_has, section: str | None = None):
    """表格回填口径：找表头满足 header_has 且下一行是严格分隔行的表；行号与旧返回同形。"""
    lo, hi = 0, len(lines)
    if section:
        r = section_range_by_name(lines, section)
        if r is None:
            return None
        lo, hi = r
    if hi <= lo:
        return None
    full = parse_tables_full(lines[lo:hi])
    for t in full:
        header_idx = t["start"] - 1 + lo
        if not (lo <= header_idx < hi):
            continue
        if header_idx + 1 >= hi or not is_separator_line(lines[header_idx + 1]):
            continue
        header = t["header"]
        if not all(any(h in hc for hc in header) for h in header_has):
            continue
        rows: list[tuple[int, list[str]]] = []
        j = header_idx + 2
        while j < hi and lines[j].strip().startswith("|"):
            rows.append((j, split_cells(lines[j])))
            j += 1
        return {"header": header, "header_idx": header_idx, "sep_idx": header_idx + 1,
                "rows": rows, "end": j}
    return None
