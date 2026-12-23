#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「结构核对」：子命令 形式核对、模板骨架、模板核对、表结构核对、覆盖核对、字段契约、跨步对账、节数核对、段数核对、框架题核对、通读清单、九项核对、依赖核对。

用法：python 06-结构核对.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("结构核对", _TOOL))
