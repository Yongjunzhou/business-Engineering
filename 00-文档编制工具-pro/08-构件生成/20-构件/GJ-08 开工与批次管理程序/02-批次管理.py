#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「批次管理」入口：子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入。

子命令归属：备料、开工、发卡、刷新入口、拟案、申请、审计归本构件；
查看、释放、聚焦、交接、关闭、收口、暂停、设置、例外、重开、偏差、覆盖、快照、依据归本构件 15-工作项引擎.py；
确认、答复归 GJ-19；提交、并稿归 GJ-21。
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


def _影子封装(argv: list[str], rc: int) -> int:
    """批一接点：批零产出件 01 对照表内子命令经新核命令入口追加影子事件（DOC_TOOL_SHADOW=1 启用）。"""
    try:
        from 薄封装 import 批一封装
        return 批一封装(argv, rc)
    except Exception:
        return rc


def _入口预分派(argv: list[str]):
    """批五接点：已切换任务根按对照表转发新核；未切换或保留薄封装返回 None。"""
    try:
        from 薄封装 import 停用检查, 入口预分派
        _stop = 停用检查("批次管理", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("批次管理", argv)
    except Exception:
        return None


def _后登记(argv: list[str], rc: int) -> int:
    try:
        from 薄封装 import 后登记
        return 后登记("批次管理", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _入口预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = run_command("批次管理", Path(__file__).resolve().parents[3])
    _rc = _影子封装(_argv, _rc)
    sys.exit(_后登记(_argv, _rc))
