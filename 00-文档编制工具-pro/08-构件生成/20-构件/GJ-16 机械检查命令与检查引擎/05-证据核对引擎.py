#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据核对引擎：基础证据核对各子命令。

命令入口为 01-工作脚本/01-命令入口/05-证据核对.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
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
    ROOT, Table, d3_check_main, decode_bytes, dispatch_main, ensure_utf8,
    find_entry_file, find_process_doc, find_task_root, parse_ranges, parse_tables,
    read_jsonl, read_text, tables,
)
from 核查共用 import (  # noqa: E402
    cell_exact as _cell_exact, cells_escaped as cells,
    table_blocks as _table_blocks, table_with as _table_with,
)
import 检测补位  # noqa: E402

_RULES_FILE = path_of("checks.证据核对")
_RULES = json.loads(read_text(_RULES_FILE))

SKIP = set(_RULES["证据核对"]["SKIP"])


def get_事实句(t: Table, row: list[str], *names: str) -> str:
    """先按列名全等取，再按包含取；避免「引句或检索记录」被当成引句列。"""
    for name in names:
        for i, h in enumerate(t.header):
            if h == name:
                return row[i].strip() if i < len(row) else ""
    for name in names:
        if name in {"引句", "原文引句"}:
            continue
        for i, h in enumerate(t.header):
            if name in h:
                return row[i].strip() if i < len(row) else ""
    return ""


def quote_and_retrieval(t: Table, row: list[str]) -> tuple[str, str]:
    """事实句表可能把引句与检索记录并在同一列，按单元格内容分。"""
    quote = retrieval = ""
    for i, h in enumerate(t.header):
        v = row[i].strip() if i < len(row) else ""
        if h == "原文引句" or h == "引句":
            quote = v
        elif "引句或检索记录" in h:
            if v.startswith(("检索", "检索记录")):
                retrieval = v
            else:
                quote = v
        elif h == "检索记录":
            if v and v not in {"—", "-", "无"}:
                retrieval = v
    return quote, retrieval


def fact_tables(lines: list[str]) -> list[Table]:
    out = []
    for t in tables(lines):
        h = "｜".join(t.header)
        if ("路径" in h) and ("引句" in h or "检索记录" in h):
            out.append(t)
    return out


def is_read_table(t: Table) -> bool:
    h = "｜".join(t.header)
    return "文件路径" in h and "原文引句" in h


def resolve_事实句(path_text: str, md_dir: Path, root: Path) -> Path | None:
    p = Path(path_text.strip().strip("`"))
    cands = [p] if p.is_absolute() else [
        root / p, md_dir / p, md_dir.parent / p,
        root / "00-文档编制工具" / p, root / ".ai-agent" / p,
    ]
    for c in cands:
        if c.is_file():
            return c
    return None


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def check_row_事实句(t: Table, row: list[str], md_dir: Path, root: Path):
    path_text = get_事实句(t, row, "文件路径", "路径")
    spec = get_事实句(t, row, "读到行号", "行号")
    fp = get_事实句(t, row, "指纹前八位", "指纹")
    quote, retrieval = quote_and_retrieval(t, row)
    quote = quote.strip("「」“”\"' ")

    if not quote and retrieval:
        return "PASS", "缺件断言按检索记录核"
    if path_text in SKIP:
        return "SKIP", "非文件行"
    if not quote:
        return "FAIL", "引句为空且无检索记录"

    path = resolve_事实句(path_text, md_dir, root)
    if path is None:
        return "FAIL", f"文件找不到：{path_text}"

    ranges = parse_ranges(spec)
    if not ranges:
        return "FAIL", f"行号不可解析：{spec}"

    raw = path.read_bytes()
    if not re.fullmatch(r"[0-9a-fA-F]{8}", fp or ""):
        return "FAIL", f"指纹缺失或不合八位：{fp or '空'}"
    actual = hashlib.sha256(raw).hexdigest()[:8]
    if actual.lower() != fp.lower():
        return "FAIL", f"指纹不符：记录 {fp}，实际 {actual}"

    lines = read_text(path).splitlines()
    for a, b in ranges:
        seg = "\n".join(lines[a - 1:b])
        if quote in seg or norm(quote) in norm(seg):
            return "PASS", f"命中 {a}—{b}"
    cand = 检测补位.quote_shift_candidate(quote, lines, ranges)
    tail = f"；平移候选：{cand}" if cand else ""
    return "FAIL", f"引句不在 {ranges[0][0]}—{ranges[0][1]}{tail}"


def _main_事实句核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--reading", default="")
    ap.add_argument("--ledger", default="")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    md = Path(args.md)
    if not md.is_file():
        print(f"文件不存在：{md}")
        return 2
    root = Path(args.root).resolve()
    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
    fts = fact_tables(lines)
    if not fts:
        print("未找到事实句表（表头须含「路径」与「引句」或「检索记录」）")
        return 1

    ok = fail = skip = 0
    print(f"== 事实句表核对 {md.name} ==")
    for ti, t in enumerate(fts, 1):
        print(f"—— 表 {ti}：第 {t.start} 行，{len(t.rows)} 行 ——")
        for ln, row in t.rows:
            status, detail = check_row_事实句(t, row, md.parent, root)
            if status == "PASS":
                ok += 1
            elif status == "FAIL":
                fail += 1
            else:
                skip += 1
            print(f"[{status}] 第 {ln} 行：{detail}")

    if args.reading:
        rp = Path(args.reading)
        if not rp.is_file():
            print(f"[FAIL] 阅读记录不存在：{rp}")
            fail += 1
        else:
            rlines = rp.read_text(encoding="utf-8", errors="replace").splitlines()
            reads = []
            for t in tables(rlines):
                if is_read_table(t):
                    reads.extend((t, row) for _, row in t.rows)
            keys = set()
            for t, row in reads:
                p = resolve_事实句(get_事实句(t, row, "文件路径"), rp.parent, root)
                ranges = parse_ranges(get_事实句(t, row, "读到行号"))
                if p and ranges:
                    keys.add((str(p.resolve()).lower(), ranges[0]))
            missing = 0
            for t in fts:
                for ln, row in t.rows:
                    p = resolve_事实句(get_事实句(t, row, "文件路径", "路径"), md.parent, root)
                    ranges = parse_ranges(get_事实句(t, row, "读到行号", "行号"))
                    if not p or not ranges:
                        continue
                    if (str(p.resolve()).lower(), ranges[0]) not in keys:
                        missing += 1
                        print(f"[FAIL] 第 {ln} 行：事实句在阅读记录读据中无对应")
            fail += missing
            print(f"读据行 {len(keys)} 条；无对应 {missing} 条")

    if args.ledger:
        lp = Path(args.ledger)
        if not lp.is_file():
            print(f"[FAIL] 台账不存在：{lp}")
            fail += 1
        else:
            ids = {str(d["read_id"]) for d in read_jsonl(lp) if d.get("read_id")}
            seen = set()
            for t in tables(lines):
                if not is_read_table(t):
                    continue
                for ln, row in t.rows:
                    rid = get_事实句(t, row, "read_id")
                    if not rid:
                        continue
                    if rid in seen:
                        print(f"[FAIL] 第 {ln} 行：read_id 重复 {rid}")
                        fail += 1
                    elif rid not in ids:
                        print(f"[FAIL] 第 {ln} 行：read_id 不在台账 {rid}")
                        fail += 1
                    seen.add(rid)
            print(f"read_id {len(seen)} 条已在台账")

    print(f"\n合计：PASS {ok}，FAIL {fail}，SKIP {skip}")
    if args.report:
        return 0
    return 1 if fail else 0
