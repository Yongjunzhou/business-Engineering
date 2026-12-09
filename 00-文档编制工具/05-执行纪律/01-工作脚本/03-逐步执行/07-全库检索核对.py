#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全库检索核对：把旧题、旧数、旧说法在全库搜一遍，逐处对处置表。

判据：00 号 6.6.3 五个位置扫旧题，逐处判定；6.1 全库引用；5.8 记录核对。
脚本只负责搜全与对账，不判某一处该不该改。处置表一行一处，写路径、行号与处置；
搜到而没有写处置的，判为没有清理干净。

用法：
    python 07-全库检索核对.py --term <词> [--term <词>] --root <仓库根>
        [--register <处置表.md>] [--exclude <片段>] [--include-work] [--json]

退出码：0 无未登记命中；1 有未登记命中；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import split_cells, tables  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
SUFFIXES = {
    ".md", ".py", ".json", ".jsonl", ".js", ".ts", ".tsx", ".sh",
    ".txt", ".yml", ".yaml", ".html", ".css", ".csv",
}
EXCLUDE = {".git", "__pycache__", "node_modules", ".venv", "归档", "作废"}
DEFAULT_WORK = ".ai-agent/work"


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


def main() -> int:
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


if __name__ == "__main__":
    sys.exit(main())
