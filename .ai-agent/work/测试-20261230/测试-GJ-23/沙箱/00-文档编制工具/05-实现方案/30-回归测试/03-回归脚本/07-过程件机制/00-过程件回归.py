#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""过程件机制回归：次序、审核指纹、例证不同句，正样必过，三类负样必拦。

用法：python 00-过程件回归.py
退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
CHECK = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def build(root: Path, *, swap_plan=False, bad_fp=False, same_quote=False) -> Path:
    step = root / "1.1"
    step.mkdir(parents=True)
    src = step / "D-1-1-研读记录-1.1.md"
    good = "合例摘句：目的写一句概括。"
    bad = good if same_quote else "反例摘句：目的写成提升效率的口号。"
    src.write_text(
        "# 研读记录\n\n"
        "| 项目编号 | 单元号 | 转换类型 | 输入 | 转换规则或判据 | 输出元素与定位 | 核验方式与证据 | 责任与状态 | 组合与理由 |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| 1 | U-001 | 判断转换 | 内容.md:1 | 夹具 | 研读记录表 | 独立核验记录 | 主笔/通过 | — |\n\n"
        "| 项目编号 | 例别类型 | 原文摘句 |\n|---|---|---|\n"
        f"| E-01 | 合例 | {good} |\n| E-02 | 反例 | {bad} |\n", encoding="utf-8")
    (step / "D-1-2-计划清单-1.1.md").write_text(
        "# 计划\n\n"
        "| 项目编号 | 单元号 | 转换类型 | 输入 | 转换规则或判据 | 输出元素与定位 | 核验方式与证据 | 责任与状态 | 组合与理由 |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| 1 | U-002 | 判断转换 | 内容.md:1 | 夹具 | 计划表 | 独立核验记录 | 主笔/通过 | — |\n",
        encoding="utf-8")
    content = step / "内容.md"
    content.write_text("# 内容\n", encoding="utf-8")
    (step / "D-1-3-结果记录-1.1.md").write_text(
        "# 结果\n\n转换单元声明：由工具按 D-0-1 渲染。\n\n"
        "开始 2026-12-13 10:00:00，结束 2026-12-13 10:00:03。\n",
        encoding="utf-8")
    fp = "deadbeef" if bad_fp else sha8(src)
    (step / "D-1-4-审核记录-1.1.md").write_text(
        "# 审核\n\n"
        "| 项目编号 | 单元号 | 转换类型 | 输入 | 转换规则或判据 | 输出元素与定位 | 核验方式与证据 | 责任与状态 | 组合与理由 |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| 1 | U-003 | 判断转换 | D-1-1-研读记录-1.1.md:1 | 夹具 | 审核表 | 独立核验记录 | 主笔/通过 | — |\n\n"
        "| 文档名称 | 被审件指纹 | 判定 |\n|---|---|---|\n"
        f"| D-1-1-研读记录-1.1.md | {fp} | 通过 |\n", encoding="utf-8")
    (step / "D-1-6-展示记录-1.1.md").write_text("# 记录\n\n转换单元声明：由工具按 D-0-1 渲染。\n", encoding="utf-8")
    (step / "D-1-5-分项展示-1.1.md").write_text("# 展示\n\n转换单元声明：由工具按 D-0-1 渲染。\n", encoding="utf-8")

    seq = [
        ("D-1-2-计划清单-1.1.md", 0, "计划", "10:00:00"),
        ("D-1-1-研读记录-1.1.md", 1, "源", "10:00:01"),
        ("内容.md", 2, "内容", "10:00:02"),
        ("D-1-3-结果记录-1.1.md", 3, "结果", "10:00:03"),
        ("D-1-4-审核记录-1.1.md", 4, "审核", "10:00:04"),
        ("D-1-6-展示记录-1.1.md", 5, "记录", "10:00:05"),
        ("D-1-5-分项展示-1.1.md", 6, "展示", "10:00:06"),
    ]
    if swap_plan:
        seq[0], seq[1] = seq[1], seq[0]
    lines = []
    for name, stage, sname, t in seq:
        lines.append(json.dumps({
            "event": "publish", "step": "1.1",
            "out": str(step / name), "document": str(step / name),
            "stage": stage, "stage_name": sname,
            "ts": f"2026-12-13 {t}", "revision": False,
        }, ensure_ascii=False))
    (root / "取证事件.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return step


def case(name: str, want: int, **kw) -> int:
    root = Path(tempfile.mkdtemp(prefix="proc-"))
    step = build(root, **kw)
    r = subprocess.run([sys.executable, str(CHECK), "过程件核对", "--task-root", str(root),
                        "--step-dir", str(step)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    ok = r.returncode == want
    print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
    if not ok:
        for line in (r.stdout or "").splitlines()[-6:]:
            print("    " + line)
    return 0 if ok else 1


def main() -> int:
    bad = 0
    bad += case("正样", 0)
    bad += case("次序回退", 1, swap_plan=True)
    bad += case("审核过期", 1, bad_fp=True)
    bad += case("反例同句", 1, same_quote=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
