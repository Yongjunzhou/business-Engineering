#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""十命令直调回归：不经旧入口壳，直接调现行命令与子命令。

用法：python 01-命令直调回归.py
退出码：0 全过；1 有不符合。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
REPO = TOOL.parents[1]
CMD_DIR = TOOL / "01-工作脚本" / "05-现行命令"
BROKER = TOOL / "08-发布代理" / "04-发布代理.py"
DOC = TOOL / "00-说明文档.md"

COMMANDS = [
    "01-清单接入.py", "02-批次管理.py", "03-取证发布.py", "04-五查总跑.py",
    "05-证据核对.py", "06-结构核对.py", "07-形式扫描.py", "08-审查抽检.py",
    "09-收口维护.py",
]


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def main() -> int:
    bad = 0
    files = [CMD_DIR / c for c in COMMANDS] + [BROKER]
    for f in files:
        r = run([str(f), "--help"])
        ok = r.returncode == 0 and "子命令" in (r.stdout or "")
        print(("PASS  " if ok else "FAIL  ") + f"直调帮助 {f.name}")
        if not ok:
            bad += 1
    impl_dir = TOOL / "01-工作脚本" / "90-脚本实现"
    # main(argv) 型：形式扫描 文风量尺 直调与实现模块输出一致
    r_new = run([str(CMD_DIR / "07-形式扫描.py"), "文风量尺", str(DOC)])
    r_impl = run([str(impl_dir / "22-文风量尺.py"), str(DOC)])
    ok = (r_new.returncode == r_impl.returncode == 0 and r_new.stdout == r_impl.stdout)
    print(("PASS  " if ok else "FAIL  ") + "直调 main(argv) 形式扫描 文风量尺")
    if not ok:
        bad += 1
    # main() 型：证据核对 读据核对 直调与实现模块退出码一致
    r_new2 = run([str(CMD_DIR / "05-证据核对.py"), "读据核对", str(DOC)])
    r_impl2 = run([str(impl_dir / "18-读据核对.py"), str(DOC)])
    ok2 = (r_new2.returncode == r_impl2.returncode
           and "Traceback" not in ((r_new2.stdout or "") + (r_new2.stderr or "")))
    print(("PASS  " if ok2 else "FAIL  ") + "直调 main() 证据核对 读据核对")
    if not ok2:
        bad += 1
    # stdin 型：发布代理 正本 空载荷不抛栈，与实现模块退出码一致
    payload = "{}\n"
    rb = run([str(BROKER), "正本"], input=payload)
    ri = run([str(TOOL / "08-发布代理" / "11-发布正本.py")], input=payload)
    ok3 = (rb.returncode == ri.returncode
           and "Traceback" not in ((rb.stdout or "") + (rb.stderr or "")))
    print(("PASS  " if ok3 else "FAIL  ") + "直调 stdin 发布代理 正本")
    if not ok3:
        bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
