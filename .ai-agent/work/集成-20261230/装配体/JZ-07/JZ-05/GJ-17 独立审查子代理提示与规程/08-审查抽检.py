#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「审查抽检」：子命令 回执核对、毒样、抽检、读者回执、改题回填、读者提示词、扫描裁定、二遍提示词、空转检出、雷同检出、台账核对。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入。

用法：python 08-审查抽检.py <子命令> [参数...]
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
    sys.exit(run_command("审查抽检", Path(__file__).resolve().parents[3]))
