#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""断言核对：核产出稿的「断言与引句」表。

表头三列：claim、断言、read_id。claim 形如 4.2-C01，节号加 C 加两位序号。
核四样：节在、表在、claim 合法且唯一、read_id 在读据里有记录。

用法：
    python 70-断言核对.py <产出稿> [--section 断言与引句]
        [--ledger 取证事件.jsonl] [--json]
退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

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


def main() -> int:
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
            for line in read_text(ledger).splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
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


if __name__ == "__main__":
    sys.exit(main())
