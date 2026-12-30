#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清单接入引擎：解析、合成、审计、准入。

子命令：
    解析  把作业指南步骤表解析成来源清单，经确认后冻结
    合成  把通用来源清单与本类来源清单按绑定表合成执行清单
    审计  审计各指南步骤清单指纹与现行状态
    准入  核指南、手册或执行单的八条准入

命令入口为 01-工作脚本/01-命令入口/01-清单接入.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, clause_anchor, dispatch_main, ensure_utf8, find_profile, load_profile,
    load_rule_registry, parse_tables, read_text, resolve_tool_rel, row_get,
    run_process, sha8, step_list_dir, step_list_name, step_table_anchor,
)
from 段授权模型 import stop_info  # noqa: E402
from 判据摘录 import (  # noqa: E402
    CATALOG_FILE, EXCERPT_DIR, INDEX_FILE,
    resolve_entries as resolve_excerpt_entries, source_record, verify_excerpts,
)


GATE_DEFAULT = (
    "python 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/04-五查总跑.py "
    "总跑 {step_dir} --mode strict --profile {profile} --batch {batch}"
)
MUST_SPLIT = ("代理核对", "代理规程", "派三路", "冷读与对抗")
GUIDE_OVERVIEW_REL = rel_path("design.overview")
DESIGN_ROOT = ROOT / "00-文档编制工具"
DESIGN_DIRS = ("01-相关方需求", "02-系统需求", "03-系统架构", "04-概要设计")
EXCERPT_00_REL = rel_path("design.guide")
EXCERPT_OVERVIEW_REL = rel_path("design.overview")
EXCERPT_00_SECTIONS = ("6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7",
                       "7.1", "7.2", "7.3", "7.7")
EXCERPT_TYPE_MANUALS = (
    "09-通用文档内容规定.md", "10-报告编制手册规定.md", "11-通用研究报告规定.md",
    "12-产品数据规范规定.md", "13-产品数据范例规定.md", "14-方法与概念解析规定.md",
    "15-问题与方案报告规定.md", "16-指南及其skill规定.md", "50-书稿编制手册规定.md",
    "51-通用书稿章节规定.md", "52-架构师各章节规定.md",
)
EXCERPT_TYPE_KEYWORDS = ("框架表", "本类判据", "通用底线", "证据与度量", "特例与判例")


def split_policy(name: str, action: str) -> str:
    """步骤名或动作含多路代理字样的，标必拆；其余按特征判。"""
    text = f"{name}{action}"
    return "必拆" if any(k in text for k in MUST_SPLIT) else "按特征"


def stop_type_override(stop: str) -> str:
    """旧表用「按 5.4：第某关」指停点，字面没有「停」；这里补成中间停点。"""
    text = str(stop or "")
    if "5.4" in text and "不停" not in text and "验收" not in text:
        return "中间停点"
    return ""


def is_step_table(t: dict) -> bool:
    header = t["header"]
    has_id = any(("步号" in h) or ("步骤编号" in h) or ("Step" in h) for h in header)
    has_name = any("名称" in h for h in header)
    has_action = any(("动作" in h) or ("职责" in h) for h in header)
    has_output = any("产出" in h for h in header)
    return has_id and has_name and has_action and has_output


def is_v3_step_table(t: dict) -> bool:
    header = t["header"]
    old_shape = (any("步" == h.strip() or "步号" in h for h in header)
                 and any("步名" in h for h in header)
                 and any("工序" in h for h in header))
    new_shape = (any(("通用步骤编号" in h or "步骤号" in h) for h in header)
                 and any("步骤名称" in h for h in header)
                 and any("检查点" in h for h in header)
                 and any("阶段" in h for h in header))
    return old_shape or new_shape


def is_manual_step_table(t: dict) -> bool:
    """手册型步骤表：有判据、动作、停点或禁读列，按 3.2.1 的七项核列。"""
    header = t["header"]
    return any(k in h for h in header for k in ("判据", "动作", "停点", "禁读"))


def missing_manual_columns(header: list[str]) -> list[str]:
    """手册型表至少七项：步号、动作、输入、产出、判据、停点、禁读项。"""
    required = [
        ("步号", ("步号", "步骤编号", "Step")),
        ("动作", ("动作", "职责")),
        ("输入", ("输入",)),
        ("产出", ("产出",)),
        ("判据", ("判据",)),
        ("停点", ("停点",)),
        ("禁读项", ("禁读",)),
    ]
    return [label for label, names in required
            if not any(n in h for h in header for n in names)]


LOAD_BEARING_REG = path_of("types.registry")


def load_bearing_types(step_id: str) -> list[str]:
    if not LOAD_BEARING_REG.is_file():
        return []
    try:
        reg = json.loads(LOAD_BEARING_REG.read_text(encoding="utf-8"))
    except Exception:
        return []
    names = list(reg.get("always") or [])
    names.extend((reg.get("steps") or {}).get(step_id, []))
    return list(dict.fromkeys(names))


def parse_steps(guide_text: str, source_label: str = "") -> tuple[list[dict], str]:
    tables = [t for t in parse_tables(guide_text) if is_step_table(t)]
    if not tables:
        return [], "未找到步骤表（表头须含 步号、步骤编号或 Step，与 名称）"

    for t in tables:
        if not is_manual_step_table(t):
            continue
        missing = missing_manual_columns(t["header"])
        if missing:
            return [], ("步骤表缺列：" + "、".join(missing)
                        + "；手册型表须含步号、动作、输入、产出、判据、停点、禁读项七项")

    steps = []
    seen = set()
    for t in tables:
        header = t["header"]
        manual = is_manual_step_table(t)
        for ln, cells in t["rows"]:
            sid = (row_get(cells, header, "步号").strip()
                   or row_get(cells, header, "步骤编号").strip()
                   or row_get(cells, header, "Step").strip())
            name = (row_get(cells, header, "步骤名称").strip()
                    or row_get(cells, header, "名称").strip())
            if not sid or not name or sid in ("—", "-", "无") or sid in seen:
                continue
            seen.add(sid)
            action = (row_get(cells, header, "动作").strip()
                      or row_get(cells, header, "职责").strip())
            output = row_get(cells, header, "产出").strip()
            raw_input = row_get(cells, header, "输入").strip()
            inputs = [x.strip() for x in raw_input.replace("；", ";").split(";") if x.strip()]
            criteria_text = row_get(cells, header, "判据").strip()
            criteria = {"line": ln, "quote": name}
            if criteria_text:
                criteria["clause"] = criteria_text
                cids = re.findall(r"\d+(?:\.\d+)+", criteria_text)
                if cids:
                    criteria["anchor"] = clause_anchor(guide_text, cids[0])
                    criteria["refs"] = cids[1:]
                    if not criteria["anchor"]:
                        criteria["anchor_missing"] = True
            work_dir = row_get(cells, header, "工作目录").strip() or sid
            evidence = row_get(cells, header, "证据落点").strip()
            role = row_get(cells, header, "角色").strip()
            stop = (row_get(cells, header, "停点与授权").strip()
                    or row_get(cells, header, "停点").strip() or "无")
            forbidden = (row_get(cells, header, "禁读项").strip()
                         or "全库、别步产出、别路回执")
            override = stop_type_override(stop)
            info = stop_info({"id": sid, "stop": stop,
                              "stop_point": "停" if override else "",
                              "stop_type": override})
            if manual:
                gaps = []
                if not inputs:
                    gaps.append("输入")
                if not criteria_text:
                    gaps.append("判据")
                if not stop:
                    gaps.append("停点")
                if not forbidden:
                    gaps.append("禁读项")
                if gaps:
                    return [], f"步 {sid} 缺列值：{'、'.join(gaps)}；手册型步骤表每项都要写"
            steps.append({
                "id": sid,
                "name": name,
                "action": action,
                "inputs": inputs,
                "outputs": [output] if output else [],
                "load_bearing": load_bearing_types(sid),
                "criteria": criteria,
                "evidence": evidence,
                "role": role,
                "stop": stop,
                "stop_point": "停" if info["point"] else "不停",
                "stop_type": info["type"],
                "stop_id": info["id"],
                "stop_condition": info["condition"],
                "confirm_role": info["confirm_role"],
                "stop_auth": info["auth"],
                "forbidden": forbidden,
                "monitor": "开",
                "split": split_policy(name, action),
                "work_dir": work_dir,
                "gate": [GATE_DEFAULT],
                "source": source_label,
            })
    return steps, ""


SUBSTEP_OUTPUTS = {
    "1A": ["研读记录（含题目与作者问答）", "题旨与依据"],
    "1B": ["题旨与依据"],
    "1C": ["题旨与依据"],
    "1D": ["题旨与依据", "展示件"],
    "2A": ["原料与承重句"],
    "2B": ["原料与承重句"],
    "2C": ["原料与承重句"],
    "3A": ["框架与标题", "形式关结果"],
    "3B": ["读者回执"],
    "4A": ["正文与工作记录"],
    "4B": ["正文与工作记录"],
    "4C": ["正文与工作记录", "读者回执（关口通读子型）"],
    "4D": ["正文与工作记录"],
    "5A": ["概念一致性清单"],
    "5B": ["概念一致性清单"],
    "5C": ["代理报告", "概念一致性清单"],
    "6A": ["定稿与逐段处理表"],
    "6B": ["定稿与逐段处理表"],
    "6C": ["定稿与逐段处理表"],
    "6D": ["定稿与逐段处理表"],
    "7A": ["读者回执（终读）"],
    "7B": ["交付说明"],
}
SUBSTEP_RE = re.compile(r"([0-9]+[A-Z])\s*([^（(]+?)\s*[（(]([^）)]+)[）)]")


