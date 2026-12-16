#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""守望核对：比对正本与最近一次发布或回退事件，发现没有事件的变化。

正本只应由发布 broker 写。文件指纹与最近一次发布事件记的指纹不符，
说明有人绕过发布改了正本。本脚本只报告，不回退；回退由人跑发布代理的 `--restore`。

用法：
    python 69-守望核对.py --task-root <任务根> [--doc <文件> ...] [--json]
退出码：0 无未登记改动；1 有未登记改动或缺件；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_task_root, sha8  # noqa: E402


def load_events(root: Path) -> list[dict]:
    path = root / "取证事件.jsonl"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and rec.get("event") in ("publish", "restore"):
            out.append(rec)
    return out


def resolve(target: str, root: Path) -> Path:
    p = Path(target)
    if p.is_absolute():
        return p
    here = Path.cwd() / p
    if here.exists():
        return here
    return root / p


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--doc", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = find_task_root(args.task_root)
    events = load_events(root)
    if not events:
        print(f"取证事件里没有发布记录：{root / '取证事件.jsonl'}")
        return 2

    latest: dict[Path, dict] = {}
    for rec in events:
        target = str(rec.get("out") or "").strip()
        if not target:
            continue
        latest[resolve(target, root)] = rec

    targets = [resolve(d, root) for d in args.doc] if args.doc else list(latest)
    findings = []
    for path in targets:
        rec = latest.get(path) or {}
        recorded = str(rec.get("fp") or "")
        if not path.is_file():
            findings.append({"path": str(path), "kind": "missing",
                             "recorded": recorded, "current": ""})
            continue
        current = sha8(path)
        if recorded and current != recorded:
            findings.append({"path": str(path), "kind": "changed",
                             "recorded": recorded, "current": current})

    if args.json:
        print(json.dumps({"root": str(root), "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        if not findings:
            print(f"守望通过：{len(targets)} 件与最近发布事件一致")
        for f in findings:
            if f["kind"] == "missing":
                print(f"[缺件] {f['path']}：发布记录 {f['recorded']}，文件不在")
            else:
                print(f"[未登记] {f['path']}：发布记录 {f['recorded']}，现行 {f['current']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