SUFFIXES = set(_RULES["证据核对"]["SUFFIXES"])
EXCLUDE = set(_RULES["证据核对"]["EXCLUDE"])
DEFAULT_WORK = _RULES["证据核对"]["DEFAULT_WORK"]


def norm_rel(p: Path, root: Path) -> str:
    return str(p.resolve().relative_to(root)).replace("\\", "/").lower()


def parse_register(path: Path, root: Path):
    """处置表：路径、行号、处置。返回 [(rel, spec, disposition)]。"""
    out = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for t in tables(lines):
        h = "｜".join(t.header)
        if "路径" not in h or "行号" not in h:
            continue
        pi = next(i for i, x in enumerate(t.header) if "路径" in x)
        li = next(i for i, x in enumerate(t.header) if "行号" in x)
        di = next((i for i, x in enumerate(t.header) if "处置" in x), None)
        for _, row in t.rows:
            if pi >= len(row) or li >= len(row):
                continue
            rel = row[pi].strip().strip("`").replace("\\", "/").lower()
            spec = row[li].strip()
            disp = row[di].strip() if di is not None and di < len(row) else ""
            if rel:
                out.append((rel, spec, disp))
    return out


def covers(reg, rel: str, line: int) -> bool:
    for rp, spec, disp in reg:
        if not disp:
            continue
        rp2 = rp.rstrip("*")
        if rp.endswith("*") or rp.endswith("/"):
            if not rel.startswith(rp2):
                continue
        elif rel != rp:
            continue
        if spec in {"—", "-", "*", "全部", "全文件"}:
            return True
        for m in re.finditer(r"(\d+)\s*[—\-~－至]\s*(\d+)", spec):
            if int(m.group(1)) <= line <= int(m.group(2)):
                return True
        if re.fullmatch(r"\s*\d+\s*", spec) and int(spec) == line:
            return True
    return False


def walk(root: Path, include_work: bool):
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        parts = {x.lower() for x in p.parts}
        if any(x in parts for x in EXCLUDE):
            continue
        rel = norm_rel(p, root)
        if not include_work and rel.startswith(DEFAULT_WORK):
            continue
        if p.suffix.lower() not in SUFFIXES:
            continue
        try:
            if p.stat().st_size > 2_000_000:
                continue
        except OSError:
            continue
        yield p, rel


def _main_全库检索核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--term", action="append", default=[])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--register", default="")
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--include-work", action="store_true")
    ap.add_argument("--ignore-case", action="store_true")
    ap.add_argument("--emit-register", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if not args.term:
        print("至少给一个 --term")
        return 2

    root = Path(args.root).resolve()
    excludes = set(args.exclude)
    reg = parse_register(Path(args.register), root) if args.register else []
    if args.register and not reg:
        print(f"处置表未解析出条目：{args.register}")
        return 2

    hits = []
    for p, rel in walk(root, args.include_work):
        if any(e and e in rel for e in excludes):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "\x00" in text[:2000]:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for term in args.term:
                hay = line.lower() if args.ignore_case else line
                needle = term.lower() if args.ignore_case else term
                if needle in hay:
                    hits.append({"term": term, "path": rel, "line": n,
                                 "text": line.strip()[:160]})

    if args.emit_register:
        out = Path(args.emit_register)
        rows = ["| 路径 | 行号 | 处置 |", "|---|---|---|"]
        rows += [f"| {h['path']} | {h['line']} |  |" for h in hits]
        out.write_text(
            f"# 全库检索处置表\n\n词：{'、'.join(args.term)}\n\n"
            + "\n".join(rows) + "\n",
            encoding="utf-8",
        )
        print(f"处置表骨架写入 {out}（{len(hits)} 行，处置列待填）")
        return 0

    unregistered = [h for h in hits if not covers(reg, h["path"], h["line"])]
    print("== 全库检索核对 ==")
    print(f"词 {'、'.join(args.term)}；命中 {len(hits)} 处；"
          f"已登记 {len(hits) - len(unregistered)}；未登记 {len(unregistered)}")
    for h in unregistered:
        print(f"[FAIL] {h['path']}:{h['line']}  {h['text']}")
    if args.json:
        print(json.dumps({"hits": hits, "unregistered": unregistered},
                         ensure_ascii=False))
    return 1 if unregistered else 0
RANGE_RE = re.compile(r"(\d+)\s*[—\-~－]\s*(\d+)")
HEX8_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def find_read_tables(lines):
    found = []
    for block in _table_blocks(lines):
        if len(block) < 2:
            continue
        header = cells(block[0])
        if "文件路径" in header and "原文引句" in header:
            found.append((header, block[2:]))
    return found


def resolve_读据(path_text, md_dir, snapshot_dir, fp):
    p = Path(path_text)
    roots = [Path(snapshot_dir), Path(md_dir) / "读据快照",
             Path(md_dir).parent / "读据快照"]
    seen = set()
    snaps = []
    for root in roots:
        key = str(root.resolve()) if root.exists() else str(root)
        if key in seen:
            continue
        seen.add(key)
        snaps.append(root / p.name)
        if fp:
            snaps.append(root / ("%s-%s%s" % (p.stem, fp, p.suffix)))
    for snap in snaps:
        if snap.is_file() and fp:
            snap_fp = hashlib.sha256(snap.read_bytes()).hexdigest()[:8]
            if snap_fp.lower() == fp.lower():
                return snap, True
    candidates = [p] if p.is_absolute() else [
        ROOT / p,
        md_dir / p,
        md_dir.parent / p,
        ROOT / "00-文档编制工具" / p,
    ]
    for c in candidates:
        if c.is_file():
            return c, False
    return None, False


def whole_sentence(quote, source_line=""):
    q = quote.strip()
    if not q:
        return True
    if q.startswith("|") and q.endswith("|"):
        return True
    if source_line and norm(q) == norm(source_line.strip()):
        return True
    return bool(re.search(r"[。！？；：]$", q))


def check_row_读据(row, header, md_dir, snapshot_dir, step_name="", events=None, require_read_id=False):
    idx = {name: i for i, name in enumerate(header)}
    get = lambda name: row[idx[name]].strip() if name in idx and idx[name] < len(row) else ""

    path_text = get("文件路径")
    spec = ""
    for name in header:
        if "行号" in name:
            spec = get(name)
            break
    rawq = get("原文引句").strip()
    quote = rawq
    for a, b in (("「", "」"), ("“", "”"), ('"', '"'), ("'", "'")):
        if len(rawq) >= 2 and rawq.startswith(a) and rawq.endswith(b):
            quote = rawq[1:-1].strip()
            break
    if "检索记录" in idx:
        retrieval = get("检索记录")
    elif "read_id" in idx:
        retrieval = get("read_id")
    else:
        retrieval = ""
    fp = get("指纹前八位") or get("指纹")

    if quote in ("无", "—", "") and retrieval.strip():
        if require_read_id and retrieval not in (events or {}):
            return "FAIL", "read_id 不在取证台账：%s" % retrieval
        return "PASS", "缺件断言，按检索记录核"

    if not path_text or path_text in ("—", "-", "对话", "对话提示词"):
        return "SKIP", "非文件行，跳过"

    path, is_snap = resolve_读据(path_text, md_dir, snapshot_dir, fp)
    if path is None:
        return "FAIL", "文件找不到：%s" % path_text
    src = "快照" if is_snap else "现行件"

    ranges = []
    head = spec.split("（")[0].split("(")[0]
    if re.search(r"\d{19,}", head):
        raise ValueError("行号损坏：数字串过长，读据表结构损坏")
    for m in RANGE_RE.finditer(head):
        start, end = int(m.group(1)), int(m.group(2))
        if start < 1 or end < start:
            return "FAIL", "行号不可解析：%s" % spec
        ranges.append((start, end))
    if not ranges:
        m = re.fullmatch(r"\s*(\d+)\s*", head)
        if m:
            n = int(m.group(1))
            ranges.append((n, n))
    if not ranges:
        return "FAIL", "行号不可解析（须写一个行号或起止行，不能只写章名）：%s" % spec

    raw = path.read_bytes()
    data = decode_bytes(raw)
    if fp and HEX8_RE.match(fp):
        actual = hashlib.sha256(raw).hexdigest()[:8]
        if actual.lower() != fp.lower():
            return "FAIL", "指纹不符：记录 %s，实际 %s" % (fp, actual)
    else:
        return "FAIL", "指纹缺失或不合八位十六进制：%s" % (fp or "空")

    if require_read_id:
        if not retrieval:
            return "FAIL", "缺检索记录 read_id"
        ev = (events or {}).get(retrieval)
        if not ev:
            return "FAIL", "read_id 不在取证台账：%s" % retrieval
        if str(ev.get("step", "")) != step_name:
            ev_fp = str(ev.get("fp") or "").lower()
            if not (fp and ev_fp and ev_fp == fp.lower()):
                return "FAIL", "read_id 属于步 %s，不是 %s" % (ev.get("step", ""), step_name)
        if not str(ev.get("intent", "")).strip():
            return "FAIL", "读迹无用途，不作读据：%s" % retrieval
        if str(ev.get("fp", "")).lower() != fp.lower():
            return "FAIL", "read_id 指纹不符：台账 %s，读据 %s" % (ev.get("fp", ""), fp)
        ev_quote = str(ev.get("quote", ""))
        if quote and quote not in ev_quote and norm(quote) not in norm(ev_quote):
            return "FAIL", "read_id 引句不符：%s" % retrieval
        elines = ev.get("lines") or []
        if len(elines) == 2 and not any(a <= elines[1] and b >= elines[0] for a, b in ranges):
            return "FAIL", "read_id 行段不覆盖读据：%s" % retrieval

    if not quote:
        return "FAIL", "原文引句为空"

    lines = data.splitlines()
    for start, end in ranges:
        seg = lines[start - 1:end]
        for ln in seg:
            if quote in ln:
                if not whole_sentence(quote, ln):
                    return "FAIL", "引句非整句：%s" % quote[:40]
                return "PASS", "命中 %d—%d（%s）" % (start, end, src)
        segment = "\n".join(seg)
        if quote in segment:
            if not whole_sentence(quote, ""):
                return "FAIL", "引句非整句：%s" % quote[:40]
            return "PASS", "命中 %d—%d（%s）" % (start, end, src)
    for start, end in ranges:
        seg = lines[start - 1:end]
        for ln in seg:
            if norm(quote) in norm(ln):
                if not whole_sentence(quote, ln):
                    return "FAIL", "引句非整句：%s" % quote[:40]
                return "PASS", "命中 %d—%d（%s，空白已归一）" % (start, end, src)
        segment = norm("\n".join(seg))
        if norm(quote) in segment:
            if not whole_sentence(quote, ""):
                return "FAIL", "引句非整句：%s" % quote[:40]
            return "PASS", "命中 %d—%d（%s，空白已归一）" % (start, end, src)
    cand = 检测补位.quote_shift_candidate(quote, lines, ranges)
    tail = "；平移候选：%s" % cand if cand else ""
    return "FAIL", "引句不在标称行段内：%s%s" % (quote[:40], tail)


def _main_读据核对():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("md_file")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--snapshot-dir", default="")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--require-read-id", action="store_true")
    args = ap.parse_args()

    md = Path(args.md_file)
    if not md.is_file():
        print("文件不存在：%s" % md)
        return 2
    snapshot_dir = Path(args.snapshot_dir) if args.snapshot_dir else md.parent / "读据快照"
    task_root = Path(args.task_root).resolve() if args.task_root else find_task_root(md.parent)
    events = {}
    if args.require_read_id:
        if not task_root:
            print("找不到任务根，无法核 read_id")
            return 2
        ledger = task_root / "取证事件.jsonl"
        if not ledger.is_file():
            print("缺取证事件台账：%s" % ledger)
            return 2
        for rec in read_jsonl(ledger):
            if rec.get("event") == "read" and rec.get("read_id"):
                events[str(rec["read_id"])] = rec

    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
    tables = find_read_tables(lines)
    if not tables:
        print("未找到读据表（表头须含「文件路径」与「原文引句」）")
        return 1

    failed = 0
    total = 0
    for t, (header, rows) in enumerate(tables, start=1):
        print("—— 表 %d ——" % t)
        for i, line in enumerate(rows, start=1):
            row = cells(line)
            if all(set(c) <= set("-: ") for c in row):
                continue
            total += 1
            status, detail = check_row_读据(row, header, md.parent, snapshot_dir,
                                       md.parent.name, events, args.require_read_id)
            if status == "FAIL":
                failed += 1
            print("[%s] 第 %d 行：%s" % (status, i, detail))

    print("\n合计：%d 表，%d 行，失败 %d 行。" % (len(tables), total, failed))
    if args.report:
        return 0
    return 1 if failed else 0


