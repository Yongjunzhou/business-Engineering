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

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-17 独立审查子代理提示与规程"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import (  # noqa: E402
    active_state, deny_pre_tool as deny, is_under, read_payload, event_branch)
from 脚本底座 import ROOT, parse_prompt_header  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 规则集视图  # noqa: E402
from 子代理共用 import single_mode, split_mode  # noqa: E402
from 批次共用 import independent_ok, record, resolve, task_ok  # noqa: E402

ASSIST_OUTPUTS = ("材料", "探索", "命令输出", "读数", "扫描")


def _prompt_field(prompt: str, key: str) -> str:
    for line in str(prompt or "").splitlines():
        m = re.match(rf"^\s*{re.escape(key)}\s*[:：]\s*(.+?)\s*$", line)
        if m:
            return m.group(1).strip().strip("`")
    return ""


def _ledger_route_used(task_root: Path, route: str, round_no,
                       receipt: Path | None = None) -> str:
    """同一步内同一路次同一轮次已有 start 或 done 时返回拒绝说明。

    路次编号按阶段复用（如 C9 至 C11 各阶段都用），台账去重按回执路径区分步；
    旧记录无回执时仍按同路次同轮次拦。
    """
    if not route or round_no is None:
        return ""
    for rec in 公共底座.subagent_ledger_rows(task_root):
        if str(rec.get("event") or "") not in ("start", "done"):
            continue
        if str(rec.get("route") or "").upper() != str(route).upper():
            continue
        rr = 公共底座.parse_round(rec.get("round"))
        if rr is None or int(rr) != int(round_no):
            continue
        if receipt is not None:
            rec_receipt = str(rec.get("receipt") or "").strip()
            if rec_receipt:
                try:
                    if Path(rec_receipt).resolve() != Path(receipt).resolve():
                        continue
                except Exception:
                    continue
        return (f"路次 {route} 第 R{round_no} 轮子代理台账已有 {rec.get('event')} 记录；"
                "同一路次同一轮次只起一个审查子代理")
    return ""


