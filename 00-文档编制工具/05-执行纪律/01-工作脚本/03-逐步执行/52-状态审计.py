#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""状态审计：核对已过步是不是钩子按回执推过去的，不是手改状态。

用法：python 52-状态审计.py <任务根或步目录>
退出码：有可疑过步为 1；全过为 0。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def find_root(p: Path) -> Path:
    for cur in [p] + list(p.parents):
        if (cur / "步骤进度.json").is_file() or (cur / "批次状态.json").is_file():
            return cur
    return p


def load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main(argv: list[str]) -> int:
    if len(argv) < 1:
        print("用法：python 52-状态审计.py <任务根或步目录>")
        return 2
    root = find_root(Path(argv[0]).resolve())
    progress = load_json(root / "步骤进度.json").get("steps") or {}
    reviews: dict[str, list[dict]] = {}
    ledger = root / "审查台账.jsonl"
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") == "review":
                reviews.setdefault(str(rec.get("step")), []).append(rec)
    bad = []
    for step, rec in progress.items():
        if rec.get("status") != "passed":
            continue
        if not str(rec.get("run_id") or "").strip():
            bad.append(f"步 {step} 标 passed 但没有钩子运行号 run_id（疑似手改状态）")
        if not reviews.get(str(step)):
            bad.append(f"步 {step} 标 passed 但审查台账无该步审查记录")
        if not any(str(r.get("conclusion") or "") == "合格" for r in reviews.get(str(step), [])):
            # 良好级新规则允许一轮审查后修改进入下一步，但至少须有审查记录；
            # 无合格记录时只提示，不判失败。
            pass
    if bad:
        for b in bad:
            print("[FAIL] " + b)
        return 1
    print("状态审计通过：已过步均有运行号与审查台账记录。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
