#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容壳：旧入口 01-五查总跑.py 转发到命令「五查总跑」子命令「总跑」。"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

_IMPL_REL = "01-工作脚本/90-脚本实现/01-五查总跑.py"
_COMMAND_REL = "01-工作脚本/05-现行命令/04-五查总跑.py"
_MODE = "native_default"
_SUB = "总跑"
_NATIVES = ['齐查', '真查', '咬查', '异查', '落查']
_DEFAULT = "总跑"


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
