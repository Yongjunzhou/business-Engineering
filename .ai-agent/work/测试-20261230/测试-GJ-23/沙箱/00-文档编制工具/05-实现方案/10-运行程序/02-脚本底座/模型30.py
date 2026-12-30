#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 3.0 步内闭环共用件。

读迹闸（必读依据读迹与 read_id）、研读记录、审查拆分方案、按等级所需审核回执与过程末审核回执、台账、
冻结快照指纹与下一路审查调用参数。只做读判与格式化，不写台账。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 脚本底座 import Ledger, approved, load_profile, parse_tables, read_progress, read_text, row_get, sha8  # noqa: E402
import 规则集视图  # noqa: E402
from 路径登记 import path_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]

REVIEW_CLASSES = ("规则复核", "过程符合性审查", "文档质量审查")
LEGACY_REVIEW_CLASSES = ("过程符合性审查", "文档质量审查")
RULE_REVIEW_CLASS = "规则复核"
PROCESS_REVIEW_CLASS = "过程符合性审查"
QUALITY_REVIEW_CLASS = "文档质量审查"
POLICY_VERSION = "1.3"
NARROW_REVIEW_CLASS = "必改复核"
READER_GATE_STEPS = ("1", "3", "4", "7")
POLICY_PATH = path_of("checks.质量等级")
_POLICY_CACHE: dict | None = None