def _narrow_gate(header: dict, prompt: str, data: dict, st: dict,
                 cwd: Path, sid: str, *, final: bool) -> int:
    """必改复核子代理闸：只核必改项与改后指纹，类别必改复核，路次轮次沿用原审。"""
    errors: list[str] = []
    cls = str(header.get("类别") or header.get("审查类别") or "").strip()
    mode = str(header.get("模式") or "").strip()
    if mode and mode != "单件":
        errors.append("必改复核只走单件模式：模式: 单件")
    if cls != 公共底座.NARROW_REVIEW_CLASS:
        errors.append(f"必改复核须写类别：类别: {公共底座.NARROW_REVIEW_CLASS}")
    route = 公共底座.parse_route_id(header.get("路次"))
    round_no = 公共底座.parse_round(header.get("轮次"))
    task = str(header.get("任务") or header.get("授权") or "").strip()
    indep = str(header.get("独立") or "").strip()
    root_raw = str(header.get("任务根") or header.get("审阅根") or "").strip()
    task_root = resolve(root_raw, [cwd, ROOT]) if root_raw else cwd
    if not task:
        errors.append("缺任务来源：任务: <工作项/批次/用户指令>")
    elif not task_ok(task):
        errors.append("任务来源写法不合：以工作项、批次、用户指令或确认人开头")
    if not independent_ok(indep):
        errors.append("缺独立声明或声明为否：独立: 是")
    if final:
        want_route = "F1"
        want_round = 1
        exp_receipt = 公共底座.narrow_receipt_path(
            st, want_route, 公共底座.narrow_recheck_round(st, final=True), final=True)
        exp_fp = 公共底座.deliverable_fp(st).strip().lower()[:8]
        targets = [Path(p) for p in 公共底座.deliverable_targets(st)]
    else:
        routes = 公共底座.stage_rework_items_by_route(st)
        want_round = int(st.get("review_round") or 1)
        want_route = route
        exp_receipt = 公共底座.narrow_receipt_path(
            st, route, 公共底座.narrow_recheck_round(st), final=False)
        exp_fp = 公共底座.compute_snapshot_fp(st).strip().lower()[:8]
        targets = [Path(str(st.get("step_dir") or ""))]
        if not route or route not in routes:
            errors.append("路次不在本轮必改项路次里：" + (route or "空"))
    if route and route.upper() != want_route.upper():
        errors.append(f"必改复核路次须为 {want_route}")
    if round_no is None:
        errors.append(f"缺轮次：轮次: R{want_round}")
    elif round_no != want_round:
        errors.append(f"必改复核轮次栏写原轮次 R{want_round}，不是 R{round_no}")
    receipt_raw = str(header.get("回执") or "").strip()
    receipt = resolve(receipt_raw, [task_root, cwd, ROOT]) if receipt_raw else None
    if receipt is None or receipt.resolve() != exp_receipt.resolve():
        errors.append(f"必改复核回执路径须为 {exp_receipt}")
    dup = _ledger_route_used(task_root, want_route, want_round, exp_receipt)
    if dup:
        errors.append(dup)
    fp_raw = _prompt_field(prompt, "被审件指纹")
    if not fp_raw:
        errors.append("缺被审件指纹：Agent 起手参数须写 被审件指纹: <改后指纹>")
    elif not exp_fp:
        errors.append("必改复核被审件指纹为空，不能起子代理")
    elif fp_raw.lower()[:8] != exp_fp:
        errors.append(f"被审件指纹 {fp_raw} 与现行指纹 {exp_fp} 不符")
    target_raw = str(header.get("目标") or "").strip()
    hit_target = None
    for part in re.split(r"[；;]", target_raw):
        part = part.strip()
        if not part:
            continue
        cand = resolve(part, [task_root, cwd, ROOT])
        if cand.exists():
            hit_target = cand
            break
    if hit_target is None:
        errors.append("目标打不开或不存在的被审件")
    if errors:
        return deny("必改复核子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))
    record(task_root, "单件", header, exp_receipt, hit_target, want_route, prompt, sid)
    return 0


def review_gate(header: dict, prompt: str, data: dict, st: dict,
            cwd: Path, sid: str) -> int:
    """审查子代理闸：核类别、轮次、路次、回执路径与拆分方案。"""
    errors: list[str] = []
    cls = str(header.get("类别") or header.get("审查类别") or "").strip()
    phase = str(st.get("phase") or "")
    fr_phase = str(st.get("final_review_phase") or "")
    if 公共底座.uses_quality_policy(st) and fr_phase == "过程末待修改":
        return deny("过程末待修改阶段不再起审查子代理；"
                    "按回执修改交付文档并写 过程末审核/过程末修改处置表.md。")
    if 公共底座.uses_quality_policy(st) and fr_phase == "过程末待复核":
        return _narrow_gate(header, prompt, data, st, cwd, sid, final=True)
    if phase == "待复核":
        return _narrow_gate(header, prompt, data, st, cwd, sid, final=False)
    in_final = 公共底座.uses_quality_policy(st) and fr_phase == "过程末待审查"
    if in_final:
        spec = 公共底座.final_review_spec()
        want_cls = str(spec.get("class") or "文档质量审查")
        want_route = str(spec.get("route") or "F1").upper()
        want_round = int(spec.get("round") or 1)
        route = 公共底座.parse_route_id(header.get("路次"))
        round_no = 公共底座.parse_round(header.get("轮次"))
        receipt_raw = str(header.get("回执") or "").strip()
        task = str(header.get("任务") or header.get("授权") or "").strip()
        indep = str(header.get("独立") or "").strip()
        root_raw = str(header.get("任务根") or header.get("审阅根") or "").strip()
        task_root = resolve(root_raw, [cwd, ROOT]) if root_raw else cwd
        dup = _ledger_route_used(task_root, want_route, want_round,
                                公共底座.final_review_receipt_path({"task_root": str(task_root)}))
        if dup:
            errors.append(dup)
        fp_raw = _prompt_field(prompt, "被审件指纹")
        exp_fp = 公共底座.deliverable_fp(st).strip().lower()[:8]
        if not fp_raw:
            errors.append("缺被审件指纹：Agent 起手参数须写 被审件指纹: <整份交付文档指纹>")
        elif not exp_fp:
            errors.append("整份交付文档不存在或指纹为空，不能起过程末审核子代理")
        elif fp_raw.lower()[:8] != exp_fp:
            errors.append(f"被审件指纹 {fp_raw} 与整份交付文档指纹 {exp_fp} 不符")
        if cls != want_cls:
            errors.append(f"过程末审核须写类别：类别: {want_cls}")
        if route != want_route:
            errors.append(f"过程末审核路次须写 {want_route}")
        if round_no != want_round:
            errors.append(f"过程末审核轮次须写 R{want_round}")
        if not task:
            errors.append("缺任务来源：任务: <工作项/批次/用户指令>")
        elif not task_ok(task):
            errors.append("任务来源写法不合：以工作项、批次、用户指令或确认人开头")
        if not independent_ok(indep):
            errors.append("缺独立声明或声明为否：独立: 是")
        exp_receipt = 公共底座.final_review_receipt_path({"task_root": str(task_root)})
        receipt = resolve(receipt_raw, [task_root, cwd, ROOT]) if receipt_raw else None
        if receipt is None or receipt.resolve() != exp_receipt.resolve():
            errors.append(f"过程末审核回执路径须为 {exp_receipt}")
        target_raw = str(header.get("目标") or "").strip()
        target = resolve(target_raw, [task_root, cwd, ROOT]) if target_raw else None
        if target is None or not target.exists():
            errors.append("目标打不开或不存在的整份交付文档")
        if errors:
            return deny("过程末审核子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))
        record(task_root, "单件", header, receipt, target, want_route, prompt, sid)
        return 0
    if phase != "待审查":
        return deny(f"当前阶段 {phase or '空'} 不许起审查子代理；"
                    "待审查阶段才许起本等级所需类别审查子代理。")
    allowed_classes = (公共底座.stage_review_classes(st)
                       if 公共底座.uses_quality_policy(st)
                       else list(公共底座.LEGACY_REVIEW_CLASSES))
    if cls not in allowed_classes:
        errors.append("须写本等级所需审核类别：" + "、".join(allowed_classes or ["无阶段审核"]))
    round_no = 公共底座.parse_round(header.get("轮次"))
    cur_round = int(st.get("review_round") or 0)
    if round_no is None:
        errors.append(f"缺轮次：轮次: R{cur_round or 1}")
    elif not cur_round:
        errors.append("当前不在审查轮次")
    elif round_no != cur_round:
        errors.append(f"轮次 R{round_no} 不是当前轮次 R{cur_round}")
    if (公共底座.uses_quality_policy(st) and cls in allowed_classes
            and round_no is not None and round_no > max(1, 公共底座.class_round_limit(st, cls))):
        errors.append(f"本等级{cls}每类每阶段固定 {max(1, 公共底座.class_round_limit(st, cls))} 轮；不得起下一轮")
    if not str(header.get("路次") or "").strip():
        errors.append("缺路次：路次: <拆分方案里的路次>")
    route = 公共底座.parse_route_id(header.get("路次"))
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
    fp_raw = _prompt_field(prompt, "被审件指纹")
    exp_fp = str(st.get("snapshot_fp") or "").strip().lower()[:8]
    if not fp_raw:
        errors.append("缺被审件指纹：Agent 起手参数须写 被审件指纹: <冻结快照前八位>")
    elif not exp_fp:
        errors.append("批次状态缺冻结快照指纹；先冻结快照再起审查子代理")
    elif fp_raw.lower()[:8] != exp_fp:
        errors.append(f"被审件指纹 {fp_raw} 与冻结快照 {exp_fp} 不符")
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
    if route and round_no is not None:
        dup = _ledger_route_used(task_root, route, round_no, receipt)
        if dup:
            errors.append(dup)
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
        plan_path = 公共底座.review_plan_path(st)
    if plan_path is None:
        errors.append("拆分方案打不开；先按 D-5-5 写审查拆分方案")
        info: dict = {"routes": [], "errors": [], "text": ""}
        plan_errors: list[str] = []
    else:
        info = 公共底座.parse_review_plan(st, plan_path)
        plan_errors = 公共底座.validate_review_plan(st, info, require_coverage=False)
        errors.extend(plan_errors)
    row = next((r for r in info.get("routes") or []
                if r["route"] == route and (not cls or r["class"] == cls)), None)
    if route and row is None:
        errors.append(f"路次 {route} 不在拆分方案的{cls or '该'}类路由里")
    elif row is not None:
        if row.get("round") not in (None, cur_round):
            errors.append(f"拆分方案路次 {route} 轮次是 R{row.get('round')}，不是本轮 R{cur_round}")
        if 公共底座.uses_quality_policy(st):
            expected = 公共底座.expected_review_receipt_path(st, route, cur_round)
        else:
            expected = 公共底座.resolve_receipt_path(st, row.get("receipt") or "")
        if receipt and expected and receipt.resolve() != expected.resolve():
            errors.append(f"回执路径与拆分方案不符；路次 {route} 应为 {expected}")
        vids = 公共底座.route_view_ids(row)
        need_view = bool(vids) or (公共底座.is_view_mode(st) and row.get("class") == "过程符合性审查")
        if need_view:
            if not vids:
                errors.append("拆分方案本路判据栏缺视图号；按视图口径先补 D-5-5")
            hv = _prompt_field(prompt, "执行单")
            he = _prompt_field(prompt, "执行单回执")
            if not hv:
                errors.append("缺执行单：Agent 起手参数须写 执行单: <视图号>")
            if not he:
                errors.append("缺执行单回执：Agent 起手参数须写 执行单回执: <路径>")
            if hv and vids:
                hvs = 规则集视图.extract_view_ids(hv)
                if sorted(hvs) != sorted(vids):
                    errors.append(f"执行单视图号与拆分方案不符：参数 {('、'.join(hvs) or hv)}，方案 {'、'.join(vids)}")
            if he:
                exp = 公共底座.execution_receipt_path(st, route, cur_round)
                try:
                    if Path(he).resolve() != exp.resolve():
                        errors.append(f"执行单回执路径不符：应为 {exp}")
                except Exception:
                    errors.append(f"执行单回执路径解析不了：{he}")
            for vid in vids:
                ok_b, msg_b = 规则集视图.verify_block(str(vid)[:2], vid, prompt)
                if not ok_b:
                    errors.append(msg_b)
    if errors:
        return deny("子代理闸未过：\n" + "\n".join(f"- {e}" for e in errors))
    record(task_root, "单件", header, receipt, target, route, prompt, sid)
    return 0


def assist_mode(header: dict, prompt: str, data: dict) -> int:
    sid = str(data.get("session_id") or "").strip()
    cwd = Path(data.get("cwd") or ROOT).resolve()
    errors: list[str] = []

    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if st and str(st.get("model_version") or "") == "4.0":
        if str(st.get("phase") or "") == "待审查":
            return deny("待审查阶段只许起本等级所需类别审查子代理；"
                        "助力只能在待读依据、可产出或待修改阶段用。")
        if str(st.get("phase") or "") == "待复核":
            return deny("待复核阶段只许起必改复核子代理；助力不得充当必改复核。")
        if (公共底座.uses_quality_policy(st)
                and str(st.get("final_review_phase") or "") in
                ("过程末待审查", "过程末待修改", "过程末待复核")):
            return deny("过程末文档质量审核阶段只许按 F1 起该路审查子代理（待审查时）；"
                        "助力不得充当过程末审核。")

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


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    _eb = event_branch(data, '子代理闸')
    if _eb is not None:
        return _eb
    if data.get("tool_name") not in ("Agent", "Task"):
        return 0
    prompt = str((data.get("tool_input") or {}).get("prompt", ""))
    header = parse_prompt_header(prompt)
    mode = str(header.get("模式") or "").strip()

    if mode in ("单件", "拆分", ""):
        sid = str(data.get("session_id") or "").strip()
        cwd = Path(data.get("cwd") or ROOT).resolve()
        _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
        if st and str(st.get("model_version") or "") == "4.0":
            return review_gate(header, prompt, data, st, cwd, sid)
    if mode == "单件":
        return single_mode(header, prompt, data)
    if mode == "助力":
        return assist_mode(header, prompt, data)
    if mode in ("拆分", ""):
        return split_mode(header, prompt, data)
    return deny("模式只写「拆分」「单件」「助力」；旧「扫描」并入助力，产出类型写扫描；现在的写法是：" + mode)


if __name__ == "__main__":
    sys.exit(main())
