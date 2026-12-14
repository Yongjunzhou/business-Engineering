#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""承重件核对：按表C-5 的类型与谓词，查本步或全批的承重件。

用法：
    python 33-承重件核对.py --task-root <任务根> --step-dir <步目录>
    python 33-承重件核对.py --task-root <任务根>

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    find_process_doc, load_profile, parse_tables, read_text,
)

REPO = Path(__file__).resolve().parents[4]
REG = REPO / "00-文档编制工具/05-执行纪律/03-判据参数/06-承重件类型/01-承重件类型.json"
RULES = REPO / "00-文档编制工具/05-执行纪律/03-判据参数/09-规则归属/01-规则归属.json"


def required_rules(step: str) -> list[dict]:
    if not RULES.is_file():
        return []
    try:
        d = json.loads(RULES.read_text(encoding="utf-8"))
    except Exception:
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
    by_file: dict[str, list[dict]] = {}
    for r in read_rows(d1):
        if not r["read_id"]:
            continue
        by_file.setdefault(Path(r["file"]).name, []).append(r)
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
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


def check_review_coverage(step: Path, mode: str = "strict") -> tuple[list[str], list[str]]:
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
    by_file: dict[str, list[dict]] = {}
    for r in read_rows(d1):
        if r["read_id"]:
            by_file.setdefault(Path(r["file"]).name, []).append(r)
    fs: list[str] = []
    ws: list[str] = []
    sev = fs if mode == "strict" else ws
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


AUDIT_COLS = ("过程文档", "审核依据", "要求内容", "读据位置", "合例说明", "反例说明")


def check_audit_basis(step: Path, mode: str = "strict") -> tuple[list[str], list[str]]:
    """D-1-1 的过程文档审核依据表：表在、六列有值、审核依据写条款。"""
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
    if not t["rows"]:
        sev.append("过程文档审核依据表无行")
    for ln, row in t["rows"]:
        for col in AUDIT_COLS:
            if col not in h:
                continue
            i = h.index(col)
            v = row[i].strip() if i < len(row) else ""
            if not v:
                sev.append(f"过程文档审核依据第 {ln} 行「{col}」为空")
        if "审核依据" in h:
            i = h.index("审核依据")
            v = row[i].strip() if i < len(row) else ""
            if v and not CLAUSE_ANY.search(v):
                sev.append(f"过程文档审核依据第 {ln} 行审核依据未写条款：{v}")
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--clause-mode", choices=["auto", "strict", "warn", "off"],
                    default="auto")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    try:
        reg = load_reg()
    except Exception as exc:
        print(f"承重件类型登记读不了：{exc}")
        return 2
    mode = resolve_clause_mode(args.clause_mode, root, args.profile)
    if args.step_dir:
        steps = [Path(args.step_dir).resolve()]
    else:
        steps = steps_of(root)
    total = 0
    warns = 0
    for step in steps:
        fs = check_step(step, root, reg)
        cfs, cws = check_rule_coverage(step, root, mode)
        afs, aws = check_audit_basis(step, mode)
        rfs, rws = check_review_coverage(step, mode)
        fs += cfs + afs + rfs
        ws = cws + aws + rws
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


if __name__ == "__main__":
    sys.exit(main())