def _section_range(lines: list[str], predicate):
    for i, line in enumerate(lines, 1):
        if not predicate(line):
            continue
        m = re.match(r"^(#+)", line)
        level = len(m.group(1)) if m else 6
        end = len(lines)
        for j in range(i + 1, len(lines) + 1):
            l2 = lines[j - 1]
            m2 = re.match(r"^(#+)\s", l2)
            if m2 and len(m2.group(1)) <= level:
                end = j - 1
                break
        return i, end
    return None


def _split_clause_tokens(clauses: str) -> list[str]:
    s = str(clauses or "").replace("，", "、").replace(",", "、")
    out: list[str] = []
    for token in [x.strip() for x in s.split("、") if x.strip()]:
        m = re.match(r"^§?\s*(\d+(?:\.\d+)*)\s*至\s*§?\s*(\d+(?:\.\d+)*)$", token)
        if m:
            a, b = m.group(1), m.group(2)
            if "." not in a and "." not in b:
                for n in range(int(a), int(b) + 1):
                    out.append(str(n))
            else:
                out.extend([a, b])
            continue
        t = token.strip().lstrip("§").strip()
        m = re.match(r"^第\s*(\d+(?:\.\d+)*)\s*[章节]$", t)
        if m:
            t = m.group(1)
        out.append(t)
    return out


def _clause_heading_range(lines: list[str], num: str):
    pat = re.compile(rf"^(#{{1,6}})\s*§?{re.escape(num)}(?:\s|、|$)")
    for i, line in enumerate(lines, 1):
        m = pat.match(line)
        if not m:
            continue
        level = len(m.group(1))
        end = len(lines)
        for j in range(i + 1, len(lines) + 1):
            m2 = re.match(r"^(#{1,6})\s", lines[j - 1])
            if m2 and len(m2.group(1)) <= level:
                end = j - 1
                break
        return i, end
    return None


def _add_clause_readings(out: list[dict], file_rel: str, clauses: str,
                         purpose: str) -> None:
    p = ROOT / file_rel
    if not p.is_file():
        raise ValueError(f"条款文件不存在：{file_rel}")
    lines = read_text(p).splitlines()
    seen = {(str(x.get("path")), x.get("start"), x.get("end")) for x in out}
    for tok in _split_clause_tokens(clauses):
        rng = _clause_heading_range(lines, tok)
        if rng is None:
            raise ValueError(f"条款锚缺失：{file_rel} §{tok}")
        start, end = rng
        if not (1 <= start <= end <= len(lines)):
            raise ValueError(f"条款行段越界：{file_rel} §{tok} {start}-{end}")
        key = (file_rel, start, end)
        if key in seen:
            continue
        seen.add(key)
        out.append({"kind": "规则", "path": file_rel, "start": start, "end": end,
                    "purpose": f"{purpose}（§{tok}）"})


def _anchor_section(lines: list[str], num: str, title: str, label: str):
    """按稳定节号取行段并核标题含预期题名；缺失或题名不符即报错。"""
    rng = _clause_heading_range(lines, num)
    if rng is None:
        raise ValueError(f"{label} 条款锚缺失：§{num}")
    heading = lines[rng[0] - 1]
    if title and title not in heading:
        raise ValueError(f"{label} 条款锚标题不符：§{num} 应含「{title}」，实为「{heading}」")
    return rng


def _parse_inputs(model_version: str) -> list[dict]:
    """模型 4.0 来源清单的附加解析输入：《作业指南概要设计》§3.2 状态与守卫。"""
    if str(model_version) != "4.0":
        return []
    p = ROOT / GUIDE_OVERVIEW_REL
    if not p.is_file():
        raise ValueError(f"《作业指南概要设计》不存在：{GUIDE_OVERVIEW_REL}")
    return [{"path": GUIDE_OVERVIEW_REL, "fp": sha8(p),
             "lines": len(read_text(p).splitlines()),
             "purpose": "运行模型（模型 4.0）每步五阶段与过步条件（§3.2）"}]


def check_inputs(entry: dict, label: str, frozen: bool = False) -> None:
    """核来源清单登记的附加解析输入指纹；不符即拒。frozen 为真时来源属摘录者按索引所记指纹核。"""
    for inp in entry.get("inputs") or []:
        if not isinstance(inp, dict):
            raise ValueError(f"{label} 输入记录格式不合")
        rel = str(inp.get("path") or "").strip()
        fp = str(inp.get("fp") or "").strip()
        if not rel or not fp:
            raise ValueError(f"{label} 输入记录缺 path 或 fp")
        if frozen:
            rec = source_record(rel)
            if rec is not None:
                if str(rec.get("fp") or "") != fp:
                    raise ValueError(f"{label} 输入指纹不符：{rel} 记 {fp}，摘录 {rec.get('fp')}；重跑 清单接入 解析")
                continue
        p = Path(rel)
        p = p if p.is_absolute() else ROOT / p
        if not p.is_file():
            raise ValueError(f"{label} 输入不存在：{rel}")
        if sha8(p) != fp:
            raise ValueError(f"{label} 输入指纹不符：{rel} 记 {fp}，现行 {sha8(p)}；重跑 清单接入 解析")


def _inputs_problem(entry: dict) -> str:
    try:
        check_inputs(entry, "清单")
    except ValueError as exc:
        return str(exc)
    return ""


def v3_required_reading(guide_text: str, sid: str, source_label: str,
                        model_version: str = "4.0", stage_name: str = "") -> list[dict]:
    """每步必读依据：本步判据、每步闭环、过步条件、审查规则、按步规则条款与模板。

    模型 3.0 读旧 00 号节号（7.x、5.8、8.7），保留旧夹具行为；
    模型 4.0 读新 00 号 6.x 与 7.7，过步条件改读《作业指南概要设计》§3.2。
    """
    lines = guide_text.splitlines()
    out: list[dict] = []
    if str(model_version) == "3.0":
        r7 = _section_range(lines, lambda l: bool(re.match(rf"^###\s+7\.{re.escape(sid)}(?:\s|$)", l)))
        if r7:
            out.append({"kind": "规则", "path": source_label, "start": r7[0], "end": r7[1],
                        "purpose": f"第 {sid} 阶段判据（§7.{sid}）"})
        re2 = _section_range(lines, lambda l: bool(re.match(r"^###\s+5\.8(?:\s|$)", l)))
        if re2:
            out.append({"kind": "规则", "path": source_label, "start": re2[0], "end": re2[1],
                        "purpose": "每步五阶段与过步条件"})
        re4 = _section_range(lines, lambda l: bool(re.match(r"^###\s+8\.7(?:\s|$)", l)))
        if re4:
            out.append({"kind": "规则", "path": source_label, "start": re4[0], "end": re4[1],
                        "purpose": "按等级三类审查与过程末文档质量审核规则"})
    else:
        r_stage = _anchor_section(lines, f"6.{sid}", stage_name, source_label)
        out.append({"kind": "规则", "path": source_label, "start": r_stage[0], "end": r_stage[1],
                    "purpose": f"第 {sid} 阶段判据（§6.{sid}）"})
        p07 = ROOT / GUIDE_OVERVIEW_REL
        if not p07.is_file():
            raise ValueError(f"《作业指南概要设计》不存在：{GUIDE_OVERVIEW_REL}")
        r07 = _anchor_section(read_text(p07).splitlines(), "3.2", "状态与守卫", GUIDE_OVERVIEW_REL)
        out.append({"kind": "规则", "path": GUIDE_OVERVIEW_REL, "start": r07[0], "end": r07[1],
                    "purpose": "每步五阶段与过步条件"})
        r77 = _anchor_section(lines, "7.7", "按等级的三类审查与过程末文档质量审核", source_label)
        out.append({"kind": "规则", "path": source_label, "start": r77[0], "end": r77[1],
                    "purpose": "按等级三类审查与过程末文档质量审核规则"})
    d51 = _section_range(lines, lambda l: ("研读记录（模型 4.0）" in l or "研读记录（模型 3.0）" in l) and l.startswith("#"))
    if d51:
        out.append({"kind": "模板", "path": source_label, "start": d51[0], "end": d51[1],
                    "purpose": "研读记录模板 D-5-1 表头与栏目"})
    d52 = _section_range(lines, lambda l: ("生成说明（模型 4.0）" in l or "生成说明（模型 3.0）" in l) and l.startswith("#"))
    if d52:
        out.append({"kind": "模板", "path": source_label, "start": d52[0], "end": d52[1],
                    "purpose": "生成说明模板 D-5-2 表头与栏目"})
    d55 = _section_range(lines, lambda l: ("审查拆分方案（模型 4.0）" in l or "审查拆分方案（模型 3.0）" in l) and l.startswith("#"))
    if d55:
        out.append({"kind": "模板", "path": source_label, "start": d55[0], "end": d55[1],
                    "purpose": "审查拆分方案模板 D-5-5"})
    reg = load_rule_registry()
    # 审查规则：五个等级共读同一组，不按等级过滤
    rr = reg.get("review_rules") or {}
    uniq: dict[tuple[str, str], dict] = {}
    for lvl in ("一般", "合格", "良好", "优秀", "优加"):
        for item in (rr.get(lvl) or {}).get("clauses") or []:
            f = str(item.get("file") or "").strip()
            c = str(item.get("clauses") or "").strip()
            if f and c:
                uniq.setdefault((f, c), item)
    for f, c in uniq:
        _add_clause_readings(out, f, c, "审查规则")
    # 每步规则条款：00 号 6.x 判据点到的 01、02 号条款
    sc = ((reg.get("step_clauses") or {}).get("steps") or {}).get(str(sid)) or []
    for item in sc:
        f = str(item.get("file") or "").strip()
        c = str(item.get("clauses") or "").strip()
        if f and c:
            _add_clause_readings(out, f, c, f"第 {sid} 步规则条款")
    if str(model_version) != "3.0":
        out = resolve_excerpt_entries(out)
    return out