def load_quality_policy(use_cache: bool = True) -> dict:
    """读质量等级单一策略源 05-质量等级.json。"""
    global _POLICY_CACHE
    if use_cache and _POLICY_CACHE is not None:
        return _POLICY_CACHE
    try:
        data = json.loads(POLICY_PATH.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    if use_cache:
        _POLICY_CACHE = data
    return data


def quality_policy(level: str) -> dict:
    """取某一质量等级的策略；未知等级返回空表。"""
    data = load_quality_policy()
    g = (data.get("grades") or {}).get(str(level or "").strip())
    return dict(g) if isinstance(g, dict) else {}


def stop_text_for_stage(grade: str, step_id: str) -> str:
    """阶段卡「停点与授权」文案：按等级算本阶段停还是不停。"""
    grade_s = str(grade or "").strip()
    sid = str(step_id or "").strip()
    gp = quality_policy(grade_s)
    if not gp:
        return "按等级停点"
    mids = [str(x) for x in (gp.get("mid_stop_steps") or [])]
    final_confirm = bool(gp.get("final_confirm", False))
    if sid in mids:
        return f"停点：停（中间停点，确认人签；按等级「{grade_s}」）"
    if sid == "7" and final_confirm:
        return f"停点：停（最终交付确认，确认人签；按等级「{grade_s}」）"
    if not mids and not final_confirm:
        return f"停点：不停（按等级「{grade_s}」不设停点）"
    if final_confirm:
        return f"停点：不停（按等级「{grade_s}」；最后停点为阶段 7 最终交付确认）"
    return f"停点：不停（按等级「{grade_s}」）"


def uses_quality_policy(state: dict | None) -> bool:
    """新口径批次：模型 3.0 且批次状态记有当前 quality_policy_version。旧批按旧口径。"""
    st = state or {}
    return (str(st.get("model_version") or "") in ("3.0", "4.0")
            and str(st.get("quality_policy_version") or "").strip() == POLICY_VERSION)


def _legacy_stage_classes(grade: str) -> list[str]:
    return [] if str(grade or "").strip() in ("", "一般", "合格") else list(LEGACY_REVIEW_CLASSES)


def stage_review_classes(state: dict | None) -> list[str]:
    """本等级各阶段所需独立审核类别（机器类别串：规则复核／过程符合性审查／文档质量审查）。
    策略表可按阶段覆写（stage_classes_by_stage）；规则复核指基于语义的规则复核。"""
    st = state or {}
    grade = str(st.get("grade") or "").strip()
    if uses_quality_policy(st):
        gp = quality_policy(grade) or {}
        sid = str(st.get("current_step") or "").strip()
        anchor = sid if sid in ("1", "2", "3", "4", "5", "6", "7") else ""
        if not anchor and sid:
            try:
                anchor = stage_anchor_for_step(st, sid)
            except Exception:
                anchor = ""
        by = gp.get("stage_classes_by_stage") or {}
        if isinstance(by, dict) and anchor and str(anchor) in by:
            return list(by.get(str(anchor)) or [])
        return list(gp.get("stage_classes") or [])
    return _legacy_stage_classes(grade)


def script_review_required(state: dict | None) -> bool:
    """本等级每阶段末是否做基于脚本的规则复核（主笔运行脚本并记读数，不起独立子代理）。"""
    st = state or {}
    if not uses_quality_policy(st):
        return False
    return bool((quality_policy(str(st.get("grade") or "").strip()) or {}).get("script_review", False))


def class_round_limit(state: dict | None, cls: str) -> int:
    st = state or {}
    classes = stage_review_classes(st)
    if cls not in classes:
        return 0
    if uses_quality_policy(st):
        try:
            return int((quality_policy(st.get("grade")) or {}).get("rounds_per_class") or 1)
        except Exception:
            return 1
    try:
        grade = str(st.get("grade") or "").strip()
        prof = load_profile(str(st.get("profile") or "doc-authoring"))
        fallback = {"良好": 1, "优秀": 2, "优加": 3}
        return int((prof.get("review_rounds") or {}).get(grade, fallback.get(grade, 0)))
    except Exception:
        return 0


_STAGE_NAMES = {"目的确立": "1", "原料选取": "2", "框架设计": "3", "正文编写": "4",
                "概念审查": "5", "文字定稿": "6", "成稿交付": "7"}


def stage_anchor_for_step(state: dict | None, step_id, step: dict | None = None) -> str:
    """把步骤号归到七步锚：1 至 7 直接用；T-* 步按清单 stage_blocks 或步的 stage 名归阶段。"""
    sid = str(step_id or "").strip()
    if sid in ("1", "2", "3", "4", "5", "6", "7"):
        return sid
    st = state or {}
    manifest = load_manifest(st) if st else {}
    if isinstance(manifest, dict) and manifest:
        for key, vals in (manifest.get("stage_blocks") or {}).items():
            if sid in [str(v) for v in (vals or [])]:
                return str(key)
    if isinstance(step, dict):
        num = _STAGE_NAMES.get(str(step.get("stage") or "").strip())
        if num:
            return num
    return ""


def rule_review_views_for_step(step_id, state: dict | None = None,
                               step: dict | None = None) -> list[str]:
    data = load_quality_policy()
    anchor = stage_anchor_for_step(state, step_id, step)
    if not anchor:
        anchor = str(step_id or "")
    return list((data.get("rule_review_views") or {}).get(anchor, []) or [])


def rule_review_route_plan_for_step(step_id, state: dict | None = None,
                                    step: dict | None = None) -> list[dict]:
    """本步规则复核路：按视图分路，一路一视图，路次取 rule_review_routes 登记（C1、C2、C3）。"""
    out = []
    for vid in rule_review_views_for_step(step_id, state=state, step=step):
        route = rule_review_route_for_view(vid)
        if route:
            out.append({"route": route, "views": [vid]})
    return out


def rule_review_route_for_view(view_id: str) -> str:
    data = load_quality_policy()
    return str((data.get("rule_review_routes") or {}).get(str(view_id or "").strip(), "") or "")


def rule_review_view_for_route(route: str) -> str:
    data = load_quality_policy()
    for vid, rid in (data.get("rule_review_routes") or {}).items():
        if str(rid).upper() == str(route or "").strip().upper():
            return str(vid)
    return ""


def expected_review_receipt_path(state: dict, route: str, round_no) -> Path:
    """审核回执路径：新口径 <路次>-R<轮次>-审核回执.md；旧口径 <路次>-R<轮次>.md。"""
    step_dir = Path(str((state or {}).get("step_dir") or ""))
    r = parse_route_id(route)
    n = int(round_no or 1)
    if uses_quality_policy(state):
        return step_dir / "审查回执" / f"{r}-R{n}-审核回执.md"
    return step_dir / "审查回执" / f"{r}-R{n}.md"


def final_review_spec() -> dict:
    return dict(load_quality_policy().get("final_review") or {})


def final_review_required(state: dict | None) -> bool:
    st = state or {}
    if not uses_quality_policy(st):
        return False
    return bool((quality_policy(st.get("grade")) or {}).get("final_review", True))


def final_review_dir(state: dict) -> Path:
    return Path(str((state or {}).get("task_root") or "")) / "过程末审核"


def final_review_receipt_path(state: dict) -> Path:
    spec = final_review_spec()
    rel = str(spec.get("receipt") or "过程末审核/F1-R1-审核回执.md")
    root = Path(str((state or {}).get("task_root") or ""))
    return root / rel


def final_review_disposition_path(state: dict) -> Path:
    spec = final_review_spec()
    rel = str(spec.get("disposition") or "过程末审核/过程末修改处置表.md")
    root = Path(str((state or {}).get("task_root") or ""))
    return root / rel


def deliverable_targets(state: dict) -> list[Path]:
    """整份交付文档：本批最终交付的正文成稿文件（取 allowed_outputs 中存在的文件）。"""
    st = state or {}
    out: list[Path] = []
    for raw in st.get("allowed_outputs") or []:
        p = Path(str(raw))
        if not p.is_absolute():
            base = Path(str(st.get("task_root") or ""))
            p = base / p
        if p.is_file():
            out.append(p)
    if not out:
        # 产出描述不是文件路径时，按入口文件登记的所写文档目录位置取整份交付文档。
        tr = Path(str(st.get("task_root") or ""))
        for cand in (tr / "10-入口" / "00-入口文件.md", tr / "入口文件.md",
                     tr / "10-入口" / "入口文件.md"):
            if not cand.is_file():
                continue
            txt = read_text(cand)
            m = re.search(r"目录位置\s*`?([^`|\s]+\.md)`?", txt)
            if not m:
                row = re.search(r"\|\s*所写文档\s*\|([^\n]+)", txt)
                if row:
                    m = re.search(r"([0-9A-Za-z\u4e00-\u9fff_./\-]+\.md)", row.group(1))
            if m:
                p = Path(m.group(1).strip().strip("`"))
                if not p.is_absolute():
                    p = (ROOT / p) if (ROOT / p).is_file() else (tr / p)
                if p.is_file():
                    out.append(p)
            break
    if not out:
        for raw in st.get("allowed_outputs") or []:
            p = Path(str(raw))
            if not p.is_absolute():
                p = Path(str(st.get("task_root") or "")) / p
            out.append(p)
    return sorted({Path(x).resolve() for x in out})


def deliverable_fp(state: dict) -> str:
    """整份交付文档指纹：单件取 sha8；多件按相对路径升序拼「相对路径 + 字节」sha256 前 8 位。"""
    files = [Path(x) for x in deliverable_targets(state) if Path(x).is_file()]
    if not files:
        return ""
    if len(files) == 1:
        return sha8(files[0])
    root = Path(str((state or {}).get("task_root") or ""))

    def relof(p: Path) -> str:
        try:
            return p.resolve().relative_to(root.resolve()).as_posix()
        except Exception:
            return p.name

    h = hashlib.sha256()
    for p in sorted(files, key=lambda q: relof(q)):
        h.update(relof(p).encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:8]


def final_review_instruction(state: dict, prefix: str = "") -> str:
    """过程末文档质量审核子代理调用参数（路次 F1、轮次 R1）。"""
    spec = final_review_spec()
    route = str(spec.get("route") or "F1")
    round_no = int(spec.get("round") or 1)
    cls = str(spec.get("class") or QUALITY_REVIEW_CLASS)
    root = Path(str((state or {}).get("task_root") or ""))
    target = final_review_receipt_path(state)
    targets = deliverable_targets(state)
    target_text = "；".join(str(p) for p in targets) or str(root)
    work_item = str((state or {}).get("work_item") or (state or {}).get("batch") or "")
    lines: list[str] = []
    if prefix:
        lines.append(prefix)
    lines += [
        f"过程末文档质量审核调用：轮次 R{round_no}｜路次 {route}｜类别 {cls}",
        "Agent 调用参数：",
        f'  description: "过程末审核 {route} R{round_no}"',
        '  subagent_type: "general-purpose"',
        "  prompt: |",
        "    模式: 单件",
        f"    类别: {cls}",
        f"    轮次: R{round_no}",
        f"    路次: {route}",
        f"    任务根: {root}",
        f"    目标: {target_text}",
        f"    被审件指纹: {deliverable_fp(state)}",
        f"    回执: {target}",
        f"    任务: 工作项 {work_item}",
        "    独立: 是",
        "",
        "按 D-5-14 对整份交付文档做一轮文档质量审核；被审件指纹写整份交付文档指纹；"
        "回执落 过程末审核/F1-R1-审核回执.md，agent_id 栏留空由子代理收工钩子回填。",
    ]
    return "\n".join(lines)


def is_model_40(state) -> bool:
    return str((state or {}).get("model_version") or "") == "4.0"


def is_narrow_policy_state(state) -> bool:
    return is_model_40(state) and uses_quality_policy(state)


def final_review_due(state: dict | None) -> bool:
    """文档质量审核时点：模型 4.0 在七阶段全过后（第七阶段末、最终交付确认前）；旧批在七阶段全过后；一般轻量按原路。"""
    st = state or {}
    if not final_review_required(st):
        return False
    if st.get("light_mode"):
        return True
    if is_model_40(st):
        manifest = load_manifest(st)
        root = Path(str(st.get("task_root") or ""))
        try:
            prog = read_progress(root)
        except Exception:
            prog = {}
        steps = (prog.get("steps") or {}) if isinstance(prog, dict) else {}
        ids = [str(s.get("id")) for s in ((manifest or {}).get("steps") or [])
               if s.get("id") not in ("Start", "End")]
        if ids:
            return all(str((steps.get(i) or {}).get("status")) == "passed" for i in ids)
    return all_steps_passed(st)


def card_events(root) -> list[dict]:
    return [r for r in _jsonl_rows(Path(str(root or "")) / "五查运行台账.jsonl")
            if r.get("event") == "card"]


def valid_step_card(state: dict, root) -> tuple[bool, dict | str]:
    """有效步卡：当前步在办、发卡事件与状态 nonce 与发卡时间相符、未因重开失效。"""
    st = state or {}
    root = Path(str(root or ""))
    if not st.get("active"):
        return False, "批次不活动"
    if st.get("card_invalid"):
        return False, "批次释放或重开后未重发步骤卡"
    step = str(st.get("current_step") or "")
    nonce = str(st.get("nonce") or "")
    if not step or not nonce:
        return False, "缺当前步骤卡 nonce"
    try:
        prog = read_progress(root)
    except Exception:
        prog = {}
    rec = ((prog.get("steps") or {}).get(step) or {}) if isinstance(prog, dict) else {}
    status = str(rec.get("status") or "")
    if status != "current":
        return False, f"步 {step} 不是当前在办步（状态 {status or '无'}）；先 批次管理 发卡"
    hits = [
        r for r in card_events(root)
        if str(r.get("nonce") or "") == nonce
        and str(r.get("step") or "") == step
        and str(r.get("batch") or "") == str(st.get("batch") or "")
        and str(r.get("card_kind") or "步骤卡") == "步骤卡"
    ]
    if not hits:
        return False, "无有效步骤卡：五查运行台账无与当前步骤卡 nonce 相符的发卡事件；批次释放或重开后须重发卡再写"
    ev = hits[-1]
    issued = str(st.get("issued_at") or "")
    if issued and str(ev.get("ts") or "") and str(ev.get("ts")) != issued:
        return False, f"发卡事件时间 {ev.get('ts')} 与状态发卡时间 {issued} 不符；须重发卡"
    return True, ev


def early_write_card_problem(state: dict, target) -> str:
    """步骤卡时序：无有效步卡或早于发卡时间不写任务根。"""
    st = state or {}
    if not is_narrow_policy_state(st) or not st.get("active"):
        return ""
    root = Path(str(st.get("task_root") or ""))
    if not root.is_dir():
        return ""
    tgt = Path(str(target)).resolve()
    try:
        tgt.relative_to(root.resolve())
    except Exception:
        return ""
    if str(st.get("final_review_phase") or "") in ("过程末待审查", "过程末待修改", "过程末待复核"):
        return ""
    ok, info = valid_step_card(st, root)
    if not ok:
        return "步骤卡时序：写入拒；" + str(info)
    issued = str(st.get("issued_at") or "")[:16]
    from datetime import datetime as _dt
    now = _dt.now().strftime("%Y-%m-%d %H:%M")
    if issued and now < issued:
        return f"步骤卡时序：当前时间 {now} 早于发卡时间 {issued}；写入拒"
    return ""


def early_write_after_problem(state: dict, target, ts_full: str) -> str:
    """写入后查：写事件时间不得早于当前步发卡时间；无有效步卡也拦。"""
    st = state or {}
    if not is_narrow_policy_state(st) or not st.get("active"):
        return ""
    if str(st.get("final_review_phase") or "") in ("过程末待审查", "过程末待修改", "过程末待复核"):
        return ""
    if str(st.get("phase") or "") == "已通过":
        return ""
    root = Path(str(st.get("task_root") or ""))
    if not root.is_dir():
        return ""
    tgt = Path(str(target)).resolve()
    try:
        tgt.relative_to(root.resolve())
    except Exception:
        return ""
    ok, info = valid_step_card(st, root)
    if not ok:
        return "写入后查：步骤卡时序不过；" + str(info)
    ev = info if isinstance(info, dict) else {}
    card_full = str(ev.get("ts_full") or "")
    if card_full:
        if str(ts_full) < card_full:
            return f"写入后查：写事件时间 {ts_full} 早于发卡时间 {card_full}；属早写"
    else:
        card_min = str(ev.get("ts") or "")[:16]
        if card_min and str(ts_full)[:16] < card_min:
            return f"写入后查：写事件时间 {ts_full} 早于发卡时间 {card_min}；属早写"
    return ""


_READER_BAD_NAMES = ("甲", "乙", "丙", "丁", "外部读者", "读者A", "读者B", "匿名", "测试",
                     "甲方", "乙方", "待", "无", "AI", "Claude", "主笔", "缺口", "占位", "未派", "未读")


def reader_receipt_present(step_dir) -> bool:
    sd = Path(str(step_dir or ""))
    agg = sd / "读者回执.md"
    if not agg.is_file():
        return False
    rec: dict[str, str] = {}
    for t in parse_tables(read_text(agg)):
        hdr = [str(h).strip() for h in t["header"]]
        if any("项目名称" in h for h in hdr) and any("填写内容" in h for h in hdr):
            for _, cells in t["rows"]:
                k = _cell_of(cells, hdr, "项目名称")
                v = _cell_of(cells, hdr, "填写内容")
                if k:
                    rec[k] = v.strip()
    reader = str(rec.get("读者") or "").strip()
    if not reader or len(reader) < 2 or any(x in reader for x in _READER_BAD_NAMES):
        return False
    if not list(sd.glob("读者回执-R*.md")):
        return False
    return True


def reader_gap_authorized(state: dict) -> bool:
    st = state or {}
    root = Path(str(st.get("task_root") or ""))
    step = str(st.get("current_step") or "")
    sd = Path(str(st.get("step_dir") or ""))
    for r in _jsonl_rows(root / "确认事件.jsonl"):
        if r.get("event") != "confirm":
            continue
        if str(r.get("step") or "") != step:
            continue
        if str(r.get("kind") or "") != "exemption":
            continue
        sub = str(r.get("subtype") or "")
        note = str(r.get("note") or "") + str(r.get("target") or "")
        if not (sub == "reader_gap" or "读者缺口" in note or ("读者" in note and "缺口" in note)):
            continue
        if not str(r.get("confirmer") or "").strip():
            continue
        art = str(r.get("artifact") or "").strip()
        exp = str(r.get("artifact_fp") or "").strip()
        p = Path(art) if art else (sd / "路由卡.md")
        if not p.is_absolute():
            p = sd / p if (sd / p).is_file() else root / p
        if not p.is_file():
            continue
        cur = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
        if exp and cur == exp:
            return True
    return False


def reader_gate_problem(state: dict) -> str:
    st = state or {}
    if not is_narrow_policy_state(st):
        return ""
    step = str(st.get("current_step") or "")
    if step not in READER_GATE_STEPS:
        return ""
    sd = Path(str(st.get("step_dir") or ""))
    if reader_receipt_present(sd):
        return ""
    if reader_gap_authorized(st):
        return ""
    return (f"步 {step} 读者试读缺真读者：缺口登记只作记录，不能放行；"
            "须由确认人经 批次管理 确认 --kind reader_gap 登记豁免授权事件，"
            "目标绑阶段卡或关口展示件指纹后方可过步。")


def narrow_recheck_round(state: dict, *, final: bool = False) -> int:
    st = state or {}
    if final:
        return max(1, int(st.get("final_recheck_round") or 1))
    return max(1, int(st.get("recheck_round") or 1))


def narrow_receipt_path(state: dict, route: str, recheck_no, *, final: bool = False) -> Path:
    r = parse_route_id(route)
    n = max(1, int(recheck_no or 1))
    name = f"{r}-R{n + 1}-复核回执.md"
    if final:
        return Path(str((state or {}).get("task_root") or "")) / "过程末审核" / name
    return Path(str((state or {}).get("step_dir") or "")) / "审查回执" / name


def stage_rework_items_by_route(state: dict) -> dict[str, list[dict]]:
    st = state or {}
    items = st.get("rework_items") or cap_rework_items(st)
    out: dict[str, list[dict]] = {}
    for it in items or []:
        route = str(it.get("route") or "").upper()
        if route:
            out.setdefault(route, []).append(it)
    return out


def final_rework_items(state: dict) -> list[dict]:
    rp = final_review_receipt_path(state)
    if not rp.is_file():
        return []
    pr = parse_receipt_text(read_text(rp))
    items = []
    for mi in pr.get("must_fix_items") or []:
        fid = str(mi.get("id") or "").strip() or f"F{len(items) + 1}"
        items.append({"route": "F1", "finding_id": fid, "problem": mi.get("problem", "")})
    if not items and pr.get("conclusion") == "不合格":
        items = [{"route": "F1", "finding_id": "结论", "problem": "结论不合格"}]
    return items


def _narrow_one(state: dict, route: str, items: list[dict], recheck_no: int,
                *, final: bool = False) -> dict:
    st = state or {}
    route_u = route.upper()
    want_round = 1 if final else int(st.get("review_round") or 1)
    exp = narrow_receipt_path(st, route_u, recheck_no, final=final)
    out = {"route": route_u, "path": str(exp), "state": "missing",
           "problems": [], "uncleared": []}
    if not exp.is_file():
        out["problems"].append(f"必改复核回执未到：{exp}")
        return out
    pr = parse_receipt_text(read_text(exp))
    probs = receipt_problems(pr)
    if pr.get("class") != NARROW_REVIEW_CLASS:
        probs.append(f"回执类别应为{NARROW_REVIEW_CLASS}，现为{pr.get('class') or '空'}")
    if pr.get("round") and pr.get("round") != want_round:
        probs.append(f"回执轮次 R{pr.get('round')} 应为原轮次 R{want_round}")
    if pr.get("route") and pr.get("route").upper() != route_u:
        probs.append(f"回执路次 {pr.get('route')} 应为 {route_u}")
    cur_fp = deliverable_fp(st) if final else compute_snapshot_fp(st)
    rec_fp = str(pr.get("fingerprint") or "").strip().lower()[:8]
    if rec_fp and cur_fp and rec_fp != cur_fp.lower()[:8]:
        probs.append(f"回执被审件指纹 {rec_fp} 与现行指纹 {cur_fp} 不符（改后未复核或复核后改稿）")
    if int(pr.get("must_fix") or 0) > 0:
        probs.append("必改复核不新开必改项；新发现记建议或挂账")
    root = Path(str(st.get("task_root") or ""))
    agent = str(pr.get("agent_id") or "").strip()
    rows = review_ledger_rows(root)
    orig_agents = {
        str(x.get("agent_id") or "").strip()
        for x in rows
        if str(x.get("route") or "").upper() == route_u
        and int(x.get("round") or 0) == want_round
        and str(x.get("class") or "") != NARROW_REVIEW_CLASS
        and str(x.get("agent_id") or "").strip()
    }
    if agent and agent in orig_agents:
        probs.append("必改复核子代理不得与原审查子代理相同")
    done_rows = [r for r in subagent_ledger_rows(root) if r.get("event") == "done"]
    matched_done = [
        d for d in done_rows
        if agent and str(d.get("agent_id") or "").strip() == agent
        and str(d.get("route") or "").upper() == route_u
        and str(d.get("review_class") or "") == NARROW_REVIEW_CLASS
        and (d.get("round") in (None, "", want_round))
        and d.get("receipt") and same_receipt(d.get("receipt"), exp, root)
    ]
    if not matched_done:
        probs.append("无带 agent_id 的必改复核子代理 done 记录")
    matched_rev = [
        x for x in rows
        if str(x.get("class") or "") == NARROW_REVIEW_CLASS
        and str(x.get("route") or "").upper() == route_u
        and int(x.get("round") or 0) == want_round
        and str(x.get("agent_id") or "") == agent
        and x.get("receipt") and same_receipt(x.get("receipt"), exp, root)
    ]
    if not matched_rev:
        probs.append("审查台账缺必改复核行")
    items_seen = pr.get("check_items") or []
    for it in items:
        fid = str(it.get("finding_id") or it.get("id") or "").strip().upper()
        key = f"{route_u}-{fid}"
        match = None
        for ci in items_seen:
            blob = (str(ci.get("id") or "") + " " + str(ci.get("item") or "")).upper()
            if (fid and fid in blob) or key in blob:
                match = ci
                break
        if match is None:
            probs.append(f"必改复核核对项缺 {key}")
            continue
        res = str(match.get("result") or "").strip()
        if "未清零" in res or "未通过" in res or "不合格" in res:
            out["uncleared"].append(key)
        elif "已清零" not in res:
            probs.append(f"必改复核 {key} 结果须写已清零或未清零")
    if pr.get("conclusion") == "不合格" and not out["uncleared"]:
        out["uncleared"].append(f"{route_u} 结论不合格")
    if probs:
        out["state"] = "invalid"
        out["problems"] = probs
    elif out["uncleared"]:
        out["state"] = "uncleared"
    else:
        out["state"] = "cleared"
    return out


def narrow_recheck_closure(state: dict, *, final: bool = False) -> dict:
    st = state or {}
    if final:
        items = final_rework_items(st)
        routes = {"F1": items} if items else {}
        recheck_no = narrow_recheck_round(st, final=True)
    else:
        routes = stage_rework_items_by_route(st)
        recheck_no = narrow_recheck_round(st)
    per = [_narrow_one(st, r, its, recheck_no, final=final) for r, its in routes.items()]
    missing = [p for p in per if p["state"] == "missing"]
    invalid = [p for p in per if p["state"] == "invalid"]
    uncleared = [p for p in per if p["state"] == "uncleared"]
    closed = bool(per) and not missing and not invalid and not uncleared
    return {"closed": closed, "routes": per, "missing": missing,
            "invalid": invalid, "uncleared": uncleared, "recheck_no": recheck_no,
            "problems": [x for p in per for x in p["problems"]]}


def narrow_receipt_paths(state: dict, *, final: bool = False) -> set[str]:
    st = state or {}
    if final:
        routes = ["F1"]
        recheck_no = narrow_recheck_round(st, final=True)
    else:
        routes = list(stage_rework_items_by_route(st).keys())
        recheck_no = narrow_recheck_round(st)
    return {str(narrow_receipt_path(st, r, recheck_no, final=final).resolve())
            for r in routes}


def narrow_recheck_instruction(state: dict, prefix: str = "", *, final: bool = False) -> str:
    st = state or {}
    recheck_no = narrow_recheck_round(st, final=final)
    suffix = f"R{recheck_no + 1}"
    if final:
        route = str(final_review_spec().get("route") or "F1").upper()
        targets = deliverable_targets(st)
        target_text = "；".join(str(p) for p in targets) or str(st.get("task_root") or "")
        fp = deliverable_fp(st)
        routes = {route: final_rework_items(st)}
    else:
        target_text = str(st.get("step_dir") or "")
        fp = compute_snapshot_fp(st)
        routes = stage_rework_items_by_route(st)
    root = Path(str(st.get("task_root") or ""))
    work_item = str(st.get("work_item") or st.get("batch") or "")
    round_no = 1 if final else int(st.get("review_round") or 1)
    lines: list[str] = []
    if prefix:
        lines.append(prefix)
    for route_u, items in routes.items():
        if not items:
            continue
        receipt = narrow_receipt_path(st, route_u, recheck_no, final=final)
        keys = "、".join(f"{route_u}-{str(i.get('finding_id') or i.get('id') or '')}" for i in items)
        dispose = final_review_disposition_path(st) if final else str(rework_table_path(st.get("step_dir")) or "")
        lines += [
            f"必改复核调用：轮次 R{round_no}｜路次 {route_u}｜类别 {NARROW_REVIEW_CLASS}｜复核 {suffix}",
            "Agent 调用参数：",
            f'  description: "必改复核 {route_u} {suffix}"',
            '  subagent_type: "general-purpose"',
            "  prompt: |",
            "    模式: 单件",
            f"    类别: {NARROW_REVIEW_CLASS}",
            f"    轮次: R{round_no}",
            f"    路次: {route_u}",
            f"    任务根: {root}",
            f"    目标: {target_text}",
            f"    被审件指纹: {fp}",
            f"    回执: {receipt}",
            f"    任务: 工作项 {work_item}",
            "    独立: 是",
            f"    必改项: {keys}",
            f"    修改处置表: {dispose}",
            "",
            "只核上面必改项是否改到位与改后指纹，不重审全文、不新开必改项；核对项表每个必改项一行，"
            "编号写原必改编号，结果写 已清零 或 未清零；回执按 D-5-3 写全要素，类别栏写必改复核，"
            "轮次栏写原轮次，路次栏写原路次；agent_id 栏留空由子代理收工钩子回填；"
            "不得由原审查子代理承担。新发现记建议或挂账。",
        ]
    return "\n".join(lines)


def _final_evidence_event_problems(state: dict, rp: Path, dp: Path | None = None) -> list[str]:
    root = Path(str((state or {}).get("task_root") or ""))
    rows = _jsonl_rows(root / "取证事件.jsonl")
    probs: list[str] = []
    if rp.is_file():
        fp = sha8(rp)
        hit = any(
            str(r.get("event") or "") == "final_review_receipt"
            and str(r.get("file") or "").replace("\\", "/").endswith("过程末审核/F1-R1-审核回执.md")
            and str(r.get("fp") or "") == fp
            for r in rows
        )
        if not hit:
            probs.append("过程末审核回执未入取证事件或指纹不符")
    if dp is not None and dp.is_file():
        fp = sha8(dp)
        hit = any(
            str(r.get("event") or "") in ("write", "final_review_disposition")
            and str(r.get("file") or "").replace("\\", "/").endswith("过程末审核/过程末修改处置表.md")
            and str(r.get("fp") or "") == fp
            for r in rows
        )
        if not hit:
            probs.append("过程末修改处置表未入取证事件或指纹不符")
    return probs


def final_review_closure(state: dict) -> dict:
    """核过程末文档质量审核是否闭合。旧口径不要求过程末审核。"""
    res = {"required": False, "closed": True, "phase": str((state or {}).get("final_review_phase") or ""),
           "problems": [], "receipt": "", "conclusion": "", "must_fix": 0}
    if not final_review_required(state):
        return res
    res["required"] = True
    rp = final_review_receipt_path(state)
    res["receipt"] = str(rp)
    phase = str((state or {}).get("final_review_phase") or "")
    if phase in ("", "未开始"):
        res["closed"] = False
        res["problems"].append("过程末文档质量审核未开始")
        return res
    if not rp.is_file():
        res["closed"] = False
        res["problems"].append("过程末审核回执未到")
        return res
    pr = parse_receipt_text(read_text(rp))
    probs = receipt_problems(pr)
    spec = final_review_spec()
    want_cls = str(spec.get("class") or QUALITY_REVIEW_CLASS)
    want_route = str(spec.get("route") or "F1").upper()
    want_round = int(spec.get("round") or 1)
    if pr.get("class") and pr["class"] != want_cls:
        probs.append(f"回执类别 {pr['class']} 与过程末审核 {want_cls} 不符")
    if pr.get("route") and pr["route"].upper() != want_route:
        probs.append(f"回执路次 {pr['route']} 与过程末审核 {want_route} 不符")
    if pr.get("round") and pr["round"] != want_round:
        probs.append(f"回执轮次 R{pr['round']} 与过程末审核 R{want_round} 不符")
    root = Path(str((state or {}).get("task_root") or ""))
    if pr.get("agent_id"):
        rev_ok = any(
            str(x.get("route") or "").upper() == want_route
            and int(x.get("round") or 0) == want_round
            and str(x.get("agent_id") or "") == str(pr.get("agent_id"))
            for x in review_ledger_rows(root)
        )
        if not rev_ok:
            probs.append("审查台账缺过程末审核 F1 路 R1 轮行")
        done_ok = any(
            str(d.get("route") or "").upper() == want_route
            and str(d.get("agent_id") or "") == str(pr.get("agent_id"))
            and d.get("round") in (None, "", want_round)
            for d in subagent_ledger_rows(root)
            if d.get("event") == "done"
        )
        if not done_ok:
            probs.append("子代理台账缺过程末审核 done 记录")
    res.update(conclusion=pr.get("conclusion", ""), must_fix=pr.get("must_fix", 0))
    if is_model_40(state):
        probs.extend(_final_evidence_event_problems(state, rp))
    if probs:
        res["closed"] = False
        res["problems"].extend(probs)
        return res
    cur_fp = deliverable_fp(state)
    if not cur_fp:
        res["closed"] = False
        res["problems"].append("缺整份交付文档或交付文档指纹为空，过程末审核不能闭合")
        return res
    rec_fp = str(pr.get("fingerprint") or "").strip().lower()[:8]
    if not rec_fp:
        res["closed"] = False
        res["problems"].append("过程末审核回执缺被审件指纹")
        return res
    if pr.get("conclusion") == "合格" and int(pr.get("must_fix") or 0) == 0:
        if rec_fp != cur_fp.lower()[:8]:
            res["closed"] = False
            res["problems"].append(
                f"回执被审件指纹 {rec_fp} 与现行整份交付文档指纹 {cur_fp.lower()[:8]} 不符（回执过期）")
            return res
        res["closed"] = True
        return res
    dp = final_review_disposition_path(state)
    if not dp.is_file() or dp.stat().st_size == 0:
        res["closed"] = False
        res["problems"].append("过程末审核有必改项或结论不合格，缺过程末修改处置表")
        return res
    if rec_fp == cur_fp.lower()[:8]:
        res["closed"] = False
        res["problems"].append("过程末审核后交付文档指纹未变化，未见按回执修改")
        return res
    items = list(pr.get("must_fix_items") or [])
    if not items:
        items = [{"id": "结论", "finding_id": "结论", "route": "F1",
                  "problem": "结论不合格"}]
    errs = _final_disposition_problems(dp, items, rec_fp, cur_fp)
    if errs:
        res["closed"] = False
        res["problems"].extend(errs)
        return res
    if is_model_40(state):
        ev = _final_evidence_event_problems(state, rp, dp)
        if ev:
            res["closed"] = False
            res["problems"].extend(ev)
            return res
        res["disposition_ok"] = True
        rc = narrow_recheck_closure(state, final=True)
        if rc["closed"]:
            res["closed"] = True
            return res
        res["closed"] = False
        res["recheck_pending"] = [p["route"] for p in rc["missing"]]
        res["recheck_invalid"] = [x for p in rc["invalid"] for x in p["problems"]]
        res["recheck_uncleared"] = [x for p in rc["uncleared"] for x in p["uncleared"]]
        res["problems"].extend(rc["problems"] or ["过程末必改复核未闭合"])
        return res
    res["closed"] = True
    return res


def _final_disposition_problems(path: Path, items: list[dict],
                                rec_fp: str, cur_fp: str) -> list[str]:
    """核过程末修改处置表：固定列、逐条覆盖必改项、处置与证据可核、载明指纹变化。"""
    errs: list[str] = []
    text = read_text(path)
    tbl = _find_rework_table(text)
    if tbl is None:
        return ["过程末修改处置表缺固定表头（编号、来源路次、问题、处置、证据位置）"]
    hdr = [str(h).strip() for h in tbl["header"]]
    for need in ("编号", "来源路次", "问题", "处置", "证据位置"):
        if not any(need in h for h in hdr):
            errs.append(f"过程末修改处置表缺列：{need}")
    rows = []
    for ln, cells in tbl["rows"]:
        if not any(str(c).strip() for c in cells):
            continue
        rows.append({
            "line": ln,
            "no": _cell_of(cells, hdr, "编号"),
            "route": _cell_of(cells, hdr, "来源路次", "路次", "来源"),
            "problem": _cell_of(cells, hdr, "问题"),
            "fix": _cell_of(cells, hdr, "处置", "修改"),
            "evidence": _cell_of(cells, hdr, "证据位置", "证据"),
        })
    if not rows:
        errs.append("过程末修改处置表没有数据行")
    for it in items:
        route = str(it.get("route") or "F1").upper()
        fid = str(it.get("finding_id") or it.get("id") or "").upper()
        key = f"{route}-{fid}"
        match = None
        for row in rows:
            no = str(row.get("no") or "").strip().upper()
            rroute = str(row.get("route") or "").strip().upper()
            if no == key:
                match = row
                break
            if fid and no == fid and (not rroute or rroute == route):
                match = row
                break
            if fid == "结论" and ("结论" in no or "结论" in str(row.get("problem") or "")):
                match = row
                break
        if match is None:
            errs.append(f"过程末修改处置表缺必改项 {key} 的处置行")
            continue
        fix = str(match.get("fix") or "").strip()
        ev = str(match.get("evidence") or "").strip()
        if not fix or _REWORK_PLACEHOLDER.search(fix) or len(fix) < 3 or fix in _EMPTY_FIX_WORDS:
            errs.append(f"过程末修改处置表第 {match['line']} 行 {key} 缺可核处置")
        if (not ev or _REWORK_PLACEHOLDER.search(ev)
                or not re.search(r"(\d|\.md|\.py|行|段|节|步|产出|模板|范例|条|处)", ev)):
            errs.append(f"过程末修改处置表第 {match['line']} 行 {key} 证据位置缺可核指向")
    low = text.lower()
    if not rec_fp or rec_fp.lower() not in low:
        errs.append(f"过程末修改处置表未载明修改前指纹 {rec_fp or '空'}")
    if not cur_fp or cur_fp.lower() not in low:
        errs.append(f"过程末修改处置表未载明修改后指纹 {cur_fp or '空'}")
    return errs


def final_review_problem(state: dict | None) -> str:
    res = final_review_closure(state or {})
    if res.get("closed"):
        return ""
    return "；".join(res.get("problems") or []) or "过程末文档质量审核未闭合"


def all_steps_passed(state: dict, manifest: dict | None = None) -> bool:
    root = Path(str((state or {}).get("task_root") or ""))
    try:
        prog = read_progress(root)
    except Exception:
        prog = {}
    steps = (prog.get("steps") or {}) if isinstance(prog, dict) else {}
    mp = Path(str((state or {}).get("manifest") or ""))
    if manifest is None and mp.is_file():
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            manifest = {}
    ids = [str(s.get("id")) for s in ((manifest or {}).get("steps") or [])
           if s.get("id") not in ("Start", "End")]
    if ids and steps:
        return all(str((steps.get(sid) or {}).get("status")) == "passed" for sid in ids)
    if not steps:
        return False
    return all(str(rec.get("status")) == "passed" for rec in steps.values())


def review_card_problem(state: dict, card_text: str) -> str:
    """步骤卡首部审查预告栏按等级核文案；旧批核旧文案。"""
    text = str(card_text or "")
    if uses_quality_policy(state):
        classes = stage_review_classes(state)
        script = script_review_required(state)
        if not classes:
            want = ("本阶段产出不设阶段独立审查，将接受基于脚本的规则复核" if script
                    else "本阶段产出不设阶段独立审查")
        elif classes == [RULE_REVIEW_CLASS]:
            want = "本阶段产出将接受基于语义的规则复核"
        elif classes == [RULE_REVIEW_CLASS, PROCESS_REVIEW_CLASS]:
            want = "本阶段产出将接受基于语义的规则复核与过程质量审核两类独立审核"
        else:
            want = "本阶段产出将接受基于语义的规则复核、过程质量审核与文档质量审核三类独立审核"
        if want not in text:
            return f"路由卡审查栏缺本等级文案「{want}」"
        if script and "基于脚本的规则复核" not in text:
            return "路由卡审查栏缺基于脚本的规则复核预告"
        if "第七阶段末将做文档质量审核一轮" not in text:
            return "路由卡审查栏缺第七阶段末文档质量审核预告"
        return ""
    if not any(k in text for k in ("本步产出将接受独立审查", "本步产出不设独立审查",
                                    "本阶段产出将接受独立审查", "本阶段产出不设独立审查")):
        return "路由卡缺审查栏（5.8）"
    return ""
PROCESS_NAMES = ("路由卡.md", "停点动作清单.md", "停点卡.md", "生成说明.md",
                 "修订说明.md", "修改处置表.md")
PROCESS_DIR_PARTS = ("读据快照", "临时", "审查回执", "执行单回执", "旧稿")
EMPTY_EVIDENCE = {"", "已查", "无问题", "无", "无异常", "已核对", "—", "-", "/", "见上", "同上"}
VIEW_RULE_ID = "03"


def is_v3(state) -> bool:
    return str((state or {}).get("model_version") or "") in ("3.0", "4.0")


# ---------------------------------------------------------------- 文件分类

def is_process_name(name: str) -> bool:
    n = str(name or "").strip()
    if n in PROCESS_NAMES:
        return True
    if n.startswith(("研读记录", "审查拆分方案", "审查台账", "修改处置表", "执行单回执")):
        return True
    if "审查回执" in n or "执行单回执" in n:
        return True
    return False


def formal_outputs(step_dir: Path) -> list[Path]:
    """本步正式产出：步目录里除过程件与过程目录以外的 md 文件。"""
    step_dir = Path(step_dir)
    if not step_dir.is_dir():
        return []
    out: list[Path] = []
    for p in sorted(step_dir.rglob("*.md")):
        rel = p.relative_to(step_dir)
        if any(part in PROCESS_DIR_PARTS for part in rel.parts[:-1]):
            continue
        if is_process_name(p.name) or p.name.startswith("D-"):
            continue
        out.append(p)
    return out


def is_formal_output(target: Path, step_dir: Path) -> bool:
    try:
        rel = Path(target).resolve().relative_to(Path(step_dir).resolve())
    except ValueError:
        return False
    if any(part in PROCESS_DIR_PARTS for part in rel.parts[:-1]):
        return False
    return not is_process_name(Path(target).name)


def is_review_protected(target: Path) -> bool:
    """审查回执路径、过程末审核回执、审查台账与子代理台账只由审查子代理与钩子写。"""
    parts = set(Path(target).parts)
    if "过程末审核" in parts:
        return Path(target).name != "过程末修改处置表.md"
    if "审查回执" in parts:
        return True
    n = Path(target).name
    if "审查回执" in n or "审核回执" in n:
        return True
    if n.startswith("审查台账") or n == "子代理台账.jsonl":
        return True
    return False


def is_view_mode(state) -> bool:
    """模型 3.0 视图模式：开工新批置 rule_views；旧批与回归夹具不设时不走视图强制。"""
    return bool((state or {}).get("rule_views"))


def is_main_exec_receipt(target: Path, step_dir: Path | None = None) -> bool:
    """主笔执行单回执：步骤目录/执行单回执/<视图号>-回执.md。"""
    p = Path(target).resolve()
    sd = Path(step_dir).resolve() if step_dir else None
    if sd is None:
        return False
    try:
        rel = p.relative_to(sd)
    except ValueError:
        return False
    if len(rel.parts) != 2 or rel.parts[0] != "执行单回执":
        return False
    m = re.match(r"^(\d{2}-[A-Za-z][A-Za-z0-9]*)-回执\.md$", rel.parts[1])
    if not m:
        return False
    vid = m.group(1)
    return 规则集视图.get_view(vid[:2], vid) is not None


def main_exec_receipt_path(state: dict, view_id: str) -> Path:
    step_dir = Path(str((state or {}).get("step_dir") or ""))
    return step_dir / "执行单回执" / f"{str(view_id).strip()}-回执.md"


def execution_receipt_path(state: dict, route: str, round_no) -> Path:
    step_dir = Path(str((state or {}).get("step_dir") or ""))
    return step_dir / "审查回执" / f"{parse_route_id(route)}-R{int(round_no or 1)}-执行单回执.md"


def route_view_ids(row: dict) -> list[str]:
    return 规则集视图.extract_view_ids(str((row or {}).get("criteria") or ""))


# ---------------------------------------------------------------- 读迹闸

def _to_int(v):
    if isinstance(v, int):
        return v
    m = re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else None


def load_manifest(state: dict) -> dict:
    raw = str((state or {}).get("manifest") or "").strip()
    if not raw:
        return {}
    root = Path(str((state or {}).get("task_root") or ""))
    p = Path(raw)
    if not p.is_absolute():
        p = root / raw
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}


