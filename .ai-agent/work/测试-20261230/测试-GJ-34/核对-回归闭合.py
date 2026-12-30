#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 01-测试流程约定 第 5 节核对全量回归是否闭合。

用法：python 核对-回归闭合.py <运行记录.json>
闭合判据：回归日志路径非空且所指日志文件落盘可查。
退出码：0 闭合；1 未闭合（退回重跑）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：核对-回归闭合.py <运行记录.json>")
        return 2
    path = Path(sys.argv[1])
    print("核对对象：", path)
    data = json.loads(path.read_text(encoding="utf-8"))
    log = str(data.get("回归日志路径") or "").strip()
    print("回归日志路径：", repr(log))
    if not log:
        print("核对结论：缺日志路径，判全量回归未闭合，退回重跑")
        return 1
    if not Path(log).is_file():
        print(f"核对结论：日志未落盘（{log} 不在），判全量回归未闭合，退回重跑")
        return 1
    print(f"核对结论：闭合；日志落盘可查（{log}，{Path(log).stat().st_size} 字节）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
