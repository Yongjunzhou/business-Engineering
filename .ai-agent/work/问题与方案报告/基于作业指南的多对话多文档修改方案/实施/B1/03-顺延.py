#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1-03 旧章顺延：章号、节号、表号与交叉引用整体后移一位。

三段保护：新第 4 章、附录 C 旧号对照、目录与读法两处手改行。
附录 C 步骤表只移判据列，步号与输入栏不动；过程件总表只移依据列，序号不动。
外部文档引用按「号」字识别，不改。
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
GUIDE = ROOT / "00-文档编制工具/00-指南手册/00-文档编制通用指南.md"
OUT = HERE / "03-旧章顺延.md"

HEADING = re.compile(r"^(#{2,4}) ([4-9])(?=[ .])")
TABLE = re.compile(r"表([4-9])-")
CHAPTER = re.compile(r"第\s*([4-9])\s*章")
SECTION = re.compile(r"(?<!\d)([4-9])\.(\d+)(\.\d+)?(?!\d)")


def shift_text(text: str, count: dict) -> str:
    def table(m):
        count["table"] += 1
        return f"表{int(m.group(1)) + 1}-"

    def chapter(m):
        if "号" in text[max(0, m.start() - 12):m.start()]:
            return m.group(0)
        count["chapter"] += 1
        return f"第 {int(m.group(1)) + 1} 章"

    def section(m):
        if "号" in text[max(0, m.start() - 12):m.start()]:
            return m.group(0)
        count["section"] += 1
        tail = m.group(3) or ""
        return f"{int(m.group(1)) + 1}.{m.group(2)}{tail}"

    text = TABLE.sub(table, text)
    text = CHAPTER.sub(chapter, text)
    text = SECTION.sub(section, text)
    return text


def cells(line: str) -> list[str]:
    return line.strip().strip("|").split("|")


def join_cells(items: list[str]) -> str:
    return "|" + "|".join(items) + "|"


def shift_column(lines: list[str], start: int, end: int, colname: str, count: dict) -> None:
    header = cells(lines[start + 2])
    if colname not in header:
        return
    idx = header.index(colname)
    for i in range(start + 3, end):
        line = lines[i]
        if not line.strip().startswith("|"):
            continue
        parts = cells(line)
        if len(parts) <= idx:
            continue
        parts[idx] = shift_text(parts[idx], count)
        lines[i] = join_cells(parts)


def main() -> int:
    lines = GUIDE.read_text(encoding="utf-8").splitlines()
    newstart = next(i for i, l in enumerate(lines) if l.startswith("## 4 工作项与写权"))
    oldstart = next(i for i, l in enumerate(lines) if l.startswith("## 4 过程与控制"))
    stepstart = next(i for i, l in enumerate(lines) if l.startswith("#### 七阶步骤"))
    stepend = next(i for i, l in enumerate(lines) if l.startswith("#### 过程件总表"))
    procstart = stepend
    procend = next(i for i, l in enumerate(lines) if l.startswith("#### 旧号对照"))
    mapstart = procend
    mapend = next(i for i, l in enumerate(lines) if l.startswith("### 附录 D"))

    count = {"heading": 0, "table": 0, "chapter": 0, "section": 0}

    shift_column(lines, stepstart, stepend, "判据", count)
    shift_column(lines, procstart, procend, "依据", count)

    out = []
    for i, line in enumerate(lines):
        if newstart <= i < oldstart:
            out.append(line)
            continue
        if stepstart <= i < stepend or procstart <= i < procend:
            out.append(line); continue
        if mapstart <= i < mapend:
            out.append(line); continue
        if "第 4 章 工作项与写权" in line or "读法按用途分三路" in line:
            out.append(line); continue
        if line.startswith("#"):
            m = HEADING.match(line)
            if m:
                line = f"{m.group(1)} {int(m.group(2)) + 1}" + line[m.end():]
                count["heading"] += 1
            out.append(line); continue
        out.append(shift_text(line, count))

    GUIDE.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = [
        "# B1-03 旧章顺延记录",
        "",
        "> 批次：B1｜步骤：B1-03｜对象：00 号《文档编制通用指南》｜日期：2026-12-12",
        "",
        "## 一 章号映射",
        "",
        "| 旧章 | 新章 | 内容 |",
        "|---|---|---|",
        "| 1 至 3 | 1 至 3 | 不变 |",
        "| 无 | 4 | 工作项与写权 |",
        "| 4 | 5 | 过程与控制 |",
        "| 5 | 6 | 步骤与证据 |",
        "| 6 | 7 | 各阶段判据 |",
        "| 7 | 8 | 审查与验收 |",
        "| 8 | 9 | 异常与记录 |",
        "| 9 | 10 | 附录 |",
        "",
        "## 二 迁移计数",
        "",
        "| 项 | 数 |",
        "|---|---:|",
        f"| 章、节标题 | {count['heading']} |",
        f"| 表号引用 | {count['table']} |",
        f"| 第 N 章引用 | {count['chapter']} |",
        f"| 节号引用 | {count['section']} |",
        "",
        "## 三 保护段",
        "",
        "| 段 | 处置 |",
        "|---|---|",
        "| 新第 4 章 | 不迁；4.1 至 4.5 与表 4-1 至 4-6 保持原号 |",
        "| 附录 C 步骤表 | 只迁判据列；步号、输入、产出不动 |",
        "| 附录 C 过程件总表 | 只迁依据列；序号、件名、落点不动 |",
        "| 附录 C 旧号对照 | 不迁；本表是历史对照，不是本次迁移的映射 |",
        "| 目录与 1.3 读法 | 已手改；新章入目录，读法加第 5 章与 6.1 至 6.3 |",
        "| 外部文档引用 | 不改；01、02、03 号规则集与 05 执行纪律的节号保持原样 |",
        "",
    ]
    OUT.write_text("\n".join(report), encoding="utf-8")
    print(count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
