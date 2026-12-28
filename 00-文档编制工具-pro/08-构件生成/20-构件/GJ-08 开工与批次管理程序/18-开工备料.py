#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开工备料引擎：按类型与等级预生成入口文件草稿与开工读件单。

由 02-批次管理.py 备料 子命令调入；只备固定件与校验，不填写判断项，不启动批次。
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构", "GJ-07 步骤卡与提示渲染件"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, atomic_write_text, dispatch_main, document_conflict, ensure_utf8,
    find_entry_file, manifest_path_for_binding, parse_tables, read_text, session_id, sha8,
)
import 判据摘录  # noqa: E402
from 段授权模型 import grade_stop_set, stop_points  # noqa: E402
from 提示词模型 import (  # noqa: E402
    SEVEN_PARAMS, check_seven, read_analysis_pending, resolve_binding_choice,
)

TEMPLATE_FILE = path_of("templates.entry")
STATE_FILES = (
    "批次状态.json", "指南执行.json", "工作项状态.json", "步骤进度.json",
    "开关台账.jsonl", "取证事件.jsonl", "五查运行台账.jsonl", "停点台账.jsonl",
    "审查台账.jsonl", "确认事件.jsonl",
)
PLACEHOLDER_WORDS = ("待填", "待补", "待签", "TBD", "TODO")


def _rel(p) -> str:
    path = Path(str(p))
    try:
        path = path.resolve()
        return path.relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return str(p).replace("\\", "/")


def _abs(raw: str) -> Path:
    p = Path(str(raw or ""))
    if p.is_absolute():
        return p
    cand = ROOT / p
    if cand.is_file():
        return cand
    return TOOL_DIR / p


def _fp(rel: str) -> str:
    s = str(rel or "").replace("\\", "/").strip()
    if not s:
        return ""
    rec = 判据摘录.source_record(s)
    if rec is not None:
        return str(rec.get("fp") or "")
    p = _abs(s)
    return sha8(p) if p.is_file() else ""


def _cell(v) -> str:
    return str(v if v is not None else "").replace("\n", " ").replace("|", "\\|").strip()


def _rows(rows: list[list]) -> str:
    return "\n".join("| " + " | ".join(_cell(c) for c in r) + " |" for r in rows)


def _root_kind(root: Path) -> str:
    if not root.exists():
        return "absent"
    if not root.is_dir():
        return "file"
    if any((root / n).exists() for n in STATE_FILES):
        return "batch"
    if find_entry_file(root) is not None:
        return "entry"
    if any(p.name != "__pycache__" for p in root.iterdir()):
        return "other"
    return "empty"


def _validate(manifest_path: Path, bdata: dict, bp: Path) -> tuple[dict | None, str]:
    """核当前类型清单、绑定、主指南、有效档型、输入的现行指纹；不过返回原因。"""
    if not manifest_path.is_file():
        return None, f"步骤执行清单不存在：{manifest_path}；先由确认人重签清单，备料只核不编"
    try:
        manifest = json.loads(read_text(manifest_path))
    except Exception as exc:
        return None, f"步骤执行清单读不了：{exc}"
    if str(manifest.get("model_version") or "") != "4.0":
        return None, f"步骤执行清单模型版本为 {manifest.get('model_version') or '空'}；备料只办模型 4.0 现行清单"
    if not str(manifest.get("confirmed_by") or "").strip():
        return None, "步骤执行清单未签：先由确认人重签清单"
    mg = manifest.get("guide") or {}
    gp = str(mg.get("path") or "")
    if not gp or _fp(gp) != str(mg.get("fp") or ""):
        return None, "主指南指纹与步骤执行清单不符；先重签清单"
    for inp in manifest.get("inputs") or []:
        ip = str((inp or {}).get("path") or "")
        if ip and _fp(ip) != str((inp or {}).get("fp") or ""):
            return None, f"清单输入指纹不符：{ip}；先重出清单"
    tb = manifest.get("type_binding")
    if not isinstance(tb, dict):
        return None, "步骤执行清单缺类型绑定登记；先重出清单"
    bp_now = sha8(bp)
    bp_rec = str(tb.get("binding_path") or "")
    if bp_rec and _fp(bp_rec) and bp_rec == _rel(bp) and str(tb.get("binding_fp") or "") != bp_now:
        return None, "类型绑定指纹与清单不符；先重出绑定与清单"
    if str(tb.get("binding_fp") or "") not in ("", bp_now):
        return None, "类型绑定指纹与清单不符；先重出绑定与清单"
    mp = str(tb.get("manual_path") or "")
    if not mp or _fp(mp) != str(tb.get("manual_fp") or ""):
        return None, "类型手册指纹与清单不符；先重出绑定与清单"
    bs = tb.get("binding_source_path") or ""
    if bs and _fp(bs) != str(tb.get("binding_source_fp") or ""):
        return None, "类型概要设计指纹与清单不符；先重出绑定与清单"
    eff = manifest.get("effective_profile") or {}
    ep = str(eff.get("path") or "")
    if not ep or _fp(ep) != str(eff.get("fp") or ""):
        return None, "有效档型快照指纹与清单不符；先重出清单"
    return manifest, ""


