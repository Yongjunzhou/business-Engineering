#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置：每次提交记录原话，按当前状态注入内容。

活动批次：注入步骤卡，并跑入口预检（五查；有承重句表与成品时再跑 证据核对 承重句签收）。
无活动批次：不猜类型，记下原话并交主模型先做语义分析；若是编制文档任务，由主模型运行
`批次管理 拟案` 拟确认卡、交用户答复；确认后回「是」查七件开工，回「不是」清状态。
其余：不预检，提示词原样交给模型。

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
from 提示词模型 import (  # noqa: E402
    AFFIRM, DENY, NON_USER_NOTICE, check_seven, clear_pending, list_binding_ids,
    precheck_active, read_pending, record_prompt, start_batch, task_root_from,
    write_analysis_pending,
)


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    raw_prompt = str(data.get("prompt") or "")
    if NON_USER_NOTICE.search(raw_prompt):
        return 0
    record_prompt(data)
    cwd = Path(data.get("cwd") or ".").resolve()
    prompt = raw_prompt
    sid = str(data.get("session_id") or "")
    pend = read_pending()
    if pend and pend.get("session_id") == sid:
        s = prompt.strip()
        if DENY.match(s):
            clear_pending()
            print("入口预检：已取消，不开工。")
            return 0
        if AFFIRM.match(s):
            missing = check_seven(Path(pend["task_root"]))
            if missing:
                print("入口预检：七件缺 " + "、".join(missing) + "；未开工。")
                return 0
            for line in start_batch(pend):
                print(line)
            clear_pending()
            return 0
    root = task_root_from(cwd)
    try:
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8", errors="replace")) if root else {}
    except Exception:
        st = {}
    if not st.get("active"):
        write_analysis_pending(data)
        print("入口预检：当前无活动批次。")
        print("【给模型】先分析用户这句话是否为编制文档任务。")
        print("若是：先定类型绑定（可用：" + "、".join(list_binding_ids())
              + "；或「其他」）、质量等级、所写文档路径与素材，再运行：")
        print("python 00-文档编制工具/05-执行纪律/01-工作脚本/01-命令入口/02-批次管理.py "
              "拟案 --type <绑定 id 或 其他> --level <等级> --doc <文档路径>")
        print("然后把该命令输出的确认卡原样复述给用户，等用户答复后再继续；不得先写文件或开工。")
        if pend and pend.get("session_id") == sid:
            print("【给模型】已有待确认案（.ai-agent/work/.运行态/开工确认.json）；"
                  "若这句话是改项，按原案与新说法重新拟案，不得直接开工。")
        print("若不是编制任务：按普通对话回复，不调用拟案。")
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
    print("对话要求：一律用平实人话回复，先说结论与下一步，再说必要理由；"
          "不堆术语，不用选项卡片。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
