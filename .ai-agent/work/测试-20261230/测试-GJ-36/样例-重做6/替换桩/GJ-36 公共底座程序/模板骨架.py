#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板骨架：按模板登记 把阶段应交件的表头、节名与转换声明铺成骨架。

作者只填语义列；机械表头由骨架锁死。发卡与 结构核对 模板骨架 共用本模块。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 路径登记 import path_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
TOOL_DIR = ROOT / "00-文档编制工具" / "05-实现方案"


def _registry_path(profile: dict | None = None) -> Path | None:
    name = str((profile or {}).get("templates_file") or path_of("templates.registry").name)
    base = path_of("params.root")
    hits = [p for p in sorted(base.rglob(f"*{name}")) if p.is_file()]
    return hits[0] if hits else None


def load_registry(profile: dict | None = None) -> list[dict]:
    p = _registry_path(profile)
    if p is None:
        raise FileNotFoundError("模板登记不存在")
    data = json.loads(p.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def _decl_headers(registry: list[dict]) -> list[list[str]]:
    item = next((x for x in registry if x.get("template") == "D-0-1"), None)
    if not item:
        return []
    return [list(t.get("headers") or []) for t in item.get("tables", [])]


def _table_lines(spec, indent: str = "") -> list[str]:
    if isinstance(spec, dict):
        hs = list(spec.get("headers") or [])
        rows = list(spec.get("rows") or [])
    else:
        hs = list(spec or [])
        rows = []
    if not hs:
        return []
    out = ["| " + " | ".join(hs) + " |", "|" + "---|" * len(hs)]
    if rows:
        for r in rows:
            cells = [str(r)] + [""] * (len(hs) - 1)
            out.append("| " + " | ".join(cells) + " |")
    else:
        out.append("| " + " | ".join([""] * len(hs)) + " |")
    return [indent + x for x in out]


def build_skeleton(item: dict, registry: list[dict]) -> str:
    """把一条模板登记铺成 Markdown 骨架：转换声明、节名与全部登记表头。"""
    lines = [f"# {item.get('artifact', '')}", ""]
    if item.get("declaration") == "D-0-1":
        decls = _decl_headers(registry)
        if decls:
            lines += ["## 转换单元声明", ""]
            lines += _table_lines({"headers": decls[0], "rows": []})
            lines.append("")
    sections = item.get("sections") or []
    if sections:
        for sec in sections:
            lines += [f"## {sec.get('name', '')}", ""]
            for tf in sec.get("tables", []):
                lines += _table_lines(tf)
                lines.append("")
    else:
        for tf in item.get("tables", []):
            lines += _table_lines(tf)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def stage_templates(step_id: str) -> list[str]:
    """本阶段作者应交的模板号：研读记录、生成说明、审查拆分方案与阶段产出件。"""
    sid = str(step_id or "").strip()
    out = ["D-5-1", "D-5-2", "D-5-5"]
    if sid.isdigit() and 1 <= int(sid) <= 7:
        out.append(f"D-5-{int(sid) + 5}")
    return out


def stage_skeletons(step_id: str, profile: dict | None = None) -> list[tuple[str, str, str]]:
    """返回本阶段应交骨架 [(模板号, 件名, 骨架文本)]；D-5-1 亦含 D-0-1 节。"""
    registry = load_registry(profile)
    want = stage_templates(step_id)
    out = []
    for code in want:
        item = next((x for x in registry if x.get("template") == code), None)
        if not item:
            continue
        out.append((code, str(item.get("artifact") or ""), build_skeleton(item, registry)))
    return out


def _prefill_generation_note(text: str, step_id: str, manifest: dict | None) -> str:
    """按步骤清单本步 outputs 预填生成说明的产出位置列，其余列留作者填写。"""
    outputs: list[str] = []
    for st in (manifest or {}).get("steps") or []:
        if str(st.get("id")) == str(step_id):
            outputs = [str(x) for x in (st.get("outputs") or []) if str(x).strip()]
            break
    if not outputs:
        return text
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("| 产出位置 |"):
            out.append(ln); i += 1
            if i < len(lines):
                out.append(lines[i]); i += 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not any(cells):
                    for name in outputs:
                        out.append("| " + " | ".join([name] + [""] * 5) + " |")
                i += 1
            continue
        out.append(ln); i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _prefill_review_plan(text: str, state: dict, manifest: dict | None) -> str:
    """把规则复核路线与覆盖清单按质量等级与视图表预填进拆分方案骨架。"""
    try:
        import 公共底座
        import 规则集视图
    except Exception:
        return text
    step_id = str(state.get("current_step") or "")
    merged = 公共底座.rule_review_route_plan_for_step(step_id, state=state)
    if not merged:
        return text
    route_rows, route_ids = [], []
    for grp in merged:
        route = str(grp.get("route") or "")
        vids = [str(v) for v in (grp.get("views") or [])]
        if not route or not vids:
            continue
        aids_all: list[str] = []
        for vid in vids:
            vv = 规则集视图.get_view(str(vid)[:2], vid) or {}
            for a in (vv.get("action_ids") or []):
                if a not in aids_all:
                    aids_all.append(a)
        if not aids_all:
            continue
        crit = "、".join(vids) + "；" + "、".join(aids_all)
        route_rows.append(
            f"| {route} | 规则复核 | R1 | 本阶段产出 | {crit} | {len(aids_all)} | "
            f"审查回执/{route}-R1-审核回执.md |")
        route_ids.append(route)
    if not route_rows:
        return text
    outputs = []
    for st in (manifest or {}).get("steps") or []:
        if str(st.get("id")) == step_id:
            outputs = [str(x) for x in (st.get("outputs") or []) if str(x).strip()]
            break
    lines = text.splitlines()
    out = []
    i = 0
    routes_joined = "、".join(route_ids)
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("| 路次 |"):
            out.append(ln); i += 1
            if i < len(lines):
                out.append(lines[i]); i += 1  # separator
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not any(cells):
                    out.extend(route_rows)
                i += 1
            continue
        if ln.strip().startswith("| 产出件或章节 |"):
            out.append(ln); i += 1
            if i < len(lines):
                out.append(lines[i]); i += 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not any(cells):
                    for o in outputs or ["本阶段产出"]:
                        out.append(f"| {o} | {routes_joined} |")
                i += 1
            continue
        out.append(ln); i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def agenda_skeleton(profile: dict | None = None) -> str:
    """按模板登记 的 D-4-11 铺停点议单骨架；模板不在返回空串。"""
    registry = load_registry(profile)
    item = next((x for x in registry if x.get("template") == "D-4-11"), None)
    return build_skeleton(item, registry) if item else ""


def write_agenda_skeleton(step_dir: Path, profile: dict | None = None,
                          force: bool = False) -> Path | None:
    """在步目录写停点议单空骨架（停点议单.md）；已有件不覆盖。"""
    p = Path(step_dir) / "停点议单.md"
    if p.exists() and not force:
        return None
    text = agenda_skeleton(profile)
    if not text:
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def write_stage_skeletons(step_dir: Path, step_id: str, profile: dict | None = None,
                          force: bool = False, state: dict | None = None,
                          manifest: dict | None = None) -> list[Path]:
    """把本阶段骨架写进步目录，已有件不覆盖；返回本次新写的文件。"""
    step_dir = Path(step_dir)
    step_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    grade = str((state or {}).get("grade") or "")
    for code, artifact, text in stage_skeletons(step_id, profile):
        if not artifact:
            continue
        if code == "D-5-5":
            try:
                import 公共底座 as _pb
                no_plan = (grade == "合格") or (
                    isinstance(state, dict) and _pb.uses_quality_policy(state)
                    and not _pb.stage_review_classes(state))
            except Exception:
                no_plan = grade == "合格"
            if no_plan:
                continue
        if code == "D-5-2" and manifest is not None:
            text = _prefill_generation_note(text, step_id, manifest)
        if code == "D-5-5" and state is not None:
            text = _prefill_review_plan(text, state, manifest)
        if code == "D-5-8" and state is not None:
            try:
                import 表格回填 as _tb
                mp = _tb._manual_from_state(state)
                if mp:
                    text = _tb.prefill_d5_8_framework(text, mp)
            except Exception:
                pass
        p = step_dir / f"{artifact}.md"
        if p.exists() and not force:
            continue
        p.write_text(text, encoding="utf-8")
        written.append(p)
    return written