def step_of(state: dict, manifest: dict | None = None) -> dict:
    m = manifest if manifest is not None else load_manifest(state)
    sid = str((state or {}).get("current_step") or "")
    for s in m.get("steps") or []:
        if str(s.get("id")) == sid:
            return s
    return {}


def required_readings(state: dict, manifest: dict | None = None) -> list[dict]:
    step = step_of(state, manifest)
    out: list[dict] = []
    for r in step.get("required_reading") or []:
        if isinstance(r, dict):
            out.append({
                "kind": str(r.get("kind") or "依据"),
                "path": str(r.get("path") or ""),
                "start": _to_int(r.get("start")),
                "end": _to_int(r.get("end")),
                "purpose": str(r.get("purpose") or ""),
            })
        elif isinstance(r, str):
            m = re.match(r"^(.*?)\s*[:：]\s*(\d+)\s*[-—~]\s*(\d+)$", r.strip())
            if m:
                out.append({"kind": "依据", "path": m.group(1).strip(),
                            "start": int(m.group(2)), "end": int(m.group(3)),
                            "purpose": ""})
    return out


def read_events(task_root) -> list[dict]:
    p = Path(str(task_root or "")) / "取证事件.jsonl"
    if not p.is_file():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "read":
            out.append(rec)
    return out


