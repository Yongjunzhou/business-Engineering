#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事实句表核对：断言行有没有源，引句在不在行段，指纹对不对，读据有没有对应行。

事实句表与读据表两处都认。事实句表的表头用「路径／行号／引句或检索记录」，
读据表用「文件路径／读到行号／原文引句」；本脚本按列名别名取，不要求两处同名。
缺件断言只填检索记录、不填引句的，按检索记录核。

用法：
    python 06-事实句表核对.py <含事实句表或读据表的md> [--reading <阅读记录.md>]
        [--ledger <取证事件.jsonl>] [--root <仓库根>] [--report]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import parse_ranges, read_text  # noqa: E402
from 脚本底座 import Table, tables  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SKIP = {"", "—", "-", "无", "对话", "对话提示词", "空"}


def get(t: Table, row: list[str], *names: str) -> str:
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


def resolve(path_text: str, md_dir: Path, root: Path) -> Path | None:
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


def check_row(t: Table, row: list[str], md_dir: Path, root: Path):
    path_text = get(t, row, "文件路径", "路径")
    spec = get(t, row, "读到行号", "行号")
    fp = get(t, row, "指纹前八位", "指纹")
    quote, retrieval = quote_and_retrieval(t, row)
    quote = quote.strip("「」“”\"' ")

    if not quote and retrieval:
        return "PASS", "缺件断言按检索记录核"
    if path_text in SKIP:
        return "SKIP", "非文件行"
    if not quote:
        return "FAIL", "引句为空且无检索记录"

    path = resolve(path_text, md_dir, root)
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
    return "FAIL", f"引句不在 {ranges[0][0]}—{ranges[0][1]}"


def main() -> int:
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
            status, detail = check_row(t, row, md.parent, root)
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
                p = resolve(get(t, row, "文件路径"), rp.parent, root)
                ranges = parse_ranges(get(t, row, "读到行号"))
                if p and ranges:
                    keys.add((str(p.resolve()).lower(), ranges[0]))
            missing = 0
            for t in fts:
                for ln, row in t.rows:
                    p = resolve(get(t, row, "文件路径", "路径"), md.parent, root)
                    ranges = parse_ranges(get(t, row, "读到行号", "行号"))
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
            ids = set()
            for line in lp.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if d.get("read_id"):
                    ids.add(d["read_id"])
            seen = set()
            for t in tables(lines):
                if not is_read_table(t):
                    continue
                for ln, row in t.rows:
                    rid = get(t, row, "read_id")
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


if __name__ == "__main__":
    sys.exit(main())