def parse_steps_v3(guide_text: str, source_label: str = "",
                   model_version: str = "4.0") -> tuple[list[dict], str]:
    """模型 3.0 与 4.0：4.0 解析表C-1 七阶段 46 步表，3.0 解析旧三列表；模型版本与表式须一致。"""
    mv = str(model_version or "4.0").strip()
    want_new = mv != "3.0"
    err_none = ("未找到模型 4.0 步骤表（表头须含 阶段、检查点、通用步骤编号、步骤名称；见 00 号表C-1）"
                if want_new else
                "未找到模型 3.0 步骤表（表头须含 步、步名、工序；旧版表C-1）")
    candidates = [t for t in parse_tables(guide_text) if is_v3_step_table(t)]
    if not candidates:
        return [], err_none
    steps = []
    for t in candidates:
        header = t["header"]
        new_format = any(("通用步骤编号" in h or "步骤号" in h) for h in header) and any("检查点" in h for h in header)
        if new_format != want_new:
            continue
        if new_format:
            stage_order = []
            stage_map = {}
            last_stage = ""
            for ln, cells in t["rows"]:
                stg = row_get(cells, header, "阶段").strip() or last_stage
                last_stage = stg
                sid = (row_get(cells, header, "通用步骤编号").strip()
                       or row_get(cells, header, "步骤号").strip())
                name = row_get(cells, header, "步骤名称").strip()
                cp = row_get(cells, header, "检查点").strip()
                role = row_get(cells, header, "角色").strip() or "主笔"
                out_cell = row_get(cells, header, "产出与落点").strip()
                crit = row_get(cells, header, "判据").strip()
                if not stg or not sid or not name:
                    continue
                if stg not in stage_map:
                    stage_order.append(stg)
                    stage_map[stg] = {"rows": [], "substeps": [], "checkpoints": []}
                if cp and cp not in stage_map[stg]["checkpoints"]:
                    stage_map[stg]["checkpoints"].append(cp)
                outs = [x.strip() for x in re.split(r"[；;]", out_cell) if x.strip()]
                sub = {"id": sid, "name": name, "checkpoint": cp, "role": role,
                       "criteria_ref": crit, "outputs": outs}
                stage_map[stg]["substeps"].append(sub)
                stage_map[stg]["rows"].append((ln, cells))
            if not stage_order:
                continue
            for idx, stg in enumerate(stage_order, 1):
                info = stage_map[stg]
                substeps = info["substeps"]
                outputs = []
                for sub in substeps:
                    outputs.extend(sub.get("outputs") or [])
                steps.append({
                    "id": str(idx),
                    "name": stg,
                    "stage": stg,
                    "action": "；".join(info["checkpoints"]) or "；".join(
                        f"{s['id']} {s['name']}" for s in substeps),
                    "inputs": [],
                    "outputs": list(dict.fromkeys(outputs)),
                    "substeps": substeps,
                    "checkpoints": [{"id": cp.split()[0], "name": " ".join(cp.split()[1:])}
                                    for cp in info["checkpoints"]],
                    "required_reading": v3_required_reading(guide_text, str(idx), source_label, "4.0", stg),
                    "generation_note": True,
                    "review_process": {"surfaces": ["读前与引据", "件齐与模板", "证据与台账", "生成说明与产出一致性"],
                                       "max_items": 12},
                    "review_quality": {"role": "资深专家", "dimensions": ["规则忠实性", "内容准确完整", "结构逻辑", "表达可读性"],
                                       "max_items": 10, "max_chars": 3000},
                    "max_rounds": 1,
                    "stop": "按等级停点",
                    "load_bearing": [],
                    "criteria": {"line": info["rows"][0][0], "clause": "表C-1", "quote": stg},
                    "evidence": "读据；研读记录；生成说明；按等级所需审核回执与过程末审核回执",
                    "role": "主笔",
                    "forbidden": "全库、别步产出、别路回执",
                    "monitor": "开",
                    "split": "按特征",
                    "work_dir": str(idx),
                    "gate": [GATE_DEFAULT],
                    "source": source_label,
                    "model_version": "4.0",
                })
            continue
        # legacy 3.0 format
        for ln, cells in t["rows"]:
            sid = row_get(cells, header, "步").strip() or row_get(cells, header, "步号").strip()
            name = row_get(cells, header, "步名").strip()
            proc_text = row_get(cells, header, "工序").strip()
            if not sid or not name or not re.fullmatch(r"\d+", sid):
                continue
            substeps = []
            for part in [p.strip() for p in proc_text.split("、") if p.strip()]:
                m = SUBSTEP_RE.search(part)
                if not m:
                    continue
                sub_id, sub_name, orig = m.group(1), m.group(2).strip(), m.group(3).strip()
                substeps.append({
                    "id": sub_id,
                    "name": sub_name,
                    "orig_steps": orig,
                    "outputs": list(SUBSTEP_OUTPUTS.get(sub_id, [])),
                })
            if not substeps:
                return [], f"步 {sid} 没有解析出工序：{proc_text}"
            outputs = []
            for sub in substeps:
                outputs.extend(sub["outputs"])
            steps.append({
                "id": sid,
                "name": name,
                "stage": name,
                "action": "；".join(f"{s['id']} {s['name']}" for s in substeps),
                "inputs": [],
                "outputs": list(dict.fromkeys(outputs)),
                "substeps": substeps,
                "required_reading": v3_required_reading(guide_text, sid, source_label, "3.0", name),
                "generation_note": True,
                "review_process": {"surfaces": ["读前与引据", "件齐与模板", "证据与台账", "生成说明与产出一致性"],
                                   "max_items": 12},
                "review_quality": {"role": "资深专家", "dimensions": ["规则忠实性", "内容准确完整", "结构逻辑", "表达可读性"],
                                   "max_items": 10, "max_chars": 3000},
                "max_rounds": 1,
                "stop": "按等级停点",
                "load_bearing": [],
                "criteria": {"line": ln, "clause": "表C-1", "quote": name},
                "evidence": "读据；研读记录；生成说明；按等级所需审核回执与过程末审核回执",
                "role": "主笔",
                "forbidden": "全库、别步产出、别路回执",
                "monitor": "开",
                "split": "按特征",
                "work_dir": sid,
                "gate": [GATE_DEFAULT],
                "source": source_label,
                "model_version": "3.0",
            })
    if not steps:
        return [], err_none
    if str(model_version or "4.0") != "3.0":
        for s in steps:
            s["required_reading"] = _dedupe_reading(s.get("required_reading") or [])
    return steps, ""


def backfill_stop(path: Path) -> int:
    """给旧清单补六个停点字段；stop 原文、步号与确认人不动。"""
    if not path.is_file():
        print(f"清单不存在：{path}")
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"清单读不了：{exc}")
        return 2
    steps = data.get("steps") or []
    if not steps:
        print("清单没有步骤")
        return 1
    for s in steps:
        base = {k: v for k, v in s.items()
                if k not in ("stop_point", "stop_type", "stop_id",
                             "stop_condition", "confirm_role", "stop_auth")}
        override = stop_type_override(str(s.get("stop") or ""))
        info = stop_info({**base,
                          "stop_point": "停" if override else "",
                          "stop_type": override})
        s["stop_point"] = "停" if info["point"] else "不停"
        s["stop_type"] = info["type"]
        s["stop_id"] = info["id"]
        s["stop_condition"] = info["condition"]
        s["confirm_role"] = info["confirm_role"]
        s["stop_auth"] = info["auth"]
    data["stop_schema"] = 1
    data["stop_backfilled_at"] = datetime.now().isoformat(timespec="seconds")
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"已回填 {len(steps)} 步：{path}")
    return 0