def _abs_candidates(raw, task_root: Path) -> set[str]:
    raw = str(raw or "").strip().strip("`")
    if not raw:
        return set()
    q = Path(raw)
    cands = []
    if q.is_absolute():
        cands.append(q)
    else:
        for base in (task_root, ROOT, Path.cwd()):
            try:
                cands.append(Path(base) / raw)
            except Exception:
                continue
    out = set()
    for c in cands:
        try:
            out.add(os.path.normcase(str(Path(c).resolve())))
        except Exception:
            out.add(os.path.normcase(str(c)))
    return out


def _current_file_fp(path_text: str, task_root: Path) -> str:
    """当前源文件指纹；文件不在时回空，读据跨阶段复用只认指纹相同的旧读事件。"""
    for cand in _abs_candidates(path_text, task_root):
        p = Path(cand)
        if p.is_file():
            try:
                return sha8(p)
            except Exception:
                continue
    return ""


def same_file(a: str, b: str, task_root: Path) -> bool:
    ca = _abs_candidates(a, task_root)
    cb = _abs_candidates(b, task_root)
    if ca & cb:
        return True
    sa = str(a or "").replace("\\", "/").lstrip("/")
    sb = str(b or "").replace("\\", "/").lstrip("/")
    if re.match(r"^[A-Za-z]:/", sa):
        sa = sa[2:]
    if re.match(r"^[A-Za-z]:/", sb):
        sb = sb[2:]
    return bool(sa and sb and (sa.endswith("/" + sb) or sb.endswith("/" + sa)))