get_落点 = _cell_exact


def has_heading(path: Path, heading: str) -> bool:
    if not path.is_file():
        return False
    for line in read_text(path).splitlines():
        if re.match(r"^#{1,6}\s*" + re.escape(heading) + r"\s*$", line):
            return True
    return False


def _main_落点核对() -> int:
    def check(args, p, text):
        step_dir = p.parent
        task_root = Path(args.task_root) if args.task_root else step_dir
        tables = parse_tables(text)
        table = next((t for t in tables if "落点节次" in t["header"]), None)
        if table is None:
            print("缺落点节次表")
            return 1

        fails = []
        rows = 0
        for _, cells in table["rows"]:
            cell = get_落点(cells, table["header"], "落点节次")
            sentence = get_落点(cells, table["header"], "拟写句子")
            rows += 1
            if "未定" in cell:
                if "白话" not in sentence and "删" not in sentence:
                    fails.append(f"落点未定但句子未降为白话或删：{sentence[:40]}")
                continue
            if "/" not in cell:
                fails.append(f"落点格式不对：{cell or '空'}")
                continue
            step, heading = cell.split("/", 1)
            candidates = [task_root / step, step_dir / step]
            files = []
            for c in candidates:
                if c.is_file():
                    files.append(c)
                elif c.is_dir():
                    files.extend(sorted(c.glob("D-1-3-*.md")))
                    files.extend(sorted(c.glob("D-1-*.md")))
            if not any(has_heading(f, heading) for f in files):
                fails.append(f"落点标题不存在：{cell}")

        return fails, f"落点行 {rows}，失败 {len(fails)}"

    return d3_check_main(check)

DEL_WORDS = tuple(_RULES["证据核对"]["DEL_WORDS"])
RID = re.compile(r"R-\d+")


def cells_of(row):
    return row[1] if isinstance(row, tuple) else row


get_落证 = _cell_exact
table_with = _table_with


def resolve_落证(text, step, task_root):
    p = Path(text.strip())
    if p.is_absolute():
        return p if p.is_file() else None
    for base in (step, task_root, Path(ROOT)):
        c = (base / p).resolve()
        if c.is_file():
            return c
    return None


def loc(text):
    """解析 path:line 或 path 第 line 行。"""
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", text)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def line_at(path, n):
    lines = read_text(path).splitlines()
    return lines[n - 1] if 1 <= n <= len(lines) else None


