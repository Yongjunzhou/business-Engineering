#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机械字段清单检查脚本：输出机械字段清单，逐字段标是否由程序算出。

用法：python 08-机械字段清单.py [--out <json>]
退出码：0 手填处数 0 处；1 有手填处数；2 参数或运行错误。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_SIB = HERE.parent
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.path.insert(0, str(HERE))


def main(argv: list[str] | None = None) -> int:
    spec = importlib.util.spec_from_file_location("结构核对引擎_机械字段", HERE / "06-结构核对引擎.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["08-机械字段清单.py", *(list(sys.argv[1:] if argv is None else argv))]
    return mod._main_机械字段清单()


if __name__ == "__main__":
    raise SystemExit(main())
