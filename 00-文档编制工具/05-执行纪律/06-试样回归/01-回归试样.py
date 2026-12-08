#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行纪律回归：正样必过，负样必拦。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/01-回归试样.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parent


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable] + args,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
    )


def main() -> int:
    cases = [
        ("模板核对 正样", [str(TOOL / "01-工作脚本" / "03-模板核对.py"),
                          str(BASE / "03-模板核对" / "正样"),
                          "--only", "D-3-1-1,D-3-1-2", "--allow-missing"], 0),
        ("模板核对 负样", [str(TOOL / "01-工作脚本" / "03-模板核对.py"),
                          str(BASE / "03-模板核对" / "负样"),
                          "--only", "D-3-1-2", "--allow-missing"], 1),
        ("审查回执 正样", [str(TOOL / "01-工作脚本" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "正样"),
                          "--task-root", str(BASE / "02-审查回执" / "正样")], 0),
        ("审查回执 负样", [str(TOOL / "01-工作脚本" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "负样"),
                          "--task-root", str(BASE / "02-审查回执" / "负样")], 1),
    ]
    bad = 0
    for name, args, want in cases:
        r = run(args)
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            bad += 1
            for line in (r.stdout or "").splitlines()[-8:]:
                print("    " + line)
    print("")
    print(f"合计：{len(cases)} 项，符合 {len(cases) - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
