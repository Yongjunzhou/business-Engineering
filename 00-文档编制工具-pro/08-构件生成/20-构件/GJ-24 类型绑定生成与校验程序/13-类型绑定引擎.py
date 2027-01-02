#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""类型绑定引擎：生成与校验，并提供 validate_binding 供契约校验。

子命令：
    生成  从手册绑定章解析绑定 JSON；解析失败不落盘
    校验  校验绑定 JSON 的 schema、指纹、覆盖词表、放置表与必读条目

由 11-类型绑定.py 经命令分发调入；validate_binding 按 IF-38 供 GJ-16 契约校验引擎调，
作 J-12 校验回执的判据。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, ensure_utf8, map_legacy_path, parse_tables, read_text, row_get, sha8,
)
from 判据摘录 import resolve_entries as resolve_excerpt_entries  # noqa: E402
from 条目指纹 import collection_digest, entry_fingerprints  # noqa: E402
from 条目指纹 import items_from_file as _条目表  # noqa: E402

TOOL_DIR = ROOT / "00-文档编制工具" / "05-实现方案"
BIND_DIR = path_of("binding.dir")
OVERRIDE_FIELDS = (
    "level_default", "crops", "gates", "reader_points", "extra_processes",
    "commit_and_records", "prohibitions_exemptions", "preflight_checks",
    "type_selection", "reader_profile_trials", "final_readthrough",
)
ANCHOR_REQUIRED = tuple(k for k in OVERRIDE_FIELDS if k not in ("level_default", "extra_processes"))
LEVELS = ("一般", "合格", "良好", "优秀", "优加")
T_ID_RE = re.compile(r"^T-\d{2}$")


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except Exception:
        return str(p)


def 条目指纹摘要(path) -> dict:
    """按 fp_ver=1 条目正文指纹算一份文件的条目集合摘要与逐条条目指纹。"""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(str(p))
    items = _条目表(p)
    return {"条目数": len(items), "集合摘要": collection_digest(items),
            "条目": entry_fingerprints(items)["条目"]}


def _条目指纹块(manual: Path, binding_src: Path | None) -> dict:
    block = {"fp_ver": 1, "manual": 条目指纹摘要(manual)}
    if binding_src is not None and binding_src.is_file():
        block["binding_source"] = 条目指纹摘要(binding_src)
    return block


def 解析所用版本(task_root) -> dict:
    """按开工记录与设计基线登记解析所用版本，不读下游正文里的版本号字面。"""
    root = Path(task_root)
    out = {"来源": [], "规则表版本": "", "引擎版本": "", "质量等级": "", "批次": ""}
    rec = root / "开工记录.json"
    if rec.is_file():
        try:
            d = json.loads(read_text(rec))
            out["批次"] = str(d.get("批次", "") or "")
            out["质量等级"] = str(d.get("质量上限", "") or "")
            out["来源"].append("开工记录.json")
        except Exception:
            pass
    log = root / "事件日志.jsonl"
    if log.is_file():
        try:
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if ev.get("type") == "开工":
                    pl = ev.get("payload") or {}
                    out["规则表版本"] = str(pl.get("规则表版本", "") or "")
                    out["引擎版本"] = str(pl.get("引擎版本", "") or "")
                    out["来源"].append("事件日志.jsonl 开工事件")
                    break
        except Exception:
            pass
    baseline = ROOT / "00-文档编制工具-pro" / "05-设计定义" / "01-文档编制工具设计定义.md"
    if baseline.is_file():
        try:
            lines = read_text(baseline).splitlines()
            for ln in lines[:12]:
                mo = re.search(r"版本号\s*(v\d+(?:\.\d+)*)", ln)
                if mo:
                    out["设计基线版本"] = mo.group(1)
                    break
            bl_no, bl_ver = "", ""
            in_sec = False
            for ln in lines:
                if ln.strip().startswith("## 7 设计基线登记"):
                    in_sec = True
                    continue
                if in_sec and ln.startswith("## "):
                    break
                if not in_sec:
                    continue
                m1 = re.search(r"BL-\d+", ln)
                if m1 and "基线编号" in ln:
                    bl_no = m1.group(0)
                m2 = re.search(r"基线版本：\s*(v\d+(?:\.\d+)*)", ln)
                if m2:
                    bl_ver = m2.group(1)
            if bl_no:
                out["设计基线编号"] = bl_no
            if bl_ver:
                out["设计基线版本"] = bl_ver
            if out.get("设计基线版本") or out.get("设计基线编号"):
                out["来源"].append("设计基线登记")
        except Exception:
            pass
    return out


def _resolve(raw: str) -> Path:
    p = Path(map_legacy_path(str(raw or "").strip()))
    if p.is_absolute():
        return p
    if (ROOT / p).exists():
        return ROOT / p
    if (TOOL_DIR / p).exists():
        return TOOL_DIR / p
    return ROOT / p


