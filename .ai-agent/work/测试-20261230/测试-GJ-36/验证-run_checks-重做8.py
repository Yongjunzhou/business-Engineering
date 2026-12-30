#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重做8 附带验证：模型 4.0 任务根上 脚本底座.run_checks 调 GJ-16 新引擎，不再误报。"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"))
import 脚本底座  # noqa: E402

STEP_DIR = ROOT / ".ai-agent" / "work" / "测试-20261230" / "系统测试执行" / "TC-SF-01-01" / "EP-01-01-重做4" / "1"
OUT = ROOT / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "系统测试" / "TC-SF-01-01" / "run_checks-新引擎验证-重做8.txt"


def main() -> int:
    entry = 脚本底座._five_checks_entry()
    r = 脚本底座.run_checks(str(STEP_DIR), mode="strict", ledger=False, role="writer",
                             profile="doc-authoring")
    lines = [
        f"时刻：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"入口：{entry}",
        f"对象：{STEP_DIR}",
        f"调用：脚本底座.run_checks(step_dir, mode='strict', ledger=False, role='writer', profile='doc-authoring')",
        f"退出码：{r.returncode}",
        "stdout：",
        (r.stdout or "").rstrip(),
        "stderr：" + (r.stderr or "").strip(),
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
