#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理闸：Agent 起跑前核拆分单、路次与回执路径。

无活动批次、缺拆分单、路数不合、每路不足三条、行段打不开、单路未签、
覆盖不完整，退 2。过闸记子代理台账。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import active_state, ensure_stdio, is_under  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, parse_prompt_header, parse_split_sheet,
    range_targets, read_text, split_sheet_ok, validate_ranges,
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

    # 读者路（R-*）只许读 reader_source；审查路（审-*）按拆分单行段读被审件。
    reader_source = str(st.get("reader_source") or "").strip()
    is_reader_route = route.upper().startswith("R-")
    if reader_source and is_reader_route:
        prompt_path = str(header.get("提示词") or "").strip()
        if not prompt_path:
            errors.append("读者模式缺提示词头：提示词: <path>")
        else:
            pp = Path(prompt_path)
            if not pp.is_absolute():
                for base in (cwd, task_root, ROOT):
                    c = (base / pp).resolve()
                    if c.is_file():
                        pp = c
                        break
            if not pp.is_file():
                errors.append(f"读者提示词打不开：{prompt_path}")
            else:
                marker = r"<<<读者提示词开始>>>(.*?)<<<读者提示词结束>>>"
                mf = re.search(marker, read_text(pp), re.S)
                mp = re.search(marker, prompt, re.S)
                if not mf or not mp:
                    errors.append("读者提示词缺模板标记")
                else:
                    pre = prompt[:mp.start()]
                    clean = "\n".join(
                        l for l in pre.splitlines()
                        if not re.match(r"^\s*(拆分单|路次|回执|提示词)\s*[:：]", l)
                    ).strip()
                    if clean:
                        errors.append("读者提示词标记前有模板外内容")
                    if prompt[mp.end():].strip():
                        errors.append("读者提示词标记后有模板外内容")
                    fp_file = hashlib.sha256(mf.group(1).strip().encode("utf-8")).hexdigest()[:8]
                    fp_prompt = hashlib.sha256(mp.group(1).strip().encode("utf-8")).hexdigest()[:8]
                    if fp_file != fp_prompt:
                        errors.append(f"读者提示词被改动：{fp_prompt} 对 {fp_file}")
        min_routes = int(st.get("reader_min_routes") or 2)
        if len(sheet.get("routes") or []) < min_routes:
            errors.append(f"读者试读至少 {min_routes} 路，实为 {len(sheet.get('routes') or [])} 路")
        src = None
        for base in (task_root, step_dir, cwd, ROOT):
            cand = (Path(base) / reader_source).resolve()
            if cand.is_file():
                src = cand
                break
        if src is None:
            errors.append(f"读者读入源打不开：{reader_source}")
        else:
            for r in sheet.get("routes") or []:
                for raw, _, _ in range_targets(r.get("ranges", "")):
                    cand = None
                    for base in (sheet_path.parent, task_root, step_dir, cwd, ROOT):
                        c = (Path(base) / raw).resolve()
                        if c.is_file():
                            cand = c
                            break
                    if cand is None:
                        errors.append(f"路 {r['route']} 读入文件打不开：{raw}")
                    elif cand != src:
                        errors.append(f"路 {r['route']} 读入越界：{raw}，读者只许读 {reader_source}")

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
