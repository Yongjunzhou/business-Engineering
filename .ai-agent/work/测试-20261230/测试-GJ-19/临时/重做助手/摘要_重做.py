#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把重做运行日志压成可读摘要（去掉长文本字段），写 摘要-重做.txt。"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
data = json.loads((HERE / "重做运行日志.json").read_text(encoding="utf-8"))


def strip(obj, depth=0):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ("文本", "运行后批次状态文本", "运行前批次状态文本", "铺入文件", "铺入后停点议单", "参数"):
                continue
            out[k] = strip(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [strip(x, depth + 1) for x in obj]
    return obj


lines = []
lines.append("初始前置 " + json.dumps(data["初始前置"], ensure_ascii=False))
lines.append("执行器异常 " + json.dumps(data["执行器异常"], ensure_ascii=False))
for case in data["用例"]:
    lines.append("=" * 30 + " " + case["用例"])
    c = strip(case)
    lines.append(json.dumps(c, ensure_ascii=False, indent=1))
text = "\n".join(lines)
(HERE / "摘要-重做.txt").write_bytes(text.encode("utf-8"))
print("摘要字数", len(text))
