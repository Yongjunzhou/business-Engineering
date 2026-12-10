#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理闸：Agent 起跑前核拆分单、路次与回执路径。

无活动批次、缺拆分单、路数不合、每路不足三条、行段打不开、单路未签、
覆盖不完整，退 2。过闸记子代理台账。
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio, is_under  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, parse_prompt_header, parse_split_sheet,
    split_sheet_ok, validate_ranges,
)


def deny(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("tool_name") not in ("Agent", "Task"):
        return 0
    prompt = str((data.get("tool_input") or {}).get("prompt", ""))

    sid = str(data.get("session_id") or "").strip()
    state_path, st = active_state(session_id=sid, fallback_single=True)
    if not st:
        return deny("本会话无活动批次；先跑 11-批次开工.py，再起子代理。")

    header = parse_prompt_header(prompt)
    missing = [k for k in ("拆分单", "路次", "回执") if not header.get(k)]
    if missing:
        return deny("提示词头三行缺：" + "、".join(missing)
                    + "。写成：拆分单: <路径> ／ 路次: <N> ／ 回执: <路径>")

    task_root = Path(st.get("task_root", "")).resolve()
    step_dir = Path(st.get("step_dir", "")).resolve()
    cwd = Path(data.get("cwd") or ROOT).resolve()

    sheet_path = Path(header["拆分单"])
    if not sheet_path.is_absolute():
        for base in (cwd, task_root, ROOT):
            cand = (base / sheet_path).resolve()
            if cand.is_file():
                sheet_path = cand
                break
    sheet = parse_split_sheet(sheet_path)
    policy = str(st.get("split", "按特征"))
    errors = split_sheet_ok(sheet, policy)

    route = header["路次"].strip()
    routes = {str(r["route"]) for r in sheet.get("routes") or []}
    if route not in routes:
        errors.append(f"路次 {route} 不在拆分单内")

    receipt = Path(header["回执"])
    if not receipt.is_absolute():
        receipt = (task_root / receipt).resolve()
    else:
        receipt = receipt.resolve()
    if not (is_under(receipt, step_dir) or is_under(receipt, task_root)):
        errors.append(f"回执路径不在步目录或任务根内：{receipt}")

    errors += validate_ranges(sheet, [sheet_path.parent, task_root, step_dir, cwd])
    if errors:
        return deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    Ledger(task_root / "子代理台账.jsonl").append({
        "event": "start",
        "batch": st.get("batch", ""),
        "step": st.get("current_step", ""),
        "route": route,
        "split_sheet": str(sheet_path),
        "receipt": str(receipt),
        "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    try:
        st["split_sheet"] = str(sheet_path)
        st["routes"] = sorted(set(list(st.get("routes") or []) + [route]))
        if state_path:
            state_path.write_text(json.dumps(st, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