def section_range(body_lines, block):
    start = None
    for i, s in enumerate(body_lines, 1):
        if s.startswith("## ") and block in s:
            start = i
            break
    if start is None:
        return None
    end = len(body_lines)
    for i in range(start + 1, len(body_lines) + 1):
        if body_lines[i - 1].startswith("## "):
            end = i - 1
            break
    return start, end


def _main_落证核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    d3 = Path(a.d3)
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2
    step = d3.parent
    task_root = Path(a.task_root)
    text = read_text(d3)
    tables = parse_tables(text)
    fails: list[str] = []

    # ---------------- 落证表
    land = table_with(tables, "块", "正文行")
    body_path = None
    if land is None:
        fails.append("缺落证表：块 | 例子 | 正文行 | 框架行")
    else:
        rows = land["rows"]
        if len(rows) < 3:
            fails.append(f"落证表不足三块：{len(rows)} 行")
        for _, cells in rows:
            block = get_落证(cells, land["header"], "块")
            frame_block = get_落证(cells, land["header"], "框架块") or block
            example = get_落证(cells, land["header"], "例子")
            body_spec = get_落证(cells, land["header"], "正文行")
            frame_spec = get_落证(cells, land["header"], "框架行")
            if not block:
                fails.append("落证表有行缺块名")
                continue
            if not example or example in ("无", "—"):
                fails.append(f"{block} 缺例子")
            bp, bl = loc(body_spec)
            if not bp or not bl:
                fails.append(f"{block} 正文行不可解析：{body_spec or '空'}")
                continue
            bfile = resolve_落证(bp, step, task_root)
            if bfile is None:
                fails.append(f"{block} 正文打不开：{bp}")
                continue
            body_path = body_path or bfile
            line = line_at(bfile, bl)
            if not line or not line.strip():
                fails.append(f"{block} 正文行越界或为空：{bp}:{bl}")
                continue
            rng = section_range(read_text(bfile).splitlines(), block)
            if rng is None:
                fails.append(f"{block} 在正文里找不到块题")
            elif not (rng[0] <= bl <= rng[1]):
                fails.append(f"{block} 正文行 {bl} 不在块段 {rng[0]}-{rng[1]}")
            fp, fl = loc(frame_spec)
            if not fp or not fl:
                fails.append(f"{block} 框架行不可解析：{frame_spec or '空'}")
                continue
            ffile = resolve_落证(fp, step, task_root)
            if ffile is None:
                fails.append(f"{block} 框架件打不开：{fp}")
                continue
            fline = line_at(ffile, fl)
            if not fline or frame_block not in fline:
                fails.append(f"{block} 框架行 {fp}:{fl} 里没有 {frame_block}")

    # ---------------- 引用表
    cite = table_with(tables, "编号", "正文行")
    if cite is None:
        fails.append("缺引用表：编号 | 登记行 | 正文行")
    else:
        registry: set[str] = set()
        for _, cells in cite["rows"]:
            spec = get_落证(cells, cite["header"], "登记行")
            fp, fl = loc(spec)
            if not fp or not fl:
                continue
            ffile = resolve_落证(fp, step, task_root)
            if ffile is None:
                fails.append(f"登记件打不开：{fp}")
                continue
            for t in parse_tables(read_text(ffile)):
                if "编号" in t["header"]:
                    for _, rc in t["rows"]:
                        v = get_落证(rc, t["header"], "编号")
                        if RID.fullmatch(v.strip()):
                            registry.add(v.strip())
        listed = set()
        for _, cells in cite["rows"]:
            rid = get_落证(cells, cite["header"], "编号").strip()
            listed.add(rid)
            bp, bl = loc(get_落证(cells, cite["header"], "正文行"))
            if not bp or not bl:
                fails.append(f"引用 {rid or '空'} 正文行不可解析")
                continue
            bfile = resolve_落证(bp, step, task_root)
            if bfile is None:
                fails.append(f"引用 {rid} 正文打不开：{bp}")
                continue
            line = line_at(bfile, bl)
            if not line or rid not in line:
                fails.append(f"引用 {rid} 不在正文行 {bp}:{bl}")
        missing = sorted(registry - listed)
        if missing:
            fails.append("引用表漏登记：" + "、".join(missing))
        extra = sorted(listed - registry)
        if extra:
            fails.append("引用表多出登记外的编号：" + "、".join(extra))

    # ---------------- 读数表
    read = table_with(tables, "值", "出处")
    if read is None:
        fails.append("缺读数表：值 | 出处")
    else:
        for _, cells in read["rows"]:
            value = get_落证(cells, read["header"], "值").strip()
            spec = get_落证(cells, read["header"], "出处")
            if not value:
                fails.append("读数表有行缺值")
                continue
            fp, fl = loc(spec)
            if not fp or not fl:
                fails.append(f"读数 {value} 出处不可解析：{spec or '空'}")
                continue
            ffile = resolve_落证(fp, step, task_root)
            if ffile is None:
                fails.append(f"读数 {value} 出处打不开：{fp}")
                continue
            line = line_at(ffile, fl) or ""
            if norm(value) not in norm(line):
                fails.append(f"读数 {value} 不在出处行 {fp}:{fl}")

    # ---------------- 删改记录
    pre_spec = ""
    for t in tables:
        h = t["header"]
        if "改前件" in h:
            for _, cells in t["rows"]:
                if not pre_spec:
                    pre_spec = get_落证(cells, h, "改前件")
        if "改动" not in h and "类别" not in h:
            continue
        for _, cells in t["rows"]:
            joined = " ".join(cells)
            if not any(w in joined for w in DEL_WORDS):
                continue
            old = get_落证(cells, h, "原句")
            spec = get_落证(cells, h, "改前件")
            if not old or not spec:
                fails.append(f"删改记录缺原句或改前件：{joined[:30]}")
                continue
            pre = resolve_落证(spec, step, task_root)
            if pre is None:
                fails.append(f"改前件打不开：{spec}")
                continue
            if old not in read_text(pre):
                fails.append(f"原句不在改前件里：{old[:30]}")
            if body_path and old in read_text(body_path):
                fails.append(f"原句仍在正文里：{old[:30]}")

    if any(w in text for w in DEL_WORDS) and not pre_spec:
        fails.append("出现删改字样但没有改前件，删改不可复核")
    if pre_spec and body_path:
        pre = resolve_落证(pre_spec, step, task_root)
        for m in re.finditer(r"删(?:去|除|掉)(?:一处)?\s*[“「]([^”」]+)[”」]", text):
            old = m.group(1).strip()
            if pre is None:
                continue
            if old in read_text(body_path):
                fails.append(f"删改原句仍在正文里：{old}")
            if old not in read_text(pre):
                fails.append(f"删改原句不在改前件里：{old}")

    # ---------------- 行数与汉字数
    if body_path is not None:
        body_text = read_text(body_path)
        n_lines = len(body_text.splitlines())
        n_cjk = len(re.findall(r"[一-鿿]", body_text))
        for m in re.finditer(r"(\d+)\s*行", text):
            n = int(m.group(1))
            if n != n_lines and n > 10:
                fails.append(f"行数不符：写 {n}，实际 {n_lines}")
        for m in re.finditer(r"(\d+)\s*汉字", text):
            n = int(m.group(1))
            if n != n_cjk:
                fails.append(f"汉字数不符：写 {n}，实际 {n_cjk}")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"合计 {len(fails)} 条")
    if a.report:
        return 0
    return 1 if fails else 0


REF = re.compile(r"([^\s：:，；、|「」]+)\s*[:：]\s*(\d+)")
LINE = re.compile(r"第\s*(\d+)\s*行")
ALIAS = {k: ROOT / v for k, v in _RULES["证据核对"]["ALIAS"].items()}


