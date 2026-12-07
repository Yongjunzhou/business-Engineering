#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把作业指南里的步骤表解析成步骤执行清单，人工确认后冻结。

支持两种表头：
    1. SKILL 型：Step / 名称 / 职责 / 执行模式 / 产出
    2. 手册型：步号 / 步骤名称 / 动作 / 输入 / 产出 / 判据 / 证据落点

用法：
    python guide-parse.py --guide <指南路径> --profile <档型> [--out <文件>]
        [--confirm --confirmer <确认人>]

不加 --confirm 只打印，不落盘。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    ROOT, ensure_utf8, find_table, load_profile, parse_tables, read_text,
    row_get, sha8,
)


def parse_steps(guide_text: str) -> tuple[list[dict], str]:
    tables = parse_tables(guide_text)
    t = find_table(tables, "Step", "名称") or find_table(tables, "步号", "步骤名称")
    if not t:
        return [], "未找到步骤表（表头须含 Step/名称 或 步号/步骤名称）"

    steps = []
    for ln, cells in t["rows"]:
        criteria_text = ""
        if "Step" in " ".join(t["header"]):
            sid = row_get(cells, t["header"], "Step").strip()
            name = row_get(cells, t["header"], "名称").strip()
            action = row_get(cells, t["header"], "职责").strip()
            output = row_get(cells, t["header"], "产出").strip()
            inputs = []
        else:
            sid = row_get(cells, t["header"], "步号").strip()
            name = row_get(cells, t["header"], "步骤名称").strip()
            action = row_get(cells, t["header"], "动作").strip()
            output = row_get(cells, t["header"], "产出").strip()
            raw_input = row_get(cells, t["header"], "输入").strip()
            inputs = [x.strip() for x in raw_input.replace("；", ";").split(";") if x.strip()]
            criteria_text = row_get(cells, t["header"], "判据").strip()
        if not sid or not name:
            continue
        criteria = {"line": ln, "quote": name}
        if criteria_text:
            criteria["clause"] = criteria_text
        steps.append({
            "id": sid,
            "name": name,
            "action": action,
            "inputs": inputs,
            "outputs": [output] if output else [],
            "criteria": criteria,
        })
    return steps, ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--confirmer", default="")
    args = ap.parse_args()

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    profile = load_profile(args.profile)
    steps, err = parse_steps(read_text(guide))
    if err:
        print(err)
        return 1
    if not steps:
        print("步骤表没有行")
        return 1

    fp = sha8(guide)
    print(f"指南 {guide}")
    print(f"指纹 {fp}")
    print(f"步数 {len(steps)}")
    print("")
    print("| 步号 | 名称 | 动作 | 产出 | 判据 |")
    print("|---|---|---|---|---|")
    for s in steps:
        crit = s["criteria"].get("clause") or s["criteria"]["line"]
        print(f"| {s['id']} | {s['name']} | {s['action']} | "
              f"{'；'.join(s['outputs'])} | {crit} |")

    if not args.confirm:
        print("\n未加 --confirm，只打印，不落盘。")
        return 0

    manifest = {
        "guide": {
            "path": str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide),
            "fp": fp,
            "lines": len(read_text(guide).splitlines()),
        },
        "profile": profile.get("name", args.profile),
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed_by": args.confirmer.strip(),
        "steps": steps,
    }
    out = Path(args.out) if args.out else (
        Path(__file__).resolve().parent / "manifests" / f"{guide.stem}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n步骤执行清单已冻结：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
