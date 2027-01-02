#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「收口维护」：子命令 时间核对、收口五问、提交确认、规则对账、追溯核对、守望核对、批次、红牌、清理、收尾核对、门禁、件数核对、正本核对、改版、回归。

用法：python 09-收口维护.py <子命令> [参数...]
"""
from __future__ import annotations

import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构", "GJ-39 统一命令入口程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 命令分发 import run_command  # noqa: E402


def _改版影子封装(argv: list[str], rc: int) -> int:
    """批一接点：收口维护「改版」转发迁移规则命令（DOC_TOOL_SHADOW=1 启用）。"""
    try:
        from 薄封装 import 改版封装
        return 改版封装(argv, rc)
    except Exception:
        return rc


def _入口预分派(argv: list[str]):
    """批五接点：已切换任务根按对照表转发或只读映射新核；未切换或保留薄封装返回 None。"""
    try:
        from 薄封装 import 停用检查, 入口预分派
        _stop = 停用检查("收口维护", argv)
        if _stop is not None:
            return _stop
        return 入口预分派("收口维护", argv)
    except Exception:
        return None


def _后登记(argv: list[str], rc: int) -> int:
    try:
        from 薄封装 import 后登记
        return 后登记("收口维护", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _入口预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = run_command("收口维护", Path(__file__).resolve().parents[3])
    _rc = _改版影子封装(_argv, _rc)
    sys.exit(_后登记(_argv, _rc))
