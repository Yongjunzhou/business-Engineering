#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「批次管理」：子命令 备料、开工、发卡、拟案、申请、查看、释放、聚焦、交接、关闭、收口、暂停、设置、例外、重开、偏差、覆盖、快照、依据、提交、并稿、确认、答复、审计。

用法：python 02-批次管理.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_TOOL / "10-运行程序" / "02-脚本底座"))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_command("批次管理", _TOOL))
