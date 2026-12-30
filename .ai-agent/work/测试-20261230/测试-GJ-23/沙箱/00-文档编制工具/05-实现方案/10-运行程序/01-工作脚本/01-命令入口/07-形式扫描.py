#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「形式扫描」：子命令 标题形式、扫描覆盖、停点形式、议单形式、文风量尺、单字形式、单字词性、对偶形式、列名形式、元信息形式、目的核对、主线核对、单字扫描、概念覆盖、数字名候选、命名核对、喻体候选、量词指代候选、重复句候选。

用法：python 07-形式扫描.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("形式扫描", _TOOL))
