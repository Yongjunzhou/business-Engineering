#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「收口维护」：子命令 时间核对、收口五问、提交确认、规则对账、追溯核对、守望核对、批次、红牌、清理、收尾核对、门禁、件数核对、正本核对、改版、回归。

用法：python 09-收口维护.py <子命令> [参数...]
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
    sys.exit(run_command("收口维护", Path(__file__).resolve().parents[3]))
