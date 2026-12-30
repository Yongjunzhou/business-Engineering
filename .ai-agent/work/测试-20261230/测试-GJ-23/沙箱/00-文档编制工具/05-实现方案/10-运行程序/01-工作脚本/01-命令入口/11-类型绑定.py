#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「类型绑定」：子命令 生成、校验、契约。

用法：python 11-类型绑定.py 生成|校验|契约 [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("类型绑定", _TOOL))