def resolve_行号(path_text: str, root: Path) -> Path | None:
    p = Path(path_text)
    if p.is_absolute():
        return p if p.is_file() else None
    for base in (root, ROOT):
        c = (base / path_text).resolve()
        if c.is_file():
            return c
    if path_text in ALIAS and ALIAS[path_text].is_file():
        return ALIAS[path_text]
    if path_text == "1.7":
        c = find_process_doc(root / "1.7", "D-1-3", "1.7")
        if c.is_file():
            return c
    return None


def line_of(path: Path, n: int) -> str:
    lines = read_text(path).splitlines()
    return lines[n - 1] if 1 <= n <= len(lines) else ""


def _main_行号核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="4.4/正文.md")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2
    root = Path(args.task_root)
    body_path = resolve_行号(args.body, root)
    if body_path is None:
        print(f"正文打不开：{args.body}")
        return 2
    body = read_text(body_path)
    fails: list[str] = []
    checked = 0

    for t in parse_tables(read_text(d3)):
        h = t["header"]
        if all(c in h for c in ("编号", "概念", "位置", "依据引文", "依据出处")):
            ci, li = h.index("概念"), h.index("位置")
            qi, si = h.index("依据引文"), h.index("依据出处")
            for _, cells in t["rows"]:
                if max(ci, li, qi, si) >= len(cells):
                    continue
                concept, loc = cells[ci].strip(), cells[li].strip()
                quote, src = cells[qi].strip(), cells[si].strip()
                checked += 1
                lp, ln = None, 0
                m = REF.search(loc)
                if m:
                    lp, ln = resolve_行号(m.group(1), root), int(m.group(2))
                if lp is None or not ln:
                    fails.append(f"不一致表位置不可解析：{loc}")
                else:
                    line = line_of(lp, ln)
                    if not line:
                        fails.append(f"不一致表行号越界：{loc}")
                    elif concept not in line:
                        fails.append(f"不一致表该行没有「{concept}」：{loc}")
                qp, qn = None, 0
                m = REF.search(src)
                if m:
                    qp, qn = resolve_行号(m.group(1), root), int(m.group(2))
                if qp is None or not qn:
                    fails.append(f"依据出处不可解析：{src}")
                elif not quote:
                    fails.append(f"依据引文为空：{src}")
                elif quote not in line_of(qp, qn):
                    fails.append(f"依据引文不在出处行：{src}")
        elif all(c in h for c in ("词", "本篇用法", "前序用法", "再次用法")):
            wi = h.index("词")
            cols = [h.index(c) for c in USAGE_COLS]
            for _, cells in t["rows"]:
                if wi >= len(cells):
                    continue
                word = cells[wi].strip()
                checked += 1
                for ci in cols:
                    if ci >= len(cells):
                        continue
                    cell = cells[ci].strip()
                    if not cell:
                        fails.append(f"「{word}」有一栏为空")
                        continue
                    if "仅一次" in cell and body.count(word) > 1:
                        fails.append(f"「{word}」写仅一次，正文出现 {body.count(word)} 次")
                    for m in REF.finditer(cell):
                        p, n = resolve_行号(m.group(1), root), int(m.group(2))
                        if p is None:
                            fails.append(f"「{word}」引件打不开：{m.group(0)}")
                        elif word not in line_of(p, n):
                            fails.append(f"「{word}」不在 {m.group(0)}")
                    for m in LINE.finditer(cell):
                        n = int(m.group(1))
                        if n > 0 and word not in line_of(body_path, n):
                            fails.append(f"「{word}」不在第 {n} 行")

    print(f"核对 {checked} 行，失败 {len(fails)} 条")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if args.report or not fails else 1

RULES = path_of("rules.step_registry")


