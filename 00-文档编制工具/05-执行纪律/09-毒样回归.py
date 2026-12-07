#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""毒样回归：先证明检查抓得住，再让它放行。

正样：294 件作废模板件，必须成批报 FAIL。
负样：手写干净步，必须零 FAIL。

用法：
    python 09-毒样回归.py --poison <毒样根> --clean <干净步目录> \
        [--min-covered 0.9]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import TOOL_DIR, ensure_utf8  # noqa: E402


def run(root: str, extra: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(TOOL_DIR / "00-五查总跑.py"), "--root", root,
           "--mode", "legacy", "--no-ledger", "--no-09"] + extra
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--poison", required=True)
    ap.add_argument("--clean", required=True)
    ap.add_argument("--min-covered", type=float, default=0.9)
    args = ap.parse_args()

    p = run(args.poison, [])
    p_fail = p.returncode != 0
    p_steps = 0
    p_bad = 0
    for line in p.stdout.splitlines():
        if line.startswith("步 "):
            p_steps += 1
            if "未过" in line:
                p_bad += 1
    covered = (p_bad / p_steps) if p_steps else 0.0

    c = subprocess.run(
        [sys.executable, str(TOOL_DIR / "00-五查总跑.py"), args.clean,
         "--mode", "legacy", "--no-ledger"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    c_ok = c.returncode == 0

    print(f"正样：{p_steps} 步，未过 {p_bad} 步，覆盖率 {covered:.0%}")
    print(f"负样：{'通过' if c_ok else '未过'}")
    if p_fail and covered >= args.min_covered and c_ok:
        print("毒样回归通过")
        return 0
    print("毒样回归不通过")
    if not p_fail:
        print("  检查没抓住毒样")
    if covered < args.min_covered:
        print("  毒样覆盖率不足")
    if not c_ok:
        print("  干净件被误伤")
        for line in c.stdout.splitlines():
            if "[FAIL]" in line:
                print("  " + line.strip())
    return 1


if __name__ == "__main__":
    sys.exit(main())
