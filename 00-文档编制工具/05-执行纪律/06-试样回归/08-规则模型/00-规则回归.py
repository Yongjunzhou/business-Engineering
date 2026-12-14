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
TOOL = BASE.parents[1]
CHECK = TOOL / "01-工作脚本" / "03-逐步执行" / "60-规则对账.py"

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
    p = TOOL / "01-工作脚本" / "03-逐步执行" / "29-时间核对.py"
    spec = importlib.util.spec_from_file_location("t29", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.ledger_field_fails(task_root)


def main_rule() -> int:
    bad = 0
    step = TOOL / "01-工作脚本" / "03-逐步执行"
    cases = [
        ("红线1 读据 正样", [str(step / "18-读据核对.py"), str(BASE / "09-红线1/01-正样/读据.md")], 0),
        ("红线1 读据 负样", [str(step / "18-读据核对.py"), str(BASE / "09-红线1/02-负样/读据.md")], 1),
        ("红线1 事实句 正样", [str(step / "06-事实句表核对.py"), str(BASE / "09-红线1/01-正样/读据.md")], 0),
        ("红线1 事实句 负样", [str(step / "06-事实句表核对.py"), str(BASE / "09-红线1/02-负样/读据.md")], 1),
        ("红线1 路径 正样", [str(step / "31-路径核对.py"), str(BASE / "09-红线1/01-正样/D-1-3-结果记录.md"),
                          "--task-root", str(BASE / "09-红线1/01-正样")], 0),
        ("红线1 路径 负样", [str(step / "31-路径核对.py"), str(BASE / "09-红线1/02-负样/D-1-3-结果记录.md"),
                          "--task-root", str(BASE / "09-红线1/02-负样")], 1),
        ("红线2 异查 正样", [str(step / "01-五查总跑.py"), "异查", str(BASE / "10-红线2/01-正样")], 0),
        ("红线2 异查 负样", [str(step / "01-五查总跑.py"), "异查", str(BASE / "10-红线2/02-负样")], 1),
        ("红线5 阶段 正样", [str(step / "61-阶段不适用核对.py"),
                          "--task-root", str(BASE / "12-红线5/01-正样")], 0),
        ("红线5 阶段 无理由", [str(step / "61-阶段不适用核对.py"),
                           "--task-root", str(BASE / "12-红线5/02-负样-无理由")], 1),
        ("红线5 阶段 缺阶段", [str(step / "61-阶段不适用核对.py"),
                           "--task-root", str(BASE / "12-红线5/03-负样-缺阶段")], 1),
        ("红线4 展示 正样", [str(step / "62-展示覆盖核对.py"), "--task-root", str(BASE / "13-红线4/01-正样"),
                          "--step-dir", str(BASE / "13-红线4/01-正样/1.1")], 0),
        ("红线4 展示 缺件", [str(step / "62-展示覆盖核对.py"), "--task-root", str(BASE / "13-红线4/02-缺件"),
                          "--step-dir", str(BASE / "13-红线4/02-缺件/1.1")], 1),
        ("红线4 展示 指纹不符", [str(step / "62-展示覆盖核对.py"), "--task-root", str(BASE / "13-红线4/03-指纹不符"),
                             "--step-dir", str(BASE / "13-红线4/03-指纹不符/1.1")], 1),
        ("红线4 展示 汇总替代", [str(step / "62-展示覆盖核对.py"), "--task-root", str(BASE / "13-红线4/04-汇总替代"),
                             "--step-dir", str(BASE / "13-红线4/04-汇总替代/1.1")], 1),
        ("红线4 对话 正样", [str(step / "63-对话正文核对.py"), "--transcript", str(BASE / "13-红线4/05-对话正样/会话.jsonl"),
                          "--task-root", str(BASE / "13-红线4/05-对话正样"), "--step-dir", str(BASE / "13-红线4/05-对话正样/1.1")], 0),
        ("红线4 对话 负样", [str(step / "63-对话正文核对.py"), "--transcript", str(BASE / "13-红线4/06-对话负样/会话.jsonl"),
                          "--task-root", str(BASE / "13-红线4/06-对话负样"), "--step-dir", str(BASE / "13-红线4/06-对话负样/1.1")], 1),
        ("红线4 对话 单段超限", [str(step / "63-对话正文核对.py"), "--transcript", str(BASE / "13-红线4/07-单段正文/会话.jsonl"),
                             "--task-root", str(BASE / "13-红线4/07-单段正文"), "--step-dir", str(BASE / "13-红线4/07-单段正文/1.1")], 1),
        ("红线4 展示 外部引用", [str(step / "62-展示覆盖核对.py"), "--task-root", str(BASE / "13-红线4/08-外部引用"),
                             "--step-dir", str(BASE / "13-红线4/08-外部引用/1.1")], 0),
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
            [sys.executable, str(CHECK),
             "--registry", str(d / "01-规则登记.json"),
             "--guide", str(d / "01-表3-3.md"),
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
