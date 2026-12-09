#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话启动：打印当前作业指南、档型与步目录。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import ensure_stdio, marker_state  # noqa: E402


def main() -> int:
    ensure_stdio()
    p, m = marker_state()
    if not p:
        return 0
    print(f"作业指南：{m.get('guide', '')}｜档型：{m.get('profile', '')}｜步目录：{m.get('step_dir', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