def _main_解析() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--model-version", default="4.0",
                    help="模型版本；4.0 为缺省，按 00 号表C-1 七阶段 46 步与 22 检查点表；3.0 旧批须显式传，2.0 已归档")
    ap.add_argument("--source-manual", action="store_true",
                    help="类型手册十列表模式：解析手册型步骤表，产出 model_version=3.0 的类型来源清单")
    ap.add_argument("--step-list-dir", default="",
                    help="类型来源清单的步骤清单目录；--source-manual 时显式指定，不再从 --guide 路径猜")
    ap.add_argument("--backfill-stop", default="",
                    help="给旧清单补六个停点字段；只增字段，不改步与确认人")
    args = ap.parse_args()

    if args.backfill_stop:
        return backfill_stop(Path(args.backfill_stop))
    if args.confirm and not args.confirmer.strip():
        print("加 --confirm 必须给 --confirmer")
        return 2
    if not args.guide:
        print("解析清单须 --guide")
        return 2
    if not args.source_manual and not args.profile:
        print("解析清单须 --guide 与 --profile；类型来源清单用 --source-manual")
        return 2
    if args.source_manual and args.model_version not in ("3.0", "4.0"):
        print("--source-manual 只办模型版本 3.0 与 4.0")
        return 2

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    profile_name = args.profile or "doc-authoring"
    profile = load_profile(profile_name)
    source_label = (str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide))
    guide_text = read_text(guide)
    try:
        if args.source_manual:
            steps, err = parse_steps(guide_text, source_label)
            if err and err.startswith("未找到步骤表") and args.step_list_dir:
                cand_dir = Path(args.step_list_dir)
                cand_dir = cand_dir if cand_dir.is_absolute() else ROOT / cand_dir
                cand = cand_dir / "02-步骤表源.md"
                if cand.is_file():
                    guide = cand
                    source_label = (str(guide.relative_to(ROOT)).replace("\\", "/")
                                    if guide.is_relative_to(ROOT) else str(guide))
                    guide_text = read_text(guide)
                    steps, err = parse_steps(guide_text, source_label)
        elif args.model_version in ("3.0", "4.0"):
            steps, err = parse_steps_v3(guide_text, source_label, args.model_version)
        else:
            steps, err = parse_steps(guide_text, source_label)
    except ValueError as exc:
        print(f"条款锚解析失败：{exc}")
        return 1
    if err:
        print(err)
        return 1
    if not steps:
        print("步骤表没有行")
        return 1

    gate_default = profile.get("gate_default") or [GATE_DEFAULT]
    step_gates = profile.get("step_gates") or {}
    split_steps = set(profile.get("split_steps") or [])
    split_default = profile.get("split_default", "按特征")
    for s in steps:
        s["gate"] = list(gate_default)
        for pattern, cmds in step_gates.items():
            if fnmatch.fnmatch(s["id"], pattern):
                s["gate"] = list(cmds)
                break
        if s["id"] in split_steps:
            s["split"] = "必拆"
        elif s["split"] != "必拆":
            s["split"] = split_default

    fp = sha8(guide)
    print(f"指南 {guide}")
    print(f"指纹 {fp}")
    print(f"步数 {len(steps)}")
    print("")
    print("| 步号 | 名称 | 动作 | 产出 | 判据 | 拆分 | 工作目录 |")
    print("|---|---|---|---|---|---|---|")
    for s in steps:
        crit = s["criteria"].get("clause") or s["criteria"]["line"]
        print(f"| {s['id']} | {s['name']} | {s['action']} | "
              f"{'；'.join(s['outputs'])} | {crit} | {s['split']} | {s['work_dir']} |")

    if not args.confirm:
        print("\n未加 --confirm，只打印，不落盘。")
        return 0

    model_version = ("3.0" if args.source_manual
                     else str(steps[0].get("model_version") or args.model_version or "4.0"))
    kind = "类型来源清单" if args.source_manual else "来源清单"
    manifest = {
        "guide": {
            "path": str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide),
            "fp": fp,
            "lines": len(guide_text.splitlines()),
            "section_anchor": step_table_anchor(guide_text),
        },
        "profile": profile_name if not args.source_manual else "doc-authoring",
        "mode": profile.get("mode", "base"),
        "model_version": model_version,
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed_by": args.confirmer.strip(),
        "kind": kind,
        "count": len(steps),
        "steps": steps,
    }
    extra_inputs = _parse_inputs(model_version)
    if extra_inputs:
        manifest["inputs"] = extra_inputs
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = ROOT / out
    elif args.source_manual and args.step_list_dir:
        out_dir = Path(args.step_list_dir)
        if not out_dir.is_absolute():
            out_dir = ROOT / out_dir
        out = out_dir / "01-来源清单.json"
    elif args.source_manual:
        out = step_list_dir(guide) / "01-来源清单.json"
    else:
        out = (step_list_dir(guide) / (path_of("steplist.general").name if str(manifest.get("model_version")) == "4.0" else path_of("steplist.legacy_source").name)
               if args.model_version in ("3.0", "4.0")
               else step_list_dir(guide) / "01-来源清单.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"\n步骤执行清单已冻结：{out}")
    return 0


STEP_LIST_DIR = path_of("steplist.dir")
def load_json(path: Path) -> dict:
    return json.loads(read_text(path))


def as_list(x) -> list[str]:
    if x is None:
        return []
    if isinstance(x, str):
        return [x]
    return [str(i) for i in x]


def guide_file(entry: dict, label: str) -> Path:
    g = entry.get("guide") or {}
    raw = str(g.get("path", "")).strip()
    if not raw:
        raise ValueError(f"{label} 缺少 guide.path")
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _v2_anchor_ok(guide_path: Path, recorded_anchor: str = "") -> bool:
    from legacy20 import legacy_anchor_ok
    return legacy_anchor_ok(guide_path, recorded_anchor)


def check_source(entry: dict, label: str) -> tuple[Path, str, list[dict]]:
    p = guide_file(entry, label)
    if not p.is_file():
        raise ValueError(f"{label} 指南不存在：{p}")
    fp = str((entry.get("guide") or {}).get("fp", "")).strip()
    if not fp:
        raise ValueError(f"{label} 缺少 guide.fp")
    now = sha8(p)
    if now != fp:
        mv = str(entry.get("model_version") or "2.0")
        anchor = str((entry.get("guide") or {}).get("section_anchor") or "")
        if mv in ("2.0", "") and _v2_anchor_ok(p, anchor):
            pass  # 指南改版未动 2.0 步骤表：按步骤表锚兼容旧指纹
        else:
            raise ValueError(f"{label} 指纹不符：清单 {fp}，现行 {now}；重跑 清单接入 解析")
    check_inputs(entry, label)
    steps = entry.get("steps") or []
    if not steps:
        raise ValueError(f"{label} 没有步骤")
    return p, now, steps


def index_steps(steps: list[dict], label: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in steps:
        sid = str(s.get("id", "")).strip()
        if not sid:
            raise ValueError(f"{label} 有步骤缺 id")
        if sid in out:
            raise ValueError(f"{label} 步号重复：{sid}")
        out[sid] = s
    return out


def compose(base: dict, owner: dict, binding: dict) -> tuple[list[dict], dict]:
    base_path, base_fp, base_steps = check_source(base, "base")
    owner_path, owner_fp, owner_steps = check_source(owner, "owner")
    base_map = index_steps(base_steps, "base")
    owner_map = index_steps(owner_steps, "owner")

    insert_after = {k: as_list(v) for k, v in (binding.get("insert_after") or {}).items()}
    overlay = {k: as_list(v) for k, v in (binding.get("overlay") or {}).items()}
    # 同号叠加：owner 步号与 base 步号相同，且绑定表 overlay 明确把该号叠到自身，属有意叠加。
    allowed_same = {oid for base_id, ids in overlay.items()
                    for oid in ids if oid == base_id}
    both = set(base_map) & set(owner_map) - allowed_same
    if both:
        raise ValueError("两套来源步号相撞：" + "、".join(sorted(both)))

    placements: dict[str, list[tuple[str, str]]] = {}
    for base_id, ids in insert_after.items():
        if base_id not in base_map:
            raise ValueError(f"insert_after 的锚点不在通用步里：{base_id}")
        for oid in ids:
            if oid not in owner_map:
                raise ValueError(f"insert_after 引用的本类步不存在：{oid}")
            placements.setdefault(oid, []).append(("insert", base_id))
    for base_id, ids in overlay.items():
        if base_id not in base_map:
            raise ValueError(f"overlay 的锚点不在通用步里：{base_id}")
        for oid in ids:
            if oid not in owner_map:
                raise ValueError(f"overlay 引用的本类步不存在：{oid}")
            placements.setdefault(oid, []).append(("overlay", base_id))

    missing = sorted(set(owner_map) - set(placements))
    if missing:
        raise ValueError("本类步未落位：" + "、".join(missing))
    dup = sorted(k for k, v in placements.items() if len(v) > 1)
    if dup:
        raise ValueError("本类步落了多处：" + "、".join(dup))

    base_source = str((base.get("guide") or {}).get("path", ""))
    owner_source = str((owner.get("guide") or {}).get("path", ""))
    composed: list[dict] = []
    inserted = 0
    for b in base_steps:
        step = dict(b)
        step["source"] = base_source
        ovs = overlay.get(str(b["id"]), [])
        if ovs:
            overlays = []
            for oid in ovs:
                ov = dict(owner_map[oid])
                ov["source"] = owner_source
                overlays.append(ov)
                step["outputs"] = list(dict.fromkeys(
                    list(step.get("outputs") or []) + list(ov.get("outputs") or [])))
                step["gate"] = list(step.get("gate") or []) + list(ov.get("gate") or [])
                if ov.get("split") == "必拆":
                    step["split"] = "必拆"
            step["overlays"] = overlays
        composed.append(step)
        for oid in insert_after.get(str(b["id"]), []):
            ins = dict(owner_map[oid])
            ins["source"] = owner_source
            ins["insert_after"] = str(b["id"])
            composed.append(ins)
            inserted += 1

    expected = len(base_steps) + inserted
    if len(composed) != expected:
        raise ValueError(f"合成步数 {len(composed)}，应为 {expected}")
    stats = {
        "base_steps": len(base_steps),
        "owner_steps": len(owner_steps),
        "inserted": inserted,
        "overlays": sum(len(v) for v in overlay.values()),
        "composed": len(composed),
        "base": {"path": base_source, "fp": base_fp, "steps": len(base_steps),
                 "section_anchor": str((base.get("guide") or {}).get("section_anchor") or "")},
        "owner": {"path": owner_source, "fp": owner_fp, "steps": len(owner_steps),
                  "section_anchor": str((owner.get("guide") or {}).get("section_anchor") or "")},
    }
    return composed, stats



PROFILE_WHITELIST = ("review_rounds", "monitor_required", "reader_test",
                     "admission_required", "segment_auth_required", "level_default")


def _steps_by_id(steps: list[dict], label: str) -> dict[str, dict]:
    out = {}
    for st in steps:
        sid = str(st.get("id", "")).strip()
        if not sid:
            raise ValueError(f"{label} 有步骤缺 id")
        if sid in out:
            raise ValueError(f"{label} 步号重复：{sid}")
        out[sid] = st
    return out


def _dedupe_reading(entries: list[dict]) -> list[dict]:
    """必读项去重并并段：同一文件重叠、相邻或相差 5 行以内的行段并成一段。"""
    clean: list[dict] = []
    seen = set()
    for e in entries:
        if not isinstance(e, dict):
            continue
        key = (str(e.get("kind", "")), str(e.get("path", "")),
               str(e.get("start", "")), str(e.get("end", "")),
               str(e.get("purpose", "")))
        if key in seen:
            continue
        seen.add(key)
        clean.append(dict(e))

    def _to_int(v):
        try:
            return int(str(v).strip())
        except (TypeError, ValueError):
            return None

    # 按文件分行段：重叠、相邻或相差 5 行以内的并簇。
    passthrough: list[dict] = []
    by_path: dict[str, list[dict]] = {}
    for idx, e in enumerate(clean):
        path = str(e.get("path") or "").strip()
        start, end = _to_int(e.get("start")), _to_int(e.get("end"))
        if not path or start is None or end is None:
            passthrough.append({"idx": idx, "entry": e})
            continue
        by_path.setdefault(path, []).append(
            {"idx": idx, "entry": e, "start": start, "end": end})

    out_items: list[tuple[int, dict]] = [(p["idx"], p["entry"]) for p in passthrough]
    for path, items in by_path.items():
        items.sort(key=lambda x: (x["start"], x["end"], x["idx"]))
        clusters: list[list[dict]] = []
        for it in items:
            if clusters and it["start"] <= max(x["end"] for x in clusters[-1]) + 5:
                clusters[-1].append(it)
            else:
                clusters.append([it])
        for group in clusters:
            if len(group) == 1:
                out_items.append((group[0]["idx"], group[0]["entry"]))
                continue
            group_order = sorted(group, key=lambda x: x["idx"])
            base = dict(group_order[0]["entry"])
            base["path"] = path
            base["start"] = min(x["start"] for x in group)
            base["end"] = max(x["end"] for x in group)

            def _join(field: str) -> str:
                vals: list[str] = []
                for x in group_order:
                    v = str(x["entry"].get(field) or "").strip()
                    if v and v not in vals:
                        vals.append(v)
                return "；".join(vals)

            base["kind"] = _join("kind")
            base["purpose"] = _join("purpose")
            if "section_anchor" in base:
                base["section_anchor"] = _join("section_anchor")
            out_items.append((min(x["idx"] for x in group), base))
    out_items.sort(key=lambda x: x[0])
    return [entry for _, entry in out_items]


def compose_binding(base: dict, binding: dict, owner: dict | None,
                    binding_path: Path) -> tuple[list[dict], dict, dict, dict, dict]:
    """按类型绑定合成执行清单：返回 steps, stats, stage_blocks, stop_trigger_steps, effective_profile。"""
    base_path, base_fp, base_steps = check_source(base, "base")
    base_mv = str(base.get("model_version") or "2.0")
    if base_mv not in ("3.0", "4.0"):
        raise ValueError(f"base model_version 必须为 3.0 或 4.0，现为 {base_mv}")
    binding_fp = sha8(binding_path)
    manual_rec = binding.get("manual") or {}
    manual_path = resolve_tool_rel(str(manual_rec.get("path") or ""))
    if not manual_path.is_file():
        raise ValueError(f"binding.manual 文件不存在：{manual_rec.get('path')}")
    if str(manual_rec.get("fp") or "") != sha8(manual_path):
        raise ValueError("binding.manual.fp 与现行手册指纹不符")
    bsrc_rec = binding.get("binding_source")
    if isinstance(bsrc_rec, dict) and bsrc_rec:
        bsp = resolve_tool_rel(str(bsrc_rec.get("path") or ""))
        if not bsp.is_file():
            raise ValueError(f"binding.binding_source 文件不存在：{bsrc_rec.get('path')}")
        if str(bsrc_rec.get("fp") or "") != sha8(bsp):
            raise ValueError("binding.binding_source.fp 与现行类型概要设计指纹不符")
    source_info = binding.get("source_list")
    placements = binding.get("placements")
    if not isinstance(placements, list):
        raise ValueError("binding.placements 必须为数组")
    owner_steps: list[dict] = []
    if source_info is None:
        if placements:
            raise ValueError("source_list 为 null 时 placements 必须为空")
        if owner is not None:
            raise ValueError("空叠加不读 owner")
        owner_source = None
        owner_fp = ""
    else:
        if owner is None:
            raise ValueError("绑定有 source_list，合成须 --owner")
        sp = resolve_tool_rel(str((source_info or {}).get("path") or ""))
        if not sp.is_file():
            raise ValueError(f"来源清单不存在：{(source_info or {}).get('path')}")
        if sha8(sp) != str((source_info or {}).get("fp") or ""):
            raise ValueError("source_list.fp 与现行来源清单不符")
        if str((source_info or {}).get("model_version")) not in ("3.0", "4.0"):
            raise ValueError("source_list.model_version 必须为 3.0 或 4.0")
        owner_path, owner_fp, owner_steps = check_source(owner, "owner")
        owner_source = str((owner.get("guide") or {}).get("path", ""))
        if len(owner_steps) != len(placements):
            raise ValueError(f"placements 覆盖 {len(placements)} 步，来源清单 {len(owner_steps)} 步；须一一覆盖")
        owner_map = _steps_by_id(owner_steps, "owner")
        seen_src = set()
        for p in placements:
            src = str(p.get("source_step") or "")
            if src not in owner_map:
                raise ValueError(f"placements 引用的来源步不存在：{src}")
            if src in seen_src:
                raise ValueError(f"placements 来源步重复：{src}")
            seen_src.add(src)
        if seen_src != set(owner_map):
            raise ValueError("placements 未覆盖全部来源步：" + "、".join(sorted(set(owner_map) - seen_src)))
    base_map = _steps_by_id(base_steps, "base")
    if set(base_map) != {str(i) for i in range(1, 8)}:
        raise ValueError("base 不是 00 号现行或 3.0 七步基表")
    # validate placements
    seen_t = set(); seen_order = set(); placement_map = {}
    for p in placements:
        if not isinstance(p, dict):
            raise ValueError("placements 项不是对象")
        tid = str(p.get("t_id") or "")
        if not re.fullmatch(r"T-\d{2}", tid):
            raise ValueError(f"t_id 写法不合：{tid}")
        if tid in seen_t:
            raise ValueError(f"t_id 重复：{tid}")
        seen_t.add(tid)
        bs = p.get("base_step")
        if not isinstance(bs, int) or not 1 <= bs <= 7:
            raise ValueError(f"base_step 越界：{bs}")
        order = p.get("order")
        if not isinstance(order, int):
            raise ValueError(f"order 必须为整数：{order}")
        if (bs, order) in seen_order:
            raise ValueError(f"base_step/order 重复：{bs}/{order}")
        seen_order.add((bs, order))
        placement_map[str(p.get("source_step"))] = p
    type_steps = []
    if source_info is not None:
        for p in placements:
            src = owner_map[str(p.get("source_step"))]
            st = dict(src)
            tid = str(p["t_id"])
            bs = int(p["base_step"])
            st["id"] = tid
            st["t_id"] = tid
            st["source_step"] = str(p.get("source_step"))
            st["base_step"] = bs
            st["order"] = int(p["order"])
            st["stage"] = str(base_map[str(bs)].get("stage") or base_map[str(bs)].get("name") or "")
            st["work_dir"] = tid
            st["source"] = owner_source or str(src.get("source") or "")
            type_steps.append(st)
    req = _dedupe_reading(binding.get("required_reading") or [])
    if req:
        for st in base_steps:
            existing = list(st.get("required_reading") or [])
            st["required_reading"] = _dedupe_reading(existing + req)
    # 方案一：顶层只有七个编制阶段；特有步骤按 base_step 与 order 并入所属阶段的编制步骤序列，
    # 每步带 source_kind（通用步骤／特有步骤）。
    attached: dict[str, list[dict]] = {}
    for st in type_steps:
        attached.setdefault(str(st["base_step"]), []).append(st)
    composed = []
    stage_blocks = {}
    stop_trigger_steps = {}
    for i in range(1, 8):
        bid = str(i)
        b = dict(base_map[bid])
        b["source"] = str((base.get("guide") or {}).get("path", ""))
        b["base_step"] = i
        b["stage"] = str(b.get("stage") or b.get("name") or "")
        subs: list[dict] = []
        for sub in (b.get("substeps") or []):
            s = dict(sub)
            s["source_kind"] = "通用步骤"
            subs.append(s)
        outs = list(b.get("outputs") or [])
        for ts in sorted(attached.get(bid, []), key=lambda x: x.get("order", 0)):
            t = dict(ts)
            t["source_kind"] = "特有步骤"
            crit = t.get("criteria") or {}
            if not t.get("criteria_ref"):
                t["criteria_ref"] = str(crit.get("clause") or "")
            if not t.get("checkpoint"):
                t["checkpoint"] = "—"
            subs.append(t)
            outs.extend(t.get("outputs") or [])
        b["substeps"] = subs
        b["outputs"] = list(dict.fromkeys(outs))
        composed.append(b)
        stage_blocks[bid] = [bid]
        stop_trigger_steps[bid] = bid
    # effective profile
    base_profile_path = find_profile("doc-authoring")
    if base_profile_path is None:
        raise ValueError("找不到基础档型 doc-authoring")
    base_profile = load_profile("doc-authoring")
    ov = dict((binding.get("profile") or {}).get("overrides") or {})
    unknown = [k for k in ov if k not in PROFILE_WHITELIST]
    if unknown:
        raise ValueError("绑定档型覆盖越界：" + "、".join(map(str, unknown)))
    effective = dict(base_profile)
    for k, v in ov.items():
        effective[k] = v
    effective["admission_required"] = True
    effective["base_profile"] = "doc-authoring"
    effective["base_profile_fp"] = sha8(base_profile_path)
    effective["binding_fp"] = binding_fp
    stats = {
        "base_steps": len(base_steps),
        "owner_steps": len(owner_steps),
        "inserted": len(type_steps),
        "overlays": 0,
        "composed": len(composed),
        "base": {"path": str((base.get("guide") or {}).get("path", "")), "fp": base_fp,
                 "steps": len(base_steps), "section_anchor": str((base.get("guide") or {}).get("section_anchor") or "")},
        "owner": (None if owner is None else {
            "path": str((owner.get("guide") or {}).get("path", "")),
            "fp": owner_fp, "steps": len(owner_steps),
            "section_anchor": str((owner.get("guide") or {}).get("section_anchor") or "")}),
    }
    return composed, stats, stage_blocks, stop_trigger_steps, {"effective": effective, "base_path": base_profile_path}


def cmd_compose(args) -> int:
    base = load_json(Path(args.base))
    binding_path = Path(args.binding) if args.binding else None
    if binding_path is None:
        if not args.owner:
            print("旧路径合成须 --binding 或 --owner")
            return 2
        owner = load_json(Path(args.owner))
        owner_stem = step_list_name(Path(str((owner.get("guide") or {}).get("path", ""))))
        binding_path = STEP_LIST_DIR / owner_stem / "02-合成绑定表.json"
    if not binding_path.is_absolute():
        here_p = (Path.cwd() / binding_path)
        binding_path = (here_p if here_p.is_file() else (ROOT / binding_path)).resolve()
    if not binding_path.is_file():
        print(f"绑定表不存在：{binding_path}")
        return 2
    binding = load_json(binding_path)
    is_new = isinstance(binding, dict) and ("schema_version" in binding or "binding_id" in binding)
    if is_new:
        owner = load_json(Path(args.owner)) if args.owner else None
        if owner is None:
            src_info = binding.get("source_list")
            if isinstance(src_info, dict) and str(src_info.get("path") or "").strip():
                sp = resolve_tool_rel(str(src_info.get("path")))
                if sp.is_file():
                    owner = load_json(sp)
        try:
            steps, stats, stage_blocks, stop_trigger_steps, prof = compose_binding(
                base, binding, owner, binding_path)
        except ValueError as exc:
            print(str(exc))
            return 1
        out_path = Path(args.out) if args.out else resolve_tool_rel(str(binding.get("step_list_dir"))) / "03-执行清单.json"
        if not out_path.is_absolute():
            out_path = ROOT / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        profile_path = out_path.parent / "04-有效档型.json"
        profile_path.write_bytes((json.dumps(prof["effective"], ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        profile_fp = sha8(profile_path)
        manual = binding.get("manual") or {}
        bsrec = binding.get("binding_source") if isinstance(binding.get("binding_source"), dict) else {}
        payload = {
            "kind": "执行清单",
            "mode": str(binding.get("mode") or "extend"),
            "model_version": str(base.get("model_version") or "4.0"),
            "guide": base.get("guide") or {},
            "inputs": base.get("inputs") or [],
            "profile": "doc-authoring",
            "type_binding": {
                "binding_path": (binding_path.resolve().relative_to(ROOT.resolve()).as_posix()
                                 if binding_path.resolve().is_relative_to(ROOT.resolve())
                                 else str(binding_path)),
                "binding_fp": sha8(binding_path),
                "manual_path": str(manual.get("path") or ""),
                "manual_fp": str(manual.get("fp") or ""),
                "binding_source_path": str((bsrec or {}).get("path") or ""),
                "binding_source_fp": str((bsrec or {}).get("fp") or ""),
                "step_list_dir": str(binding.get("step_list_dir") or ""),
            },
            "binding": {
                "base": stats["base"],
                "owner": stats["owner"],
                "placements": binding.get("placements") or [],
            },
            "effective_profile": {
                "path": str(profile_path.relative_to(ROOT)).replace("\\", "/") if profile_path.is_relative_to(ROOT) else str(profile_path),
                "fp": profile_fp,
            },
            "stage_blocks": stage_blocks,
            "stop_trigger_steps": stop_trigger_steps,
            "count": len(steps),
            "confirmed_at": "",
            "confirmed_by": "",
            "steps": steps,
        }
        if args.confirm:
            payload["confirmed_at"] = datetime.now().isoformat(timespec="seconds")
            payload["confirmed_by"] = args.confirmer.strip()
        out_path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"通用 {stats['base_steps']} 步；本类 {stats['owner_steps']} 步；插入 {stats['inserted']}；合成 {stats['composed']} 步")
        print(f"已写 {out_path}；有效档型 {profile_path}")
        if not args.confirm:
            print("未加 --confirm，清单未冻结；批次管理 开工 不认。")
        return 0
    # legacy path
    if not args.owner:
        print("旧路径合成须 --owner")
        return 2
    owner = load_json(Path(args.owner))
    owner_stem = step_list_name(Path(str((owner.get("guide") or {}).get("path", ""))))
    out_path = (Path(args.out) if args.out else STEP_LIST_DIR / owner_stem / "03-执行清单.json")
    mode = str(binding.get("mode", "extend")).strip()
    if mode != "extend":
        print(f"绑定表模式 {mode}；合成只办 extend，base 与 replace 不合成")
        return 2
    try:
        steps, stats = compose(base, owner, binding)
    except ValueError as exc:
        print(str(exc))
        return 1
    base_mv = str(base.get("model_version") or "2.0")
    owner_mv = str(owner.get("model_version") or base_mv)
    if base_mv != owner_mv:
        print(f"版本不符：base model_version={base_mv}，owner model_version={owner_mv}")
        return 1
    payload = {
        "kind": "执行清单",
        "mode": mode,
        "model_version": owner_mv,
        "guide": owner.get("guide") or {},
        "profile": owner.get("profile") or base.get("profile") or "",
        "binding": {
            "base": stats["base"],
            "owner": stats["owner"],
            "insert_after": binding.get("insert_after") or {},
            "overlay": binding.get("overlay") or {},
        },
        "count": len(steps),
        "confirmed_at": "",
        "confirmed_by": "",
        "steps": steps,
    }
    if args.confirm:
        payload["confirmed_at"] = datetime.now().isoformat(timespec="seconds")
        payload["confirmed_by"] = args.confirmer.strip()
    out = out_path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"通用 {stats['base_steps']} 步；本类 {stats['owner_steps']} 步；"
          f"插入 {stats['inserted']}；叠加 {stats['overlays']}；合成 {stats['composed']} 步")
    print(f"通用指纹 {stats['base']['fp']}；本类指纹 {stats['owner']['fp']}")
    print(f"已写 {out}")
    if not args.confirm:
        print("未加 --confirm，清单未冻结；批次管理 开工 不认。")
    return 0


def step_table(path: Path):
    return next((t for t in parse_tables(read_text(path)) if is_step_table(t)), None)


def audit_status(guide: Path, check_dir: Path) -> tuple[str, str]:
    stem = step_list_name(guide)
    d = check_dir / stem
    composed = d / "03-执行清单.json"
    source = d / "01-来源清单.json"
    source3 = d / path_of("steplist.general").name
    if not source3.is_file():
        source3 = d / path_of("steplist.legacy_source").name
    if not d.is_dir():
        composed = check_dir / f"{stem}-执行清单.json"
        source = check_dir / f"{stem}.json"
        source3 = check_dir / f"{stem}-模型3.0.json"
    if not composed.is_file() and source3.is_file():
        try:
            d3 = load_json(source3)
        except Exception as exc:
            return "读不了", str(exc)
        if str((d3.get("guide") or {}).get("fp", "")) != sha8(guide):
            return "来源过期", str(source3)
        prob = _inputs_problem(d3)
        if prob:
            return "输入指纹过期", prob
        if not d3.get("confirmed_by"):
            return "来源未签", str(source3)
        return "来源现行", str(source3)
    if composed.is_file():
        try:
            d = load_json(composed)
        except Exception as exc:
            return "读不了", str(exc)
        if d.get("kind") != "执行清单":
            return "不是执行清单", ""
        if not d.get("confirmed_by"):
            return "未签", ""
        if isinstance(d.get("type_binding"), dict):
            tb = d.get("type_binding") or {}
            bp = Path(str(tb.get("binding_path") or ""))
            bp = bp if bp.is_absolute() else ROOT / bp
            if not bp.is_file() or sha8(bp) != str(tb.get("binding_fp") or ""):
                return "绑定指纹不符", str(bp)
            mp = Path(str(tb.get("manual_path") or ""))
            mp = mp if mp.is_absolute() else ROOT / mp
            if not mp.is_file() or sha8(mp) != str(tb.get("manual_fp") or ""):
                return "手册指纹不符", str(mp)
            gp = Path(str((d.get("guide") or {}).get("path") or ""))
            gp = gp if gp.is_absolute() else ROOT / gp
            if not gp.is_file() or sha8(gp) != str((d.get("guide") or {}).get("fp") or ""):
                return "主指南指纹过期", str(gp)
            eff = d.get("effective_profile") or {}
            ep = Path(str(eff.get("path") or ""))
            ep = ep if ep.is_absolute() else ROOT / ep
            if not ep.is_file() or (eff.get("fp") and sha8(ep) != str(eff.get("fp"))):
                return "有效档型不符", str(ep)
            prob = _inputs_problem(d)
            if prob:
                return "输入指纹过期", prob
            return "现行", str(composed)
        if str((d.get("guide") or {}).get("fp", "")) != sha8(guide):
            g = d.get("guide") or {}
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(guide, str(g.get("section_anchor") or ""))):
                return "本类指纹过期", ""
        b = (d.get("binding") or {}).get("base") or {}
        bp = Path(str(b.get("path", "")))
        bp = bp if bp.is_absolute() else ROOT / bp
        if not bp.is_file():
            return "作业指南不在", str(bp)
        if str(b.get("fp", "")) != sha8(bp):
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(bp, str(b.get("section_anchor") or ""))):
                return "通用指纹过期", ""
        prob = _inputs_problem(d)
        if prob:
            return "输入指纹过期", prob
        return "现行", str(composed)
    if source.is_file():
        try:
            d = load_json(source)
        except Exception as exc:
            return "读不了", str(exc)
        if str((d.get("guide") or {}).get("fp", "")) != sha8(guide):
            g = d.get("guide") or {}
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(guide, str(g.get("section_anchor") or ""))):
                return "来源过期", str(source)
        prob = _inputs_problem(d)
        if prob:
            return "输入指纹过期", prob
        if not d.get("confirmed_by"):
            return "来源未签", str(source)
        if str(d.get("mode") or "base") == "extend":
            return "缺执行清单", str(source)
        return "来源现行", str(source)
    return "未接入", ""



