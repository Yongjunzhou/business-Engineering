#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次管理引擎：开工、发卡、工作项管理、提交文档、确认登记、状态审计。

命令入口为 01-工作脚本/01-命令入口/02-批次管理.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    EXEMPT_FILE, ROOT, TOOL_DIR, Ledger, active_states, approved,
    archived_step_table_anchor, artifact, atomic_write_text, claim_document,
    clause_anchor, concrete_outputs, dispatch_main, document_conflict,
    ensure_utf8, example_for, execution_discipline_hash,
    find_entry_file, find_process_doc, find_table, find_task_root, first_unpassed,
    is_under, load_profile, manifest_path_for, manifest_path_for_binding, open_red_card, open_red_cards_list,
    resolve_tool_rel,
    owner_session, parse_tables, process_doc_path, prompt_event_ok, publish_stages,
    purge_claims, read_claims, read_json_file, read_jsonl, read_progress,
    read_text, red_cards_open, release_documents, required_review_rules,
    required_rules, resolve_location, run_process, session_id, set_progress, sha8,
    step_by_id, step_table_anchor, stop_event, 文件锁,
)
from 工作项状态 import (  # noqa: E402
    close as close_item, complete as complete_item, handoff, issue_segment,
    new_work_item, pause as pause_item, read_state, set_focus, set_segment_status,
    write_state,
)
from 段授权模型 import (  # noqa: E402
    GRADE_STOP_LEVELS, get_segment, grade_stop_set, map_stop_rows, read_grade,
    read_stop_list, segment_end, segment_problem, segment_signature, step_index,
    stop_confirm_recorded, stop_info, stop_list_gaps, stop_set_from_state,
    write_stop_list,
)
from 来源锁 import source_problems  # noqa: E402
import 规则集视图  # noqa: E402
import 模型30  # noqa: E402
import legacy20  # noqa: E402
from 批次共用 import allows_new_batch  # noqa: E402
import 停点议单  # noqa: E402

entry_file = find_entry_file
BUDGET_ITEMS = ("可用时间", "可验证步数", "质量上限")


def read_budget(task_root: Path) -> tuple[str, str]:
    """读入口页表A-1 的预算与范围栏；缺栏或未填实际值即不开工（4.7、表A-1）。"""
    p = entry_file(task_root)
    if not p:
        return "", "缺入口文件，读不到表A-1 的预算与范围栏；补入口文件再开工"
    text = read_text(p)
    value = ""
    for t in parse_tables(text):
        for _, row in t["rows"]:
            if row and row[0].strip().startswith(("预算与范围", "预算和范围")):
                value = row[1].strip() if len(row) > 1 else ""
                break
        if value:
            break
    if not value:
        m = re.search(r"预算与范围[：:]\s*([^\n]+)", text)
        value = m.group(1).strip() if m else ""
    if not value:
        return "", "表A-1 缺「预算与范围」栏；按 4.7 补可用时间、可验证步数、质量上限再开工"
    parsed = {}
    for k in BUDGET_ITEMS:
        m = re.search(rf"{k}\s*[：:、,，\s]\s*([^；;、]+)", value)
        v = m.group(1).strip() if m else ""
        if any(x in v for x in BUDGET_ITEMS):
            v = ""                      # 下一项的名字被当成了这一项的值
        parsed[k] = v
    blank = [k for k, v in parsed.items() if not v]
    if blank:
        return "", f"预算与范围缺 {'、'.join(blank)} 的实际内容；三项写全再开工"
    placeholders = ("按 4.7", "按4.7", "缺这一栏", "待填", "填写", "见 4.7", "见4.7")
    if any(w in value for w in placeholders):
        return "", f"预算与范围仍是模板或占位文字：{value}；填实际值再开工"
    vague = ("待定", "未知", "若干", "待补", "待填", "未定", "TBD", "TODO")
    bad = []
    for k, v in parsed.items():
        if any(x in v for x in vague):
            bad.append(k)
        elif k == "可验证步数" and not re.search(r"[0-9一二三四五六七八九十百千万两]", v):
            bad.append(k)
        elif k == "质量上限" and not any(g in v for g in GRADE_STOP_LEVELS):
            bad.append(k)
    if bad:
        return "", f"预算与范围缺 {'、'.join(bad)} 的实际值；三项写全再开工"
    return value, ""


def last_registered(task_root: Path, doc: Path) -> str:
    p = task_root / "文档登记.jsonl"
    last = ""
    for rec in read_jsonl(p):
        try:
            same = Path(str(rec.get("document"))).resolve() == Path(str(doc)).resolve()
        except Exception:
            same = str(rec.get("document")) == str(doc)
        if same:
            last = str(rec.get("version") or "")
    return last



def stale_steps(manifest: dict, guide: Path) -> dict[str, str]:
    """逐步核条款锚或必读行段；返回 步号 → 说明。旧锚步按锚核，其余步核必读行段存在与行数。"""
    out: dict[str, str] = {}
    for s in manifest.get("steps") or []:
        crit = s.get("criteria") or {}
        anchor = str(crit.get("anchor") or "").strip()
        cids = re.findall(r"\d+(?:\.\d+)+", str(crit.get("clause") or ""))
        if anchor and cids:
            src = str(s.get("source") or (manifest.get("guide") or {}).get("path") or "")
            p = Path(src)
            p = p if p.is_absolute() else ROOT / p
            if not p.is_file():
                p = guide
            if clause_anchor(read_text(p), cids[0]) != anchor:
                out[str(s.get("id"))] = cids[0]
            continue
        bad: list[str] = []
        for r in s.get("required_reading") or []:
            if not isinstance(r, dict):
                continue
            rel = str(r.get("path") or "").strip()
            if not rel:
                continue
            rp = Path(rel)
            rp = rp if rp.is_absolute() else ROOT / rp
            if not rp.is_file():
                bad.append(f"缺 {rel}")
                continue
            try:
                nlines = len(read_text(rp).splitlines())
            except Exception:
                bad.append(f"读不了 {rel}")
                continue
            try:
                st_i = int(r.get("start") or 0)
                en_i = int(r.get("end") or 0)
            except Exception:
                bad.append(f"行号不合 {rel}")
                continue
            if st_i < 1 or en_i < st_i:
                bad.append(f"行段不合 {rel}:{st_i}-{en_i}")
            elif en_i > nlines:
                bad.append(f"行段越界 {rel}:{en_i}>{nlines}")
        if bad:
            out[str(s.get("id"))] = "；".join(bad[:2])
    return out


def _view_section_v3(views: list[dict] | None) -> str:
    views = views or []
    if not views:
        return "## 本阶段执行单提示词（原文）\n\n本阶段无主笔写作视图。\n"
    ids = "、".join(v.get("view_id", "") for v in views if v.get("view_id"))
    parts = ["## 本阶段执行单提示词（原文）", "",
             f"本阶段适用视图：{ids}。", ""]
    for v in views:
        try:
            block = 规则集视图.render_prompt_block(v.get("rule"), v.get("view_id"))
        except Exception:
            block = ""
        if block:
            parts.append(block.rstrip())
            parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def card_text_v3(step: dict, focus: str, nonce: str, now: str, grade: str,
                 batch: str, work_dir: str, agent: str, output: str,
                 criteria: str = "", step_id: str = "",
                 profile: dict | None = None,
                 views: list[dict] | None = None,
                 policy_version: str = "") -> str:
    """模型 3.0 阶段卡卡面；开工与发卡共用一份。一个编制阶段一张。"""
    sid = str(step_id or step.get("id") or "")
    substeps = step.get("substeps") or []

    def _substep_line(s: dict) -> str:
        ref = str(s.get("criteria_ref") or "").strip()
        orig = str(s.get("orig_steps") or "").strip()
        parts = []
        if s.get("source_kind") == "特有步骤":
            parts.append("特有步骤")
        if ref:
            parts.append(f"判据 {ref}")
        elif orig:
            parts.append(f"原步 {orig}")
        tag = ("（" + "；".join(parts) + "）") if parts else ""
        return (f"- {s.get('id', '')} {s.get('name', '')}{tag}："
                f"{'；'.join(s.get('outputs') or []) or '（未列产出）'}")

    sub_text = "\n".join(_substep_line(s) for s in substeps) or "- （清单未列步骤）"
    readings = step.get("required_reading") or []
    reading_lines = []
    for r in readings:
        if isinstance(r, dict):
            reading_lines.append(
                f"- {r.get('kind', '依据')} `{r.get('path', '')}` 行 "
                f"{r.get('start', '')}-{r.get('end', '')}：{r.get('purpose', '')}")
        else:
            reading_lines.append(f"- {r}")
    reading_text = "\n".join(reading_lines) or "- （按本阶段必读规则、模板与范例；发卡前补必读范围）"
    outputs = "；".join(step.get("outputs") or []) or output or "（未填）"
    crit = ((step.get("criteria") or {}).get("clause") or criteria
            or (step.get("criteria") or {}).get("quote") or "")
    stop_text = step.get("stop") or "按等级停点"
    forbidden = step.get("forbidden") or "全库、别步产出、别路回执"
    grade_s = str(grade or "").strip()
    new_policy = str(policy_version or "").strip() == 模型30.POLICY_VERSION
    if new_policy:
        stop_text = 模型30.stop_text_for_stage(grade_s, sid)
        card_state = {"model_version": "3.0", "quality_policy_version": policy_version,
                      "grade": grade_s, "current_step": sid}
        classes = 模型30.stage_review_classes(card_state)
        names = {"规则复核": "规则复核", "过程符合性审查": "过程质量审核",
                 "文档质量审查": "文档质量审核"}
        class_names = "、".join(names.get(c, c) for c in classes)
        rule_views = 模型30.rule_review_views_for_step(sid, step=step)
        views_txt = "、".join(rule_views) or "按本阶段适用规则集 R1 视图"
        no_review = not classes
        round_limit = 1 if classes else 0
        round_desc = "每类每阶段 1 轮" if classes else "无阶段审核"
        round_label = "审查类别与轮次"
        round_value = f"{round_limit} 轮（{class_names or '无阶段审核'}）"
        if no_review:
            review_header = "本阶段产出不设阶段独立审查"
            review_cell = ("本等级不设阶段独立审核；按必读依据与范例先读后写，产出同时交生成说明。"
                           "过程末将做文档质量审核一轮（过程末审核/F1-R1-审核回执.md）；未闭合不得交付或收口。")
            review_notice = ("本等级不设阶段独立子代理审核；机械关与生成说明核对过即进入下一阶段。"
                             "过程末将做文档质量审核一轮，受审件为整份交付文档；未闭合不得交付或收口。")
        else:
            review_header = ("本阶段产出将接受规则复核" if classes == ["规则复核"]
                             else "本阶段产出将接受规则复核、过程质量审核与文档质量审核三类独立审核")
            review_cell = (f"本阶段所需审核类别：{class_names}；每类轮次上限 1 轮（每类每阶段固定 1 轮）；"
                           f"本阶段适用规则复核视图：{views_txt}；审核回执落 阶段目录/审查回执/<路次>-R<轮次>-审核回执.md，"
                           f"执行单回执落 <路次>-R<轮次>-执行单回执.md；本轮出现必改项的写修改处置表，修改完成即过阶段，不再复审；"
                           "五级过程末各做一轮文档质量审核（过程末审核/F1-R1-审核回执.md）。"
                           "主笔须按卡列必读规则、模板与范例先读后写，产出同时交生成说明。")
            review_notice = (f"本阶段产出将接受{class_names}独立审核，每类每阶段固定 1 轮；"
                             f"本阶段适用规则复核视图：{views_txt}；本轮出现必改项时按回执修改并写修改处置表，"
                             "修改完成即过阶段，不再复审；五级过程末另做一轮文档质量审核，未闭合不得进入最终交付确认或收口。"
                             "请严格按必读规则、模板与范例先读后写，产出同时写生成说明。")
        req_tail = ("本等级所需各类全部合格且必改清零才发下一阶段卡；"
                    "五级过程末文档质量审核各一轮，未闭合不得进入最终交付确认或收口。")
    else:
        rounds = {}
        if isinstance(profile, dict) and isinstance(profile.get("review_rounds"), dict):
            rounds = profile.get("review_rounds") or {}
        if not rounds:
            rounds = {"良好": 1, "优秀": 2, "优加": 3}
        no_review = grade_s in ("一般", "合格")
        round_limit = 0 if no_review else rounds.get(grade_s, int(step.get("max_rounds") or 3))
        round_desc = "、".join(f"{k} {v}" for k, v in rounds.items())
        round_label = "轮次上限"
        round_value = f"{round_limit} 轮（按档型：{round_desc}）"
        review_header = "本阶段产出不设独立审查" if no_review else "本阶段产出将接受独立审查"
        review_cell = ("本等级不设阶段独立审查；按必读依据与范例先读后写，产出同时交生成说明。"
                       if no_review else
                       f"本阶段产出须通过过程符合性审查与文档质量审查两类独立子代理审查；过程符合性审查核对读迹、产出件、过程证据、机械关读数与台账；文档质量审查由资深专家按本阶段必读规则、模板与范例核对内容质量、结构逻辑与表达。审查轮次按质量等级定：{round_desc}；达上限后按回执修改完成即进入下一阶段，不再复审。主笔须严格按卡列必读规则、模板与范例先读后写，产出同时交生成说明。")
        review_notice = ("本等级不设两类独立子代理审查；机械关与生成说明核对过即进入下一阶段。"
                         if no_review else
                         f"本阶段产出将被两类独立子代理审查：过程符合性审查查读前与引据、件齐与模板、证据与台账、生成说明与产出一致性；文档质量审查由资深专家查规则忠实性、内容准确完整、结构逻辑与表达可读性。审查轮次按质量等级定：{round_desc}；达上限后按回执修改完成即进入下一阶段，不再复审。请严格按必读规则、模板与范例先读后写，产出同时写生成说明。")
        req_tail = "两类全部合格且必改清零才发下一阶段卡。"
    return f"""# 阶段卡 {sid}

| 栏目 | 内容 |
|---|---|
| 阶段号 | {sid} |
| 名称 | {step.get('name', '')} |
| 阶段 | 编制阶段 |
| {review_header} | {review_cell} |
| 必读依据 | 见下方必读依据清单 |
| 产出 | {outputs} |
| 判据 | {crit} |
| {round_label} | {round_value} |
| 停点与授权 | {stop_text} |
| 禁止读项 | {forbidden} |
| 工作项 | {focus} |
| 焦点 | {focus} |
| 批次 | {batch} |
| 工作目录 | {work_dir} |
| 代理 | {agent} |
| nonce | {nonce} |
| 发卡时间 | {now} |

## 审查预告

{review_notice}

## 必读依据清单

{reading_text}

## 编制步骤清单

{sub_text}

{_view_section_v3(views)}
## 要求

读前留读迹与 read_id 并写研读记录；未读全不许写正式产出。产出须附生成说明，按产出位置逐项写依据类别、依据来源、落实方式、取舍与未落项。进入待审查后只可调用 Agent 起审查子代理；{req_tail}
"""


