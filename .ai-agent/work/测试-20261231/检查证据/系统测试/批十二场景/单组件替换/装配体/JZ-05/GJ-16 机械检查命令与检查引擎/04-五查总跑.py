#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「五查总跑」：子命令 总跑、齐查、真查、咬查、异查、落查、生成说明核对。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；报错按 检查报错共用 写证据并退 2。

用法：python 04-五查总跑.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402
import 检查报错共用 as _检查报错  # noqa: E402

if __name__ == "__main__":
    sys.exit(_检查报错.guard("五查总跑", lambda: run_command("五查总跑", Path(__file__).resolve().parents[3]), sys.argv[1:]))