def _find_binding_section(lines: list[str]) -> tuple[int, int] | None:
    """找含「类型绑定」且内有字段-取值表或 binding_id 的节。"""
    heads = [(i, re.match(r"^(#+)", l).group(1), l.strip())
             for i, l in enumerate(lines, 1) if re.match(r"^#{2,4} ", l)]
    candidates = [(i, lv) for i, lv, t in heads if "类型绑定" in t and "类型绑定卡" not in t]
    if not candidates:
        return None
    ranged = []
    for start, level in candidates:
        end = len(lines)
        for ln, lv2, _ in heads:
            if ln > start and len(lv2) <= len(level):
                end = ln - 1
                break
        section = "\n".join(lines[start - 1:end])
        ranged.append((start, end, section, str(lines[start - 1])))
    for start, end, section, title in ranged:
        if "binding_id" in section:
            return start, end
    for start, end, section, title in ranged:
        if "自身" in title and "类型绑定" in title:
            return start, end
    return None


def _tables_in(section_lines: list[str]) -> list[dict]:
    return parse_tables("\n".join(section_lines))


def _kv_table(tables: list[dict]) -> dict[str, str]:
    for t in tables:
        h = t["header"]
        if any("字段" in x for x in h) and any(("取值" in x or "填写" in x) for x in h):
            out: dict[str, str] = {}
            for _, cells in t["rows"]:
                k = row_get(cells, h, "字段").strip()
                v = row_get(cells, h, "取值").strip() or row_get(cells, h, "填写").strip()
                if k:
                    out[k] = v
            if out:
                return out
    return {}


def _parse_params(tables: list[dict]) -> list[dict]:
    for t in tables:
        h = t["header"]
        if any("参数" in x for x in h) and any(("填写" in x or "取值" in x) for x in h):
            rows = []
            for _, c in t["rows"]:
                name = (row_get(c, h, "参数名称").strip()
                        or row_get(c, h, "参数").strip())
                if not name or name in ("填写", "说明"):
                    continue
                value = (row_get(c, h, "填写内容").strip()
                         or row_get(c, h, "取值").strip()
                         or row_get(c, h, "填写").strip())
                source = (row_get(c, h, "取值出处").strip()
                          or row_get(c, h, "说明").strip()
                          or row_get(c, h, "出处").strip())
                rows.append({"name": name, "value": value, "source": source})
            if rows:
                return rows
    return []


def _parse_stage_outputs(tables: list[dict]) -> list[dict]:
    for t in tables:
        h = t["header"]
        if any("阶段" in x for x in h) and any("交付" in x or "产出" in x for x in h) \
                and any(("存放位置" in x or "落点" in x or "判据" in x) for x in h):
            out = []
            for _, c in t["rows"]:
                stage = (row_get(c, h, "阶段").strip())
                if not stage:
                    continue
                out.append({
                    "stage": stage,
                    "deliverable": (row_get(c, h, "交付内容").strip()
                                    or row_get(c, h, "交付").strip()
                                    or row_get(c, h, "产出").strip()),
                    "location": (row_get(c, h, "存放位置").strip()
                                 or row_get(c, h, "落点").strip()),
                    "criterion": (row_get(c, h, "判定依据").strip()
                                  or row_get(c, h, "判据").strip()),
                    "evidence": (row_get(c, h, "证据材料").strip()
                                 or row_get(c, h, "证据").strip()),
                })
            if out:
                return out
    return []


def _parse_stage_table(tables: list[dict]) -> list[dict]:
    for t in tables:
        h = t["header"]
        if any("阶段" in x for x in h) and any("判据" in x for x in h) \
                and any(("范例" in x or "作业指南" in x) for x in h):
            out = []
            for _, c in t["rows"]:
                stage = (row_get(c, h, "阶段名称").strip()
                         or row_get(c, h, "阶段").strip())
                if not stage:
                    continue
                out.append({
                    "stage": stage,
                    "guide_ref": row_get(c, h, "作业指南").strip(),
                    "criteria_ref": row_get(c, h, "判据").strip(),
                    "example_ref": (row_get(c, h, "范例取材").strip()
                                     or row_get(c, h, "范例").strip()),
                    "deliverable": (row_get(c, h, "交付内容").strip()
                                    or row_get(c, h, "交付").strip()
                                    or row_get(c, h, "产出").strip()),
                })
            if out:
                return out
    return []


