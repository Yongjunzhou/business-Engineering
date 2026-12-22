#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过态回归：用夹具生成一套完整步，跑 03 端到端，期望退出 0。

用法：
    python 00-文档编制工具/05-实现方案/30-回归试样/03-回归脚本/12-通过态回归/01-通过态回归.py

退出码：0 通过；1 未过。
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
HOOK03 = TOOL / "10-运行程序" / "03-钩子脚本" / "03-收工检查.py"


def load_builder():
    spec = importlib.util.spec_from_file_location(
        "fixture", TOOL / "30-回归试样" / "01-回归入口" / "00-夹具生成.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="pass-")).resolve()
    try:
        load_builder()(root)
        payload = {"session_id": "fixture", "cwd": str(root),
                   "hook_event_name": "Stop"}
        r = subprocess.run([sys.executable, str(HOOK03)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=120)
        ok = r.returncode == 0
        print(f"{'PASS' if ok else 'FAIL'}  通过态 03 端到端  期望 0，实际 {r.returncode}")
        if not ok:
            for line in ((r.stdout or "") + (r.stderr or "")).splitlines()[-12:]:
                print("    " + line)
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
