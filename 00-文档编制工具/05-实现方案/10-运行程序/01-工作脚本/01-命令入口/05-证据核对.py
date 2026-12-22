#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「证据核对」：子命令 事实句核对、全库检索核对、读据核对、路径核对、落点核对、承重件核对、落证核对、行号核对、读迹覆盖、过程件核对、范例类型核对、断言核对、承重句签收、主张表锚核、外部证据核对、主张表套话。

用法：python 05-证据核对.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("证据核对", _TOOL))
