#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「类型绑定」：子命令 生成、校验、契约。

用法：python 11-类型绑定.py 生成|校验|契约 [参数...]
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
    sys.exit(run_command("类型绑定", Path(__file__).resolve().parents[3]))
