#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清单接入引擎：解析、合成、审计、准入。

子命令：
    解析  把作业指南步骤表解析成来源清单，经确认后冻结
    合成  把通用来源清单与本类来源清单按绑定表合成执行清单
    审计  审计各指南步骤清单指纹与现行状态
    准入  核指南、手册或执行单的八条准入

命令入口为 01-工作脚本/05-现行命令/01-清单接入.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, archived_step_table_anchor, clause_anchor, ensure_utf8,
    load_profile, parse_tables, read_text, row_get, sha8, step_list_dir,
    step_list_name, step_table_anchor,
)
from 段授权模型 import stop_info  # noqa: E402
import legacy20  # noqa: E402


GATE_DEFAULT = (
    "python 00-文档编制工具/05-执行纪律/01-工作脚本/05-现行命令/04-五查总跑.py "
    "总跑 {step_dir} --mode strict --profile {profile} --batch {batch}"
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


def v3_required_reading(guide_text: str, sid: str, source_label: str) -> list[dict]:
    """模型 3.0 每步必读依据：本步判据、每步闭环与过步条件、研读记录与生成说明模板。"""
    lines = guide_text.splitlines()
    out: list[dict] = []
    r7 = _section_range(lines, lambda l: bool(re.match(rf"^###\s+7\.{re.escape(sid)}(?:\s|$)", l)))
    if r7:
        out.append({"kind": "规则", "path": source_label, "start": r7[0], "end": r7[1],
                    "purpose": f"第 {sid} 步判据（§7.{sid}）"})
    re2 = _section_range(lines, lambda l: bool(re.match(r"^###\s+5\.8(?:\s|$)", l)))
    if re2:
        out.append({"kind": "规则", "path": source_label, "start": re2[0], "end": re2[1],
                    "purpose": "每步五阶段与过步条件"})
    re4 = _section_range(lines, lambda l: bool(re.match(r"^###\s+8\.7(?:\s|$)", l)))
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
    """模型 3.0：解析表C-1 七步与工序表，产出七步制来源清单。"""
    candidates = []
    for t in parse_tables(guide_text):
        header = t["header"]
        if (any("步" == h.strip() or "步号" in h for h in header)
                and any("步名" in h for h in header)
                and any("工序" in h for h in header)):
            candidates.append(t)
    if not candidates:
        return [], "未找到模型 3.0 步骤表（表头须含 步、步名、工序；见 00 号表C-1）"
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
                "criteria": {"line": ln, "clause": "表C-1", "quote": name},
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
    ap.add_argument("--model-version", default="3.0",
                    help="模型版本；3.0 为缺省，按 00 号表C-1 七步与工序表；2.0 已归档，须显式传")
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
    out.write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"\n步骤执行清单已冻结：{out}")
    return 0


STEP_LIST_DIR = ROOT / "00-文档编制工具" / "05-执行纪律" / "04-步骤清单"
GUIDE_DIR = ROOT / "00-文档编制工具" / "00-指南手册"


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
    return legacy20.legacy_anchor_ok(guide_path, recorded_anchor)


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
            raise ValueError(f"{label} 指纹不符：清单 {fp}，现行 {now}；重跑 13")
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


def cmd_compose(args) -> int:
    base = load_json(Path(args.base))
    owner = load_json(Path(args.owner))
    owner_stem = step_list_name(Path(str((owner.get("guide") or {}).get("path", ""))))
    binding_path = (Path(args.binding) if args.binding
                    else STEP_LIST_DIR / owner_stem / "02-合成绑定表.json")
    out_path = (Path(args.out) if args.out
                else STEP_LIST_DIR / owner_stem / "03-执行清单.json")
    binding = load_json(binding_path)
    mode = str(binding.get("mode", "extend")).strip()
    if mode != "extend":
        print(f"绑定表模式 {mode}；28 只办 extend，base 与 replace 不合成")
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
        print("未加 --confirm，清单未冻结；11 不认。")
    return 0


def step_table(path: Path):
    for t in parse_tables(read_text(path)):
        header = t["header"]
        has_id = any(("步号" in h) or ("步骤编号" in h) or ("Step" in h) for h in header)
        has_name = any("名称" in h for h in header)
        has_action = any(("动作" in h) or ("职责" in h) for h in header)
        has_output = any("产出" in h for h in header)
        if has_id and has_name and has_action and has_output:
            return t
    return None


