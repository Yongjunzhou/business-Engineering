#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B3 依据锁与收尾核对回归。

用法：
    python 00-文档编制工具/05-实现方案/30-回归试样/01-试样回归/17-依据收尾组/01-依据收尾回归.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
S30 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
S74 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"

sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 来源锁 import source_problems  # noqa: E402


def run(script: Path, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)] + args,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd), timeout=120)


def case(name: str, ok: bool, detail: str = "") -> int:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok and detail:
        print("    " + detail.replace("\n", " ")[:300])
    return 0 if ok else 1


def source_case() -> tuple[bool, bool]:
    root = Path(tempfile.mkdtemp(prefix="src-")).resolve()
    try:
        (root / "10-入口").mkdir()
        src = root / "src.md"
        src.write_text("v1\n", encoding="utf-8")
        (root / "10-入口" / "00-入口文件.md").write_text(
            "# 入口\n\n| 依据 | 路径 | 指纹 | 版本状态 |\n|---|---|---|---|\n"
            f"| 源 | {src} | 00000000 | 现行 |\n", encoding="utf-8")
        before = bool(source_problems(root))
        r = run(S30, ["依据", "--task-root", str(root), "--path", str(src),
                      "--confirmer", "测试人", "--reason", "测试换版"], root)
        after = not source_problems(root)
        return before, r.returncode == 0 and after
    finally:
        shutil.rmtree(root, ignore_errors=True)


def finish_case(dirty: bool) -> int:
    repo = Path(tempfile.mkdtemp(prefix="fin-")).resolve()
    try:
        subprocess.run(["git", "init", "-q"], cwd=repo)
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo)
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e",
                        "commit", "-qm", "init"], cwd=repo)
        if dirty:
            (repo / "a.txt").write_text("b\n", encoding="utf-8")
        args = ["--task-root", str(repo), "--repo", str(repo)]
        if not dirty:
            args.append("--record")
        return run(S74, ["收尾核对"] + args, repo).returncode
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def main() -> int:
    bad = 0
    before, after = source_case()
    bad += case("依据变版先报问题", before)
    bad += case("登记换版后放行", after)
    bad += case("收尾干净通过并记录", finish_case(False) == 0)
    bad += case("收尾脏工作区被拦", finish_case(True) == 1)
    print("")
    print(f"合计：4 项，符合 {4 - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
