# -*- coding: utf-8 -*-
"""按 61-构件测试用例.md 原文（v1.1）与 重做-执行结果.json 生成 GC-15 构件测试记录（重做）。"""
import json
import re
from pathlib import Path

WORK = Path(__file__).resolve().parent
TASK = WORK.parent
REPO = WORK.parents[3]
CASE = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-15 阶段七执行规程与阶段表" / "61-构件测试用例.md"
OUT = TASK / "GC-15构件测试记录.jsonl"
RES = json.loads((WORK / "重做-执行结果.json").read_text(encoding="utf-8"))

text = CASE.read_text(encoding="utf-8")
cases = {}
cur = None
for line in text.splitlines():
    m = re.match(r"^(用例编号|依据编号|用例类别|用例名称|测试输入|操作命令|期望结果)：(.+)$", line.strip())
    if m:
        k, v = m.group(1), m.group(2).strip()
        if k == "用例编号":
            cur = v
            cases[cur] = {}
        cases[cur][k] = v

lines = []
for cid in sorted(cases):
    c = cases[cid]
    r = RES[cid]
    if r["passed"]:
        concl = "通过；通过项 1 项；不符合项 0 项"
    else:
        concl = f"不通过；通过项 0 项；不符合项 1 项；停在 {cid}"
    row = {
        "记录编号": "GC-15",
        "构件编号": "GJ-15",
        "构件版本": "v1.1",
        "用例编号": cid,
        "依据编号": c["依据编号"],
        "用例类别": c["用例类别"],
        "测试输入": c["测试输入"],
        "期望结果": c["期望结果"],
        "实际结果": r["actual"],
        "处理结论": concl,
        "执行人员": "测试执行人员 2026-12-30",
        "记录状态": "已登记",
    }
    lines.append(json.dumps(row, ensure_ascii=False))
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("rows", len(lines), "->", OUT)