def _parse_placements(tables: list[dict]) -> list[dict] | None:
    for t in tables:
        h = t["header"]
        if any("T" in x or "t_id" in x for x in h) and any(("基表步" in x or "base_step" in x) for x in h):
            out = []
            for _, c in t["rows"]:
                src = (row_get(c, h, "来源步").strip()
                       or row_get(c, h, "原步号").strip()
                       or row_get(c, h, "旧步号").strip()
                       or row_get(c, h, "步号").strip())
                tid = (row_get(c, h, "T").strip()
                       or row_get(c, h, "t_id").strip())
                base = (row_get(c, h, "基表步").strip()
                        or row_get(c, h, "base_step").strip())
                order = row_get(c, h, "次序").strip() or row_get(c, h, "order").strip()
                if not (src and tid and base):
                    continue
                out.append({
                    "source_step": src,
                    "t_id": tid,
                    "base_step": int(base) if str(base).isdigit() else base,
                    "order": int(order) if str(order).isdigit() else (len(out) + 1),
                })
            return out
    return None


OVERRIDE_LABELS = {
    "等级缺省": "level_default",
    "裁剪清单": "crops",
    "关口规则增补": "gates",
    "试读点与读者回执": "reader_points",
    "额外工序": "extra_processes",
    "特有步骤": "extra_processes",
    "提交与记录约定": "commit_and_records",
    "本类禁令与免修": "prohibitions_exemptions",
    "开工自检与前置核对": "preflight_checks",
    "类型选定与登记": "type_selection",
    "读者画像与专项试跑": "reader_profile_trials",
    "成稿通读与关口前全篇读": "final_readthrough",
}
OVERRIDE_KINDS = {
    "crops": "覆盖-裁剪",
    "gates": "覆盖-关口",
    "reader_points": "覆盖-试读",
    "commit_and_records": "覆盖-提交记录",
    "prohibitions_exemptions": "覆盖-禁令免修",
    "preflight_checks": "覆盖-开工核对",
    "type_selection": "覆盖-类型选定",
    "reader_profile_trials": "覆盖-读者画像试跑",
    "final_readthrough": "覆盖-通读",
}


def _is_empty_fill(v: str) -> bool:
    s = str(v or "").strip()
    return (not s) or s in ("无", "—", "-") or s.startswith("无（") or s.startswith("无，")


def _heading_lines(lines: list[str]) -> list[tuple[int, int, str]]:
    """标题行（行号, 级别, 题文），跳过代码围栏内的行。"""
    out: list[tuple[int, int, str]] = []
    in_fence = False
    for i, l in enumerate(lines, 1):
        s = l.lstrip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", l)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def _span_end(lines: list[str], heads: list[tuple[int, int, str]], i: int, level: int) -> int:
    end = len(lines)
    for ln, lv, _ in heads:
        if ln > i and lv <= level:
            end = ln - 1
            break
    while end > i and not lines[end - 1].strip():
        end -= 1
    return end


def _section_span(lines: list[str], anchor: str):
    """按节题定位行段；先找标题行，再退回首次出现的正文行。"""
    anchor = str(anchor or "").strip()
    if not anchor:
        return None
    heads = _heading_lines(lines)
    for i, level, title in heads:
        if anchor not in title:
            continue
        return i, _span_end(lines, heads, i, level)
    for i, l in enumerate(lines, 1):
        if anchor in l:
            end = i
            while end < len(lines) and lines[end].strip() and not lines[end].startswith("#"):
                end += 1
            while end > i and not lines[end - 1].strip():
                end -= 1
            return i, max(i, end)
    return None


def _numbered_section(lines: list[str], num: str):
    heads = _heading_lines(lines)
    for i, level, title in heads:
        if level < 2 or level > 4:
            continue
        m = re.match(r"^(\d+(?:\.\d+)+)\s+(.+?)$", title)
        if not m or m.group(1) != num:
            continue
        return {"anchor": f"{num} {m.group(2).strip()}", "start": i,
                "end": _span_end(lines, heads, i, level)}
    return None


def _parse_override_rows(tables: list[dict]) -> list[dict] | None:
    for t in tables:
        h = t["header"]
        if not any("覆盖项" in x for x in h):
            continue
        rows = []
        for _, c in t["rows"]:
            item = row_get(c, h, "覆盖项").strip()
            if not item:
                continue
            rows.append({
                "item": item,
                "fill": row_get(c, h, "填写").strip() or row_get(c, h, "有无").strip(),
                "anchor": row_get(c, h, "节锚").strip() or row_get(c, h, "source_anchor").strip(),
                "summary": row_get(c, h, "规则摘要").strip() or row_get(c, h, "规则").strip(),
            })
        return rows
    return None


def _parse_crop_table(tables: list[dict]) -> list[dict]:
    for t in tables:
        h = t["header"]
        if any("裁剪名称" in x for x in h) and any("适用情形" in x or "条件" in x for x in h):
            out = []
            for _, c in t["rows"]:
                name = row_get(c, h, "裁剪名称").strip()
                if not name or name.startswith("—"):
                    continue
                out.append({
                    "name": name,
                    "condition": row_get(c, h, "适用情形").strip(),
                    "compensation": (row_get(c, h, "补做证据").strip()
                                     or row_get(c, h, "补偿").strip()),
                    "source_anchor": (row_get(c, h, "节锚").strip()
                                      or row_get(c, h, "source_anchor").strip()),
                })
            return out
    return []


