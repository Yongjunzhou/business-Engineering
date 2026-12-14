#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""范例类型核对：按入口文件所写文档的类型，取对应风格范例并核展示件是否列了它。

用法：
    python 67-范例类型核对.py --task-root <根> [--step-dir <步>] [--entry <入口>] [--strict] [--report]

口径：
    类型取入口文件 §一「类型：……」一栏；按 01-规则归属.json 的 examples.by_type
    取最长匹配的类型键，取不到时退回 examples.style 的 README。
    给了步目录的，核 D-1-5 或 D-1-1 是否列了该范例文件；缺列记 WARN，--strict 记 FAIL。
    范例文件不存在或类型取不到记 FAIL。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, find_process_doc, read_text  # noqa: E402

RULES = ROOT / "00-文档编制工具" / "05-执行纪律" / "03-判据参数" / "09-规则归属" / "01-规则归属.json"


def load_rules() -> dict:
    if not RULES.is_file():
        return {}
    try:
        return json.loads(RULES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def find_entry(task_root: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = task_root / p
        return p if p.is_file() else None
    for cand in (task_root / "10-入口" / "00-入口文件.md",
                 task_root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def doc_type(text: str) -> str:
    m = re.search(r"类型[：:]\s*([^；;。\n]+)", text)
    return m.group(1).strip() if m else ""


def pick_example(rules: dict, typ: str) -> tuple[str, str, str]:
    examples = rules.get("examples") or {}
    by_type = examples.get("by_type") or {}
    if typ in by_type:
        return typ, by_type[typ], ""
    hits = [k for k in by_type if k and k in typ]
    if hits:
        key = max(hits, key=len)
        return key, by_type[key], ""
    style = examples.get("style") or []
    if style:
        return "", style[0].get("file", ""), "入口类型未列入 by_type，取 README"
    return "", "", "既无 by_type 也无 style"


def step_has(step: Path, expected: str) -> tuple[bool, str]:
    for code in ("D-1-5", "D-1-1"):
        p = find_process_doc(step, code, step.name)
        if p.is_file() and expected in read_text(p):
            return True, p.name
    return False, ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--entry", default="")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    entry = find_entry(task_root, args.entry)
    if not entry:
        print("找不到入口文件：10-入口/00-入口文件.md 或 入口文件.md")
        return 0 if args.report else 1
    typ = doc_type(read_text(entry))
    if not typ:
        print("入口文件 §一 找不到「类型：……」")
        return 0 if args.report else 1
    rules = load_rules()
    key, example, note = pick_example(rules, typ)
    if not example:
        print(f"FAIL 类型「{typ}」取不到范例：{note}")
        return 0 if args.report else 1
    p = ROOT / example
    if not p.is_file():
        print(f"FAIL 类型「{typ}」对应的范例不存在：{example}")
        return 0 if args.report else 1
    print(f"PASS 类型「{typ}」→ 范例 {example}" + (f"（{note}）" if note else ""))
    if args.step_dir:
        step = Path(args.step_dir).resolve()
        if not step.is_dir():
            print(f"步目录不存在：{step}")
            return 2
        found, where = step_has(step, example)
        if not found:
            sev = "FAIL" if args.strict else "WARN"
            print(f"[{sev}] {step.name} 的 D-1-5 与 D-1-1 未列按类型取的范例：{example}")
            if args.strict:
                return 1
        else:
            print(f"PASS {step.name} 已在 {where} 列范例")
    return 0


if __name__ == "__main__":
    sys.exit(main())
