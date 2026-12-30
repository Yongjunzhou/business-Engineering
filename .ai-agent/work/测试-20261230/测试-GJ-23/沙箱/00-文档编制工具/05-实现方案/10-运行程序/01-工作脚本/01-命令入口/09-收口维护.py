#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「收口维护」：子命令 时间核对、收口五问、提交确认、规则对账、追溯核对、守望核对、批次、红牌、清理、收尾核对、门禁。

用法：python 09-收口维护.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("收口维护", _TOOL))
