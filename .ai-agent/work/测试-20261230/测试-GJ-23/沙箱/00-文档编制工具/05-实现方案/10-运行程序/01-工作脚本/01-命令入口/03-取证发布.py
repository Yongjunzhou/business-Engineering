#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「取证发布」：子命令 取引句、发布、发布链、读据行、偏差。

用法：python 03-取证发布.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("取证发布", _TOOL))
