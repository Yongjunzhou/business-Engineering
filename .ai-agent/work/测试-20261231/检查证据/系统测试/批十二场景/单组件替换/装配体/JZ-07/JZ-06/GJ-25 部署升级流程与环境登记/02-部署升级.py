#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「部署升级」入口：子命令 部署、环境登记、依赖检查、升级、回退。

新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记；本入口当前直调同目录引擎。
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import importlib.util as _ilu
_ENGINE_PATH = Path(__file__).resolve().parent / "02-部署升级引擎.py"
_spec = _ilu.spec_from_file_location("部署升级引擎", _ENGINE_PATH)
_引擎 = _ilu.module_from_spec(_spec)
sys.modules["部署升级引擎"] = _引擎
_spec.loader.exec_module(_引擎)


if __name__ == "__main__":
    sys.exit(_引擎.main())