def _main_开工() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--binding", default="")
    ap.add_argument("--route-row", default="")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--step", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--manifest", default="")
    ap.add_argument("--agent", default="主笔")
    ap.add_argument("--mode", default="编制型", choices=["编制型", "编辑型", "审阅型"],
                    help="工作项模式；编制型建任务根，编辑型与审阅型不建")
    ap.add_argument("--action", default="",
                    help="路由卡动作；覆盖清单里的动作，用于清单动作非单一动词短语时")
    ap.add_argument("--primary-action", default="",
                    help="本步主动作；须为单一动作，齐查按它判原子性")
    ap.add_argument("--judgment-class", default="",
                    choices=["", "机械件", "判断件", "决策件"],
                    help="本步产出按 3.7 判类")
    ap.add_argument("--steps", default="",
                    help="返工范围，如 5.1-5.5；一次签字放开连续几步，每步仍各自收工")
    ap.add_argument("--confirmer", default="确认人")
    ap.add_argument("--open-nonce", default="",
                    help="开工确认的登记号；签发首段时写入 prev_sign_nonce")
    ap.add_argument("--reason", default="", help="跳步理由；与确认人一起才放行")
    ap.add_argument("--semantic-review", action="store_true",
                    help="本批要求语义审查回执；收工与门禁都核")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--takeover", action="store_true",
                    help="接管另一会话占用的任务根或文档；须 --confirmer 与 --reason")
    ap.add_argument("--legacy20", action="store_true",
                    help="显式 legacy 开关：只为旧批收口、维护或回归新开 2.0 批次")
    args = ap.parse_args()

    if args.mode in ("编辑型", "审阅型"):
        print(f"{args.mode}轻量开工已停用：现行只支持编制型开工；"
              "编辑型与审阅型尚未接入模型 4.0，不建批次状态")
        return 2

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    guide_is_00 = (guide.resolve()
                   == (ROOT / "00-文档编制工具" / "00-指南手册" / "00-文档编制作业指南.md").resolve())
    binding_data = None
    if args.binding:
        bp = Path(args.binding)
        if not bp.is_absolute():
            cand = ROOT / bp
            if not cand.is_file():
                cand = TOOL_DIR / bp
            bp = cand
        if not bp.is_file():
            print(f"类型绑定不存在：{bp}")
            return 2
        try:
            binding_data = json.loads(bp.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"类型绑定不是合法 JSON：{exc}")
            return 2
        args.binding = str(bp.resolve())
    if args.route_row and not args.binding and not args.legacy20:
        # 每次编制都配一本规定：「其他」行自动选路由为「其他」的通用规定绑定。
        if args.route_row == "其他":
            for jp in sorted((TOOL_DIR / "03-判据参数" / "13-类型绑定").glob("*.json")):
                try:
                    cand = json.loads(jp.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if str((cand.get("route") or {}).get("row") or "") == "其他":
                    args.binding = str(jp.resolve())
                    binding_data = cand
                    break
            if binding_data is None:
                print("其他行找不到通用规定绑定")
                return 2
        else:
            print("非其他行须 --binding")
            return 2
    if guide_is_00 and not args.route_row and not args.binding and not args.legacy20:
        print("用 00 号开工须 --route-row 并配一本规定；类型绑定由 --binding 给出，其他行自动配通用规定")
        return 2
    if args.route_row and binding_data is not None:
        route = binding_data.get("route") or {}
        ok_rows = {str(route.get("row") or ""), str(route.get("type_name") or ""),
                   str(binding_data.get("binding_id") or ""),
                   Path(str(args.binding or "")).stem}
        if args.route_row.strip() not in ok_rows and args.route_row.strip() != "绑定":
            print(f"route-row 与类型绑定不一致：route-row {args.route_row}，"
                  f"绑定 route.row {route.get('row', '')}")
            return 2

    try:
        profile = load_profile(args.profile)
    except ValueError as exc:
        print(f"档型不合规：{exc}")
        return 2
    if profile.get("pilot"):
        if not str(profile.get("pilot_reason") or "").strip():
            print("pilot 档型必须写 pilot_reason：说明为什么跳过事件对齐、何时退出 pilot")
            return 2
        until = str(profile.get("pilot_until") or "").strip()
        try:
            expired = date.today() > date.fromisoformat(until)
        except ValueError:
            expired = True
        if expired:
            print(f"pilot 已过期或未写 pilot_until：{until or '空'}；请退出 pilot 或续期")
            return 2
    if args.manifest:
        raw_manifest = Path(args.manifest)
        if not raw_manifest.is_absolute():
            cand_cwd = (Path.cwd() / raw_manifest)
            cand_root = ROOT / raw_manifest
            raw_manifest = cand_cwd if cand_cwd.is_file() else cand_root
        manifest_path = raw_manifest.resolve()
    elif binding_data is not None:
        try:
            manifest_path = manifest_path_for_binding(binding_data, TOOL_DIR)
        except ValueError as exc:
            print(str(exc))
            return 2
    elif args.route_row == "其他":
        manifest_path = manifest_path_for(guide, TOOL_DIR)
    else:
        local = Path(args.task_root).resolve() / "清单" / "执行清单.json"
        manifest_path = (local if local.is_file()
                         else manifest_path_for(guide, TOOL_DIR))
    if not manifest_path.is_file():
        print(f"步骤执行清单不存在：{manifest_path}；"
              "主笔重跑 清单接入 解析 与 清单接入 合成，确认人重签；批次管理 开工 只核不编")
        return 1
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        print("步骤执行清单不是合法 JSON")
        return 1
    has_type_binding = isinstance(manifest.get("type_binding"), dict)
    mv = str(manifest.get("model_version") or "2.0")
    profile_path_rel = profile.get("name", args.profile)
    if has_type_binding:
        eff_path = manifest_path.parent / "04-有效档型.json"
        if not eff_path.is_file():
            print(f"有效档型快照不在：{eff_path}")
            return 1
        eff_rec = manifest.get("effective_profile") or {}
        if str(eff_rec.get("fp") or "") and sha8(eff_path) != str(eff_rec.get("fp")):
            print("有效档型快照指纹不符；重跑 清单接入 合成")
            return 1
        try:
            profile = load_profile(str(eff_path))
        except Exception as exc:
            print(f"有效档型读不了：{exc}")
            return 2
        try:
            profile_path_rel = eff_path.resolve().relative_to(ROOT).as_posix()
        except Exception:
            profile_path_rel = str(eff_path.resolve())
    confirmed_by = str(manifest.get("confirmed_by") or "").strip()
    if not confirmed_by:
        print("步骤执行清单未签：先由确认人跑 清单接入 解析/合成 的 --confirm；批次管理 开工 不认未签清单")
        return 1
    cproblem = _confirmer_problem(confirmed_by)
    if cproblem:
        print(f"步骤执行清单确认人不是实名确认人：{confirmed_by}；{cproblem}")
        return 1
    if not allows_new_batch(str(manifest.get("model_version") or "2.0"), args.legacy20):
        print("模型 2.0 已冻结：不再新开批次；旧批只收口，维护或回归须显式加 --legacy20")
        return 2

    checklist_path = manifest_path.parent / "准入清单.json"
    admission_needed = bool(profile.get("admission_required") or checklist_path.is_file())
    mguide = manifest.get("guide") or {}
    section_anchor = str(mguide.get("section_anchor") or "").strip()
    if section_anchor:
        if (step_table_anchor(read_text(guide)) or archived_step_table_anchor()) != section_anchor:
            print("步骤表锚与步骤执行清单不符；"
                  "重跑 清单接入 解析 与 清单接入 合成，确认人重签；批次管理 开工 只核不编")
            return 1
    elif not admission_needed and mguide.get("fp") != sha8(guide):
        print("指南指纹与步骤执行清单不符；"
              "主笔重跑 清单接入 解析 与 清单接入 合成，确认人重签；批次管理 开工 只核不编")
        return 1
    if manifest.get("profile") != profile.get("name", args.profile):
        print(f"步骤执行清单档型 {manifest.get('profile')} 与 {args.profile} 不符")
        return 1
    if (manifest.get("mode") and manifest.get("mode") != "extend"
            and manifest.get("mode") != profile.get("mode", "base")):
        print("档型 mode 与清单 mode 不符；"
              "主笔重跑 清单接入 解析 与 清单接入 合成，确认人重签；批次管理 开工 只核不编")
        return 1

    binding = manifest.get("binding") or {}
    new_path = bool(has_type_binding or args.binding or (args.route_row and args.route_row != "其他"))
    for key in ("base", "owner"):
        if key not in binding:
            if new_path:
                print(f"合成清单缺 binding.{key} 键；重跑 清单接入 合成")
                return 1
            continue
        src = binding.get(key)
        if not src:
            if key == "owner" and has_type_binding:
                continue
            if not new_path and key == "owner":
                continue
            print(f"合成清单的 binding.{key} 为空；重跑 清单接入 合成")
            return 1
        p = Path(str(src.get("path", "")))
        p = p if p.is_absolute() else ROOT / p
        if not p.is_file() or sha8(p) != str(src.get("fp", "")):
            print(f"合成清单的 {key} 指纹不符；重跑 清单接入 解析 与 清单接入 合成")
            return 1
    tb = manifest.get("type_binding") if has_type_binding else None
    if tb and not admission_needed:
        tp = Path(str(tb.get("binding_path") or ""))
        tp = tp if tp.is_absolute() else ROOT / tp
        if not tp.is_file() or sha8(tp) != str(tb.get("binding_fp") or ""):
            print("类型绑定指纹不符；重跑 类型绑定 与 清单接入 合成")
            return 1
        mp = Path(str(tb.get("manual_path") or ""))
        mp = mp if mp.is_absolute() else ROOT / mp
        if not mp.is_file() or sha8(mp) != str(tb.get("manual_fp") or ""):
            print("类型手册指纹不符；重跑 类型绑定 与 清单接入 合成")
            return 1

    steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
    if not steps and not admission_needed:
        print("步骤执行清单没有步骤")
        return 1

    if admission_needed:
        if not checklist_path.is_file():
            print(f"档型要求准入清单，{checklist_path.name} 不在；第二至六条与第八条按未查，拒开工")
            return 1
        tool71 = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
                  / "01-命令入口" / "01-清单接入.py")
        r71 = run_process(
            [sys.executable, str(tool71), "准入", "--guide", str(guide),
             "--manifest", str(manifest_path), "--checklist", str(checklist_path)],
            timeout=60,
        )
        if r71.returncode != 0:
            tail71 = [x for x in (r71.stdout or r71.stderr or "").splitlines() if x.strip()][-6:]
            print("准入核对未过，拒开工：\n" + "\n".join(tail71))
            return 1

    rework_range: list[str] = []
    if args.steps:
        problem = _signer_problem(args)
        if problem:
            print("返工范围须 --confirmer 与 --reason；" + problem + "；不签不放")
            return 2
        ids = [str(s["id"]) for s in steps]
        for part in [p.strip() for p in args.steps.split(",") if p.strip()]:
            if "-" in part:
                a, b = [x.strip() for x in part.split("-", 1)]
                if a not in ids or b not in ids:
                    print(f"返工范围端点不在清单里：{a} 或 {b}")
                    return 1
                i, j = ids.index(a), ids.index(b)
                rework_range.extend(ids[min(i, j):max(i, j) + 1])
            else:
                if part not in ids:
                    print(f"返工步不在清单里：{part}")
                    return 1
                rework_range.append(part)
        rework_range = list(dict.fromkeys(rework_range))

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    budget, why = read_budget(task_root)
    if not budget:
        print(f"不开工：{why}")
        return 1
    if mv == "4.0":
        from 提示词模型 import check_seven
        missing7 = check_seven(task_root)
        if missing7:
            print("七件缺 " + "、".join(missing7) + "；七件缺一件不开工；"
                  "先按 00 号 4.7 补入口文件")
            return 1
    sid = session_id()
    if red_cards_open(task_root):
        print("有未闭合红牌；不开工")
        return 2
    if profile.get("source_lock"):
        probs = source_problems(task_root)
        if probs:
            print("依据锁未过：\n" + "\n".join(probs))
            return 1
    state_file = task_root / "批次状态.json"
    old_state = read_json_file(state_file)
    taken: list[str] = []
    if old_state.get("active") and owner_session(old_state) != sid:
        taken.append(
            f"任务根已有活动批次｜会话 {owner_session(old_state) or '无主'}｜"
            f"批次 {old_state.get('batch', '')}｜步 {old_state.get('current_step', '')}")
    for osp, ost in active_states(task_root):
        oroot = Path(str(ost.get("task_root", ""))).resolve()
        if not str(oroot) or oroot == task_root:
            continue
        if is_under(task_root, oroot) or is_under(oroot, task_root):
            taken.append(f"任务根与另一会话的活动批次嵌套：{oroot}")
    outs = concrete_outputs(args.output, task_root)
    base_versions: dict[str, str] = {}
    for doc in outs:
        pdoc = Path(doc)
        base = last_registered(task_root, pdoc)
        base_versions[doc] = base
        if base and pdoc.is_file() and sha8(pdoc) != base:
            print(f"基线不符：{pdoc} 现行 {sha8(pdoc)}，登记 {base}；"
                  "先处理外部改动，再开工")
            return 1
        rec = document_conflict(doc, sid, task_root)
        if rec:
            taken.append(f"文档 {doc} 已由会话 {rec.get('session_id') or '无主'}"
                         f"（批次 {rec.get('batch', '')}）占用")
    if taken:
        if not args.takeover:
            print("任务根或文档已被占用：")
            for x in taken:
                print("  - " + x)
            print("要接管，加 --takeover --confirmer <名> --reason <由>；"
                  "先跑 批次管理 查看。")
            return 2
        problem = _signer_problem(args)
        if problem:
            print("接管须 --confirmer 与 --reason；" + problem)
            return 2
        Ledger(task_root / "开关台账.jsonl").append({
            "event": "takeover", "batch": args.batch, "session": sid,
            "conflicts": taken, "confirmer": args.confirmer.strip(),
            "reason": args.reason.strip(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    progress = read_progress(task_root)
    first = first_unpassed(steps, progress)
    if args.step:
        step = next((s for s in steps if str(s["id"]) == str(args.step)), None)
        if not step:
            print(f"步骤执行清单里没有步 {args.step}")
            return 1
        if first and str(step["id"]) != str(first["id"]):
            problem = _signer_problem(args)
            if problem:
                print(f"步 {step['id']} 不是第一个未过的步 {first['id']}；"
                      f"跳步须 --confirmer 与 --reason；{problem}")
                return 2
            Ledger(task_root / "开关台账.jsonl").append({
                "event": "skip", "batch": args.batch, "from": str(first["id"]),
                "to": str(step["id"]), "confirmer": args.confirmer.strip(),
                "reason": args.reason.strip(),
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    else:
        step = first or steps[0]

    if rework_range and not args.step:
        step = next(s for s in steps if str(s["id"]) == rework_range[0])

    stale = stale_steps(manifest, guide)
    if stale:
        print("以下步的必读依据或条款锚已变，待重确认："
              + "、".join(f"{k}（{v}）" for k, v in sorted(stale.items())))
        if str(step["id"]) in stale:
            print(f"当前步 {step['id']} 的必读依据或条款锚已变；"
                  "重跑 清单接入 解析 与 清单接入 合成，确认人重签本步后再开工")
            return 1
    if rework_range:
        Ledger(task_root / "开关台账.jsonl").append({
            "event": "rework_range", "batch": args.batch,
            "steps": rework_range, "confirmer": args.confirmer.strip(),
            "reason": args.reason.strip(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    primary_action = (args.primary_action or step.get("primary_action")
                      or args.action or step.get("action", ""))
    inputs = args.input or step.get("inputs", [])
    readings = step.get("required_reading") or []
    if not inputs and not readings and not args.force:
        print(f"步 {step['id']} 没有输入行段与必读依据；补 --input、--force 或重跑 清单接入 解析")
        return 1

    if profile.get("monitor_required") and "monitor" not in step:
        print(f"步 {step['id']} 的清单缺 monitor 栏；档型要求监控，拒开工")
        return 2
    step_dir = task_root / (args.work_dir or step.get("work_dir") or str(step["id"]))
    step_monitor = str(step.get("monitor", "开")).strip() or "开"

    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    inputs_text = "\n".join(f"- `{x}`" for x in inputs) or "- （未填）"
    card = step_dir / "路由卡.md"
    model_version = str((manifest or {}).get("model_version") or "2.0") if isinstance(manifest, dict) else "2.0"
    step_views_info = 规则集视图.step_views(str(step["id"])) if model_version in ("3.0", "4.0") else []
    if model_version in ("3.0", "4.0"):
        card_text = card_text_v3(
            step, f"{args.batch}-{step['id']}", nonce, now, read_grade(task_root),
            args.batch, args.work_dir or step.get("work_dir") or step["id"],
            args.agent or "主笔", args.output, "", step["id"], profile=profile,
            views=step_views_info,
            policy_version=(模型30.POLICY_VERSION if model_version in ("3.0", "4.0") else ""))
    else:
        lb_text = "正文、引文定位与缺口登记"
        card_text = f"""# 路由卡 {step['id']}

| 栏目 | 内容 |
|---|---|
| 步号 | {step['id']} |
| 名称 | {step.get('name', '')} |
| 动作 | {args.action or step.get('action', '')} |
| 本步主动作 | {primary_action} |
| 输入 | {inputs[0] if inputs else '（未填）'} |
| 产出 | {args.output} |
| 承重件 | {lb_text} |
| 判断类别 | {args.judgment_class or '判断件'} |
| 判据 | {step.get('criteria', {}).get('clause') or step.get('criteria', {}).get('quote', '')} |
| 判据行 | {guide.name} 第 {step.get('criteria', {}).get('line', '')} 行 |
| 停点与授权 | {step.get('stop') or '无'} |
| 禁止读项 | {step.get('forbidden') or '全库、别步产出、别路回执'} |
| 批次 | {args.batch} |
| 监控 | {step_monitor} |
| 拆分 | {step.get('split', '按特征')} |
| 工作目录 | {args.work_dir or step.get('work_dir') or step['id']} |
| 闸门 | {len(step.get('gate') or [])} 条 |
| 代理 | {args.agent} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布代理 正本；本步五查不过，不发下一阶段卡。

输入清单：

{inputs_text}
"""
    work_item_id = f"{args.batch}-{step['id']}"

    segment_required = bool(profile.get("segment_auth_required"))
    segment = None
    grade = read_grade(task_root)
    if not grade:
        print("入口页缺质量等级；不开工")
        return 1
    if grade in ("草稿", "AI 审过稿"):
        print(f"入口页等级为{grade}：草稿与 AI 审过稿是最终保证级别，不作开工等级；"
              "开工等级取一般、合格、良好、优秀、优加")
        return 1
    if grade not in GRADE_STOP_LEVELS:
        print(f"入口页等级写法不合：{grade}；开工等级取一般、合格、良好、优秀、优加；不开工")
        return 1
    if grade in ("优秀", "优加") and not _grade_basis_recorded(task_root):
        print(f"等级{grade}须确认人先登记 等级与依据 实名确认；"
              "运行 批次管理 确认 --kind grade_basis --artifact <入口文件> --answer <原话> 再开工")
        return 1
    stop_list_path = ""
    stop_set: list[str] = []
    stop_data = read_stop_list(task_root)
    if stop_data["errors"]:
        print("停点清单不可用：" + "；".join(stop_data["errors"]))
        return 1
    mapped = map_stop_rows(manifest, stop_data["rows"])
    stop_set = grade_stop_set(manifest, grade)
    listed = {
        str(r.get("step_id") or "") for r in mapped
        if r.get("step_id") and "停" in str(r.get("停点判定") or "")
        and str(r.get("类型") or "") not in ("开工确认", "例外")
    }
    missing = [x for x in stop_set if x not in listed]
    if missing:
        print(f"停点清单缺{grade}级停点步：" + "、".join(missing))
        return 1
    end = None
    if segment_required:
        cproblem = _confirmer_problem(args.confirmer.strip())
        if cproblem:
            print("段授权须实名确认人；" + cproblem)
            return 1
        gaps = stop_list_gaps(manifest, mapped, grade)
        if gaps:
            print("停点清单与清单对不上：" + "；".join(gaps))
            return 1
        end = segment_end(manifest, str(step["id"]), grade)
        if not end:
            print("清单没有可用的段终点")
            return 1

    claim_state = {"batch": args.batch, "task_root": str(task_root),
                   "owner": {"session_id": sid}}
    for doc in outs:
        ok, why = claim_document(doc, claim_state, task_root, force=args.takeover)
        if not ok:
            release_documents(task_root, task_root)
            print(why)
            return 2

    step_dir.mkdir(parents=True, exist_ok=True)
    (task_root / "临时").mkdir(exist_ok=True)
    card.write_text(card_text, encoding="utf-8")
    monitor_file = step_dir / "停点动作清单.md"
    if not monitor_file.is_file():
        monitor_file.write_text(
            f"""# 步骤 {step['id']} 停点动作清单

| 执行类别 | 动作名称 | 办理状态 | 证据位置 |
|---|---|---|---|
| 机械 | 本步停点确认 | 不适用 | 路由卡「停点与授权」栏 |
| 机械 | 本步产出 | 待办 | {step_dir.name}/ |
| 留痕 | 执行记录与展示 | 待办 | {step_dir.name}/ |

本清单由 批次管理 开工 建步时生成骨架；主笔按本步实际补动作、状态与证据位置。
""",
            encoding="utf-8",
        )
    new_work_item(task_root, work_item_id, args.output, args.mode, args.batch, sid)
    stop_list_path = str(write_stop_list(
        task_root, mapped, stop_data["source"], stop_data["source_fp"], grade))
    if segment_required:
        segment = issue_segment(
            task_root, work_item_id, args.confirmer.strip(), str(step["id"]),
            str(end["step_id"]), str(end.get("id") or ""),
            str(end.get("type") or ""), prev_stop_id="开工",
            prev_sign_nonce=args.open_nonce.strip(), basis="开工确认",
        )
        if not segment:
            release_documents(task_root, task_root)
            print("段授权写入失败：工作项不在")
            return 1
        stop_event(task_root, "segment_issue",
                   work_item=work_item_id, session=sid, turn=0,
                   segment=segment["id"], start_step=segment["start_step"],
                   end_step=segment["end_step"], cursor=str(step["id"]),
                   stop_judge="停" if end.get("type") != "末步" else "不停",
                   exception="无", reason="开工签发首段", release="放行",
                   next_action=f"推步骤卡 {step['id']}",
                   evidence=stop_data["source_fp"])

    owner = {"session_id": sid, "pid": os.getpid(), "started_at": now}
    state = {
        "active": True,
        "owner": owner,
        "batch": args.batch,
        "work_item": work_item_id,
        "focus": work_item_id,
        "mode": args.mode,
        "profile": profile_path_rel,
        "guide": str(guide),
        "type_binding": manifest.get("type_binding") if has_type_binding else None,
        "fingerprints": {
            "guide_fp": str((manifest.get("guide") or {}).get("fp") or ""),
            "manual_fp": str((manifest.get("type_binding") or {}).get("manual_fp") or ""),
            "binding_fp": str((manifest.get("type_binding") or {}).get("binding_fp") or ""),
            "profile_fp": str((manifest.get("effective_profile") or {}).get("fp") or "") if has_type_binding else "",
            "manifest_fp": sha8(manifest_path),
        },
        "budget": budget,
        "judgment_class": args.judgment_class.strip() or "判断件",
        "judgment_class_step": str(step["id"]),
        "manifest": str(manifest_path),
        "task_root": str(task_root),
        "current_step": str(step["id"]),
        "draft_step": str(profile.get("draft_step") or step.get("draft_step") or "4.4"),
        "monitor": step_monitor,
        "monitor_mode": "strict" if step_monitor == "开" else "",
        "monitor_required": bool(profile.get("monitor_required")),
        "laziness_types": list(profile.get("laziness_types") or []),
        "poison_kind": str(profile.get("poison_kind") or ""),
        "poison_count": int(profile.get("poison_count") or 0),
        "review_role": str(profile.get("review_role") or ""),
        "allowed_agent_ids": list(profile.get("allowed_agent_ids") or []),
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or step["id"]),
        "split": step.get("split", "按特征"),
        "split_sheet": "",
        "routes": [],
        "rework_range": rework_range,
        "manifest_kind": manifest.get("kind", ""),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "segment": segment,
        "segment_required": segment_required,
        "write_precheck": bool(profile.get("write_precheck")),
        "read_before_write": bool(profile.get("read_before_write")),
        "source_lock": bool(profile.get("source_lock")),
        "grade": grade,
        "light_mode": grade == "一般",
        "stop_set": stop_set,
        "stop_list": stop_list_path,
        "turn_seq": 0,
        "early_stop_streak": 0,
        "early_stop_cursor": "",
        "allowed_outputs": [args.output],
        "base_versions": base_versions,
        "target_files": list(profile.get("target_files") or step.get("target_files") or []),
        "stop_attempts": 0,
        "model_version": mv,
        "quality_policy_version": (模型30.POLICY_VERSION if mv in ("3.0", "4.0") else ""),
        "rule_views": mv in ("3.0", "4.0"),
        "step_views": step_views_info if mv in ("3.0", "4.0") else [],
        "phase": "待读依据" if mv in ("3.0", "4.0") else "",
        "final_review_phase": ("未开始" if mv in ("3.0", "4.0") else ""),
        "final_review_round": 0,
        "final_review_plan": {},
        "review_round": 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [],
        "read_requirements": [],
        "exec_hash": execution_discipline_hash(mv),
        "semantic_review_required": bool(args.semantic_review or step.get("semantic_items")),
        "reader_receipt_required": bool(step.get("reader_receipt_required")),
        "reader_test": bool(profile.get("reader_test") or step.get("reader_test")),
        "agent_events": bool(profile.get("agent_events") or step.get("agent_events")),
        "reader_min_routes": int(profile.get("reader_min_routes") or step.get("reader_min_routes") or 2),
        "reader_source": str(profile.get("reader_source") or step.get("reader_source") or ""),
        "reader_backfill_step": str(profile.get("reader_backfill_step") or step.get("reader_backfill_step") or ""),
        "reader_form_artifact": str(profile.get("reader_form_artifact") or step.get("reader_form_artifact") or ""),
        "evidence_required": bool(profile.get("evidence_required") or step.get("evidence_required")),
        "independent_review_required": bool(profile.get("independent_review_required") or step.get("independent_review_required")),
        "pilot": bool(profile.get("pilot")),
        "passed": False,
        "issued_at": now,
    }
    marker = {
        "guide": str(guide),
        "profile": state["profile"],
        "type_binding": state.get("type_binding"),
        "fingerprints": state.get("fingerprints"),
        "task_root": str(task_root),
        "step_dir": str(step_dir),
        "monitor_mode": "strict" if step_monitor == "开" else "",
        "confirmer": args.confirmer,
        "started_at": now,
        "owner": owner,
    }
    atomic_write_text(task_root / "指南执行.json",
                      json.dumps(marker, ensure_ascii=False, indent=2))
    atomic_write_text(state_file,
                      json.dumps(state, ensure_ascii=False, indent=2))
    set_progress(task_root, str(step["id"]), "current",
                 batch=args.batch, step_dir=str(step_dir))

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "profile": state["profile"],
        "step": str(step["id"]),
        "nonce": nonce,
        "guide_fp": manifest["guide"]["fp"],
        "ts": now,
    })

    print(f"已开工：{args.batch}；工作项 {work_item_id}（{args.mode}）")
    print(f"预算与范围 {budget}")
    print(f"首步 {step['id']} {step.get('name', '')}")
    print(f"路由卡 {card}")
    print(f"nonce {nonce}")
    return 0


def find_step_dir(root: Path, step: str, profile: dict | None = None):
    glob = ((profile or {}).get("steps") or {}).get("discover", "*-产出.md")
    for p in root.rglob("*"):
        if (p.is_dir() and p.name == step
                and (artifact(p, 1) or any(p.glob(glob)) or (p / "路由卡.md").is_file())):
            return p
    return None


def fill_from_step(args, step: dict) -> None:
    args.step = str(step.get("id") or "")
    args.name = str(step.get("name") or "")
    args.action = str(step.get("action") or "")
    args.output = str((step.get("outputs") or [""])[0])
    args.criteria = str((step.get("criteria") or {}).get("clause")
                        or (step.get("criteria") or {}).get("quote") or "")
    if not args.input:
        args.input = list(step.get("inputs") or [])


def card_header(args, step: dict, focus: str, nonce: str, now: str,
                segment: dict, stop: dict, grade: str,
                task_root: Path, model_version: str = "",
                profile: dict | None = None,
                policy_version: str = "") -> str:
    if str(model_version or "") in ("3.0", "4.0"):
        return card_text_v3(
            step, focus, nonce, now, grade, args.batch,
            args.work_dir or step.get("work_dir") or args.step,
            args.agent or "主笔", args.output,
            getattr(args, "criteria", ""), args.step, profile=profile,
            views=规则集视图.step_views(str(args.step)),
            policy_version=policy_version)
    return legacy20.legacy_card_header(
        args, step, focus, nonce, now, segment, stop, grade, task_root,
        model_version, required_rules, required_review_rules, example_for,
        publish_stages)


def _main_发卡() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--work-item", default="",
                    help="按工作项发卡；当前步由冻结清单与步骤进度推导")
    ap.add_argument("--step", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--action", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--output", default="")
    ap.add_argument("--criteria", default="")
    ap.add_argument("--prev", default="")
    ap.add_argument("--judgment-class", default="",
                    choices=["", "机械件", "判断件", "决策件"],
                    help="本步产出按 3.7 判类；不填则取清单或未标")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--agent", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--work-dir", default="")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        task_root = find_task_root(task_root)
    if red_cards_open(task_root):
        print("有未闭合红牌；不发卡")
        return 2

    progress = read_progress(task_root)
    state_path = task_root / "批次状态.json"
    old_state = read_json_file(state_path)
    sid = session_id()
    old_owner = owner_session(old_state)
    if old_state.get("active") and old_owner and old_owner != sid:
        print(f"批次由另一会话持有：{old_owner}｜批次 {old_state.get('batch', '')}｜"
              f"步 {old_state.get('current_step', '')}；本会话不发卡。")
        return 2
    if old_state.get("source_lock"):
        probs = source_problems(task_root)
        if probs:
            print("依据锁未过：\n" + "\n".join(probs))
            return 2

    # 模型 4.0 停点未签：不发下一张阶段卡；待处置时核本轮处置后重发停点卡（07 号 3.2）。
    stop_state = str(old_state.get("stop_state") or "")
    if (str(old_state.get("model_version") or "") == "4.0"
            and str(old_state.get("card_kind") or "") == "停点卡"
            and old_state.get("stop_waiting") and stop_state):
        if stop_state == "待处置":
            return reissue_stop_card(task_root, state_path, old_state, args.batch, sid)
        if stop_state in ("待答复", "待签"):
            cur = str(old_state.get("current_step") or "")
            rnd = int(old_state.get("stop_round") or 1)
            # 议单后补或已落盘时，刷新停点卡上的议单指针、议项数与议单指纹；nonce 与轮次不变。
            try:
                sd = Path(str(old_state.get("step_dir") or (task_root / cur)))
                ap = 停点议单.agenda_path(sd)
                if ap.is_file() and (sd / "停点卡.md").is_file():
                    agenda = 停点议单.parse_agenda(ap)
                    if agenda.get("items") is not None and agenda.get("fp"):
                        nonce_now = str(old_state.get("stop_card_nonce") or "")
                        now2 = str(old_state.get("issued_at") or datetime.now().strftime("%Y-%m-%d %H:%M"))
                        disp = ""
                        rr = int(old_state.get("stop_reply_round") or 0)
                        if rr:
                            try:
                                disp = 停点议单.disposition_summary(agenda, rr)
                            except Exception:
                                disp = ""
                        (sd / "停点卡.md").write_text(停点议单.render_stop_card(
                            task_root=str(task_root), step_dir=str(sd), step_id=cur,
                            sid=f"S-{cur}", typ=str(old_state.get("stop_type") or "中间停点"),
                            grade=str(old_state.get("grade") or ""), nonce=nonce_now, now=now2,
                            round_no=rnd, state_label=stop_state, agenda=agenda,
                            disposition_text=disp), encoding="utf-8")
                        st_ref = {**old_state, "stop_agenda_fp": str(agenda.get("fp") or "")}
                        _write_json(state_path, st_ref)
            except Exception:
                pass
            tail = "答复或签字" if stop_state == "待答复" else "签字"
            print(f"停点 S-{cur} 第 {rnd} 轮（{stop_state}）：停点卡已发，等确认人{tail}；"
                  f"未签不发下一卡。")
            return 0

    if args.step and not args.work_item:
        msg = ("发卡只认工作项号：当前步由冻结清单与步骤进度推导，不由调用者传。"
               "--step 是弃用写法，改用 --work-item <工作项号>。")
        if args.mode == "strict":
            print(msg)
            return 2
        print("WARN " + msg + "（legacy 档放行，窗口结束后删）")

    manifest_path = Path(args.manifest) if args.manifest else Path(str(old_state.get("manifest") or ""))
    if manifest_path and not manifest_path.is_absolute():
        manifest_path = task_root / manifest_path
    manifest = {}
    steps: list[dict] = []
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
            steps = [s for s in manifest.get("steps", [])
                     if s.get("id") not in ("Start", "End")]
        except Exception:
            print("冻结清单读不了")
            return 2
    elif args.work_item:
        print("按工作项发卡但找不到冻结清单")
        return 2

    segment_required = bool(old_state.get("segment_required"))
    segment = old_state.get("segment") or {}
    if not segment and segment_required:
        segment, _ = get_segment(task_root, str(old_state.get("work_item") or ""))

    cursor = None
    if steps:
        cursor = first_unpassed(steps, progress)
        if cursor:
            fill_from_step(args, cursor)
        elif not segment_required:
            print("全部步已过；走收口")
            return 0

    if not steps:
        if not (args.step and args.name and args.action and args.output and args.criteria):
            print("发卡须给 --work-item，或给齐 --step、--name、--action、--output、--criteria")
            return 2
        cursor = {"id": args.step, "name": args.name, "action": args.action,
                  "outputs": [args.output], "inputs": args.input, "stop": "无"}

    cur_i = step_index(manifest, args.step) if steps else 0
    if cursor is None and steps:
        cur_i = len(steps)

    if segment_required:
        if not segment:
            print("不发卡：段授权未签发；先跑 批次管理 开工")
            return 2
        problem = segment_problem(segment, manifest, str(segment.get("end_step") or ""))
        if problem:
            print(f"不发卡：{problem}")
            return 2
        start_i = step_index(manifest, segment.get("start_step"))
        end_i = step_index(manifest, segment.get("end_step"))
        end_step = step_by_id(manifest, segment.get("end_step")) or {}
        end_stop = stop_info(end_step)
        signed = segment_signature(task_root, segment,
                                   str(segment.get("end_stop_id") or ""))
        if cur_i < start_i:
            print(f"不发卡：游标 {args.step or '末步后'} 在段起点之前")
            return 2
        if cur_i > end_i:
            if not signed:
                if cur_i == end_i + 1:
                    return issue_stop_card(task_root, state_path, old_state, segment,
                                           end_step, end_stop, args.batch, sid)
                stop_event(task_root, "overrun", work_item=old_state.get("work_item", ""),
                           session=sid, turn=0, segment=segment.get("id", ""),
                           start_step=segment.get("start_step", ""),
                           end_step=segment.get("end_step", ""), cursor=args.step,
                           stop_judge="越段", exception="无",
                           reason=f"停点 {segment.get('end_stop_id', '')} 未签就请求下一卡",
                           release="阻断", next_action="停批",
                           evidence=segment.get("nonce", ""))
                open_red_card(task_root, f"overseg-{segment.get('id', '')}",
                              "越段",
                              f"停点 {segment.get('end_stop_id', '')} 未签就请求下一卡",
                              evidence=segment.get("nonce", ""))
                print("越段发卡：停点未签就请求下一卡；已开牌，停批。")
                return 2
            if cursor is None:
                print("全部步已过；走收口")
                return 0
            set_segment_status(task_root, str(old_state.get("work_item") or ""),
                               "用完", "停点已签")
            grade = str(old_state.get("grade") or "")
            nxt = segment_end(manifest, args.step, grade)
            if not nxt:
                print("清单没有可用的段终点")
                return 1
            segment = issue_segment(
                task_root, str(old_state.get("work_item") or ""),
                str(signed.get("confirmer") or old_state.get("confirmer") or ""),
                args.step, str(nxt["step_id"]), str(nxt.get("id") or ""),
                str(nxt.get("type") or ""), prev_stop_id=str(segment.get("end_stop_id") or ""),
                prev_sign_nonce=str(segment.get("nonce") or ""),
                basis=f"停点 {segment.get('end_stop_id', '')} 签署",
            ) or {}
            stop_event(task_root, "segment_issue",
                       work_item=old_state.get("work_item", ""), session=sid, turn=0,
                       segment=segment.get("id", ""),
                       start_step=segment.get("start_step", ""),
                       end_step=segment.get("end_step", ""), cursor=args.step,
                       stop_judge="停" if nxt.get("type") != "末步" else "不停",
                       exception="无", reason="停点签署后签发下一段",
                       release="放行", next_action=f"推步骤卡 {args.step}",
                       evidence=signed.get("nonce", ""))

    prev_id = args.prev
    if not prev_id and steps:
        ids = [str(s.get("id")) for s in steps]
        if str(args.step) in ids:
            i = ids.index(str(args.step))
            prev_id = ids[i - 1] if i > 0 else ""
    if prev_id:
        rec = (progress.get("steps") or {}).get(str(prev_id)) or {}
        if rec.get("status") != "passed":
            print(f"上一步 {prev_id} 未 passed，不发卡。")
            return 1
        stop_set = stop_set_from_state(old_state, manifest)
        if prev_id in stop_set and not stop_confirm_recorded(task_root, prev_id):
            print(f"上一步 {prev_id} 是停点，未实名确认；不发下一卡。先由确认人走 批次管理 确认。")
            return 1

    prof = load_profile(old_state.get("profile") or args.profile)

    if prev_id:
        prev_dir = find_step_dir(task_root, prev_id, prof)
        if not prev_dir:
            print(f"找不到上一步目录：{prev_id}")
            return 2
        cmd = [
            sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"),
            "总跑", str(prev_dir),
            "--mode", args.mode, "--role", "writer",
            "--batch", args.batch, "--agent", args.agent or "主笔",
            "--profile", str(old_state.get("profile") or args.profile),
        ]
        r = run_process(cmd, timeout=120)
        if r.returncode != 0:
            print(f"上一步 {prev_id} 五查未过，不发卡。")
            tail = [x for x in (r.stdout or "").splitlines() if "FAIL" in x]
            for line in tail[:12]:
                print("  " + line.strip())
            return 1

    if any(x in args.action for x in ("并", "以及", "、", "同时")):
        print(f"动作不是单一动作：{args.action}")
        return 1

    focus = read_state(task_root).get("focus") or "—"

    nonce = uuid.uuid4().hex[:8]
    step_dir = task_root / (args.work_dir or (cursor or {}).get("work_dir") or args.step)
    card = step_dir / "路由卡.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    step = step_by_id(manifest, args.step) or cursor or {}
    card_text = card_header(args, step, focus, nonce, now, segment,
                            stop_info(step), str(old_state.get("grade") or ""),
                            task_root, str(old_state.get("model_version") or ""),
                            profile=prof,
                            policy_version=str(old_state.get("quality_policy_version") or ""))

    outs = concrete_outputs(args.output, task_root)
    for doc in outs:
        rec = document_conflict(doc, sid, task_root)
        if rec:
            print(f"文档 {doc} 已由会话 {rec.get('session_id') or '无主'}"
                  f"（批次 {rec.get('batch', '')}）占用；本会话不发卡。")
            return 2

    monitor = str(step.get("monitor", old_state.get("monitor", "开"))).strip() or "开"
    same_step = str(old_state.get("judgment_class_step") or "") == str(args.step)
    judgment_class = (args.judgment_class
                      or (old_state.get("judgment_class") if same_step else "")
                      or step.get("judgment_class") or "判断件")
    state = {
        **old_state,
        "active": True,
        "owner": old_state.get("owner") or {
            "session_id": sid, "pid": os.getpid(), "started_at": now,
        },
        "batch": args.batch,
        "profile": old_state.get("profile") or args.profile,
        "task_root": str(task_root),
        "manifest": str(manifest_path) if manifest_path.is_file() else old_state.get("manifest", ""),
        "current_step": args.step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or args.step),
        "split": step.get("split", old_state.get("split", "按特征")),
        "judgment_class": judgment_class,
        "judgment_class_step": str(args.step),
        "split_sheet": "",
        "routes": [],
        "monitor": monitor,
        "monitor_mode": "strict" if monitor == "开" else "",
        "manifest_kind": manifest.get("kind", old_state.get("manifest_kind", "")),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "allowed_outputs": [args.output],
        "segment": segment,
        "write_precheck": bool(old_state.get("write_precheck")),
        "source_lock": bool(old_state.get("source_lock")),
        "card_kind": "步骤卡",
        "model_version": old_state.get("model_version") or "2.0",
        "rule_views": bool(old_state.get("rule_views")) or str(old_state.get("model_version") or "") in ("3.0", "4.0"),
        "step_views": (规则集视图.step_views(str(args.step))
                       if str(old_state.get("model_version") or "") in ("3.0", "4.0") else []),
        "phase": ("待读依据" if str(old_state.get("model_version") or "") in ("3.0", "4.0")
                  else old_state.get("phase", "")),
        "review_round": 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [],
        "read_requirements": [],
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    for doc in outs:
        ok, why = claim_document(doc, state, task_root)
        if not ok:
            print(why)
            return 2

    step_dir.mkdir(parents=True, exist_ok=True)
    card.write_text(card_text, encoding="utf-8")
    atomic_write_text(state_path,
                      json.dumps(state, ensure_ascii=False, indent=2))
    set_progress(task_root, args.step, "current",
                 batch=args.batch, step_dir=str(step_dir))

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "step": args.step,
        "nonce": nonce,
        "prev": args.prev,
        "card_kind": "步骤卡",
        "ts": now,
    })
    if segment_required:
        stop_event(task_root, "step_card", work_item=old_state.get("work_item", ""),
                   session=sid, turn=0, segment=segment.get("id", ""),
                   start_step=segment.get("start_step", ""),
                   end_step=segment.get("end_step", ""), cursor=args.step,
                   stop_judge="不停", exception="无", reason="段内发步骤卡",
                   release="放行", next_action=f"写 {args.step}", evidence=nonce)

    print(f"已发卡 {card}")
    print(f"nonce {nonce}")
    print(f"产出白名单 {args.output}")
    if segment_required:
        print(f"段授权 {segment.get('id', '')}｜{segment.get('start_step', '')} 至 "
              f"{segment.get('end_step', '')}")
    return 0




def issue_stop_card(task_root: Path, state_path: Path, old_state: dict,
                    segment: dict, end_step: dict, stop: dict,
                    batch: str, sid: str) -> int:
    """段终点，停点未签：发停点卡，不推进。"""
    step_id = str(segment.get("end_step") or end_step.get("id") or "")
    step_dir = task_root / (end_step.get("work_dir") or step_id)
    step_dir.mkdir(parents=True, exist_ok=True)
    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    card = step_dir / "停点卡.md"
    card.write_text(f"""# 停点卡 {stop.get('id', '') or step_id}

| 栏目 | 内容 |
|---|---|
| 停点号 | {stop.get('id', '') or '—'} |
| 位置 | 步 {step_id} {end_step.get('name', '')} |
| 类型 | {stop.get('type', '')} |
| 段授权 | {segment.get('id', '')}｜{segment.get('start_step', '')} 至 {segment.get('end_step', '')} |
| 停点判定 | 停 |
| 触发条件 | 本步已过，段到终点 |
| 确认角色 | {stop.get('confirm_role', '确认人')} |
| 展示内容 | 本段已完成步、产出与证据；结果件指纹 |
| 记录落点 | 停点台账、确认事件 |
| 授权事件 | {stop.get('auth', '关口')} |
| nonce | {nonce} |
| 发卡时间 | {now} |

本卡只展示，不推进。确认人答后，用 02-批次管理.py 确认 登记，再由发卡签下一段。

```bash
python 00-文档编制工具/05-执行纪律/01-工作脚本/01-命令入口/02-批次管理.py 确认 \\
  --task-root {task_root} --step-dir {step_dir} --confirmer <姓名> \\
  --kind {"acceptance" if stop.get('type') == "最终验收" else "gate"} \\
  --stop-id {stop.get('id', '')} --nonce {nonce} \\
  --artifact <结果件> --answer <原话>
```
""", encoding="utf-8")
    state = {
        **old_state,
        "active": True,
        "batch": batch,
        "current_step": step_id,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(end_step.get("work_dir") or step_id),
        "allowed_outputs": old_state.get("allowed_outputs") or [],
        "segment": segment,
        "card_kind": "停点卡",
        "stop_card_nonce": nonce,
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    atomic_write_text(state_path,
                      json.dumps(state, ensure_ascii=False, indent=2))
    stop_event(task_root, "stop_card", work_item=old_state.get("work_item", ""),
               session=sid, turn=0, segment=segment.get("id", ""),
               start_step=segment.get("start_step", ""),
               end_step=segment.get("end_step", ""), cursor=step_id,
               stop_judge="停点未签", exception="无", reason="段到终点，等确认人签",
               release="放行", next_action=f"推停点卡 {stop.get('id', '')}",
               evidence=nonce)
    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card", "role": "system", "batch": batch, "step": step_id,
        "nonce": nonce, "card_kind": "停点卡", "ts": now,
    })
    print(f"已发停点卡 {card}")
    print(f"停点 {stop.get('id', '')}｜nonce {nonce}｜等确认人签")
    return 0


