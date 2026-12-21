#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置：每次提交记录原话，按当前状态注入内容。

活动批次：注入步骤卡，并跑入口预检（五查；有承重句表与成品时再跑 证据核对 承重句签收）。
无活动批次：本机制只在用户明确说明依据作业指南编制文档时启用，例如「依据作业指南编制xxx」。
合此条件时记原话、写工作区基线并记机制启用，交主模型运行 `批次管理 拟案` 拟确认卡、
交用户答复；确认后回「是」查七件开工，回「不是」清状态。其他原话不启用本机制：
不记待拟案、不写基线、不拦仓库文件写入、也不做事后对账。

整场会话每一轮都注入文风提示块与对话要求，不分是否有活动批次、也不分是否依据作业指南编制文档。

不判语义；活动批次缺 指南执行.json、清单或当前步时退 2。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from _钩子共用 import read_payload  # noqa: E402
from 段授权模型 import grade_consistency_problem  # noqa: E402
from 脚本底座 import ROOT  # noqa: E402
import 模型30  # noqa: E402
from 提示词模型 import (  # noqa: E402
    AFFIRM, DENY, NON_USER_NOTICE, check_seven, clear_mechanism_state,
    clear_pending, is_guide_authoring_trigger, list_binding_ids,
    precheck_active, read_approved_list, read_pending, record_prompt,
    start_batch, task_root_from, write_analysis_pending, write_approved_list,
    write_mechanism_state, write_workspace_baseline,
)