def _parse_reader_points_table(tables: list[dict]) -> list[dict]:
    for t in tables:
        h = t["header"]
        if not (any("试读位置" in x for x in h) or any("读者问题" in x for x in h)):
            continue
        out = []
        for _, c in t["rows"]:
            name = row_get(c, h, "试读位置").strip()
            if not name or name.startswith("—"):
                continue
            out.append({
                "name": name,
                "before_stage": row_get(c, h, "所在关口").strip(),
                "material": row_get(c, h, "送检材料").strip(),
                "questions": row_get(c, h, "读者问题").strip(),
                "source_anchor": (row_get(c, h, "节锚").strip()
                                  or row_get(c, h, "source_anchor").strip()),
            })
        return out
    return []


def _parse_refs_table(tables: list[dict], manual_path: Path, manual_rel: str,
                      type_name: str = "") -> dict:
    out = {"example_refs": [], "template_refs": [], "reading": []}
    for t in tables:
        h = t["header"]
        if not (any("类别" in x for x in h)
                and any(("节锚" in x or "source_anchor" in x) for x in h)):
            continue
        n_ex = 0
        for _, c in t["rows"]:
            kind = row_get(c, h, "类别").strip()
            name = row_get(c, h, "名称").strip()
            raw_path = row_get(c, h, "路径").strip().strip("`")
            anchor = (row_get(c, h, "节锚").strip()
                      or row_get(c, h, "source_anchor").strip())
            if not kind or not name or not anchor:
                continue
            target = _resolve(raw_path) if raw_path and raw_path != "本手册" else manual_path
            if not target.is_file():
                raise ValueError(f"范例与模板绑定路径不存在：{raw_path}")
            rel = manual_rel if target.resolve() == manual_path.resolve() else _rel(target)
            span = _section_span(read_text(target).splitlines(), anchor)
            if not span:
                raise ValueError(f"范本与模板节锚找不到：{name} → {anchor}（{rel}）")
            start, end = span
            if kind.startswith("范例"):
                n_ex += 1
                rec = {"example_id": f"E-{n_ex:02d}", "name": name, "path": rel,
                       "section_anchor": anchor, "start": start, "end": end}
                out["example_refs"].append(rec)
                out["reading"].append({
                    "kind": "类型范例", "path": rel, "start": start, "end": end,
                    "purpose": f"风格范例·{name}", "section_anchor": anchor})
            elif kind.startswith("模板"):
                out["template_refs"].append({
                    "name": name, "path": rel, "section_anchor": anchor,
                    "start": start, "end": end})
                out["reading"].append({
                    "kind": "类型模板", "path": rel, "start": start, "end": end,
                    "purpose": f"{type_name or '类型'}模板·{name}", "section_anchor": anchor})
        return out
    return out


def _heading_span_by_keyword(lines: list[str], keyword: str):
    """按标题含关键词找第一个标题，返回题文、起止行。"""
    heads = _heading_lines(lines)
    for i, level, title in heads:
        if keyword in title:
            end = _span_end(lines, heads, i, level)
            return {"anchor": title.strip(), "start": i, "end": end}
    return None


def _new_format_reading(manual_lines: list[str], manual_rel: str) -> list[dict]:
    """六块规定：必读条目取框架表、本类判据、通用底线、证据与度量、特例与判例。"""
    out: list[dict] = []
    for keyword in ("框架表", "本类判据", "通用底线", "证据与度量", "特例与判例"):
        sec = _heading_span_by_keyword(manual_lines, keyword)
        if sec:
            out.append({"name": f"规定·{keyword}", "path": manual_rel,
                        "section_anchor": sec["anchor"], "kind": "类型判据",
                        "start": sec["start"], "end": sec["end"]})
    return out


def _general_bottom_reading():
    """通用规定的通用底线节；文件未落盘时返回 None。"""
    p = Path(path_of("design.manuals_dir")) / "09-通用文档内容规定.md"
    if not p.is_file():
        return None
    lines = read_text(p).splitlines()
    sec = _heading_span_by_keyword(lines, "通用底线")
    if not sec:
        return None
    return {"name": "通用底线", "path": _rel(p), "section_anchor": sec["anchor"],
            "kind": "通用底线", "start": sec["start"], "end": sec["end"]}