def open_subagents(task_root: Path) -> list[str]:
    p = task_root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    if not p.is_file():
        return []
    started, done = {}, set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        route = str(rec.get("route") or "")
        if rec.get("event") in ("start", "起"):
            started[route] = rec
        elif rec.get("event") in ("done", "收"):
            done.add(route)
    return sorted(r for r in started if r not in done)


def 查看(args) -> int:
    root = Path(args.root).resolve() if args.root else ROOT
    actives = active_states(root)
    purge_claims(root)
    docs = read_claims(root).get("documents") or {}
    print("| 任务根 | 批次 | 当前步 | 会话 |")
    print("|---|---|---|---|")
    for _, st in actives:
        print(f"| {st.get('task_root', '')} | {st.get('batch', '')} | "
              f"{st.get('current_step', '')} | {owner_session(st) or '无主'} |")
    if not actives:
        print("| （无活动批次） | | | |")
    print("")
    print("| 文档 | 批次 | 会话 | 任务根 |")
    print("|---|---|---|---|")
    for doc, rec in sorted(docs.items()):
        print(f"| {doc} | {rec.get('batch', '')} | "
              f"{rec.get('session_id') or '无主'} | {rec.get('task_root', '')} |")
    if not docs:
        print("| （无文档占用） | | | |")
    return 0


