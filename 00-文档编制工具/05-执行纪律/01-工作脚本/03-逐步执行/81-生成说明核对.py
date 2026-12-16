#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""81-生成说明核对：核 3.0 生成说明.md 的表头、行与依据来源。

用法：python 81-生成说明核对.py <步目录或生成说明.md>
退出码：0 通过；1 有发现；2 用法错误。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import FAIL, finding, parse_tables, read_text  # noqa: E402

PLACEHOLDER = re.compile(r"(待填|待补|TBD|TODO|占位)")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) < 2:
        print("用法：python 81-生成说明核对.py <步目录或生成说明.md>")
        return 2
    target = Path(sys.argv[1])
    if target.is_dir():
        cands = [target / "生成说明.md"] + list(target.rglob("生成说明.md"))
        path = next((p for p in cands if p.is_file()), None)
    else:
        path = target if target.is_file() else None
    if path is None:
        print("FAIL 缺生成说明.md")
        return 1
    text = read_text(path)
    tables = parse_tables(text)
    good = None
    for t in tables:
        hdr = t["header"]
        if all(any(k in h for h in hdr) for k in ("产出位置", "依据来源", "落实方式")):
            good = t
            break
    fails = []
    if good is None:
        fails.append("缺生成说明表（表头须含 产出位置、依据来源、落实方式）")
    else:
        hdr = good["header"]
        rows = [c for _, c in good["rows"] if any(x.strip() for x in c)]
        if not rows:
            fails.append("生成说明表没有行")
        for ln, cells in good["rows"]:
            if not any(x.strip() for x in cells):
                continue
            joined = " ".join(cells)
            if PLACEHOLDER.search(joined):
                fails.append(f"第 {ln} 行含占位文字")
            pos = cells[0].strip() if cells else ""
            source = " ".join(cells[1:4])
            if not pos:
                fails.append(f"第 {ln} 行缺产出位置")
            if not source.strip():
                fails.append(f"第 {ln} 行缺依据来源或落实方式")
            elif not re.search(r"(\d|§|模板|范例|条款)", source):
                fails.append(f"第 {ln} 行依据来源无可核指向")
    for f in fails:
        print("FAIL " + f)
    if fails:
        return 1
    print("PASS 生成说明核对通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
