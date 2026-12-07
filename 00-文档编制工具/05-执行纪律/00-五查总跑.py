#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五查总跑：齐、真、咬、异、落一次跑完，出报告、落台账、给风险分。

用法：
    python 00-五查总跑.py <步目录> [--mode strict|legacy]
    python 00-五查总跑.py --root <批次根目录> [--mode strict|legacy]

退出码：有 FAIL 为 1；全部通过为 0；用法错误为 2。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, ROOT, TOOL_DIR, WARN, Ledger, ensure_utf8, find_task_root,
    load_profile, new_run_id,
)

mods: dict[str, object] = {}


def load(name: str):
    if name in mods:
        return mods[name]
    path = TOOL_DIR / name
    spec = importlib.util.spec_from_file_location(
        "check_" + name.split("-")[0], path
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mods[name] = mod
    return mod


def discover(root: Path, profile: dict) -> list[Path]:
    return sorted({p.parent for p in root.rglob(profile["steps"]["discover"])})


def run_one(step_dir: Path, ctx: dict) -> tuple[list[dict], str]:
    out: list[dict] = []
    for name in ("01-齐查.py", "02-真查.py", "03-咬查.py", "05-落查.py"):
        out.extend(load(name).run(step_dir, ctx))
    out.extend(load("04-异查.py").run(step_dir, ctx))
    return out, Path(step_dir).name


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ensure_utf8()

    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir", nargs="?")
    ap.add_argument("--root")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="legacy")
    ap.add_argument("--role", default="writer")
    ap.add_argument("--batch", default="")
    ap.add_argument("--agent", default="")
    ap.add_argument("--snapshot-dir", default="")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--no-ledger", action="store_true")
    ap.add_argument("--no-09", action="store_true")
    args = ap.parse_args()

    profile = load_profile(args.profile)

    if args.root:
        root = Path(args.root).resolve()
        steps = discover(root, profile)
        task_root = find_task_root(root)
    elif args.step_dir:
        steps = [Path(args.step_dir).resolve()]
        task_root = find_task_root(steps[0])
    else:
        ap.print_help()
        return 2

    if not steps:
        print("未找到步目录（需含 D-1-1-*.md）")
        return 2

    ledger_path = task_root / "五查运行台账.jsonl"
    ctx = {
        "mode": args.mode,
        "task_root": task_root,
        "ledger_exists": ledger_path.is_file(),
        "snapshot_dir": Path(args.snapshot_dir) if args.snapshot_dir else None,
        "run09": not args.no_09,
        "profile": profile,
    }

    by_step: dict[str, dict] = {}
    for s in steps:
        fs, step = run_one(s, ctx)
        fails = sum(1 for f in fs if f["severity"] == FAIL)
        warns = sum(1 for f in fs if f["severity"] == WARN)
        by_step[step] = {
            "pass": fails == 0,
            "fail": fails,
            "warn": warns,
            "risk": fails * 10 + warns,
            "findings": fs,
        }

    batch_fs = load("04-异查.py").run_batch(steps, ctx)
    reused = load("02-真查.py").uniqueness(steps, profile)
    for f in batch_fs + reused:
        target = f.get("step")
        if target in by_step:
            by_step[target]["findings"].append(f)
            by_step[target]["fail"] += 1 if f["severity"] == FAIL else 0
            by_step[target]["warn"] += 1 if f["severity"] == WARN else 0
            by_step[target]["risk"] = by_step[target]["fail"] * 10 + by_step[target]["warn"]
        else:
            by_step.setdefault("批次", {"pass": True, "fail": 0, "warn": 0,
                                        "risk": 0, "findings": []})
            by_step["批次"]["findings"].append(f)
            by_step["批次"]["fail"] += 1 if f["severity"] == FAIL else 0
            by_step["批次"]["warn"] += 1 if f["severity"] == WARN else 0
            by_step["批次"]["risk"] = by_step["批次"]["fail"] * 10 + by_step["批次"]["warn"]

    total_fail = sum(v["fail"] for v in by_step.values())
    total_warn = sum(v["warn"] for v in by_step.values())
    failed_steps = sum(1 for k, v in by_step.items() if k != "批次" and not v["pass"])
    run_id = new_run_id()

    report = {
        "run_id": run_id,
        "ts": datetime.now().isoformat(timespec="seconds"),
        "mode": args.mode,
        "profile": profile.get("name", args.profile),
        "batch": args.batch,
        "role": args.role,
        "agent": args.agent,
        "root": str(task_root),
        "step_dirs": {Path(s).name: str(s) for s in steps},
        "summary": {
            "steps": len([k for k in by_step if k != "批次"]),
            "failed_steps": failed_steps,
            "fail": total_fail,
            "warn": total_warn,
            "pass": total_fail == 0,
        },
        "steps": by_step,
    }

    print("== 五查总跑 ==")
    print(f"批次 {args.batch or '—'}｜模式 {args.mode}｜角色 {args.role}｜run {run_id}")
    for step in sorted(by_step):
        v = by_step[step]
        mark = "通过" if v["pass"] else "未过"
        label = "批次级" if step == "批次" else f"步 {step}"
        print(f"\n{label}  {mark}  FAIL {v['fail']} / WARN {v['warn']}")
        for f in v["findings"]:
            loc = f.get("file") or ""
            if f.get("line"):
                loc += f":{f['line']}"
            print(f"  [{f['severity']}] {f['check']} {f['rule']}：{f['detail']}"
                  + (f"  ({loc})" if loc else ""))

    print("\n批次合计："
          f"{report['summary']['steps']} 步，"
          f"FAIL {total_fail}，WARN {total_warn}，"
          f"未过 {failed_steps} 步")

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"报告写入 {out}")

    if not args.no_ledger:
        Ledger(ledger_path).append({
            "run_id": run_id,
            "ts": report["ts"],
            "role": args.role,
            "agent": args.agent,
            "mode": args.mode,
            "profile": profile.get("name", args.profile),
            "batch": args.batch,
            "root": str(task_root),
            "exit": 0 if total_fail == 0 else 1,
            "summary": report["summary"],
            "steps": {
                k: {"pass": v["pass"], "fail": v["fail"], "warn": v["warn"]}
                for k, v in by_step.items()
            },
        })
        print(f"台账 {ledger_path}")

    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
