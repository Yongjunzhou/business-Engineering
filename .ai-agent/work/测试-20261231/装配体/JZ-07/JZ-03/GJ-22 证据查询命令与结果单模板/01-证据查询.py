#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「证据查询」：子命令 查询、取引句、读据行、偏差。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；查询按 DF-50 收文档、阶段、步骤、条目四项，按 DF-51 在六类台账检索并出结果单。

用法：python 01-证据查询.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("证据查询", Path(__file__).resolve().parents[3]))
