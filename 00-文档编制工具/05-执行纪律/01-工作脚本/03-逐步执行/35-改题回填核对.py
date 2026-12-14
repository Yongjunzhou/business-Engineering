#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""改题回填核对：3.5 改题清单里的改后题面，必须回到 3.4 标题清单。

用法：python 35-改题回填核对.py <3.5 D-1-3> [--task-root <根>] [--title-step 3.4] [--report]
退出码：0 全回填；1 有缺口；2 用法错误。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text,
)


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--title-step", default="3.4")
    ap.add_argument("--form-artifact", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"文件不存在：{d3}")
        return 2
    step = d3.parent
    task_root = Path(args.task_root) if args.task_root else step
    src = find_process_doc(task_root / args.title_step, "D-1-3",
                           args.title_step)
    if not src.is_file():
        src = find_process_doc(step.parent / args.title_step, "D-1-3",
                               args.title_step)
    if not src.is_file():
        print(f"标题清单不存在：{src}")
        return 2

    d3_tables = parse_tables(read_text(d3))
    change = next((t for t in d3_tables if "原题面" in t["header"] and "改后题面" in t["header"]), None)
    if change is None:
        return 0
    title_tables = parse_tables(read_text(src))
    titles = next((t for t in title_tables
                   if "题面" in t["header"] and "汉字数" in t["header"] and "形式关结果" in t["header"]), None)
    if titles is None:
        print("3.4 缺标题清单四列表")
        return 1
    rows = {get(c, titles["header"], "题面"): c for _, c in titles["rows"]}

    form_rows = {}
    fails = []
    if change["rows"]:
        if not args.form_artifact:
            fails.append("缺 3.3 改题复核文件")
        else:
            fp = Path(args.form_artifact)
            if not fp.is_absolute():
                fp = task_root / args.form_artifact
            if not fp.is_file():
                fails.append(f"改题复核文件打不开：{args.form_artifact}")
            else:
                ft = next((t for t in parse_tables(read_text(fp))
                           if "题面" in t["header"] and ("结果" in t["header"] or "形式关结果" in t["header"])), None)
                if ft is None:
                    fails.append("改题复核文件缺题面与结果表")
                else:
                    rc = "结果" if "结果" in ft["header"] else "形式关结果"
                    for _, fc in ft["rows"]:
                        form_rows[get(fc, ft["header"], "题面")] = get(fc, ft["header"], rc)

    for _, cells in change["rows"]:
        old = get(cells, change["header"], "原题面")
        new = get(cells, change["header"], "改后题面")
        if not old or not new:
            fails.append("改题清单有空格")
            continue
        if new not in rows:
            fails.append(f"改后题面未回填 3.4：{new}")
        if old in rows and old != new:
            fails.append(f"3.4 仍留旧题面：{old}")
        if new in rows:
            c = rows[new]
            if not get(c, titles["header"], "汉字数"):
                fails.append(f"回填缺汉字数：{new}")
            res = get(c, titles["header"], "形式关结果")
            if not res or not res.startswith("勾"):
                fails.append(f"回填缺形式关结果或未过：{new}（{res or '空'}）")
            fres = form_rows.get(new, "")
            if not fres or not fres.startswith("勾"):
                fails.append(f"3.3 改题复核未过或未列：{new}（{fres or '空'}）")

    if args.report:
        print(f"改题 {len(change['rows'])} 条，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
