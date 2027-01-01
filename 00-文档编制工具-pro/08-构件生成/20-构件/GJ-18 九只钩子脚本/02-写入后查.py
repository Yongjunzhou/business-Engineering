#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入即查：D-1-1 写完查真，D-1-3/D-1-5 写完查落与咬。

只回失败行，不改文件。无活动批次时放行。检查命令非零退出（含报错退出 2）一律按失败拦。
"""

from __future__ import annotations

import subprocess
import sys
import re
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-16 机械检查命令与检查引擎"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import (  # noqa: E402
    active_state, is_under, owner_session, pop_prewrite,
    read_payload, state_at, event_branch)
from 脚本底座 import Ledger, sha8  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序

CHECK_ENTRY = _SIB / "GJ-16 机械检查命令与检查引擎" / "04-五查总跑.py"


def _bash_targets(data: dict) -> list[str]:
    cmd = str((data.get("tool_input") or {}).get("command", ""))
    cwd = Path(data.get("cwd") or ".").resolve()
    paths = []
    for pat in (r"(?:>>?|1>>?)\s*(['\"]?)([^\s'\"|;&]+)\1",
                r"\btee\s+(?:-a\s+)?(['\"]?)([^\s'\"|;&]+)\1",
                r"\b(?:cp|mv)\s+[^\s]+\s+(['\"]?)([^\s'\"|;&]+)\1",
                r"\btouch\s+(['\"]?)([^\s'\"|;&]+)\1",
                r"['\"]([^'\"]*受保护区[^'\"]*)['\"]"):
        for m in re.finditer(pat, cmd):
            v = m.group(2) if (m.lastindex or 0) >= 2 else m.group(1)
            p = Path(v)
            if not p.is_absolute():
                p = cwd / p
            try:
                paths.append(str(p.resolve()))
            except Exception:
                pass
    return paths


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    if data.get("tool_name") == "Bash":
        data["_bash_write_targets"] = _bash_targets(data)
    _eb = event_branch(data, '写入后查')
    if _eb is not None:
        return _eb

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
    if not st:
        _, st = active_state(anchor=target, session_id=sid, fallback_single=True)
    if not st:
        return 0
    owner = owner_session(st)
    if owner and owner != sid:
        return 0
    pre = pop_prewrite(target, sid)
    ts_full = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 记写入或发布时点：任务根全部文件与交付路径都记；正式产出记 publish，过程件记 write。
    try:
        root = Path(str(st.get("task_root") or ""))
        rel = ""
        if root.is_dir() and is_under(target, root.resolve()):
            rel = target.relative_to(root.resolve()).as_posix()
        else:
            try:
                deliver = [Path(x).resolve() for x in 公共底座.deliverable_targets(st)]
            except Exception:
                deliver = []
            if target in deliver:
                rel = str(target)
        if rel and target.is_file():
            name0 = target.name
            is_proc = (name0.startswith(("研读记录", "生成说明", "审查拆分方案", "过程末修改处置表"))
                       or "审查回执" in target.parts or "执行单回执" in target.parts
                       or "过程末审核" in target.parts)
            Ledger(root / "取证事件.jsonl").append({
                "event": "write" if is_proc else "publish",
                "file": rel,
                "fp": sha8(target),
                "prev_fp": (pre or {}).get("fp") if pre is not None else None,
                "step": str(st.get("current_step") or ""),
                "会话号": sid,
                "session": sid,
                "tool": tool,
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "ts_full": ts_full,
            })
    except Exception:
        pass

    try:
        card_err = 公共底座.early_write_after_problem(st, target, ts_full)
    except Exception:
        card_err = ""
    if card_err:
        print(card_err, file=sys.stderr)
        return 2

    if not st.get("active"):
        return 0
    if not is_under(target, Path(st["step_dir"])):
        return 0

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
        cmd = [sys.executable, str(CHECK_ENTRY), check, st["step_dir"]]
        if check != "真查":
            cmd.append("--strict")
        cmd += ["--profile", st.get("profile", "doc-authoring")]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
        except Exception as exc:  # 钩子失效按失败即拦，不默认放行
            fails.append(f"{check} 检查未跑：{exc}")
            continue
        got = [ln.strip() for ln in (r.stdout or "").splitlines() if "[FAIL]" in ln]
        if got:
            fails.extend(f"{check} {ln}" for ln in got)
        elif r.returncode != 0:
            tail = ((r.stdout or "") + "\n" + (r.stderr or "")).strip().splitlines()
            fails.append(f"{check} 检查未通过（退出 {r.returncode}）：{' / '.join(tail[-3:])}")

    if fails:
        print("写入即查有失败，先改再继续：\n" + "\n".join(fails[:12]),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
