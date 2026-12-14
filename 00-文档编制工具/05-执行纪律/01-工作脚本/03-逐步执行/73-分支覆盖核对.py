#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分支覆盖核对：计划里的每个分支都有代码位置与用例，用例在回归目录里存在。

用法：
    python 73-分支覆盖核对.py --task-root <任务根> --step-dir <步目录> --step <步号> \
        [--tests <回归目录>]

退出码：0 覆盖齐；1 缺分支、缺用例或分支表缺。
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TOOL_DIR / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, find_table, parse_tables, read_text,
    resolve_location, row_get,
)

BRANCHES = tuple(x for x in (
    ast.If, ast.For, ast.While, ast.Try, ast.ExceptHandler,
    getattr(ast, "Match", None),
) if x is not None)


def planned_files(plan: Path, step_dir: Path, root: Path) -> list[Path]:
    t = find_table(parse_tables(read_text(plan)), "产出文档")
    if not t:
        return []
    out = []
    for _, cells in t["rows"]:
        raw = row_get(cells, t["header"], "产出文档")
        for v in re.split(r"[、，;；]", raw):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            p = Path(loc["path"]).resolve() if loc else (root / v).resolve()
            if p.suffix.lower() == ".py" and p.is_file():
                out.append(p)
    return out


def branch_rows(plan: Path) -> list[dict]:
    t = find_table(parse_tables(read_text(plan)), "代码位置")
    if not t:
        return []
    out = []
    for _, cells in t["rows"]:
        loc = row_get(cells, t["header"], "代码位置").strip().strip("`")
        case = row_get(cells, t["header"], "用例").strip()
        m = re.match(r"(.+?):(\d+)(?:\s*-\s*(\d+))?$", loc)
        if not m:
            out.append({"raw": loc, "file": "", "start": 0, "end": 0, "case": case})
            continue
        out.append({
            "raw": loc, "file": Path(m.group(1).strip()).name,
            "start": int(m.group(2)),
            "end": int(m.group(3) or m.group(2)),
            "case": case,
        })
    return out


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--tests", default="")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    plan = find_process_doc(step_dir, "D-1-2", args.step)
    if not plan.is_file():
        print(f"[FAIL] 缺计划：{plan}")
        return 1
    files = planned_files(plan, step_dir, root)
    rows = branch_rows(plan)
    if not files:
        print("无 Python 计划产出，分支核对跳过。")
        return 0
    if not rows:
        print("[FAIL] 计划有 Python 产出，但缺分支表：代码位置／用例")
        return 1
    tests = Path(args.tests) if args.tests else (TOOL_DIR / "06-试样回归")
    test_text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in tests.rglob("*.py")
    ) if tests.is_dir() else ""
    bad = 0
    out = []
    for p in files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except Exception as exc:
            out.append((p.name, "-", f"解析失败：{exc}"))
            bad += 1
            continue
        for node in ast.walk(tree):
            if not isinstance(node, BRANCHES):
                continue
            hit = any(r["file"] == p.name and r["start"] <= node.lineno <= r["end"]
                      for r in rows)
            if not hit:
                out.append((p.name, node.lineno, "分支未列"))
                bad += 1
    for r in rows:
        if not r["case"]:
            out.append((r["raw"], "-", "缺用例名"))
            bad += 1
        elif r["case"] not in test_text:
            out.append((r["raw"], "-", f"用例不存在：{r['case']}"))
            bad += 1
    for name, line, why in out:
        print(f"[FAIL] {name}:{line} {why}")
    print(f"分支行 {len(rows)}，计划 Python 件 {len(files)}，FAIL {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
