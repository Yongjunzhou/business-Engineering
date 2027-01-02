#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「敏感材料」入口：子命令 登记、访问、核对、查看。

新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记；本入口直调同目录引擎。
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构", "GJ-39 统一命令入口程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import importlib.util as _ilu
_ENGINE_PATH = Path(__file__).resolve().parent / "03-敏感材料引擎.py"
_spec = _ilu.spec_from_file_location("敏感材料引擎", _ENGINE_PATH)
_引擎 = _ilu.module_from_spec(_spec)
sys.modules["敏感材料引擎"] = _引擎
_spec.loader.exec_module(_引擎)


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    后登记 = None
    try:
        from 薄封装 import 停用检查, 入口预分派, 后登记
        _stop = 停用检查("敏感材料", _argv)
        if _stop is not None:
            sys.exit(_stop)
        _pre = 入口预分派("敏感材料", _argv)
    except Exception:
        _pre = None
    if _pre is not None:
        sys.exit(_pre)
    _rc = _引擎.main()
    if 后登记 is not None:
        try:
            _rc = 后登记("敏感材料", _argv, _rc)
        except Exception:
            pass
    sys.exit(_rc)
