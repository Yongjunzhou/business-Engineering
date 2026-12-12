#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1-03 补列：只迁附录 C 步骤表的判据列与过程件总表的依据列。"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
GUIDE = ROOT / "00-文档编制工具/00-指南手册/00-文档编制通用指南.md"

TABLE = re.compile(r"表([4-9])-")
CHAPTER = re.compile(r"第\s*([4-9])\s*章")
SECTION = re.compile(r"(?<!\d)([4-9])\.(\d+)(\.\d+)?(?!\d)")


def shift_text(text: str) -> str:
    def table(m):
        return f"表{int(m.group(1)) + 1}-"

    def chapter(m):
        if "号" in text[max(0, m.start() - 12):m.start()]:
            return m.group(0)
        return f"第 {int(m.group(1)) + 1} 章"

    def section(m):
        if "号" in text[max(0, m.start() - 12):m.start()]:
            return m.group(0)
        tail = m.group(3) or ""
        return f"{int(m.group(1)) + 1}.{m.group(2)}{tail}"

    text = TABLE.sub(table, text)
    text = CHAPTER.sub(chapter, text)
    return SECTION.sub(section, text)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def join_cells(items: list[str]) -> str:
    return "|" + "|".join(items) + "|"


def shift_table_column(lines: list[str], marker: str, colname: str) -> int:
    start = next(i for i, l in enumerate(lines) if l.startswith(marker))
    header = None
    for i in range(start, len(lines)):
        if not lines[i].strip().startswith("|"):
            continue
        h = cells(lines[i])
        if colname in h:
            header = i
            break
    if header is None:
        raise SystemExit(f"未找到表头：{marker} / {colname}")
    idx = cells(lines[header]).index(colname)
    n = 0
    for i in range(header + 2, len(lines)):
        if not lines[i].strip().startswith("|"):
            break
        parts = cells(lines[i])
        if len(parts) <= idx:
            continue
        parts[idx] = shift_text(parts[idx])
        lines[i] = join_cells(parts)
        n += 1
    return n


def main() -> int:
    lines = GUIDE.read_text(encoding="utf-8").splitlines()
    a = shift_table_column(lines, "#### 七阶步骤", "判据")
    b = shift_table_column(lines, "#### 过程件总表", "依据")
    GUIDE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"判据列 {a} 行；依据列 {b} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
