#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把作业指南里的步骤表解析成步骤执行清单，人工确认后冻结。

支持两种表头：
    1. SKILL 型：Step / 名称 / 职责 / 执行模式 / 产出
    2. 手册型：步号 / 步骤名称 / 动作 / 输入 / 产出 / 判据 / 证据落点 /
       角色 / 停点与授权 / 禁读项；缺输入、判据、停点或禁读项即拒解析

用法：
    python 13-清单解析.py --guide <指南路径> --profile <档型> [--out <文件>]
        [--confirm --confirmer <确认人>]

不加 --confirm 只打印，不落盘。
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
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, clause_anchor, ensure_utf8, load_profile, parse_tables,
    read_text, row_get, sha8, step_list_dir, step_table_anchor,
)
from 段授权模型 import stop_info  # noqa: E402

GATE_DEFAULT = (
    "python 00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/01-五查总跑.py "
    "{step_dir} --mode strict --profile {profile} --batch {batch}"
)
MUST_SPLIT = ("代理核对", "代理规程", "派三路", "冷读与对抗")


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


LOAD_BEARING_REG = (Path(__file__).resolve().parents[2]
                    / "03-判据参数" / "06-承重件类型" / "01-承重件类型.json")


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
    "1A": ["研读记录（含题目与作者问答）", "内涵一页", "道理五条", "目的与目标", "主线与气脉", "内容概要", "读者问题"],
    "1B": ["架构清单", "术语清单"],
    "1C": ["覆盖矩阵"],
    "1D": ["自检表", "展示件"],
    "2A": ["点检表"],
    "2B": ["料单", "承重句表"],
    "2C": ["料单核对"],
    "3A": ["框架条目", "标题理解", "形式关结果", "标题清单"],
    "3B": ["读者回执"],
    "4A": ["底本核对表", "现状量测表"],
    "4B": ["改动记录", "正文初稿"],
    "4C": ["研读记录（含表理解）", "通读记录"],
    "4D": ["复算表", "定稿句子", "扫描单"],
    "5A": ["概念清单", "权威定义汇编", "不一致清单"],
    "5B": ["术语分级表", "同词同义表"],
    "5C": ["代理报告", "概念一致性清单"],
    "6A": ["名实检查表", "数字与喻体清单", "全库引用清单", "表达边界表"],
    "6B": ["功能句表", "逐段处理表", "未动段清单", "单字与量词指代清单"],
    "6C": ["断点清单", "冷读记录", "对抗复核记录"],
    "6D": ["读数表", "判留表"],
    "7A": ["断点清单", "读者回执（终读）"],
    "7B": ["提交记录", "交付说明", "写回记录", "下一件入口"],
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


def v3_required_reading(guide_text: str, sid: str, source_label: str) -> list[dict]:
    """模型 3.0 每步必读依据：本步判据、每步闭环与过步条件、研读记录与生成说明模板。"""
    lines = guide_text.splitlines()
    out: list[dict] = []
    r7 = _section_range(lines, lambda l: bool(re.match(rf"^###\s+7\.{re.escape(sid)}(?:\s|$)", l)))
    if r7:
        out.append({"kind": "规则", "path": source_label, "start": r7[0], "end": r7[1],
                    "purpose": f"第 {sid} 步判据（§7.{sid}）"})
    re2 = _section_range(lines, lambda l: bool(re.match(r"^####\s+E\.2(?:\s|$)", l)))
    if re2:
        out.append({"kind": "规则", "path": source_label, "start": re2[0], "end": re2[1],
                    "purpose": "每步六阶段与过步条件"})
    re4 = _section_range(lines, lambda l: bool(re.match(r"^####\s+E\.4(?:\s|$)", l)))
    if re4:
        out.append({"kind": "规则", "path": source_label, "start": re4[0], "end": re4[1],
                    "purpose": "两类独立审查与拆分合并规则"})
    d51 = _section_range(lines, lambda l: "研读记录（模型 3.0）" in l and l.startswith("#"))
    if d51:
        out.append({"kind": "模板", "path": source_label, "start": d51[0], "end": d51[1],
                    "purpose": "研读记录模板 D-5-1 表头与栏目"})
    d52 = _section_range(lines, lambda l: "生成说明（模型 3.0）" in l and l.startswith("#"))
    if d52:
        out.append({"kind": "模板", "path": source_label, "start": d52[0], "end": d52[1],
                    "purpose": "生成说明模板 D-5-2 表头与栏目"})
    d55 = _section_range(lines, lambda l: "审查拆分方案（模型 3.0）" in l and l.startswith("#"))
    if d55:
        out.append({"kind": "模板", "path": source_label, "start": d55[0], "end": d55[1],
                    "purpose": "审查拆分方案模板 D-5-5"})
    return out


