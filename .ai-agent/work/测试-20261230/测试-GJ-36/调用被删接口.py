#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TC-GJ-36-03 调用方样例：经 IF-37 调 公共底座.uses_quality_policy；临时副本已删该接口。"""
import json
import sys
from datetime import datetime
from pathlib import Path

G36_DIR = Path(__file__).resolve().parent / "样例-重做" / "替换副本" / "GJ-36 公共底座程序"
sys.path.insert(0, str(G36_DIR))
rec = {"用例": "TC-GJ-36-03", "调用接口": "公共底座.uses_quality_policy",
       "参数": {"model_version": "4.0", "quality_policy_version": "1.3"},
       "夹具": str(G36_DIR), "时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
try:
    import 公共底座 as m
    rec["导入"] = "成功"
    rec["接口存在"] = hasattr(m, "uses_quality_policy")
    val = m.uses_quality_policy({"model_version": "4.0", "quality_policy_version": "1.3"})
    rec.update(结果=f"返回 {val!r}", 退出码=0)
    print(json.dumps(rec, ensure_ascii=False))
    sys.exit(0)
except Exception as exc:
    rec.update(结果="未通过", 异常类型=type(exc).__name__, 异常信息=str(exc), 退出码=1)
    print(json.dumps(rec, ensure_ascii=False))
    sys.exit(1)