BIND_DIR = path_of("binding.dir")


def audit_binding(binding_path: Path) -> tuple[str, str]:
    try:
        b = load_json(binding_path)
    except Exception as exc:
        return "读不了", str(exc)
    manual = b.get("manual") or {}
    mp = resolve_tool_rel(str(manual.get("path") or ""))
    if not mp.is_file():
        return "手册不在", str(mp)
    if sha8(mp) != str(manual.get("fp") or ""):
        return "手册指纹过期", str(mp)
    bsrc = b.get("binding_source")
    if isinstance(bsrc, dict) and bsrc:
        bp = resolve_tool_rel(str(bsrc.get("path") or ""))
        if not bp.is_file():
            return "类型概要设计不在", str(bp)
        if sha8(bp) != str(bsrc.get("fp") or ""):
            return "类型概要设计指纹过期", str(bp)
    sld = str(b.get("step_list_dir") or "")
    if not sld:
        return "缺 step_list_dir", str(binding_path)
    d = resolve_tool_rel(sld)
    manifest = d / "03-执行清单.json"
    if not manifest.is_file():
        return "未接入", str(manifest)
    try:
        m = load_json(manifest)
    except Exception as exc:
        return "读不了", str(exc)
    if not str(m.get("confirmed_by") or "").strip():
        return "未签", str(manifest)
    tb = m.get("type_binding") or {}
    if str(tb.get("binding_fp") or "") != sha8(binding_path):
        return "绑定指纹不符", str(manifest)
    if str(tb.get("manual_fp") or "") != str(manual.get("fp") or ""):
        return "手册指纹不符", str(manifest)
    eff = (m.get("effective_profile") or {})
    ep = resolve_tool_rel(str(eff.get("path") or ""))
    if not ep.is_file() or (eff.get("fp") and sha8(ep) != str(eff.get("fp"))):
        return "有效档型不符", str(ep)
    prob = _inputs_problem(m)
    if prob:
        return "输入指纹过期", prob
    return "现行", str(manifest)


