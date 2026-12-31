#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令检查 16 条需求缺口用例登记（期望结果以需求缺口开头，按规程 3.7.6 第 2 条不作通过判定）。"""
import json, re
from datetime import datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
BOOK = REPO / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/10-系统测试用例/03-命令检查用例.md"
EVID = WORK / "检查证据/系统测试"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
t = BOOK.read_text(encoding="utf-8")
blocks = re.split(r"\n(?=### 3\.\d+ )", t)[1:]
n = 0
for b in blocks:
    g = lambda pat: (re.search(pat, b, re.M).group(1).strip() if re.search(pat, b, re.M) else "")
    cid, mid, name, exp, judge = g(r"^用例编号：(\S+)"), g(r"^指标编号：(\S+)"), g(r"^用例名称：(.+)"), g(r"^期望结果：(.+)"), g(r"^判定方式：(.+)")
    if not exp.startswith("需求缺口"):
        continue
    d = EVID / cid; d.mkdir(parents=True, exist_ok=True)
    res = {"用例编号": cid, "指标编号": mid, "用例名称": name, "判定方式": judge, "期望结果": exp,
           "实际结果": "按需求缺口登记，该项不作通过判定。", "处理结论": "需求缺口；不符合项 0 项",
           "依据": "《01-系统测试规程》v2.1 第 3.7.6 节第 2 条；用例期望结果原文写明缺真实样本或专用记录字段",
           "时刻": NOW}
    (d / "执行结果.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (d / "执行结果.txt").write_text(f"{cid} {name}（{mid}）\n\n期望结果：{exp}\n\n实际结果：{res['实际结果']}\n处理结论：{res['处理结论']}\n依据：{res['依据']}\n", encoding="utf-8")
    n += 1
print("gap cases written", n)
