#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理闸：Agent 起跑前核并行收益、独立性与回执。

与批次无关。三种模式：

- 拆分：核拆分单、路次、回执、覆盖；每路至少三条检查项。
- 单件：核目标、回执、任务来源、独立声明。
- 助力：核任务来源与产出类型；不核拆分单、路次与回执。

三种都要任务来源与子代理台账；前两种缺回执、回执越界，退 2。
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
import 模型30  # noqa: E402

ASSIST_OUTPUTS = ("材料", "探索", "命令输出", "读数", "扫描")


def deny(msg: str) -> int:
    """JSON 拒绝：harness 认 permissionDecision，不只认退出码。"""
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def resolve(raw: str, bases: list[Path], must_exist: bool = False) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    for base in bases:
        cand = (Path(base) / raw).resolve()
        if cand.exists():
            return cand
    cand = (Path(bases[0]) / raw).resolve()
    return cand


def task_ok(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    prefixes = ("工作项", "批次", "用户指令", "确认人", "任务单")
    return any(s.startswith(p) and len(s) > len(p) for p in prefixes)


def independent_ok(text: str) -> bool:
    s = (text or "").strip().lower()
    if not s:
        return False
    return not any(n in s for n in ("不独立", "否", "无", "no"))


def ledger_path(root: Path) -> Path:
    p = root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def record(root: Path, mode: str, header: dict, receipt: Path | None,
           target: Path | None, route: str, prompt: str, sid: str) -> None:
    Ledger(ledger_path(root)).append({
        "event": "start",
        "mode": mode,
        "route": route,
        "task_root": str(root),
        "target": str(target) if target else "",
        "receipt": str(receipt) if receipt else "",
        "task": header.get("任务", "") or header.get("授权", ""),
        "output": header.get("产出", ""),
        "independent": header.get("独立", ""),
        "review_class": header.get("类别", "") or header.get("审查类别", ""),
        "round": 模型30.parse_round(header.get("轮次")) or "",
        "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "session": sid,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


def v3_gate(header: dict, prompt: str, data: dict, st: dict,
            cwd: Path, sid: str) -> int:
    """模型 3.0 审查子代理闸：核类别、轮次、路次、回执路径与拆分方案。"""
    errors: list[str] = []
    phase = str(st.get("phase") or "")
    if phase != "待审查":
        return deny(f"模型 3.0 当前阶段 {phase or '空'} 不许起审查子代理；"
                    "待审查阶段才许起两路审查子代理。")
    cls = str(header.get("类别") or header.get("审查类别") or "").strip()
    if cls not in 模型30.REVIEW_CLASSES:
        errors.append("须写类别：类别: 过程符合性审查 或 类别: 文档质量审查")
    round_no = 模型30.parse_round(header.get("轮次"))
    cur_round = int(st.get("review_round") or 0)
    if round_no is None:
        errors.append(f"缺轮次：轮次: R{cur_round or 1}")
    elif not cur_round:
        errors.append("当前不在审查轮次")
    elif round_no != cur_round:
        errors.append(f"轮次 R{round_no} 不是当前轮次 R{cur_round}")
    if not str(header.get("路次") or "").strip():
        errors.append("缺路次：路次: <拆分方案里的路次>")
    route = 模型30.parse_route_id(header.get("路次"))
    target_raw = str(header.get("目标") or "").strip()
    receipt_raw = str(header.get("回执") or "").strip()
    task = str(header.get("任务") or header.get("授权") or "").strip()
    indep = str(header.get("独立") or "").strip()
    root_raw = str(header.get("任务根") or header.get("审阅根") or "").strip()
    if not target_raw:
        errors.append("缺目标：目标: <文件或目录>")
    if not receipt_raw:
        errors.append("缺回执：回执: <路次回执路径>")
    if not task:
        errors.append("缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("任务来源写法不合：以工作项、批次、用户指令或确认人开头")
    if not independent_ok(indep):
        errors.append("缺独立声明或声明为否：独立: 是")
    task_root = resolve(root_raw, [cwd, ROOT]) if root_raw else cwd
    target = resolve(target_raw, [cwd, task_root, ROOT]) if target_raw else None
    if target is not None and not target.exists():
        errors.append(f"目标打不开：{target_raw}")
    step_dir = Path(str(st.get("step_dir") or "")).resolve()
    receipt = None
    if receipt_raw:
        receipt = resolve(receipt_raw, [step_dir, task_root, cwd, ROOT])
        if not is_under(receipt, step_dir):
            errors.append(f"回执路径不在本步目录内：{receipt}")
        if ".git" in receipt.parts:
            errors.append("回执不许落在 .git 内")
    sheet_raw = str(header.get("拆分方案") or header.get("拆分单") or "").strip()
    plan_path = None
    if sheet_raw:
        cand = Path(sheet_raw)
        if not cand.is_absolute():
            for base in (step_dir, task_root, cwd, ROOT):
                if (base / sheet_raw).is_file():
                    cand = base / sheet_raw
                    break
        plan_path = cand if cand.is_file() else None
    if plan_path is None:
        plan_path = 模型30.review_plan_path(st)
    if plan_path is None:
        errors.append("拆分方案打不开；先按 D-5-5 写审查拆分方案")
        info: dict = {"routes": [], "errors": [], "text": ""}
        plan_errors: list[str] = []
    else:
        info = 模型30.parse_review_plan(st, plan_path)
        plan_errors = 模型30.validate_review_plan(st, info, require_coverage=False)
        errors.extend(plan_errors)
    row = next((r for r in info.get("routes") or []
                if r["route"] == route and (not cls or r["class"] == cls)), None)
    if route and row is None:
        errors.append(f"路次 {route} 不在拆分方案的{cls or '该'}类路由里")
    elif row is not None:
        if row.get("round") not in (None, cur_round):
            errors.append(f"拆分方案路次 {route} 轮次是 R{row.get('round')}，不是本轮 R{cur_round}")
        expected = 模型30.resolve_receipt_path(st, row.get("receipt") or "")
        if receipt and expected and receipt.resolve() != expected.resolve():
            errors.append(f"回执路径与拆分方案不符；路次 {route} 应为 {expected}")
    if errors:
        return deny("模型 3.0 子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))
    record(task_root, "单件", header, receipt, target, route, prompt, sid)
    return 0


def single_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("current_step") or "") in ("1.9", "3.5", "7.4"):
        return deny("关末审查须走拆分模式；单件只用于非关末审查。"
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
        return deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(review_root, "单件", header, receipt, target, "单件", prompt, sid)
    return 0


def split_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    missing = [k for k in ("拆分单", "路次", "回执") if not header.get(k)]
    if missing:
        return deny("拆分模式缺头：" + "、".join(missing)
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
        return deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(task_root, "拆分", header, receipt, None, route, prompt, sid)
    return 0


def assist_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("model_version") or "") == "3.0":
        if str(st.get("phase") or "") == "待审查":
            return deny("模型 3.0 待审查阶段只许起两类审查子代理；"
                        "助力只能在待读依据、可产出或待修改阶段用。")

    task = str(header.get("任务") or header.get("授权") or "").strip()
    if not task:
        errors.append("助力缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("助力任务来源写法不合：以工作项、批次、用户指令或确认人开头")

    output = str(header.get("产出") or "").strip()
    if not output:
        errors.append("助力缺产出类型：产出: <" + "/".join(ASSIST_OUTPUTS) + ">")
    elif output not in ASSIST_OUTPUTS:
        errors.append("助力产出类型越界：" + output + "；只许写 " + "、".join(ASSIST_OUTPUTS))

    if header.get("拆分单") or header.get("路次") or header.get("回执"):
        errors.append("助力不带拆分单、路次或回执；审查任务走拆分或单件")

    task_raw = str(header.get("任务根") or "").strip()
    task_root = resolve(task_raw, [cwd, ROOT]) if task_raw else cwd

    target = None
    out_raw = str(header.get("产出件") or header.get("目标") or "").strip()
    if output == "扫描":
        if not independent_ok(str(header.get("独立") or "")):
            errors.append("扫描产出须写独立声明：独立: 是")
        if not out_raw:
            errors.append("扫描产出须写产出件：产出件: <正文或扫描单>")
        elif not resolve(out_raw, [task_root, cwd, ROOT]).exists():
            errors.append(f"扫描产出件打不开：{out_raw}")
    if out_raw:
        target = resolve(out_raw, [task_root, cwd, ROOT])
        if ".git" in target.parts:
            errors.append(f"助力产出件不许落在 .git 内：{target}")

    if errors:
        return deny("助力未过：\n" + "\n".join(f"- {e}" for e in errors))

    record(task_root, "助力", header, None, target, "助力", prompt, sid)
    return 0


def scan_mode(header: dict, prompt: str, data: dict) -> int:
    """独立扫描代理：模型 3.0 可产出/待修改阶段可用，只记台账不核回执。

    头行：模式: 扫描 ／ 任务: 工作项/批次/用户指令 ／ 独立: 是 ／ 产出件: <正文或扫描单>
    """
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []
    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("model_version") or "") == "3.0":
        phase = str(st.get("phase") or "")
        if phase not in ("可产出", "待修改", "待读依据"):
            return deny(f"模型 3.0 扫描代理只许在待读依据、可产出或待修改阶段用；当前阶段 {phase or '空'}")
    task = str(header.get("任务") or header.get("授权") or "").strip()
    if not task:
        errors.append("扫描缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("扫描任务来源写法不合：以工作项、批次、用户指令或确认人开头")
    if not independent_ok(str(header.get("独立") or "")):
        errors.append("扫描缺独立声明：独立: 是")
    out_raw = str(header.get("产出件") or header.get("目标") or "").strip()
    if not out_raw:
        errors.append("扫描缺产出件：产出件: <正文或扫描单>")
    task_root = resolve(str(header.get("任务根") or ""), [cwd, ROOT]) if header.get("任务根") else cwd
    target = resolve(out_raw, [task_root, cwd, ROOT]) if out_raw else None
    if target is not None and not target.exists():
        errors.append(f"产出件打不开：{out_raw}")
    if errors:
        return deny("独立扫描代理未过：\n" + "\n".join(f"- {e}" for e in errors))
    record(task_root, "扫描", header, None, target, "扫描", prompt, sid)
    return 0


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("tool_name") not in ("Agent", "Task"):
        return 0
    prompt = str((data.get("tool_input") or {}).get("prompt", ""))
    header = parse_prompt_header(prompt)
    mode = str(header.get("模式") or "").strip()

    if mode in ("单件", "拆分", ""):
        sid = str(data.get("session_id") or "").strip()
        cwd = Path(data.get("cwd") or ROOT).resolve()
        _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
        if st and str(st.get("model_version") or "") == "3.0":
            return v3_gate(header, prompt, data, st, cwd, sid)
    if mode == "单件":
        return single_mode(header, prompt, data)
    if mode == "助力":
        return assist_mode(header, prompt, data)
    if mode == "扫描":
        return scan_mode(header, prompt, data)
    if mode in ("拆分", ""):
        return split_mode(header, prompt, data)
    return deny("模式只写「拆分」「单件」「助力」；旧「扫描」并入助力，产出类型写扫描；现在的写法是：" + mode)


if __name__ == "__main__":
    sys.exit(main())
