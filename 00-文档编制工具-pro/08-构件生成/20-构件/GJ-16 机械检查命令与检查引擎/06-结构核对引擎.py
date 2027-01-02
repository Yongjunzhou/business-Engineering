#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结构核对引擎：形式核对、模板核对、表结构核对、覆盖核对、字段契约、跨步对账、节数核对、段数核对、框架题核对、通读清单、九项核对、依赖核对、引用底账完整、失效集全覆盖。

命令入口为 01-工作脚本/01-命令入口/06-结构核对.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import 检查报错共用 as _检查报错  # noqa: E402
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, Table, d3_check_main, dispatch_main, ensure_utf8, find_heading,
    find_process_doc, find_task_root, load_profile, parse_tables, read_jsonl,
    read_text, section_range, sha8, tables, tables_in,
)
from 核查共用 import (  # noqa: E402
    cell_exact as _cell_exact, cells_plain as cells, col_index as _col_index,
    table_blocks as _table_blocks, table_with as _table_with,
)

_RULES_FILE = path_of("checks.结构核对")
_RULES = json.loads(_RULES_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def ruler():
    """按需载入形式扫描引擎，取它的散文段函数与量尺口径。"""
    spec = importlib.util.spec_from_file_location(
        "ruler22", Path(__file__).with_name("07-形式扫描引擎.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HEX8 = re.compile(r"^[0-9a-f]{8}$")
RANGE = re.compile(r"(\d+)\s*[—\-~－]\s*(\d+)")


def table_blocks(lines: list[str]):
    yield from _table_blocks(lines)


def find_table(lines: list[str], header_contains: list[str]):
    for block in table_blocks(lines):
        if len(block) < 2:
            continue
        header = [c.strip() for c in block[0].strip().strip("|").split("|")]
        if all(h in header for h in header_contains):
            return header, block[2:]
    return None, []


def _main_形式核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    site = (root / args.site).resolve()
    try:
        prof = json.loads(read_text(root / args.profile))
    except Exception as exc:
        print(f"档型读不了：{exc}")
        return 2
    fails = 0
    oks = 0

    def ok(msg: str) -> None:
        nonlocal oks
        oks += 1
        print(f"[PASS] {msg}")

    def bad(msg: str) -> None:
        nonlocal fails
        fails += 1
        print(f"[FAIL] {msg}")

    # 0 档型完整度：缺组的档型不得静默放行
    for group, keys in (
        ("读据", ("read_file", "read_header")),
        ("产出", ("output_file",)),
        ("运行", ("run_file", "run_sections")),
        ("展示", ("display_file", "display_record")),
        ("台账", ("ledger_file",)),
    ):
        if not all(prof.get(k) for k in keys):
            bad(f"档型缺{group}组：{'／'.join(keys)}")

    # 1 件齐
    for rel in prof.get("required_files", []):
        if (site / rel).is_file():
            ok(f"件在：{rel}")
        else:
            bad(f"缺件：{rel}")

    # 2 读据
    rp = site / prof["read_file"] if prof.get("read_file") else None
    if rp and rp.is_file():
        lines = read_text(rp).splitlines()
        header, rows = find_table(lines, prof.get("read_header", ["文件路径", "原文引句"]))
        if header is None:
            bad("读据表头缺列")
        else:
            idx = {h: i for i, h in enumerate(header)}
            ledger = {}
            lp = site / prof.get("ledger_events", "取证事件.jsonl")
            if lp.is_file():
                for d in read_jsonl(lp):
                    if d.get("event") == "read" and d.get("read_id"):
                        ledger[d["read_id"]] = d
            seen = set()
            for n, row in enumerate(rows, 1):
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                get = lambda k: cells[idx[k]] if k in idx and idx[k] < len(cells) else ""
                path, line_spec, fp = get("文件路径"), get("读到行号"), get("指纹前八位")
                rid, quote = get("read_id"), get("原文引句")
                if not HEX8.match(fp or ""):
                    bad(f"读据第 {n} 行指纹不合八位：{fp!r}")
                    continue
                src = Path(path)
                if not src.is_absolute():
                    src = root / path
                if not src.is_file():
                    bad(f"读据第 {n} 行文件找不到：{path}")
                    continue
                actual = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
                if actual != fp:
                    bad(f"读据第 {n} 行指纹不符：记录 {fp} 实际 {actual}")
                m = RANGE.search(line_spec or "")
                if not m:
                    bad(f"读据第 {n} 行行号不可解析：{line_spec!r}")
                    continue
                a, b = int(m.group(1)), int(m.group(2))
                seg = "\n".join(src.read_text(encoding="utf-8").splitlines()[a - 1:b])
                if quote and quote not in seg and re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", seg):
                    bad(f"读据第 {n} 行引句不在 {a}-{b}")
                if rid not in ledger:
                    bad(f"读据第 {n} 行 read_id 不在台账：{rid}")
                elif rid in seen:
                    bad(f"读据第 {n} 行 read_id 重复：{rid}")
                seen.add(rid)
            ok(f"读据 {len(rows)} 行已核")

    # 3 产出计数
    op = site / prof["output_file"] if prof.get("output_file") else None
    if op and op.is_file():
        s = read_text(op)
        for prefix, want in prof.get("count_prefixes", {}).items():
            got = len(re.findall(rf"^\| {prefix}-\d+", s, re.M))
            if got == want:
                ok(f"产出 {prefix} 计数 {got}")
            else:
                bad(f"产出 {prefix} 计数 {got}，应为 {want}")
        sec = prof.get("self_check_section")
        want = prof.get("self_check_count")
        if sec and want:
            seg = s.split(sec)[-1]
            got = len(re.findall(r"^\| \d+ \|", seg, re.M))
            if got == want:
                ok(f"自检表 {got} 行")
            else:
                bad(f"自检表 {got} 行，应为 {want}")

    # 4 清单冻结
    mp = site / prof["manifest"] if prof.get("manifest") else None
    if mp and mp.is_file():
        try:
            m = json.loads(read_text(mp))
        except Exception as exc:
            m = {}
            bad(f"清单不是 JSON：{exc}")
        if m and (m.get("guide", {}).get("fp") == prof.get("manifest_fp") and len(m.get("steps", [])) == prof.get("manifest_steps")):
            ok(f"清单 {len(m.get('steps', []))} 步、指纹 {m.get('guide', {}).get('fp')}")
        elif m:
            bad("清单步数或指纹不符")
        first_read = None
        lp = site / prof.get("ledger_events", "取证事件.jsonl")
        if lp.is_file():
            for d in read_jsonl(lp):
                if d.get("event") == "read":
                    rid = d.get("read_id", "")
                    first_read = (f"{rid[0:4]}-{rid[4:6]}-{rid[6:8]} {rid[9:11]}:{rid[11:13]}:{rid[13:15]}"
                                  if len(rid) >= 15 and rid[8] == "T" else d.get("ts"))
                    break
        confirmed = m.get("confirmed_at", "").replace("T", " ")[:19]
        if first_read and confirmed < first_read:
            ok(f"清单冻结 {confirmed} 早于首条读事件 {first_read}")
        else:
            bad(f"清单冻结不早于首条读事件：{confirmed} / {first_read}")

    # 5 运行记录
    rp2 = site / prof["run_file"] if prof.get("run_file") else None
    if rp2 and rp2.is_file():
        s = read_text(rp2)
        for key in prof.get("run_sections", []):
            if key in s:
                ok(f"运行记录有 {key[3:]}")
            else:
                bad(f"运行记录缺 {key[3:]}")
        for col in prof.get("run_columns", []):
            if col in s:
                ok(f"运行台账有 {col}")
            else:
                bad(f"运行台账缺 {col}")

    # 6 展示记录与三处
    dp = site / prof["display_record"] if prof.get("display_record") else None
    if dp and dp.is_file():
        s = read_text(dp)
        places = sum(1 for k in prof.get("display_places", []) if k in s)
        if places == len(prof.get("display_places", [])):
            ok("展示记录落点齐")
        else:
            bad(f"展示记录只 {places} 处落点")
        disp = site / prof["display_file"]
        if disp.is_file():
            h = hashlib.sha256(disp.read_bytes()).hexdigest()[:8]
            if h in s:
                ok(f"展示记录含展示件指纹 {h}")
            else:
                bad(f"展示记录缺展示件指纹 {h}")

    # 7 审查台账
    tp = site / prof["ledger_file"] if prof.get("ledger_file") else None
    if tp and tp.is_file():
        s = read_text(tp)
        routes = sum(1 for k in prof.get("ledger_routes", []) if k in s)
        if routes == len(prof.get("ledger_routes", [])):
            ok("审查台账路数齐")
        else:
            bad(f"审查台账只 {routes} 路")

    # 8 展示顶层标题唯一
    disp = site / prof["display_file"] if prof.get("display_file") else None
    if disp and disp.is_file():
        heads = re.findall(r"^## (.+)$", read_text(disp), re.M)
        if len(heads) == len(set(heads)):
            ok(f"展示顶层标题唯一：{len(heads)} 条")
        else:
            bad("展示顶层标题有重号")

    # 9 表行计数（档型声明）
    for spec in prof.get("header_rows", []):
        fp = site / spec["file"]
        if not fp.is_file():
            bad(f"表行计数缺件：{spec['file']}")
            continue
        lines = read_text(fp).splitlines()
        header, rows = find_table(lines, spec["header"])
        if header is None:
            bad(f"表头缺列：{spec['file']}")
        elif len(rows) != spec["rows"]:
            bad(f"表行 {spec['file']} 实际 {len(rows)}，应为 {spec['rows']}")
        else:
            ok(f"表行 {spec['file']} {len(rows)} 行")

    print(f"\n合计：PASS {oks}，FAIL {fails}")
    return 0 if fails == 0 else 1





PROFILE_DIR = path_of("params.root")
SKIP_PREFIX = tuple(_RULES["结构核对"]["SKIP_PREFIX"])


def load_templates(profile: dict) -> list[dict]:
    name = profile.get("templates_file") or path_of("templates.registry").name
    p = next((x for x in sorted(PROFILE_DIR.rglob(f"*{name}")) if x.is_file()), None)
    if p is None:
        raise FileNotFoundError(f"模板登记不存在：{name}")
    return json.loads(p.read_text(encoding="utf-8"))


def find_file(step: Path, artifact: str, template: str = "") -> Path | None:
    if template.startswith("D-1-"):
        hits = sorted(step.glob(f"{template}-*.md"))
        if hits:
            return hits[0]
    cands = [p for p in step.glob("*.md")
             if not p.name.startswith(SKIP_PREFIX) and p.name != "路由卡.md"]
    exact = [p for p in cands if p.stem == artifact]
    if exact:
        return sorted(exact)[0]
    partial = [p for p in cands if artifact in p.stem]
    if partial:
        return sorted(partial, key=lambda p: len(p.stem))[0]
    return None


def header_seq(actual: list[str], expected: list[str]) -> tuple[bool, str]:
    if actual == expected:
        return True, ""
    n = len(expected)
    for i in range(len(actual) - n + 1):
        if actual[i:i + n] == expected:
            extra = len(actual) - n
            return True, f"多 {extra} 列" if extra else ""
    missing = [c for c in expected if c not in actual]
    if missing:
        return False, "缺列：" + "／".join(missing)
    return False, "列序不符"


def declaration_headers(registry: list[dict]) -> list[list[str]]:
    item = next((x for x in registry if x.get("template") == "D-0-1"), None)
    if not item:
        return []
    return [list(t.get("headers") or []) for t in item.get("tables", [])]


def has_declaration(tables: list[dict], headers: list[list[str]]) -> bool:
    if not headers:
        return True
    for t in tables:
        h = t.get("header") or []
        if h in headers:
            return True
    return False


def match_table(tables_: list[dict], expected, used: set[int] | None = None) -> dict:
    """按登记表头与登记行找表；返回匹配到的表、下标或错误。"""
    exp_headers = expected.get("headers", []) if isinstance(expected, dict) else expected
    exp_rows = expected.get("rows", []) if isinstance(expected, dict) else []
    optional = bool(expected.get("optional")) if isinstance(expected, dict) else False
    cands = []
    why = ""
    for i, tt in enumerate(tables_):
        if used is not None and i in used:
            continue
        ok, w = header_seq(tt["header"], exp_headers)
        if ok:
            cands.append((i, tt))
        elif not why:
            why = w
    if not cands:
        return {"skip": optional, "kind": "skip" if optional else "no_table",
                "error": "" if optional else (why or "未找到登记表头")}
    if exp_rows:
        for i, tt in cands:
            actual_rows = [str(c[0]).strip() for _, c in tt["rows"] if c]
            if all(r in actual_rows for r in exp_rows):
                return {"skip": False, "kind": "ok", "idx": i, "tt": tt, "error": ""}
        i, tt = cands[0]
        actual_rows = [str(c[0]).strip() for _, c in tt["rows"] if c]
        missing = [r for r in exp_rows if r not in actual_rows]
        return {"skip": False, "kind": "missing_rows", "error": "缺行：" + "／".join(missing)}
    i, tt = cands[0]
    return {"skip": False, "kind": "ok", "idx": i, "tt": tt, "error": ""}


def check_one(step: Path, item: dict, allow_missing: bool,
              mode: str = "strict",
              decl_headers: list[list[str]] | None = None) -> dict:
    artifact = item["artifact"]
    code = item["template"]

    def res(file: str, verdict: str, note: str) -> dict:
        return {"artifact": artifact, "template": code, "file": file,
                "verdict": verdict, "note": note}

    f = find_file(step, artifact, code)
    if not f:
        if allow_missing or code.startswith("D-4") or item.get("optional"):
            return res("", "SKIP", "缺件（条件件或允许缺件）")
        return res("", "FAIL", "缺件")
    raw = read_text(f)
    tables = parse_tables(raw)
    decl = item.get("declaration")
    if decl == "工具渲染":
        if not any(k in raw for k in ("D-0-1", "工具渲染", "转换单元声明")):
            return res(f.name, "FAIL", "缺工具渲染说明")
    elif decl == "D-0-1":
        if not has_declaration(tables, decl_headers or []):
            return res(f.name, "FAIL", "缺 D-0-1 转换单元声明节")
    notes: list[str] = []
    used: set[int] = set()
    sections = item.get("sections") or []
    if sections:
        headings = [ln.strip() for ln in raw.splitlines() if ln.lstrip().startswith("#")]
        for sec in sections:
            sname = str(sec.get("name") or "").strip()
            if sname and not any(sname in h for h in headings):
                return res(f.name, "FAIL", f"缺节：{sname}")
            for expected in sec.get("tables", []):
                m = match_table(tables, expected)
                if m["skip"]:
                    continue
                if m["kind"] == "no_table":
                    return res(f.name, "FAIL", f"节 {sname}：" + m["error"])
                if m["kind"] == "missing_rows":
                    return res(f.name, "FAIL", f"节 {sname} " + m["error"])
        return res(f.name, "PASS", "分节齐")
    for expected in item.get("tables", []):
        m = match_table(tables, expected, used)
        if m["skip"]:
            continue
        if m["kind"] == "no_table":
            return res(f.name, "FAIL", m["error"])
        if m["kind"] == "missing_rows":
            return res(f.name, "FAIL", m["error"])
        pick = (m["idx"], m["tt"])
        exp_headers = expected.get("headers", []) if isinstance(expected, dict) else expected
        used.add(pick[0])
        if len(pick[1]["header"]) > len(exp_headers):
            notes.append(f"多 {len(pick[1]['header']) - len(exp_headers)} 列")
    return res(f.name, "PASS", "；".join(sorted(set(notes))))


def resolve_mode(arg: str, step: Path) -> str:
    """现行只认严格模式。"""
    return "strict"


def _main_模板骨架() -> int:
    """按模板登记 把本阶段应交件的表头、节名与转换声明铺成骨架。"""
    import 模板骨架 as _ts
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--step", required=True)
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    profile = load_profile(args.profile)
    state = None
    manifest = None
    sp = Path(args.step_dir).parent / "批次状态.json"
    if sp.is_file():
        try:
            state = json.loads(read_text(sp))
            mp = state.get("manifest")
            if isinstance(mp, str) and Path(mp).is_file():
                manifest = json.loads(Path(mp).read_text(encoding="utf-8"))
        except Exception:
            state = None
    try:
        written = _ts.write_stage_skeletons(Path(args.step_dir), args.step, profile,
                                            force=args.force, state=state, manifest=manifest)
    except Exception as exc:
        print(f"模板骨架生成失败：{exc}")
        return 2
    for p in written:
        print(f"骨架已写：{p}")
    if not written:
        print("无可写骨架：件已存在，加 --force 覆盖，或先确认阶段号。")
    return 0


def _main_模板核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--only", default="")
    ap.add_argument("--step", default="")
    ap.add_argument("--allow-missing", action="store_true")
    ap.add_argument("--mode", choices=["strict"], default="strict")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    step = Path(args.step_dir)
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    mode = resolve_mode(args.mode, step)
    try:
        profile = load_profile(args.profile)
        registry = load_templates(profile)
    except Exception as exc:
        print(f"读取档型失败：{exc}")
        return 2

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    decl_headers = declaration_headers(registry)
    rows = []
    for item in registry:
        if item.get("declaration_only"):
            continue
        if only and item["template"] not in only:
            continue
        if args.step and item.get("step") != args.step:
            continue
        rows.append(check_one(step, item, args.allow_missing, mode,
                              decl_headers))

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print("表1：模板核对")
        print("")
        print("| 序号 | 件名 | 模板号 | 文件 | 判定 | 说明 |")
        print("|---|---|---|---|---|---|")
        for i, r in enumerate(rows, 1):
            print(f"| {i} | {r['artifact']} | {r['template']} | "
                  f"{r['file'] or '—'} | {r['verdict']} | {r['note'] or '—'} |")
        p = sum(1 for r in rows if r["verdict"] == "PASS")
        f = sum(1 for r in rows if r["verdict"] == "FAIL")
        s = sum(1 for r in rows if r["verdict"] == "SKIP")
        print("")
        print(f"合计：{len(rows)} 件，PASS {p}，FAIL {f}，SKIP {s}")

    fails = sum(1 for r in rows if r["verdict"] == "FAIL")
    if args.report:
        return 0
    return 1 if fails else 0





NUM_PREFIX = re.compile(r"^\s*(?:\d+[.、．)]|[-*+])\s*")


def cell(row: list[str], header: list[str], name: str) -> str:
    return _cell_exact(row, header, name)


def match_header(got: list[str], want: list[str], exact: bool) -> bool:
    if exact:
        return got == want
    return all(w in got for w in want)


def pick(tables_: list[Table], spec: dict) -> Table | None:
    want = spec.get("header", [])
    exact = spec.get("columns_exact", True)
    cands = [t for t in tables_ if match_header(t.header, want, exact)]
    k = spec.get("occurrence", 0)
    return cands[k] if len(cands) > k else None


def count_ok(n: int, rule: dict) -> bool:
    if not rule:
        return True
    if "eq" in rule and n != rule["eq"]:
        return False
    if "min" in rule and n < rule["min"]:
        return False
    if "max" in rule and n > rule["max"]:
        return False
    return True


def count_text(rule: dict, unit: str = "行") -> str:
    if "eq" in rule:
        return f"应为 {rule['eq']} {unit}"
    lo = rule.get("min", "—")
    hi = rule.get("max", "—")
    return f"应为 {lo} 至 {hi} {unit}"


def check_target(path: Path, spec: dict, name: str) -> tuple[int, int, list[str]]:
    ok = fail = 0
    log: list[str] = []

    def good(msg: str) -> None:
        nonlocal ok
        ok += 1
        log.append(f"[PASS] {name}／{msg}")

    def bad(msg: str) -> None:
        nonlocal fail
        fail += 1
        log.append(f"[FAIL] {name}／{msg}")

    if not path.is_file():
        bad(f"文件不存在：{path}")
        return ok, fail, log
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    last = -1
    for sec in spec.get("sections", []):
        text = sec if isinstance(sec, str) else sec.get("heading", "")
        i = find_heading(lines, text)
        if i is None:
            bad(f"缺章节「{text}」")
            continue
        good(f"章节「{text}」在第 {i + 1} 行")
        if isinstance(sec, dict) and sec.get("ordered") and i < last:
            bad(f"章节「{text}」次序倒置")
        last = i

    for ts in spec.get("tables", []):
        label = ts.get("name") or ts.get("header", ["表"])[0]
        scope = ts.get("scope", "")
        pool = tables_in(lines, scope) if scope else tables(lines)
        if scope and find_heading(lines, scope) is None:
            bad(f"{label}：缺作用域「{scope}」")
            continue
        t = pick(pool, ts)
        if t is None:
            bad(f"{label}：未找到表头为「{'｜'.join(ts.get('header', []))}」的表")
            continue
        good(f"{label}：表在第 {t.start} 行，{len(t.rows)} 行")
        rule = ts.get("rows", {})
        if not count_ok(len(t.rows), rule):
            bad(f"{label}：{len(t.rows)} 行，{count_text(rule)}")
        for col in ts.get("nonempty", []):
            if col not in t.header:
                bad(f"{label}：缺列「{col}」")
                continue
            for ln, row in t.rows:
                if not cell(row, t.header, col):
                    bad(f"{label}：「{col}」为空（第 {ln} 行）")
        for col, allowed in ts.get("enum", {}).items():
            if col not in t.header:
                bad(f"{label}：缺列「{col}」")
                continue
            for ln, row in t.rows:
                v = cell(row, t.header, col)
                if v and v not in allowed:
                    bad(f"{label}：「{col}」取值「{v}」不在枚举（第 {ln} 行）")
        for col in ts.get("unique", []):
            seen: dict[str, int] = {}
            for ln, row in t.rows:
                v = cell(row, t.header, col)
                if not v:
                    continue
                if v in seen:
                    bad(f"{label}：「{col}」重复「{v}」（第 {seen[v]}、{ln} 行）")
                else:
                    seen[v] = ln
        for col, want in ts.get("distinct", {}).items():
            got = len({cell(r, t.header, col) for _, r in t.rows if cell(r, t.header, col)})
            if got != want:
                bad(f"{label}：「{col}」有 {got} 种，应为 {want}")
            else:
                good(f"{label}：「{col}」{got} 种")

    for ls in spec.get("lists", []):
        label = ls.get("name", "列表")
        scope = ls.get("scope", "")
        rng = section_range(lines, scope) if scope else (0, len(lines))
        if rng is None:
            bad(f"{label}：缺作用域「{scope}」")
            continue
        a, b = rng
        pat = re.compile(ls.get("regex", r"^\s*\d+[.、．)]"))
        hits = [(n, lines[n - 1]) for n in range(a + 1, b + 1) if pat.match(lines[n - 1])]
        n = len(hits)
        if count_ok(n, ls):
            good(f"{label}：{n} 条")
        else:
            bad(f"{label}：{n} 条，{count_text(ls, '条')}")
        for bad_prefix in ls.get("forbid_prefix", []):
            for ln, line in hits:
                body = NUM_PREFIX.sub("", line).strip()
                if body.startswith(bad_prefix):
                    bad(f"{label}：以「{bad_prefix}」起头（第 {ln} 行）")

    return ok, fail, log


def _main_表结构核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print(f"规格不存在：{spec_path}")
        return 2
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"规格不是合法 JSON：{exc}")
        return 2
    base = Path(args.base)

    total_ok = total_fail = 0
    logs: list[str] = []
    for target in spec.get("targets", []):
        path = base / target["file"]
        ok, fail, log = check_target(path, target, target["file"])
        total_ok += ok
        total_fail += fail
        logs.extend(log)

    print(f"== 表结构核对 {spec.get('name', spec_path.stem)} ==")
    for line in logs:
        print(line)
    print(f"\n合计：PASS {total_ok}，FAIL {total_fail}")
    if args.json:
        print(json.dumps({"pass": total_ok, "fail": total_fail}, ensure_ascii=False))
    return 0 if total_fail == 0 else 1





SEP = re.compile(r"^\|?[\s:|-]+\|?$")


def table_rows(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    n = 0
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            if len(block) >= 2 and SEP.match(block[1].strip()):
                n += len(block) - 2
            i = j
        else:
            i += 1
    return n


def table_rows_with(path: Path, *cols) -> int:
    """只数表头含指定列的那张表；没有就回 0。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    n = 0
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            if len(block) >= 2 and SEP.match(block[1].strip()):
                header = [c.strip() for c in block[0].strip().strip("|").split("|")]
                if all(c in header for c in cols):
                    n += len(block) - 2
            i = j
        else:
            i += 1
    return n


def scan_hits(paths: list[Path]) -> int:
    total = 0
    for p in paths:
        t = p.read_text(encoding="utf-8")
        m = re.search(r"合计命中\s*(\d+)\s*处", t)
        if m:
            total += int(m.group(1))
            continue
        total += sum(1 for line in t.splitlines() if "<== " in line)
    return total


_PLACEHOLDER_DISP = ("", "—", "-", "/", "待", "待填", "待定", "TBD", "TODO", "无")


def _disp_done(row: dict) -> bool:
    disp = str(row.get("处置办法") or "").strip()
    if not disp or disp in _PLACEHOLDER_DISP or any(k in disp for k in ("待填", "待定", "TODO", "TBD")):
        return False
    if any(k in disp for k in ("留", "保留", "不改", "原句")):
        return bool(str(row.get("判留理由") or "").strip()
                    or str(row.get("词素判定") or "").strip())
    return bool(str(row.get("改后文字") or "").strip()
                or str(row.get("词素判定") or "").strip()
                or str(row.get("判留理由") or "").strip())


def _ctx_match(ctx: str, rowtext: str) -> bool:
    a = re.sub(r"\s+", "", str(ctx or ""))
    b = re.sub(r"\s+", "", str(rowtext or ""))
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    chunks = [a[i:i + 4] for i in range(0, max(0, len(a) - 3))]
    return any(c and c in b for c in chunks)


def single_char_disposition(doc: Path, table: Path) -> tuple[int, list, int, int]:
    """核单字词性候选处置覆盖率：只核候选有处置，不核候选是否穷尽。"""
    mod = ruler()
    hits = mod.scan_单字词性(doc)
    if hits is None:
        raise RuntimeError("单字词性需要 jieba：先运行 python3 -m pip install -r 00-文档编制工具/05-实现方案/requirements.txt")
    rows: list[dict] = []
    for t in parse_tables(read_text(table)):
        hdr = [str(h).strip() for h in t["header"]]
        if any("候选字词" in h for h in hdr) and any("处置办法" in h for h in hdr):
            for _, cells in t["rows"]:
                if not any(str(c).strip() for c in cells):
                    continue
                rows.append({h: (str(cells[i]).strip() if i < len(cells) else "")
                             for i, h in enumerate(hdr)})
            break
    if not rows:
        return len(hits), [], 0, len(hits)
    usable = [r for r in rows if _disp_done(r)]
    used = [False] * len(usable)
    handled = 0
    missing = []
    for line, word, flag, ctx in hits:
        best, best_score = -1, -1
        for i, r in enumerate(usable):
            if used[i]:
                continue
            cand = str(r.get("候选字词") or "")
            if word not in cand:
                continue
            score = 0
            if _ctx_match(ctx, str(r.get("原句文字") or "")):
                score += 5
            if cand.strip() == word or cand.strip().replace("指代：", "") == word:
                score += 2
            if score > best_score:
                best, best_score = i, score
        if best >= 0:
            used[best] = True
            handled += 1
        else:
            missing.append((line, word, flag, ctx))
    return len(hits), missing, handled, len(hits) - handled


def read_rows(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            header = [c.strip() for c in block[0].strip().strip("|").split("|")]
            if all(h in header for h in ("步号", "输入", "产出")):
                rows = []
                for line in block[2:]:
                    cs = [c.strip() for c in line.strip().strip("|").split("|")]
                    if len(cs) < len(header):
                        cs += [""] * (len(header) - len(cs))
                    rows.append(dict(zip(header, cs)))
                return rows
            i = j
        else:
            i += 1
    return []


def items(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[；;]", s) if x.strip()]


def refs(s: str) -> list[str]:
    return re.findall(r"\d+\.\d+", s)


def hit(name: str, pool: list[str]) -> bool:
    n = name.strip()
    if not n:
        return False
    return any(n in p or p in n for p in pool)


def sign_check(table: Path, report: bool) -> int:
    rows = read_rows(table)
    if not rows:
        print("签收：没有步号、输入、产出三栏的表")
        return 2
    outs = [(r.get("步号", ""), items(r.get("产出", ""))) for r in rows]
    ins = [(r.get("步号", ""), items(r.get("输入", ""))) for r in rows]
    ids = [sid for sid, _ in outs]
    orphans, undefined = [], []
    for idx, (sid, os_) in enumerate(outs):
        later = [x for j in range(idx + 1, len(ins)) for x in ins[j][1]]
        for o in os_:
            if any(sid in refs(x) for x in later) or hit(o, later):
                continue
            orphans.append((sid, o))
    for idx, (sid, is_) in enumerate(ins):
        if idx == 0:
            continue
        earlier_ids = set(ids[:idx])
        earlier = [x for j in range(idx) for x in outs[j][1]]
        for x in is_:
            if any(r in earlier_ids for r in refs(x)):
                continue
            if hit(x, earlier):
                continue
            undefined.append((sid, x))
    print(f"签收：孤儿产出 {len(orphans)}，无来历输入 {len(undefined)}")
    for sid, x in orphans[:20]:
        print(f"- 孤儿产出：{sid} {x}")
    for sid, x in undefined[:20]:
        print(f"- 无来历输入：{sid} {x}")
    if report:
        return 0
    return 1 if orphans or undefined else 0


def row_check(table: Path, source: Path, report: bool) -> int:
    if not source.is_file():
        print(f"被改表不存在：{source}")
        return 2
    n = table_rows(table)
    m = table_rows(source)
    print(f"表行：处理表 {n} 行，被改表 {m} 行")
    ok = n == m
    print("结论：相等" if ok else "结论：不等")
    if report:
        return 0
    return 0 if ok else 1


def _iter_md_tables(lines: list[str]):
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            if j - i >= 2 and SEP.match(lines[i + 1].strip()):
                hdr = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows = [[c.strip() for c in lines[k].strip().strip("|").split("|")]
                        for k in range(i + 2, j)]
                yield hdr, rows
            i = j
        else:
            i += 1


def _specific_rows(table: Path, mode: str) -> int | None:
    """按表头找对应清单表数行；跳过稿指纹行。找不到对应表回 None。"""
    try:
        lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return None
    for hdr, rows in _iter_md_tables(lines):
        if mode == "逐段":
            ok = "段落位置" in hdr and "改动情况" in hdr
        elif mode == "判留":
            ok = "量具命中" in hdr and "命中位置" in hdr
        else:
            ok = "核对对象" in hdr and "原文摘句" in hdr
        if not ok:
            continue
        n = 0
        for cs in rows:
            if not any(cs):
                continue
            d = {h: (cs[i] if i < len(cs) else "") for i, h in enumerate(hdr)}
            if str(d.get("项目编号") or "").strip().endswith("-00"):
                continue
            if any(str(d.get(k) or "").strip() == "稿指纹" for k in ("核对对象", "段落位置", "量具命中")):
                continue
            if mode == "数字名" and not str(d.get("核对对象") or "").strip().startswith("数字名"):
                continue
            n += 1
        return n
    return None


def _main_覆盖核对() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("逐段", "判留", "数字名", "签收", "表行", "单字", "料单", "读数"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--expect", type=int, default=0)
    ap.add_argument("--scan", action="append", default=[])
    ap.add_argument("--file", default="")
    ap.add_argument("--doc", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    table = Path(args.table)
    if not table.is_file():
        print(f"表不存在：{table}")
        return 2
    if mode == "料单":
        import 检测补位
        probs = 检测补位.material_recheck_problems(table)
        if not probs:
            print(f"[PASS] 料单逐行回查齐：{table.name}")
        for x in probs:
            print(f"[FAIL] {x}")
        return 0 if (args.report or not probs) else 1
    if mode == "读数":
        if not args.doc:
            print("覆盖核对 读数要 --doc <正文定稿>")
            return 2
        doc = Path(args.doc)
        if not doc.is_file():
            print(f"正文不存在：{doc}")
            return 2
        import 检测补位
        probs = 检测补位.reading_backfill_problems(doc, table)
        if not probs:
            print(f"[PASS] 读数回填与复算一致：{doc.name}")
        for x in probs:
            print(f"[FAIL] {x}")
        return 0 if (args.report or not probs) else 1
    if mode == "单字":
        if not args.doc:
            print("覆盖核对 单字要 --doc <正文文件>")
            return 2
        doc = Path(args.doc)
        if not doc.is_file():
            print(f"正文不存在：{doc}")
            return 2
        try:
            total, missing, handled, undisp = single_char_disposition(doc, table)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        pct = (handled / total * 100.0) if total else 100.0
        print(f"单字候选 {total} 处；已处置 {handled} 处；未处置 {undisp} 处；覆盖率 {pct:.1f}%")
        fp_ok = True
        ttext = table.read_text(encoding="utf-8", errors="replace")
        fm = re.search(r"稿指纹[：:]\s*`?([0-9a-f]{8})`?", ttext)
        cur_fp = hashlib.sha256(doc.read_bytes()).hexdigest()[:8]
        if fm and fm.group(1) != cur_fp:
            print(f"FAIL  {table.name}：稿指纹 {fm.group(1)} 对现行 {cur_fp}，表已过期，须重生成")
            fp_ok = False
        elif not fm and args.file:
            print(f"FAIL  {table.name}：表缺稿指纹行")
            fp_ok = False
        for line, word, flag, ctx in missing[:30]:
            print(f"未处置：L{line} {word} [{flag}] {ctx[:36]}")
        if len(missing) > 30:
            print(f"未处置另 {len(missing) - 30} 处未列")
        if args.report:
            return 0
        return 0 if (not missing and fp_ok) else 1
    if mode == "表行":
        if not args.source:
            print("表行要 --source")
            return 2
        return row_check(table, Path(args.source), args.report)
    if mode == "签收":
        return sign_check(table, args.report)
    rows = table_rows(table)
    if mode == "数字名":
        rows = _specific_rows(table, mode)
        if rows is None:
            rows = table_rows_with(table, "行号", "候选")
        if not rows:
            rows = table_rows(table)
    elif mode == "逐段":
        rows = _specific_rows(table, mode)
        if rows is None:
            rows = table_rows(table)
    elif mode == "判留":
        rows = _specific_rows(table, mode)
        if rows is None:
            rows = table_rows(table)

    if mode in ("逐段", "数字名"):
        label = "散文段" if mode == "逐段" else "候选"
        if args.expect:
            want = args.expect
        elif mode == "逐段" and args.doc and Path(args.doc).is_file():
            want = len(ruler().prose_paragraphs(read_text(Path(args.doc))))
        else:
            print(f"{mode}要 --expect <应有多少行>" + ("或 --doc <正文>" if mode == "逐段" else ""))
            return 2
    else:
        label = "命中"
        if args.scan:
            want = scan_hits([Path(p) for p in args.scan])
        elif args.doc and Path(args.doc).is_file():
            import 表格回填 as _tb
            want = _tb.count_量具命中(Path(args.doc))
        else:
            print("判留要 --scan <量具输出> 或 --doc <正文>")
            return 2

    fp_ok = True
    if args.file:
        src = Path(args.file)
        if not src.is_file():
            print(f"稿件不存在：{src}")
            return 2
        fp = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
        m = re.search(r"稿指纹[：:]\s*`?([0-9a-f]{8})`?", table.read_text(encoding="utf-8"))
        if not m:
            print(f"FAIL  {table.name}：表缺稿指纹行")
            fp_ok = False
        elif m.group(1) != fp:
            print(f"FAIL  {table.name}：稿指纹 {m.group(1)} 对现行 {fp}，表已过期，须重生成")
            fp_ok = False

    ok = rows == want and fp_ok
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {rows}，{label} {want}")
    if rows != want:
        print(f"差 {rows - want:+d}；逐段表须一段一行，判留表须一命中一行")
    if args.report:
        return 0
    return 0 if ok else 1





HEADER = tuple(_RULES["结构核对"]["FIELD_CONTRACT_HEADER"])
ROLES = set(_RULES["结构核对"]["FIELD_CONTRACT_ROLES"])
REQ_OK = tuple(_RULES["结构核对"]["REQ_OK"])
TABLES = tuple(_RULES["结构核对"]["CONTRACT_TABLES"])


def block(lines: list[str], idx: int) -> list[str]:
    j = idx + 1
    while j < len(lines) and not lines[j].startswith("#"):
        j += 1
    return lines[idx:j]


def contract(bl: list[str]) -> list[str]:
    for i, line in enumerate(bl):
        if "字段契约" in line:
            rows = []
            for x in bl[i + 1:]:
                if x.startswith("|"):
                    rows.append(x)
                elif rows:
                    break
            return rows
    return []


def audit(rows: list[str]) -> list[str]:
    errors = []
    if not rows:
        return ["字段契约表缺失"]
    header = cells(rows[0])
    if tuple(header[:5]) != HEADER:
        errors.append("表头不是五栏：" + "｜".join(header))
        return errors
    for row in rows[1:]:
        cs = cells(row)
        if len(cs) < 5 or not cs[0] or set(cs[0]) <= set("-: "):
            continue
        if not (cs[1].startswith("必填") or cs[1].startswith("条件必填") or cs[1] == "选填"):
            errors.append("必填值不合法：" + row)
        if cs[2] not in ROLES:
            errors.append("填写角色不合法：" + row)
        if not cs[3]:
            errors.append("判据条款空：" + row)
        if not cs[4]:
            errors.append("缺项后果空：" + row)
    return errors


def _main_字段契约() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("md_file")
    args = ap.parse_args()
    path = Path(args.md_file)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = []
    templates = 0
    passed = 0
    skipped = 0
    for i, line in enumerate(lines):
        m = re.search(r"模板编号 (D-[0-9-]+)", line)
        if not m:
            continue
        templates += 1
        bl = block(lines, i)
        text = "\n".join(bl)
        if ("指针" in text or "空白表见" in text) and "字段契约" not in text:
            skipped += 1
            continue
        errs = audit(contract(bl))
        if errs:
            errors.append((m.group(1), errs))
        else:
            passed += 1
    tables = 0
    for title in TABLES:
        idx = next((i for i, l in enumerate(lines) if l.startswith(title)), None)
        if idx is None:
            errors.append((title, ["表不存在"]))
            continue
        tables += 1
        errs = audit(contract(block(lines, idx)))
        if errs:
            errors.append((title, errs))
    print(f"模板 {templates}，通过 {passed}，单指针跳过 {skipped}；过程表 {tables}。")
    if errors:
        print(f"失败 {len(errors)} 处：")
        for name, errs in errors[:20]:
            print(f"- {name}：" + "；".join(errs[:3]))
        return 1
    print("字段契约核对全过。")
    return 0






def table_with(tables, *cols):
    return _table_with(tables, *cols)


def get_跨步(cells, header, name):
    return _cell_exact(cells, header, name)


def cjk(text: str) -> int:
    return len(re.findall(r"[一-鿿]", text))


def first_int(text: str) -> int | None:
    m = re.search(r"\d+", text.replace(",", "").replace("，", ""))
    return int(m.group(0)) if m else None


def prose_count(body: Path) -> int:
    return len(ruler().prose_lines(read_text(body)))


def check6(root: Path, d8: Path) -> int:
    d6 = find_process_doc(root / "6.6", "D-1-3", "6.6")
    d68 = find_process_doc(root / "6.8", "D-1-3", "6.8")
    body = root / "4.4" / "正文.md"
    for p in (d6, d68, d8, body):
        if not p.is_file():
            print(f"缺件：{p}")
            return 2

    actual = {"fp": sha8(body), "lines": len(read_text(body).splitlines()),
              "cjk": cjk(read_text(body))}
    text8 = read_text(d8)
    fails: list[str] = []
    for key, val in (("指纹", actual["fp"]), ("行数", str(actual["lines"])),
                     ("汉字", str(actual["cjk"]))):
        if val not in text8:
            fails.append(f"6.9 缺{key} {val}")

    t6 = parse_tables(read_text(d6))
    t68 = parse_tables(read_text(d68))
    t8 = parse_tables(text8)

    proc = table_with(t6, "段号", "处理")
    n_para = prose_count(body)
    if proc is None:
        fails.append("6.6 缺逐段处理表")
        n_change = 0
    else:
        n_rows6 = len(proc["rows"])
        if n_rows6 > n_para:
            fails.append(f"6.6 处理表 {n_rows6} 行，多于正文 {n_para} 段")
        n_change = sum(1 for _, cells in proc["rows"]
                       if get_跨步(cells, proc["header"], "处理") not in ("", "原地不动"))

    judge = table_with(t68, "序号", "建议", "判定")
    if judge is None:
        fails.append("6.8 缺判定表")
        n_adopt = 0
    else:
        has_change = "改动" in judge["header"]
        n_adopt = sum(1 for _, cells in judge["rows"]
                      if get_跨步(cells, judge["header"], "判定") == "成立"
                      and (not has_change or get_跨步(cells, judge["header"], "改动") == "正文"))

    keep = table_with(t8, "行号", "判留") or table_with(t8, "序号", "判留")
    n_keep = len(keep["rows"]) if keep else 0

    summary = table_with(t8, "读数", "改前", "改后")
    if summary is None:
        fails.append("6.9 缺双栏读数表")
    else:
        def after(name: str):
            for _, cells in summary["rows"]:
                if name in get_跨步(cells, summary["header"], "读数"):
                    return first_int(get_跨步(cells, summary["header"], "改后"))
            return None

        want = {"散文段": n_para, "改动处": n_change + n_adopt,
                "采纳建议": n_adopt, "判留": n_keep}
        for name, value in want.items():
            got = after(name)
            if got is None:
                fails.append(f"6.9 双栏读数缺「{name}」")
            elif got != value:
                fails.append(f"6.9 {name} 写 {got}，对账应为 {value}")

    print(f"正文 {actual['fp']}，{actual['lines']} 行，{actual['cjk']} 汉字；"
          f"段 {n_para}、6.6 改动 {n_change}、6.8 成立 {n_adopt}、判留 {n_keep}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if fails == [] else 1


def _main_跨步对账() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    root = Path(args.task_root)
    if re.search(r"[-/]6\.\d+\.md$", str(args.d3)):
        code = check6(root, Path(args.d3))
        return 0 if args.report else code
    d5 = find_process_doc(root / "5.6", "D-1-3", "5.6")
    d7 = find_process_doc(root / "5.7", "D-1-3", "5.7")
    d8 = Path(args.d3)
    body = root / "4.4" / "正文.md"
    for p in (d5, d7, d8, body):
        if not p.is_file():
            print(f"缺件：{p}")
            return 2

    fails: list[str] = []
    actual = {"fp": sha8(body), "lines": len(read_text(body).splitlines()),
              "cjk": cjk(read_text(body))}

    t7 = parse_tables(read_text(d7))
    t8 = parse_tables(read_text(d8))
    t5 = parse_tables(read_text(d5))

    # 1 与 2 正文读数
    rec = table_with(t7, "项目", "改动前", "改动后")
    if rec is None:
        fails.append("5.7 缺改动前后读数表")
    else:
        want = {"正文指纹": actual["fp"], "行数": str(actual["lines"]),
                "汉字": str(actual["cjk"])}
        for _, cells in rec["rows"]:
            k = get_跨步(cells, rec["header"], "项目")
            v = get_跨步(cells, rec["header"], "改动后")
            if k in want and v != want[k]:
                fails.append(f"5.7 {k} 写 {v}，实际 {want[k]}")
    text8 = read_text(d8)
    for key, val in (("指纹", actual["fp"]), ("行数", str(actual["lines"])),
                     ("汉字", str(actual["cjk"]))):
        if val not in text8:
            fails.append(f"5.8 读数表缺{key} {val}")

    # 3 改动条数
    c5 = table_with(t5, "位置", "原句", "改后")
    c7 = table_with(t7, "项目", "改动前", "改动后")
    c8 = table_with(t8, "改动", "原句", "改前件")
    n5 = len(c5["rows"]) if c5 else 0
    n7 = len(c7["rows"]) if c7 else 0
    n8 = len(c8["rows"]) if c8 else 0
    if not (n5 <= n7 <= n8):
        fails.append(f"改动条数不递进：5.6 {n5}、5.7 {n7}、5.8 {n8}")

    # 4 一致性四类计数
    a2 = table_with(parse_tables(read_text(
        find_process_doc(root / "5.2", "D-1-3", "5.2"))),
                    "术语", "权威级别", "一致性判定")
    a7 = table_with(t7, "术语", "权威级别", "一致性判定")
    if a2 is None or a7 is None:
        fails.append("缺 5.2 或 5.7 权威定义表")
    elif len(a2["rows"]) != len(a7["rows"]):
            fails.append(f"5.7 权威行数 {len(a7['rows'])} 与 5.2 的 {len(a2['rows'])} 不符")

    # 5 不一致条数
    def inc_rows(ts):
        n = 0
        for t in ts:
            h = t["header"]
            if "编号" in h and (("概念" in h and "分组" in h)
                                or ("正文位置" in h and ("不一致内容" in h or "未收内容" in h))):
                n += len(t["rows"])
        return n
    i3 = inc_rows(parse_tables(read_text(
        find_process_doc(root / "5.3", "D-1-3", "5.3"))))
    i7 = inc_rows(t7)
    i6 = inc_rows(t5) + inc_rows(parse_tables(read_text(root / "5.6" / "代理报告-R3.md")))
    if i7 != i3 + i6:
        fails.append(f"5.7 不一致 {i7} 条，对 5.3 原报 {i3} 加 5.6 代理 {i6}")

    print(f"正文 {actual['fp']}，{actual['lines']} 行，{actual['cjk']} 汉字；"
          f"改动条数 {n5}/{n7}/{n8}；不一致 {i3}+{i6}={i7}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if args.report or not fails else 1





H3 = re.compile(r"^###\s+(.+?)\s*$")


def h3_titles(body: Path):
    out, fenced = [], False
    for line in body.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = H3.match(line)
        if m:
            out.append(m.group(1).strip())
    return out


def name_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "节题" in h and "名实相符" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("节题")
                rows.append(row[i].strip() if i < len(row) else "")
            return rows
    return None


def _main_节数核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    body = Path(a.body) if a.body else Path(a.task_root) / "4.4" / "正文.md"
    d3 = Path(a.d3)
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2

    titles = h3_titles(body)
    rows = name_rows(d3)
    if rows is None:
        print(f"FAIL  {d3.name}：没有节题与名实相符两栏的名实表")
        return 0 if a.report else 1

    ok = rows == titles
    print(f"{'PASS' if ok else 'FAIL'}  {d3.name}：名实表 {len(rows)} 行，正文 H3 {len(titles)} 条")
    if not ok:
        if len(rows) != len(titles):
            print(f"差 {len(rows) - len(titles):+d} 行；名实表须一个三级标题一行")
        for i in range(max(len(rows), len(titles))):
            r = rows[i] if i < len(rows) else "（缺）"
            t = titles[i] if i < len(titles) else "（多）"
            if r != t:
                print(f"- 第 {i + 1} 行：表 {r}；正文 {t}")
    return 0 if (a.report or ok) else 1





def para_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "段号" in h and "处理" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("段号")
                rows.append(row[i].strip() if i < len(row) else "")
            return rows
    return None


def _main_段数核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    body = Path(a.body) if a.body else Path(a.task_root) / "4.4" / "正文.md"
    d3 = Path(a.d3)
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2

    n = len(ruler().prose_lines(read_text(body)))
    rows = para_rows(d3)
    if rows is None:
        print(f"FAIL  {d3.name}：没有段号与处理两栏的逐段处理表")
        return 0 if a.report else 1

    def num(s: str) -> int | None:
        m = re.search(r"\d+", s)
        return int(m.group(0)) if m else None

    seq = [num(x) for x in rows]
    ok = len(rows) == n and seq == list(range(1, n + 1))
    print(f"{'PASS' if ok else 'FAIL'}  {d3.name}：处理表 {len(rows)} 行，散文段 {n} 段")
    if not ok:
        if len(rows) != n:
            print(f"差 {len(rows) - n:+d} 行；逐段表须一段一行")
        bad = [i + 1 for i, x in enumerate(seq) if x != i + 1]
        if bad:
            print(f"段号不按 1 至 {n} 排：第 {bad[:10]} 行")
    return 0 if (a.report or ok) else 1





H2 = re.compile(r"^##\s+(.+?)\s*$")
H3_框架 = re.compile(r"^###\s+(.+?)\s*$")


def titles(path: Path):
    h2, h3, fenced = [], [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = H3_框架.match(line)
        if m:
            h3.append(m.group(1).strip())
            continue
        m = H2.match(line)
        if m:
            h2.append(m.group(1).strip())
    return h2, h3


def structure_rows(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "块题" in h and "节题" in h:
            out = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                def cell(name):
                    return row[h.index(name)].strip() if h.index(name) < len(row) else ""
                out.append((cell("块题"), cell("节题")))
            return out
    return []


def _main_框架题核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--framework", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    root = Path(a.task_root)
    body = Path(a.body) if a.body else root / "4.4" / "正文.md"
    frame = (Path(a.framework) if a.framework
             else find_process_doc(root / "3.1", "D-1-3", "3.1"))
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    if not frame.is_file():
        print(f"框架不存在：{frame}")
        return 2

    h2, h3 = titles(body)
    rows = structure_rows(frame)
    if not rows:
        print(f"FAIL  {frame.name}：没有块题与节题两栏的结构表")
        return 0 if a.report else 1

    fails = []
    for block, sections in rows:
        if block not in h2:
            fails.append(f"块题不在正文 H2：{block}")
        for sec in re.split(r"[；;]", sections):
            sec = sec.strip()
            if sec and sec not in h3:
                fails.append(f"节题不在正文 H3_框架：{sec}")

    print(f"{'PASS' if not fails else 'FAIL'}  {frame.name}：{len(rows)} 块，块题 {len(h2)} 条，节题 {len(h3)} 条")
    for f in fails:
        print(f"- {f}")
    return 0 if (a.report or not fails) else 1






def col(header, name):
    return _col_index(header, name)


def _main_通读清单() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()

    p = Path(args.result)
    if not p.is_file():
        print(f"结果件不存在：{p}")
        return 2
    tables = parse_tables(read_text(p))
    fails: list[str] = []

    card = next((t for t in tables
                 if all(k in "".join(t["header"]) for k in
                        ("序号", "位置", "归型", "代理报没报"))), None)
    if card is None:
        print("[FAIL] 缺通读清单：表头须含序号、位置、归型、停在哪里、代理报没报")
        return 1
    rows = card["rows"]
    if not rows:
        fails.append("通读清单没有数据行")
    i_kind = col(card["header"], "归型")
    i_flag = col(card["header"], "代理报没报")
    kinds = Counter()
    unreported = 0
    for _, cells in rows:
        k = cells[i_kind].strip() if 0 <= i_kind < len(cells) else ""
        f = cells[i_flag].strip() if 0 <= i_flag < len(cells) else ""
        if k:
            kinds[k] += 1
        if f.startswith("未报"):
            unreported += 1
    if unreported < 1:
        fails.append("通读清单没有一处「未报」的断点")

    add = next((t for t in tables if "新增断点" in t["header"][0]), None)
    if add is None or not add["rows"]:
        fails.append("缺新增断点表或表为空")

    cnt = next((t for t in tables
                if "归型" in t["header"] and "处数" in t["header"]), None)
    if cnt is None:
        fails.append("缺归型计数表")
    else:
        i_cnt_kind = col(cnt["header"], "归型")
        i_n = col(cnt["header"], "处数")
        total = 0
        for _, cells in cnt["rows"]:
            k = cells[i_cnt_kind].strip() if 0 <= i_cnt_kind < len(cells) else ""
            try:
                n = int(cells[i_n])
            except Exception:
                fails.append(f"归型计数不是整数：{k}")
                continue
            total += n
            if kinds.get(k, 0) != n:
                fails.append(f"归型 {k} 计数 {n} 与清单 {kinds.get(k, 0)} 不等")
        if total != len(rows):
            fails.append(f"归型计数合计 {total} 与清单行数 {len(rows)} 不等")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"清单 {len(rows)} 行，未报 {unreported} 行，归型 {dict(kinds)}")
    return 1 if fails else 0





NINE = list(_RULES["结构核对"]["NINE"])


def get_九项(cells, header, name):
    return _cell_exact(cells, header, name)


def _main_九项核对() -> int:
    def check(args, p, text):
        tables = parse_tables(text)
        table = next((t for t in tables if "项" in t["header"] and "是否触发" in t["header"]), None)
        if table is None:
            print("缺九项回查表")
            return 1

        got = [get_九项(cells, table["header"], "项") for _, cells in table["rows"]]
        fails = []
        if len(got) != 9:
            fails.append(f"九项应九行，实为 {len(got)} 行")
        for want in NINE:
            if not any(want in g or g in want for g in got):
                fails.append(f"缺项：{want}")
        for g in got:
            if g and not any(g in w or w in g for w in NINE):
                fails.append(f"自拟项：{g}")

        return fails, f"九项行 {len(got)}，失败 {len(fails)}"

    return d3_check_main(check)








def _main_清单回填() -> int:
    """把候选行、段落行与量具读数写回 D-5-8、D-5-9、D-5-11 与生成说明的节内表。"""
    ensure_utf8()
    import 表格回填 as TB
    ap = argparse.ArgumentParser(prog="结构核对 清单回填")
    ap.add_argument("kind", choices=["单字", "数字喻体", "逐段", "读数判留", "扫描单", "修改处置"])
    ap.add_argument("--doc", default="")
    ap.add_argument("--draft", default="")
    ap.add_argument("--table", default="")
    ap.add_argument("--framework", default="")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--step-dir", default="")
    a = ap.parse_args()
    try:
        if a.kind == "单字":
            if not (a.doc and a.table):
                print("单字回填要 --doc <正文定稿> 与 --table <定稿与逐段处理表>")
                return 2
            r = TB.write_back_单字(a.doc, a.table, a.framework or None)
            print(f"单字与量词指代清单已回填：候选 {r['candidates']} 处，沿用旧行 {r['matched']} 行，稿指纹 {r['fp']}")
        elif a.kind == "数字喻体":
            if not (a.doc and a.table):
                print("数字喻体回填要 --doc <正文定稿> 与 --table <定稿与逐段处理表>")
                return 2
            r = TB.write_back_数字喻体(a.doc, a.table, a.framework or None)
            print(f"数字与喻体清单已回填：候选 {r['candidates']} 处，沿用旧行 {r['matched']} 行，稿指纹 {r['fp']}")
        elif a.kind == "逐段":
            if not (a.doc and a.table):
                print("逐段回填要 --doc <正文定稿> 与 --table <定稿与逐段处理表>")
                return 2
            r = TB.write_back_逐段(a.doc, a.table, a.draft or None, a.framework or None)
            print(f"逐段处理表已回填：段落 {r['paragraphs']} 段，改动候选 {r['changed']} 段，稿指纹 {r['fp']}")
        elif a.kind == "读数判留":
            if not (a.doc and a.table):
                print("读数判留回填要 --doc <正文定稿> 与 --table <定稿与逐段处理表>")
                return 2
            r = TB.write_back_读数判留(a.doc, a.table, a.draft or None, a.framework or None)
            print(f"读数与判留表已回填：读数 {r['readings']} 项，判留命中 {r['hits']} 处，稿指纹 {r['fp']}")
        elif a.kind == "扫描单":
            if not (a.doc and a.table):
                print("扫描单回填要 --doc <正文成稿> 与 --table <正文与工作记录>")
                return 2
            r = TB.write_back_扫描单(a.doc, a.table)
            print(f"扫描单已回填：句 {r['sentences']} 句，行 {r['rows']} 行")
        else:
            if not (a.task_root and a.step_dir):
                print("修改处置回填要 --task-root <任务根> 与 --step-dir <步目录>")
                return 2
            r = TB.write_back_修改处置(a.task_root, a.step_dir, a.table or None)
            print(f"修改处置表已回填：必改项 {r['items']} 条，行 {r['rows']} 行")
    except Exception as exc:
        print(f"清单回填失败：{exc}")
        return 2
    return 0


def _main_机械字段清单() -> int:
    """输出机械字段清单：取 GJ-20 台账读写 NEED_REQUIRED 必备字段，逐字段标是否由程序算出。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    gj20 = _SIB / "GJ-20 过程记录格式与台账结构" / "台账读写.py"
    if not gj20.is_file():
        print(f"台账结构程序不在：{gj20}")
        return 2
    spec = importlib.util.spec_from_file_location("台账读写_机械字段清单", gj20)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    req = getattr(mod, "REQUIRED_FIELDS", {}) or {}
    py_files = [q for q in _SIB.rglob("*.py")
                if "__pycache__" not in q.parts and q.resolve() != Path(__file__).resolve()]
    texts = {q: q.read_text(encoding="utf-8", errors="replace") for q in py_files}
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for fname, fields in req.items():
        for f in fields:
            if (fname, f) in seen:
                continue
            seen.add((fname, f))
            prod = [str(q.relative_to(_SIB)).replace("\\", "/") for q, tx in texts.items()
                    if re.search(r'["\']' + re.escape(f) + r'["\']', tx)]
            rows.append({"台账文件": fname, "机械字段": f, "产出程序": "、".join(prod[:3]) + (" 等" if len(prod) > 3 else ""),
                         "由程序算出": "是" if prod else "否"})
    hand = sum(1 for r in rows if r["由程序算出"] == "否")
    print("# 机械字段清单", "")
    print("| 台账文件 | 机械字段 | 产出程序 | 由程序算出 |", "|---|---|---|---|")
    for r in rows:
        print(f"| {r['台账文件']} | {r['机械字段']} | {r['产出程序']} | {r['由程序算出']} |")
    print("")
    print(f"机械字段 {len(rows)} 项；由程序算出 {len(rows) - hand} 项；手填处数 {hand} 处。")
    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps({"说明": "机械字段清单取自台账读写.py 的 REQUIRED_FIELDS 必备字段，由程序算出按字段写入点核",
                                    "机械字段": rows, "合计": len(rows), "手填处数": hand},
                                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if hand == 0 else 1


def _load_gj43():
    """按 IF-46 载入 GJ-43 依赖与重做程序。"""
    for _d in ("GJ-43 依赖与重做程序", "GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
        _p = _SIB / _d
        if str(_p) not in sys.path:
            sys.path.insert(0, str(_p))
    import 依赖重做 as mod  # noqa: E402
    return mod


def _ref_registry_from(root: Path, gj43) -> tuple:
    """从新核任务根事件日志抽产出登记与依赖登记记录。"""
    from 事件日志 import read_valid  # noqa: E402
    import 引用登记 as 引用登记模块  # noqa: E402
    events, _tail = read_valid(root)
    outs = []
    for ev in events:
        if ev.get("type") == "登记产出":
            iid = str((ev.get("payload") or {}).get("产出编号", "") or "")
            if iid:
                outs.append(iid)
    recs = 引用登记模块.自事件抽取(events)
    return outs, recs


def _main_引用底账完整() -> int:
    """引用底账完整：逐条产出须有依赖登记，所引条目可解析并带指纹。"""
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="06-结构核对.py 引用底账完整")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--登记", default="")
    ap.add_argument("--产出清单", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args(sys.argv[1:])
    gj43 = _load_gj43()
    import 引用登记 as 引用登记模块  # noqa: E402
    if a.task_root:
        root = Path(a.task_root).resolve()
        if not root.is_dir():
            print(f"任务根不存在：{root}")
            return 2
        try:
            outs, recs = _ref_registry_from(root, gj43)
        except Exception as exc:
            print(f"事件日志不可读：{exc}")
            return 2
    elif a.登记:
        p = Path(a.登记)
        if not p.is_file():
            print(f"登记文件不存在：{p}")
            return 2
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            recs = raw.get("登记") or raw.get("记录") or []
            outs = raw.get("产出清单") or []
        else:
            recs, outs = raw, []
    else:
        print("用法：06-结构核对.py 引用底账完整 --task-root <任务根> 或 --登记 <登记json> [--产出清单 <json>] [--out <json>]")
        return 2
    if a.产出清单:
        p = Path(a.产出清单)
        if p.is_file():
            outs = json.loads(p.read_text(encoding="utf-8"))
    chk = 引用登记模块.校验登记(recs)
    have = {str(r.get("条目编号", "")) for r in recs}
    缺底账 = list(chk["缺底账"])
    for iid in outs:
        if str(iid) not in have:
            缺底账.append({"对象": str(iid), "说明": "产出无依赖登记"})
    不可解析 = list(chk["不可解析"])
    ok = not 缺底账 and not 不可解析
    res = {"检查": "引用底账完整", "通过": ok, "产出数": len(outs), "登记条数": len(recs),
           "缺底账": 缺底账, "不可解析": 不可解析}
    print(f"引用底账完整：产出 {len(outs)} 条；登记 {len(recs)} 条；缺底账 {len(缺底账)} 处；不可解析 {len(不可解析)} 处")
    for x in 缺底账:
        print(f"[FAIL]  缺底账：{x.get('对象')} {x.get('说明', '')}")
    for x in 不可解析:
        print(f"[FAIL]  不可解析：{x.get('对象')} {x.get('说明', '')}")
    print(("PASS  引用底账完整" if ok else "FAIL  引用底账完整"))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if ok else 1


def _main_失效集全覆盖() -> int:
    """失效集全覆盖：核变更清单与依赖登记交叉比对后漏列与多列两类为空。"""
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="06-结构核对.py 失效集全覆盖")
    ap.add_argument("--变更清单", required=True)
    ap.add_argument("--登记", required=True)
    ap.add_argument("--宣称失效集", default="")
    ap.add_argument("--重做后指纹", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args(sys.argv[1:])
    gj43 = _load_gj43()
    try:
        cl = json.loads(Path(a.变更清单).read_text(encoding="utf-8"))
        regs = json.loads(Path(a.登记).read_text(encoding="utf-8"))
        rf = json.loads(Path(a.重做后指纹).read_text(encoding="utf-8")) if a.重做后指纹 else None
    except Exception as exc:
        print(f"输入文件不可读：{exc}")
        return 2
    if isinstance(regs, dict):
        regs = regs.get("登记") or regs.get("记录") or []
    claimed_raw = cl.get("宣称失效集") if isinstance(cl, dict) else None
    if a.宣称失效集:
        try:
            claimed_raw = json.loads(Path(a.宣称失效集).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"宣称失效集不可读：{exc}")
            return 2
    if isinstance(claimed_raw, dict):
        claimed_raw = claimed_raw.get("失效集") or []
    claimed = set()
    for x in (claimed_raw or []):
        claimed.add(str(x.get("条目编号") if isinstance(x, dict) else x))
    res = gj43.失效结果(cl, regs, rf if isinstance(rf, dict) else None)
    if not res.get("通过"):
        out = {"检查": "失效集全覆盖", "通过": False, "异常": res.get("异常"), "环": res.get("环", [])}
        print(f"FAIL  失效集全覆盖：{res.get('说明', '依赖图异常')}")
        if a.out:
            Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1
    computed = {x["条目编号"] for x in res.get("失效集") or []}
    漏列 = sorted(computed - claimed)
    多列 = sorted(claimed - computed)
    ok = not 漏列 and not 多列
    out = {"检查": "失效集全覆盖", "通过": ok, "应失效条数": len(computed), "宣称条数": len(claimed),
           "漏列": 漏列, "多列": 多列, "去重后条数": res.get("去重后条数"),
           "重复去重数": res.get("重复去重数"), "拓扑顺序": res.get("拓扑顺序")}
    print(f"失效集全覆盖：应失效 {len(computed)} 条；宣称 {len(claimed)} 条；漏列 {len(漏列)} 条；多列 {len(多列)} 条")
    for x in 漏列:
        print(f"[FAIL]  漏列：{x}")
    for x in 多列:
        print(f"[FAIL]  多列：{x}")
    print(("PASS  失效集全覆盖" if ok else "FAIL  失效集全覆盖"))
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if ok else 1


def _main_用例编号核对() -> int:
    """系统测试用例编号派生格式核对与旧新对照表双向复算。"""
    rules = _RULES.get("用例编号核对") or {}
    if not rules:
        print("参数缺失：checks.结构核对 未登记 用例编号核对")
        return 2
    repo = Path(__file__).resolve().parents[4]
    ap = argparse.ArgumentParser(prog="06-结构核对.py 用例编号核对")
    ap.add_argument("--repo-root", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.repo_root:
        repo = Path(a.repo_root).resolve()
        if not repo.is_dir():
            print(f"目录不存在：{repo}")
            return 2
    derived = re.compile(rules.get("DERIVED_PAT") or r"^TC-M-(?:[A-Z]+-)*\d{2}-\d{2}-\d{2}$")
    indpat = re.compile(rules.get("INDICATOR_PAT") or r"^M-(?:[A-Z]+-)*\d{2}-\d{2}$")
    oldpat = re.compile(rules.get("OLD_PAT") or r"^TC-(?:SC|CF|JC|JS)-\d+$")
    table_p = repo / rules.get("对照表", "")
    files = [repo / p for p in (rules.get("核件") or [])]
    expected = int(rules.get("期望条数") or 0)
    if not table_p.is_file():
        print(f"对照表不存在：{table_p}")
        return 2
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        print("核件缺失：" + "；".join(missing))
        return 2
    rows = []
    for ln in read_text(table_p).replace("\r\n", "\n").split("\n"):
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) >= 5 and oldpat.match(cells[0]):
            rows.append({"旧号": cells[0], "指标编号": cells[1], "新号": cells[2],
                         "所在分册": cells[3], "用例名称": cells[4]})
    table_diffs = []
    if expected and len(rows) != expected:
        table_diffs.append(f"对照表条数 {len(rows)} 与期望 {expected} 不符")
    olds = Counter(r["旧号"] for r in rows)
    news = Counter(r["新号"] for r in rows)
    for k, v in sorted(olds.items()):
        if v > 1:
            table_diffs.append(f"旧号重复：{k} 共 {v} 次")
    for k, v in sorted(news.items()):
        if v > 1:
            table_diffs.append(f"新号重复：{k} 共 {v} 次")
    ind_set = set()
    for r in rows:
        ind = r["指标编号"]
        ind_set.add(ind)
        if not indpat.match(ind):
            table_diffs.append(f"指标编号不合格式：{ind}")
        if not derived.match(r["新号"]):
            table_diffs.append(f"新号不合派生格式：{r['新号']}（旧号 {r['旧号']}）")
            continue
        if r["新号"] != "TC-" + ind + "-" + r["新号"][-2:]:
            table_diffs.append(f"派生关系不符：{r['旧号']} 指标 {ind} 新号 {r['新号']}")
    new_set = set(news)
    tokpat = re.compile(r"TC-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
    fmt_hits, old_hits, map_hits = [], [], []
    for p in files:
        rel = str(p.relative_to(repo)) if p.is_relative_to(repo) else str(p)
        for i, ln in enumerate(read_text(p).replace("\r\n", "\n").split("\n"), 1):
            for m in tokpat.finditer(ln):
                t = m.group(0).rstrip("-")
                if oldpat.match(t):
                    old_hits.append({"文件": rel, "行号": i, "编号": t})
                    continue
                if not t.startswith("TC-M-"):
                    continue
                if not derived.match(t):
                    fmt_hits.append({"文件": rel, "行号": i, "编号": t, "原因": "不合派生格式"})
                    continue
                ind, seq = t[3:-3], t[-2:]
                if not indpat.match(ind) or t != "TC-" + ind + "-" + seq:
                    fmt_hits.append({"文件": rel, "行号": i, "编号": t, "原因": "指标编号或序号不合派生关系"})
                    continue
                if ind not in ind_set:
                    map_hits.append({"文件": rel, "行号": i, "编号": t, "原因": "指标编号不在对照表"})
                elif t not in new_set:
                    map_hits.append({"文件": rel, "行号": i, "编号": t, "原因": "新号不在对照表"})
    book_files = [p for p in files if "/10-系统测试用例/" in str(p).replace("\\", "/")]
    book_issues = []
    case_total = 0
    for p in book_files:
        stem = p.stem
        exp = {r["新号"] for r in rows if r["所在分册"] == stem}
        got = []
        for ln in read_text(p).replace("\r\n", "\n").split("\n"):
            mm = re.match(r"^\s*用例编号：\s*(TC-\S+)\s*$", ln)
            if mm:
                got.append(mm.group(1))
        case_total += len(got)
        gs = set(got)
        if len(got) != len(gs):
            book_issues.append(f"{stem} 用例编号重复 {len(got) - len(gs)} 条")
        if exp and gs != exp:
            book_issues.append(f"{stem} 用例编号集合与对照表不符：缺 {sorted(exp - gs)[:5]}；多 {sorted(gs - exp)[:5]}")
    diffs = len(table_diffs) + len(book_issues)
    ok = not (fmt_hits or old_hits or map_hits or table_diffs or book_issues)
    print(f"用例编号核对：核件 {len(files)} 份；四册用例 {case_total} 条；对照表 {len(rows)} 行；"
          f"格式不符 {len(fmt_hits)} 处；旧号命中 {len(old_hits)} 处；对照表对不上 {len(map_hits) + diffs} 处")
    for x in table_diffs + book_issues:
        print(f"[FAIL] {x}")
    for x in fmt_hits:
        print(f"[FAIL] {x['文件']}:{x['行号']} 编号 {x['编号']} {x['原因']}")
    for x in old_hits:
        print(f"[FAIL] {x['文件']}:{x['行号']} 旧号回潮 {x['编号']}")
    for x in map_hits:
        print(f"[FAIL] {x['文件']}:{x['行号']} 编号 {x['编号']} {x['原因']}")
    print("PASS  用例编号核对" if ok else "FAIL  用例编号核对")
    if a.out:
        Path(a.out).write_text(json.dumps({
            "检查": "用例编号核对", "通过": ok, "核件数": len(files), "用例条数": case_total,
            "对照表行数": len(rows), "格式不符": fmt_hits, "旧号命中": old_hits,
            "对照表对不上": map_hits, "对照表差异": table_diffs, "四册集合差异": book_issues,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if (a.report or ok) else 1


def _main_impl(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "依赖核对": _main_依赖核对,
        "引用底账完整": _main_引用底账完整,
        "失效集全覆盖": _main_失效集全覆盖,
        "用例编号核对": _main_用例编号核对,
        "形式核对": _main_形式核对,
        "模板骨架": _main_模板骨架,
        "模板核对": _main_模板核对,
        "表结构核对": _main_表结构核对,
        "覆盖核对": _main_覆盖核对,
        "清单回填": _main_清单回填,
        "字段契约": _main_字段契约,
        "跨步对账": _main_跨步对账,
        "节数核对": _main_节数核对,
        "段数核对": _main_段数核对,
        "框架题核对": _main_框架题核对,
        "通读清单": _main_通读清单,
        "九项核对": _main_九项核对,
        "机械字段清单": _main_机械字段清单,
    }
    return dispatch_main("用法：06-结构核对.py <子命令> [参数...]", table, argv, __file__)




def _parse_dep_input(raw: str) -> dict:
    s = str(raw or "").strip()
    if "|" in s:
        parts = s.split("|")
        kind = parts[0].strip()
        path = parts[1].strip() if len(parts) > 1 else ""
        lines = parts[2].strip() if len(parts) > 2 else ""
        return {"kind": kind, "path": path, "lines": lines}
    if "=" in s:
        kind, rest = s.split("=", 1)
        if "#" in rest:
            path, lines = rest.rsplit("#", 1)
        else:
            path, lines = rest, ""
        return {"kind": kind.strip(), "path": path.strip(), "lines": lines.strip()}
    raise ValueError("输入写法不合；用 类别|路径|行段 或 类别=路径")


def _main_依赖核对() -> int:
    ensure_utf8()
    import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
    if len(sys.argv) < 2 or sys.argv[1] not in ("登记", "核对"):
        print("用法：06-结构核对.py 依赖核对 登记|核对 [参数...]")
        return 2
    mode = sys.argv.pop(1)
    if mode == "登记":
        ap = argparse.ArgumentParser()
        ap.add_argument("--task-root", required=True)
        ap.add_argument("--output", required=True)
        ap.add_argument("--step", default="")
        ap.add_argument("--input", action="append", default=[],
                        help="输入清单，可重复：类别|路径|行段；类别取 上游件、判据摘录、模板、原料行段")
        args = ap.parse_args()
        root = Path(args.task_root).resolve()
        if not root.is_dir():
            print(f"任务根不存在：{root}")
            return 2
        try:
            inputs = [_parse_dep_input(x) for x in args.input]
            rec = 公共底座.register_dependency(root, args.output, inputs, step=args.step)
        except ValueError as exc:
            print(f"依赖登记未过：{exc}")
            return 1
        print(f"已登记依赖：{rec.get('output')} 输出指纹 {rec.get('output_fp')}，输入 {len(rec.get('inputs') or [])} 条")
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    res = 公共底座.dependency_status(root)
    total = len(公共底座.latest_dependency_records(root))
    probs = list(res.get("problems") or [])
    print(f"依赖登记 {total} 件；不通过 {len(probs)} 条")
    for x in probs:
        print(f"[FAIL]  {x}")
    if probs:
        print(f"FAIL  依赖核对：{len(probs)} 条断链或过期")
    else:
        print("PASS  依赖核对闭合")
    if args.report:
        return 0
    return 0 if not probs else 1


def main(argv: list[str] | None = None) -> int:
    return _检查报错.guard("结构核对", lambda: _main_impl(argv), argv)

if __name__ == "__main__":
    sys.exit(main())
