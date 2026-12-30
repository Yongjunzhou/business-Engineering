# -*- coding: utf-8 -*-
"""核对重做产出：GC-09 行数、列项、结论与证据份数。"""
import json
from pathlib import Path

JOB = Path(__file__).resolve().parent
WORK = JOB.parent
gc = WORK / "GC-09构件测试记录.jsonl"
rows = [json.loads(l) for l in gc.read_text(encoding="utf-8").splitlines() if l.strip()]
cols = ["记录编号", "构件编号", "构件版本", "用例编号", "依据编号", "用例类别",
        "测试输入", "期望结果", "实际结果", "处理结论", "执行人员", "记录状态"]
ok = sum(1 for r in rows if r.get("处理结论", "").startswith("通过"))
bad = sum(1 for r in rows if r.get("处理结论", "").startswith("不通过"))
print("GC-09 行数：", len(rows))
print("列项齐全率：", sum(1 for r in rows if all(k in r and r[k] for k in cols)), "/", len(rows))
print("通过：", ok, "不通过：", bad)
print("用例编号：", rows[0]["用例编号"], "至", rows[-1]["用例编号"])
print("版本：", set(r["构件版本"] for r in rows), "状态：", set(r["记录状态"] for r in rows))
ev = sorted((WORK / "检查证据" / "GJ-09").glob("TC-GJ-09-*-重做.txt"))
print("重做证据份数：", len(ev))
print("证据判定通过份数：", sum(1 for p in ev if "→ 通过" in p.read_text(encoding="utf-8")))
print("旧记录在：", (WORK / "检查证据" / "GJ-09" / "旧记录-GC-09-停步版.jsonl").is_file())
print("样例-重做存在：", (JOB / "样例-重做").is_dir(), "旧样例在：", (JOB / "样例").is_dir())
