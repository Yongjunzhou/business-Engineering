#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「证据查询」：子命令 查询、取引句、读据行、偏差。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；查询按 DF-50 收文档、阶段、步骤、条目四项，按 DF-51 在六类台账检索并出结果单。

用法：python 01-证据查询.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-39 统一命令入口程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402

if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    后登记 = None
    try:
        from 薄封装 import 停用检查, 查旧名停用, 入口预分派, 后登记
        if _argv and str(_argv[0]) in ("取证发布", "证据查询"):
            _rest = [str(x) for x in _argv[1:]]
            _sub = _rest[0] if _rest and not _rest[0].startswith("--") else ""
            _stop = 查旧名停用(str(_argv[0]), _sub)
        else:
            _stop = 停用检查("证据查询", _argv)
        if _stop is not None:
            sys.exit(_stop)
        _pre = 入口预分派("证据查询", _argv)
    except Exception:
        _pre = None
    if _pre is not None:
        sys.exit(_pre)
    _rc = run_command("证据查询", Path(__file__).resolve().parents[3])
    if 后登记 is not None:
        try:
            _rc = 后登记("证据查询", _argv, _rc)
        except Exception:
            pass
    sys.exit(_rc)