def _criteria_refs(stage_table: list[dict], manual_lines: list[str],
                   manual_rel: str, strict: bool = False) -> list[dict]:
    out: list[dict] = []
    seen = set()
    new_fmt = bool(_heading_span_by_keyword(manual_lines, "成品形态"))
    for row in stage_table:
        stage = str(row.get("stage") or "")
        text = str(row.get("criteria_ref") or "")
        for part in re.split(r"[；;]", text):
            part = part.strip()
            if not part:
                continue
            if strict and re.search(r"\d\s*(?:至|到)\s*\d", part):
                raise ValueError(f"判据名称含范围写法，须逐节号列出：{stage} → {part}")
            m = re.search(r"(\d{2})\s*号规则集", part)
            if m:
                key = ("rule", part)
                if key not in seen:
                    seen.add(key)
                    out.append({"rule_id": m.group(0).strip(), "clause": part})
            for num in re.findall(r"(?<![\d.])(\d+\.\d+)(?![\d.])", part):
                sec = _numbered_section(manual_lines, num)
                if not sec:
                    if strict:
                        before = part[:part.find(num)]
                        if not re.search(r"\d{2}\s*号[^；;]*$", before):
                            raise ValueError(f"判据节找不到：{stage} → {num}（{part}）")
                    continue
                key = ("sec", sec["anchor"])
                if key in seen:
                    continue
                seen.add(key)
                out.append({"name": f"{stage} 判据", "path": manual_rel,
                            "section_anchor": sec["anchor"],
                            "start": sec["start"], "end": sec["end"]})
            if new_fmt and re.search(r"(?<![\d-])\d{2}-[CG]\d{2}(?!\d)", part):
                for sec in _new_format_reading(manual_lines, manual_rel):
                    key = ("sec", sec["path"], sec["section_anchor"])
                    if key in seen or ("sec", sec["section_anchor"]) in seen:
                        continue
                    seen.add(key)
                    out.append(sec)
                if re.search(r"(?<![\d-])\d{2}-G\d{2}(?!\d)", part):
                    gsec = _general_bottom_reading()
                    if gsec and ("sec", gsec["path"], gsec["section_anchor"]) not in seen:
                        seen.add(("sec", gsec["path"], gsec["section_anchor"]))
                        out.append(gsec)
    return out