def _intervals(events: list[dict]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for e in events:
        lines = e.get("lines")
        if isinstance(lines, list) and len(lines) == 2:
            try:
                a, b = int(lines[0]), int(lines[1])
            except Exception:
                continue
            if a > b:
                a, b = b, a
            out.append((a, b))
    return out


def _gaps(intervals: list[tuple[int, int]], start: int, end: int) -> list[tuple[int, int]]:
    if start is None or end is None:
        return []
    if start > end:
        start, end = end, start
    cur = start
    gaps: list[tuple[int, int]] = []
    for a, b in sorted(intervals):
        if b < cur:
            continue
        if a > cur:
            gaps.append((cur, min(a - 1, end)))
        cur = max(cur, b + 1)
        if cur > end:
            break
    if cur <= end:
        gaps.append((cur, end))
    return gaps


def find_research_notes(step_dir: Path) -> list[Path]:
    step_dir = Path(step_dir)
    if not step_dir.is_dir():
        return []
    return sorted(p for p in step_dir.glob("研读记录*.md") if p.is_file())


def research_note_problem(notes: list[Path]) -> str:
    """研读记录须有读据表（表头含文件路径/行段与 read_id，模板 D-5-1）。"""
    if not notes:
        return "缺研读记录（研读记录*.md；模板 D-5-1）"
    text = "\n".join(read_text(p) for p in notes)
    has_table = False
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        rid_col = next((h for h in hdr if "read_id" in h.lower() or "读迹" in h), "")
        if not rid_col:
            continue
        if not any(("文件路径" in h or "依据" in h or "行段" in h) for h in hdr):
            continue
        rows = [cells for _, cells in t["rows"] if any(str(c).strip() for c in cells)]
        if not rows:
            continue
        has_table = True
        for cells in rows:
            if not row_get(cells, hdr, rid_col).strip().strip("`"):
                return "研读记录读据表有行缺 read_id"
    if not has_table:
        return "研读记录缺读据表（表头须含 文件路径、行段 与 read_id；模板 D-5-1）"
    return ""


def check_read_gate(state: dict, manifest: dict | None = None) -> dict:
    """核必读依据读迹与研读记录 read_id。"""
    root = Path(str(state.get("task_root") or ""))
    step_dir = Path(str(state.get("step_dir") or ""))
    step_id = str(state.get("current_step") or "")
    reqs = required_readings(state, manifest)
    # 读迹门槛取本步路由卡的发卡时间；无卡时回落批次状态。重开或发下一步卡不改前步卡面时间，
    # 前步读迹不因批次 issued_at 变化而被判过期。
    issued = ""
    card_p = step_dir / "路由卡.md"
    if card_p.is_file():
        m = re.search(r"发卡时间\s*\|\s*([0-9:\- ]+)", read_text(card_p))
        if m:
            issued = m.group(1).strip()[:16]
    if not issued:
        issued = str(state.get("issued_at") or "")[:16]
    step_events: list[dict] = []
    other_events: list[dict] = []
    for e in read_events(root):
        if not str(e.get("read_id") or "").strip():
            continue
        if str(e.get("step")) == step_id:
            ts = str(e.get("ts") or "")[:16]
            if issued and ts and ts < issued:
                continue
            step_events.append(e)
        else:
            other_events.append(e)
    notes = find_research_notes(step_dir)
    note_problem = research_note_problem(notes)
    note_text = "\n".join(read_text(p) for p in notes) if notes else ""
    missing: list[dict] = []
    covered_ids: list[str] = []
    for r in reqs:
        if not r["path"] or r["start"] is None or r["end"] is None:
            missing.append({**r, "reason": "必读依据缺路径或行段", "gaps": [], "read_ids": []})
            continue
        cur_fp = _current_file_fp(r["path"], root)
        reuse = [e for e in other_events
                 if same_file(e.get("file", ""), r["path"], root)
                 and cur_fp and str(e.get("fp") or "").lower() == cur_fp.lower()]
        matching = [e for e in step_events + reuse
                    if same_file(e.get("file", ""), r["path"], root)]
        gaps = _gaps(_intervals(matching), r["start"], r["end"])
        if gaps:
            missing.append({**r, "reason": "无读迹" if not matching else "未读全",
                            "gaps": gaps, "read_ids": []})
            continue
        rids: list[str] = []
        for e in matching:
            for a, b in _intervals([e]):
                if b >= r["start"] and a <= r["end"]:
                    rid = str(e.get("read_id") or "").strip()
                    if rid and rid not in rids:
                        rids.append(rid)
        covered_ids.extend(rids)
        if note_problem:
            missing.append({**r, "reason": "研读记录未过：" + note_problem,
                            "gaps": [], "read_ids": rids})
        elif rids and not any(rid in note_text for rid in rids):
            missing.append({**r, "reason": "研读记录未列 read_id",
                            "gaps": [], "read_ids": rids})
    ok = bool(not missing and not note_problem)
    return {"ok": ok, "missing": missing, "note_problem": note_problem,
            "read_ids": sorted(set(covered_ids))}


def format_read_missing(res: dict) -> str:
    lines: list[str] = []
    if res.get("note_problem"):
        lines.append("- 研读记录：" + res["note_problem"])
    for m in res.get("missing") or []:
        desc = (f"- {m.get('kind', '依据')} `{m.get('path', '')}` "
                f"行 {m.get('start', '')}-{m.get('end', '')}（{m.get('purpose', '')}）："
                f"{m.get('reason', '')}")
        if m.get("gaps"):
            desc += "，缺行段 " + "、".join(f"{a}-{b}" for a, b in m["gaps"])
        if m.get("read_ids"):
            desc += "，已有 read_id " + "、".join(m["read_ids"])
        lines.append(desc)
    return "\n".join(lines) or "- 必读依据已读全"


def read_requirements_summary(state: dict, manifest: dict | None = None) -> list[dict]:
    root = Path(str(state.get("task_root") or ""))
    step_id = str(state.get("current_step") or "")
    reqs = required_readings(state, manifest)
    step_events = [e for e in read_events(root)
                   if str(e.get("step")) == step_id and str(e.get("read_id") or "").strip()]
    other_events = [e for e in read_events(root)
                    if str(e.get("step")) != step_id and str(e.get("read_id") or "").strip()]
    out: list[dict] = []
    for r in reqs:
        rids: list[str] = []
        cur_fp = _current_file_fp(r["path"], root)
        reuse = [e for e in other_events
                 if same_file(e.get("file", ""), r["path"], root)
                 and cur_fp and str(e.get("fp") or "").lower() == cur_fp.lower()]
        for e in step_events + reuse:
            if not same_file(e.get("file", ""), r["path"], root):
                continue
            for a, b in _intervals([e]):
                if (r["start"] is not None and r["end"] is not None
                        and b >= r["start"] and a <= r["end"]):
                    rids.append(str(e.get("read_id")))
        out.append({"kind": r["kind"], "path": r["path"], "start": r["start"],
                    "end": r["end"], "purpose": r["purpose"],
                    "read_ids": sorted(set(rids)), "done": bool(rids)})
    return out


# ---------------------------------------------------------------- 审查拆分方案

def parse_round(v):
    m = re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else None


def parse_route_id(v) -> str:
    s = str(v or "").strip().strip("`").strip()
    if not s:
        return ""
    return s.split()[0].upper()


def review_plan_path(state: dict) -> Path | None:
    step_dir = Path(str(state.get("step_dir") or ""))
    root = Path(str(state.get("task_root") or ""))
    raw = str(state.get("review_plan") or "").strip()
    cands: list[Path] = []
    if raw:
        p = Path(raw)
        if p.is_absolute():
            cands.append(p)
        else:
            cands += [step_dir / raw, root / raw, ROOT / raw]
    cands.append(step_dir / "审查拆分方案.md")
    cands += sorted(step_dir.glob("审查拆分方案*.md"))
    for p in cands:
        if p.is_file():
            return p
    return None


def parse_review_plan(state: dict, path: Path | None = None) -> dict:
    p = path or review_plan_path(state)
    res: dict = {"path": p, "routes": [], "coverage": [], "errors": [], "text": ""}
    if p is None or not p.is_file():
        res["errors"].append("缺审查拆分方案（模板 D-5-5）")
        return res
    text = read_text(p)
    res["text"] = text
    route_table = None
    coverage_table = None
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if (any("路次" in h for h in hdr) and any("类别" in h for h in hdr)
                and any("回执" in h for h in hdr)):
            route_table = route_table or t
        elif any("覆盖路次" in h for h in hdr):
            coverage_table = coverage_table or t
    if route_table is None:
        res["errors"].append("拆分方案缺路由表（表头须含 路次、类别、回执路径）")
        return res
    hdr = [str(h).strip() for h in route_table["header"]]

    def idx(*keys):
        for i, h in enumerate(hdr):
            if any(k in h for k in keys):
                return i
        return -1

    i_route = idx("路次")
    i_class = idx("类别")
    i_round = idx("轮次")
    i_range = idx("输入行段", "读入行段", "范围与输入行段")
    i_crit = idx("判据")
    i_checks = idx("检查项数", "检查项")
    i_receipt = idx("回执路径", "回执")
    for _, cells in route_table["rows"]:
        if not any(str(c).strip() for c in cells):
            continue

        def cell(i):
            return str(cells[i]).strip().strip("`") if 0 <= i < len(cells) else ""

        raw_class = cell(i_class)
        if "规则" in raw_class:
            cls = RULE_REVIEW_CLASS
        elif "过程" in raw_class:
            cls = PROCESS_REVIEW_CLASS
        elif "质量" in raw_class:
            cls = QUALITY_REVIEW_CLASS
        else:
            cls = ""
        m = re.search(r"\d+", cell(i_checks))
        crit_cell = cell(i_crit)
        res["routes"].append({
            "route": parse_route_id(cell(i_route)),
            "class": cls,
            "raw_class": raw_class,
            "round": parse_round(cell(i_round)) if i_round >= 0 else None,
            "ranges": cell(i_range),
            "criteria": crit_cell,
            "view_ids": 规则集视图.extract_view_ids(crit_cell),
            "action_ids": 规则集视图.extract_action_ids(crit_cell),
            "checks": int(m.group(0)) if m else None,
            "receipt": cell(i_receipt),
        })
    if coverage_table is not None:
        chdr = [str(h).strip() for h in coverage_table["header"]]
        j_routes = next((i for i, h in enumerate(chdr) if "覆盖路次" in h), 1)
        for _, cells in coverage_table["rows"]:
            if not any(str(c).strip() for c in cells):
                continue
            item = str(cells[0]).strip() if cells else ""
            rts = str(cells[j_routes]).strip() if j_routes < len(cells) else ""
            if item:
                res["coverage"].append({"item": item, "routes": rts})
    return res


def _norm_name(s: str) -> str:
    return re.sub(r"[\s（）()、，,。：:;；]", "", str(s or ""))


def _validate_view_plan(info: dict) -> list[str]:
    """模型 3.0 视图模式：过程审查路须用规则集视图与动作编号，核条数、上限与必查覆盖。"""
    errs: list[str] = []
    r = 规则集视图.parse_rule_set(VIEW_RULE_ID)
    if r.get("errors"):
        errs.extend(f"规则集 03 视图解析未过：{e}" for e in r["errors"])
        return errs
    routes = info.get("routes") or []
    proc_routes = [x for x in routes if x.get("class") == "过程符合性审查"]
    if not proc_routes:
        return errs
    # 必查动作：跳过条件标「每轮都要查」且仍留在过程审查视图里的过程角色动作
    in_views: set[str] = set()
    for vv in (r.get("views") or {}).values():
        if vv.get("role") == 规则集视图.PROCESS_ROLE:
            in_views.update(vv.get("action_ids") or [])
    required: set[str] = set()
    for aid in r.get("action_order") or []:
        a = r["actions"][aid]
        if (aid in in_views and a.get("role") == 规则集视图.PROCESS_ROLE
                and "每轮都要查" in str(a.get("skip") or "")):
            required.add(aid)
    covered: set[str] = set()
    for row in proc_routes:
        route = row.get("route") or "?"
        crit = str(row.get("criteria") or "").strip()
        if not crit:
            errs.append(f"路 {route} 判据栏为空；须写视图号、动作编号与条款")
            continue
        vids = list(row.get("view_ids") or [])
        if not vids:
            errs.append(f"路 {route} 判据栏缺视图号；如 03-P1")
            continue
        if len(vids) != 1:
            errs.append(f"路 {route} 判据栏须写一个视图号，实为 {'、'.join(vids)}")
        row_actions: set[str] = set()
        for vid in vids:
            v = (r.get("views") or {}).get(vid)
            if v is None:
                errs.append(f"路 {route} 视图号不存在：{vid}")
                continue
            if v.get("role") == 规则集视图.RULE_CHECK_ROLE:
                errs.append(f"路 {route} 不能用规则核对视图 {vid}")
                continue
            if v.get("role") != 规则集视图.PROCESS_ROLE:
                errs.append(f"路 {route} 视图 {vid} 的角色 {v.get('role')} 与过程符合性审查不符")
            n = len(v.get("action_ids") or [])
            row_actions.update(v.get("action_ids") or [])
            covered.update(v.get("action_ids") or [])
            if row.get("checks") is not None and int(row["checks"]) != n:
                errs.append(f"路 {route} 检查项数 {row['checks']} 与视图 {vid} 动作数 {n} 不符")
            if row.get("checks") is not None and int(row["checks"]) > 规则集视图.PROCESS_MAX:
                errs.append(f"路 {route} 检查项数 {row['checks']} 超过过程审查上限 {规则集视图.PROCESS_MAX}")
        aids = list(row.get("action_ids") or [])
        if not aids:
            errs.append(f"路 {route} 判据栏缺动作编号；如 03-11")
        for aid in aids:
            if aid not in (r.get("actions") or {}):
                errs.append(f"路 {route} 动作编号不存在：{aid}")
            elif aid not in row_actions:
                errs.append(f"路 {route} 动作编号 {aid} 不在视图 {'、'.join(vids)} 的动作表里")
    missing = sorted(required - covered, key=lambda x: r["actions"][x]["no"])
    if missing:
        errs.append("过程审查必查动作未覆盖：" + "、".join(missing))
    return errs


def _validate_rule_views(state: dict, routes: list[dict]) -> list[str]:
    """规则复核路校验：按视图分路核视图、动作集、条数与路次（一路一视图，路次与视图对应）。"""
    errs: list[str] = []
    step_id = str(state.get("current_step") or "")
    plan = rule_review_route_plan_for_step(step_id, state=state)
    exp_by_route = {str(g.get("route") or "").upper(): [str(v) for v in (g.get("views") or [])]
                    for g in plan}
    seen: set[str] = set()
    for r in routes:
        if r.get("class") != RULE_REVIEW_CLASS:
            continue
        route = str(r.get("route") or "").upper()
        if route not in exp_by_route:
            errs.append(f"路 {r.get('route')} 不是本步规则复核路；应为 {'、'.join(exp_by_route) or '无'}")
            continue
        seen.add(route)
        want = exp_by_route[route]
        vids = [str(x) for x in (r.get("view_ids") or [])]
        if sorted(set(vids)) != sorted(set(want)):
            errs.append(f"路 {r.get('route')} 规则复核视图应为 {'、'.join(want)}，实为 {'、'.join(vids) or '空'}")
            continue
        total = 0
        allowed: set[str] = set()
        all_actions: set[str] = set()
        for vid in want:
            rset = 规则集视图.parse_rule_set(str(vid)[:2])
            if rset.get("errors"):
                errs.extend(f"规则集 {str(vid)[:2]} 视图解析未过：{e}" for e in rset["errors"])
            vv = (rset.get("views") or {}).get(vid)
            if vv is None:
                errs.append(f"路 {r.get('route')} 视图号不存在：{vid}")
                continue
            if vv.get("role") != 规则集视图.RULE_CHECK_ROLE:
                errs.append(f"路 {r.get('route')} 视图 {vid} 角色 {vv.get('role')} 不是规则核对者")
            aids = set(vv.get("action_ids") or [])
            total += len(aids)
            allowed |= aids
            all_actions |= set((rset.get("actions") or {}).keys())
        if r.get("checks") is not None and int(r["checks"]) != total:
            errs.append(f"路 {r.get('route')} 检查项数 {r['checks']} 与视图动作数 {total} 不符")
        for aid in (r.get("action_ids") or []):
            if aid not in all_actions:
                errs.append(f"路 {r.get('route')} 动作编号不存在：{aid}")
            elif aid not in allowed:
                errs.append(f"路 {r.get('route')} 动作编号 {aid} 不在该视图动作表里")
    if uses_quality_policy(state) and RULE_REVIEW_CLASS in stage_review_classes(state):
        for route in exp_by_route:
            if route not in seen:
                errs.append(f"第 {step_id} 步规则复核路 {route} 缺一路；按 D-5-5 补规则复核路")
    return errs

def validate_review_plan(state: dict, plan_info: dict | None = None,
                         manifest: dict | None = None,
                         require_coverage: bool = True) -> list[str]:
    info = plan_info if plan_info is not None else parse_review_plan(state)
    errors = list(info.get("errors") or [])
    routes = info.get("routes") or []
    if is_view_mode(state) or any((r.get("view_ids") or []) for r in routes):
        errors.extend(_validate_view_plan(info))
    errors.extend(_validate_rule_views(state, routes))
    if not routes:
        if not errors:
            errors.append("拆分方案没有路由行")
        return errors
    ids = [r["route"] for r in routes]
    if any(not x for x in ids):
        errors.append("拆分方案有路次为空的行")
    dups = sorted({x for x in ids if x and ids.count(x) > 1})
    if dups:
        errors.append("路次重复：" + "、".join(dups))
    for r in routes:
        if not r["class"]:
            errors.append(f"路 {r['route']} 缺类别（规则复核、过程符合性审查或文档质量审查）")
        if r["checks"] is None:
            errors.append(f"路 {r['route']} 缺检查项数")
        elif r["checks"] < 3 and r["class"] != RULE_REVIEW_CLASS:
            errors.append(f"路 {r['route']} 检查项数 {r['checks']} 少于 3 条")
        if not r["receipt"]:
            errors.append(f"路 {r['route']} 缺回执路径")
        if uses_quality_policy(state) and r["receipt"] and r["route"]:
            rnd = r.get("round") or int(state.get("review_round") or 1)
            exp = expected_review_receipt_path(state, r["route"], rnd)
            got = resolve_receipt_path(state, r["receipt"])
            if got is None or got.resolve() != exp.resolve():
                errors.append(f"路 {r['route']} 审核回执路径应为 {exp}")
    classes = {r["class"] for r in routes if r["class"]}
    expected_classes = stage_review_classes(state)
    if uses_quality_policy(state):
        for cls in expected_classes:
            if cls not in classes:
                errors.append(f"拆分方案缺{cls}一路")
        for cls in sorted(classes - set(expected_classes)):
            errors.append(f"拆分方案含本等级不需要的类别：{cls}")
    else:
        if "过程符合性审查" not in classes:
            errors.append("拆分方案缺过程符合性审查一路")
        if "文档质量审查" not in classes:
            errors.append("拆分方案缺文档质量审查一路")
    text = info.get("text") or ""
    single_classes = expected_classes if uses_quality_policy(state) else list(LEGACY_REVIEW_CLASSES)
    for cls in single_classes:
        sub = [r for r in routes if r["class"] == cls]
        if len(sub) == 1:
            m = re.search(r"单路理由[\s\S]{0,800}", text)
            reason_txt = m.group(0) if m else ""
            reason_ok = (bool(m) and "不适用" not in reason_txt.split("\n")[0]
                         and "不成立" in reason_txt)
            sig = re.search(r"确认人签字(?:与日期)?\s*[:：]\s*([^\s_]+)", text)
            signer = sig.group(1).strip() if sig else ""
            if signer in ("日期：", "日期:"):
                signer = ""
            ev_ok = False
            if signer:
                evp = Path(str(state.get("task_root") or "")) / "确认事件.jsonl"
                if evp.is_file():
                    for line in read_text(evp).splitlines():
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        if (rec.get("kind") == "single_route"
                                and str(rec.get("step")) == str(state.get("current_step") or "")
                                and approved(str(rec.get("answer") or ""))):
                            ev_ok = True
                            break
            if not reason_ok or not signer or not ev_ok:
                errors.append(
                    f"{cls}只有 1 路，须写单路理由并经确认人签字并登记单路复核实名事件"
                    "（批次管理 确认 --kind single_route）")
    if require_coverage:
        cov = info.get("coverage") or []
        if not cov:
            errors.append("拆分方案缺覆盖清单（每份产出映射到至少一路）")
        else:
            referenced = set()
            for row in cov:
                for rid in re.findall(r"[A-Za-z]*-?\d+", row["routes"]):
                    referenced.add(rid.upper())
            for r in routes:
                if r["route"].upper() not in referenced:
                    errors.append(f"覆盖清单未覆盖路次 {r['route']}")
            step = step_of(state, manifest)
            for out_name in step.get("outputs") or []:
                base = _norm_name(out_name)
                if not base:
                    continue
                hit = False
                for row in cov:
                    item = _norm_name(row["item"])
                    if item and (base in item or item in base):
                        hit = True
                        break
                if not hit:
                    errors.append(f"覆盖清单缺口：产出「{out_name}」未映射到任何路")
    return errors


def resolve_receipt_path(state: dict, receipt_raw: str) -> Path | None:
    raw = str(receipt_raw or "").strip().strip("`")
    if not raw:
        return None
    step_dir = Path(str(state.get("step_dir") or ""))
    root = Path(str(state.get("task_root") or ""))
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    for base in (step_dir, root):
        cand = base / raw
        if cand.exists():
            return cand.resolve()
    return (step_dir / raw).resolve()


def list_receipts(step_dir: Path) -> list[Path]:
    step_dir = Path(step_dir)
    out: list[Path] = []
    d = step_dir / "审查回执"
    if d.is_dir():
        out += sorted(d.rglob("*.md"))
    if step_dir.is_dir():
        out += sorted(step_dir.rglob("*审查回执*.md"))
    seen: set[str] = set()
    res: list[Path] = []
    for p in out:
        if not p.is_file():
            continue
        k = str(p.resolve())
        if k in seen:
            continue
        seen.add(k)
        res.append(p)
    return res


KNOWN_FIELDS = ("类别", "轮次", "路次", "被审范围与输入行段", "审查范围", "被审件指纹",
                "agent_id", "审查会话号与父会话号", "结论", "毒样报出情况", "读迹覆盖")


def parse_receipt_text(text: str) -> dict:
    fields: dict[str, str] = {}
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if any("栏目" in h for h in hdr):
            ki = next((i for i, h in enumerate(hdr) if "栏目" in h), 0)
            vi = next((i for i, h in enumerate(hdr) if "内容" in h), 1)
            for _, cells in t["rows"]:
                if len(cells) > max(ki, vi):
                    k = cells[ki].strip()
                    v = cells[vi].strip()
                    if k and k not in fields:
                        fields[k] = v
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if any("栏目" in h for h in hdr):
            continue
        if len(hdr) < 2 or any("编号" in h for h in hdr):
            continue
        for _, cells in t["rows"]:
            if len(cells) >= 2 and cells[0].strip() in KNOWN_FIELDS:
                fields.setdefault(cells[0].strip(), cells[1].strip())
    for key in KNOWN_FIELDS:
        if not fields.get(key):
            m = re.search(rf"(?:^|\n)\s*[-*]?\s*{re.escape(key)}\s*[:：]\s*([^\n|]+)", text)
            if m:
                fields[key] = m.group(1).strip()
    concl_raw = fields.get("结论", "")
    if "不合格" in concl_raw:
        conclusion = "不合格"
    elif "合格" in concl_raw:
        conclusion = "合格"
    else:
        conclusion = ""
    cat_raw = fields.get("类别", "")
    if "必改复核" in cat_raw or ("必改" in cat_raw and "复核" in cat_raw):
        cls = NARROW_REVIEW_CLASS
    elif "规则" in cat_raw:
        cls = RULE_REVIEW_CLASS
    elif "过程" in cat_raw:
        cls = PROCESS_REVIEW_CLASS
    elif "质量" in cat_raw:
        cls = QUALITY_REVIEW_CLASS
    else:
        cls = ""
    must_fix = 0
    findings_total = 0
    has_find_table = False
    must_fix_items: list[dict] = []
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if not any("档位" in h for h in hdr):
            continue
        has_find_table = True
        col = next(h for h in hdr if "档位" in h)
        for ln, cells in t["rows"]:
            if not any(str(c).strip() for c in cells):
                continue
            findings_total += 1
            if "必改" in row_get(cells, hdr, col):
                must_fix += 1
                fid = row_get(cells, hdr, "编号").strip() or f"F{must_fix}"
                must_fix_items.append({
                    "id": fid,
                    "line": ln,
                    "location": row_get(cells, hdr, "位置").strip(),
                    "problem": row_get(cells, hdr, "问题").strip(),
                    "suggestion": row_get(cells, hdr, "处置建议").strip(),
                })
    has_check_table = False
    check_items: list[dict] = []
    was_empty = {"", "无", "无问题", "已查", "已核对", "无异常", "—", "-", "/"}

    def _pick(cells: list, hdr: list, names: tuple[str, ...]) -> str:
        for name in names:
            for i, h in enumerate(hdr):
                if name in h:
                    return cells[i].strip() if i < len(cells) else ""
        return ""

    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if not (any("结果" in h for h in hdr) and any("判据" in h for h in hdr)):
            continue
        has_check_table = True
        for ln, cells in t["rows"]:
            if not any(str(c).strip() for c in cells):
                continue
            check_items.append({
                "line": ln,
                "id": _pick(cells, hdr, ("动作编号", "编号")),
                "item": _pick(cells, hdr, ("检查项", "质量维度", "核对项")),
                "criteria": _pick(cells, hdr, ("判据",)),
                "evidence": _pick(cells, hdr, ("证据",)),
                "result": _pick(cells, hdr, ("结果",)),
            })
    check_item_problems: list[str] = []
    if has_check_table and not check_items:
        check_item_problems.append("核对项表没有数据行")
    for idx, it in enumerate(check_items, 1):
        tag = it.get("id") or f"第 {idx} 项"
        if not it.get("id"):
            check_item_problems.append(f"核对项 {tag} 缺动作编号")
        if not it.get("item"):
            check_item_problems.append(f"核对项 {tag} 缺检查项或质量维度")
        if not it.get("criteria"):
            check_item_problems.append(f"核对项 {tag} 缺判据")
        if not it.get("evidence") or it.get("evidence") in was_empty:
            check_item_problems.append(f"核对项 {tag} 缺证据或不适用理由")
        if not it.get("result"):
            check_item_problems.append(f"核对项 {tag} 缺结果")
    scope = str(fields.get("被审范围与输入行段") or fields.get("审查范围") or "").strip()
    return {"fields": fields, "class": cls,
            "scope": scope,
            "fingerprint": str(fields.get("被审件指纹", "")).strip().strip("`").strip(),
            "session": str(fields.get("审查会话号与父会话号", "")).strip(),
            "poison": str(fields.get("毒样报出情况", "")).strip(),
            "read_trace": str(fields.get("读迹覆盖", "")).strip(),
            "round": parse_round(fields.get("轮次", "")),
            "route": parse_route_id(fields.get("路次", "")),
            "conclusion": conclusion,
            "agent_id": str(fields.get("agent_id", "")).strip().strip("`").strip(),
            "must_fix": must_fix, "must_fix_items": must_fix_items,
            "findings_total": findings_total,
            "has_find_table": has_find_table, "has_check_table": has_check_table,
            "check_items": check_items,
            "check_item_problems": check_item_problems}


def receipt_problems(pr: dict) -> list[str]:
    p: list[str] = []
    if not pr.get("class"):
        p.append("缺类别")
    if not pr.get("round"):
        p.append("缺轮次")
    if not pr.get("route"):
        p.append("缺路次")
    if not pr.get("conclusion"):
        p.append("缺结论（合格或不合格）")
    if not pr.get("scope"):
        p.append("缺被审范围与输入行段")
    if not pr.get("fingerprint"):
        p.append("缺被审件指纹")
    if not pr.get("session"):
        p.append("缺审查会话号与父会话号")
    if not pr.get("agent_id"):
        p.append("缺 agent_id")
    if not pr.get("poison"):
        p.append("缺毒样报出情况")
    if not pr.get("read_trace"):
        p.append("缺读迹覆盖")
    if not pr.get("has_check_table"):
        p.append("缺核对项表")
    p.extend(pr.get("check_item_problems") or [])
    if not pr.get("has_find_table"):
        p.append("缺发现清单表")
    return p


def cap_rework_items(state: dict, manifest: dict | None = None) -> list[dict]:
    """达本等级轮次上限时，从本轮各审查回执收集必改项。

    回执结论不合格但未列必改行的路，补一条「结论」项；返回项带 路次-编号 组合键，
    供修改处置表逐条核对。"""
    info = parse_review_plan(state)
    cur_round = int(state.get("review_round") or 1)
    items: list[dict] = []
    expected_classes = stage_review_classes(state)
    for r in info.get("routes") or []:
        if r.get("class") not in expected_classes:
            continue
        if r.get("round") not in (None, cur_round):
            continue
        rec_path = resolve_receipt_path(state, r.get("receipt") or "")
        if rec_path is None or not rec_path.is_file():
            continue
        pr = parse_receipt_text(read_text(rec_path))
        route = str(r.get("route") or "")
        subs = pr.get("must_fix_items") or []
        for mi in subs:
            fid = str(mi.get("id") or "").strip() or "F"
            items.append({
                "key": f"{route}-{fid}",
                "route": route,
                "class": r.get("class"),
                "finding_id": fid,
                "location": mi.get("location", ""),
                "problem": mi.get("problem", ""),
                "suggestion": mi.get("suggestion", ""),
                "receipt": str(rec_path),
            })
        if pr.get("conclusion") == "不合格" and not subs:
            items.append({
                "key": f"{route}-结论",
                "route": route,
                "class": r.get("class"),
                "finding_id": "结论",
                "location": "",
                "problem": "结论不合格",
                "suggestion": "按审查意见修改后闭环",
                "receipt": str(rec_path),
            })
    return items


REWORK_FILENAME = "修改处置表.md"
GENERATION_NOTE_FILENAME = "生成说明.md"
_REWORK_PLACEHOLDER = re.compile(r"(待填|待补|TBD|TODO|占位|待定)")
_EMPTY_FIX_WORDS = ("已改", "已修改", "已处理", "已整改", "已修复", "已按回执修改")


def _find_rework_table(text: str):
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in t["header"]]
        if (any("编号" in h for h in hdr)
                and any(("处置" in h or "修改" in h) for h in hdr)
                and any(("证据" in h or "位置" in h) for h in hdr)):
            return t
    return None


