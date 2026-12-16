#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""十项台账核对：六本现行加一本状态件与三本登记。

用法：python 03-台账核对.py --task-root <根>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import Ledger, ensure_utf8  # noqa: E402

LEDGERS = [
    ("运行台账", "五查运行台账.jsonl"),
    ("取证事件", "取证事件.jsonl"),
    ("红牌台账", "红牌台账.jsonl"),
    ("开关台账", "开关台账.jsonl"),
    ("步骤进度", "步骤进度.json"),
    ("子代理台账", "子代理台账.jsonl"),
    ("工作项状态", "工作项状态.json"),
    ("文档登记", "文档登记.jsonl"),
    ("提交历史", "提交历史.jsonl"),
    ("快照索引", "快照索引.jsonl"),
]


def find(task_root: Path, name: str) -> Path:
    for base in (task_root, task_root / "共享区"):
        p = base / name
        if p.is_file():
            return p
    return task_root / name


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    rows, bad = [], 0
    for label, name in LEDGERS:
        p = find(root, name)
        ok = p.is_file()
        detail = "在" if ok else "缺"
        if ok and name.endswith(".jsonl"):
            try:
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip():
                        json.loads(line)
                errs = Ledger(p).verify()
                if errs:
                    ok, detail = False, f"哈希链断 {len(errs)} 处"
            except Exception:
                ok, detail = False, "链上有非 JSON"
        if not ok:
            bad += 1
        rows.append((label, name, detail))
    print("| 台账 | 文件 | 判定 |")
    print("|---|---|---|")
    for label, name, detail in rows:
        print(f"| {label} | {name} | {detail} |")
    print(f"\n十项台账：{len(rows)}；不过 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