def cmd_audit(args) -> int:
    if str(args.root or "").strip():
        root = Path(args.root)
        root = root if root.is_absolute() else ROOT / root
        roots = [root]
    else:
        roots = [DESIGN_ROOT / layer for layer in DESIGN_DIRS if (DESIGN_ROOT / layer).is_dir()]
    check_dir = Path(args.dir)
    check_dir = check_dir if check_dir.is_absolute() else ROOT / check_dir
    skip = {"README.md", "02-作业指南架构清单.md",
            "01-文档编制路由说明.md", "04-分层与调用接口.md"}
    rows = []
    seen = set()
    for root in roots:
        for p in sorted(root.glob("*.md")):
            if p.name in skip or p.stem in seen:
                continue
            if not any(is_step_table(t) or is_v3_step_table(t)
                       for t in parse_tables(read_text(p))):
                continue
            seen.add(p.stem)
            status, evidence = audit_status(p, check_dir)
            rows.append((p.stem, status, evidence))
    if BIND_DIR.is_dir():
        for bp in sorted(BIND_DIR.glob("*.json")):
            status, evidence = audit_binding(bp)
            rows.append((bp.stem, status, evidence))
    print("| 指南 | 状态 | 证据 |")
    print("|---|---|---|")
    for name, status, evidence in rows:
        print(f"| {name} | {status} | {evidence} |")
    bad = [r for r in rows if r[1] not in ("现行", "来源现行")]
    print("")
    print(f"共 {len(rows)} 本；现行 {len(rows) - len(bad)}；待办 {len(bad)}")

    closeout = (ROOT / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "01-工作脚本"
                / "01-命令入口" / "09-收口维护.py")
    if closeout.is_file():
        for args, ok_msg, bad_msg, timeout in (
                (["规则对账"], "规则模型闭合", "规则模型未闭合：", 60),
                (["追溯核对", "核对"], "追溯边表闭合", "追溯边表未闭合：", 120)):
            rr = run_process([sys.executable, str(closeout), *args], timeout=timeout)
            print("")
            if rr.returncode != 0:
                tail = [x for x in (rr.stdout or rr.stderr or "").splitlines()
                        if x.strip()]
                print(bad_msg)
                for line in tail[-12:]:
                    print("  " + line)
                return 1
            print(ok_msg)
    return 0 if not bad else 1