def _rework_source(step_dir):
    """修改处置表来源：先取生成说明内分节，再兼容旧独立文件。"""
    d = Path(str(step_dir or ""))
    cands: list[Path] = []
    gen = d / GENERATION_NOTE_FILENAME
    if gen.is_file():
        cands.append(gen)
    legacy = d / REWORK_FILENAME
    if legacy.is_file():
        cands.append(legacy)
    if d.is_dir():
        cands += [p for p in sorted(d.glob("修改处置表*.md"))
                  if p.is_file() and p not in cands]
    seen: set[Path] = set()
    for p in cands:
        if p in seen:
            continue
        seen.add(p)
        text = read_text(p)
        tbl = _find_rework_table(text)
        if tbl is not None or p.name != GENERATION_NOTE_FILENAME:
            return p, text, tbl
    return None, "", None


def rework_table_path(step_dir) -> Path | None:
    p, _, _ = _rework_source(step_dir)
    return p


def _cell_of(cells: list, hdr: list, *keys: str) -> str:
    for k in keys:
        for i, h in enumerate(hdr):
            if k in h:
                return str(cells[i]).strip() if i < len(cells) else ""
    return ""


def parse_rework_table(step_dir) -> dict:
    """解析修改处置表：编号、来源路次、问题、处置、证据位置。"""
    res: dict = {"path": None, "rows": [], "errors": [], "text": ""}
    p, text, tbl = _rework_source(step_dir)
    if p is None:
        res["errors"].append(
            "缺修改处置表（在生成说明.md 内写固定表头分节：编号、来源路次、问题、处置、证据位置）")
        return res
    res["path"] = p
    res["text"] = text
    if tbl is None:
        res["errors"].append("修改处置表缺表（表头须含 编号、处置、证据位置）")
        return res
    hdr = [str(h).strip() for h in tbl["header"]]
    for ln, cells in tbl["rows"]:
        if not any(str(c).strip() for c in cells):
            continue
        res["rows"].append({
            "line": ln,
            "no": _cell_of(cells, hdr, "编号", "必改编号"),
            "route": _cell_of(cells, hdr, "来源路次", "路次", "来源"),
            "problem": _cell_of(cells, hdr, "问题"),
            "fix": _cell_of(cells, hdr, "处置", "修改"),
            "evidence": _cell_of(cells, hdr, "证据位置", "证据", "位置"),
        })
    return res


def validate_cap_rework(state: dict, items: list[dict] | None = None) -> list[str]:
    """核修改处置表：逐条覆盖本轮必改项，处置与证据位置可核。"""
    errs: list[str] = []
    if items is None:
        items = state.get("rework_items") or cap_rework_items(state)
    if not items:
        return ["本轮无必改项记录，不能按上限放行"]
    info = parse_rework_table(state.get("step_dir"))
    errs.extend(info.get("errors") or [])
    rows = info.get("rows") or []
    if not rows and not info.get("errors"):
        errs.append("修改处置表没有数据行")
    fids = [str(it.get("finding_id") or "").upper() for it in items]
    for it in items:
        route = str(it.get("route") or "").upper()
        fid = str(it.get("finding_id") or "").upper()
        key = f"{route}-{fid}"
        unique = fids.count(fid) == 1
        match = None
        for row in rows:
            no = str(row.get("no") or "").upper()
            blob = " ".join([no, str(row.get("route") or "").upper(),
                             str(row.get("problem") or "").upper()])
            if key in no or (fid and fid in no and (route in blob or unique)):
                match = row
                break
        if match is None:
            prob = it.get("problem") or ""
            errs.append(f"修改处置表缺必改项 {key}" + (f"（{prob}）" if prob else "") + " 的处置行")
            continue
        fix = str(match.get("fix") or "").strip()
        ev = str(match.get("evidence") or "").strip()
        ln = match.get("line")
        if not fix or _REWORK_PLACEHOLDER.search(fix):
            errs.append(f"修改处置表第 {ln} 行 {key} 缺处置或含占位文字")
        elif len(fix) < 3 or fix in _EMPTY_FIX_WORDS:
            errs.append(f"修改处置表第 {ln} 行 {key} 处置过简，须写清改了什么")
        if not ev or _REWORK_PLACEHOLDER.search(ev):
            errs.append(f"修改处置表第 {ln} 行 {key} 缺证据位置")
        elif not re.search(r"(\d|\.md|\.py|行|段|节|步|产出|模板|范例|条|处)", ev):
            errs.append(f"修改处置表第 {ln} 行 {key} 证据位置无可核指向")
    return errs


