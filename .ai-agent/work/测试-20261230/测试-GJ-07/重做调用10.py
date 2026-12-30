# -*- coding: utf-8 -*-
"""TC-GJ-07-10 重做2：以源 步骤卡渲染.py 在 样例-重做/缺卡 夹具上取 1-2（移走 1-2.md）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-07 步骤卡与提示渲染件"
FIX = Path(__file__).resolve().parent / "样例-重做" / "缺卡"
sys.path.insert(0, str(SRC))
import 步骤卡渲染 as r  # noqa: E402

r.HERE = FIX
r.INDEX = FIX / "步骤卡索引.json"
sys.argv = ["步骤卡渲染.py", "1-2", "--task-root", str(FIX)]
raise SystemExit(r.main())
