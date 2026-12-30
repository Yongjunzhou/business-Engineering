#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则模型回归：登记表样与红线检测器样，正样必过、负样必拦。

用法：python 00-规则回归.py
退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
CHECK = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"

CASES = (
    ("正样", "01-正样", 0),
    ("缺责任人", "02-缺责任人", 1),
    ("声明越界", "03-声明越界", 1),
    ("挂账逾期", "04-挂账逾期", 1),
    ("锚失效", "05-锚失效", 1),
    ("表行无登记", "06-表行无登记", 1),
    ("登记无表行", "07-登记无表行", 1),
    ("条款重复", "08-条款重复", 1),
)


def run_case(name: str, args: list[str], want: int) -> int:
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    ok = r.returncode == want
    print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
    if not ok:
        for line in (r.stdout or "").splitlines()[-5:]:
            print("    " + line)
    return 0 if ok else 1


def ledger_field(task_root: Path) -> list[str]:
    p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "09-收口维护引擎.py"
    spec = importlib.util.spec_from_file_location("t29", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.ledger_field_fails(task_root)


def main_rule() -> int:
    bad = 0
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
    cases = [
        ("红线1 读据 正样", [str(cmd / "05-证据核对.py"), "读据核对", str(BASE / "09-红线1/01-正样/读据.md")], 0),
        ("红线1 读据 负样", [str(cmd / "05-证据核对.py"), "读据核对", str(BASE / "09-红线1/02-负样/读据.md")], 1),
        ("红线1 事实句 正样", [str(cmd / "05-证据核对.py"), "事实句核对", str(BASE / "09-红线1/01-正样/读据.md")], 0),
        ("红线1 事实句 负样", [str(cmd / "05-证据核对.py"), "事实句核对", str(BASE / "09-红线1/02-负样/读据.md")], 1),
        ("红线1 路径 正样", [str(cmd / "05-证据核对.py"), "路径核对", str(BASE / "09-红线1/01-正样/D-1-3-结果记录.md"),
                          "--task-root", str(BASE / "09-红线1/01-正样")], 0),
        ("红线1 路径 负样", [str(cmd / "05-证据核对.py"), "路径核对", str(BASE / "09-红线1/02-负样/D-1-3-结果记录.md"),
                          "--task-root", str(BASE / "09-红线1/02-负样")], 1),
        ("红线2 异查 正样", [str(cmd / "04-五查总跑.py"), "异查", str(BASE / "10-红线2/01-正样")], 0),
        ("红线2 异查 负样", [str(cmd / "04-五查总跑.py"), "异查", str(BASE / "10-红线2/02-负样")], 1),
    ]
    for name, args, want in cases:
        bad += run_case(name, args, want)
    pos = ledger_field(BASE / "11-红线3/01-正样")
    neg = ledger_field(BASE / "11-红线3/02-负样")
    ok = not pos and bool(neg)
    print(f"{'PASS' if ok else 'FAIL'}  红线3 台账字段  期望 正样无缺、负样有缺")
    bad += 0 if ok else 1
    return 1 if bad else 0


def main_registry() -> int:
    bad = 0
    for name, sub, want in CASES:
        d = BASE / sub
        r = subprocess.run(
            [sys.executable, str(CHECK), "规则对账",
             "--registry", str(d / "01-规则登记.json"),
             "--guide", str(d / "01-表6-1.md"),
             "--today", "2026-12-13"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            bad += 1
            for line in (r.stdout or "").splitlines()[-6:]:
                print("    " + line)
    return 1 if bad else 0


def main() -> int:
    rc = main_registry()
    rc |= main_rule()
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
