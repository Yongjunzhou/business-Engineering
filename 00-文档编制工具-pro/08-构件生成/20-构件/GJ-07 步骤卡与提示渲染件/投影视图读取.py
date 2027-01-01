#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""投影视图读取（GJ-07 批一接点）：入口渲染块可读状态投影视图。

批一口径：任务根存在事件日志时，入口渲染块可经本模块取 GJ-38 派生视图中的入口渲染块与任务状态简报；
影子期默认路仍走现行渲染，切换后默认读投影留批五。视图只读，人工改视图不改变状态。
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件日志 import LOG_NAME  # noqa: E402


def 有事件日志(root: str | Path) -> bool:
    return (Path(root) / LOG_NAME).is_file()


def 读投影视图(root: str | Path) -> dict:
    """返回投影生成的入口渲染块与任务状态简报；无事件日志时返回空字典。"""
    root = Path(root)
    if not 有事件日志(root):
        return {}
    from 状态投影 import project_root
    from 派生视图 import render_views
    state, tail = project_root(root)
    views = render_views(state)
    views["尾行不完整待修复"] = bool(tail.get("修复需要"))
    return views