def subagent_ledger_rows(task_root) -> list[dict]:
    """读子代理台账：仓内任务读仓根 .运行态并按任务根过滤，仓外夹具与旧嵌套台账兼容读。"""
    tr = Path(str(task_root or "")).resolve() if str(task_root or "").strip() else None
    out: list[dict] = []
    paths: list[tuple[Path, bool]] = []
    if tr is not None:
        try:
            tr.relative_to(ROOT.resolve())
            paths.append((ROOT / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl", True))
        except Exception:
            pass
        nested = tr / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
        if nested.is_file():
            paths.append((nested, False))
    seen: set[str] = set()
    for p, need_filter in paths:
        if not p.is_file():
            continue
        rp = str(p.resolve())
        if rp in seen:
            continue
        seen.add(rp)
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if need_filter and tr is not None:
                rt = str(rec.get("task_root") or "").strip()
                if rt:
                    try:
                        if Path(rt).resolve() != tr:
                            continue
                    except Exception:
                        continue
            out.append(rec)
    return out


def review_ledger_path(task_root) -> Path:
    return Path(str(task_root or "")) / "审查台账.jsonl"


def review_ledger_rows(task_root) -> list[dict]:
    p = review_ledger_path(task_root)
    if not p.is_file():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def _abs_norm(raw, root) -> str:
    p = Path(str(raw))
    if not p.is_absolute():
        p = Path(root) / p
    return os.path.normcase(str(p.resolve()))


def same_receipt(a, b, task_root) -> bool:
    try:
        if _abs_norm(a, task_root) == _abs_norm(b, task_root):
            return True
    except Exception:
        pass
    return str(a).replace("\\", "/").endswith(str(b).replace("\\", "/"))


def poison_credential_problems(state: dict, receipt_path: Path) -> list[str]:
    """模型 4.0 要求语义毒样或凭证在场时，核对毒样凭证与包指纹。"""
    step_dir = Path(str(state.get("step_dir") or ""))
    pdir = step_dir / "语义毒样"
    pkey = pdir / "毒样凭证.json"
    required = bool(state.get("semantic_review_required"))
    if not required and not pkey.is_file():
        return []
    if not pkey.is_file():
        return [f"要求语义毒样，但缺毒样凭证：{pkey}"]
    checker = ROOT / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    cmd = [sys.executable, str(checker), "回执核对", str(receipt_path),
           "--task-root", str(state.get("task_root") or ""),
           "--poison-key", str(pkey), "--poison-dir", str(pdir),
           "--require-poison-key"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except Exception as exc:
        return [f"毒样凭证核对未能运行：{exc}"]
    if r.returncode == 0:
        return []
    lines = [x.strip()[2:].strip() for x in (r.stdout or "").splitlines()
             if x.strip().startswith("- ")]
    return ["毒样凭证核对未过：" + ("；".join(lines[:4]) or (r.stdout or r.stderr or "").strip()[:120])]


def review_closure(state: dict, manifest: dict | None = None) -> dict:
    """核当前轮本等级所需审查：拆分方案、每路回执、带 agent_id 的 done 与审查台账。"""
    root = Path(str(state.get("task_root") or ""))
    cur_round = int(state.get("review_round") or 1)
    info = parse_review_plan(state)
    errors = validate_review_plan(state, info, manifest, require_coverage=True)
    routes = info.get("routes") or []
    done_rows = [r for r in subagent_ledger_rows(root) if r.get("event") == "done"]
    rev_rows = review_ledger_rows(root)
    statuses: list[dict] = []
    receipts_out: list[dict] = []
    expected_classes = stage_review_classes(state)
    for r in routes:
        if r.get("class") not in expected_classes:
            continue
        if r.get("round") not in (None, cur_round):
            continue
        rec_path = resolve_receipt_path(state, r["receipt"])
        st = {"route": r["route"], "class": r["class"], "round": cur_round,
              "receipt": str(rec_path) if rec_path else "", "state": "todo",
              "problems": [], "must_fix": 0, "conclusion": "", "agent_id": ""}
        if uses_quality_policy(state):
            exp = expected_review_receipt_path(state, r["route"], cur_round)
            if rec_path is None or rec_path.resolve() != exp.resolve():
                st["problems"].append(f"审核回执路径应为 {exp}")
                statuses.append(st)
                continue
        if rec_path is None or not rec_path.is_file():
            st["problems"].append("回执未到")
            statuses.append(st)
            continue
        text = read_text(rec_path)
        pr = parse_receipt_text(text)
        probs = receipt_problems(pr)
        probs.extend(poison_credential_problems(state, rec_path))
        if pr["class"] and pr["class"] != r["class"]:
            probs.append(f"回执类别 {pr['class']} 与拆分方案 {r['class']} 不符")
        if pr["round"] and pr["round"] != cur_round:
            probs.append(f"回执轮次 R{pr['round']} 不是本轮 R{cur_round}")
        if pr["route"] and pr["route"].upper() != r["route"].upper():
            probs.append(f"回执路次 {pr['route']} 与拆分方案路次 {r['route']} 不符")
        snap = str(state.get("snapshot_fp") or "").strip()
        if pr.get("fingerprint") and snap and pr["fingerprint"].lower()[:8] != snap.lower()[:8]:
            probs.append(f"回执被审件指纹 {pr['fingerprint']} 与冻结快照 {snap} 不符")
        vids = route_view_ids(r)
        if vids:
            allowed: set[str] = set()
            for vid in vids:
                rset = 规则集视图.parse_rule_set(str(vid)[:2])
                vv = (rset.get("views") or {}).get(vid)
                if vv:
                    allowed.update(vv.get("action_ids") or [])
            bad_ids = [str(x.get("id") or "") for x in (pr.get("check_items") or [])
                       if str(x.get("id") or "")
                       and "待裁" not in str(x.get("id") or "")
                       and not any(str(x.get("id")).startswith(a) for a in allowed)]
            if bad_ids:
                probs.append("D-5-3 核对项动作编号不在本路视图动作表：" + "、".join(bad_ids))
            epath = execution_receipt_path(state, r["route"], cur_round)
            st["exec_receipt"] = str(epath)
            if not epath.is_file():
                probs.append(f"缺执行单回执：{'、'.join(vids)} 路执行单回执未到 {epath}")
            else:
                pairs = [(str(vid)[:2], vid) for vid in vids]
                eprob = 规则集视图.check_receipt_views(pairs, epath)
                if eprob:
                    probs.extend(["执行单回执未过：" + x for x in eprob])
        st.update(problems=probs, must_fix=pr["must_fix"],
                  conclusion=pr["conclusion"], agent_id=pr["agent_id"],
                  receipt_fp=sha8(rec_path))
        if probs:
            st["state"] = "todo"
            statuses.append(st)
            continue
        prior_same = [
            d for d in done_rows
            if str(d.get("agent_id") or "").strip() == pr["agent_id"]
            and str(d.get("route") or "").upper() == r["route"].upper()
            and str(d.get("round") or "") not in ("", str(cur_round))
        ]
        if prior_same:
            probs.append("该 agent_id 已在此步此前轮次用过；每轮须换新子代理")
        matched_done = [
            d for d in done_rows
            if str(d.get("agent_id") or "").strip()
            and d.get("agent_id") == pr["agent_id"]
            and str(d.get("route") or "").upper() == r["route"].upper()
            and str(d.get("review_class") or "") in ("", r["class"])
            and (d.get("round") in (None, "", cur_round))
            and (not d.get("receipt") or same_receipt(d.get("receipt"), rec_path, root))
        ]
        if not matched_done:
            st["problems"].append("无带 agent_id 的子代理台账 done 记录")
            statuses.append(st)
            continue
        matched_rev = [
            x for x in rev_rows
            if str(x.get("route") or "").upper() == r["route"].upper()
            and int(x.get("round") or 0) == cur_round
            and str(x.get("agent_id") or "") == pr["agent_id"]
        ]
        if not matched_rev:
            st["problems"].append("审查台账缺本路本行（或轮次、agent_id 不符）")
            statuses.append(st)
            continue
        if pr["conclusion"] == "合格" and pr["must_fix"] == 0:
            st["state"] = "ok"
            receipts_out.append({"class": r["class"], "route": r["route"],
                                 "round": cur_round, "path": str(rec_path),
                                 "fp": st.get("receipt_fp", ""),
                                 "agent_id": pr["agent_id"]})
        else:
            st["state"] = "fail"
            if pr["conclusion"] == "不合格":
                st["problems"].append("结论不合格")
            if pr["must_fix"]:
                st["problems"].append(f"必改项 {pr['must_fix']} 条未清零")
        statuses.append(st)
    pending = [s for s in statuses if s["state"] == "todo"]
    fails = [s for s in statuses if s["state"] == "fail"]
    return {"plan": str(info.get("path") or ""), "plan_errors": errors,
            "routes": statuses, "pending": pending, "fails": fails,
            "closed": bool(not errors and statuses and not pending and not fails),
            "receipts": receipts_out}


def plan_round_problem(state: dict, round_no: int) -> str:
    """拆分方案是否有本轮本等级所需类别路由行；轮次列空算通用。"""
    info = parse_review_plan(state)
    expected_classes = stage_review_classes(state)
    if uses_quality_policy(state):
        if not expected_classes:
            return ""
    else:
        expected_classes = list(LEGACY_REVIEW_CLASSES)
    routes = [r for r in info.get("routes") or []
              if r.get("class") in expected_classes
              and r.get("round") in (None, round_no)]
    missing = [c for c in expected_classes if not any(r["class"] == c for r in routes)]
    if missing:
        return (f"拆分方案没有第 {round_no} 轮的{'、'.join(missing)}路；"
                f"按 D-5-5 补本轮路由再收工")
    return ""


def _route_call_lines(state: dict, target: dict, info: dict, *, round_no: int,
                      work_item: str, step_dir: Path, task_root: Path) -> list[str]:
    """单路审查子代理的完整 Agent 调用参数。"""
    row = next((x for x in info.get("routes") or []
                if x["route"] == target["route"] and x["class"] == target["class"]), {})
    target_path = step_dir
    rng = str(row.get("ranges") or "")
    m = re.match(r"^\s*([^:：|]+?)\s*(?:[:：|]\s*\d+.*)?$", rng)
    if m:
        raw = m.group(1).strip().strip("`")
        if raw:
            for base in (step_dir, task_root):
                cand = base / raw
                if cand.exists():
                    target_path = cand
                    break
    receipt_raw = row.get("receipt") or ""
    receipt = str(resolve_receipt_path(state, receipt_raw) or receipt_raw)
    vids = route_view_ids(row)
    exec_receipt = execution_receipt_path(state, target["route"], round_no)
    lines = [
        f"下一路审查调用：轮次 R{round_no}｜路次 {target['route']}｜类别 {target['class']}",
        "Agent 调用参数：",
        f'  description: "审查 {target["route"]} R{round_no}"',
        '  subagent_type: "general-purpose"',
        "  prompt: |",
        "    模式: 单件",
        f"    类别: {target['class']}",
        f"    轮次: R{round_no}",
        f"    路次: {target['route']}",
        f"    任务根: {task_root}",
        f"    目标: {target_path}",
        f"    被审件指纹: {state.get('snapshot_fp') or ''}",
        f"    回执: {receipt}",
    ]
    if vids:
        lines += [
            f"    执行单: {'、'.join(vids)}",
            f"    执行单回执: {exec_receipt}",
        ]
        if len(vids) > 1:
            lines += [f"    合并视图: 按 {'、'.join(vids)} 顺序合并执行单回执，序号连续"]
    lines += [
        f"    任务: 工作项 {work_item}",
        "    独立: 是",
        f"    拆分方案: {info.get('path') or ''}",
        f"    临时区: {task_root / '临时'}",
        "",
        "按拆分方案本路输入行段、判据与检查项起子代理审查；回执只由该子代理写，不改被审件；"
        "回执照 D-5-3 同一模板写全（类别栏区分各类）；被审件指纹栏逐字填上面「被审件指纹」的八个字符，"
        "不加前缀；agent_id 栏留空由收工钩子回填；校验输出与临时文件只写上面「临时区」，不写别处。",
    ]
    if vids:
        for vid in vids:
            try:
                block = 规则集视图.render_prompt_block(str(vid)[:2], vid)
            except KeyError:
                continue
            lines.append("")
            lines.append(f"---- 执行单提示词块 {vid} 开始 ----")
            lines.extend(("    " + bl if bl else "    ") for bl in block.splitlines())
            lines.append(f"---- 执行单提示词块 {vid} 结束 ----")
    return lines


def _review_started_routes(state: dict, routes: list[dict], round_no: int) -> set[str]:
    """已起子代理、尚无 done 的路次；路数按拆分方案与台账推导，不写死。"""
    root = Path(str(state.get("task_root") or ""))
    started: set[str] = set()
    done: set[str] = set()
    for r in subagent_ledger_rows(root):
        ev = str(r.get("event") or "")
        route = str(r.get("route") or "").upper()
        if not route:
            continue
        rr = parse_round(r.get("round"))
        if rr is not None and int(rr) != int(round_no):
            continue
        if ev == "start":
            started.add(route)
        elif ev == "done":
            done.add(route)
    known = {str(s.get("route") or "").upper() for s in routes}
    return (started - done) & known


def review_inflight_routes(state: dict, routes: list[dict] | None = None,
                           round_no: int | None = None) -> set[str]:
    """已起子代理、尚无 done 的路次；供收工检查在后台审查期间放行本轮。"""
    if round_no is None:
        round_no = int(state.get("review_round") or 1)
    if routes is None:
        routes = review_closure(state)["routes"]
    return _review_started_routes(state, routes, round_no)


def next_review_instruction(state: dict, prefix: str = "") -> str:
    """给出全部待办审查子代理的完整 Agent 调用参数；同批待起各路可同时起子代理。"""
    lines: list[str] = []
    if prefix:
        lines.append(prefix)
    summary = review_closure(state)
    if summary["plan_errors"]:
        lines.append("拆分方案未过：\n- " + "\n- ".join(summary["plan_errors"]))
        return "\n".join(lines)
    round_no = int(state.get("review_round") or 1)
    all_todo = [s for s in summary["routes"] if s["state"] == "todo"]
    started_routes = _review_started_routes(state, summary["routes"], round_no)
    targets = [s for s in all_todo
               if str(s.get("route") or "").upper() not in started_routes]
    running = [s for s in all_todo
               if str(s.get("route") or "").upper() in started_routes]
    if not targets and not running:
        if summary["fails"]:
            lines.append("本轮审查有不合格或必改项：")
            for s in summary["fails"]:
                lines.append(f"- {s['route']}（{s['class']}）：{'；'.join(s['problems'])}")
        return "\n".join(lines)
    if running:
        lines.append("已起子代理待回执（不重派）："
                     + "、".join(f"{s['route']}（{s['class']}）" for s in running))
    if targets:
        info = parse_review_plan(state)
        step_dir = Path(str(state.get("step_dir") or ""))
        task_root = Path(str(state.get("task_root") or ""))
        work_item = str(state.get("work_item") or state.get("batch") or "")
        if len(targets) > 1:
            lines.append(
                f"同批待起审查 {len(targets)} 路：{'、'.join(str(s['route']) for s in targets)}；"
                "各路可同时调用 Agent 起子代理，互不共享上下文与中间结论；以下每路一份调用参数。")
        for idx, target in enumerate(targets):
            if idx:
                lines.append("")
            lines += _route_call_lines(state, target, info, round_no=round_no,
                                       work_item=work_item, step_dir=step_dir, task_root=task_root)
    return "\n".join(lines)


def advance_read_phase(state: dict) -> bool:
    """待读依据读迹齐后转可产出；转成返回真，已不在待读依据返回假。"""
    if str(state.get("phase") or "") != "待读依据":
        return False
    state["phase"] = "可产出"
    state["read_requirements"] = read_requirements_summary(state)
    return True


def compute_snapshot_fp(state: dict) -> str:
    """冻结快照指纹：正式产出、生成说明与审查拆分方案逐件入哈希。"""
    step_dir = Path(str(state.get("step_dir") or ""))
    files: list[Path] = list(formal_outputs(step_dir))
    gen = step_dir / "生成说明.md"
    if gen.is_file():
        files.append(gen)
    files += [p for p in sorted(step_dir.glob("审查拆分方案*.md")) if p.is_file()]
    h = hashlib.sha256()
    for p in sorted({str(f.resolve()) for f in files}):
        q = Path(p)
        try:
            rel = q.relative_to(step_dir.resolve()).as_posix()
        except Exception:
            rel = q.name
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(q.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:8]


# F6 模型 3.0 步内闭环：2026-12-16


def review_round_limit(state: dict) -> int:
    """每类每阶段轮次：新口径取策略表（每类 1 轮）；旧口径取档型 review_rounds 或旧映射。"""
    if uses_quality_policy(state):
        return 1 if stage_review_classes(state) else 0
    grade = str((state or {}).get("grade") or "").strip()
    if grade in ("一般", "合格"):
        return 0
    try:
        prof = load_profile(str((state or {}).get("profile") or "doc-authoring"))
    except Exception:
        prof = {}
    mapping = prof.get("review_rounds") or {}
    fallback = {"良好": 1, "优秀": 2, "优加": 3}
    try:
        return int(mapping.get(grade, fallback.get(grade, 3)))
    except Exception:
        return fallback.get(grade, 3)


def _jsonl_rows(path: Path) -> list[dict]:
    rows = []
    try:
        for line in read_text(path).splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if isinstance(rec, dict):
                rows.append(rec)
    except Exception:
        pass
    return rows


def evidence_consistency_problems(root: Path) -> list[str]:
    """收口与收工对账：审查台账、发布回执、确认事件与现行文件的指纹。"""
    root = Path(root)
    problems: list[str] = []

    def fit(p: Path) -> Path:
        p = p.resolve() if p.is_absolute() else (root / p).resolve()
        if p.is_absolute() and not p.exists():
            parts = list(p.parts)
            for anchor, base in ((root.name, root), (ROOT.name, ROOT)):
                if anchor in parts:
                    i = parts.index(anchor)
                    cand = base.joinpath(*parts[i + 1:])
                    if cand.exists():
                        return cand.resolve()
        return p

    # 审查回执入账后不得改
    for rec in _jsonl_rows(root / "审查台账.jsonl"):
        if rec.get("event") != "review":
            continue
        rp = str(rec.get("receipt") or "").strip()
        exp = str(rec.get("receipt_fp") or "").strip()
        if not rp or not exp:
            continue
        p = fit(Path(rp))
        cur = sha8(p) if p.is_file() else ""
        if cur != exp:
            problems.append(f"审查回执与台账不符：{rp}（台账 {exp}，现行 {cur or '缺'}）")
    # 发布回执与现行文档
    for rec in _jsonl_rows(root / "发布回执.jsonl"):
        if rec.get("event") != "publish" or rec.get("ok") is False:
            continue
        doc = str(rec.get("document") or "").strip()
        exp = str(rec.get("fp") or "").strip()
        if not doc or not exp:
            continue
        p = fit(Path(doc))
        cur = sha8(p) if p.is_file() else ""
        if cur != exp:
            problems.append(f"发布回执与现行文档不符：{doc}（回执 {exp}，现行 {cur or '缺'}）")
    # 确认事件与现行签署件；经 supersede 登记的回写不按签后改动处理
    superseded: dict[str, str] = {}
    for rec in _jsonl_rows(root / "开关台账.jsonl"):
        if rec.get("event") == "supersede" and rec.get("path"):
            try:
                superseded[str(fit(Path(str(rec["path"]))))] = str(rec.get("ts") or "")
            except Exception:
                pass
    latest_confirm: dict[tuple[str, str], dict] = {}
    for rec in _jsonl_rows(root / "确认事件.jsonl"):
        if rec.get("event") != "confirm" or str(rec.get("kind") or "") == "exemption":
            continue
        art = str(rec.get("artifact") or "").strip()
        if not art:
            continue
        key = (str(rec.get("step") or "").strip(), art)
        latest_confirm[key] = rec
    for rec in latest_confirm.values():
        art = str(rec.get("artifact") or "").strip()
        exp = str(rec.get("artifact_fp") or "").strip()
        if not art or not exp:
            continue
        pa = Path(art)
        if pa.is_absolute():
            p = fit(pa)
        else:
            step = str(rec.get("step") or "").strip()
            cands = [root / step / art, root / art] if step else [root / art]
            hit = next((c for c in cands if c.is_file()), cands[0])
            p = hit.resolve()
        sup_ts = superseded.get(str(p))
        if sup_ts is not None and sup_ts >= str(rec.get("ts") or ""):
            continue
        cur = sha8(p) if p.is_file() else ""
        if cur != exp:
            wfp_exp = str(rec.get("artifact_wfp") or "").strip()
            if wfp_exp and p.is_file() and signed_artifact_whitelist_fp(p) == wfp_exp:
                continue
            problems.append(f"确认事件与现行签署件不符：{art}（签署 {exp}，现行 {cur or '缺'}；非白名单改动须重签）")
    return problems

# ---------------------------------------------------------------- 依赖失效机制

DEPENDENCY_FILENAME = "依赖登记.jsonl"
DEPENDENCY_KINDS = ("上游件", "判据摘录", "模板", "原料行段")


def dependency_path(root) -> Path:
    return Path(str(root or "")) / DEPENDENCY_FILENAME


def _dep_abs(raw, root) -> Path:
    p = Path(str(raw or "").strip())
    if not p.is_absolute():
        cand = Path(str(root or "")) / p
        if cand.exists():
            p = cand
        else:
            alt = ROOT / p
            p = alt if alt.exists() else cand
    return p.resolve()


def _dep_display(p, root) -> str:
    try:
        return Path(str(p)).resolve().relative_to(Path(str(root)).resolve()).as_posix()
    except Exception:
        return str(p)


def dependency_records(root) -> list[dict]:
    p = dependency_path(root)
    if not p.is_file():
        return []
    return Ledger(p).load()


def latest_dependency_records(root) -> dict[str, dict]:
    root = Path(str(root or "")).resolve()
    out: dict[str, dict] = {}
    for r in dependency_records(root):
        if str(r.get("event") or "") != "register":
            continue
        out[str(_dep_abs(r.get("output"), root))] = r
    return out


def _normalize_dep_inputs(root, inputs) -> list[dict]:
    out: list[dict] = []
    for it in inputs or []:
        kind = str(it.get("kind") or "").strip()
        if kind not in DEPENDENCY_KINDS:
            raise ValueError(f"输入类别不合：{kind}；只认 {'、'.join(DEPENDENCY_KINDS)}")
        p = _dep_abs(it.get("path"), root)
        if not p.is_file():
            raise ValueError(f"断链：{kind} 文件不存在：{p}")
        lines = str(it.get("lines") or "").strip()
        if lines:
            m = re.match(r"^(\d+)(?:\s*[-—~]\s*(\d+))?$", lines)
            if not m:
                raise ValueError(f"行段写法不合：{lines}")
            a = int(m.group(1))
            b = int(m.group(2) or a)
            n = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            if a < 1 or b < a or b > n:
                raise ValueError(f"行段越界：{p} 行 {a}-{b}，现行 {n} 行")
            lines = f"{a}-{b}" if b != a else str(a)
        out.append({"kind": kind, "path": str(p), "lines": lines, "fp": sha8(p)})
    return out


def register_dependency(root, output, inputs, step: str = "") -> dict:
    """登记产出件的输入清单与指纹；输入变而产出未变时拒登，防只替换指纹。"""
    root = Path(str(root or "")).resolve()
    out_p = _dep_abs(output, root)
    if not out_p.is_file():
        raise ValueError(f"产出件不存在：{out_p}")
    norm = _normalize_dep_inputs(root, inputs)
    out_fp = sha8(out_p)
    prev = latest_dependency_records(root).get(str(out_p))
    if prev:
        pkey = [(x.get("kind"), x.get("path"), x.get("lines") or "", x.get("fp")) for x in prev.get("inputs") or []]
        ckey = [(x["kind"], x["path"], x.get("lines") or "", x["fp"]) for x in norm]
        if str(prev.get("output_fp") or "") == out_fp and pkey != ckey:
            raise ValueError("输入指纹已变但产出未变：不许只替换指纹；先重算产出再登记依赖")
        if str(prev.get("output_fp") or "") == out_fp and pkey == ckey:
            return prev
    rec = {
        "event": "register",
        "step": str(step or ""),
        "output": str(out_p),
        "output_fp": out_fp,
        "inputs": norm,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return Ledger(dependency_path(root)).append(rec)


def dependency_status(root) -> dict:
    """核依赖登记：断链、过期、上游回写与传递过期。返回 outputs 与 problems。"""
    root = Path(str(root or "")).resolve()
    out = {"outputs": {}, "problems": []}
    p = dependency_path(root)
    if not p.is_file():
        return out
    for ln, kind in Ledger(p).verify():
        out["problems"].append(f"依赖登记哈希链断：第 {ln} 行（{kind}）；疑似直接改写依赖登记")
    recs = latest_dependency_records(root)
    if not recs:
        return out
    supersedes: dict[str, str] = {}
    for r in _jsonl_rows(root / "开关台账.jsonl"):
        if str(r.get("event") or "") == "supersede" and r.get("path"):
            supersedes[str(_dep_abs(r.get("path"), root))] = str(r.get("ts") or "")
    status: dict[str, dict] = {}
    for o, rec in recs.items():
        reasons: list[str] = []
        state = "ok"
        if not Path(o).is_file():
            reasons.append(f"产出件不存在：{_dep_display(o, root)}")
            state = "broken"
        for it in rec.get("inputs") or []:
            ip = str(it.get("path") or "")
            kind = str(it.get("kind") or "")
            if not ip or not Path(ip).is_file():
                reasons.append(f"断链：{kind} 不存在 {_dep_display(ip, root)}")
                state = "broken"
                continue
            cur = sha8(Path(ip))
            if cur != str(it.get("fp") or ""):
                reasons.append(f"过期：{kind} 指纹变 {_dep_display(ip, root)}（登记 {it.get('fp')}，现行 {cur}）")
                state = "stale"
            lines = str(it.get("lines") or "")
            if lines:
                m = re.match(r"^(\d+)(?:\s*[-—~]\s*(\d+))?$", lines)
                if m:
                    n = len(Path(ip).read_text(encoding="utf-8", errors="replace").splitlines())
                    if int(m.group(2) or m.group(1)) > n:
                        reasons.append(f"断链：{kind} 行段越界 {_dep_display(ip, root)} 行 {lines}，现行 {n} 行")
                        state = "broken"
            sup = supersedes.get(ip)
            if sup and sup >= str(rec.get("ts") or ""):
                reasons.append(f"过期：上游件回写 supersede 未重算 {_dep_display(ip, root)}")
                state = "stale"
        status[o] = {"state": state, "reasons": reasons}
    changed = True
    while changed:
        changed = False
        for o, rec in recs.items():
            if status[o]["state"] != "ok":
                continue
            for it in rec.get("inputs") or []:
                ip = str(it.get("path") or "")
                up = status.get(ip)
                if up and up["state"] != "ok":
                    status[o] = {"state": "stale",
                                 "reasons": [f"过期：上游件过期 {_dep_display(ip, root)}"]}
                    changed = True
                    break
    for o in sorted(status):
        s = status[o]
        if s["state"] != "ok":
            disp = _dep_display(o, root)
            out["outputs"][disp] = s
            out["problems"].append(f"{disp}：{'；'.join(s['reasons'])}")
    return out


def dependency_problems(root) -> list[str]:
    return list(dependency_status(root).get("problems") or [])


def auto_register_step_dependencies(state: dict) -> dict:
    """收工时给本步未登记的产出自动登记输入清单与指纹，供过步前依赖核。"""
    st = state or {}
    root = Path(str(st.get("task_root") or ""))
    step_dir = Path(str(st.get("step_dir") or ""))
    res = {"registered": [], "problems": []}
    if not root.is_dir() or not step_dir.is_dir():
        return res
    outputs = [p for p in formal_outputs(step_dir) if p.is_file()]
    for t in deliverable_targets(st):
        if t.is_file() and t not in outputs:
            outputs.append(t)
    existing = latest_dependency_records(root)
    outputs = [o for o in outputs if str(o.resolve()) not in existing]
    if not outputs:
        return res
    inputs: list[dict] = []
    step_id = str(st.get("current_step") or "")
    manifest = load_manifest(st)
    steps = [s for s in (manifest or {}).get("steps") or []
             if s.get("id") not in ("Start", "End")]
    ids = [str(s.get("id")) for s in steps]
    idx = ids.index(step_id) if step_id in ids else len(ids)
    for s in steps[:idx]:
        sd = root / str(s.get("work_dir") or s.get("id"))
        if sd.is_dir():
            for q in formal_outputs(sd):
                if q.is_file():
                    inputs.append({"kind": "上游件", "path": str(q)})
    out_set = {str(o.resolve()) for o in outputs}
    for t in deliverable_targets(st):
        if t.is_file() and str(t.resolve()) not in out_set:
            inputs.append({"kind": "上游件", "path": str(t)})
    tpl = path_of("templates.registry")
    if tpl.is_file():
        inputs.append({"kind": "模板", "path": str(tpl)})
    cur = next((s for s in steps if str(s.get("id")) == step_id), {})
    got_ext = False
    for r in cur.get("required_reading") or []:
        raw = str(r.get("path") if isinstance(r, dict) else r)
        if "判据摘录" in raw:
            cand = _dep_abs(raw, root)
            if cand.is_file():
                inputs.append({"kind": "判据摘录", "path": str(cand)})
                got_ext = True
    if not got_ext:
        idx_p = path_of("excerpts.index")
        if idx_p.is_file():
            inputs.append({"kind": "判据摘录", "path": str(idx_p)})
    seen: set[tuple] = set()
    for r in _jsonl_rows(root / "取证事件.jsonl"):
        if str(r.get("event") or "") != "read" or str(r.get("step") or "") != step_id:
            continue
        raw = str(r.get("file") or "").strip()
        if not raw:
            continue
        p = _dep_abs(raw, root)
        if not p.is_file():
            continue
        lines = ""
        ls = r.get("lines") or r.get("line_range")
        if isinstance(ls, list) and len(ls) >= 2:
            try:
                a, b = int(ls[0]), int(ls[1])
                lines = f"{a}-{b}" if a != b else str(a)
            except Exception:
                lines = ""
        key = (str(p), lines)
        if key in seen:
            continue
        seen.add(key)
        inputs.append({"kind": "原料行段", "path": str(p), "lines": lines})
    uniq: list[dict] = []
    seen2: set[tuple] = set()
    for it in inputs:
        k = (it["kind"], it["path"], it.get("lines") or "")
        if k in seen2:
            continue
        seen2.add(k)
        uniq.append(it)
    for o in outputs:
        outs = str(o.resolve())
        ins = [it for it in uniq if str(Path(it["path"]).resolve()) != outs]
        try:
            register_dependency(root, outs, ins, step=step_id)
            res["registered"].append(str(o))
        except Exception as exc:
            res["problems"].append(f"{_dep_display(str(o), root)}：{exc}")
    return res

# ---------------------------------------------------------------- 签后改动白名单

SIGNED_WHITELIST_KEYS = (
    "提交号", "提交哈希", "提交记录", "本文档状态", "文档状态",
    "入口状态", "当前关口", "下一件入口", "下一件", "状态",
)


def signed_artifact_whitelist_text(text: str) -> str:
    """签后补记白名单归一：只把补记行改了值视为同等，其余字句原样比较。"""
    out: list[str] = []
    for line in str(text or "").splitlines():
        s = line.strip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and any(k in cells[0] for k in SIGNED_WHITELIST_KEYS):
                continue
        else:
            skip = False
            for sep in (":", "："):
                if sep in s:
                    head = s.split(sep, 1)[0].strip()
                    if any(k in head for k in SIGNED_WHITELIST_KEYS):
                        skip = True
                    break
            if skip:
                continue
        out.append(line)
    res = "\n".join(out)
    if str(text or "").endswith("\n"):
        res += "\n"
    return res


def signed_artifact_whitelist_fp(path) -> str:
    try:
        txt = read_text(path)
    except Exception:
        return ""
    return hashlib.sha256(signed_artifact_whitelist_text(txt).encode("utf-8")).hexdigest()[:8]

