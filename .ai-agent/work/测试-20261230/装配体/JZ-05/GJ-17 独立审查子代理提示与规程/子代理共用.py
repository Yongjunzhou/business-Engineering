#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""无批次子代理闸共用件：单件模式、拆分模式与子代理收工通用口径。

与批次无关；无活动批次时由 GJ-18 九只钩子脚本的 04-子代理闸.py 与 05-子代理收工.py 调用。
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, active_state, is_under, parse_split_sheet, range_targets,
    split_sheet_ok, validate_ranges,
)
from 批次共用 import independent_ok, ledger_path, record, resolve, task_ok  # noqa: E402


def subagent_closeout(mode: str, header: dict, task_root: Path,
                      receipt: Path, text: str, agent_id: str) -> int:
    """子代理收工通用口径：核路次并记 done 台账。"""
    want = str(header.get("路次") or "单件").strip()
    if mode != "单件":
        m = re.search(r"路次\s*[:：]\s*(\S+)", text)
        if not m:
            print("子代理收工被拦：回执缺路次行", file=sys.stderr)
            return 2
        got = m.group(1).strip()
        if got != want:
            print(f"子代理收工被拦：回执路次 {got} 与提示词 {want} 不符",
                  file=sys.stderr)
            return 2

    ledger = ledger_path(task_root)
    Ledger(ledger).append({
        "event": "done",
        "mode": mode or "拆分",
        "route": want,
        "review_class": str(header.get("类别") or header.get("审查类别") or ""),
        "task_root": str(task_root),
        "receipt": str(receipt),
        "agent_id": agent_id,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return 0


def _deny(msg: str) -> int:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def single_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("current_step") or "") in ("1.9", "3.5", "7.4"):
        return _deny("关末审查须走拆分模式；单件只用于非关末审查。"
                    "先立审查拆分单，再按路次起子代理。")

    target_raw = str(header.get("目标") or "").strip()
    receipt_raw = str(header.get("回执") or "").strip()
    task = str(header.get("任务") or header.get("授权") or "").strip()
    indep = str(header.get("独立") or "").strip()
    root_raw = str(header.get("审阅根") or "").strip()

    if not target_raw:
        errors.append("单件缺目标：目标: <文件或目录>")
    if not receipt_raw:
        errors.append("单件缺回执：回执: <路径>")
    if not task:
        errors.append("单件缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("单件任务来源写法不合：以工作项、批次、用户指令或确认人开头")
    if not independent_ok(indep):
        errors.append("单件缺独立声明或声明为否：独立: 是")

    target = resolve(target_raw, [cwd, ROOT]) if target_raw else None
    if target is not None and not target.exists():
        errors.append(f"单件目标打不开：{target_raw}")

    review_root = resolve(root_raw, [cwd, ROOT]) if root_raw else cwd
    receipt = None
    if receipt_raw:
        receipt = resolve(receipt_raw, [review_root, cwd, ROOT])
        if not is_under(receipt, review_root):
            errors.append(f"单件回执不在审阅根内：{receipt}")
        if target is not None and receipt == target:
            errors.append("单件回执不能是被审目标本身")
        if ".git" in receipt.parts:
            errors.append("单件回执不许落在 .git 内")

    if errors:
        return _deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(review_root, "单件", header, receipt, target, "单件", prompt, sid)
    return 0


def split_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    missing = [k for k in ("拆分单", "路次", "回执") if not header.get(k)]
    if missing:
        return _deny("拆分模式缺头：" + "、".join(missing)
                    + "。写成：模式: 拆分 ／ 拆分单: <路径> ／ 路次: <N> ／ 回执: <路径> ／ 任务: <工作项/批次/用户指令>")

    task = str(header.get("任务") or header.get("授权") or "").strip()
    if not task:
        errors.append("拆分缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("拆分任务来源写法不合：以工作项、批次、用户指令或确认人开头")

    task_raw = str(header.get("任务根") or "").strip()
    task_root = resolve(task_raw, [cwd, ROOT]) if task_raw else cwd

    sheet_path = resolve(str(header["拆分单"]), [cwd, task_root, ROOT])
    sheet = parse_split_sheet(sheet_path)
    policy = str(header.get("拆分策略") or "按特征").strip()
    # 每路至少三条检查项；覆盖核对是硬门槛。
    errors += split_sheet_ok(sheet, policy, min_checks=3)

    route = str(header["路次"]).strip()
    routes = {str(r["route"]) for r in sheet.get("routes") or []}
    if route not in routes:
        errors.append(f"路次 {route} 不在拆分单内")

    receipt = resolve(str(header["回执"]), [task_root, cwd, ROOT])
    if not is_under(receipt, task_root):
        errors.append(f"回执路径不在任务根内：{receipt}")

    errors += validate_ranges(sheet, [sheet_path.parent, task_root, cwd, ROOT])

    # 读者路（R-*）只许读读者源；读者源由头部给，不再依赖批次状态。
    reader_source = str(header.get("读者源") or "").strip()
    is_reader_route = route.upper().startswith("R-")
    if is_reader_route:
        if not reader_source:
            errors.append("读者路缺读者源：读者源: <路径>")
        else:
            src = resolve(reader_source, [task_root, cwd, ROOT])
            if not src.is_file():
                errors.append(f"读者源打不开：{reader_source}")
            else:
                for r in sheet.get("routes") or []:
                    for raw, _, _ in range_targets(r.get("ranges", "")):
                        cand = resolve(raw, [sheet_path.parent, task_root, cwd, ROOT])
                        if not cand.is_file():
                            errors.append(f"路 {r['route']} 读入文件打不开：{raw}")
                        elif cand != src:
                            errors.append(f"路 {r['route']} 读入越界：{raw}，读者只许读 {reader_source}")

    if errors:
        return _deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(task_root, "拆分", header, receipt, None, route, prompt, sid)
    return 0
