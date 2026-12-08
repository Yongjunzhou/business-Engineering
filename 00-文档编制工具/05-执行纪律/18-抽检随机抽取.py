#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽检随机抽取：候选由目录机械枚举，抽中项由脚本随机定，AI 不挑。

判据：00 号 7.3 停点抽检与签字；分工三原则的决策层归人。抽签只到「抽哪几件」，
结论与签字仍归确认人。

用法：
    python 18-抽检随机抽取.py --dir <关目录> [--dir <步目录> ...] \
        --n 3 --out <抽检单> [--ledger <抽检台账>]

候选清单指纹、随机种子、抽中项与运行时间同批落盘；同一目录再跑一次会产生新的抽签，
全部记入台账，第一签有效，重签须写理由。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ensure_utf8  # noqa: E402

SKIP = ("抽检单", "抽检候选", "抽检台账")


def enumerate_md(dirs: list[Path]) -> list[Path]:
    out = []
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            if any(k in p.name for k in SKIP):
                continue
            out.append(p)
    return out


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", action="append", required=True)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default="")
    ap.add_argument("--reason", default="首签")
    args = ap.parse_args()

    dirs = [Path(d) for d in args.dir]
    pool = enumerate_md(dirs)
    if len(pool) < args.n:
        print(f"候选只有 {len(pool)} 件，不够抽 {args.n} 件")
        return 2

    listing = "\n".join(str(p).replace("\\", "/") for p in pool)
    pool_fp = hashlib.sha256(listing.encode("utf-8")).hexdigest()[:8]
    seed = secrets.token_hex(8)
    picked = sorted(secrets.SystemRandom().sample(pool, args.n))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [f"# 抽检单（脚本随机抽取）", "",
             f"抽取时刻 {now}；候选 {len(pool)} 件，候选清单指纹 `{pool_fp}`；随机种子 `{seed}`；本签性质：{args.reason}。", "",
             "## 一 候选清单", "",
             "| 序号 | 件 |", "|---|---|"]
    for i, p in enumerate(pool, 1):
        lines.append(f"| {i} | {p.name} |")
    lines += ["", "## 二 抽中三件", "", "| 序 | 件 | 路径 |", "|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} | {str(p).replace(chr(92), '/')} |")
    lines += ["", "## 三 确认人签", "", "| 序 | 件 | 结论 | 签字 | 日期 |", "|---|---|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} |  |  |  |")
    lines += ["", "结论只写符合或不符合。抽签由脚本定，结论与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    rec = {"event": "draw", "at": now, "pool": len(pool), "pool_fp": pool_fp,
           "seed": seed, "n": args.n, "picked": [p.name for p in picked],
           "out": str(out).replace("\\", "/"), "reason": args.reason}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"候选 {len(pool)} 件，清单指纹 {pool_fp}，种子 {seed}")
    for p in picked:
        print(f"  抽中 {p.name}")
    print(f"抽检单 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
