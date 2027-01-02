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

def _批五预分派(argv):
    import sys as _s
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in _s.path:
        _s.path.insert(0, str(_p39))
    try:
        from 薄封装 import 停用检查, 入口预分派
        _stop = 停用检查("类型绑定", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("类型绑定", argv)
    except Exception:
        return None


def _批五后登记(argv, rc):
    import sys as _s
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in _s.path:
        _s.path.insert(0, str(_p39))
    try:
        from 薄封装 import 后登记
        return 后登记("类型绑定", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _批五预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = run_command("类型绑定", Path(__file__).resolve().parents[3])
    sys.exit(_批五后登记(_argv, _rc))
