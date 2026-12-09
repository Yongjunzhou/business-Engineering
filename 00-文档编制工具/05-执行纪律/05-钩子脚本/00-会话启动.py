#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话启动：打印当前作业指南、档型与步目录；未开工则提示先跑 11。"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio, marker_state  # noqa: E402
from 脚本底座 import exempted  # noqa: E402


def task_root_of(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if ((anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "入口文件.md").is_file()):
            return anc
    return None


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()

    p, m = marker_state()
    if p:
        print(f"作业指南：{m.get('guide', '')}｜档型：{m.get('profile', '')}｜"
              f"步目录：{m.get('step_dir', '')}")
        return 0

    sp, st = active_state()
    if st:
        print(f"活动批次：{st.get('batch', '')}｜步 {st.get('current_step', '')}｜"
              f"{st.get('step_dir', '')}")
        return 0

    root = task_root_of(cwd)
    if root and exempted(cwd):
        print(f"开发豁免：{root}")
        return 0
    if root:
        print(f"未开工：{root} 有入口文件；先跑 11-批次开工.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
