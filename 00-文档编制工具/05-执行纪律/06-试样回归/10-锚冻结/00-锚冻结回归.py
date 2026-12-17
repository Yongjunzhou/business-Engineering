#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""节点锚冻结回归：未引用散文放行，被引条款只标相关步，表变整份拒。

用法：python 00-锚冻结回归.py
退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
REPO = TOOL.parents[1]
GUIDE = TOOL / "90-设计文档" / "41-模型1.0旧版归档" / "00-文档编制通用指南-v3.37.md"
MANIFEST = BASE / "夹具清单-模型2.0.json"
S11 = TOOL / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"


def run_pilot(name: str, mutate, want: int, must: str = "") -> int:
    base = GUIDE.read_text(encoding="utf-8")
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp(prefix="anchor-"))
    g = tmp / "guide.md"
    g.write_text(mutate(base), encoding="utf-8")
    m = json.loads(json.dumps(man))
    m["guide"]["path"] = str(g)
    for s in m["steps"]:
        s["source"] = str(g)
    mp = tmp / "manifest.json"
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    root = tmp / "root"
    root.mkdir()
    (root / "入口文件.md").write_text(
        "# 入口文件\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 质量等级 | 良好 |\n"
        "| 预算与范围 | 可用时间：1 天；可验证步数：49；质量上限：良好 |\n\n"
        "| 位置 | 类型 | 停点判定 | 触发条件 | 确认角色 | 展示内容 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n"
        "| 7.4 | 最终验收 | 停 | | 确认人 | | | 验收 | | |\n",
        encoding="utf-8")
    r = subprocess.run(
        [sys.executable, str(S11), "开工", "--guide", str(g), "--profile", "doc-authoring",
         "--batch", "p", "--task-root", str(root), "--output", "x.md",
         "--manifest", str(mp), "--legacy20"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
    )
    out = (r.stdout or "") + (r.stderr or "")
    ok = r.returncode == want and (must in out if must else True)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
    if not ok:
        print("    " + out.strip()[:300])
    return 0 if ok else 1


def main() -> int:
    bad = 0
    bad += run_pilot(
        "未引用散文放行",
        lambda t: t.replace("非目标有十一条，见表1-5。",
                            "非目标有十一条，见表1-5。这一句是试点加的未被引用散文。"),
        0)
    bad += run_pilot(
        "被引条款拒当前步",
        lambda t: t.replace("开工先读用户提示词，取出题目、作者意图、范围与禁忌。",
                            "开工先读用户提示词，取出题目、作者意图、范围与禁忌。试点改这一句。", 1),
        1, "1.1（7.1.1）")
    bad += run_pilot(
        "后段条款只列不拒",
        lambda t: t.replace("中途不查阅资料、不改文字；读顺不标记。",
                            "中途不查阅资料、不改文字；读顺不标记。试点改这一句。", 1),
        0, "6.7（7.6.7）")
    bad += run_pilot(
        "表C-1 变整份拒",
        lambda t: t.replace("| 1.1 | 题目确定与原料阅读 | 读提示词、定题、问作者、读原料 |",
                            "| 1.1 | 题目确定与原料阅读 | 读提示词、定题、问作者、读原料与别件 |", 1),
        1, "步骤表锚")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
