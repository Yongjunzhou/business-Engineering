#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字段契约核对：过程模板与过程表要有字段契约，五项齐，角色四值，必填三值。

用法：
    python 27-字段契约核对.py <指南.md>

判据：5.7 字段契约规则；9.1 表9-2 第十一项；B-20。
只报不改。有缺项或坏值退出码 1，全过退出码 0。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import cells_plain as cells  # noqa: E402

HEADER = ("字段名称", "是否必填", "填写角色", "判据条款", "缺项后果")
ROLES = {"主笔", "工具", "审查代理", "确认人"}
REQ_OK = ("必填", "条件必填", "选填")
TABLES = ("表4-4：", "表4-5：", "表5-1：", "表8-2：", "表A-1：",
          "表A-2：", "表A-3：", "表A-4：", "表C-1：", "表C-2：")


def block(lines: list[str], idx: int) -> list[str]:
    j = idx + 1
    while j < len(lines) and not lines[j].startswith("#"):
        j += 1
    return lines[idx:j]


def contract(bl: list[str]) -> list[str]:
    for i, line in enumerate(bl):
        if "字段契约" in line:
            rows = []
            for x in bl[i + 1:]:
                if x.startswith("|"):
                    rows.append(x)
                elif rows:
                    break
            return rows
    return []


def audit(rows: list[str]) -> list[str]:
    errors = []
    if not rows:
        return ["字段契约表缺失"]
    header = cells(rows[0])
    if tuple(header[:5]) != HEADER:
        errors.append("表头不是五栏：" + "｜".join(header))
        return errors
    for row in rows[1:]:
        cs = cells(row)
        if len(cs) < 5 or not cs[0] or set(cs[0]) <= set("-: "):
            continue
        if not (cs[1].startswith("必填") or cs[1].startswith("条件必填") or cs[1] == "选填"):
            errors.append("必填值不合法：" + row)
        if cs[2] not in ROLES:
            errors.append("填写角色不合法：" + row)
        if not cs[3]:
            errors.append("判据条款空：" + row)
        if not cs[4]:
            errors.append("缺项后果空：" + row)
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("md_file")
    args = ap.parse_args()
    path = Path(args.md_file)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = []
    templates = 0
    passed = 0
    skipped = 0
    for i, line in enumerate(lines):
        m = re.search(r"模板编号 (D-[0-9-]+)", line)
        if not m:
            continue
        templates += 1
        bl = block(lines, i)
        text = "\n".join(bl)
        if ("指针" in text or "空白表见" in text) and "字段契约" not in text:
            skipped += 1
            continue
        errs = audit(contract(bl))
        if errs:
            errors.append((m.group(1), errs))
        else:
            passed += 1
    tables = 0
    for title in TABLES:
        idx = next((i for i, l in enumerate(lines) if l.startswith(title)), None)
        if idx is None:
            errors.append((title, ["表不存在"]))
            continue
        tables += 1
        errs = audit(contract(block(lines, idx)))
        if errs:
            errors.append((title, errs))
    print(f"模板 {templates}，通过 {passed}，单指针跳过 {skipped}；过程表 {tables}。")
    if errors:
        print(f"失败 {len(errors)} 处：")
        for name, errs in errors[:20]:
            print(f"- {name}：" + "；".join(errs[:3]))
        return 1
    print("字段契约核对全过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
