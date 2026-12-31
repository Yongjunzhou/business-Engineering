#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令「发布代理」：子命令 正本、发布记录、发布打包、包格式、公开仓库扫描、提交号补记、推送核对、流程核对、发布链、台账。

子命令经 GJ-36 公共底座程序命令分发按 GJ-04 命令映射调入；提交与并稿归 17-提交文档引擎.py，经 批次管理 命令路由。

用法：python 10-发布代理.py <子命令> [参数...]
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

if __name__ == "__main__":
    sys.exit(run_command("发布代理", Path(__file__).resolve().parents[3]))
