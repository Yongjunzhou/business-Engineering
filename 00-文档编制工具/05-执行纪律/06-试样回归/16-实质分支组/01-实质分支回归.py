#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B2 实质与分支回归：只改注释判形状；分支缺行判未列。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/16-实质分支组/01-实质分支回归.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
S30 = TOOL / "01-工作脚本" / "02-开工发卡" / "30-工作项管理.py"
S72 = TOOL / "01-工作脚本" / "03-逐步执行" / "72-改动实质核对.py"
S73 = TOOL / "01-工作脚本" / "03-逐步执行" / "73-分支覆盖核对.py"


def run(script: Path, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)] + args,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd), timeout=120)


def make_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="b2-")).resolve()
    (root / "1.1").mkdir()
    (root / "批次状态.json").write_text(json.dumps({
        "task_root": str(root), "current_step": "1.1",
        "step_dir": str(root / "1.1")}, ensure_ascii=False), encoding="utf-8")
    return root


def substantive(change: str) -> int:
    root = make_root()
    try:
        target = root / "target.py"
        target.write_text("x = 1\n", encoding="utf-8")
        (root / "1.1" / "D-1-2-计划清单-1.1.md").write_text(
            "# D-1-2\n\n| 项目编号 | 计划事项 | 依据条款 | 产出文档 | 判据条款 | 审查角色 |\n"
            "|---|---|---|---|---|---|\n"
            "| P-01 | 写 | 测试 | target.py | 测试 | 主笔 |\n",
            encoding="utf-8")
        run(S30, ["快照", "--task-root", str(root)], root)
        target.write_text(change, encoding="utf-8")
        return run(S72, ["--task-root", str(root), "--step-dir",
                         str(root / "1.1"), "--step", "1.1"], root).returncode
    finally:
        shutil.rmtree(root, ignore_errors=True)


def branch(rows: str) -> int:
    root = make_root()
    try:
        (root / "mod.py").write_text(
            "if x:\n    y = 1\nelse:\n    y = 2\n", encoding="utf-8")
        tests = root / "tests"
        tests.mkdir()
        (tests / "t.py").write_text(
            "def test_cond():\n    pass\n\ndef test_else():\n    pass\n",
            encoding="utf-8")
        (root / "1.1" / "D-1-2-计划清单-1.1.md").write_text(
            "# D-1-2\n\n| 项目编号 | 计划事项 | 依据条款 | 产出文档 | 判据条款 | 审查角色 |\n"
            "|---|---|---|---|---|---|\n"
            "| P-01 | 写 | 测试 | mod.py | 测试 | 主笔 |\n\n"
            "| 分支 | 代码位置 | 用例 |\n|---|---|---|\n" + rows,
            encoding="utf-8")
        return run(S73, ["--task-root", str(root), "--step-dir",
                         str(root / "1.1"), "--step", "1.1",
                         "--tests", str(tests)], root).returncode
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case(name: str, ok: bool) -> int:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if ok else 1


def main() -> int:
    bad = 0
    bad += case("只改注释判形状充数", substantive("x = 1  # note\n") == 1)
    bad += case("真实改动放行", substantive("x = 2\n") == 0)
    bad += case("分支有用例放行",
                branch("| 条件 | mod.py:1 | test_cond |\n"
                       "| 否则 | mod.py:3 | test_else |\n") == 0)
    bad += case("分支未列判失败",
                branch("| 否则 | mod.py:3 | test_else |\n") == 1)
    print("")
    print(f"合计：4 项，符合 {4 - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
