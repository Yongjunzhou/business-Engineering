#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「集成核对」入口：子命令 接收、集成、核对、待发布清单、回执、逐层。

集成节点 JZ-01 至 JZ-07 逐层办理；命令「集成核对」经 IF-37 由 GJ-04 02-命令映射.json 分发，六子命令为 接收、集成、核对、待发布清单、回执、逐层；本入口直调同目录引擎。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
_ENGINE_PATH = Path(__file__).resolve().parent / "03-集成核对引擎.py"
_spec = importlib.util.spec_from_file_location("集成核对引擎", _ENGINE_PATH)
_引擎 = importlib.util.module_from_spec(_spec)
sys.modules["集成核对引擎"] = _引擎
_spec.loader.exec_module(_引擎)


if __name__ == "__main__":
    sys.exit(_引擎.main())