STYLE_PROMPT_BLOCK = """文风提示块：每轮对话与全部产出适用，判据原文见《01 · 规则集 · 文风优化》§3.1 至 §3.6 与第 4、5 章。
对话回复按表外散文判，口头说明不放宽；文档类产出按编制路由取等级，文档正文同样受管；代码、命令、工具输出与表格数据按各自格式，引文照原字。
一段只装一件事，每段不超过 200 汉字；段头一句不先报数，节末收住，不凑整齐。
并列判据用点列，有先后的步骤用编号；一句成段只留节首范围句、表前引子与一组之后的收口。
每句话一口气读懂，一句只推进一件事；判据句要能判对错；同一段不连着用同一种句式。
不用排比与对偶；不用破折号引总结；不写元话语与索引句；括号只放指针，解释进正文。
单字的名词与动词写全，量词补出量名；一句话只许一个所指，不用统称代名；不用数字名与压缩词，行话换白话。
不用比喻撑说理；正文只写现在是什么；写完按断点五型通读一遍，见一处改一处。
对话要求：一律用平实人话回复，先说结论与下一步，再说必要理由；不堆术语，不用选项卡片。"""


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    raw_prompt = str(data.get("prompt") or "")
    if NON_USER_NOTICE.search(raw_prompt):
        return 0
    record_prompt(data)
    print(STYLE_PROMPT_BLOCK)
    cwd = Path(data.get("cwd") or ".").resolve()
    prompt = raw_prompt
    sid = str(data.get("session_id") or "")
    pend = read_pending()
    if pend and pend.get("session_id") == sid:
        s = prompt.strip()
        if DENY.match(s):
            clear_pending()
            clear_mechanism_state()
            print("入口预检：已取消，不开工。")
            return 0
        if AFFIRM.match(s):
            if str(pend.get("kind") or "") == "维护":
                rec = write_approved_list(pend.get("files") or [], str(pend.get("nonce") or ""))
                clear_pending()
                print("入口预检：维护申请已批准；批准文件：" + "、".join(rec.get("files") or []))
                return 0
            missing = check_seven(Path(pend["task_root"]))
            if missing:
                print("入口预检：七件缺 " + "、".join(missing) + "；未开工。")
                return 0
            for line in start_batch(pend, prompt):
                print(line)
            clear_pending()
            return 0
    root = task_root_from(cwd)
    try:
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8", errors="replace")) if root else {}
    except Exception:
        st = {}
    if not st.get("active"):
        if is_guide_authoring_trigger(raw_prompt):
            write_mechanism_state(sid, raw_prompt)
            write_analysis_pending(data)
            write_workspace_baseline(sid)
            print("入口预检：检测到依据作业指南编制文档的请求，本机制已启用。")
            print("【给模型】先分析用户这句话要编制的文档、类型绑定（可用："
                  + "、".join(list_binding_ids()) + "；或「其他」）、质量等级与材料，再运行：")
            print("python 00-文档编制工具/05-执行纪律/01-工作脚本/01-命令入口/02-批次管理.py "
                  "拟案 --type <绑定 id 或 其他> --level <等级> --doc <文档路径>")
            print("然后把该命令输出的确认卡原样复述给用户，等用户答复后再继续；不得先写文件或开工。")
            if pend and pend.get("session_id") == sid:
                print("【给模型】已有待确认案（.ai-agent/work/.运行态/开工确认.json）；"
                      "若这句话是改项，按原案与新说法重新拟案，不得直接开工。")
            return 0
        if not (pend and pend.get("session_id") == sid) and not (read_approved_list().get("files")):
            clear_mechanism_state()
        return 0
    if st.get("light_mode"):
        task_root = str(st.get("task_root") or root)
        outs = "、".join(str(x) for x in (st.get("allowed_outputs") or []))
        print(f"入口预检：等级一般｜轻量模式｜批次 {st.get('batch', '')}")
        print("【给模型】一般级只使用范例：不读条款、不走七步、不出过程件。")
        print(f"暂存稿写到 {task_root}/临时/，再用 发布代理 正本 发布到：{outs}"
              f"（--step {st.get('current_step', '1')} --from 暂存稿 --out 产出 --task-root {task_root}）。")
        if 模型30.uses_quality_policy(st):
            print("五级在交付或收口前各做一轮过程末文档质量审核（过程末审核/F1-R1-审核回执.md）；未闭合不得交付或收口。")
            if str(st.get("final_review_phase") or "") in ("过程末待审查", "过程末待修改"):
                print(模型30.final_review_instruction(st, prefix="过程末文档质量审核未闭合："))
        print("写完按用户要求交付或收口；需要时用 批次管理 关闭 或 释放。")
        return 0
    marker = root / "指南执行.json"
    if not marker.is_file():
        print("提示词前置：活动批次缺 指南执行.json，退 2", file=sys.stderr)
        return 2
    try:
        mk = json.loads(marker.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        print("提示词前置：指南执行.json 读不了，退 2", file=sys.stderr)
        return 2
    manifest_path = Path(str(st.get("manifest") or ""))
    if manifest_path and not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    if not manifest_path.is_file():
        print(f"提示词前置：步骤清单不存在 {manifest_path}，退 2", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        print("提示词前置：步骤清单读不了，退 2", file=sys.stderr)
        return 2
    gproblem = grade_consistency_problem(st)
    if gproblem:
        print(f"提示词前置：等级或停点集合核对未过：{gproblem}；要求确认人重签", file=sys.stderr)
        return 2
    step_id = str(st.get("current_step") or "")
    step = next((s for s in manifest.get("steps", [])
                 if str(s.get("id")) == step_id), None)
    if step is None:
        print(f"提示词前置：清单里没有当前步 {step_id}，退 2", file=sys.stderr)
        return 2
    guide = Path(str(mk.get("guide") or st.get("guide") or ""))
    if guide and not guide.is_absolute():
        guide = root / guide
    if guide and not guide.is_file():
        print(f"提示词前置：指南不存在 {guide}，退 2", file=sys.stderr)
        return 2
    tb = mk.get("type_binding") or st.get("type_binding")
    if isinstance(tb, dict):
        for key, label in (("binding_path", "类型绑定"), ("manual_path", "类型手册")):
            raw = str(tb.get(key) or "").strip()
            if not raw:
                continue
            q = Path(raw)
            if not q.is_absolute():
                q = ROOT / q
            if not q.is_file():
                print(f"提示词前置：{label}不存在 {q}，退 2", file=sys.stderr)
                return 2
    prof_raw = str(st.get("profile") or "").strip()
    if prof_raw.endswith(".json"):
        q = Path(prof_raw)
        if not q.is_absolute():
            q = ROOT / q
        if not q.is_file():
            print(f"提示词前置：有效档型不存在 {q}，退 2", file=sys.stderr)
            return 2
    card = Path(str(st.get("step_dir") or "")) / "路由卡.md"
    for line in precheck_active(root, st, step_id):
        print(line)
    phase = str(st.get("phase") or "")
    phase_text = f"｜阶段 {phase}" if phase else ""
    print(f"提示词前置：批次 {st.get('batch', '')}｜步 {step_id}｜"
          f"工作项 {st.get('work_item') or st.get('batch', '')}{phase_text}")
    if card.is_file():
        print(card.read_text(encoding="utf-8", errors="replace"))
    else:
        print(f"步 {step_id}：{step.get('name', '')}；"
              f"停点 {step.get('stop') or '无'}；禁读项 {step.get('forbidden') or '无'}")
    if (模型30.uses_quality_policy(st)
            and str(st.get("final_review_phase") or "") in ("过程末待审查", "过程末待修改")):
        print(模型30.final_review_instruction(st, prefix="过程末文档质量审核未闭合："))
    return 0


if __name__ == "__main__":
    sys.exit(main())
