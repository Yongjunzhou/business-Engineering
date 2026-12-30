#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核验重做产出：GC-19 十二列、14 行连续；证据 14 份在；源构件未动（只读清单）。"""
import json
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE
while not (REPO / "00-文档编制工具-pro").is_dir():
    REPO = REPO.parent
W = REPO / ".ai-agent" / "work" / "测试-20261230"
cols = ["记录编号", "构件编号", "构件版本", "用例编号", "依据编号", "用例类别", "测试输入",
        "期望结果", "实际结果", "处理结论", "执行人员", "记录状态"]
rows = [json.loads(l) for l in (W / "GC-19构件测试记录.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
print("GC 行数", len(rows))
bad = []
for i, r in enumerate(rows, 1):
    if list(r.keys()) != cols:
        bad.append((i, list(r.keys())))
    if r["用例编号"] != f"TC-GJ-19-{i:02d}":
        bad.append((i, r["用例编号"]))
    if r["处理结论"] != "通过；通过项 1 项；不符合项 0 项":
        bad.append((i, r["处理结论"]))
print("列/编号/结论异常", bad)
# 61 原文比对
import re
t = (REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-19 确认登记程序与记录模板/61-构件测试用例.md").read_text(encoding="utf-8")
cur = {}
p61 = {}
for line in t.splitlines():
    m = re.match(r"^(用例编号|测试输入|期望结果)：(.*)$", line.strip())
    if m:
        k, v = m.group(1), m.group(2).strip()
        if k == "用例编号":
            cur = {"用例编号": v}; p61[v] = cur
        else:
            cur[k] = v
mismatch = []
for r in rows:
    s = p61[r["用例编号"]]
    if r["测试输入"] != s["测试输入"]:
        mismatch.append((r["用例编号"], "测试输入"))
    if r["期望结果"] != s["期望结果"]:
        mismatch.append((r["用例编号"], "期望结果"))
print("与 61 原文不一致项", mismatch)
ev = W / "检查证据" / "GJ-19"
missing = [f"TC-GJ-19-{i:02d}-重做.txt" for i in range(1, 15) if not (ev / f"TC-GJ-19-{i:02d}-重做.txt").is_file()]
print("缺证据", missing)
old = ev / "旧记录-GC-19-停步版.jsonl"
print("旧记录存在", old.is_file(), "行数", len([l for l in old.read_text(encoding="utf-8").splitlines() if l.strip()]) if old.is_file() else 0)
print("回执存在", (W / "回执-重做-GJ-19.md").is_file())
print("测试输入样例 TC-01:", p61["TC-GJ-19-01"]["测试输入"])
print("GC TC-01 结论:", rows[0]["处理结论"])
