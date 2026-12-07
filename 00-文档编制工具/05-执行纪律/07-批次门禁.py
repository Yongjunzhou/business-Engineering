#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次门禁：卡齐、步齐、五查过、审查过、抽检签过、无红牌，才出通行证。

用法：
    python 07-批次门禁.py --task-root <任务根> --batch <批次> \
        [--manifest 步清单.json] [--mode strict|legacy]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    Ledger, ensure_utf8, find_task_root, load_profile,
)


def manifest_steps(root: Path, manifest: str, profile: dict) -> list[str]:
    if manifest:
        data = json.loads(Path(manifest).read_text(encoding="utf-8"))
        return [str(x) for x in data.get("steps", [])]

    cfg = profile.get("manifest", {})
    table = root / cfg.get("file", "执行总表.md")
    if table.is_file():
        steps = []
        pattern = cfg.get("step_regex", r"\|\s*第\d+关\s*\|\s*([0-9]+\.[0-9]+)\s*\|")
        for line in table.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(pattern, line)
            if m:
                steps.append(m.group(1))
        if steps:
            return sorted(set(steps), key=lambda s: [int(x) for x in s.split(".")])

    return sorted({
        p.parent.name for p in root.rglob(profile["steps"]["discover"])
    }, key=lambda s: [int(x) for x in s.split(".")] if re.match(r"^\d+\.\d+$", s) else [999])


def step_pass(records: list[dict], step: str, roles: set[str]) -> str | None:
    for r in reversed(records):
        if r.get("role") not in roles:
            continue
        info = (r.get("steps") or {}).get(step)
        if info and info.get("pass"):
            return r.get("run_id")
    return None


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    args = ap.parse_args()

    profile = load_profile(args.profile)

    root = Path(args.task_root).resolve()
    if not root.is_dir():
        root = find_task_root(root)

    steps = manifest_steps(root, args.manifest, profile)
    if not steps:
        print("找不到步清单")
        return 2

    records = Ledger(root / "五查运行台账.jsonl").load()
    errors = Ledger(root / "五查运行台账.jsonl").verify()
    problems: list[str] = []
    rows = []

    for s in steps:
        w = step_pass(records, s, {"writer", "auto"})
        r = step_pass(records, s, {"reviewer"})
        rows.append((s, w or "—", r or "—"))
        if not w:
            problems.append(f"{s} 无主笔五查通过记录")
        if not r:
            problems.append(f"{s} 无独立审查通过记录")

    if errors:
        problems.append(f"运行台账哈希链断开 {len(errors)} 处")

    red = Ledger(root / "红牌台账.jsonl")
    issued = {x["card_id"]: x for x in red.load() if x.get("event") == "issue"}
    closed = {x["card_id"] for x in red.load() if x.get("event") == "close"}
    open_cards = [x for cid, x in issued.items() if cid not in closed]
    if open_cards:
        problems.append(f"有未闭合红牌 {len(open_cards)} 张")

    samples = root / "抽检单" / "抽检名单.md"
    ledger = root / "人工抽检台账.md"
    if args.mode == "strict":
        if not samples.is_file():
            problems.append("未出抽检名单")
        elif not ledger.is_file():
            problems.append("抽检名单在，人工抽检台账不在")
        else:
            text = ledger.read_text(encoding="utf-8", errors="replace")
            if "不过" in text:
                problems.append("人工抽检有「不过」")

    state_p = root / "批次状态.json"
    required = False
    if state_p.is_file():
        try:
            required = bool(json.loads(state_p.read_text(encoding="utf-8"))
                            .get("semantic_review_required"))
        except Exception:
            pass
    receipts = sorted(root.rglob("语义审查回执.md"))
    if required and not receipts:
        problems.append("要求语义审查，但没有回执")
    checker = Path(__file__).resolve().parent / "11-审查回执核对.py"
    for rp in receipts:
        rr = subprocess.run(
            [sys.executable, str(checker), str(rp), "--task-root", str(root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        if rr.returncode != 0:
            problems.append(f"语义审查回执未过：{rp.relative_to(root)}")

    if problems:
        print("门禁未通过：")
        for p in problems:
            print("  - " + p)
        return 1

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    body = [
        f"# 批次通行证",
        "",
        f"批次 {args.batch}｜步数 {len(steps)}｜通过时间 {now}｜模式 {args.mode}",
        "",
        "| 步 | 主笔 run | 审查 run |",
        "|---|---|---|",
    ]
    body += [f"| {s} | {w} | {r} |" for s, w, r in rows]
    (root / "通行证.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"门禁通过，通行证 {root / '通行证.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
