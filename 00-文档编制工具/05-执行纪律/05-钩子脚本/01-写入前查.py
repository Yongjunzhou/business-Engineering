#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入门：路径锁、受保护文件、产出只走发布。

无活动批次时一律放行，不影响日常改稿。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import active_state, ensure_stdio, is_under, marker_state  # noqa: E402

PROTECTED = {
    "五查运行台账.jsonl", "批次状态.json", "红牌台账.jsonl",
    "通行证.md", "人工抽检台账.md", "取证事件.jsonl",
    "指南执行.json", "偷懒监视.jsonl", "settings.json",
}


def deny(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0

    tool = data.get("tool_name", "")
    if tool not in ("Write", "Edit", "NotebookEdit"):
        return 0

    inp = data.get("tool_input") or {}
    raw = inp.get("file_path") or inp.get("notebook_path")
    if not raw:
        return 0

    target = Path(raw).resolve()
    _, st = active_state()
    if not st:
        mp, marker = marker_state()
        if marker:
            if target.name in ("批次状态.json", "指南执行.json"):
                return 0
            return deny("作业指南已开工但批次未激活；先跑 11-批次开工.py")
        return 0

    root = Path(st["task_root"])
    step_dir = Path(st["step_dir"])

    if target.name in PROTECTED:
        return deny(f"受保护文件，不许直写：{target.name}")

    outs = set()
    for x in st.get("allowed_outputs", []):
        x = str(x).strip()
        if not x or not any(k in x for k in (".md", "/", "\\")):
            continue
        p = Path(x)
        outs.add(str((p if p.is_absolute() else root / p).resolve()))
    if str(target) in outs:
        return deny("产出只许用 发布.py 写：先写暂存稿，再发布。")

    if is_under(target, step_dir) or is_under(target, root / "临时"):
        return 0

    return deny(
        f"路径锁：当前步 {st.get('current_step')}，只许写 {step_dir} 与 临时/。"
    )


if __name__ == "__main__":
    sys.exit(main())
