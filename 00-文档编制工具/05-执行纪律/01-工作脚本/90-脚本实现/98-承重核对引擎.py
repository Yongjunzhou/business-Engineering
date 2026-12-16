#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""承重核对引擎：承重件核对与承重句签收。

命令入口为 01-工作脚本/05-现行命令/05-证据核对.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, load_profile, parse_tables, read_text,
)
from 核查共用 import cells_emphasis as cells  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    find_process_doc, load_profile, parse_tables, read_text,
)

REPO = Path(__file__).resolve().parents[4]
REG = REPO / "00-文档编制工具/05-执行纪律/03-判据参数/06-承重件类型/01-承重件类型.json"
RULES = REPO / "00-文档编制工具/05-执行纪律/03-判据参数/09-规则归属/01-规则归属.json"


def load_registry() -> dict:
    if not RULES.is_file():
        return {}
    try:
        return json.loads(RULES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def ledger_reads(root: Path, step: str) -> dict[str, dict]:
    p = root / "取证事件.jsonl"
    if not p.is_file():
        return {}
    out: dict[str, dict] = {}
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if (rec.get("event") == "read"
                and str(rec.get("step")) == str(step)
                and rec.get("read_id")):
            out[str(rec["read_id"])] = rec
    return out


def required_rules(step: str) -> list[dict]:
    d = load_registry()
    if not d:
        return []
    rules = d.get("output_rules") or {}
    if rules:
        items = list((rules.get("steps") or {}).get(step) or [])
        items += list((rules.get("prefix") or {}).get(str(step).split(".")[0]) or [])
    else:
        # 旧版登记：steps 与 prefix_rules 顶层并列。
        items = list((d.get("steps") or {}).get(step) or [])
        items += list((d.get("prefix_rules") or {}).get(str(step).split(".")[0]) or [])
    merged = {}
    for r in items:
        f = str(r.get("file") or "").strip()
        c = str(r.get("clauses") or "").strip()
        if not f:
            continue
        if f in merged:
            if c and c not in merged[f]:
                merged[f] = (merged[f] + "、" + c) if merged[f] else c
        else:
            merged[f] = c
    return [{"file": f, "clauses": c} for f, c in merged.items()]


def required_review_rules(level: str) -> list[dict]:
    d = load_registry()
    item = ((d.get("review_rules") or {}).get(level) or {})
    return [{"file": str(r.get("file") or ""), "clauses": str(r.get("clauses") or "")}
            for r in (item.get("clauses") or [])
            if str(r.get("file") or "").strip()]


def entry_type(root: Path) -> str:
    for p in (root / "10-入口" / "00-入口文件.md", root / "入口文件.md"):
        if p.is_file():
            m = re.search(r"类型[：:]\s*([^；;。\n]+)",
                          read_text(p))
            if m:
                return m.group(1).strip()
    return ""


def example_for(root: Path) -> str:
    typ = entry_type(root)
    if not typ:
        return ""
    d = load_registry()
    examples = d.get("examples") or {}
    by_type = examples.get("by_type") or {}
    if typ:
        if typ in by_type:
            return str(by_type[typ])
        hits = [k for k in by_type if k and k in typ]
        if hits:
            return str(by_type[max(hits, key=len)])
    style = examples.get("style") or []
    return str(style[0].get("file") or "") if style else ""


HEAD_RE = re.compile(r"^(#{1,6})\s*(\d+(?:\.\d+)*)(?:\s|$)")
RANGE_RE = re.compile(r"(\d+)\s*[—\-~－]\s*(\d+)")
CLAUSE_RE = re.compile(r"^§?\s*(\d+(?:\.\d+)*)$")
SPAN_RE = re.compile(r"^§?\s*(\d+(?:\.\d+)*)\s*至\s*§?\s*(\d+(?:\.\d+)*)$")
CLAUSE_ANY = re.compile(r"(§\d|\d+\.\d+)")


def clause_tokens(clauses: str) -> list[str]:
    out: list[str] = []
    for part in re.split(r"[、，,；;]\s*", clauses or ""):
        p = part.strip()
        if not p:
            continue
        m = SPAN_RE.match(p)
        if m:
            a, b = m.group(1), m.group(2)
            if "." not in a and "." not in b:
                out.extend(str(n) for n in range(int(a), int(b) + 1))
            else:
                out.extend([a, b])
            continue
        m = CLAUSE_RE.match(p)
        if m:
            out.append(m.group(1))
    return out


def section_ranges(path: Path, tokens: list[str]) -> dict[str, tuple[int, int] | None]:
    lines = read_text(path).splitlines()
    heads: list[tuple[int, int, str]] = []
    for i, line in enumerate(lines, 1):
        m = HEAD_RE.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    out: dict[str, tuple[int, int] | None] = {}
    for tok in tokens:
        hit = next(((i, level) for i, level, num in heads if num == tok), None)
        if not hit:
            out[tok] = None
            continue
        start, level = hit
        end = len(lines)
        for i, lv, _ in heads:
            if i > start and lv <= level:
                end = i - 1
                break
        out[tok] = (start, end)
    return out


def read_rows(path: Path) -> list[dict]:
    rows: list[dict] = []
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "文件路径" not in h:
            continue
        pi = h.index("文件路径")
        si = next((i for i, x in enumerate(h) if "行号" in x), None)
        ri = next((i for i, x in enumerate(h) if x in ("检索记录", "read_id")), None)
        for ln, row in t["rows"]:
            if pi >= len(row):
                continue
            rows.append({
                "line": ln,
                "file": row[pi].strip().strip("`"),
                "spec": row[si].strip() if si is not None and si < len(row) else "",
                "read_id": row[ri].strip() if ri is not None and ri < len(row) else "",
            })
    return rows


def parse_ranges(spec: str) -> list[tuple[int, int]]:
    head = spec.split("（")[0].split("(")[0]
    ranges: list[tuple[int, int]] = []
    for m in RANGE_RE.finditer(head):
        a, b = int(m.group(1)), int(m.group(2))
        if a >= 1 and b >= a:
            ranges.append((a, b))
    if not ranges:
        m = re.fullmatch(r"\s*(\d+)\s*", head)
        if m:
            n = int(m.group(1))
            ranges.append((n, n))
    return ranges


def overlap(row_ranges: list[tuple[int, int]], span: tuple[int, int]) -> bool:
    return any(a <= span[1] and b >= span[0] for a, b in row_ranges)


def check_rule_coverage(step: Path, root: Path,
                        mode: str = "strict") -> tuple[list[str], list[str]]:
    """本步规则集：文件要有读据行，条款要被该行行段覆盖。"""
    if mode == "off":
        return [], []
    rules = required_rules(step.name)
    if not rules:
        return [], []
    d1 = find_process_doc(step, "D-1-1", step.name)
    if not d1.is_file():
        return ["缺 D-1-1，本步必读规则无法核"], []
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
    ledger_path = root / "取证事件.jsonl"
    ledger = ledger_reads(root, step.name) if ledger_path.is_file() else None
    by_file: dict[str, list[dict]] = {}
    for r in read_rows(d1):
        if not r["read_id"]:
            continue
        if ledger is not None and r["read_id"] not in ledger:
            sev.append(
                f"读据 read_id 不在取证台账：{r['read_id']}"
                f"（{r['file']} {r['spec']}）；按未读处置")
            continue
        by_file.setdefault(Path(r["file"]).name, []).append(r)
    for rule in rules:
        fname = Path(rule["file"]).name
        file_rows = by_file.get(fname) or []
        if not file_rows:
            sev.append(
                f"规则件未读：{rule['file']}（{rule['clauses']}）；"
                "D-1-1 读据缺该件 read_id，按未读或形状充数处置")
            continue
        src = Path(rule["file"]) if Path(rule["file"]).is_absolute() \
            else REPO / rule["file"]
        if not src.is_file():
            sev.append(f"规则件找不到：{rule['file']}")
            continue
        toks = clause_tokens(rule["clauses"])
        spans = section_ranges(src, toks)
        for tok in toks:
            span = spans.get(tok)
            if not span:
                sev.append(f"条款无法定位：{rule['file']} {tok}")
                continue
            if not any(overlap(parse_ranges(r["spec"]), span) for r in file_rows):
                sev.append(
                    f"条款未读：{rule['file']} {tok}（{rule['clauses']}）；"
                    "读据行段未覆盖该条款")
    return fs, ws


LEVEL_RE = re.compile(r"(?:质量)?等级\s*[:：]\s*(一般|合格|良好|优秀|优加)")


def check_review_coverage(step: Path, root: Path,
                          mode: str = "strict") -> tuple[list[str], list[str]]:
    """按 D-1-1 声明的质量等级，核审查规则是否读到位。"""
    if mode == "off":
        return [], []
    d1 = find_process_doc(step, "D-1-1", step.name)
    if not d1.is_file():
        return ["缺 D-1-1，审查规则无法核"], []
    text = read_text(d1)
    m = LEVEL_RE.search(text)
    if not m:
        msg = "D-1-1 未声明质量等级，审查规则无法核"
        return ([msg], []) if mode == "strict" else ([], [msg])
    level = m.group(1)
    d = {}
    if RULES.is_file():
        try:
            d = json.loads(RULES.read_text(encoding="utf-8"))
        except Exception:
            d = {}
    clauses = ((d.get("review_rules") or {}).get(level) or {}).get("clauses") or []
    if not clauses:
        return [], []
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
    ledger_path = root / "取证事件.jsonl"
    ledger = ledger_reads(root, step.name) if ledger_path.is_file() else None
    by_file: dict[str, list[dict]] = {}
    for r in read_rows(d1):
        if not r["read_id"]:
            continue
        if ledger is not None and r["read_id"] not in ledger:
            sev.append(
                f"审查规则读据 read_id 不在取证台账：{r['read_id']}"
                f"（{r['file']} {r['spec']}）")
            continue
        by_file.setdefault(Path(r["file"]).name, []).append(r)
    for rule in clauses:
        fname = Path(rule["file"]).name
        file_rows = by_file.get(fname) or []
        if not file_rows:
            sev.append(
                f"审查规则未读：{rule['file']}（{rule['clauses']}，等级 {level}）；"
                "D-1-1 读据缺该件 read_id")
            continue
        src = Path(rule["file"]) if Path(rule["file"]).is_absolute() \
            else REPO / rule["file"]
        if not src.is_file():
            sev.append(f"审查规则找不到：{rule['file']}")
            continue
        toks = clause_tokens(rule["clauses"])
        spans = section_ranges(src, toks)
        for tok in toks:
            span = spans.get(tok)
            if not span:
                sev.append(f"审查规则条款无法定位：{rule['file']} {tok}")
                continue
            if not any(overlap(parse_ranges(r["spec"]), span) for r in file_rows):
                sev.append(
                    f"审查规则条款未读：{rule['file']} {tok}"
                    f"（{rule['clauses']}，等级 {level}）；读据行段未覆盖")
    return fs, ws


def check_writing_prompt(step: Path, root: Path,
                         mode: str = "strict") -> tuple[list[str], list[str]]:
    """D-1-1 的本步写作提示词：逐条有依据、read_id，且覆盖本步规则与审查规则。"""
    if mode == "off":
        return [], []
    d1 = find_process_doc(step, "D-1-1", step.name)
    if not d1.is_file():
        return ["缺 D-1-1，本步写作提示词无法核"], []
    text = read_text(d1)
    t = next((x for x in parse_tables(text)
              if "提示词条目" in x["header"] and "依据条款" in x["header"]), None)
    if not t:
        msg = "D-1-1 缺「本步写作提示词」表"
        return ([msg], []) if mode == "strict" else ([], [msg])
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
    h = t["header"]

    def cell(row: list[str], name: str) -> str:
        i = h.index(name) if name in h else -1
        return row[i].strip() if 0 <= i < len(row) else ""

    rid_col = "read_id" if "read_id" in h else ("读据" if "读据" in h else "")
    if not rid_col:
        sev.append("本步写作提示词表缺 read_id 列")
    if "落实位置" not in h:
        sev.append("本步写作提示词表缺落实位置列")
    ledger_path = root / "取证事件.jsonl"
    ledger = ledger_reads(root, step.name) if ledger_path.is_file() else None
    rows: list[dict] = []
    if not t["rows"]:
        sev.append("本步写作提示词表无行")
    for ln, row in t["rows"]:
        item = cell(row, "提示词条目")
        clause = cell(row, "依据条款")
        rid = cell(row, rid_col) if rid_col else ""
        if not item:
            sev.append(f"本步写作提示词第 {ln} 行「提示词条目」为空")
        if not clause:
            sev.append(f"本步写作提示词第 {ln} 行「依据条款」为空")
        if rid_col and not rid:
            sev.append(f"本步写作提示词第 {ln} 行「{rid_col}」为空")
        if rid and ledger is not None and rid not in ledger:
            sev.append(f"本步写作提示词第 {ln} 行 read_id 不在取证台账：{rid}")
        if not cell(row, "落实位置"):
            sev.append(f"本步写作提示词第 {ln} 行「落实位置」为空")
        rows.append({"line": ln, "item": item, "clause": clause, "rid": rid})

    required = required_rules(step.name)
    m = LEVEL_RE.search(text)
    level = m.group(1) if m else ""
    required += required_review_rules(level)
    for rule in required:
        for tok in clause_tokens(rule.get("clauses", "")):
            hit = any((tok in r["clause"] or tok in clause_tokens(r["clause"]))
                      and r["rid"]
                      and (ledger is None or r["rid"] in ledger) for r in rows)
            if not hit:
                sev.append(
                    f"本步写作提示词缺条款 {tok}（{rule.get('file', '')} "
                    f"{rule.get('clauses', '')}）的条目")
    example = example_for(root)
    if example:
        name = Path(example).name
        hit = any((name in r["item"] or name in r["clause"]
                   or "范例" in r["item"] or "范例" in r["clause"])
                  and r["rid"] and (ledger is None or r["rid"] in ledger)
                  for r in rows)
        if not hit:
            sev.append(f"本步写作提示词缺按类型范例条目：{example}")
    return fs, ws


def check_input_sources(step: Path, root: Path,
                        mode: str = "strict") -> tuple[list[str], list[str]]:
    """D-1-2 的输入表：输入从文档行段取，逐行有路径、行段、用途与 read_id。"""
    if mode == "off":
        return [], []
    d2 = find_process_doc(step, "D-1-2", step.name)
    if not d2.is_file():
        return ["缺 D-1-2，输入来源无法核"], []
    t = next((x for x in parse_tables(read_text(d2))
              if "输入文档" in x["header"]
              and ("起止行" in x["header"] or "行号" in x["header"])), None)
    if not t:
        msg = "D-1-2 缺「输入表」；输入须从文档行段取，不从对话取"
        return ([msg], []) if mode == "strict" else ([], [msg])
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
    h = t["header"]

    def cell(row: list[str], name: str) -> str:
        i = h.index(name) if name in h else -1
        return row[i].strip() if 0 <= i < len(row) else ""

    line_col = "起止行" if "起止行" in h else ("行号" if "行号" in h else "")
    if not line_col:
        sev.append("输入表缺「起止行」列")
    if "read_id" not in h:
        sev.append("输入表缺 read_id 列")
    ledger_path = root / "取证事件.jsonl"
    ledger = ledger_reads(root, step.name) if ledger_path.is_file() else None
    if not t["rows"]:
        sev.append("输入表无行")
    for ln, row in t["rows"]:
        doc = cell(row, "输入文档")
        lines = cell(row, line_col) if line_col else ""
        rid = cell(row, "read_id")
        use = cell(row, "用途")
        if not doc:
            sev.append(f"输入表第 {ln} 行「输入文档」为空")
        if not lines:
            sev.append(f"输入表第 {ln} 行「{line_col or '起止行'}」为空")
        if not rid:
            sev.append(f"输入表第 {ln} 行「read_id」为空")
        if not use:
            sev.append(f"输入表第 {ln} 行「用途」为空")
        if lines and not parse_ranges(lines):
            sev.append(f"输入表第 {ln} 行行段不可解析：{lines}")
        if doc:
            src = Path(doc) if Path(doc).is_absolute() else REPO / doc
            if not src.is_file():
                alt = root / doc
                if alt.is_file():
                    src = alt
                else:
                    sev.append(f"输入文档打不开：{doc}")
        if rid and ledger is not None and rid not in ledger:
            sev.append(f"输入表第 {ln} 行 read_id 不在取证台账：{rid}")
    return fs, ws


AUDIT_COLS = ("过程文档", "审核依据", "要求内容", "读据位置", "合例说明", "反例说明")
AUDIT_NAMES = {
    "D-1-1": "研读记录", "D-1-2": "计划清单", "D-1-3": "结果记录",
    "D-1-4": "审核记录", "D-1-5": "分项展示", "D-1-6": "展示记录",
}


def check_audit_basis(step: Path, root: Path, mode: str = "strict",
                      bind: bool = True) -> tuple[list[str], list[str]]:
    """D-1-1 的过程文档审核依据表：表在、六列有值、条款与登记对得上。"""
    if mode == "off":
        return [], []
    d1 = find_process_doc(step, "D-1-1", step.name)
    if not d1.is_file():
        return ["缺 D-1-1，过程文档审核依据无法核"], []
    t = next((x for x in parse_tables(read_text(d1))
              if "过程文档" in x["header"] and "审核依据" in x["header"]), None)
    if not t:
        msg = "D-1-1 缺「过程文档审核依据」表"
        return ([msg], []) if mode == "strict" else ([], [msg])
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
    h = t["header"]

    def cell(row: list[str], name: str) -> str:
        if name not in h:
            return ""
        i = h.index(name)
        return row[i].strip() if i < len(row) else ""

    if not t["rows"]:
        sev.append("过程文档审核依据表无行")
    for ln, row in t["rows"]:
        for col in AUDIT_COLS:
            if col not in h:
                continue
            if not cell(row, col):
                sev.append(f"过程文档审核依据第 {ln} 行「{col}」为空")
        v = cell(row, "审核依据")
        if v and not CLAUSE_ANY.search(v):
            sev.append(f"过程文档审核依据第 {ln} 行审核依据未写条款：{v}")

    reg = load_registry()
    basis = reg.get("audit_basis") or {}
    docs = basis.get("documents") or {}
    required = [str(x) for x in (basis.get("step_clause_attached_to") or [])]
    if bind and docs and required:
        ledger_path = root / "取证事件.jsonl"
        ledger = ledger_reads(root, step.name) if ledger_path.is_file() else None
        reads = read_rows(d1)
        for code in required:
            hit = next(((ln, row) for ln, row in t["rows"]
                        if code in cell(row, "过程文档")
                        or AUDIT_NAMES.get(code, "") in cell(row, "过程文档")), None)
            if not hit:
                sev.append(f"过程文档审核依据缺 {code} 行")
                continue
            ln, row = hit
            clause_cell = cell(row, "审核依据")
            for rule in docs.get(code) or []:
                f = str(rule.get("file") or "").strip()
                c = str(rule.get("clauses") or "").strip()
                if not f or not c:
                    continue
                toks = clause_tokens(c)
                missing = [tok for tok in toks if tok not in clause_cell]
                if missing:
                    sev.append(
                        f"过程文档审核依据第 {ln} 行 {code} 未写条款："
                        f"{'、'.join(missing)}（{c}）")
                src = Path(f) if Path(f).is_absolute() else REPO / f
                if not src.is_file():
                    sev.append(f"审核依据文件找不到：{f}")
                    continue
                spans = section_ranges(src, toks)
                for tok in toks:
                    span = spans.get(tok)
                    if not span:
                        sev.append(f"审核依据条款无法定位：{f} {tok}")
                        continue
                    covered = any(
                        (ledger is None or r["read_id"] in ledger)
                        and overlap(parse_ranges(r["spec"]), span)
                        for r in reads)
                    if not covered:
                        sev.append(
                            f"过程文档审核依据第 {ln} 行 {code} 的 {tok} 无读据覆盖")
    return fs, ws


def load_reg() -> dict:
    if not REG.is_file():
        raise FileNotFoundError(f"承重件类型登记不存在：{REG}")
    return json.loads(REG.read_text(encoding="utf-8"))


def find_table(text: str, cols: list[str]):
    for t in parse_tables(text):
        h = t.get("header") or []
        if all(c in h for c in cols):
            return t
    return None


def cell(header: list[str], cells: list[str], name: str) -> str:
    if name in header:
        i = header.index(name)
        return cells[i].strip() if i < len(cells) else ""
    return ""


def key(s: str) -> tuple:
    try:
        return tuple(int(x) for x in s.split("."))
    except ValueError:
        return (999,)


def steps_of(root: Path) -> list[Path]:
    out = []
    for p in root.iterdir():
        if p.is_dir() and re.fullmatch(r"\d+\.\d+", p.name) and any(p.glob("D-1-1-*.md")):
            out.append(p)
    return sorted(out, key=lambda p: key(p.name))


def resolve(path_text: str) -> Path:
    p = Path(path_text.strip().strip("`"))
    return p if p.is_absolute() else REPO / p


def check_no_reuse(step: Path, root: Path, pred: dict, fs: list[str]) -> None:
    p = next(step.glob(pred.get("file_glob", "D-1-1-*.md")), None)
    if not p:
        return
    t = find_table(read_text(p), pred["table_header"])
    if not t:
        return
    seen: dict[str, str] = {}
    for d in steps_of(root):
        if key(d.name) >= key(step.name):
            continue
        q = next(d.glob("D-1-1-*.md"), None)
        if not q:
            continue
        tt = find_table(read_text(q), pred["table_header"])
        if not tt:
            continue
        for _, cells in tt["rows"]:
            quote = cell(tt["header"], cells, "原文引句")
            if quote:
                seen[quote] = d.name
    for ln, cells in t["rows"]:
        quote = cell(t["header"], cells, "原文引句")
        if quote and quote in seen:
            joined = " ".join(cells)
            if not any(w in joined for w in pred.get("pointer_words", [])):
                fs.append(f"读据/不重复：第 {ln} 行引句已在 {seen[quote]} 用过，且未写指针")


def check_one_per(step: Path, pred: dict, fs: list[str]) -> None:
    p = next(step.glob("D-1-1-*.md"), None)
    if not p:
        return
    t = find_table(read_text(p), pred["table_header"])
    if not t:
        return
    inv_root = REPO / pred["inventory_root"]
    exclude_parts = pred.get("exclude_parts") or []
    inv = [x for x in inv_root.rglob(pred.get("inventory_glob", "*.md"))
           if x.name not in pred.get("exclude_names", [])
           and not any(part in x.parts for part in exclude_parts)]
    if len(t["rows"]) < len(inv):
        fs.append(f"点检表/一行一份：表 {len(t['rows'])} 行，库 {len(inv)} 份，缺 {len(inv) - len(t['rows'])} 份")
    for ln, cells in t["rows"]:
        name = cell(t["header"], cells, pred["name_column"])
        for w in pred.get("forbid_name_words", []):
            if w in name:
                fs.append(f"点检表/一行一份：第 {ln} 行名称「{name}」含并表词「{w}」")
                break


def check_path_is_file(step: Path, pred: dict, fs: list[str]) -> None:
    p = next(step.glob("D-1-1-*.md"), None)
    if not p:
        return
    t = find_table(read_text(p), pred["table_header"])
    if not t:
        return
    for ln, cells in t["rows"]:
        path = cell(t["header"], cells, pred["path_column"])
        if path and not resolve(path).is_file():
            fs.append(f"点检表/件在：第 {ln} 行路径打不开或不是文件：{path}")


def check_status_source(step: Path, pred: dict, fs: list[str]) -> None:
    p = next(step.glob("D-1-1-*.md"), None)
    if not p:
        return
    t = find_table(read_text(p), pred["table_header"])
    if not t:
        return
    header = t["header"]
    tier_col = pred.get("tier_column", "判定档次")
    if tier_col not in header:
        tier_col = pred.get("tier_column_alt", "判定")
    source_col = pred.get("source_column", "状态来源")
    base = pred.get("base_tier", "底本")
    if source_col not in header:
        # 旧表没有状态来源列：按旧版放行；新表由规格补列后逐行核。
        return
    for ln, cells in t["rows"]:
        if cell(header, cells, tier_col) != base:
            continue
        if not cell(header, cells, source_col):
            fs.append(f"点检表/状态来源：第 {ln} 行判{base}但未写状态来源")


def check_filled(step: Path, pred: dict, fs: list[str]) -> None:
    p = step / "读者回执.md"
    if not p.is_file():
        fs.append("读者回执/人签：缺读者回执.md")
        return
    text = read_text(p)
    bad = [w for w in pred.get("forbid_words", []) if w in text]
    if not bad:
        return
    waiver = step / pred.get("waiver_file", "读者豁免.md")
    if waiver.is_file() and any(w in read_text(waiver) for w in pred.get("approve_words", [])):
        return
    fs.append(f"读者回执/人签：仍有待填词 {'、'.join(bad)}，且无签过字的豁免")


def check_sections(step: Path, pred: dict, fs: list[str]) -> None:
    globs = pred.get("file_globs") or [pred.get("file_glob", "*审查回执.md")]
    files = []
    for g in globs:
        files.extend(step.glob(g))
    if not files:
        fs.append("审查回执/格式：缺审查回执")
        return
    for p in files:
        text = read_text(p)
        missing = [s for s in pred["required"] if s not in text]
        if missing:
            fs.append(f"审查回执/格式：{p.name} 缺 {'、'.join(missing)}")


def check_watch_not_pending(step: Path, root: Path, pred: dict, fs: list[str]) -> None:
    w = pred.get("watch") or {}
    wstep = root / str(w.get("step", ""))
    if not wstep.is_dir():
        fs.append(f"次序/回填：watch 步不存在：{w.get('step')}")
        return
    p = next(wstep.glob(w.get("file_glob", "D-1-1-*.md")), None)
    if not p:
        return
    t = find_table(read_text(p), w["table_header"])
    if not t:
        return
    for ln, cells in t["rows"]:
        if cell(t["header"], cells, w["row_column"]) != w["row_value"]:
            continue
        v = cell(t["header"], cells, w["value_column"])
        bad = [x for x in w.get("forbid_words", []) if x in v]
        if bad:
            fs.append(
                f"次序/回填：{w.get('step')} 的「{w['row_value']}」仍含 "
                f"{'、'.join(bad)}：{v[:40]}")


def check_enum(step: Path, pred: dict, fs: list[str]) -> None:
    p = next(step.glob("D-1-1-*.md"), None)
    if not p:
        return
    t = find_table(read_text(p), pred["table_header"])
    if not t:
        return
    allowed = set(pred["values"])
    for ln, cells in t["rows"]:
        v = cell(t["header"], cells, pred["column"])
        base = v.split()[0] if v else v
        if base and base not in allowed:
            fs.append(f"标题清单/格式：第 {ln} 行「{v}」不在 {'、'.join(pred['values'])} 之内")


DECL_HEADERS = (
    ["文档标识", "转换类型", "单元数", "单元表指针"],
    ["项目编号", "单元号", "转换类型", "输入", "转换规则或判据",
     "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
    ["文档标识", "转换类型", "单元数", "单元表指针", "项目编号", "单元号",
     "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据",
     "责任与状态", "组合与理由"],
)


def declaration_ok(path: Path, declaration: str) -> bool:
    text = read_text(path)
    if "工具渲染" in (declaration or ""):
        return any(k in text for k in ("D-0-1", "工具渲染", "转换单元声明"))
    for t in parse_tables(text):
        if t.get("header") in DECL_HEADERS:
            return True
    return False


def check_declarations(step: Path, reg: dict) -> list[str]:
    """承重件按表C-5 的声明落点补核 D-0-1 节或工具渲染说明。"""
    fs: list[str] = []
    names = list(reg.get("always") or [])
    names.extend((reg.get("steps") or {}).get(step.name, []))
    for name in dict.fromkeys(names):
        typ = (reg.get("types") or {}).get(name)
        if not typ:
            continue
        decl = typ.get("declaration")
        if not decl:
            continue
        globs = []
        if typ.get("file_glob"):
            globs.append(typ["file_glob"])
        globs += list(typ.get("file_globs") or [])
        for g in globs:
            for p in sorted(step.glob(g)):
                if not declaration_ok(p, decl):
                    fs.append(f"承重件/声明：{p.name} 缺 D-0-1 转换单元声明节（{name}）")
    return fs


CHECKERS = {
    "no_reuse": lambda step, root, pred, fs: check_no_reuse(step, root, pred, fs),
    "one_per": lambda step, root, pred, fs: check_one_per(step, pred, fs),
    "path_is_file": lambda step, root, pred, fs: check_path_is_file(step, pred, fs),
    "status_source": lambda step, root, pred, fs: check_status_source(step, pred, fs),
    "filled": lambda step, root, pred, fs: check_filled(step, pred, fs),
    "sections": lambda step, root, pred, fs: check_sections(step, pred, fs),
    "enum": lambda step, root, pred, fs: check_enum(step, pred, fs),
    "watch_not_pending": lambda step, root, pred, fs: check_watch_not_pending(step, root, pred, fs),
}


def check_step(step: Path, root: Path, reg: dict) -> list[str]:
    fs: list[str] = []
    names = list(reg.get("always") or [])
    names.extend((reg.get("steps") or {}).get(step.name, []))
    for name in dict.fromkeys(names):
        typ = (reg.get("types") or {}).get(name)
        if not typ:
            fs.append(f"承重件/登记：类型「{name}」未登记")
            continue
        for pred in typ.get("predicates") or []:
            fn = CHECKERS.get(pred.get("kind"))
            if not fn:
                fs.append(f"承重件/登记：{name} 的谓词「{pred.get('kind')}」未实现")
                continue
            merged = dict(pred)
            for k in ("file_glob", "file_globs"):
                if typ.get(k):
                    merged.setdefault(k, typ[k])
            fn(step, root, merged, fs)
    return fs


def resolve_clause_mode(arg: str, root: Path, profile: str = "") -> str:
    """auto：批次状态优先，其次档型；两处都没写按 strict。"""
    if arg != "auto":
        return arg
    p = root / "批次状态.json"
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            d = {}
        v = str(d.get("clause_check") or "").strip()
        if v in ("strict", "warn", "off"):
            return v
        profile = profile or str(d.get("profile") or "")
    if profile:
        try:
            prof = load_profile(profile)
            v = str(prof.get("clause_check") or "").strip()
            if v in ("strict", "warn", "off"):
                return v
        except Exception:
            pass
    return "strict"


def _main_承重件核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--only-coverage", action="store_true",
                    help="只核规则、审查规则、写作提示词与审核依据，不核承重件")
    ap.add_argument("--clause-mode", choices=["auto", "strict", "warn", "off"],
                    default="auto")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    mode = resolve_clause_mode(args.clause_mode, root, args.profile)
    try:
        prof = load_profile(args.profile) if args.profile else load_profile()
        new_gate = bool(prof.get("read_before_write"))
    except Exception:
        new_gate = False
    if args.only_coverage:
        if not args.step_dir:
            print("--only-coverage 须给 --step-dir")
            return 2
        step = Path(args.step_dir).resolve()
        fs: list[str] = []
        ws: list[str] = []
        checks = [lambda: check_rule_coverage(step, root, mode),
                  lambda: check_review_coverage(step, root, mode),
                  lambda: check_audit_basis(step, root, mode, bind=new_gate)]
        if new_gate:
            checks.append(lambda: check_writing_prompt(step, root, mode))
            checks.append(lambda: check_input_sources(step, root, mode))
        for fn in checks:
            afs, aws = fn()
            fs += afs
            ws += aws
        print(f"步 {step.name}：只核覆盖，FAIL {len(fs)}，WARN {len(ws)}")
        for x in fs:
            print(f"  [FAIL] {x}")
        for x in ws:
            print(f"  [WARN] {x}")
        return 1 if fs else 0
    try:
        reg = load_reg()
    except Exception as exc:
        print(f"承重件类型登记读不了：{exc}")
        return 2
    if args.step_dir:
        steps = [Path(args.step_dir).resolve()]
    else:
        steps = steps_of(root)
    total = 0
    warns = 0
    for step in steps:
        fs = check_step(step, root, reg)
        fs += check_declarations(step, reg)
        cfs, cws = check_rule_coverage(step, root, mode)
        afs, aws = check_audit_basis(step, root, mode, bind=new_gate)
        rfs, rws = check_review_coverage(step, root, mode)
        wfs, wws = check_writing_prompt(step, root, mode) if new_gate else ([], [])
        ifs, iws = check_input_sources(step, root, mode) if new_gate else ([], [])
        fs += cfs + afs + rfs + wfs + ifs
        ws = cws + aws + rws + wws + iws
        if fs or ws:
            print(f"步 {step.name}：FAIL {len(fs)}，WARN {len(ws)}")
            for x in fs:
                print(f"  [FAIL] {x}")
            for x in ws:
                print(f"  [WARN] {x}")
            total += len(fs)
            warns += len(ws)
        else:
            print(f"步 {step.name}：通过")
    print(f"合计 {len(steps)} 步，FAIL {total}，WARN {warns}")
    return 1 if total else 0


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402
from 核查共用 import cells_emphasis as cells  # noqa: E402

HAN = re.compile(r"[一-鿿]")
SENT_END = "。！？；"
DEFAULT_MARKER = r"\[(S\d+)\s*(§[0-9][0-9.]*)[^\]]*\]"
DEFAULT_READING = r"(?:本报告读法|本篇读法|项目读法|本报告认为)"
TABLE_COL = "定稿句子"
APP_ID = "论断编号"
APP_SECTION = "论断所在节"
APP_SOURCE = "来源编号"
APP_CLAUSE = "条款或页码"


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def find_col(header: list[str], name: str) -> int:
    for i, h in enumerate(header):
        if name in h:
            return i
    return -1


def cell_承重句(row: list[str], idx: int) -> str:
    return row[idx].strip() if 0 <= idx < len(row) else ""


def load_table(path: Path, col: str) -> tuple[list[str], list[list[str]], int]:
    tables = parse_tables(read_text(path))
    for t in tables:
        i = find_col(t["header"], col)
        if i >= 0:
            return t["header"], [r for _, r in t["rows"]], i
    raise ValueError(f"找不到含「{col}」列的表：{path}")


class Doc:
    """正文与去空白索引，供逐字定位。"""

    def __init__(self, text: str):
        self.text = text
        self.map: list[int] = []
        buf: list[str] = []
        for i, ch in enumerate(text):
            if not ch.isspace():
                buf.append(ch)
                self.map.append(i)
        self.flat = "".join(buf)

    def find(self, sentence: str) -> list[int]:
        key = norm(sentence)
        if not key:
            return []
        out = []
        start = 0
        while True:
            j = self.flat.find(key, start)
            if j < 0:
                break
            tail = j + len(key)
            out.append(self.map[tail - 1] + 1 if tail else 0)
            start = j + 1
        return out

    def line_no(self, pos: int) -> int:
        return self.text.count("\n", 0, pos) + 1

    def tail(self, pos: int, n: int = 120) -> str:
        end = self.text.find("\n", pos)
        if end < 0:
            end = len(self.text)
        chunk = self.text[pos:end]
        if len(chunk) < 20:
            nxt = self.text.find("\n", end + 1)
            if nxt > end:
                chunk += "\n" + self.text[end + 1:nxt]
        return chunk[:n]


def find_table_承重句(doc_text: str) -> dict | None:
    for t in parse_tables(doc_text):
        if find_col(t["header"], APP_SOURCE) >= 0 and find_col(t["header"], APP_SECTION) >= 0:
            return t
    return None


def marker_pairs(text: str, pattern: re.Pattern) -> list[tuple[str, str, int]]:
    out = []
    for m in pattern.finditer(text):
        if m.lastindex and m.lastindex >= 2:
            src, clause = m.group(1), m.group(2)
        else:
            src, clause = m.group(1), ""
        out.append((src, clause, m.start()))
    return out


def row_matches(row: dict, src: str, clause: str = "") -> bool:
    if row["id"] != norm(src):
        return False
    if not clause or not row["clause"]:
        return True
    a, b = norm(clause), row["clause"]
    return a in b or b in a


def section_ok(doc_text: str, section: str) -> bool:
    s = section.strip()
    m = re.match(r"(\d+(?:\.\d+)*)", s)
    if not m:
        return False
    num = re.escape(m.group(1))
    return re.search(rf"^#{{1,6}}\s*{num}(?![\d.])", doc_text, re.M) is not None


def _main_承重句签收() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--doc", required=True)
    ap.add_argument("--appendix", default="")
    ap.add_argument("--marker-regex", default=DEFAULT_MARKER)
    ap.add_argument("--reading-regex", default=DEFAULT_READING)
    ap.add_argument("--reason-min", type=int, default=10)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    try:
        table_path = Path(a.table)
        doc_path = Path(a.doc)
        if not table_path.is_file() or not doc_path.is_file():
            print("用法错误：table 或 doc 不是文件")
            return 2
        header, rows, col = load_table(table_path, TABLE_COL)
        doc_text = read_text(doc_path)
        doc = Doc(doc_text)
        marker = re.compile(a.marker_regex)
        reading = re.compile(a.reading_regex)
    except (ValueError, re.error) as exc:
        print(f"用法或读取错误：{exc}")
        return 2

    findings: list[str] = []
    sentences = []
    for idx, r in enumerate(rows, 1):
        s = cell_承重句(r, col)
        if s:
            sentences.append((s, idx))
    if not sentences:
        print("用法错误：承重句表没有定稿句子")
        return 2

    # T1/T2
    positions: dict[str, list[int]] = {}
    for s, row_no in sentences:
        hits = doc.find(s)
        if not hits:
            findings.append(f"T1 正文缺句 | 表第 {row_no} 行 | {s[:36]}")
            continue
        positions[s] = hits
        ok = False
        for pos in hits:
            tail = doc.tail(pos)
            if marker.search(tail) or reading.search(tail):
                ok = True
                break
        if not ok:
            findings.append(
                f"T2 未标 | 正文第 {doc.line_no(hits[0])} 行 | {s[:36]}")

    # 附录
    app_table = None
    if a.appendix:
        try:
            h, rs, _ = load_table(Path(a.appendix), APP_SOURCE)
            app_table = {"header": h, "rows": [(0, r) for r in rs]}
        except ValueError as exc:
            print(f"用法或读取错误：{exc}")
            return 2
    else:
        app_table = find_table_承重句(doc_text)
    if app_table is None:
        print("用法或读取错误：找不到附录对照表（需来源编号与论断所在节两列）")
        return 2

    h = app_table["header"]
    i_id, i_sec = find_col(h, APP_SOURCE), find_col(h, APP_SECTION)
    i_clause = find_col(h, APP_CLAUSE)
    app_rows = []
    for row_no, r in app_table["rows"]:
        app_rows.append({
            "line": row_no,
            "id": norm(cell_承重句(r, i_id)),
            "sec": cell_承重句(r, i_sec),
            "clause": norm(cell_承重句(r, i_clause)),
        })

    # T3
    markers = marker_pairs(doc_text, marker)
    for src, clause, pos in markers:
        if not any(row_matches(r, src, clause) for r in app_rows):
            findings.append(
                f"T3 附录缺行 | 正文第 {doc.line_no(pos)} 行 | {src} {clause}")

    # T4
    for r in app_rows:
        if not r["sec"]:
            findings.append(f"T4 附录节次空 | 附录表行 {r['line']}")
            continue
        if not section_ok(doc_text, r["sec"]):
            findings.append(f"T4 附录节次指空 | 附录表行 {r['line']} | {r['sec']}")
        if not any(row_matches(r, src, clause) for src, clause, _ in markers):
            findings.append(f"T4 附录指不到标记 | 附录表行 {r['line']} | {r['id']}")

    # T5
    for m in reading.finditer(doc_text):
        after = doc_text[m.end():m.end() + 160]
        for mark in SENT_END:
            after = after.split(mark)[0]
        reason = after
        if len(HAN.findall(reason)) < a.reason_min:
            findings.append(
                f"T5 读法无理由 | 正文第 {doc.line_no(m.start())} 行 | {m.group(0)}")

    print(f"承重句 {len(sentences)}；附录行 {len(app_rows)}；标记 {len(markers)}；发现 {len(findings)}")
    if findings:
        for f in findings:
            print(f)
        return 1
    if a.report:
        print("五项全过")
    return 0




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
        print("用法：05-证据核对.py <子命令> [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    table = {
        "承重件核对": _main_承重件核对,
        "承重句签收": _main_承重句签收,
    }
    fn = table.get(sub)
    if fn is None:
        print(f"未知子命令：{sub}")
        return 2
    return _run_argv(fn, rest)


if __name__ == "__main__":
    sys.exit(main())
