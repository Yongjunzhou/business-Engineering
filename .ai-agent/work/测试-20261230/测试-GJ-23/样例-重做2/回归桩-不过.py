#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量回归桩（不过）：按 61 第 2 章，输出含通过项数、不通过项数与不通过明细的 JSON。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]


def opt(name: str) -> str:
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else ""


batch = opt("--batch")
rules = opt("--rules")
log = opt("--log")
data = {"通过项数": 42, "不通过项数": 2, "不通过明细": [{"用例": "TC-失败-01", "说明": "回归桩-不过 故意失败 1"}, {"用例": "TC-失败-02", "说明": "回归桩-不过 故意失败 2"}], "回归日志路径": log, "日志路径": log, "退出码": 1}
if log:
    p = Path(log)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("全量回归日志（回归桩-不过）\n"
    "批次：" + batch + "；规则清单：" + rules + "\n"
"通过 42 项，不通过 2 项；不通过明细：TC-失败-01、TC-失败-02\n", encoding="utf-8", newline="\n")
    # 记下收到的请求参数，供 TC-GJ-23-17/18 证据核对
    with open(p.parent / "回归桩调用记录.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"桩": "不过", "argv": args}, ensure_ascii=False) + "\n")
print(json.dumps(data, ensure_ascii=False))
sys.exit(1)