def parse_steps_v3(guide_text: str, source_label: str = "") -> tuple[list[dict], str]:
    """模型 3.0：解析附录 E.1 七步与工序表，产出七步制来源清单。"""
    candidates = []
    for t in parse_tables(guide_text):
        header = t["header"]
        if (any("步" == h.strip() or "步号" in h for h in header)
                and any("步名" in h for h in header)
                and any("工序" in h for h in header)):
            candidates.append(t)
    if not candidates:
        return [], "未找到模型 3.0 步骤表（表头须含 步、步名、工序；见 00 号附录 E.1）"
    steps = []
    for t in candidates:
        header = t["header"]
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
                "required_reading": v3_required_reading(guide_text, sid, source_label),
                "generation_note": True,
                "review_process": {"surfaces": ["读前与引据", "件齐与模板", "证据与台账", "生成说明与产出一致性"],
                                   "max_items": 12},
                "review_quality": {"role": "资深专家", "dimensions": ["规则忠实性", "内容准确完整", "结构逻辑", "表达可读性"],
                                   "max_items": 10, "max_chars": 3000},
                "max_rounds": 3,
                "stop": "按等级停点",
                "load_bearing": [],
                "criteria": {"line": ln, "clause": "附录E.1", "quote": name},
                "evidence": "读据；研读记录；生成说明；两类审查回执",
                "role": "主笔",
                "forbidden": "全库、别步产出、别路回执",
                "monitor": "开",
                "split": "按特征",
                "work_dir": sid,
                "gate": [GATE_DEFAULT],
                "source": source_label,
                "model_version": "3.0",
            })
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
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(f"已回填 {len(steps)} 步：{path}")
    return 0


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--model-version", default="2.0",
                    help="模型版本；2.0 按原步骤表，3.0 按 00 号附录 E.1 七步与工序表")
    ap.add_argument("--backfill-stop", default="",
                    help="给旧清单补六个停点字段；只增字段，不改步与确认人")
    args = ap.parse_args()

    if args.backfill_stop:
        return backfill_stop(Path(args.backfill_stop))
    if not (args.guide and args.profile):
        print("解析清单须 --guide 与 --profile；补字段用 --backfill-stop <清单>")
        return 2

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    profile = load_profile(args.profile)
    source_label = (str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide))
    guide_text = read_text(guide)
    if args.model_version == "3.0":
        steps, err = parse_steps_v3(guide_text, source_label)
    else:
        steps, err = parse_steps(guide_text, source_label)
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

    manifest = {
        "guide": {
            "path": str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide),
            "fp": fp,
            "lines": len(guide_text.splitlines()),
            "section_anchor": step_table_anchor(guide_text),
        },
        "profile": profile.get("name", args.profile),
        "mode": profile.get("mode", "base"),
        "model_version": args.model_version,
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed_by": args.confirmer.strip(),
        "kind": "来源清单",
        "count": len(steps),
        "steps": steps,
    }
    out = Path(args.out) if args.out else (
        step_list_dir(guide) / "01-来源清单-模型3.0.json"
        if args.model_version == "3.0"
        else step_list_dir(guide) / "01-来源清单.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n步骤执行清单已冻结：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F4 停点字段与回填：2026-12-14 定稿