def 释放(args) -> int:
    root = Path(args.task_root).resolve()
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("释放须 --confirmer 与 --reason；" + problem)
        return 2
    if not st.get("active"):
        marker = root / "指南执行.json"
        if marker.is_file():
            marker.unlink()
        removed = release_documents(root, root)
        print(f"批次已不活动；清文档占用 {removed} 条")
        return 0
    st["active"] = False
    st["released"] = {
        "by": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "session": session_id(),
    }
    ws = read_state(root)
    for rec in (ws.get("work_items") or {}).values():
        if rec.get("status") in ("active", "paused", "created"):
            rec["status"] = "released"
            rec["focus"] = False
    ws["focus"] = ""
    write_state(root, ws)
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    marker = root / "指南执行.json"
    if marker.is_file():
        marker.unlink()
    removed = release_documents(root, root)
    Ledger(root / "开关台账.jsonl").append({
        "event": "release",
        "batch": st.get("batch", ""),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "session": session_id(),
        "documents_removed": removed,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已释放 {root}；清文档占用 {removed} 条")
    return 0


def 聚焦(args) -> int:
    if not set_focus(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "focus", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已聚焦 {args.work_item}")
    return 0


def 交接(args) -> int:
    if not args.new_session.strip():
        print("交接须 --new-session、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("交接须 --new-session、--confirmer 与 --reason；" + problem)
        return 2
    pending = open_subagents(Path(args.task_root).resolve())
    if pending and not args.force:
        print("有未收子代理：" + "、".join(pending) + "；收齐再交，或加 --force")
        return 2
    if not handoff(args.task_root, args.work_item, args.new_session.strip(),
                   args.confirmer.strip(), args.reason.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "handoff", "work_item": args.work_item,
        "new_session": args.new_session.strip(),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已交接 {args.work_item} 到 {args.new_session.strip()}")
    return 0


def 例外(args) -> int:
    """登记停点例外：交接或例外；只由确认人发起，记停点台账与开关台账。"""
    root = Path(args.task_root).resolve()
    problem = _signer_problem(args)
    if problem:
        print("例外须 --confirmer 与 --reason；" + problem)
        return 2
    kind = args.type.strip()
    if kind not in ("交接", "例外"):
        print("例外类型只许「交接」或「例外」")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec = {
        "event": "exception",
        "work_item": args.work_item or "",
        "type": kind,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "until": args.until.strip(),
        "status": "放行",
        "ts": now,
    }
    Ledger(root / "停点台账.jsonl").append(rec)
    Ledger(root / "开关台账.jsonl").append({
        "event": "exception",
        "work_item": args.work_item or "",
        "type": kind,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "until": args.until.strip(),
        "ts": now,
    })
    print(f"已登记例外：{kind}｜{args.reason.strip()}")
    return 0


def 重开(args) -> int:
    """把一步退回 current，保留台账，记 reopen；段授权挂起，须重签。"""
    root = Path(args.task_root).resolve()
    problem = _signer_problem(args)
    if problem:
        print("重开须 --confirmer 与 --reason；" + problem)
        return 2
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    step = str(args.step).strip()
    manifest_path = Path(str(st.get("manifest") or ""))
    if not manifest_path.is_file():
        print("找不到冻结清单")
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        print("冻结清单读不了")
        return 2
    steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
    target = next((s for s in steps if str(s.get("id")) == step), None)
    if not target:
        print(f"清单里没有步 {step}")
        return 2
    progress = read_progress(root)
    rec = (progress.get("steps") or {}).get(step) or {}
    from_status = str(rec.get("status") or "pending")
    if from_status not in ("passed", "failed", "current"):
        print(f"步 {step} 状态是 {from_status}；只重开已过、已失败或正在做的步")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sid = session_id()
    step_dir = root / (args.work_dir or target.get("work_dir") or step)
    step_dir.mkdir(parents=True, exist_ok=True)
    output = args.output.strip() or str(step_dir / "01-改动记录.md")
    batch = str(st.get("batch") or "")
    work_item = f"{batch}-{step}"
    new_work_item(root, work_item, output, str(st.get("mode") or "编制型"), batch, sid)
    seg = st.get("segment") or {}
    if seg:
        seg["status"] = "挂起"
        st["segment"] = seg
        Ledger(root / "停点台账.jsonl").append({
            "event": "segment_status", "segment": seg.get("id", ""),
            "status": "挂起", "reason": "重开一步，段授权挂起",
            "ts": now,
        })
    st.update({
        "active": True,
        "owner": {"session_id": sid, "pid": os.getpid(), "started_at": now},
        "work_item": work_item,
        "focus": work_item,
        "current_step": step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or target.get("work_dir") or step),
        "allowed_outputs": [output] + [
            str(process_doc_path(step_dir, f"D-1-{n}", step)) for n in (3, 4, 5, 6)
        ],
        "passed": False,
        "stop_attempts": 0,
        "early_stop_streak": 0,
        "early_stop_cursor": "",
        "issued_at": now,
        "final_review_phase": "未开始",
        "final_review_round": 0,
        "final_review_plan": {},
        "reopened": {"by": args.confirmer.strip(), "reason": args.reason.strip(),
                     "at": now, "from": from_status},
    })
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    set_progress(root, step, "current", batch=batch, step_dir=str(step_dir))
    Ledger(root / "开关台账.jsonl").append({
        "event": "reopen", "step": step, "from": from_status,
        "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
        "session": sid, "ts": now,
    })
    print(f"已重开 {step}（原 {from_status}）；台账保留，段授权挂起")
    return 0


def 偏差(args) -> int:
    """偏差登记：规则、范围、确认人、到期与关闭判据；或按编号关闭。"""
    root = Path(args.task_root).resolve()
    p = root / "偏差登记.jsonl"
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("偏差须实名确认人：" + cproblem)
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if args.close.strip():
        if not args.reason.strip():
            print("关闭偏差须 --reason")
            return 2
        hit = None
        for rec in Ledger(p).load():
            if rec.get("event") == "open" and str(rec.get("id")) == args.close.strip():
                hit = rec
        if not hit:
            print(f"找不到偏差 {args.close.strip()}")
            return 2
        Ledger(p).append({
            "event": "close", "id": args.close.strip(),
            "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
            "ts": now,
        })
        print(f"已关闭偏差 {args.close.strip()}")
        return 0
    if not (args.rule.strip() and args.scope.strip() and args.reason.strip()
            and args.expires.strip() and args.close_when.strip()):
        print("偏差须 --rule、--scope、--reason、--expires 与 --close-when")
        return 2
    try:
        datetime.strptime(args.expires.strip(), "%Y-%m-%d")
    except ValueError:
        print(f"到期日写法不合：{args.expires.strip()}；用 YYYY-MM-DD")
        return 2
    opens = [r for r in Ledger(p).load() if r.get("event") == "open"]
    seq = len(opens) + 1
    dev_id = f"DEV-{datetime.now().strftime('%Y%m%d')}-{seq:02d}"
    Ledger(p).append({
        "event": "open", "id": dev_id, "rule": args.rule.strip(),
        "scope": args.scope.strip(), "reason": args.reason.strip(),
        "confirmer": args.confirmer.strip(),
        "opened": datetime.now().strftime("%Y-%m-%d"),
        "expires": args.expires.strip(), "close_when": args.close_when.strip(),
        "status": "open", "ts": now,
    })
    print(f"已登记偏差 {dev_id}；到期 {args.expires.strip()}")
    return 0


def 覆盖(args) -> int:
    """登记前步产出的覆盖：旧步、路径、确认人与理由。"""
    root = Path(args.task_root).resolve()
    if not (args.old_step.strip() and args.path.strip()):
        print("覆盖须 --old-step、--path、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("覆盖须 --old-step、--path、--confirmer 与 --reason；" + problem)
        return 2
    p = Path(args.path.strip())
    p = p.resolve() if p.is_absolute() else (root / p).resolve()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    Ledger(root / "开关台账.jsonl").append({
        "event": "supersede", "old_step": args.old_step.strip(),
        "path": str(p), "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(), "session": session_id(), "ts": now,
    })
    print(f"已登记覆盖：{args.old_step.strip()} 的 {p}")
    return 0


def 快照(args) -> int:
    """按本步 D-1-2 的产出文档列，存计划时的文件快照与指纹。"""
    root = Path(args.task_root).resolve()
    st = read_json_file(root / "批次状态.json")
    if not st:
        print("任务根没有批次状态")
        return 2
    step = str(args.step or st.get("current_step") or "")
    step_dir = Path(str(st.get("step_dir") or root / step))
    plan = find_process_doc(step_dir, "D-1-2", step)
    raw_items: list[str] = []
    if plan.is_file():
        t = find_table(parse_tables(read_text(plan)), "产出文档")
        if not t:
            print("计划没有产出文档表")
            return 2
        for _, cells in t["rows"]:
            raw = ""
            for i, h in enumerate(t["header"]):
                if "产出文档" in h:
                    raw = cells[i] if i < len(cells) else ""
                    break
            raw_items += [v for v in raw.replace("、", ";").replace("，", ";").split(";")]
    elif str(st.get("model_version") or "") in ("3.0", "4.0"):
        # 模型 3.0 与 4.0 无 D-1-2；按本步路由卡「产出」栏登记的计划产出取件。
        card = step_dir / "路由卡.md"
        if not card.is_file():
            print(f"缺计划且缺路由卡：{card}")
            return 2
        m = re.search(r"^\|\s*产出\s*\|\s*(.+?)\s*\|\s*$", read_text(card), re.M)
        raw_items = [v.strip().strip("`") for v in (m.group(1) if m else "").split("；") if v.strip()]
        if not raw_items:
            print("路由卡没有产出栏")
            return 2
    else:
        print(f"缺计划：{plan}")
        return 2
    snap_dir = root / "计划快照" / step
    snap_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for raw in raw_items:
        for v in raw.replace("、", ";").replace("，", ";").split(";"):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            p = Path(loc["path"]).resolve() if loc else (step_dir / v).resolve()
            rec = {"path": str(p), "fp": ""}
            if p.is_file():
                fp = sha8(p)
                rec["fp"] = fp
                dest = snap_dir / f"{p.name}-{fp}"
                shutil.copy2(p, dest)
                rec["snapshot"] = str(dest)
            files.append(rec)
    (snap_dir / "清单.json").write_text(json.dumps({
        "step": step, "taken_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": files}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已存计划快照：{step}，{len(files)} 件")
    return 0


def 依据(args) -> int:
    """登记依据换版：路径、现行指纹、确认人与理由。"""
    root = Path(args.task_root).resolve()
    if not args.path.strip():
        print("依据换版须 --path、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("依据换版须 --path、--confirmer 与 --reason；" + problem)
        return 2
    p = Path(args.path.strip())
    p = p.resolve() if p.is_absolute() else (ROOT / p).resolve()
    if not p.is_file():
        print(f"依据文件不存在：{p}")
        return 2
    fp = sha8(p)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    Ledger(root / "开关台账.jsonl").append({
        "event": "source_rebind", "path": str(p), "fp": fp,
        "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
        "ts": now,
    })
    print(f"已登记依据换版：{p}｜{fp}")
    return 0


def 收口(args) -> int:
    root = Path(args.task_root).resolve()
    _st = read_json_file(root / "批次状态.json")
    _frp = 模型30.final_review_problem(_st)
    if _frp:
        print("收口前过程末文档质量审核未闭合：" + _frp)
        return 1
    light = bool(_st.get("light_mode"))
    if not light:
        progress = read_progress(root)
        steps = progress.get("steps") or {}
        if not steps:
            print("没有步骤进度；收口前先跑开工与发卡")
            return 1
        pending = [sid for sid, rec in steps.items() if rec.get("status") != "passed"]
        if pending:
            print("收口前仍有未过步：" + "、".join(sorted(pending)))
            return 1
        audit = (Path(__file__).resolve().parents[1] / "01-命令入口" / "02-批次管理.py")
        if audit.is_file():
            cp = run_process([sys.executable, str(audit), "审计", str(root)], timeout=30)
            if cp.returncode != 0:
                print("收口前状态审计未过：\n" + (cp.stdout or cp.stderr or "").strip())
                return 1
        hist = root / "提交历史.jsonl"
        if hist.is_file():
            done = any(
                rec.get("event") == "commit" and rec.get("status") == "done"
                and str(rec.get("work_item")) == str(args.work_item)
                for rec in Ledger(hist).load()
            )
            if not done:
                print("收口前没有本工作项的 done 提交；先提交再收口")
                return 1
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("收口须实名确认人：" + cproblem)
        return 2
    if not complete_item(root, args.work_item, args.confirmer.strip(),
                         args.evidence.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(root / "开关台账.jsonl").append({
        "event": "complete", "work_item": args.work_item,
        "confirmer": args.confirmer.strip(),
        "evidence": args.evidence.strip(),
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已收口 {args.work_item}")
    return 0


def 暂停(args) -> int:
    root = Path(args.task_root).resolve()
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("暂停须实名确认人：" + cproblem)
        return 2
    if not pause_item(root, args.work_item, args.confirmer.strip(),
                      args.reason.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(root / "开关台账.jsonl").append({
        "event": "pause", "work_item": args.work_item,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    if args.out and args.version > 0 and args.machine.strip():
        packer = Path(__file__).resolve().parents[1] / "01-命令入口" / "10-发布代理.py"
        r = run_process(
            [sys.executable, str(packer), "包格式", "打包", "--task-root", str(root),
             "--out", args.out, "--version", str(args.version),
             "--machine", args.machine.strip(), "--work-item", args.work_item],
            timeout=120,
        )
        if r.returncode != 0:
            print((r.stdout or r.stderr or "打包失败").strip())
            return r.returncode
        print((r.stdout or "").strip().splitlines()[0])
    print(f"已暂停 {args.work_item}")
    return 0


def 关闭(args) -> int:
    _st = read_json_file(Path(args.task_root).resolve() / "批次状态.json")
    _frp = 模型30.final_review_problem(_st)
    if _frp:
        print("关闭前过程末文档质量审核未闭合：" + _frp)
        return 1
    if not close_item(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "close", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已关闭 {args.work_item}")
    return 0


def 设置(args) -> int:
    """由确认人设置批次开关；clause_check 控制条款覆盖是严核还是放行。"""
    root = Path(args.task_root).resolve()
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("设置须 --confirmer 与 --reason；" + problem)
        return 2
    allowed = {
        "clause_check": ("strict", "warn", "off"),
        "monitor": ("开", "关"),
        "monitor_mode": ("strict", ""),
    }
    if args.key not in allowed:
        print(f"不许设置 {args.key}；可设 {'、'.join(allowed)}")
        return 2
    if args.value not in allowed[args.key]:
        print(f"{args.key} 取值只许 {'、'.join(allowed[args.key])}")
        return 2
    owner = owner_session(st)
    if owner and owner != session_id() and not args.takeover:
        print(f"任务根由会话 {owner} 持有；要设置加 --takeover")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st[args.key] = args.value
    if args.takeover:
        st["owner"] = {"session_id": session_id(), "pid": os.getpid(),
                       "started_at": now}
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    Ledger(root / "开关台账.jsonl").append({
        "event": "set",
        "key": args.key,
        "value": args.value,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "session": session_id(),
        "ts": now,
    })
    print(f"已设置 {args.key}={args.value}；会话 {session_id()}")
    return 0


def _main_工作项管理() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("查看")
    p1.add_argument("--root", default="")
    p2 = sub.add_parser("释放")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--confirmer", required=True)
    p2.add_argument("--reason", required=True)
    p3 = sub.add_parser("聚焦")
    p3.add_argument("--task-root", required=True)
    p3.add_argument("--work-item", required=True)
    p4 = sub.add_parser("交接")
    p4.add_argument("--task-root", required=True)
    p4.add_argument("--work-item", required=True)
    p4.add_argument("--new-session", required=True)
    p4.add_argument("--confirmer", required=True)
    p4.add_argument("--reason", required=True)
    p4.add_argument("--force", action="store_true",
                    help="有未收子代理时仍交接；须确认人已知情")
    p5 = sub.add_parser("关闭")
    p5.add_argument("--task-root", required=True)
    p5.add_argument("--work-item", required=True)
    p6 = sub.add_parser("收口")
    p6.add_argument("--task-root", required=True)
    p6.add_argument("--work-item", required=True)
    p6.add_argument("--confirmer", required=True)
    p6.add_argument("--evidence", default="")
    p7 = sub.add_parser("暂停")
    p7.add_argument("--task-root", required=True)
    p7.add_argument("--work-item", required=True)
    p7.add_argument("--confirmer", required=True)
    p7.add_argument("--reason", default="")
    p7.add_argument("--out", default="")
    p7.add_argument("--version", type=int, default=0)
    p7.add_argument("--machine", default="")
    p8 = sub.add_parser("设置")
    p8.add_argument("--task-root", required=True)
    p8.add_argument("--key", required=True)
    p8.add_argument("--value", required=True)
    p8.add_argument("--confirmer", required=True)
    p8.add_argument("--reason", required=True)
    p8.add_argument("--takeover", action="store_true")
    p9 = sub.add_parser("例外")
    p9.add_argument("--task-root", required=True)
    p9.add_argument("--work-item", default="")
    p9.add_argument("--type", default="例外", choices=["交接", "例外"])
    p9.add_argument("--confirmer", required=True)
    p9.add_argument("--reason", required=True)
    p9.add_argument("--until", default="")
    p10 = sub.add_parser("重开")
    p10.add_argument("--task-root", required=True)
    p10.add_argument("--step", required=True)
    p10.add_argument("--confirmer", required=True)
    p10.add_argument("--reason", required=True)
    p10.add_argument("--output", default="")
    p10.add_argument("--work-dir", default="")
    p11 = sub.add_parser("偏差")
    p11.add_argument("--task-root", required=True)
    p11.add_argument("--rule", default="")
    p11.add_argument("--scope", default="")
    p11.add_argument("--reason", default="")
    p11.add_argument("--confirmer", required=True)
    p11.add_argument("--expires", default="")
    p11.add_argument("--close-when", default="")
    p11.add_argument("--close", default="")
    p12 = sub.add_parser("覆盖")
    p12.add_argument("--task-root", required=True)
    p12.add_argument("--old-step", required=True)
    p12.add_argument("--path", required=True)
    p12.add_argument("--confirmer", required=True)
    p12.add_argument("--reason", required=True)
    p13 = sub.add_parser("快照")
    p13.add_argument("--task-root", required=True)
    p13.add_argument("--step", default="")
    p14 = sub.add_parser("依据")
    p14.add_argument("--task-root", required=True)
    p14.add_argument("--path", required=True)
    p14.add_argument("--confirmer", required=True)
    p14.add_argument("--reason", required=True)
    args = ap.parse_args()
    handlers = {
        "查看": 查看, "释放": 释放, "聚焦": 聚焦, "交接": 交接, "关闭": 关闭,
        "收口": 收口, "暂停": 暂停, "设置": 设置, "例外": 例外, "重开": 重开,
        "偏差": 偏差, "覆盖": 覆盖, "快照": 快照, "依据": 依据,
    }
    return handlers[args.cmd](args)


def resolve_doc(text: str, task_root: Path) -> Path:
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    return (ROOT / p).resolve()


def same_doc(a, b) -> bool:
    try:
        return Path(str(a)).resolve() == Path(str(b)).resolve()
    except Exception:
        return str(a) == str(b)


def last_publish(task_root: Path, document: Path) -> dict:
    last = {}
    for rec in Ledger(task_root / "发布回执.jsonl").load():
        if same_doc(rec.get("document"), document):
            last = rec
    return last


def last_manager(task_root: Path, document: Path) -> str:
    manager = ""
    for rec in Ledger(task_root / "文档登记.jsonl").load():
        if same_doc(rec.get("document"), document):
            manager = str(rec.get("manager") or "")
    return manager


def write_snapshot(task_root: Path, document: Path, version: str) -> str:
    snap_dir = task_root / "快照"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap = snap_dir / f"{document.stem}-{version}.md"
    shutil.copy2(document, snap)
    Ledger(task_root / "快照索引.jsonl").append({
        "event": "snapshot",
        "document": str(document),
        "version": version,
        "snapshot": str(snap),
        "fp": sha8(snap),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return str(snap)


def _提交_impl(args) -> int:
    task_root = Path(args.task_root).resolve()
    state = read_state(task_root)
    rec = state["work_items"].get(args.work_item)
    if not rec:
        print(f"工作项不存在：{args.work_item}")
        return 2
    doc = resolve_doc(args.document, task_root).resolve()
    if not doc.is_file():
        print(f"文档不存在：{doc}")
        return 2
    if not args.whole:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for other in (state.get("work_items") or {}).values():
            lease = other.get("lease") or {}
            if (lease.get("mode") == "merge"
                    and str(lease.get("expires_at") or "") > now
                    and str(other.get("work_item") or "") != args.work_item):
                print("并稿租约内；补丁提交拒")
                return 2
    if open_red_cards_list(task_root):
        print("有未闭合红牌；提交拒")
        return 2
    new = sha8(doc)
    registered = last_registered(task_root, doc)
    base = (args.base.strip() or registered or new)
    if args.whole:
        if registered and base != registered:
            print(f"整文件提交基版本不符：基 {base}，登记 {registered}")
            return 2
    elif args.base.strip() and registered and base != registered:
        print(f"补丁提交基版本不符：基 {base}，登记 {registered}")
        return 2
    elif not args.whole and registered and new != registered:
        print(f"补丁提交前文件已变：现行 {new}，登记 {registered}；先处理外部改动")
        return 2
    manager = last_manager(task_root, doc)
    if args.whole and manager and manager != args.work_item:
        print(f"整文件权归管家：{doc} 的管家是 {manager}")
        return 2
    if args.whole and not manager:
        manager = args.work_item
    receipt: dict = {}
    if args.whole:
        receipt = last_publish(task_root, doc)
        if not receipt:
            print("整文件提交没有发布回执；先发布再提交")
            return 2
        allowed = [str(Path(a).resolve()) for a in args.allow]
        if not allowed and rec.get("document"):
            allowed = [str(Path(rec["document"]).resolve())]
        if allowed and not any(str(doc) == a or str(doc).startswith(a + "/") for a in allowed):
            print(f"整文件提交不在白名单：{doc}")
            return 2
    patch_data = None
    if args.patch:
        patch = resolve_doc(args.patch, task_root)
        if not patch.is_file():
            print(f"补丁稿不存在：{patch}")
            return 2
        if patch.suffix == ".json":
            try:
                patch_data = json.loads(patch.read_text(encoding="utf-8"))
            except Exception:
                print("补丁 JSON 读不了")
                return 2
    op_id = "op-" + uuid.uuid4().hex[:8]
    begin = {
        "event": "commit_begin",
        "op_id": op_id,
        "status": "pending",
        "work_item": args.work_item,
        "document": str(doc),
        "base": base,
        "kind": "whole" if args.whole else "patch",
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    Ledger(task_root / "提交历史.jsonl").append(begin)
    if args.apply:
        if not patch_data or "anchor" not in patch_data or "replace" not in patch_data:
            Ledger(task_root / "提交历史.jsonl").append({
                **begin, "event": "commit_void", "status": "void",
                "reason": "--apply 需要 JSON 补丁，含 anchor 与 replace",
            })
            print("--apply 需要 JSON 补丁，含 anchor 与 replace")
            return 2
        text = doc.read_text(encoding="utf-8")
        if patch_data["anchor"] not in text:
            Ledger(task_root / "提交历史.jsonl").append({
                **begin, "event": "commit_void", "status": "void",
                "reason": "补丁锚点未找到",
            })
            print(f"补丁锚点未找到：{patch_data['anchor'][:40]}")
            return 2
        doc.write_text(text.replace(patch_data["anchor"], patch_data["replace"], 1), encoding="utf-8")
        new = sha8(doc)
    event = {
        "event": "commit",
        "op_id": op_id,
        "status": "done",
        "work_item": args.work_item,
        "document": str(doc),
        "base": base,
        "new": new,
        "kind": "whole" if args.whole else "patch",
        "patch": str(args.patch or ""),
        "author_session": rec.get("author_session", ""),
        "execution_session": session_id(),
        "message": args.message,
        "publish_read_id": receipt.get("read_id", ""),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    Ledger(task_root / "提交历史.jsonl").append(event)
    Ledger(task_root / "文档登记.jsonl").append({
        "event": "register",
        "document": str(doc),
        "version": new,
        "manager": manager,
        "ts": event["ts"],
    })
    snap = write_snapshot(task_root, doc, new)
    print(f"已提交 {doc} 基 {base} 新 {new}（{event['kind']}）；快照 {snap}")
    return 0


def 提交(args) -> int:
    task_root = Path(args.task_root).resolve()
    try:
        with 文件锁(task_root / "提交.lock"):
            return _提交_impl(args)
    except TimeoutError as exc:
        print(f"取不到提交锁：{exc}")
        return 2


def 并稿(args) -> int:
    task_root = Path(args.task_root).resolve()
    state = read_state(task_root)
    rec = state["work_items"].get(args.work_item)
    if not rec:
        print(f"工作项不存在：{args.work_item}")
        return 2
    ttl = max(1, int(args.ttl))
    now = datetime.now()
    rec["lease"] = {
        "mode": "merge",
        "work_item": args.work_item,
        "expires_at": (now + timedelta(seconds=ttl)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_state(task_root, state)
    Ledger(task_root / "开关台账.jsonl").append({
        "event": "merge",
        "work_item": args.work_item,
        "ttl": ttl,
        "session": session_id(),
        "ts": now.strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已并稿 {args.work_item}，租约 {ttl} 秒")
    return 0


def _main_提交文档() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("提交")
    p1.add_argument("--task-root", required=True)
    p1.add_argument("--work-item", required=True)
    p1.add_argument("--document", required=True)
    p1.add_argument("--message", required=True)
    p1.add_argument("--base", default="")
    p1.add_argument("--whole", action="store_true")
    p1.add_argument("--patch", default="")
    p1.add_argument("--apply", action="store_true",
                    help="补丁为 JSON，含 anchor 与 replace；加此开关才实际写入")
    p1.add_argument("--allow", action="append", default=[],
                    help="整文件提交白名单路径；可多次")
    p2 = sub.add_parser("并稿")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--work-item", required=True)
    p2.add_argument("--ttl", type=int, default=300)
    args = ap.parse_args()
    return (提交 if args.cmd == "提交" else 并稿)(args)


def _confirmer_problem(confirmer: str) -> str:
    """核确认人是否实名：空、泛称或作者自称都拒；返回空串表示通过。"""
    if not confirmer:
        return "确认人为空"
    bad_conf = ("主笔", "AI", "Claude", "模型", "助手", "作者", "自查", "自动")
    if confirmer in ("确认人", "待", "无") or any(x in confirmer for x in bad_conf):
        return f"确认人不是实名确认人：{confirmer}；自填确认不成立"
    return ""


def _signer_problem(args) -> str:
    """核 --reason 与实名确认人；返回空串表示通过。"""
    if not str(args.reason or "").strip():
        return "缺 --reason"
    return _confirmer_problem(str(args.confirmer or "").strip())


def _grade_basis_recorded(task_root: Path) -> bool:
    """优秀与优加开工前须有确认人的等级与依据实名确认，结果件指纹对现行入口文件。"""
    entry = find_entry_file(task_root)
    if not entry or not entry.is_file():
        return False
    try:
        efp = hashlib.sha256(entry.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
    except Exception:
        return False
    for rec in read_jsonl(Path(task_root) / "确认事件.jsonl"):
        if rec.get("event") != "confirm" or str(rec.get("kind") or "") != "grade_basis":
            continue
        if _confirmer_problem(str(rec.get("confirmer") or "")):
            continue
        ans = str(rec.get("answer") or "").strip()
        if not (approved(ans) or re.match(
                r"^(是|好|好的|可以|同意|开工|确认|行|开始|开始改|ok|OK)[。！!，,\s]*$", ans)):
            continue
        if str(rec.get("artifact_fp") or "") == efp:
            return True
    return False


def _write_json(path: Path, data: dict) -> None:
    """写状态文件：统一 UTF-8、缩进两格、末尾换行。"""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def _main_答复() -> int:
    """登记确认人对停点议单的答复：原话入停点台账，状态转待处置，不写确认事件。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--confirmer", required=True)
    ap.add_argument("--answer", required=True)
    ap.add_argument("--stop-id", default="")
    ap.add_argument("--nonce", required=True, help="当前停点卡的 nonce")
    ap.add_argument("--source", default="用户消息")
    args = ap.parse_args()

    task_root = Path(args.task_root)
    state_path = task_root / "批次状态.json"
    if not state_path.is_file():
        print("缺批次状态：先开工")
        return 2
    st = read_json_file(state_path)
    if str(st.get("model_version") or "") != "4.0":
        print("停点答复只适用于模型 4.0；旧批按旧口径办")
        return 2
    confirmer = args.confirmer.strip()
    problem = _confirmer_problem(confirmer)
    if problem:
        print(problem)
        return 2
    answer = args.answer.strip()
    if not answer:
        print("答复为空；确认人未答，不登记")
        return 2
    if str(st.get("card_kind") or "") != "停点卡":
        print("当前不在停点卡状态；停点答复只在停点处登记")
        return 2
    stop_state = str(st.get("stop_state") or "")
    if stop_state not in ("待答复", "待签"):
        print(f"当前停点状态是{stop_state or '未记'}，不在待答复或待签，不受理答复")
        return 2
    cur = str(st.get("current_step") or "")
    sid = f"S-{cur}"
    if args.stop_id.strip() and args.stop_id.strip() != sid:
        print(f"停点号不符：当前停点 {sid}，来件 {args.stop_id.strip()}")
        return 2
    if str(st.get("stop_card_nonce") or "") != args.nonce.strip():
        print("nonce 与当前停点卡不符；答复不登记")
        return 2

    round_no = int(st.get("stop_round") or 1)
    step_dir = Path(args.step_dir) if args.step_dir else Path(str(st.get("step_dir") or ""))
    seg = st.get("segment") or {}
    stop_event(task_root, "stop_reply",
               work_item=st.get("work_item", ""), session=session_id(), turn=0,
               segment=str(seg.get("id") or ""), start_step="", end_step=cur,
               cursor=cur, stop_judge="停", exception="无",
               reason="确认人答复有意见", release="阻断",
               next_action="主笔按停点议单处置后 批次管理 发卡 回送",
               evidence=args.nonce.strip(), round=round_no, stop_id=sid,
               confirmer=confirmer, answer=answer,
               source=args.source.strip(), step_dir=str(step_dir))
    st["stop_state"] = "待处置"
    st["stop_reply_round"] = round_no
    _write_json(state_path, st)
    print(f"已登记停点答复：{sid} 第 {round_no} 轮｜确认人 {confirmer}；"
          f"原话入停点台账，未签。主笔按停点议单逐条处置后运行 批次管理 发卡 回送。")
    return 0


def reissue_stop_card(task_root: Path, state_path: Path, old_state: dict,
                      batch: str, sid: str) -> int:
    """停点答复后的回送：核本轮处置填齐，换新 nonce 重发停点卡并增轮次。"""
    cur = str(old_state.get("current_step") or "")
    step_dir = Path(str(old_state.get("step_dir") or (task_root / cur)))
    stop_id = f"S-{cur}"
    reply_round = int(old_state.get("stop_reply_round") or old_state.get("stop_round") or 1)
    agenda = 停点议单.parse_agenda(停点议单.agenda_path(step_dir))
    probs = 停点议单.disposition_problems(agenda, reply_round)
    if probs:
        print("本轮停点答复的处置未填齐，不发下一轮停点卡：\n- " + "\n- ".join(probs))
        return 2
    new_round = int(old_state.get("stop_round") or 1) + 1
    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    disp = 停点议单.disposition_summary(agenda, reply_round)
    card = step_dir / "停点卡.md"
    card.write_text(停点议单.render_stop_card(
        task_root=str(task_root), step_dir=str(step_dir), step_id=cur, sid=stop_id,
        typ=str(old_state.get("stop_type") or "中间停点"),
        grade=str(old_state.get("grade") or ""), nonce=nonce, now=now,
        round_no=new_round, state_label="待签", agenda=agenda,
        disposition_text=disp), encoding="utf-8")
    st = {**old_state, "stop_state": "待签", "stop_round": new_round,
          "stop_card_nonce": nonce,
          "stop_agenda_fp": str(agenda.get("fp") or ""),
          "card_kind": "停点卡", "stop_waiting": True, "issued_at": now}
    _write_json(state_path, st)
    seg = old_state.get("segment") or {}
    stop_event(task_root, "stop_reissue",
               work_item=old_state.get("work_item", ""), session=sid, turn=0,
               segment=str(seg.get("id") or ""), start_step="", end_step=cur,
               cursor=cur, stop_judge="停", exception="无",
               reason=f"停点答复第 {reply_round} 轮处置回送", release="阻断",
               next_action=f"等确认人看第 {new_round} 轮停点卡",
               evidence=nonce, round=new_round, reply_round=reply_round,
               stop_id=stop_id, disposition=disp,
               agenda_fp=str(agenda.get("fp") or ""))
    print(f"已发停点卡（第 {new_round} 轮） {card}")
    print(f"nonce {nonce}")
    print(f"停点 {stop_id}｜第 {new_round} 轮｜待签")
    return 0


def _main_确认() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--confirmer", required=True)
    ap.add_argument("--kind", default="gate",
                    choices=["gate", "reader", "sampling", "red_card", "after_fact",
                             "exemption", "acceptance", "grade_basis", "delete_merge",
                             "single_route"])
    ap.add_argument("--template", default="")
    ap.add_argument("--answer", default="")
    ap.add_argument("--source", default="用户消息")
    ap.add_argument("--note", default="")
    ap.add_argument("--nonce", default="")
    ap.add_argument("--stop-id", default="",
                    help="停点号，如 S-7.4；停点签署时与 nonce 一起绑定")
    ap.add_argument("--segment", default="",
                    help="段号；停点签署时可选")
    ap.add_argument("--artifact", default="",
                    help="结果件；非步类事件可指入口文件或其他确认件")
    ap.add_argument("--exemption-target", default="",
                    help="豁免对象；--kind exemption 时必填，路径相对仓根")
    ap.add_argument("--exemption-expires", default="",
                    help="豁免到期日；--kind exemption 时必填，形如 2026-12-20")
    ap.add_argument("--exemption-dir", action="store_true",
                    help="豁免对象是目录，写入 grants.dirs；缺省写入 grants.paths")
    ap.add_argument("--prompt-nonce", default="",
                    help="提示词事件号；--kind exemption 时必填，由 06 提示词前置钩子写入")
    args = ap.parse_args()

    task_root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    step = step_dir.name
    d3 = find_process_doc(step_dir, "D-1-3", step)
    if not d3.is_file():
        if args.artifact:
            d3 = Path(args.artifact)
            if not d3.is_absolute():
                d3 = step_dir / d3
        elif args.kind in ("grade_basis", "acceptance"):
            for cand in (task_root / "10-入口" / "00-入口文件.md",
                         task_root / "入口文件.md"):
                if cand.is_file():
                    d3 = cand
                    break
        if not d3.is_file():
            print(f"缺结果件：{d3}；非步类事件用 --artifact 或入口文件")
            return 2
    confirmer = args.confirmer.strip()
    problem = _confirmer_problem(confirmer)
    if problem:
        print(problem)
        return 2
    if not args.answer.strip():
        print("答复为空；确认人未答，不登记")
        return 2

    # 停点签署：模型 4.0 在停点处签字前核议单闭合（00 号 7.3，07 号 3.2）。
    stop_close_pending = False
    agenda: dict = {}
    agenda_fp = ""
    stop_round = 0
    st4: dict = {}
    state_path = task_root / "批次状态.json"
    is_stop_sign = bool(args.stop_id.strip()) and args.kind in ("gate", "acceptance")
    if is_stop_sign and state_path.is_file():
        st4 = read_json_file(state_path)
    if is_stop_sign and str(st4.get("model_version") or "") == "4.0":
        cur = str(st4.get("current_step") or "")
        sid = f"S-{cur}"
        if str(st4.get("card_kind") or "") != "停点卡":
            print("当前不在停点卡状态；停点签署先在停点处发卡")
            return 2
        if args.stop_id.strip() != sid:
            print(f"停点号不符：当前停点 {sid}，来件 {args.stop_id.strip()}")
            return 2
        if str(st4.get("stop_card_nonce") or "") and args.nonce.strip() \
                and args.nonce.strip() != str(st4.get("stop_card_nonce")):
            print("nonce 与当前停点卡不符；签署不登记")
            return 2
        stop_state = str(st4.get("stop_state") or "")
        if stop_state == "待处置":
            print("停点议项待处置：先按停点议单逐条处置并回送，未闭不签")
            return 2
        if stop_state == "已签":
            print("停点已签，不重复登记")
            return 2
        agenda = 停点议单.parse_agenda(停点议单.agenda_path(step_dir))
        probs = 停点议单.closure_problems(agenda)
        if probs:
            print("停点议项未闭，不签：\n- " + "\n- ".join(probs))
            return 2
        agenda_fp = str(agenda.get("fp") or "")
        stop_round = int(st4.get("stop_round") or 1)
        stop_close_pending = True
    fp = hashlib.sha256(d3.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
    rec = {
        "event": "confirm",
        "kind": args.kind,
        "step": step,
        "artifact": d3.name,
        "artifact_fp": fp,
        "confirmer": args.confirmer.strip(),
        "answer": args.answer.strip(),
        "source": args.source.strip(),
        "note": args.note.strip(),
        "nonce": args.nonce.strip() or uuid.uuid4().hex[:8],
        "stop_id": args.stop_id.strip(),
        "segment": args.segment.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if args.template:
        tp = Path(args.template)
        if not tp.is_file():
            print(f"人签件不存在：{tp}")
            return 2
        rec["template"] = tp.name
        rec["template_fp"] = hashlib.sha256(tp.read_bytes()).hexdigest()[:8]
    if args.kind == "exemption":
        if not args.exemption_target or not args.exemption_expires:
            print("豁免登记缺 --exemption-target 或 --exemption-expires")
            return 2
        if not approved(rec["answer"]):
            print("确认人答复不是肯定语；豁免不登记")
            return 2
        if not prompt_event_ok(args.prompt_nonce):
            print("豁免登记缺有效的提示词事件：--prompt-nonce 指不回 06 钩子记下的肯定豁免请求")
            return 2
    with (task_root / "确认事件.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if stop_close_pending:
        # 签署后议项随签闭合：停点状态记已签，停点台账记停点闭合事件。
        st4["stop_state"] = "已签"
        st4["stop_signed_nonce"] = rec["nonce"]
        st4["stop_agenda_fp"] = agenda_fp
        _write_json(state_path, st4)
        stop_event(task_root, "stop_close",
                   work_item=st4.get("work_item", ""), step=step,
                   stop_id=args.stop_id.strip(), round_no=stop_round,
                   confirmer=rec["confirmer"], answer=rec["answer"],
                   evidence=rec["nonce"], agenda_fp=agenda_fp,
                   items=[it["项号"] for it in (agenda.get("items") or [])],
                   no_agenda=bool(agenda.get("no_agenda")))
    if args.kind == "exemption":
        ep = Path(ROOT) / EXEMPT_FILE
        data = {}
        if ep.is_file():
            try:
                data = json.loads(ep.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data.setdefault("confirmer", rec["confirmer"])
        data.setdefault("reason", rec["note"] or "确认人显性要求豁免")
        data.setdefault("expires", args.exemption_expires)
        data.setdefault("dirs", [])
        data.setdefault("grants", [])
        grant = {
            "target": args.exemption_target,
            "gate": "写入前查",
            "reason": rec["note"],
            "answer": rec["answer"],
            "confirmer": rec["confirmer"],
            "issued_by": rec["confirmer"],
            "nonce": rec["nonce"],
            "prompt_nonce": args.prompt_nonce.strip(),
            "expires": args.exemption_expires,
        }
        if args.exemption_dir:
            grant["dirs"] = [args.exemption_target]
        else:
            grant["paths"] = [args.exemption_target]
        data["grants"].append(grant)
        ep.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"已登记豁免：{args.exemption_target} 到期 {args.exemption_expires} nonce {rec['nonce']}")
    print(f"已登记确认：{step} {fp} 确认人 {rec['confirmer']}")
    return 0


def find_root(p: Path) -> Path:
    for cur in [p] + list(p.parents):
        if (cur / "步骤进度.json").is_file() or (cur / "批次状态.json").is_file():
            return cur
    return p


def load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _main_状态审计(argv: list[str]) -> int:
    if len(argv) < 1:
        print("用法：python 02-批次管理.py 审计 <任务根或步目录>")
        return 2
    root = find_root(Path(argv[0]).resolve())
    progress = load_json(root / "步骤进度.json").get("steps") or {}
    reviews: dict[str, list[dict]] = {}
    ledger = root / "审查台账.jsonl"
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") == "review":
                reviews.setdefault(str(rec.get("step")), []).append(rec)
    bad = []
    for step, rec in progress.items():
        if rec.get("status") != "passed":
            continue
        if not str(rec.get("run_id") or "").strip():
            bad.append(f"步 {step} 标 passed 但没有钩子运行号 run_id（疑似手改状态）")
        if not reviews.get(str(step)):
            bad.append(f"步 {step} 标 passed 但审查台账无该步审查记录")
    if bad:
        for b in bad:
            print("[FAIL] " + b)
        return 1
    print("状态审计通过：已过步均有运行号与审查台账记录。")
    return 0





def _main_拟案() -> int:
    """主模型按语义分析结果拟开工确认卡；本命令只校验枚举、指纹、路径与七件，不做语义推断。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="编制", choices=["编制", "修订", "维护"], help="申请性质")
    ap.add_argument("--type", dest="typ", default="", help="类型绑定 id、类型名、路由行，或「其他」")
    ap.add_argument("--level", default="良好", help="质量等级：优加、优秀、良好、合格、一般")
    ap.add_argument("--doc", default="", help="所写文档路径，相对仓库根或绝对路径")
    ap.add_argument("--files", default="", help="维护申请要改的文件清单，用分号、逗号或顿号分隔")
    ap.add_argument("--task-root", default="", help="任务根；缺省按文档名与当日日期取")
    ap.add_argument("--batch", default="", help="批次名；缺省同任务根名")
    ap.add_argument("--prompt", default="", help="原话；缺省读提示词前置钩子留下的待拟案原话")
    ap.add_argument("--session-id", default="", help="会话号；缺省读待拟案记录")
    ap.add_argument("--dry-run", action="store_true", help="只打印确认卡，不写待确认状态")
    args = ap.parse_args()

    from 提示词模型 import (
        confirmation_card, clear_analysis_pending, list_binding_ids,
        read_analysis_pending, resolve_binding_choice, write_pending,
    )

    pending_prompt = read_analysis_pending() or {}
    prompt = args.prompt.strip() or str(pending_prompt.get("prompt") or "")
    sid = args.session_id.strip() or str(pending_prompt.get("session_id") or "")
    from 提示词模型 import is_guide_authoring_trigger
    if not prompt:
        print("无待拟案原话：先由提示词前置钩子记下原话，或传 --prompt")
        return 2
    if not is_guide_authoring_trigger(prompt):
        print("本机制只在用户明确说明依据作业指南编制文档时启用，如「依据作业指南编制xxx」；其他情况不用。")
        return 2
    kind = str(args.kind or "编制").strip()
    if kind == "维护":
        raw = str(args.files or "").replace("；", ";").replace("，", ";").replace("、", ";").replace(",", ";")
        items = [x.strip().strip("`") for x in raw.split(";") if x.strip()]
        if not items:
            print("维护申请缺 --files：请列出要改的文件")
            return 2
        files = []
        for x in items:
            q = Path(x)
            q = q if q.is_absolute() else ROOT / q
            files.append(str(q.resolve()))
        nonce = hashlib.sha256((prompt + sid + "|".join(files)).encode("utf-8")).hexdigest()[:8]
        rec = {
            "kind": "维护", "session_id": sid, "files": files, "summary": prompt,
            "nonce": nonce, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "expires_at": datetime.now().timestamp() + 600,
        }
        if not args.dry_run:
            write_pending(rec)
            clear_analysis_pending()
        print("入口预检：检测到工具/规则维护申请。")
        print("是否批准按下列清单修改文件？")
        print("性质：维护")
        print("文件：")
        for fp in files:
            try:
                print("  - " + str(Path(fp).relative_to(ROOT)))
            except Exception:
                print("  - " + fp)
        print("说明：" + (prompt[:120] or "（未记原话）"))
        print("回复「是」批准；回复「不是」取消；或直接说改哪几件。")
        return 0
    level = args.level.strip()
    if level not in ("优加", "优秀", "良好", "合格", "一般"):
        print("质量等级不合法：" + level + "；可用：优加、优秀、良好、合格、一般")
        return 2
    doc = args.doc.strip()
    if not doc:
        print("缺 --doc：请按原话或用户答复写明所写文档路径")
        return 2
    try:
        choice = resolve_binding_choice(args.typ)
    except ValueError as exc:
        print(str(exc))
        return 2

    guide = "00-文档编制工具/00-指南手册/00-文档编制作业指南.md"
    gname = "00 号《文档编制作业指南》"
    binding = {}
    route_row = "其他"
    if choice:
        bdata, bp = choice
        route = bdata.get("route") or {}
        route_row = str(route.get("row") or route.get("type_name") or "")
        binding = {
            "binding_id": str(bdata.get("binding_id") or ""),
            "binding_path": str(bp.relative_to(ROOT)).replace("\\", "/")
            if bp.is_relative_to(ROOT) else str(bp),
            "binding_fp": sha8(bp),
            "type_manual": str((bdata.get("manual") or {}).get("path") or ""),
            "variant": str(route.get("variant") or ""),
            "step_list_dir": str(bdata.get("step_list_dir") or ""),
        }

    doc_path = Path(doc)
    doc_abs = doc_path if doc_path.is_absolute() else ROOT / doc_path
    slug = Path(doc).stem
    day = datetime.now().strftime("%Y%m%d")
    root = Path(args.task_root) if args.task_root else ROOT / ".ai-agent" / "work" / f"{slug}-{day}"
    if not root.is_absolute():
        root = ROOT / root
    batch = args.batch.strip() or (root.name if args.task_root else f"{slug}-{day}")
    from 提示词模型 import check_seven
    missing = check_seven(root)
    nonce = hashlib.sha256((prompt + sid).encode("utf-8")).hexdigest()[:8]
    rec = {
        "kind": kind,
        "session_id": sid,
        "guide": guide,
        "guide_name": gname,
        "route_row": route_row,
        "binding": binding,
        "doc": doc,
        "doc_abs": str(doc_abs),
        "level": level,
        "task_root": str(root),
        "batch": batch,
        "profile": "doc-authoring",
        "missing": missing,
        "nonce": nonce,
        "proposal_via": "model",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "expires_at": datetime.now().timestamp() + 600,
    }
    if not args.dry_run:
        write_pending(rec)
        clear_analysis_pending()
    print(confirmation_card(rec))
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "审计": (_main_状态审计, "direct"),
        "开工": _main_开工,
        "发卡": _main_发卡,
        "拟案": _main_拟案,
        "申请": _main_拟案,
        "确认": _main_确认,
        "答复": _main_答复,
        "提交": (_main_提交文档, "prefix"),
        "并稿": (_main_提交文档, "prefix"),
    }
    for name in ("查看", "释放", "聚焦", "交接", "关闭", "收口", "暂停",
                 "设置", "例外", "重开", "偏差", "覆盖", "快照", "依据"):
        table[name] = (_main_工作项管理, "prefix")
    return dispatch_main("用法：02-批次管理.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
