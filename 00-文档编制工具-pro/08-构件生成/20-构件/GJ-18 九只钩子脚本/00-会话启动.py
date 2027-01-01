#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话启动：打印本会话的作业指南、档型与步目录；未开工则提示先跑 批次管理 开工。

只认本会话名下或当前目录任务根内的批次，不报别的会话的批次。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import event_branch, active_state, marker_state, read_payload  # noqa: E402
from 脚本底座 import exempted  # noqa: E402


def task_root_of(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if ((anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "入口文件.md").is_file()):
            return anc
    return None


def main() -> int:
    data = read_payload()
    _eb = event_branch(data, '会话启动')
    if _eb is not None:
        return _eb
    cwd = Path(data.get("cwd") or ".").resolve()
    sid = str(data.get("session_id") or "").strip()

    p, m = marker_state(anchor=cwd, session_id=sid)
    if p:
        tb = m.get("type_binding") or {}
        tb_text = f"｜类型绑定：{tb.get('binding_path', '')}" if isinstance(tb, dict) and tb else ""
        print(f"作业指南：{m.get('guide', '')}｜档型：{m.get('profile', '')}{tb_text}｜"
              f"步目录：{m.get('step_dir', '')}")
        return 0

    sp, st = active_state(session_id=sid, fallback_single=True)
    if st:
        print(f"活动批次：{st.get('batch', '')}｜步 {st.get('current_step', '')}｜"
              f"{st.get('step_dir', '')}")
        return 0

    root = task_root_of(cwd)
    if root and exempted(cwd):
        print(f"开发豁免：{root}")
        return 0
    if root:
        print(f"未开工：{root} 有入口文件；先跑 批次管理 开工")
    return 0


if __name__ == "__main__":
    sys.exit(main())