def _main_合成() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("合成")
    p1.add_argument("--base", required=True)
    p1.add_argument("--owner", default="")
    p1.add_argument("--binding", default="")
    p1.add_argument("--out", default="")
    p1.add_argument("--confirm", action="store_true")
    p1.add_argument("--confirmer", default="")
    p2 = sub.add_parser("审计")
    p2.add_argument("--root", default="")
    p2.add_argument("--dir", default=str(STEP_LIST_DIR))
    args = ap.parse_args()
    if args.cmd == "合成":
        if args.confirm and not args.confirmer.strip():
            print("加 --confirm 必须给 --confirmer")
            return 2
        return cmd_compose(args)
    return cmd_audit(args)


HUMAN_ITEMS = {
    2: "输入可定位",
    3: "产出可落文档",
    4: "判据可判",
    5: "停点与授权写死",
    6: "档型与验收齐",
    8: "分层与引用清",
}
VERDICTS = {"符合", "不适用", "不符合"}


def _main_准入() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--checklist", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--frozen", action="store_true",
                    help="运行期冻结核：来源属判据摘录者按索引所记来源指纹核，不读设计正本")
    args = ap.parse_args()

    guide = Path(args.guide)
    manifest_path = Path(args.manifest)

    def _fp(path: Path) -> str:
        if args.frozen:
            rec = source_record(path)
            if rec is not None:
                return str(rec.get("fp") or "")
        return sha8(path) if path.is_file() else ""

    if not guide.is_file() and not (args.frozen and source_record(guide) is not None):
        print(f"指南不存在：{guide}")
        return 2
    if not manifest_path.is_file():
        print(f"冻结清单不存在：{manifest_path}")
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        print("冻结清单不是合法 JSON")
        return 2

    findings: list[dict] = []
    steps = [s for s in (manifest.get("steps") or [])
             if s.get("id") not in ("Start", "End")]
    if not steps:
        findings.append({"item": 1, "detail": "第一条：清单解析不出步子"})
    thin = [s.get("id") for s in steps
            if not (s.get("action") and s.get("outputs") and s.get("criteria"))]
    if thin:
        findings.append({"item": 1,
                         "detail": "第一条：步子缺动作、产出或判据：" + "、".join(map(str, thin[:5]))})

    recorded = str((manifest.get("guide") or {}).get("fp") or "")
    actual = _fp(guide)
    if recorded != actual:
        findings.append({"item": 7,
                         "detail": f"第七条：清单记指南指纹 {recorded or '空'}，现行 {actual}"})
    try:
        check_inputs(manifest, "清单", frozen=args.frozen)
    except ValueError as exc:
        findings.append({"item": 7, "detail": f"第七条：{exc}"})
    if isinstance(manifest.get("type_binding"), dict):
        tb = manifest.get("type_binding") or {}
        bp = Path(str(tb.get("binding_path") or ""))
        bp = bp if bp.is_absolute() else ROOT / bp
        if not bp.is_file() or sha8(bp) != str(tb.get("binding_fp") or ""):
            findings.append({"item": 7, "detail": "第七条：类型绑定文件缺失或指纹不符"})
        mp = Path(str(tb.get("manual_path") or ""))
        mp = mp if mp.is_absolute() else ROOT / mp
        if not _fp(mp) or _fp(mp) != str(tb.get("manual_fp") or ""):
            findings.append({"item": 7, "detail": "第七条：类型手册文件缺失或指纹不符"})
    if not str(manifest.get("confirmed_by") or "").strip():
        findings.append({"item": 7, "detail": "第七条：清单没有确认人"})

    checklist_path = (Path(args.checklist) if args.checklist
                      else manifest_path.parent / path_of("steplist.checklist").name)
    items: dict[int, dict] = {}
    if not checklist_path.is_file():
        findings.append({"item": 0,
                         "detail": f"准入签认表不在：{checklist_path.name}；第二至六条与第八条按未查"})
    else:
        try:
            data = json.loads(checklist_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            print("准入签认表不是合法 JSON")
            return 2
        for row in data.get("items") or []:
            try:
                items[int(row.get("no"))] = row
            except (TypeError, ValueError):
                continue
        for no, name in HUMAN_ITEMS.items():
            row = items.get(no)
            if not row:
                findings.append({"item": no, "detail": f"第{no}条「{name}」没签，按未查"})
                continue
            verdict = str(row.get("verdict") or "").strip()
            if verdict not in VERDICTS:
                findings.append({"item": no,
                                 "detail": f"第{no}条「{name}」判定取值不合：{verdict or '空'}"})
            if not str(row.get("judge") or "").strip():
                findings.append({"item": no, "detail": f"第{no}条「{name}」没有判者"})
            if verdict == "不适用" and not str(row.get("note") or "").strip():
                findings.append({"item": no, "detail": f"第{no}条「{name}」判不适用但没写理由"})
            if verdict == "不符合":
                findings.append({"item": no, "detail": f"第{no}条「{name}」判不符合"})

    if args.json:
        print(json.dumps({"guide": str(guide), "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        if not findings:
            print(f"准入通过：八条齐，{len(steps)} 步")
        for f in findings:
            print(f"[第{f['item']}条] {f['detail']}")
    return 1 if findings else 0


def _excerpt_heading_lines(lines: list[str]) -> list[tuple[int, int, str]]:
    """标题行（行号, 级别, 题文），跳过代码围栏内的行。"""
    out: list[tuple[int, int, str]] = []
    in_fence = False
    for i, line in enumerate(lines, 1):
        s = line.lstrip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def _excerpt_span_end(lines: list[str], heads: list[tuple[int, int, str]],
                      i: int, level: int) -> int:
    end = len(lines)
    for ln, lv, _ in heads:
        if ln > i and lv <= level:
            end = ln - 1
            break
    while end > i and not lines[end - 1].strip():
        end -= 1
    return end


def _excerpt_keyword_span(lines: list[str], keyword: str):
    heads = _excerpt_heading_lines(lines)
    for i, level, title in heads:
        if keyword in title:
            return {"anchor": title.strip(), "start": i,
                    "end": _excerpt_span_end(lines, heads, i, level)}
    return None


def _excerpt_block_name(token: str, heading: str, fallback: str) -> str:
    if token:
        return token
    m = re.match(r"^(\d+(?:\.\d+)*)\s+", heading.strip())
    return m.group(1) if m else fallback


def _excerpt_source_blocks() -> list[dict]:
    """按 00 号判据与附录 D、《作业指南概要设计》§3.2、十一本类型规定五段与类型概要设计分册列摘录块。"""
    items: list[dict] = []

    def add(source_rel: str, start: int, end: int, title: str, name: str):
        items.append({
            "source": source_rel, "start": start, "end": end,
            "title": title, "name": name,
            "id": f"{Path(source_rel).stem}/{name}",
        })

    lines00 = read_text(ROOT / EXCERPT_00_REL).splitlines()
    for sec in EXCERPT_00_SECTIONS:
        rng = _clause_heading_range(lines00, sec)
        if not rng:
            raise ValueError(f"条款锚缺失：{EXCERPT_00_REL} §{sec}")
        add(EXCERPT_00_REL, rng[0], rng[1],
            lines00[rng[0] - 1].lstrip("# ").strip(), sec)
    rng = _clause_heading_range(lines00, "6.1")
    rng2 = _clause_heading_range(lines00, "6.7")
    if not rng or not rng2:
        raise ValueError(f"条款锚缺失：{EXCERPT_00_REL} §6.1 至 §6.7")
    add(EXCERPT_00_REL, rng[0], rng2[1],
        "6.1 至 6.7 各阶段判据（追溯锚定用）", "6.1-6.7")
    rng = _clause_heading_range(lines00, "附录 D")
    if not rng:
        raise ValueError(f"条款锚缺失：{EXCERPT_00_REL} 附录 D")
    add(EXCERPT_00_REL, rng[0], rng[1],
        lines00[rng[0] - 1].lstrip("# ").strip(), "附录D")

    p07 = ROOT / EXCERPT_OVERVIEW_REL
    if not p07.is_file():
        raise ValueError(f"《作业指南概要设计》不存在：{EXCERPT_OVERVIEW_REL}")
    lines07 = read_text(p07).splitlines()
    rng = _clause_heading_range(lines07, "3.2")
    if not rng or "状态与守卫" not in lines07[rng[0] - 1]:
        raise ValueError(f"条款锚缺失或标题不符：{EXCERPT_OVERVIEW_REL} §3.2")
    add(EXCERPT_OVERVIEW_REL, rng[0], rng[1],
        lines07[rng[0] - 1].lstrip("# ").strip(), "3.2")

    for name in EXCERPT_TYPE_MANUALS:
        rel = "00-文档编制工具/02-系统需求/" + name
        p = ROOT / rel
        if not p.is_file():
            raise ValueError(f"类型规定不存在：{rel}")
        lines = p.read_text(encoding="utf-8").splitlines()
        for kw in EXCERPT_TYPE_KEYWORDS:
            sec = _excerpt_keyword_span(lines, kw)
            if not sec:
                raise ValueError(f"类型判据段缺失：{rel} 关键词「{kw}」")
            heading = lines[sec["start"] - 1].lstrip("# ").strip()
            add(rel, sec["start"], sec["end"], heading,
                _excerpt_block_name("", sec["anchor"], kw))

    # 类型概要设计分册：取每份分册的「类型绑定」节整节作一块，供覆盖项与模板节锚落摘录
    for p in sorted(path_of("design.types_dir").glob("*.md")):
        if not re.match(r"^\d{2}-", p.name):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel in (EXCERPT_00_REL, EXCERPT_OVERVIEW_REL):
            continue
        lines_t = read_text(p).splitlines()
        heads = _excerpt_heading_lines(lines_t)
        for i, level, title in heads:
            if level == 2 and "类型绑定" in title:
                end = _excerpt_span_end(lines_t, heads, i, level)
                add(rel, i, end, title.strip(), "类型绑定")
                break
    return items


def _excerpt_write_file(block: dict, source_rel: str, fp: str,
                        body: list[str], today: str) -> tuple[str, int, int]:
    header = [
        f"# 判据摘录：{block['title']}",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 摘录编号 | {block['id']} |",
        f"| 来源路径 | {source_rel} |",
        f"| 来源指纹 | {fp} |",
        f"| 来源行段 | {block['start']}-{block['end']} |",
        f"| 摘录日期 | {today} |",
        "",
        "## 摘录正文",
        "",
    ]
    body_start = len(header) + 1
    body_end = body_start + len(body) - 1
    stem, name = block["id"].split("/", 1)
    out_path = EXCERPT_DIR / stem / (name + ".md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(("\n".join(header + body) + "\n").encode("utf-8"))
    return out_path.resolve().relative_to(ROOT.resolve()).as_posix(), body_start, body_end


def _write_manual_catalog() -> int:
    """从四层设计正本目录重出手册目录，供提示词模型运行期查编号与名称。"""
    items = []
    for layer in DESIGN_DIRS:
        d = DESIGN_ROOT / layer
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            m = re.match(r"(\d{2})-(.+)\.md$", p.name)
            if not m:
                continue
            num, title = m.group(1), m.group(2)
            items.append({"num": num, "title": title, "layer": layer,
                          "path": p.relative_to(ROOT).as_posix(),
                          "name": f"{num} 号《{title}》"})
    data = {"schema": 1, "generated_at": datetime.now().isoformat(timespec="seconds"),
            "manuals": items}
    CATALOG_FILE.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return len(items)


def build_excerpts() -> dict:
    """从设计正本重出全部判据摘录、索引与手册目录；返回摘录份数与来源数。"""
    from 判据摘录 import _sha8
    items = _excerpt_source_blocks()
    today = datetime.now().strftime("%Y-%m-%d")
    cache: dict[str, dict] = {}
    written: set[Path] = set()
    sources: dict[str, dict] = {}
    for item in items:
        src_rel = item["source"]
        if src_rel not in cache:
            p = ROOT / src_rel
            lines = p.read_text(encoding="utf-8").splitlines()
            fp = _sha8(p)
            cache[src_rel] = {"lines": lines, "fp": fp}
            sources[src_rel] = {"fp": fp, "lines": len(lines), "blocks": []}
        src = cache[src_rel]
        body = src["lines"][item["start"] - 1:item["end"]]
        path, b_start, b_end = _excerpt_write_file(item, src_rel, src["fp"], body, today)
        written.add((ROOT / path).resolve())
        sources[src_rel]["blocks"].append({
            "id": item["id"], "title": item["title"],
            "start": item["start"], "end": item["end"],
            "path": path, "body_start": b_start, "body_end": b_end,
        })
    if EXCERPT_DIR.is_dir():
        for old in sorted(EXCERPT_DIR.rglob("*.md")):
            if old.resolve() not in written:
                old.unlink()
    data = {
        "schema": 1,
        "note": ("运行期必读依据的冻结判据摘录；每份摘录记来源路径、来源指纹、来源行段与"
                 "摘录正文。构建期由 清单接入 生成判据摘录 重出，来源正本改动须先重出；"
                 "运行期只读本目录。"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "sources": sources,
    }
    EXCERPT_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    catalogs = _write_manual_catalog()
    return {"blocks": len(items), "sources": len(sources), "catalog": catalogs}


def _main_生成判据摘录() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="只校验现有摘录与来源；不符退出码 1，不重写")
    args = ap.parse_args()
    if args.check:
        problems = verify_excerpts()
        for x in problems:
            print(f"[FAIL] {x}")
        print(f"{'FAIL' if problems else 'PASS'}  判据摘录校验"
              + (f"，有发现 {len(problems)} 处" if problems else "，闭合"))
        return 1 if problems else 0
    try:
        summary = build_excerpts()
    except ValueError as exc:
        print(f"判据摘录生成失败：{exc}")
        return 1
    print(f"判据摘录已生成：来源 {summary['sources']} 份，摘录 {summary['blocks']} 份，"
          f"手册目录 {summary['catalog']} 条")
    print(f"落点 {EXCERPT_DIR.relative_to(ROOT).as_posix()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "解析": _main_解析,
        "合成": (_main_合成, "prefix"),
        "审计": (_main_合成, "prefix"),
        "准入": _main_准入,
        "生成判据摘录": _main_生成判据摘录,
    }
    return dispatch_main("用法：01-清单接入.py 解析|合成|审计|准入|生成判据摘录 [参数...]",
                         table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
