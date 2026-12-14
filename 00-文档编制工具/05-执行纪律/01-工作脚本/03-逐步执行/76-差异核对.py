#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""差异核对：计划快照是否先于产出、结果记录跨步相似度、读据引句形状。

用法：
    python 76-差异核对.py --task-root <根> --step-dir <步目录>

判据：04 号机制增补六条 J1、J2、J3。
退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

HAN = re.compile(r"[一-鿿]")


def table_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return " ".join(l for l in path.read_text(encoding="utf-8", errors="replace").splitlines()
                    if l.startswith("|") and "---" not in l)


def check_snapshot(root: Path, step: Path) -> list[str]:
    m = root / "计划快照" / step.name / "清单.json"
    if not m.is_file():
        return [f"J1 缺计划快照：{m}"]
    try:
        data = json.loads(m.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"J1 计划快照读不了：{exc}"]
    out = []
    mt = m.stat().st_mtime
    for rec in data.get("files") or []:
        p = Path(str(rec.get("path") or ""))
        if p.is_file() and p.stat().st_mtime < mt - 1:
            out.append(f"J1 快照晚于产出：{p.name}；后补快照按事后补处置")
    return out


def check_similarity(step: Path) -> list[str]:
    mine = table_text(step / f"D-1-3-结果记录-{step.name}.md")
    if not mine:
        return []
    best, who = 0.0, ""
    for other in sorted(step.parent.iterdir()):
        if not other.is_dir() or other.name == step.name:
            continue
        if not re.fullmatch(r"\d+\.\d+", other.name):
            continue
        cand = table_text(other / f"D-1-3-结果记录-{other.name}.md")
        if not cand:
            continue
        r = difflib.SequenceMatcher(None, mine, cand).ratio()
        if r > best:
            best, who = r, other.name
    if best > 0.8:
        return [f"J2 结果记录与 {who} 相似度 {best:.0%}，超过 0.8，按模板充数退回"]
    return []


def check_quotes(step: Path) -> list[str]:
    p = step / f"D-1-1-研读记录-{step.name}.md"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("| R-"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 8:
            continue
        q = cells[-1].strip("`「」“”\"' ")
        if not q or q in ("无", "—", "-"):
            continue
        if q.startswith("#"):
            out.append(f"J3 {cells[0]} 引句以 # 开头，判标题充数")
            continue
        han = len(HAN.findall(q))
        if han < 12 and not q.endswith(("。", "！", "？", "；", "：")):
            out.append(f"J3 {cells[0]} 引句仅 {han} 个汉字且无句末标点，判短词充数")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    step = Path(args.step_dir).resolve()
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    fs = check_snapshot(root, step) + check_similarity(step) + check_quotes(step)
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  差异核对（快照次序、跨步相似、引句形状）")
    return 1 if fs else 0


if __name__ == "__main__":
    sys.exit(main())
