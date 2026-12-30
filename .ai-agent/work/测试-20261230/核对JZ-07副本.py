#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""36 件源构件目录与 测试根 装配体/JZ-07/<JZ-xx>/<构件> 副本逐文件核对，并核 JZ-07 六层目录件数。"""
from __future__ import annotations

import hashlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
ASSEMBLY = Path(__file__).resolve().parent / "装配体"
JZ07 = ASSEMBLY / "JZ-07"
OUT = Path(__file__).resolve().parent / "检查证据" / "JZ-07-源构件与副本逐字节核对-重做5.txt"


def files_of(d: Path) -> dict[str, str]:
    out = {}
    for p in sorted(d.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            out[p.relative_to(d).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main() -> int:
    lines = []
    bad = 0
    total = 0
    for layer_dir in sorted(JZ07.glob("JZ-0[1-6]")):
        for comp_dir in sorted(p for p in layer_dir.iterdir() if p.is_dir() and p.name.startswith("GJ-")):
            name = comp_dir.name
            src = files_of(SRC / name)
            dst = files_of(comp_dir)
            ok = src == dst
            total += 1
            if not ok:
                bad += 1
                lines.append(f"不一致：{layer_dir.name}/{name}")
        cnt = sum(1 for p in layer_dir.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
        lines.append(f"{layer_dir.name} 目录文件数：{cnt}")
    lines.insert(0, f"36 件源构件与 JZ-07 副本逐字节核对：{total} 件，不一致 {bad} 件")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if bad == 0 and total == 36 else 1


if __name__ == "__main__":
    raise SystemExit(main())