def load_rules() -> dict:
    if not RULES.is_file():
        return {}
    try:
        return json.loads(RULES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def find_entry(task_root: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = task_root / p
        return p if p.is_file() else None
    return find_entry_file(task_root)


def doc_type(text: str) -> str:
    m = re.search(r"类型[：:]\s*([^；;。\n]+)", text)
    return m.group(1).strip() if m else ""


def pick_example(rules: dict, typ: str) -> tuple[str, str, str]:
    examples = rules.get("examples") or {}
    by_type = examples.get("by_type") or {}
    if typ in by_type:
        return typ, by_type[typ], ""
    hits = [k for k in by_type if k and k in typ]
    if hits:
        key = max(hits, key=len)
        return key, by_type[key], ""
    style = examples.get("style") or []
    if style:
        return "", style[0].get("file", ""), "入口类型未列入 by_type，取 README"
    return "", "", "既无 by_type 也无 style"


def step_has(step: Path, expected: str) -> tuple[bool, str]:
    for code in ("D-1-5", "D-1-1"):
        p = find_process_doc(step, code, step.name)
        if p.is_file() and expected in read_text(p):
            return True, p.name
    return False, ""


def _main_范例类型核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--entry", default="")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    entry = find_entry(task_root, args.entry)
    if not entry:
        print("SKIP 找不到入口文件：10-入口/00-入口文件.md 或 入口文件.md")
        return 0
    typ = doc_type(read_text(entry))
    if not typ:
        print("SKIP 入口文件 §一 找不到「类型：……」")
        return 0
    rules = load_rules()
    key, example, note = pick_example(rules, typ)
    if not example:
        print(f"FAIL 类型「{typ}」取不到范例：{note}")
        return 0 if args.report else 1
    p = ROOT / example
    if not p.is_file():
        print(f"FAIL 类型「{typ}」对应的范例不存在：{example}")
        return 0 if args.report else 1
    print(f"PASS 类型「{typ}」→ 范例 {example}" + (f"（{note}）" if note else ""))
    if args.step_dir:
        step = Path(args.step_dir).resolve()
        if not step.is_dir():
            print(f"步目录不存在：{step}")
            return 2
        found, where = step_has(step, example)
        if not found:
            sev = "FAIL" if args.strict else "WARN"
            print(f"[{sev}] {step.name} 的 D-1-5 与 D-1-1 未列按类型取的范例：{example}")
            if args.strict:
                return 1
        else:
            print(f"PASS {step.name} 已在 {where} 列范例")
    return 0

CLAIM_RE = re.compile(r"^\d+(?:\.\d+)*-C\d{2}$")


def section_lines(lines: list[str], name: str) -> list[str] | None:
    start = -1
    level = 0
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m and m.group(2).strip() == name:
            start, level = i + 1, len(m.group(1))
            break
    if start < 0:
        return None
    out = []
    for line in lines[start:]:
        m = re.match(r"^(#{1,6})\s+", line)
        if m and len(m.group(1)) <= level:
            break
        out.append(line)
    return out


def parse_table(block: list[str]) -> tuple[list[str], list[list[str]]]:
    rows = [ln.strip() for ln in block if ln.strip().startswith("|")]
    if len(rows) < 2:
        return [], []
    def cells(row: str) -> list[str]:
        body = row.strip().strip("|")
        return [c.strip().strip("*").strip() for c in body.split("|")]
    header = cells(rows[0])
    data = []
    for row in rows[2:]:
        cs = cells(row)
        if any(cs):
            data.append(cs)
    return header, data


def _main_断言核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("artifact")
    ap.add_argument("--section", default="断言与引句")
    ap.add_argument("--ledger", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    path = Path(args.artifact)
    if not path.is_file():
        print(f"产出稿不存在：{path}")
        return 2
    lines = read_text(path).splitlines()

    findings: list[dict] = []
    block = section_lines(lines, args.section)
    if block is None:
        findings.append({"kind": "no_section", "detail": f"缺「{args.section}」一节"})
        header, rows = [], []
    else:
        header, rows = parse_table(block)
        if not header:
            findings.append({"kind": "no_table", "detail": "该节没有表"})

    def col(name: str) -> int:
        for i, h in enumerate(header):
            if name in h:
                return i
        return -1

    ci, ai, ri = col("claim"), col("断言"), col("read_id")
    if header and min(ci, ai, ri) < 0:
        findings.append({"kind": "bad_header",
                         "detail": f"表头须有 claim、断言、read_id 三列；现为 {'、'.join(header)}"})

    read_ids: set[str] = set()
    if args.ledger:
        ledger = Path(args.ledger)
        if ledger.is_file():
            for rec in read_jsonl(ledger):
                if rec.get("event") == "read" and rec.get("read_id"):
                    read_ids.add(str(rec["read_id"]))

    seen: dict[str, int] = {}
    for n, cells in enumerate(rows, 1):
        claim = cells[ci] if 0 <= ci < len(cells) else ""
        assertion = cells[ai] if 0 <= ai < len(cells) else ""
        rid = cells[ri] if 0 <= ri < len(cells) else ""
        if not claim:
            findings.append({"kind": "empty_claim", "detail": f"第 {n} 行 claim 为空"})
            continue
        if not CLAIM_RE.match(claim):
            findings.append({"kind": "bad_claim", "detail": f"第 {n} 行 claim「{claim}」不合 4.2-C01 形"})
        if claim in seen:
            findings.append({"kind": "dup_claim",
                             "detail": f"claim「{claim}」在第 {seen[claim]} 行与第 {n} 行重复"})
        else:
            seen[claim] = n
        if not assertion:
            findings.append({"kind": "empty_assertion", "detail": f"claim「{claim}」的断言为空"})
        if not rid:
            findings.append({"kind": "empty_read_id", "detail": f"claim「{claim}」缺 read_id"})
        elif args.ledger and read_ids and rid not in read_ids:
            findings.append({"kind": "unknown_read_id",
                             "detail": f"claim「{claim}」的 read_id「{rid}」不在读据台账"})

    if args.json:
        print(json.dumps({"artifact": str(path), "rows": len(rows),
                          "findings": findings}, ensure_ascii=False, indent=2))
    else:
        if not findings:
            print(f"断言核对通过：{len(rows)} 条 claim")
        for f in findings:
            print(f"[{f['kind']}] {f['detail']}")
    return 1 if findings else 0


def get_路径(cells, header, name):
    return _cell_exact(cells, header, name)


def _main_路径核对() -> int:
    def check(args, p, text):
        step_dir = p.parent
        task_root = Path(args.task_root) if args.task_root else step_dir
        tables = parse_tables(text)
        table = next((t for t in tables if "路径" in t["header"] and "判定" in t["header"]), None)
        if table is None:
            print("缺路径与判定表")
            return 1

        fails = []
        rows = 0
        for _, cells in table["rows"]:
            judge = get_路径(cells, table["header"], "判定")
            raw = get_路径(cells, table["header"], "路径")
            if not raw:
                fails.append("路径为空")
                continue
            if judge in ("库外", "不用") or "库外" in raw or raw.startswith("无"):
                continue
            rows += 1
            q = Path(raw)
            if q.is_absolute():
                candidates = [q]
            else:
                candidates = [task_root / q, step_dir / q, p.parent / q]
            if not any(c.exists() for c in candidates):
                fails.append(f"打不开：{raw}")

        return fails, f"路径行 {rows}，失败 {len(fails)}"

    return d3_check_main(check)

SKIP_DIRS = set(_RULES["证据核对"]["SKIP_DIRS"])
SELF_WORDS = tuple(_RULES["证据核对"]["SELF_WORDS"])
HOLLOW_RE = re.compile(
    r"(结论|结果|判定|处置)?\s*[：:]\s*(通过|同意|已读|无缺陷)\s*$"
    r"|(?:五查|自查|自检|自评|检查|审核|审查|核对)(?:结果|结论)?\s*[：:]?\s*"
    r"(?:全部)?(?:通过|合格|无误|无缺陷)\s*[。！!]?\s*$"
    r"|(?:本步|本稿|本件|本文)(?:产出)?\s*(?:已)?(?:通过|合格|无误)\s*[。！!]?\s*$")
EVIDENCE_RE = re.compile(r"(read_id|nonce|会话|指纹|测验人|真任务|确认人|37-|确认事件|取证事件|回执|第\s*\d+\s*轮)")


def norm_line(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^[#>*\-\s]+", "", s)
    s = s.strip("|").strip()
    s = re.sub(r"\s+", "", s)
    return s


def md_files(root: Path) -> list[Path]:
    out = []
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*.md")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        out.append(p)
    return out


def step_of(root: Path, p: Path) -> str:
    try:
        rel = p.relative_to(root)
    except Exception:
        return ""
    if len(rel.parts) >= 2 and re.fullmatch(r"(?:T-\d{2}|[1-7]|\d+(?:\.\d+)+)", rel.parts[0]):
        return rel.parts[0]
    return ""


def check_template_copy(root: Path) -> list[str]:
    by_line: dict[str, set[str]] = {}
    for p in md_files(root):
        st = step_of(root, p)
        if not st:
            continue
        for line in read_text(p).splitlines():
            n = norm_line(line)
            if len(n) < 20 or not re.search(r"[一-鿿]", n):
                continue
            if "D-1-" in n or n.startswith("表") or "转换单元声明" in n:
                continue
            by_line.setdefault(n, set()).add(st)
    hits = []
    for n, steps in by_line.items():
        if len(steps) >= 2:
            hits.append(f"跨步模板复制：{sorted(steps)} 重复同一句：{n[:60]}")
    return hits[:8]


def check_hollow(dir_roots) -> list[str]:
    if isinstance(dir_roots, (str, Path)):
        dir_roots = [dir_roots]
    out = []
    for dir_root in dir_roots:
        for p in md_files(Path(dir_root)):
            for ln, line in enumerate(read_text(p).splitlines(), 1):
                if HOLLOW_RE.search(line.strip()) and not EVIDENCE_RE.search(line):
                    out.append(f"自证空洞：{p.name}:{ln} 只有结论没有外部证据：{line.strip()[:60]}")
                    if len(out) >= 8:
                        return out
    return out


def check_external(root: Path, step_dir: Path | None) -> list[str]:
    out = []
    ev = root / "确认事件.jsonl"
    if ev.is_file():
        for ln, line in enumerate(read_text(ev).splitlines(), 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                out.append(f"确认事件第 {ln} 行不是 JSON")
                continue
            if rec.get("event") != "confirm":
                continue
            conf = str(rec.get("confirmer") or "").strip()
            if not conf or conf in ("确认人", "待", "无") or any(x in conf for x in SELF_WORDS):
                out.append(f"自填确认：第 {ln} 行确认人不是实名确认人：{conf or '空'}")
            for k in ("answer", "nonce", "artifact_fp"):
                if not str(rec.get(k) or "").strip():
                    out.append(f"确认事件第 {ln} 行缺 {k}")
    search = [step_dir] if step_dir and step_dir.is_dir() else [root]
    for base in search:
        for p in sorted(base.rglob("*.md")):
            if any(x in p.parts for x in SKIP_DIRS):
                continue
            name = p.name
            txt = read_text(p)
            if name.startswith("D-1-1") or name.startswith("D-1-2") or name.startswith("D-1-4"):
                out.append(f"model 2.0 仍交自填过程件：{p.name}")
            if ("审查回执" in name) or ("语义审查回执" in name):
                if re.search(r"(主笔|Claude|自查)", txt) and not re.search(r"(代理标识|审查代理)", txt):
                    out.append(f"审查回执来源不清或自审：{p.name}")
            if "使用测验" in name:
                for bad in ("见定稿指纹", "见主张表指纹"):
                    if bad in txt:
                        out.append(f"使用测验占位指纹：{p.name} 含 {bad}")
        for p in sorted(base.glob("D-1-4*.md")):
            if "审核人员" in read_text(p) and "主笔" in read_text(p):
                out.append(f"审核记录由主笔自署：{p.name}")
    return out[:12]


def _main_外部证据核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--require-external", action="store_true")
    ap.add_argument("--hollow-root", action="store_true",
                    help="自证空洞连任务根一起扫")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    step_dir = Path(args.step_dir).resolve() if args.step_dir else None
    fails: list[str] = []
    fails += check_template_copy(root)
    hollow_roots = [step_dir] if step_dir else [root]
    if args.hollow_root and step_dir and step_dir != root:
        hollow_roots = [step_dir, root]
    fails += check_hollow(hollow_roots)
    if args.require_external:
        fails += check_external(root, step_dir)
    for x in fails:
        print("FAIL " + x)
    print(f"外部证据核对：发现 {len(fails)} 项")
    return 1 if fails else 0

COLS = tuple(_RULES["证据核对"]["COLS"])
PLACEHOLDERS = set(_RULES["证据核对"]["PLACEHOLDERS"])
USAGE_COLS = tuple(_RULES["证据核对"]["USAGE_COLS"])


def _main_主张表套话() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("table")
    ap.add_argument("--threshold", type=float, default=_RULES["证据核对"]["CLAIM_THRESHOLD"])
    args = ap.parse_args()
    p = Path(args.table)
    if not p.is_file():
        print(f"主张表不存在：{p}")
        return 2
    tables = parse_tables(read_text(p))
    tbl = None
    for t in tables:
        if any("类型" in h for h in t.get("header") or []) and any(
                "归类理由" in h or "推理" in h for h in t.get("header") or []):
            tbl = t
            break
    if tbl is None:
        print("找不到主张表：缺类型与归类理由栏")
        return 2
    header = [h.strip() for h in tbl["header"]]
    rows = [cells for _, cells in tbl["rows"] if any(c.strip() for c in cells)]
    if len(rows) < 3:
        print(f"主张表数据行 {len(rows)} 行，不足以判套话")
        return 0
    fails: list[str] = []
    for col in COLS:
        idx = next((i for i, h in enumerate(header) if col in h), None)
        if idx is None:
            continue
        vals = [cells[idx].strip() for cells in rows if idx < len(cells) and cells[idx].strip()]
        if len(vals) < 3:
            continue
        top, n = Counter(vals).most_common(1)[0]
        share = n / len(vals)
        if share >= args.threshold:
            fails.append(f"全表套话：{col} 栏「{top[:40]}」占 {n}/{len(vals)}（{share:.0%}）")
        if top in PLACEHOLDERS and share >= _RULES["证据核对"]["PLACEHOLDER_SHARE"]:
            fails.append(f"全表套话占位语：{col} 栏反复用「{top}」")
    for x in fails:
        print("FAIL " + x)
    print(f"主张表套话核对：发现 {len(fails)} 项")
    return 1 if fails else 0




def _main_入口对账() -> int:
    """入口登记、发布回执、取证事件三处对账（03-09）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    import 检测补位
    probs = 检测补位.entry_three_place_problems(Path(a.task_root))
    if not probs:
        print(f"[PASS] 入口登记三处对账一致：{a.task_root}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _main_引文同步() -> int:
    """引文编号与篇末参考文献清单同步（03-22）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("doc")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    p = Path(a.doc)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    import 检测补位
    probs = 检测补位.citation_sync_problems(p)
    if not probs:
        print(f"[PASS] 引文编号与参考文献同步：{p.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _main_指针核对() -> int:
    """相邻文件指针路径核对（02-33）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("doc")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    p = Path(a.doc)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    import 检测补位
    probs = 检测补位.pointer_path_problems(p)
    if not probs:
        print(f"[PASS] 相邻文件指针路径可开：{p.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _main_主张挂接() -> int:
    """研读记录 claim 标记与 read_id 挂接核对（03-18）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    sd = Path(a.step_dir)
    if not sd.is_dir():
        print(f"步目录不存在：{sd}")
        return 2
    root = Path(a.task_root) if a.task_root else find_task_root(sd)
    import 检测补位
    probs = 检测补位.claim_hang_problems(sd, root)
    if not probs:
        print(f"[PASS] claim 挂接齐：{sd.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _引用登记(roots, rules: dict, exempt_dirs: tuple):
    names: dict = {}
    heads: dict = {}
    texts: dict = {}
    by_stem: dict = {}
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.md")):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            rel = str(p).replace("\\", "/")
            if any(d in rel for d in exempt_dirs):
                continue
            try:
                txt = read_text(p).replace("\r\n", "\n")
            except Exception:
                continue
            lines = txt.split("\n")
            title = ""
            for ln in lines[:6]:
                if ln.startswith("# "):
                    title = ln[2:].strip()
                    break
            stem = p.stem
            core = re.sub(r"^\d+-", "", stem)
            short = core[len("文档编制工具"):] if core.startswith("文档编制工具") else ""
            for nm in (title, stem, core, short):
                if nm and len(nm) >= 2:
                    arr = names.setdefault(nm, [])
                    if p not in arr:
                        arr.append(p)
            by_stem.setdefault(stem, []).append(p)
            hs = set()
            for ln in lines:
                m = re.match(r"^#{2,4}\s+([0-9]+(?:\.[0-9]+)*)(?:\s|$)", ln)
                if m:
                    hs.add(m.group(1))
                mc = re.match(r"^#{1,4}\s+第\s*([0-9一二三四五六七八九十]+)\s*章", ln)
                if mc:
                    cn = mc.group(1)
                    if cn.isdigit():
                        hs.add(str(int(cn)))
                    else:
                        nums = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
                        if cn == "十":
                            hs.add("10")
                        elif cn.startswith("十") and len(cn) == 2 and cn[1] in nums:
                            hs.add(str(10 + nums[cn[1]]))
                        elif cn.endswith("十") and len(cn) == 2 and cn[0] in nums:
                            hs.add(str(nums[cn[0]] * 10))
                        elif cn in nums:
                            hs.add(str(nums[cn]))
            heads[p] = hs
            texts[p] = txt
    for al, target in (rules.get("别名") or {}).items():
        cands = by_stem.get(str(target), [])
        if not cands:
            cands = [p for s, ps in by_stem.items()
                     if re.sub(r"^\d+-", "", s) == str(target) for p in ps]
        for p in cands:
            arr = names.setdefault(al, [])
            if p not in arr:
                arr.append(p)
    return names, heads, texts


def _main_引用解析核对() -> int:
    """正文引用文件名、节号与条目编号可解析核对。"""
    rules = _RULES.get("引用解析核对") or {}
    if not rules:
        print("参数缺失：checks.证据核对 未登记 引用解析核对")
        return 2
    repo = Path(__file__).resolve().parents[4]
    ap = argparse.ArgumentParser(prog="证据核对 引用解析核对")
    ap.add_argument("doc", nargs="*")
    ap.add_argument("--root", default="")
    ap.add_argument("--repo-root", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.repo_root:
        repo = Path(a.repo_root).resolve()
        if not repo.is_dir():
            print(f"目录不存在：{repo}")
            return 2
    doc_root = repo / (rules.get("文档根") or "00-文档编制工具-pro")
    if not doc_root.is_dir():
        print(f"文档根不存在：{doc_root}")
        return 2
    roots = [doc_root] + [repo / r for r in (rules.get("附加文档根") or [])]
    exempt = rules.get("豁免") or {}
    exempt_dirs = tuple(exempt.get("整件豁免目录") or [])
    suffixes = tuple(rules.get("文档名后缀") or [])
    names, heads, texts = _引用登记(roots, rules, exempt_dirs)
    if a.doc:
        scan_files = []
        for x in a.doc:
            fp = Path(x)
            if not fp.is_file():
                print(f"文件不存在：{fp}")
                return 2
            scan_files.append(fp)
    elif a.root:
        rp = Path(a.root)
        if not rp.is_dir():
            print(f"目录不存在：{rp}")
            return 2
        scan_files = sorted(p for p in rp.rglob("*.md") if p.is_file())
    else:
        scan_files = sorted(p for p in doc_root.rglob("*.md") if p.is_file())
    pats = [p for p in (rules.get("编号模式") or []) if p]
    idpat = re.compile("|".join("(?:%s)" % x for x in pats)) if pats else None
    quote_re = re.compile(r"《([^》]{2,40})》")
    file_re = re.compile(r"([A-Za-z0-9\u4e00-\u9fff_\-]+\.md)")
    plain_names = sorted([n for n in names if len(n) >= 4 and not n.endswith(".md")],
                         key=len, reverse=True)
    plain_re = re.compile("|".join(re.escape(n) for n in plain_names)) if plain_names else None
    sec_tail = re.compile(r"^[`\s）)]*(?:的)?\s*第\s*([0-9]+(?:\.[0-9]+)*)\s*([章节])")
    miss_name, miss_sec, miss_id = [], [], []
    ref_total = resolved = exempt_files = scanned_files = 0
    seen = set()

    def add(lst, rel, i, name, extra):
        key = (rel, i, name, extra)
        if key in seen:
            return
        seen.add(key)
        lst.append({"文件": rel, "行号": i, "文档名": name, "引用": extra})

    for p in scan_files:
        rel = str(p).replace("\\", "/")
        if any(d in rel for d in exempt_dirs):
            exempt_files += 1
            continue
        try:
            lines = read_text(p).replace("\r\n", "\n").split("\n")
        except Exception as exc:
            print(f"读取失败：{p}：{exc}")
            return 2
        scanned_files += 1
        in_code = False
        section = ""
        for i, line in enumerate(lines, 1):
            st = line.lstrip()
            if st.startswith("```"):
                in_code = not in_code
                continue
            if line.startswith("## ") or line.startswith("# "):
                section = line.lstrip("# ").strip()
            if in_code and exempt.get("代码块"):
                continue
            if st.startswith(">") and exempt.get("引文块"):
                continue
            if any(k in section for k in (exempt.get("记录节标题") or [])):
                continue
            anchors = []
            for m in quote_re.finditer(line):
                nm = m.group(1).strip()
                if nm in names or (suffixes and nm.endswith(suffixes)):
                    anchors.append({"start": m.start(), "end": m.end(), "name": nm, "kind": "quote"})
            for m in file_re.finditer(line):
                anchors.append({"start": m.start(), "end": m.end(), "name": m.group(1).strip(), "kind": "file"})
            if not anchors:
                continue
            anchors.sort(key=lambda x: x["start"])
            ids_pos = [(m.start(), m.group(0)) for m in idpat.finditer(line)] if idpat else []
            for ai, an in enumerate(anchors):
                nxt = anchors[ai + 1]["start"] if ai + 1 < len(anchors) else len(line)
                tail = line[an["end"]:nxt]
                secm = sec_tail.match(tail)
                seg_ids = []
                for pos, tok in ids_pos:
                    if an["end"] <= pos < nxt and pos - an["end"] <= 80:
                        between = line[an["end"]:pos]
                        if not re.search(r"[。；;|]", between) and not any(o["start"] < pos < o["end"] for o in anchors):
                            override = ""
                            if plain_re is not None:
                                found = list(plain_re.finditer(between))
                                if found:
                                    override = found[-1].group(0)
                            seg_ids.append((tok, override))
                if not secm and not seg_ids:
                    continue
                ref_total += 1
                cands = names.get(an["name"], [])
                if not cands and an["name"].endswith(".md"):
                    cands = names.get(an["name"][:-3], [])
                fail = False
                if not cands:
                    fail = True
                    add(miss_name, rel, i, an["name"], line.strip()[:80])
                else:
                    if secm:
                        sec = secm.group(1)
                        if not any(sec in heads.get(c, set()) for c in cands):
                            fail = True
                            add(miss_sec, rel, i, an["name"], f"第 {sec} {secm.group(2)}")
                    for tok, override in dict.fromkeys(seg_ids):
                        tcands = names.get(override, []) if override else []
                        if not tcands:
                            tcands = cands
                        rx = re.compile(r"(?<![A-Za-z0-9\-])" + re.escape(tok) + r"(?![A-Za-z0-9\-])")
                        if not any(rx.search(texts.get(c, "")) for c in tcands):
                            fail = True
                            add(miss_id, rel, i, an["name"], tok)
                if not fail:
                    resolved += 1
    ok = not (miss_name or miss_sec or miss_id)
    print(f"引用解析核对：文件 {scanned_files} 份；引用处数 {ref_total}；可解析 {resolved}；"
          f"文件名不可解析 {len(miss_name)}；节号不可解析 {len(miss_sec)}；条目编号不可解析 {len(miss_id)}；"
          f"整件豁免文件 {exempt_files} 份")
    for x in miss_name:
        print(f"[FAIL] {x['文件']}:{x['行号']} 文件名不可解析 {x['文档名']} | {x['引用']}")
    for x in miss_sec:
        print(f"[FAIL] {x['文件']}:{x['行号']} 节号不可解析 {x['文档名']} {x['引用']}")
    for x in miss_id:
        print(f"[FAIL] {x['文件']}:{x['行号']} 条目编号不可解析 {x['文档名']} {x['引用']}")
    print("PASS  引用解析核对" if ok else "FAIL  引用解析核对")
    if a.out:
        Path(a.out).write_text(json.dumps({
            "检查": "引用解析核对", "通过": ok, "文件数": scanned_files, "引用处数": ref_total,
            "可解析处数": resolved, "文件名不可解析": miss_name, "节号不可解析": miss_sec,
            "条目编号不可解析": miss_id, "整件豁免文件数": exempt_files,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if (a.report or ok) else 1


def _main_impl(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "事实句核对": _main_事实句核对,
        "全库检索核对": _main_全库检索核对,
        "读据核对": _main_读据核对,
        "落点核对": _main_落点核对,
        "落证核对": _main_落证核对,
        "行号核对": _main_行号核对,
        "范例类型核对": _main_范例类型核对,
        "断言核对": _main_断言核对,
        "路径核对": _main_路径核对,
        "外部证据核对": _main_外部证据核对,
        "主张表套话": _main_主张表套话,
        "入口对账": _main_入口对账,
        "引文同步": _main_引文同步,
        "指针核对": _main_指针核对,
        "主张挂接": _main_主张挂接,
        "引用解析核对": _main_引用解析核对,
    }
    return dispatch_main("用法：05-证据核对.py <子命令> [参数...]", table, argv, __file__)


def main(argv: list[str] | None = None) -> int:
    return _检查报错.guard("证据核对", lambda: _main_impl(argv), argv)

if __name__ == "__main__":
    sys.exit(main())
