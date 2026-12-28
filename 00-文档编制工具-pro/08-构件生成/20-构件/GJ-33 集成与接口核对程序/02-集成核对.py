#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「集成核对」入口：子命令 接收、集成、核对、待发布清单。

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
import 集成核对引擎 as _引擎  # noqa: E402


if __name__ == "__main__":
    sys.exit(_引擎.main())
