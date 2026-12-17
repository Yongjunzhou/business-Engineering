#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""类型绑定引擎：生成与校验。

子命令：
    生成  从手册绑定章解析绑定 JSON；解析失败不落盘
    校验  校验绑定 JSON 的 schema、指纹、覆盖词表、放置表与必读条目

由 01-工作脚本/01-命令入口/11-类型绑定.py 经命令分发调入。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, ensure_utf8, parse_tables, read_text, row_get, sha8,
)

TOOL_DIR = ROOT / "00-文档编制工具" / "05-执行纪律"
BIND_DIR = TOOL_DIR / "03-判据参数" / "13-类型绑定"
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


def _resolve(raw: str) -> Path:
    p = Path(str(raw or "").strip())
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
                and any(("范例" in x or "通用指南" in x) for x in h):
            out = []
            for _, c in t["rows"]:
                stage = (row_get(c, h, "阶段名称").strip()
                         or row_get(c, h, "阶段").strip())
                if not stage:
                    continue
                out.append({
                    "stage": stage,
                    "guide_ref": row_get(c, h, "通用指南").strip(),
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


def cmd_generate(args) -> int:
    manual = _resolve(args.manual)
    if not manual.is_file():
        print(f"手册不存在：{manual}")
        return 2
    text = read_text(manual)
    lines = text.splitlines()
    sec = _find_binding_section(lines)
    if not sec:
        print("未找到绑定章：须有含「类型绑定」且含绑定身份表的节")
        return 1
    start, end = sec
    section_lines = lines[start - 1:end]
    tables = _tables_in(section_lines)
    all_tables = parse_tables(text)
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
        if "无额外工序" in "\n".join(section_lines):
            placements = []
        else:
            print("绑定章缺放置表，且未声明无额外工序")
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
        source_list = {"path": _rel(sp), "fp": sha8(sp), "model_version": "3.0"}
    # build required_reading from stage table/other references (basic)
    req = []
    criteria_refs = []
    example_refs = []
    for row in stage_table:
        st = row["stage"]
        if row.get("criteria_ref"):
            criteria_refs.append({"name": st, "ref": row["criteria_ref"]})
        if row.get("example_ref"):
            example_refs.append({"name": st, "ref": row["example_ref"]})
    data = {
        "schema_version": "1",
        "binding_id": bid,
        "route": {
            "source": route_src,
            "row": route_row,
            "type_name": type_name,
            "variant": variant,
            "applicable_book": applicable,
        },
        "manual": {
            "path": _rel(manual),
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
            "template_refs": [],
            "example_refs": example_refs,
        },
        "source_list": source_list,
        "placements": placements,
        "overrides": {k: None for k in OVERRIDE_FIELDS},
        "required_reading": req,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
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


def validate_binding(path: Path) -> list[str]:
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
    if str(data.get("schema_version")) != "1":
        errs.append("schema_version 必须为 1")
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
    sld = str(data.get("step_list_dir") or "")
    if not sld:
        errs.append("缺 step_list_dir")
    elif not (_resolve(sld).exists() or sld.startswith("04-步骤清单/")):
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
        elif str((src or {}).get("fp") or "") != sha8(sp):
            errs.append("source_list.fp 不符")
        if str((src or {}).get("model_version")) != "3.0":
            errs.append("source_list.model_version 必须为 3.0")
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
    bad = 0
    for p in paths:
        if not p.is_file():
            print(f"不存在：{p}")
            bad += 1
            continue
        errs = validate_binding(p)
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
    g.add_argument("--out", default="")
    g.add_argument("--binding-id", default="")
    g.add_argument("--patch", default="")
    v = sub.add_parser("校验")
    v.add_argument("--binding", default="")
    v.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "生成":
        return cmd_generate(args)
    return cmd_validate(args)


if __name__ == "__main__":
    sys.exit(main())
