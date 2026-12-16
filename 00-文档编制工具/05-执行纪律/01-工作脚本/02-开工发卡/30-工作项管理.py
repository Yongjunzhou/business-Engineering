#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容壳：旧入口 30-工作项管理.py 转发到命令「批次管理」子命令「」。"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

_IMPL_REL = "01-工作脚本/90-脚本实现/30-工作项管理.py"
_COMMAND_REL = "01-工作脚本/05-现行命令/02-批次管理.py"
_MODE = "native"
_SUB = ""
_NATIVES = ['查看', '释放', '聚焦', '交接', '关闭', '收口', '暂停', '设置', '例外', '重开', '偏差', '覆盖', '快照', '依据']
_DEFAULT = ""


def _tool_dir() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_impl():
    p = _tool_dir() / _IMPL_REL
    spec = importlib.util.spec_from_file_location("_impl_" + p.stem, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _forward() -> int:
    tool = _tool_dir()
    cmd = tool / _COMMAND_REL
    args = sys.argv[1:]
    if _MODE == "prepend":
        tail = [_SUB] + args
    elif _MODE == "native_default":
        tail = args if args and args[0] in _NATIVES else [_DEFAULT] + args
    else:
        tail = args
    return subprocess.call([sys.executable, str(cmd)] + tail)


if __name__ == "__main__":
    sys.exit(_forward())
else:
    _mod = _load_impl()
    for _k in dir(_mod):
        if not _k.startswith("__"):
            globals().setdefault(_k, getattr(_mod, _k))
