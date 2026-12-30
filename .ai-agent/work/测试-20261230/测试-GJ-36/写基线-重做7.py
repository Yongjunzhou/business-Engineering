#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重做7 基线：重写 替换前哈希.json 与 扫描基线.json（79 个构件 .py sha256 快照）。"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"


def main() -> int:
    h = {}
    for d in sorted(BASE.iterdir()):
        if d.is_dir() and d.name.startswith("GJ-"):
            for p in d.rglob("*.py"):
                if "__pycache__" not in p.parts:
                    h[p.resolve().relative_to(ROOT).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    (HERE / "替换前哈希.json").write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    base = {"时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "py文件数": len(h), "逐件": h}
    (HERE / "扫描基线.json").write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    print("py files", len(h), base["时刻"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
