#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表结构核对：按规格文件核章节、表头、行数、空单元、枚举值与列表条数。

判据是规格文件写明的形状，不是脚本另立的规则。只判结构，不判内容。
规格见 03-判据参数/01-规格数据/；一件产出有多张表的，一次核完。

用法：
    python 05-表结构核对.py --spec <规格.json> --base <工作现场> [--json]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Table, find_heading, heading_level, section_range, tables, tables_in,
)

NUM_PREFIX = re.compile(r"^\s*(?:\d+[.、．)]|[-*+])\s*")


def cell(row: list[str], header: list[str], name: str) -> str:
    for i, h in enumerate(header):
        if h == name:
            return row[i].strip() if i < len(row) else ""
    return ""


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print(f"规格不存在：{spec_path}")
        return 2
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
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


if __name__ == "__main__":
    sys.exit(main())
