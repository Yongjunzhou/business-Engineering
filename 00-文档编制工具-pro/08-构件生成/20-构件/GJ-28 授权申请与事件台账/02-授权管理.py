#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「授权管理」入口：子命令 申请、裁定、核查、台账。

新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记；本入口直调同目录引擎。
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import 授权引擎 as _引擎  # noqa: E402


if __name__ == "__main__":
    sys.exit(_引擎.main())
