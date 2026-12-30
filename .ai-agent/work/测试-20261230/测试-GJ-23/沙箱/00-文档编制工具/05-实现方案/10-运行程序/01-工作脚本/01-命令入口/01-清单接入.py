#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「清单接入」：子命令 解析、合成、审计、准入、生成判据摘录。

用法：python 01-清单接入.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("清单接入", _TOOL))