def cmd_generate(args) -> int:
    manual = _resolve(args.manual)
    if not manual.is_file():
        print(f"手册不存在：{manual}")
        return 2
    text = read_text(manual)
    lines = text.splitlines()
    src_arg = str(getattr(args, "binding_source", "") or "").strip()
    external = bool(src_arg)
    if external:
        binding_src = _resolve(src_arg)
        if not binding_src.is_file():
            print(f"类型概要设计不存在：{binding_src}")
            return 2
        src_text = read_text(binding_src)
    else:
        binding_src = manual
        src_text = text
    src_lines = src_text.splitlines()
    sec = _find_binding_section(src_lines)
    if not sec:
        print("未找到绑定章：须有含「类型绑定」且含绑定身份表的节" + ("（类型概要设计）" if external else ""))
        return 1
    start, end = sec
    section_lines = src_lines[start - 1:end]
    tables = _tables_in(section_lines)
    all_tables = parse_tables(src_text)
    kv = _kv_table(tables)
    kv = {str(k): str(v).strip().strip("`") for k, v in kv.items()}
    bid = str(kv.get("binding_id") or args.binding_id or "").strip()
    if not bid:
        print("绑定身份缺 binding_id")
        return 1
    route_src = str(kv.get("路由来源与行号") or kv.get("路由来源与动作行") or kv.get("路由来源") or "").strip()
    route_row = str(kv.get("路由行") or kv.get("行号") or "").strip()
    if route_src and not route_row:
        m = re.search(r"(表6-[23])\s*[：: ]*\s*[「]?([^」]+?)[」]?(?:动作行|行)?$", route_src)
        if m:
            route_src, route_row = m.group(1), m.group(2).strip()
    type_name = str(kv.get("类型名") or "").strip()
    step_dir = str(kv.get("step_list_dir") or "").strip()
    variant = kv.get("变体键") or None
    if variant in ("无", "—", "-", ""):
        variant = None
    applicable = kv.get("适用书目") or None
    if applicable in ("无", "—", "-", ""):
        applicable = None
    if not (route_src and route_row and type_name and step_dir):
        print("绑定身份缺项：需 route/type_name/step_list_dir")
        return 1
    # slots parse from binding section then whole manual as fallback
    params = _parse_params(tables) or _parse_params(all_tables)
    stage_outputs = _parse_stage_outputs(tables) or _parse_stage_outputs(all_tables)
    stage_table = _parse_stage_table(tables) or _parse_stage_table(all_tables)
    if not params or not stage_outputs or not stage_table:
        print("绑定章缺表：需七样参数表、阶段产出表、逐阶表（或当前手册未改成可解析表）")
        return 1
    placements = _parse_placements(tables)
    if placements is None:
        if ("无特有步骤" in "\n".join(section_lines)
                or "无额外工序" in "\n".join(section_lines)):
            placements = []
        else:
            print("绑定章缺放置表，且未声明无特有步骤")
            return 1
    source_list = None
    if placements:
        src_path = str(kv.get("来源清单") or "").strip()
        if not src_path:
            print("有放置表但缺 source_list 路径")
            return 1
        sp = _resolve(src_path)
        if not sp.is_file():
            print(f"来源清单不存在：{sp}")
            return 1
        try:
            src_mv = str(json.loads(read_text(sp)).get("model_version") or "4.0")
        except Exception:
            src_mv = "4.0"
        source_list = {"path": _rel(sp), "fp": sha8(sp), "model_version": src_mv}
    manual_rel = _rel(manual)
    source_rel = _rel(binding_src)
    overrides = {k: None for k in OVERRIDE_FIELDS}
    req: list[dict] = []
    try:
        ref_pack = _parse_refs_table(tables, manual, manual_rel, type_name)
    except ValueError as exc:
        print(str(exc))
        return 1
    try:
        criteria_refs = _criteria_refs(stage_table, lines, manual_rel, strict=external)
    except ValueError as exc:
        print(str(exc))
        return 1
    for e in criteria_refs:
        if "section_anchor" in e:
            ek = str(e.get("kind") or "类型判据")
            purpose = (f"通用底线·{e['section_anchor']}" if ek == "通用底线"
                       else f"{type_name or '类型'}判据·{e['section_anchor']}")
            req.append({"kind": ek, "path": e["path"], "start": e["start"],
                        "end": e["end"], "purpose": purpose,
                        "section_anchor": e["section_anchor"]})
    ov_rows = _parse_override_rows(tables)
    if ov_rows is not None:
        for row in ov_rows:
            label = row["item"]
            field = OVERRIDE_LABELS.get(label)
            if not field:
                continue
            fill, anchor, summary = row["fill"], row["anchor"], row["summary"]
            if field == "level_default":
                if fill.strip() in LEVELS:
                    overrides[field] = fill.strip()
                continue
            if field == "extra_processes":
                if placements:
                    overrides[field] = {
                        "source_list": (source_list or {}).get("path", ""),
                        "note": summary or f"附录 A 表一十列 {len(placements)} 步",
                    }
                continue
            if _is_empty_fill(fill):
                continue
            if field == "crops":
                items = _parse_crop_table(tables)
                if not items:
                    items = [{"name": label, "condition": "",
                              "compensation": summary, "source_anchor": anchor}]
                for it in items:
                    if not it.get("source_anchor"):
                        it["source_anchor"] = anchor
                anchor = anchor or items[0].get("source_anchor", "")
                overrides[field] = items
            elif field == "reader_points":
                items = _parse_reader_points_table(tables)
                if not items:
                    items = [{"name": label, "before_stage": "", "material": "",
                              "questions": summary, "source_anchor": anchor}]
                for it in items:
                    if not it.get("source_anchor"):
                        it["source_anchor"] = anchor
                anchor = anchor or items[0].get("source_anchor", "")
                overrides[field] = items
            elif field == "type_selection":
                overrides[field] = {"rule": summary or fill, "source_anchor": anchor}
            else:
                overrides[field] = [{"name": label, "rule": summary or fill,
                                     "source_anchor": anchor}]
            kind = OVERRIDE_KINDS.get(field)
            if kind and anchor:
                span = _section_span(src_lines, anchor)
                if not span:
                    print(f"覆盖项节锚找不到：{label} → {anchor}")
                    return 1
                req.append({"kind": kind, "path": source_rel, "start": span[0],
                            "end": span[1], "purpose": summary or label,
                            "section_anchor": anchor})
    req.extend(ref_pack["reading"])
    seen_r = set()
    uniq_req: list[dict] = []
    for e in req:
        key = (e.get("kind"), e.get("path"), e.get("start"), e.get("end"),
               e.get("section_anchor"))
        if key in seen_r:
            continue
        seen_r.add(key)
        uniq_req.append(e)
    try:
        uniq_req = resolve_excerpt_entries(uniq_req)
    except ValueError as exc:
        print(f"判据摘录解析失败：{exc}")
        return 1
    data = {
        "schema_version": "2" if external else "1",
        "binding_id": bid,
        "route": {
            "source": route_src,
            "row": route_row,
            "type_name": type_name,
            "variant": variant,
            "applicable_book": applicable,
        },
        "manual": {
            "path": manual_rel,
            "version": str(kv.get("版本") or ""),
            "fp": sha8(manual),
            "lines": len(lines),
        },
        "step_list_dir": step_dir,
        "profile": {"base": "doc-authoring", "overrides": {}},
        "slots": {
            "params": params,
            "stage_outputs": stage_outputs,
            "stage_table": stage_table,
            "criteria_refs": criteria_refs,
            "template_refs": ref_pack["template_refs"],
            "example_refs": ref_pack["example_refs"],
        },
        "source_list": source_list,
        "placements": placements,
        "overrides": overrides,
        "required_reading": uniq_req,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    if external:
        data["binding_source"] = {
            "path": source_rel,
            "version": str(kv.get("版本") or ""),
            "fp": sha8(binding_src),
            "lines": len(src_lines),
        }
    data["条目指纹"] = _条目指纹块(manual, binding_src if external else None)
    if args.patch:
        patch_path = _resolve(args.patch)
        if not patch_path.is_file():
            print(f"补录文件不存在：{patch_path}")
            return 1
        try:
            patch = json.loads(read_text(patch_path))
        except Exception as exc:
            print(f"补录文件不是 JSON：{exc}")
            return 1
        for k, v in patch.items():
            if k == "patch_reason":
                data["patch_reason"] = v
            elif k == "overrides" and isinstance(v, dict):
                data["overrides"].update(v)
            elif k == "required_reading" and isinstance(v, list):
                data["required_reading"] = v
            else:
                data[k] = v
    out = _resolve(args.out) if args.out else BIND_DIR / f"{bid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"已生成 {out}")
    print(f"binding_fp {sha8(out)}")
    return 0


def validate_binding(path: Path, task_root=None) -> list[str]:
    errs: list[str] = []
    try:
        data = json.loads(read_text(path))
    except Exception as exc:
        return [f"不是合法 JSON：{exc}"]
    req = ("schema_version", "binding_id", "route", "manual", "step_list_dir",
           "profile", "slots", "source_list", "placements", "overrides", "required_reading")
    for k in req:
        if k not in data:
            errs.append(f"缺顶层字段：{k}")
    if errs:
        return errs
    schema = str(data.get("schema_version"))
    if schema not in ("1", "2"):
        errs.append("schema_version 必须为 1 或 2")
    if data.get("binding_id") != path.stem and not str(path.stem).endswith(str(data.get("binding_id"))):
        # allow numbered prefix e.g. 01-研究报告
        if not str(path.stem).endswith(str(data.get("binding_id"))):
            errs.append(f"binding_id {data.get('binding_id')} 与文件名 {path.stem} 不符")
    route = data.get("route") or {}
    for k in ("source", "row", "type_name"):
        if not str(route.get(k) or "").strip():
            errs.append(f"route 缺 {k}")
    manual = data.get("manual") or {}
    mp = _resolve(str(manual.get("path") or ""))
    if not mp.is_file():
        errs.append(f"manual 文件不存在：{manual.get('path')}")
    elif str(manual.get("fp") or "") != sha8(mp):
        errs.append(f"manual.fp 不符：记 {manual.get('fp')}，现行 {sha8(mp)}")
    if schema == "2":
        bs = data.get("binding_source") or {}
        bp = _resolve(str(bs.get("path") or ""))
        if not bs or not str(bs.get("path") or "").strip():
            errs.append("schema 2 缺 binding_source")
        elif not bp.is_file():
            errs.append(f"binding_source 文件不存在：{bs.get('path')}")
        elif str(bs.get("fp") or "") != sha8(bp):
            errs.append(f"binding_source.fp 不符：记 {bs.get('fp')}，现行 {sha8(bp)}")
        for row in (data.get("slots") or {}).get("stage_table") or []:
            txt = str(row.get("criteria_ref") or "")
            if re.search(r"\d\s*(?:至|到)\s*\d", txt):
                errs.append(f"判据名称含范围写法：{row.get('stage')} → {txt}")
    sld = str(data.get("step_list_dir") or "")
    if not sld:
        errs.append("缺 step_list_dir")
    elif not (_resolve(sld).exists() or sld.startswith("02-步骤清单/")):
        errs.append(f"step_list_dir 不合：{sld}")
    pl = data.get("placements")
    if not isinstance(pl, list):
        errs.append("placements 必须为数组")
        pl = []
    src = data.get("source_list")
    if src is None:
        if pl:
            errs.append("source_list 为 null 时 placements 必须为空")
    else:
        sp = _resolve(str((src or {}).get("path") or ""))
        if not sp.is_file():
            errs.append(f"source_list 不存在：{(src or {}).get('path')}")
        else:
            if str((src or {}).get("fp") or "") != sha8(sp):
                errs.append("source_list.fp 不符")
            try:
                actual_mv = str(json.loads(read_text(sp)).get("model_version") or "")
            except Exception:
                actual_mv = ""
            declared_mv = str((src or {}).get("model_version") or "")
            if actual_mv and declared_mv != actual_mv:
                errs.append(f"source_list.model_version 记 {declared_mv or '空'}，"
                            f"来源清单实际 {actual_mv}")
        if str((src or {}).get("model_version")) != "4.0":
            errs.append("source_list.model_version 必须为 4.0")
    seen_t = set()
    seen_src = set()
    seen_order = set()
    for i, p in enumerate(pl):
        if not isinstance(p, dict):
            errs.append(f"placements[{i}] 不是对象")
            continue
        tid = str(p.get("t_id") or "")
        if not T_ID_RE.match(tid):
            errs.append(f"placements[{i}].t_id 不合：{tid}")
        if tid in seen_t:
            errs.append(f"t_id 重复：{tid}")
        seen_t.add(tid)
        sstep = str(p.get("source_step") or "")
        if sstep in seen_src:
            errs.append(f"source_step 重复：{sstep}")
        seen_src.add(sstep)
        bs = p.get("base_step")
        if not isinstance(bs, int) or not 1 <= bs <= 7:
            errs.append(f"base_step 越界：{bs}")
        key = (bs, p.get("order"))
        if key in seen_order:
            errs.append(f"base_step/order 重复：{key}")
        seen_order.add(key)
    ov = data.get("overrides") if isinstance(data.get("overrides"), dict) else {}
    for k, v in ov.items():
        if k not in OVERRIDE_FIELDS:
            errs.append(f"覆盖项越界：{k}")
        if v is None:
            continue
        if k == "level_default" and v not in LEVELS:
            errs.append(f"level_default 不合：{v}")
        if k in ANCHOR_REQUIRED:
            items = v if isinstance(v, list) else [v]
            if not any(isinstance(x, dict) and str(x.get("source_anchor") or "").strip() for x in items):
                errs.append(f"覆盖项缺 source_anchor：{k}")
    # required_reading range check
    rr = data.get("required_reading")
    if isinstance(rr, list):
        for i, e in enumerate(rr):
            if not isinstance(e, dict):
                errs.append(f"required_reading[{i}] 不是对象")
                continue
            pth = _resolve(str(e.get("path") or ""))
            if not pth.is_file():
                errs.append(f"required_reading[{i}] 文件不存在：{e.get('path')}")
                continue
            lines = read_text(pth).splitlines()
            a, b = e.get("start"), e.get("end")
            if not isinstance(a, int) or not isinstance(b, int) or a < 1 or b < a or b > len(lines):
                errs.append(f"required_reading[{i}] 行段越界：{a}-{b}")
                continue
            anchor = str(e.get("section_anchor") or "").strip()
            if anchor and not any(anchor in lines[j - 1] for j in range(a, b + 1)):
                errs.append(f"required_reading[{i}] 节锚不在行段：{anchor}")
    eb = data.get("条目指纹")
    if isinstance(eb, dict):
        if int(eb.get("fp_ver", 0) or 0) != 1:
            errs.append("条目指纹 fp_ver 必须为 1")
        try:
            cur = 条目指纹摘要(mp) if mp.is_file() else None
        except Exception:
            cur = None
        if cur is None:
            errs.append("条目不可解析：manual 文件不可读")
        elif eb.get("manual") != cur:
            errs.append(f"条目指纹不符：manual 记 {eb.get('manual')}，现行 {cur}")
        if schema == "2":
            bs = data.get("binding_source") or {}
            bp = _resolve(str(bs.get("path") or ""))
            try:
                cur2 = 条目指纹摘要(bp) if bp.is_file() else None
            except Exception:
                cur2 = None
            if cur2 is None:
                errs.append("条目不可解析：binding_source 文件不可读")
            elif eb.get("binding_source") != cur2:
                errs.append(f"条目指纹不符：binding_source 记 {eb.get('binding_source')}，现行 {cur2}")
    if task_root:
        ver = 解析所用版本(task_root)
        if not ver.get("来源"):
            errs.append("版本不可解析：任务根无开工记录与开工事件")
    return errs


def cmd_validate(args) -> int:
    paths = []
    if args.all:
        paths = sorted(BIND_DIR.glob("*.json"))
        if not paths:
            print("没有类型绑定 JSON")
            return 1
    else:
        if not args.binding:
            print("校验须 --binding <path> 或 --all")
            return 2
        paths = [_resolve(args.binding)]
    task_root = getattr(args, "task_root", "") or ""
    if task_root:
        ver = 解析所用版本(task_root)
        print(f"所用版本：{json.dumps(ver, ensure_ascii=False)}")
    bad = 0
    for p in paths:
        if not p.is_file():
            print(f"不存在：{p}")
            bad += 1
            continue
        errs = validate_binding(p, task_root=task_root or None)
        if errs:
            bad += 1
            print(f"[不合] {p.name}")
            for e in errs:
                print("  - " + e)
        else:
            print(f"[通过] {p.name}")
    return 0 if bad == 0 else 1


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="11-类型绑定.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("生成")
    g.add_argument("--manual", required=True)
    g.add_argument("--binding-source", default="", help="类型概要设计路径；缺省则从手册绑定章读取")
    g.add_argument("--out", default="")
    g.add_argument("--binding-id", default="")
    g.add_argument("--patch", default="")
    v = sub.add_parser("校验")
    v.add_argument("--binding", default="")
    v.add_argument("--all", action="store_true")
    v.add_argument("--task-root", default="", help="任务根；给时为所用版本解析来源")
    args = ap.parse_args(argv)
    if args.cmd == "生成":
        return cmd_generate(args)
    return cmd_validate(args)


if __name__ == "__main__":
    sys.exit(main())
