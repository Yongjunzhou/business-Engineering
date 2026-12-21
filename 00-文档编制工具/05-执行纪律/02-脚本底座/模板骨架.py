#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板骨架：按 02-文档模板.json 把阶段应交件的表头、节名与转换声明铺成骨架。

作者只填语义列；机械表头由骨架锁死。发卡与 结构核对 模板骨架 共用本模块。
"""
from __future__ import annotations

import json
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]


def _registry_path(profile: dict | None = None) -> Path | None:
    name = str((profile or {}).get("templates_file") or "02-文档模板.json")
    base = TOOL_DIR / "03-判据参数"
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


def write_stage_skeletons(step_dir: Path, step_id: str, profile: dict | None = None,
                          force: bool = False) -> list[Path]:
    """把本阶段骨架写进步目录，已有件不覆盖；返回本次新写的文件。"""
    step_dir = Path(step_dir)
    step_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for _code, artifact, text in stage_skeletons(step_id, profile):
        if not artifact:
            continue
        p = step_dir / f"{artifact}.md"
        if p.exists() and not force:
            continue
        p.write_text(text, encoding="utf-8")
        written.append(p)
    return written
