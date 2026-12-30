#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试根同步与核对：抄 CY-33/CY-34 回执、同步 JZ-01 与 JZ-07 装配体、逐字节核对。"""
from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
INTG = REPO / ".ai-agent" / "work" / "集成-20261230"
TEST_ASSY = HERE / "装配体"
PY = sys.executable


def main() -> int:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for cy in ("CY-33", "CY-34"):
        for suf in (".json", ".md"):
            shutil.copy2(INTG / f"{cy}层验证回执{suf}", HERE / f"{cy}层验证回执{suf}")
    ign = shutil.ignore_patterns("__pycache__", "*.pyc")
    for layer in ("JZ-01", "JZ-07"):
        dst = TEST_ASSY / layer
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(INTG / "装配体" / layer, dst, ignore=ign)
        print("synced", layer)
    r = subprocess.run([PY, "-B", "-X", "utf8", str(HERE / "逐字节核对.py"), "JZ-01",
                        str(HERE / "检查证据" / "JZ-01-逐字节核对-重做10.txt")],
                       cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("JZ-01 byte check rc", r.returncode)
    print(r.stdout.strip())
    r2 = subprocess.run([PY, "-B", "-X", "utf8", str(HERE / "核对JZ-07副本-重做6.py")],
                        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("JZ-07 copy check rc", r2.returncode)
    print(r2.stdout.strip())
    print("done", ts)
    return 0 if r.returncode == 0 and r2.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
