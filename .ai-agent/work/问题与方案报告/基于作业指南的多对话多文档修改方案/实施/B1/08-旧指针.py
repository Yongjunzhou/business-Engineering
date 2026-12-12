#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1-08 全库旧指针迁移：只动七处源件里引 00 号的 4.x 至 9.x。

规则：行内含「00 号」或「《文档编制通用指南》」时，把该行的 4.x 至 9.x
首号加一。外部文档引用按「01 号」「03 号规则集」「§」等前缀跳过。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
HERE = Path(__file__).resolve().parent
TARGETS = [
    "00-文档编制工具/05-执行纪律/00-说明文档.md",
    "00-文档编制工具/00-指南手册/10-报告编制手册编制指南.md",
    "00-文档编制工具/01-执行单/00-操作说明.md",
    "00-文档编制工具/02-规则集/01-规则集-文风优化.md",
    "00-文档编制工具/02-规则集/02-规则集-架构清单.md",
    "00-文档编制工具/02-规则集/03-规则集-代理审查.md",
    "00-文档编制工具/02-规则集/04-规则集-防偷懒.md",
    "00-文档编制工具/03-形式扫描/README.md",
    "00-文档编制工具/04-风格范例/02-风格范例-作业指南.md",
    "00-文档编制工具/04-风格范例/16-风格范例-skill.md",
]
SECTION = re.compile(r"(?<!\d)([4-9])\.(\d+)(\.\d+)?(?!\d)")
EXTERNAL = ("01 号", "02 号", "03 号", "04 号", "05 号", "10 号", "15 号", "号规则集", "§")


def shift_line(line: str, changes: list[tuple[str, str]], path: str, ln: int) -> str:
    def repl(m):
        before = line[max(0, m.start() - 10):m.start()]
        if any(x in before for x in EXTERNAL):
            return m.group(0)
        old = m.group(0)
        new = f"{int(m.group(1)) + 1}.{m.group(2)}{m.group(3) or ''}"
        changes.append((f"{path}:{ln}", old, new))
        return new

    return SECTION.sub(repl, line)


def main() -> int:
    changes: list[tuple[str, str, str]] = []
    counts = {}
    for rel in TARGETS:
        path = ROOT / rel
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        n = 0
        out = []
        for i, line in enumerate(lines, 1):
            if "00 号" in line or "《文档编制通用指南》" in line:
                before = len(changes)
                line = shift_line(line, changes, rel, i)
                n += len(changes) - before
            out.append(line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        counts[rel] = n

    log = ["# B1-08 旧指针迁移明细", "", "| 位置 | 旧号 | 新号 |", "|---|---|---|"]
    for where, old, new in changes:
        log.append(f"| {where} | {old} | {new} |")
    (HERE / "08-旧指针迁移明细.md").write_text("\n".join(log) + "\n", encoding="utf-8")
    total = sum(counts.values())
    print(f"共 {total} 处")
    for k, v in counts.items():
        print(f"  {v:3d}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
