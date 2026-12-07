#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布产出：先有读事件，才许写产出；写后算指纹、落发布事件。

用法：
    python publish.py --step 1.2 --from <暂存稿> --out <产出路径> \
        --task-root <任务根>
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import Ledger, ensure_utf8, sha8  # noqa: E402


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--task-root", default=".")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    ledger = Ledger(task_root / "取证事件.jsonl")
    events = ledger.load()

    read_ids = [
        e.get("read_id") for e in events
        if e.get("event") == "read" and e.get("step") == args.step
    ]
    if not read_ids:
        print("本步还没有读事件；先跑 cite.py，再发布产出。")
        return 1

    src = Path(args.src)
    if not src.is_absolute():
        src = (task_root / src).resolve()
    if not src.is_file():
        print(f"暂存稿不存在：{src}")
        return 2

    out = Path(args.out)
    if not out.is_absolute():
        out = (task_root / out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    text = src.read_text(encoding="utf-8", errors="replace")
    out.write_text(text, encoding="utf-8")
    fp = sha8(out)

    ledger.append({
        "event": "publish",
        "step": args.step,
        "out": str(out).replace("\\", "/"),
        "fp": fp,
        "read_id": read_ids[-1],
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })

    print(f"已发布 {out}")
    print(f"指纹 {fp}")
    print(f"绑定读事件 {read_ids[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
