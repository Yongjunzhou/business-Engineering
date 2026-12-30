#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-19 用例重做夹具生成（2026-12-30）。

按 61-构件测试用例.md v1.1 第 2 章在 <作业根>/样例-重做/ 备夹具：
结果件为步骤目录的 D-1-3-结果记录-4.2.md。
不改动旧 样例/ 与旧 步骤/4.2/D-1-3-样例.md。
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE
while not (REPO / "00-文档编制工具-pro").is_dir():
    REPO = REPO.parent

WORK_REL = ".ai-agent/work/测试-20261230/测试-GJ-19"
WORK = REPO / WORK_REL
SAMPLE = WORK / "样例-重做"
RESULT_NAME = "D-1-3-结果记录-4.2.md"
RESULT_TEXT = (
    "# 样例结果件 D-1-3\n"
    "\n"
    "2026-12-30 样例结果件，供 GJ-19 确认登记引擎测试使用。\n"
)
AGENDA_CLOSED = (
    "# 停点议单 D-4-11\n"
    "\n"
    "## 议项表\n"
    "\n"
    "| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |\n"
    "|---|---|---|---|---|---|---|---|\n"
    "| 1 | 样例议项是否采纳甲案 | 取舍 | 甲案改动少；乙案稳妥 | 倾向甲案 | 方案取舍 | 已闭 | 确认人同意甲案 |\n"
    "\n"
    "## 讨论记录表\n"
    "\n"
    "| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |\n"
    "|---|---|---|---|---|---|\n"
    "| 1 | 1 | 同意甲案 | 照改 | 步骤/4.2/D-1-3-结果记录-4.2.md 改 fp 00000000 | 2026-12-30 09:00:00 |\n"
)
AGENDA_OPEN = (
    "# 停点议单 D-4-11\n"
    "\n"
    "## 议项表\n"
    "\n"
    "| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |\n"
    "|---|---|---|---|---|---|---|---|\n"
    "| 1 | 样例议项是否采纳甲案 | 取舍 | 甲案改动少；乙案稳妥 | 倾向甲案 | 方案取舍 | 待议 | |\n"
    "\n"
    "## 讨论记录表\n"
    "\n"
    "| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |\n"
    "|---|---|---|---|---|---|\n"
)


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def state(work_item: str, stop_state: str, nonce: str, stop_round: int) -> str:
    data = {
        "model_version": "4.0",
        "work_item": work_item,
        "current_step": "4.2",
        "step_dir": f"{WORK_REL}/样例-重做/{work_item}/步骤/4.2",
        "card_kind": "停点卡",
        "stop_state": stop_state,
        "stop_card_nonce": nonce,
        "stop_round": stop_round,
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    made = []
    # 任务根-改稿后：停点议项已闭、stop_state=待签、stop_round=2、停点卡号 n-card-05
    base = SAMPLE / "任务根-改稿后"
    put(base / "批次状态.json", state("任务根-改稿后", "待签", "n-card-05", 2))
    put(base / "步骤" / "4.2" / "停点议单.md", AGENDA_CLOSED)
    put(base / "步骤" / "4.2" / RESULT_NAME, RESULT_TEXT)
    made.append(str(base.relative_to(REPO)))
    # 任务根-停点待签：stop_state=待签、stop_round=1、停点卡号 n-card-06
    base = SAMPLE / "任务根-停点待签"
    put(base / "批次状态.json", state("任务根-停点待签", "待签", "n-card-06", 1))
    put(base / "步骤" / "4.2" / "停点议单.md", AGENDA_CLOSED)
    put(base / "步骤" / "4.2" / RESULT_NAME, RESULT_TEXT)
    made.append(str(base.relative_to(REPO)))
    # 任务根-停点待处置：stop_state=待处置、议项未闭、停点卡号 n-card-07
    base = SAMPLE / "任务根-停点待处置"
    put(base / "批次状态.json", state("任务根-停点待处置", "待处置", "n-card-07", 1))
    put(base / "步骤" / "4.2" / "停点议单.md", AGENDA_OPEN)
    put(base / "步骤" / "4.2" / RESULT_NAME, RESULT_TEXT)
    made.append(str(base.relative_to(REPO)))
    # 步-缺结果件：无 D-1-3 结果件
    base = SAMPLE / "步-缺结果件"
    put(base / "说明.txt", "本步目录样例：无 D-1-3 结果件\n")
    made.append(str(base.relative_to(REPO)))
    # 任务根-不可写 按 61 不存在，不建
    absent = SAMPLE / "任务根-不可写"
    # <作业根>/步骤/4.2/ 结果件（redo 名）
    step_result = WORK / "步骤" / "4.2" / RESULT_NAME
    put(step_result, RESULT_TEXT)
    made.append(str(step_result.relative_to(REPO)))
    print("已备重做夹具：")
    for x in made:
        print("  " + x)
    print("任务根-不可写 存在：" + ("是" if absent.exists() else "否"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
