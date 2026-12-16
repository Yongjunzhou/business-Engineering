#!/usr/bin/env python3
"""停点正本形式关：除通用指南外，其他文档不得规定停点。

用法：
    python 21-停点形式.py            # 有命中退出码 1
    python 21-停点形式.py --report   # 只报告，退出码 0
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

MUST_ZERO = [
    "00-文档编制工具/00-指南手册/01-文档编制路由说明.md",
    "00-文档编制工具/00-指南手册/04-分层与调用接口.md",
    "00-文档编制工具/00-指南手册/11-通用研究报告编制手册.md",
    "00-文档编制工具/00-指南手册/12-产品数据规范编制手册.md",
    "00-文档编制工具/00-指南手册/13-产品数据范例编制手册.md",
    "00-文档编制工具/00-指南手册/14-方法与概念解析编制手册.md",
    "00-文档编制工具/00-指南手册/15-问题与方案报告编制手册.md",
    "00-文档编制工具/00-指南手册/51-通用书稿逐章编制手册.md",
    "00-文档编制工具/00-指南手册/52-架构师书稿逐章编制手册.md",
    "00-文档编制工具/00-指南手册/README.md",
    "00-文档编制工具/02-规则集合/01-文风优化.md",
    "00-文档编制工具/02-规则集合/02-架构清单.md",
    "00-文档编制工具/02-规则集合/03-代理审查.md",
]

SEAL_ONLY = [
    "CLAUDE.md",
    "10-系统工程研究/CLAUDE.md",
    ".claude/skills/doc-authoring/SKILL.md",
    ".claude/skills/next-chapter/SKILL.md",
    "10-系统工程研究/claude-memory/MEMORY.md",
    "10-系统工程研究/claude-memory/feedback-步内不停不逐步请示.md",
]

PATTERNS = [
    r"停点",
    r"一阶一停",
    r"一关一停",
    r"每步两停",
    r"一步两停",
    r"一条一停",
    r"各停一次",
    r"停两次",
    r"停顿位置",
    r"交完即停",
    r"交齐，停",
    r"停：这一阶",
    r"停点总表",
    r"每阶一停",
    r"每阶.*停",
]

# 指针、否定与描述性提法不按违规算；等级与停点不得列入，避免掩盖重复表。
ALLOW_ANY = [
    r"不是停点",
    r"不是过程停点",
    r"不设停点",
    r"不另立停点",
    r"表4-1",
    r"表4-3",
    r"表4-4",
    r"表5-4",
    r"5\.11\.4",
    r"4\.2",
    r"4\.3",
    r"4\.4",
    r"不设中间停点",
    r"中间停点数",
    r"停点判定",
    r"停点与授权",
    r"停点清单",
    r"停点正本",
    r"停点规则",
    r"越权定义停点",
    r"停点按",
    r"停点照",
    r"停点回",
    r"停点见",
    r"判停点",
    r"停点增减",
    r"停点处",
    r"停点前",
    r"停点展示",
    r"试读、停点",
    r"关口停点",
    r"中间停点",
]

ALLOW_SEAL = [
    r"表4-1",
    r"不设停点",
    r"不是停点",
    r"不是过程停点",
    r"停点正本",
]


def check_file(path: Path, allow: list[str]) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    if not path.exists():
        return [(0, f"文件不存在：{path}")]
    text = path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), start=1):
        # 记忆索引只查当前索引行；其下的历史记录是档案，不是现行规则。
        if path.name == "MEMORY.md" and not line.startswith("- ["):
            continue
        if not any(re.search(p, line) for p in PATTERNS):
            continue
        if any(re.search(a, line) for a in allow):
            continue
        hits.append((lineno, line.strip()))
    return hits


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="只报告，有命中也不退出 1")
    args = parser.parse_args()

    violations: list[tuple[str, int, str]] = []
    for rel in MUST_ZERO:
        for lineno, line in check_file(ROOT / rel, ALLOW_ANY):
            violations.append((rel, lineno, line))
    for rel in SEAL_ONLY:
        for lineno, line in check_file(ROOT / rel, ALLOW_SEAL):
            violations.append((rel, lineno, line))

    if not violations:
        print("停点正本形式关：0 处命中。")
        return 0

    for rel, lineno, line in violations:
        print(f"{rel}:{lineno}: {line}")
    print(f"停点正本形式关：{len(violations)} 处命中。")
    return 0 if args.report else 1


if __name__ == "__main__":
    sys.exit(main())
