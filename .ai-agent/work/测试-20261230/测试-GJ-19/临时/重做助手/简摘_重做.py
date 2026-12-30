#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重做运行日志简摘：每用例一段，含退出码、输出与关键读数，写 简摘-重做.txt。"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
data = json.loads((HERE / "重做运行日志.json").read_text(encoding="utf-8"))

out = []
out.append("初始前置: " + json.dumps(data["初始前置"], ensure_ascii=False))
out.append("执行器异常: " + json.dumps(data["执行器异常"], ensure_ascii=False))
for case in data["用例"]:
    out.append("=" * 20 + " " + case["用例"])
    rs = case.get("运行")
    runs = rs if isinstance(rs, list) else ([rs] if isinstance(rs, dict) else [])
    for i, r in enumerate(runs, 1):
        out.append(f"[命令{i}] 退出码={r.get('退出码')} 命令={r.get('命令')}")
        so = (r.get("stdout") or "").strip()
        se = (r.get("stderr") or "").strip()
        out.append("  stdout: " + (so[:900].replace("\n", "\\n") if so else "<空>"))
        if se:
            out.append("  stderr: " + se[-700:].replace("\n", "\\n"))
    rd = case.get("读数")
    if rd is not None:
        s = json.dumps(rd, ensure_ascii=False)
        out.append("  读数: " + s[:4500])
    if "否决运行" in case:
        out.append("  否决运行退出码: " + str([x["运行"]["退出码"] for x in case["否决运行"]]))
        out.append("  否决运行后 stop_state: " + str([x["运行后 stop_state"] for x in case["否决运行"]]))
        out.append("  肯定运行退出码: " + str([x["运行"]["退出码"] for x in case["肯定运行"]]))
        out.append("  肯定运行后 stop_state: " + str([x["运行后 stop_state"] for x in case["肯定运行"]]))
        out.append("  肯定运行后 stop_signed_nonce: " + str([x["运行后 stop_signed_nonce"] for x in case["肯定运行"]]))
(HERE / "简摘-重做.txt").write_bytes("\n".join(out).encode("utf-8"))
print("简摘字数", len("\n".join(out)))