def _reading_rows(manifest: dict, bdata: dict) -> list[tuple]:
    steps = [s for s in (manifest.get("steps") or []) if s.get("id") not in ("Start", "End")]
    items: list[dict] = []
    if steps:
        items.extend(steps[0].get("required_reading") or [])
    items.extend(bdata.get("required_reading") or [])
    seen = set()
    out = []
    for r in items:
        if not isinstance(r, dict):
            continue
        path = str(r.get("path") or "").strip()
        if not path:
            continue
        key = (path, r.get("start"), r.get("end"), str(r.get("purpose") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append((str(r.get("kind") or "规则"), path,
                    r.get("start"), r.get("end"), str(r.get("purpose") or "")))
    return out


def _print_reading(rows: list[tuple]) -> None:
    print(f"开工读件单（{len(rows)} 条）：")
    for i, (kind, path, start, end, purpose) in enumerate(rows, 1):
        seg = f":{start}-{end}" if start and end else ""
        print(f"  {i}. [{kind}] {path}{seg} — {purpose}")


def _pending_fields(text: str) -> list[str]:
    out: list[str] = []
    seen = set()
    for t in parse_tables(text):
        for _, cells in t["rows"]:
            if not any(any(w in str(c) for w in PLACEHOLDER_WORDS) for c in cells):
                continue
            key = _cell(cells[0]) if cells else ""
            vals = [f"{_cell(h)}={_cell(c)}" for h, c in zip(t.get("header") or [], cells)
                    if any(w in str(c) for w in PLACEHOLDER_WORDS)]
            line = f"{key}：{'；'.join(vals)}"
            if line not in seen:
                seen.add(line)
                out.append(line)
    return out


def _source_rows(manifest: dict, bdata: dict, manifest_path: Path) -> list[list]:
    today = datetime.now().strftime("%Y-%m-%d")
    rels: list[str] = []

    def add(r):
        s = str(r or "").strip().strip("`")
        if not s or ("/" + Path(tool_rel("excerpts.dir")).name + "/") in s or s in rels:
            return
        rels.append(s)

    add((manifest.get("guide") or {}).get("path"))
    for inp in manifest.get("inputs") or []:
        add((inp or {}).get("path"))
    tb = manifest.get("type_binding") or {}
    add(tb.get("binding_path"))
    add(tb.get("manual_path"))
    add(tb.get("binding_source_path"))
    add((manifest.get("effective_profile") or {}).get("path"))
    add(_rel(manifest_path))
    slots = bdata.get("slots") or {}
    for key in ("template_refs", "example_refs"):
        for r in slots.get(key) or []:
            if isinstance(r, dict):
                add(r.get("path"))
    for r in bdata.get("required_reading") or []:
        if isinstance(r, dict):
            add(r.get("path"))
    steps = [s for s in (manifest.get("steps") or []) if s.get("id") not in ("Start", "End")]
    if steps:
        for r in steps[0].get("required_reading") or []:
            if isinstance(r, dict):
                add(r.get("path"))
    out = []
    for rel in rels:
        fp = _fp(rel)
        if fp:
            out.append([_rel(rel), "现行", fp, today])
    return out


def _render(manifest: dict, bdata: dict, bp: Path, manifest_path: Path, *, doc: str,
            level: str, prompt: str, today: str) -> str:
    if not TEMPLATE_FILE.is_file():
        raise FileNotFoundError("入口文件模板不在：" + str(TEMPLATE_FILE))
    doc_rel = _rel(Path(doc) if Path(doc).is_absolute() else ROOT / doc)
    route = bdata.get("route") or {}
    binding_id = str(bdata.get("binding_id") or bp.stem)
    type_name = str(route.get("type_name") or route.get("row") or binding_id)
    slots = bdata.get("slots") or {}
    params = slots.get("params") or []
    stages = slots.get("stage_outputs") or []
    steps = [s for s in (manifest.get("steps") or []) if s.get("id") not in ("Start", "End")]

    conv = _rows([[doc_rel, "编制类", "1", "待填"]])
    confirm = _rows([["开工确认原话", prompt or "待填：开工确认原话"],
                     ["用户答复", "待填"],
                     ["确认时点", today]])
    pending = _rows([["挂账", "待填"]])
    a1 = _rows([
        ["所写文档", f"{doc_rel}，{type_name}；范围待填"],
        ["七样参数", "见下表 七样参数"],
        ["阶段产出表", "见下表 阶段产出表"],
        ["依据登记", "见下表 依据登记"],
        ["绑定登记", "见下表 绑定登记"],
        ["等级登记", "见下表 等级登记"],
        ["风险登记", "见下表 风险登记"],
        ["停点清单", "见下表 停点清单"],
        ["预算与范围", f"可用时间：待填；可验证步数：待填；质量上限：{level}"],
        ["步骤清单冻结回执", "见下表 步骤清单冻结回执"],
        ["状态", "当前关口：未开工；当前停点：无；下一件：开工"],
        ["三问", f"当前做的是哪一件：{doc_rel} 开工准备；下一件从哪儿接：第 1 步 目的确立；"
                 "本关口审查回执闭合了没有：未开工"],
    ])
    if params:
        prows = []
        for p in params:
            name = str((p or {}).get("name") or "")
            val = str((p or {}).get("value") or "")
            if name == "所写文档":
                val = f"{val}；文档路径：{doc_rel}"
            prows.append([name, val])
        param_rows = _rows(prows)
    else:
        param_rows = _rows([[k, "待填"] for k in SEVEN_PARAMS])
    if stages:
        stage_rows = _rows([[s.get("stage"), s.get("deliverable"), s.get("location"),
                             s.get("criterion"), s.get("evidence")] for s in stages])
    else:
        stage_rows = _rows([[f"{s.get('id')} {s.get('name', '')}",
                             "；".join(s.get("outputs") or []) or "待填",
                             f"工作件 {s.get('id')}/",
                             str((s.get("criteria") or {}).get("clause") or ""),
                             "研读记录、生成说明"] for s in steps] or [["待填", "待填", "待填", "待填", "待填"]])
    source_rows = _rows(_source_rows(manifest, bdata, manifest_path) or [["待填", "现行", "待填", today]])
    tb = manifest.get("type_binding") or {}
    bs = bdata.get("binding_source") or {}
    binding_rows = _rows([
        ["绑定 id", binding_id],
        ["路由来源与行号", f"{route.get('source') or ''}·{route.get('row') or ''}"],
        ["类型名", type_name],
        ["变体键", route.get("variant") or "无"],
        ["所配规定", tb.get("manual_path") or (bdata.get("manual") or {}).get("path") or "待填"],
        ["step_list_dir", bdata.get("step_list_dir") or "待填"],
        ["绑定指纹", sha8(bp)],
        ["类型概要设计", f"{tb.get('binding_source_path') or bs.get('path') or ''}"
                     f"（{tb.get('binding_source_fp') or bs.get('fp') or ''}）"],
    ])
    grade_rows = _rows([["质量等级", level], ["依据", "待填"], ["确认人", "待填"]])
    risk_rows = _rows([["风险级", "待填"], ["依据", "待填"], ["确认人", "待填"]])
    pts = stop_points(manifest, level)
    stop_set = grade_stop_set(manifest, level)
    if pts:
        srows = []
        for s in pts:
            sid = str(s.get("step_id") or "")
            name = str(s.get("name") or "")
            typ = str(s.get("type") or "中间停点")
            st_id = str(s.get("id") or f"S-{sid}")
            srows.append([f"第 {sid} 步 {name}（{st_id}）", typ, "停", "、".join(stop_set),
                          "产出齐、审查闭合", s.get("confirm_role") or "确认人",
                          "本步产出、证据与停点议单", "待填", "入口文件、工作件、停点议单、停点台账、交付单",
                          s.get("auth") or ("验收" if typ == "最终验收" else "关口"), "待签", "待填"])
        stop_rows = _rows(srows)
    else:
        stop_rows = _rows([["开工确认", "开工确认", "不停", "、".join(stop_set), "开工确认",
                            "确认人", "入口文件与读件单", "无待议", "入口文件", "无", "待签", "待填"]])
    confirmed_at = str(manifest.get("confirmed_at") or "")
    confirm_date = confirmed_at[:10] if len(confirmed_at) >= 10 else "待填"
    freeze_rows = _rows([
        ["清单", _rel(manifest_path)],
        ["清单指纹", sha8(manifest_path)],
        ["主指南指纹", str((manifest.get("guide") or {}).get("fp") or "")],
        ["绑定指纹", str(tb.get("binding_fp") or sha8(bp))],
        ["有效档型指纹", str((manifest.get("effective_profile") or {}).get("fp") or "")],
        ["确认人", str(manifest.get("confirmed_by") or "")],
        ["确认日期", confirm_date],
    ])
    tpl = read_text(TEMPLATE_FILE)
    repl = {
        "{{title}}": Path(doc).stem,
        "{{conversion_table}}": conv,
        "{{confirm_table}}": confirm,
        "{{pending_table}}": pending,
        "{{a1_rows}}": a1,
        "{{param_rows}}": param_rows,
        "{{stage_rows}}": stage_rows,
        "{{source_rows}}": source_rows,
        "{{binding_rows}}": binding_rows,
        "{{grade_rows}}": grade_rows,
        "{{risk_rows}}": risk_rows,
        "{{stop_rows}}": stop_rows,
        "{{freeze_rows}}": freeze_rows,
    }
    for k, v in repl.items():
        tpl = tpl.replace(k, v)
    return tpl


def _missing_after_write(root: Path, text: str) -> list[str]:
    if root.is_dir():
        return check_seven(root)
    with tempfile.TemporaryDirectory(prefix="prep-") as td:
        (Path(td) / "入口文件.md").write_text(text, encoding="utf-8")
        return check_seven(Path(td))


def _main_备料() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-批次管理.py 备料")
    ap.add_argument("--kind", default="编制", choices=["编制", "修订", "维护"])
    ap.add_argument("--type", dest="typ", default="其他", help="类型绑定 id、类型名或路由行")
    ap.add_argument("--level", default="良好", help="质量等级：优加、优秀、良好、合格、一般")
    ap.add_argument("--doc", required=True, help="所写文档路径，相对仓库根或绝对路径")
    ap.add_argument("--task-root", default="", help="任务根；缺省按文档名与当日日期取")
    ap.add_argument("--batch", default="", help="批次名；缺省同任务根名")
    ap.add_argument("--prompt", default="", help="开工确认原话；缺省读待拟案记录")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不建目录、不写文件")
    args = ap.parse_args()

    if args.kind != "编制":
        print("备料只办新编制；修订与维护按原命令办理")
        return 2
    level = str(args.level or "").strip()
    if level not in ("优加", "优秀", "良好", "合格", "一般"):
        print("质量等级不合法：" + level + "；可用：优加、优秀、良好、合格、一般")
        return 2
    doc = str(args.doc or "").strip()
    if not doc:
        print("缺 --doc：请写明所写文档路径")
        return 2
    try:
        choice = resolve_binding_choice(args.typ)
    except ValueError as exc:
        print(str(exc))
        return 2
    if not choice:
        print(f"找不到类型绑定：{args.typ or '空'}")
        return 2
    bdata, bp = choice
    binding_id = str(bdata.get("binding_id") or bp.stem)
    try:
        manifest_path = manifest_path_for_binding(bdata, TOOL_DIR)
    except ValueError as exc:
        print(str(exc))
        return 2
    manifest, why = _validate(manifest_path, bdata, bp)
    if manifest is None:
        print("备料未过：" + why)
        return 1

    doc_abs = Path(doc) if Path(doc).is_absolute() else ROOT / doc
    slug = Path(doc).stem
    day = datetime.now().strftime("%Y%m%d")
    if args.task_root:
        root = Path(args.task_root)
        root = (root if root.is_absolute() else ROOT / root).resolve()
    else:
        root = (ROOT / ".ai-agent" / "work" / f"{slug}-{day}").resolve()
    batch = str(args.batch or "").strip() or (root.name if args.task_root else f"{slug}-{day}")
    sid = session_id()
    conf = document_conflict(doc_abs, sid)
    if conf:
        print(f"文档已被会话 {conf.get('session_id') or '无主'}（批次 {conf.get('batch', '')}）占用：{doc_abs}；"
              "不建草稿、不抢占用，接手走 批次管理 开工 --takeover")
        return 1
    prompt = str(args.prompt or "").strip()
    if not prompt:
        pending = read_analysis_pending() or {}
        prompt = str(pending.get("prompt") or "")
    today = datetime.now().strftime("%Y-%m-%d")
    read_rows = _reading_rows(manifest, bdata)

    kind = _root_kind(root)
    if kind == "file":
        print(f"任务根不是目录：{root}")
        return 2
    if kind == "batch":
        print(f"任务根已有批次或在跑：{root}；备料不重复生成、不动台账；"
              "继续办走 批次管理 查看 / 发卡 / 重开 / 交接 / 收口")
        return 1
    if kind == "other":
        print(f"任务根非空且不是备料草稿：{root}；不覆盖；请改 --task-root 或清理后重试")
        return 1
    if kind == "entry":
        entry = find_entry_file(root)
        existing = read_text(entry)
        missing = check_seven(root)
        pend = _pending_fields(existing)
        _print_reading(read_rows)
        print(f"任务根已有入口文件，不覆盖，只读核对：{entry}")
        print("七件缺项：" + ("、".join(missing) if missing else "无"))
        if pend:
            print("待填清单：")
            for x in pend:
                print("  - " + x)
        else:
            print("待填清单：无")
        print("下一步：补齐待填项后运行 批次管理 拟案；本命令未改任何文件")
        return 0

    text = _render(manifest, bdata, bp, manifest_path, doc=doc, level=level,
                   prompt=prompt or "待填：开工确认原话", today=today)
    entry_path = root / "入口文件.md"
    if not args.dry_run:
        if kind == "absent":
            root.mkdir(parents=True, exist_ok=True)
        atomic_write_text(entry_path, text)
    missing = check_seven(root) if not args.dry_run else _missing_after_write(
        root / "__dry__", text)
    pend = _pending_fields(text)
    print(("dry-run：未写盘；拟生成 " if args.dry_run else "入口文件草稿已生成：")
          + str(entry_path))
    print(f"绑定 {binding_id}；等级 {level}；批次 {batch}")
    _print_reading(read_rows)
    print("七件缺项：" + ("、".join(missing) if missing else "无"))
    if pend:
        print("待填清单：")
        for x in pend:
            print("  - " + x)
    else:
        print("待填清单：无")
    cmd = (ROOT / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "01-工作脚本"
           / "01-命令入口" / "02-批次管理.py")
    print("下一步：补齐待填项后运行")
    print(f"  python {_rel(cmd)} 拟案 --type {binding_id} --level {level} --doc {doc} "
          f"--task-root {_rel(root)} --batch {batch}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    return dispatch_main("用法：02-批次管理.py 备料 [参数...]",
                         {"备料": _main_备料}, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
