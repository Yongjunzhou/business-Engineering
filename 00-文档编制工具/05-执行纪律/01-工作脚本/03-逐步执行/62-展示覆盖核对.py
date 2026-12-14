#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""展示覆盖核对：分项展示的件齐、落点可开、指纹相符，不是汇总替代逐件。

用法：
    python 62-展示覆盖核对.py --task-root <根> --step-dir <步> [--report]

口径：
    分项展示 D-1-5-<步>.md 用「展示项目／内容落点／文件指纹」表。
    一、本步的过程件 D-1-1、D-1-2、D-1-3、D-1-4、D-1-6 与产出文件，逐件有一行；
        缺一件即展示清单缺件。
    二、每行落点须是可打开的文件，指纹与现行文件相符；打不开或指纹不符即 FAIL。
    三、行数少于应有件数的，按汇总件替代逐件处置。
    正文只出现在对话里，不在文件层可判；本器只判文件层三项，对话正文留语义审查。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text, sha8,
)

REPO = Path(__file__).resolve().parents[4]
INFRA = ("路由卡", "停点动作清单", "审查拆分单", "审查回执", "读者回执",
         "语义审查回执", "过程审查回执", "内容审查回执", "修订说明")
D1 = ("D-1-1", "D-1-2", "D-1-3", "D-1-4", "D-1-6")


def resolve(text: str, bases: list[Path]) -> Path:
    p = Path(text.strip().strip("`"))
    if p.is_absolute():
        return p
    for b in bases:
        c = (b / p)
        if c.is_file():
            return c
    return bases[0] / p


def display_file(step_dir: Path) -> Path | None:
    p = find_process_doc(step_dir, "D-1-5", step_dir.name)
    if p.is_file():
        return p
    hits = sorted(step_dir.glob("D-1-5-*.md"))
    return hits[0] if hits else None


def expected_items(step_dir: Path) -> list[str]:
    out = [f"D-1-{n}" for n in ("1", "2", "3", "4", "6")]
    out = [x for x in out if any(step_dir.glob(f"{x}-*.md"))]
    for p in sorted(step_dir.glob("*.md")):
        if p.name.startswith("D-1-"):
            continue
        if any(k in p.name for k in INFRA):
            continue
        out.append(p.name)
    return out


def check(step_dir: Path, task_root: Path) -> list[str]:
    p = display_file(step_dir)
    if not p:
        return ["缺分项展示 D-1-5"]
    tables = [t for t in parse_tables(read_text(p))
              if any("展示项目" in h for h in t["header"])
              and any("内容落点" in h for h in t["header"])]
    if not tables:
        return [f"{p.name} 缺展示项目与内容落点表"]
    t = tables[0]
    h = t["header"]
    i_name = next(i for i, x in enumerate(h) if "展示项目" in x)
    i_path = next(i for i, x in enumerate(h) if "内容落点" in x)
    i_fp = next((i for i, x in enumerate(h) if "指纹" in x), None)
    rows = [(ln, c) for ln, c in t["rows"] if len(c) > max(i_name, i_path)]
    fs: list[str] = []

    listed = " ".join(" ".join(c) for _, c in rows)
    exp = expected_items(step_dir)
    for name in exp:
        key = name.split(".")[0] if name.startswith("D-1-") else name
        if key not in listed:
            fs.append(f"展示清单缺件：{name}")
    if len(rows) < len(exp):
        fs.append(f"展示行 {len(rows)} 少于应有件 {len(exp)}；按汇总件替代逐件处置")

    names = [c[i_name].strip() for _, c in rows if i_name < len(c)]
    if not any("规则" in n and "范例" in n for n in names):
        fs.append("分项展示缺「规则与范例」项（6.6 的三项之一）")

    bases = [step_dir, task_root, REPO]
    for ln, c in rows:
        raw = c[i_path].strip().strip("`")
        if not raw:
            fs.append(f"第 {ln} 行内容落点为空")
            continue
        f = resolve(raw, bases)
        if not f.is_file():
            fs.append(f"第 {ln} 行落点打不开：{raw}")
            continue
        inside = any(f.resolve().is_relative_to(b.resolve())
                     for b in (task_root, step_dir))
        if not inside:
            continue          # 外部引用件按冻结版本，不核现行指纹
        if i_fp is not None and i_fp < len(c) and c[i_fp].strip():
            got = c[i_fp].strip().strip("`")
            want = sha8(f)
            if got != want:
                fs.append(f"第 {ln} 行指纹不符：{raw} 记 {got}，现行 {want}")
    return fs


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    if not task_root.is_dir() or not step_dir.is_dir():
        print(f"任务根或步目录不存在：{task_root} / {step_dir}")
        return 2
    fs = check(step_dir, task_root)
    print(f"展示覆盖核对：{step_dir.name}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  分项展示件齐、落点与指纹"
          + ("，有发现" if fs else "，齐"))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