def audit_status(guide: Path, check_dir: Path) -> tuple[str, str]:
    stem = step_list_name(guide)
    d = check_dir / stem
    composed = d / "03-执行清单.json"
    source = d / "01-来源清单.json"
    if not d.is_dir():
        composed = check_dir / f"{stem}-执行清单.json"
        source = check_dir / f"{stem}.json"
    if composed.is_file():
        try:
            d = load_json(composed)
        except Exception as exc:
            return "读不了", str(exc)
        if d.get("kind") != "执行清单":
            return "不是执行清单", ""
        if not d.get("confirmed_by"):
            return "未签", ""
        if str((d.get("guide") or {}).get("fp", "")) != sha8(guide):
            g = d.get("guide") or {}
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(guide, str(g.get("section_anchor") or ""))):
                return "本类指纹过期", ""
        b = (d.get("binding") or {}).get("base") or {}
        bp = Path(str(b.get("path", "")))
        bp = bp if bp.is_absolute() else ROOT / bp
        if not bp.is_file():
            return "通用指南不在", str(bp)
        if str(b.get("fp", "")) != sha8(bp):
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(bp, str(b.get("section_anchor") or ""))):
                return "通用指纹过期", ""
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
        if not d.get("confirmed_by"):
            return "来源未签", str(source)
        if str(d.get("mode") or "base") == "extend":
            return "缺执行清单", str(source)
        return "来源现行", str(source)
    return "未接入", ""


def cmd_audit(args) -> int:
    root = Path(args.root)
    root = root if root.is_absolute() else ROOT / root
    check_dir = Path(args.dir)
    check_dir = check_dir if check_dir.is_absolute() else ROOT / check_dir
    skip = {"README.md", "02-通用指南架构清单.md",
            "01-文档编制路由说明.md", "04-分层与调用接口.md"}
    rows = []
    for p in sorted(root.glob("*.md")):
        if p.name in skip:
            continue
        if step_table(p) is None:
            continue
        status, evidence = audit_status(p, check_dir)
        rows.append((p.stem, status, evidence))
    print("| 指南 | 状态 | 证据 |")
    print("|---|---|---|")
    for name, status, evidence in rows:
        print(f"| {name} | {status} | {evidence} |")
    bad = [r for r in rows if r[1] not in ("现行", "来源现行")]
    print("")
    print(f"共 {len(rows)} 本；现行 {len(rows) - len(bad)}；待办 {len(bad)}")

    rule = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
            / "05-现行命令" / "09-收口维护.py")
    if rule.is_file():
        rr = subprocess.run(
            [sys.executable, str(rule), "规则对账"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        print("")
        if rr.returncode != 0:
            tail = [x for x in (rr.stdout or "").splitlines() if x.strip()]
            print("规则模型未闭合：")
            for line in tail[-12:]:
                print("  " + line)
            return 1
        print("规则模型闭合")

    trace = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
             / "05-现行命令" / "09-收口维护.py")
    if trace.is_file():
        rr = subprocess.run(
            [sys.executable, str(trace), "追溯核对", "核对"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        print("")
        if rr.returncode != 0:
            tail = [x for x in (rr.stdout or "").splitlines() if x.strip()]
            print("追溯边表未闭合：")
            for line in tail[-12:]:
                print("  " + line)
            return 1
        print("追溯边表闭合")
    return 0 if not bad else 1


def _main_合成() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("合成")
    p1.add_argument("--base", required=True)
    p1.add_argument("--owner", required=True)
    p1.add_argument("--binding", default="")
    p1.add_argument("--out", default="")
    p1.add_argument("--confirm", action="store_true")
    p1.add_argument("--confirmer", default="")
    p2 = sub.add_parser("审计")
    p2.add_argument("--root", default=str(GUIDE_DIR))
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
    args = ap.parse_args()

    guide = Path(args.guide)
    manifest_path = Path(args.manifest)
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2
    if not manifest_path.is_file():
        print(f"冻结清单不存在：{manifest_path}")
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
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
    actual = sha8(guide)
    if recorded != actual:
        findings.append({"item": 7,
                         "detail": f"第七条：清单记指南指纹 {recorded or '空'}，现行 {actual}"})
    if not str(manifest.get("confirmed_by") or "").strip():
        findings.append({"item": 7, "detail": "第七条：清单没有确认人"})

    checklist_path = (Path(args.checklist) if args.checklist
                      else manifest_path.parent / "准入清单.json")
    items: dict[int, dict] = {}
    if not checklist_path.is_file():
        findings.append({"item": 0,
                         "detail": f"准入清单不在：{checklist_path.name}；第二至六条与第八条按未查"})
    else:
        try:
            data = json.loads(checklist_path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            print("准入清单不是合法 JSON")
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


def _run_argv(fn, argv: list[str]) -> int:
    old = list(sys.argv)
    sys.argv = [old[0] if old else __file__] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：01-清单接入.py 解析|合成|审计|准入 [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    if sub == "解析":
        return _run_argv(_main_解析, rest)
    if sub in ("合成", "审计"):
        return _run_argv(_main_合成, [sub] + rest)
    if sub == "准入":
        return _run_argv(_main_准入, rest)
    print(f"未知子命令：{sub}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
