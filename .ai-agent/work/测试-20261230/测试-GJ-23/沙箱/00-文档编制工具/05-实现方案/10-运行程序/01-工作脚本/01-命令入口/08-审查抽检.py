#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「审查抽检」：子命令 回执核对、毒样、抽检、读者回执、改题回填、读者提示词、扫描裁定、二遍提示词、空转检出。

用法：python 08-审查抽检.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("审查抽检", _TOOL))
