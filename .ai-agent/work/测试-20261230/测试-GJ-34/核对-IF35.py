#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 IF-35 与 01-测试流程约定 第 1、2 节核对交付记录五件是否齐全一致。

用法：python 核对-IF35.py <交付记录.json>
退出码：0 齐全一致；1 缺项或不一致（按未通过处理，停在登记版本步骤，退回测试补齐）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERSION_LIST_FIELDS = ("版本号", "版本清单", "测试结果", "试跑验证", "登记日期", "确认人")
TEST_RECORD_FIELDS = ("记录编号", "批次号", "步骤", "结论", "不通过项数", "日志路径", "执行人员")
TOP = ("待发布版本", "版本清单", "回归结果", "测试记录", "试跑验证记录")


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：核对-IF35.py <交付记录.json>")
        return 2
    path = Path(sys.argv[1])
    print("核对对象：", path)
    data = json.loads(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    for k in TOP:
        if not isinstance(data.get(k), dict) or not data.get(k):
            problems.append(f"缺项：交付记录缺 {k}")
    if problems:
        for p in problems:
            print("不通过：" + p)
        print("核对结论：未通过；停在登记版本步骤，退回测试补齐")
        return 1
    rel = data["待发布版本"]
    lst = data["版本清单"]
    reg = data["回归结果"]
    test = data["测试记录"]
    trial = data["试跑验证记录"]
    # 版本清单六要素
    for k in VERSION_LIST_FIELDS:
        if not str(lst.get(k, "")).strip():
            problems.append(f"缺项：版本清单缺要素 {k}")
    # 测试记录七要素
    for k in TEST_RECORD_FIELDS:
        if k not in test or not str(test.get(k, "")).strip() and test.get(k) != 0:
            problems.append(f"缺项：测试记录缺要素 {k}")
    # 一致性
    if rel.get("版本号") != lst.get("版本号"):
        problems.append(f"不一致：待发布版本版本号 {rel.get('版本号')} 与版本清单版本号 {lst.get('版本号')}")
    if lst.get("登记日期") and rel.get("登记日期") != lst.get("登记日期"):
        problems.append(f"不一致：待发布版本登记日期 {rel.get('登记日期')} 与版本清单登记日期 {lst.get('登记日期')}")
    if reg.get("不通过项数") != 0 or reg.get("退出码") != 0:
        problems.append(f"不一致：回归结果不通过项数 {reg.get('不通过项数')}、退出码 {reg.get('退出码')}，不满足全量回归通过")
    if test.get("结论") != "通过" or test.get("不通过项数") != 0:
        problems.append(f"不一致：测试记录结论 {test.get('结论')}、不通过项数 {test.get('不通过项数')}")
    if lst.get("测试结果") != test.get("结论"):
        problems.append(f"不一致：版本清单测试结果 {lst.get('测试结果')} 与测试记录结论 {test.get('结论')}")
    if trial.get("结论") != "通过" or trial.get("不通过项数") != 0:
        problems.append(f"未通过：试跑验证记录结论 {trial.get('结论')}、不通过项数 {trial.get('不通过项数')}；交付只取试跑验证通过的待发布版本")
    if lst.get("试跑验证") != trial.get("结论"):
        problems.append(f"不一致：版本清单试跑验证 {lst.get('试跑验证')} 与试跑验证记录结论 {trial.get('结论')}")
    for p in problems:
        print("不通过：" + p)
    if problems:
        print(f"核对结论：未通过（不符合项 {len(problems)} 项）；停在登记版本步骤，退回测试补齐")
        return 1
    print("核对结论：齐全一致；五件齐全，版本清单 6 项要素齐，测试记录 7 项要素齐，"
          "版本清单与测试记录一致，测试与试跑验证均通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
