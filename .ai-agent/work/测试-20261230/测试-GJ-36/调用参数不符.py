#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TC-GJ-36-06 调用方参数不符样例：直接调 公共底座.uses_quality_policy 传不符参数。"""
import json
import sys
from datetime import datetime
from pathlib import Path

G36_DIR = Path(__file__).resolve().parents[4] / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"
sys.path.insert(0, str(G36_DIR))
rec = {"用例": "TC-GJ-36-06", "调用接口": "公共底座.uses_quality_policy",
       "参数": "缺 state 且多传未知关键字 foo=1（参数不符样例）",
       "时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
try:
    import 公共底座 as m
    rec["导入"] = "成功"
    val = m.uses_quality_policy(foo=1)
    rec.update(结果=f"返回 {val!r}", 退出码=0)
    print(json.dumps(rec, ensure_ascii=False))
    sys.exit(0)
except TypeError as exc:
    rec.update(结果="未通过", 异常类型=type(exc).__name__, 异常信息=str(exc), 退出码=1)
    print(json.dumps(rec, ensure_ascii=False))
    sys.exit(1)
except Exception as exc:
    rec.update(结果="未通过", 异常类型=type(exc).__name__, 异常信息=str(exc), 退出码=1)
    print(json.dumps(rec, ensure_ascii=False))
    sys.exit(1)
