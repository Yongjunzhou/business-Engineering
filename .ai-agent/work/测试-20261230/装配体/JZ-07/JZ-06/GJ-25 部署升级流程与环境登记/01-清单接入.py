#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「清单接入」：子命令 解析、合成、审计、准入、生成判据摘录。

用法：python 01-清单接入.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("清单接入", Path(__file__).resolve().parents[3]))
