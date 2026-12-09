#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把阶段目录与回归子目录的编号改成从 01 起依次加 1。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
SCRIPTS = TOOL / "01-工作脚本"
REG = TOOL / "06-试样回归"

PHASE_MAP = {
    "10-接入准备": "01-接入准备",
    "20-开工发卡": "02-开工发卡",
    "30-逐步执行": "03-逐步执行",
    "40-收口交付": "04-收口交付",
}
TEST_MAP = {
    "05-条目抽检": "01-条目抽检",
    "07-覆盖核对": "02-覆盖核对",
    "08-子代理闸": "03-子代理闸",
    "09-门禁回归": "04-门禁回归",
}
SPACED = {
    "10 接入准备": "01 接入准备",
    "20 开工发卡": "02 开工发卡",
    "30 逐步执行": "03 逐步执行",
    "40 收口交付": "04 收口交付",
}


def mv(src: Path, dst: Path) -> None:
    if not src.exists():
        print(f"跳过：{src.name}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "mv", str(src), str(dst)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        src.rename(dst)


def rewrite(path: Path) -> None:
    if not path.is_file():
        return
    t = path.read_text(encoding="utf-8", errors="replace")
    o = t
    for a, b in {**PHASE_MAP, **TEST_MAP, **SPACED}.items():
        t = t.replace(a, b)
    if t != o:
        path.write_text(t, encoding="utf-8")


def main() -> int:
    for a, b in PHASE_MAP.items():
        mv(SCRIPTS / a, SCRIPTS / b)
    for a, b in TEST_MAP.items():
        mv(REG / a, REG / b)

    targets = [p for p in (ROOT / "00-文档编制工具").rglob("*")
               if p.is_file() and p.suffix in (".py", ".md", ".json")]
    targets += [ROOT / "CLAUDE.md"]
    targets += [p for p in (ROOT / ".claude" / "memory").rglob("*.md")]
    targets += [
        ROOT / ".ai-agent/work/通用指南v3.7-优化试跑/40-正文编写/00-文档编制通用指南-v3.7-候选.md",
        ROOT / ".ai-agent/work/通用指南v3.7-优化试跑/50-监视机制改进/03-机制设计.md",
    ]
    for p in targets:
        if "07-目录迁移" in p.parts:
            continue
        rewrite(p)
    print("编号修正完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
