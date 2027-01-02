#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「证据核对」：子命令 事实句核对、全库检索核对、读据核对、路径核对、落点核对、承重件核对、落证核对、行号核对、读迹覆盖、过程件核对、范例类型核对、断言核对、承重句签收、主张表锚核、外部证据核对、主张表套话。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；报错按 检查报错共用 写证据并退 2。

用法：python 05-证据核对.py <子命令> [参数...]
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
        _stop = 停用检查("证据核对", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("证据核对", argv)
    except Exception:
        return None


def _批五后登记(argv, rc):
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in sys.path:
        sys.path.insert(0, str(_p39))
    try:
        from 薄封装 import 后登记
        return 后登记("证据核对", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _批五预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = _检查报错.guard("证据核对", lambda: run_command("证据核对", Path(__file__).resolve().parents[3]), sys.argv[1:])
    sys.exit(_批五后登记(_argv, _rc))
