#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「形式扫描」：子命令 标题形式、扫描覆盖、停点形式、议单形式、文风量尺、单字形式、单字词性、对偶形式、列名形式、元信息形式、目的核对、主线核对、单字扫描、概念覆盖、数字名候选、命名核对、喻体候选、量词指代候选、重复句候选、形式关、题名版本。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；报错按 检查报错共用 写证据并退 2。

用法：python 07-形式扫描.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402
import 检查报错共用 as _检查报错  # noqa: E402

def _批五预分派(argv):
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in sys.path:
        sys.path.insert(0, str(_p39))
    try:
        from 薄封装 import 停用检查, 入口预分派
        _stop = 停用检查("形式扫描", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("形式扫描", argv)
    except Exception:
        return None


def _批五后登记(argv, rc):
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in sys.path:
        sys.path.insert(0, str(_p39))
    try:
        from 薄封装 import 后登记
        return 后登记("形式扫描", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _批五预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = _检查报错.guard("形式扫描", lambda: run_command("形式扫描", Path(__file__).resolve().parents[3]), sys.argv[1:])
    sys.exit(_批五后登记(_argv, _rc))
