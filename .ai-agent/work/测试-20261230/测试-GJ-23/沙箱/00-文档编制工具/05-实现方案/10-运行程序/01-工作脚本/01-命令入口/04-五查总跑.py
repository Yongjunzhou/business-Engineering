#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「五查总跑」：子命令 总跑、齐查、真查、咬查、异查、落查、生成说明核对。

用法：python 04-五查总跑.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("五查总跑", _TOOL))
