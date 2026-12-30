# -*- coding: utf-8 -*-
"""按 61-构件测试用例.md 原文取八项，写重做版 GC-20 构件测试记录（构件版本 v1.1）。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASE = HERE.parent
CASE_FILE = (REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
             / "GJ-20 过程记录格式与台账结构" / "61-构件测试用例.md")
OUT = BASE / "GC-20构件测试记录.jsonl"

_spec = importlib.util.spec_from_file_location("写证据_重做", HERE / "写证据-重做.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
JUDGE = _mod.JUDGE

FAIL_CASES: set[str] = set()
VERSION = "v1.1"


def parse_cases() -> dict[str, dict]:
    text = CASE_FILE.read_text(encoding="utf-8")
    cases: dict[str, dict] = {}
    cur: dict = {}
    for line in text.splitlines():
        if line.startswith("用例编号："):
            cur = {"用例编号": line.split("：", 1)[1].strip()}
            cases[cur["用例编号"]] = cur
        elif cur and line.startswith("依据编号："):
            cur["依据编号"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("用例类别："):
            cur["用例类别"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("测试输入："):
            cur["测试输入"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("期望结果："):
            cur["期望结果"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("对应记录："):
            cur = {}
    return cases


def main() -> None:
    cases = parse_cases()
    assert len(cases) == 26, len(cases)
    lines = []
    for i in range(1, 27):
        tid = f"TC-GJ-20-{i:02d}"
        c = cases[tid]
        passed = tid not in FAIL_CASES
        actual = JUDGE[tid].replace("与期望一致，判定通过。", "与期望一致；无差异。")
        rec = {
            "记录编号": "GC-20",
            "构件编号": "GJ-20",
            "构件版本": VERSION,
            "用例编号": tid,
            "依据编号": c["依据编号"],
            "用例类别": c["用例类别"],
            "测试输入": c["测试输入"],
            "期望结果": c["期望结果"],
            "实际结果": actual,
            "处理结论": ("通过；通过项 1 项；不符合项 0 项" if passed
                         else f"不通过；通过项 0 项；不符合项 1 项；停在 {tid}"),
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("写出", OUT, "行数", len(lines))


if __name__ == "__main__":
    main()
