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
from 脚本底座 import parse_tables, read_text  # noqa: E402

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


def check_rule_coverage(step: Path, root: Path) -> list[str]:
    """本步必读规则集：每件在 D-1-1 读据里要有带 read_id 的一行，否则按未读或形状充数。"""
    rules = required_rules(step.name)
    if not rules:
        return []
    d1 = step / f"D-1-1-{step.name}.md"
    if not d1.is_file():
        return ["缺 D-1-1，本步必读规则无法核"]
    covered = set()
    for t in parse_tables(read_text(d1)):
        h = t.get("header") or []
        if "文件路径" not in h:
            continue
        pi = h.index("文件路径")
        ri = next((h.index(x) for x in h if x in ("检索记录", "read_id")), None)
        for _, row in t.get("rows") or []:
            if pi >= len(row):
                continue
            rid = row[ri].strip() if ri is not None and ri < len(row) else ""
            if rid:
                covered.add(Path(str(row[pi]).strip().strip("`")).name)
    out = []
    for r in rules:
        if Path(r["file"]).name not in covered:
            out.append(
                f"规则件未读：{r['file']}（{r['clauses']}）；"
                "D-1-1 读据缺该件 read_id，按未读或形状充数处置")
    return out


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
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
    if args.step_dir:
        steps = [Path(args.step_dir).resolve()]
    else:
        steps = steps_of(root)
    total = 0
    for step in steps:
        fs = check_step(step, root, reg)
        fs += check_rule_coverage(step, root)
        if fs:
            print(f"步 {step.name}：{len(fs)} 条")
            for x in fs:
                print(f"  [FAIL] {x}")
            total += len(fs)
        else:
            print(f"步 {step.name}：通过")
    print(f"合计 {len(steps)} 步，FAIL {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
