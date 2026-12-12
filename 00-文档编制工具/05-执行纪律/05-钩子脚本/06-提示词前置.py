#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置：模型处理提示词之前，解析活动批次的指南、清单与档型。

不判语义；活动批次缺 指南执行.json 时退 2，其余只报状态。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def task_root_from(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if (anc / "批次状态.json").is_file():
            return anc
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    cwd = Path(data.get("cwd") or ".").resolve()
    root = task_root_from(cwd)
    if not root:
        return 0
    try:
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return 0
    if not st.get("active"):
        return 0
    if not (root / "指南执行.json").is_file():
        print("提示词前置：活动批次缺 指南执行.json，退 2", file=sys.stderr)
        return 2
    print(f"提示词前置：批次 {st.get('batch', '')}｜步 {st.get('current_step', '')}｜"
          f"工作项 {st.get('work_item') or st.get('batch', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
