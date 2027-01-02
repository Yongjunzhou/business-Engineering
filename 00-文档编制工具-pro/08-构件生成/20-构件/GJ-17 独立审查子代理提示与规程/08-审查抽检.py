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

def _批五预分派(argv):
    import sys as _s
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in _s.path:
        _s.path.insert(0, str(_p39))
    try:
        from 薄封装 import 停用检查, 入口预分派
        _stop = 停用检查("审查抽检", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("审查抽检", argv)
    except Exception:
        return None


def _批五后登记(argv, rc):
    import sys as _s
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in _s.path:
        _s.path.insert(0, str(_p39))
    try:
        from 薄封装 import 后登记
        return 后登记("审查抽检", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _批五预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = run_command("审查抽检", Path(__file__).resolve().parents[3])
    sys.exit(_批五后登记(_argv, _rc))
