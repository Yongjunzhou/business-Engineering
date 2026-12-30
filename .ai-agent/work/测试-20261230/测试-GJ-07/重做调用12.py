# -*- coding: utf-8 -*-
"""TC-GJ-07-12 的步骤卡渲染错误调用：python -B 重做调用12.py <attrs|kw|empty>"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-07 步骤卡与提示渲染件"
FIX = Path(__file__).resolve().parent / "样例-重做" / "接口缺失"
sys.path.insert(0, str(SRC))
import 步骤卡渲染 as r  # noqa: E402

mode = sys.argv[1]
if mode == "attrs":
    r.render_step_card_v2(step_id="1-1")
elif mode == "kw":
    r.render_step_card(step_id="1-1", nonexistent_arg=1, task_root=str(FIX))
elif mode == "empty":
    r.render_step_card(step_id="", task_root=str(FIX))
else:
    print("未知模式", mode)
    sys.exit(9)
