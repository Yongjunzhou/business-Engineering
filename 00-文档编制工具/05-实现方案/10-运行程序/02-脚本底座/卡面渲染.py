#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""卡面渲染：模型 3.0 阶段卡卡面与本阶段执行单提示词块。

开工与发卡共用一份；02-批次管理引擎 重导出本模块函数供旧调用与回归用例。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 规则集视图  # noqa: E402
import 模型30  # noqa: E402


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
        script = 模型30.script_review_required(card_state)
        names = {"规则复核": "基于语义的规则复核", "过程符合性审查": "过程质量审核",
                 "文档质量审查": "文档质量审核"}
        class_names = "、".join(names.get(c, c) for c in classes)
        rule_views = 模型30.rule_review_views_for_step(sid, step=step)
        views_txt = "、".join(rule_views) or "按本阶段适用规则集 R1 视图"
        no_review = not classes
        round_limit = 1 if classes else 0
        round_desc = "每类每阶段 1 轮" if classes else "无阶段审核"
        round_label = "审查类别与轮次"
        script_txt = "另做基于脚本的规则复核一轮" if script else "不做基于脚本的规则复核"
        round_value = f"{round_limit} 轮（{class_names or '无独立审查'}；{script_txt}）"
        final_notice = ("第七阶段末将做文档质量审核一轮（过程末审核/F1-R1-审核回执.md）；"
                        "未闭合不得进最终交付确认或收口。")
        script_cell = ("本阶段末由主笔运行脚本做基于脚本的规则复核一轮并记读数，不起独立子代理；"
                       if script else "")
        if no_review:
            if script:
                review_header = "本阶段产出不设阶段独立审查，将接受基于脚本的规则复核"
                review_cell = ("本等级不设阶段独立审核；" + script_cell
                               + "按必读依据与范例先读后写，产出同时交生成说明。" + final_notice)
                review_notice = ("本等级不设阶段独立子代理审核；本阶段末由主笔运行脚本做基于脚本的规则复核一轮并记读数，"
                                 "机械关与生成说明核对过即进入下一阶段。" + final_notice)
            else:
                review_header = "本阶段产出不设阶段独立审查"
                review_cell = ("本等级不设阶段独立审核；按必读依据与范例先读后写，产出同时交生成说明。"
                               + final_notice)
                review_notice = ("本等级不设阶段独立子代理审核；机械关与生成说明核对过即进入下一阶段。"
                                 + final_notice)
        else:
            if classes == ["规则复核"]:
                review_header = "本阶段产出将接受基于语义的规则复核"
            elif classes == ["规则复核", "过程符合性审查"]:
                review_header = "本阶段产出将接受基于语义的规则复核与过程质量审核两类独立审核"
            else:
                review_header = "本阶段产出将接受基于语义的规则复核、过程质量审核与文档质量审核三类独立审核"
            review_cell = (script_cell + f"本阶段所需审核类别：{class_names}；每类轮次上限 1 轮（每类每阶段固定 1 轮）；"
                           f"本阶段适用规则复核视图：{views_txt}；审核回执落 阶段目录/审查回执/<路次>-R<轮次>-审核回执.md，"
                           f"执行单回执落 <路次>-R<轮次>-执行单回执.md；本轮出现必改项的写修改处置表并另起一路必改复核（<路次>-R2-复核回执.md），必改清零才过阶段；"
                           + final_notice
                           + "主笔须按卡列必读规则、模板与范例先读后写，产出同时交生成说明。")
            review_notice = (script_cell + f"本阶段产出将接受{class_names}独立审核，每类每阶段固定 1 轮；"
                             f"本阶段适用规则复核视图：{views_txt}；本轮出现必改项时按回执修改并写修改处置表，"
                             "必改改后另起一路必改复核，只核必改项与改后指纹，清零才过阶段；" + final_notice
                             + "请严格按必读规则、模板与范例先读后写，产出同时写生成说明。")
        req_tail = ("本等级所需各类全部合格且必改复核清零才发下一阶段卡；"
                    "第七阶段末文档质量审核一轮，未闭合不得进入最终交付确认或收口。")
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
