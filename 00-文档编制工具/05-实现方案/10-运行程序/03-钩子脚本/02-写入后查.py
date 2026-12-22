#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入即查：D-1-1 写完查真，D-1-3/D-1-5 写完查落与咬。

只回失败行，不改文件。无活动批次时放行。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import (  # noqa: E402
    TOOL_DIR, is_under, owner_session, read_payload, state_at,
)


def main() -> int:
    data = read_payload()
    if not data:
        return 0

    tool = data.get("tool_name", "")
    if tool not in ("Write", "Edit", "NotebookEdit"):
        return 0

    inp = data.get("tool_input") or {}
    raw = inp.get("file_path") or inp.get("notebook_path")
    if not raw:
        return 0

    target = Path(raw).resolve()
    sid = str(data.get("session_id") or "").strip()
    _, st = state_at(target)
    if not st or not st.get("active"):
        return 0
    owner = owner_session(st)
    if owner and owner != sid:
        return 0
    if not is_under(target, Path(st["step_dir"])):
        return 0

    # 记写入或发布时点：正式产出记 publish，过程件记 write；读迹、写入与发布三时点同入取证日志。
    try:
        sys.path.insert(0, str(TOOL_DIR / "10-运行程序" / "02-脚本底座"))
        from 脚本底座 import Ledger, sha8  # noqa: E402
        from datetime import datetime  # noqa: E402
        root = Path(str(st.get("task_root") or ""))
        if root.is_dir() and target.is_file():
            rel = target.relative_to(root).as_posix()
            name0 = target.name
            is_proc = (name0.startswith(("研读记录", "生成说明", "审查拆分方案"))
                       or "审查回执" in target.parts or "执行单回执" in target.parts)
            Ledger(root / "取证事件.jsonl").append({
                "event": "write" if is_proc else "publish",
                "file": rel,
                "fp": sha8(target),
                "step": str(st.get("current_step") or ""),
                "会话号": sid,
                "session": sid,
                "tool": tool,
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    except Exception:
        pass

    name = target.name
    if name.startswith("D-1-1"):
        checks = ["真查"]
    elif name.startswith("D-1-2"):
        checks = ["咬查"]
    elif name.startswith("D-1-3") or name.startswith("D-1-5"):
        checks = ["落查", "咬查"]
    else:
        return 0

    fails = []
    for check in checks:
        cmd = [sys.executable, str(TOOL_DIR / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"), check, st["step_dir"]]
        if check != "真查":
            cmd.append("--strict")
        cmd += ["--profile", st.get("profile", "doc-authoring")]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
        except Exception as exc:  # 钩子失效按失败即拦，不默认放行
            fails.append(f"{check} 检查未跑：{exc}")
            continue
        for line in (r.stdout or "").splitlines():
            if "[FAIL]" in line:
                fails.append(f"{check} {line.strip()}")

    if fails:
        print("写入即查有失败，先改再继续：\n" + "\n".join(fails[:12]),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
