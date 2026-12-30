#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 60 表5-1 从 61 原文与 重做结果.json 生成 GC-34构件测试记录.jsonl。

在仓库根运行：python -X utf8 .ai-agent/work/测试-20261230/测试-GJ-34/生成GC-重做.py
输出：.ai-agent/work/测试-20261230/GC-34构件测试记录.jsonl
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
SRC = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-34 回归与试跑测试程序"
CASES = SRC / "61-构件测试用例.md"
RESULT = HERE / "重做结果.json"
OUT = WORK / "GC-34构件测试记录.jsonl"

FIELD_KEYS = ("用例编号", "依据编号", "用例类别", "用例名称", "测试输入", "期望结果")


def parse_cases() -> list[dict]:
    lines = CASES.read_text(encoding="utf-8").splitlines()
    cases: list[dict] = []
    cur: dict | None = None
    for ln in lines:
        m = re.match(r"^用例编号：(TC-GJ-34-\d+)\s*$", ln.strip())
        if m:
            if cur:
                cases.append(cur)
            cur = {"用例编号": m.group(1)}
            continue
        if cur is not None and ln.startswith("### "):
            cases.append(cur)
            cur = None
            continue
        if cur is not None:
            for k in ("依据编号", "用例类别", "用例名称", "测试输入", "期望结果"):
                if ln.startswith(k + "："):
                    cur[k] = ln[len(k) + 1:].strip()
    if cur:
        cases.append(cur)
    return cases


def main() -> int:
    cases = parse_cases()
    results = json.loads(RESULT.read_text(encoding="utf-8"))
    if len(cases) != 26:
        print("61 解析用例数不为 26：", len(cases))
        return 1
    rows = []
    for c in cases:
        cid = c["用例编号"]
        r = results[cid]
        ok = bool(r["ok"])
        conclusion = ("通过；通过项 1 项；不符合项 0 项" if ok
                      else f"不通过；通过项 0 项；不符合项 1 项；停在 {cid}")
        row = {
            "记录编号": "GC-34",
            "构件编号": "GJ-34",
            "构件版本": "v2.2",
            "用例编号": cid,
            "依据编号": c["依据编号"],
            "用例类别": c["用例类别"],
            "测试输入": c["测试输入"],
            "期望结果": c["期望结果"],
            "实际结果": r["actual"],
            "处理结论": conclusion,
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        }
        rows.append(row)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    passed = sum(1 for r in rows if r["处理结论"].startswith("通过"))
    print(f"GC-34 已写：{OUT}；共 {len(rows)} 行，通过 {passed}，不通过 {len(rows) - passed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
