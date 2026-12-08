#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审查回执核对：语义审查到底做没做，用回执、读迹与毒样三样核。

它核四件事：
    1. 回执七段齐：户头、核对项、发现清单、毒样、读迹、结论。
    2. 每条发现的位置打不开、档位不在四值内、判据空着，记 FAIL。
    3. 毒样三处必须全报出；少一处，这一路审查不算闭合。
    4. 读迹里的 read_id 必须在取证事件台账里找得到；没有台账按未读。

用法：
    python 04-回执核对.py <回执文件或步目录> [--task-root <根>]
        [--report] [--json]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_task_root, parse_tables, read_text  # noqa: E402

REQUIRED_SECTIONS = ("户头", "核对项", "发现清单", "毒样", "读迹", "结论")
DISPOSITIONS = {"退回", "补正", "判留", "转裁定"}
EMPTY_WORDS = {"通过", "未发现", "无问题", "已查", "无", ""}


def table_by_header(tables, *cols):
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def rows_of(t):
    return [c for _, c in t["rows"]] if t else []


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def parse_location(text: str):
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", text)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def read_ids_from_ledger(task_root: Path) -> set[str]:
    ids = set()
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return ids
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("read_id"):
            ids.add(str(d["read_id"]))
    return ids


def run_ids_from_ledger(task_root: Path) -> set[str]:
    ids = set()
    for name in ("五查运行台账.jsonl", "取证事件.jsonl"):
        p = task_root / name
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("run_id"):
                ids.add(str(d["run_id"]))
    return ids


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    target = Path(args.target)
    receipt = target / "语义审查回执.md" if target.is_dir() else target
    if not receipt.is_file():
        print(f"回执不存在：{receipt}")
        return 1
    step = receipt.parent
    task_root = Path(args.task_root) if args.task_root else find_task_root(step)
    text = read_text(receipt)
    tables = parse_tables(text)

    fails: list[str] = []
    for sec in REQUIRED_SECTIONS:
        if sec not in text:
            fails.append(f"缺段落：{sec}")

    head = table_by_header(tables, "项目", "内容")
    head_rows = rows_of(head)
    hh = head["header"] if head else []
    for key in ("代理标识", "run_id", "审查起止", "审查件数"):
        if not any(get(r, hh, "项目") == key and get(r, hh, "内容") for r in head_rows):
            fails.append(f"户头缺：{key}")

    run_id = ""
    for r in head_rows:
        if get(r, hh, "项目") == "run_id":
            run_id = get(r, hh, "内容")
    ledger_runs = run_ids_from_ledger(task_root)
    if run_id and ledger_runs and run_id not in ledger_runs:
        fails.append(f"run_id 不在台账：{run_id}")
    if run_id and not ledger_runs:
        fails.append("没有运行台账，run_id 无法核")

    check = table_by_header(tables, "件名", "层", "项")
    if check is None:
        fails.append("缺核对项表")
    else:
        for r in rows_of(check):
            if not get(r, check["header"], "件名") or not get(r, check["header"], "项"):
                fails.append("核对项有空行")
            for c in r:
                if c.strip() in EMPTY_WORDS:
                    fails.append(f"核对项只写「{c.strip()}」，按未审")
                    break

    found = table_by_header(tables, "序号", "位置", "判据")
    if found is None:
        fails.append("缺发现清单")
    else:
        for r in rows_of(found):
            loc = get(r, found["header"], "位置")
            path_s, line = parse_location(loc)
            if not path_s or not line:
                fails.append(f"发现位置不可解析：{loc or '空'}")
                continue
            f = (step / path_s) if not Path(path_s).is_absolute() else Path(path_s)
            if not f.is_file():
                fails.append(f"发现位置打不开：{path_s}")
            else:
                n = len(read_text(f).splitlines())
                if line < 1 or line > n:
                    fails.append(f"发现行号越界：{path_s}:{line}")
            if not get(r, found["header"], "判据"):
                fails.append("发现缺判据")
            if get(r, found["header"], "档位") not in DISPOSITIONS:
                fails.append(f"发现档位不在四值内：{get(r, found['header'], '档位') or '空'}")

    poison = table_by_header(tables, "缺陷", "报出")
    if poison is None:
        fails.append("缺毒样表")
    else:
        prows = rows_of(poison)
        if len(prows) != 3:
            fails.append(f"毒样应三处，实为 {len(prows)} 处")
        for r in prows:
            if get(r, poison["header"], "报出") != "是":
                fails.append(f"毒样第 {get(r, poison['header'], '缺陷')} 处未报出")

    rd = table_by_header(tables, "read_id")
    if rd is None:
        fails.append("缺读迹表")
    else:
        ledger = read_ids_from_ledger(task_root)
        for r in rows_of(rd):
            rid = get(r, rd["header"], "read_id")
            if not rid:
                fails.append("读迹有空行")
            elif ledger and rid not in ledger:
                fails.append(f"read_id 不在台账：{rid}")
        if not ledger:
            fails.append("没有取证事件台账，读迹无法核")

    for name in ("毒样副本.md", "答案对照.md"):
        if not (task_root / "语义毒样" / name).is_file():
            fails.append(f"缺语义毒样：语义毒样/{name}")

    if args.json:
        print(json.dumps({"receipt": str(receipt), "fails": fails},
                         ensure_ascii=False, indent=1))
    else:
        print("表1：审查回执核对")
        print("")
        print("| 项目 | 内容 |")
        print("|---|---|")
        print(f"| 回执 | {receipt} |")
        print(f"| 段落 | {'齐' if not any(f.startswith('缺段落') for f in fails) else '缺'} |")
        print(f"| 发现 | {'可核' if not any('发现' in f for f in fails) else '有问题'} |")
        print(f"| 毒样 | {'全报出' if not any('毒样' in f for f in fails) else '有漏报'} |")
        print(f"| 读迹 | {'可核' if not any('read_id' in f or '读迹' in f for f in fails) else '有问题'} |")
        print("")
        if fails:
            print("失败项：")
            for f in fails:
                print(f"- {f}")
        else:
            print("全部通过。")

    if args.report:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
