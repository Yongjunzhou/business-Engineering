#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-33 重做夹具制备（只写测试-GJ-33/样例-重做 与作业根内目录）。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SAMPLE = HERE / "样例-重做"
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"

COMPONENTS = [
    {"id": "GJ-04", "name": "判据参数与登记表", "version": "v2.1",
     "dir": "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表"},
    {"id": "GJ-30", "name": "运行环境与外部接口约定", "version": "v1.0",
     "dir": "00-文档编制工具-pro/08-构件生成/20-构件/GJ-30 运行环境与外部接口约定"},
    {"id": "GJ-36", "name": "公共底座程序", "version": "v1.1",
     "dir": "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序"},
]

INTERFACES = [
    {"id": "IF-25", "from": "DE-35", "to": "Claude Code 会话",
     "约定事项": "在既有会话内运行，不另起独立系统"},
    {"id": "IF-26", "from": "DE-35", "to": "Git 远端",
     "约定事项": "双远端提交哈希一致，推送目标为新仓或约定分支"},
    {"id": "IF-27", "from": "DE-35", "to": "Markdown 转 PDF 工具",
     "约定事项": "只经既有转换工具交换文件"},
    {"id": "IF-28", "from": "DE-35", "to": "文件系统",
     "约定事项": "路径按路径登记表取用，不写死绝对路径"},
    {"id": "IF-29", "from": "DE-35", "to": "Python 3、Node 运行环境",
     "约定事项": "依赖限于既有技术栈与许可清单"},
    {"id": "IF-30", "from": "DE-35", "to": "模型服务",
     "约定事项": "经既有会话调用，按会话配额计"},
    {"id": "IF-31", "from": "DE-35", "to": "依赖包源",
     "约定事项": "只在既有许可清单内取包"},
    {"id": "IF-37", "from": "GJ-36", "to": "GJ-04",
     "约定事项": "公共底座按组件接口清单提供能力，调用点与清单一致"},
]


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    SAMPLE.mkdir(parents=True, exist_ok=True)

    valid = {"manifest_version": "v1.0", "确认": "已确认",
             "components": COMPONENTS, "interfaces": INTERFACES}
    write_json(SAMPLE / "构件清单.json", valid)

    missing = {"manifest_version": "v1.0", "确认": "已确认",
               "components": [c for c in COMPONENTS if c["id"] != "GJ-36"],
               "interfaces": INTERFACES}
    write_json(SAMPLE / "构件清单缺件.json", missing)

    bad_if = {"manifest_version": "v1.0", "确认": "已确认",
              "components": COMPONENTS,
              "interfaces": [dict(it) for it in INTERFACES]}
    for it in bad_if["interfaces"]:
        if it["id"] == "IF-37":
            it["from"] = "GJ-99"
    write_json(SAMPLE / "构件清单接口缺件.json", bad_if)

    variant = {"manifest_version": "v1.0", "确认": "已确认",
               "components": COMPONENTS,
               "interfaces": [dict(it) for it in INTERFACES]}
    for it in variant["interfaces"]:
        if it["id"] == "IF-25":
            it["约定事项"] = ""
    write_json(SAMPLE / "构件清单待发布变异.json", variant)

    write_json(SAMPLE / "回执放行.json", {
        "层节点编号": "JZ-01", "层版本": "v1.0", "结论": "放行",
        "不通过项数": 0, "不通过明细": [], "执行人员": "层验证执行人员 2026-12-30",
        "日期": "2026-12-30",
    })
    write_json(SAMPLE / "回执退回.json", {
        "层节点编号": "JZ-01", "层版本": "v1.0", "结论": "退回",
        "不通过项数": 1, "不通过明细": ["JZ-01 层验证接口样例不通过 1 项"],
        "执行人员": "层验证执行人员 2026-12-30", "日期": "2026-12-30",
    })

    # TC-03：未执行集成步，层目录在但无集成记录
    unintegrated = SAMPLE / "未集成装配体" / "JZ-01"
    if unintegrated.exists():
        shutil.rmtree(unintegrated)
    unintegrated.mkdir(parents=True, exist_ok=True)

    # TC-11：某层某步骤一次合格率低于 95% 的统计记录
    write_json(SAMPLE / "低合格率样例" / "一次合格率统计.json", {
        "记录时间": "2026-12-30",
        "层节点编号": "JZ-01",
        "步骤": [
            {"步骤": "接收构件与接口约定", "次数": 20, "一次合格": 20, "一次合格率": 1.0},
            {"步骤": "集成一版工具", "次数": 20, "一次合格": 20, "一次合格率": 1.0},
            {"步骤": "核对接口与文件落点", "次数": 20, "一次合格": 17, "一次合格率": 0.85},
            {"步骤": "登记待发布版本清单", "次数": 20, "一次合格": 20, "一次合格率": 1.0},
        ],
        "结论": "核对接口与文件落点一次合格率 85%，低于 95% 门槛",
    })

    # TC-26/29：确认记录与问题登记样例（字段按 GJ-19 模板与 GJ-26 模板）
    write_json(SAMPLE / "确认记录样例.json", {
        "确认人姓名": "张确认", "时刻": "2026-12-30T10:00:00",
        "确认标识": "QR-01", "答复": "同意，按此办理", "结果件指纹": "abcdef12",
        "答复登记": "同意，按此办理",
    })
    write_json(SAMPLE / "确认记录样例-变异.json", {
        "确认人姓名": "", "时刻": "2026-12-30T10:00:00",
        "确认标识": "QR-01", "答复": "", "结果件指纹": "abcdef12",
    })
    write_json(SAMPLE / "问题登记样例.json", {
        "受理编号": "QT-01", "受理时刻": "2026-12-30T10:05:00", "来源": "测试执行",
        "现象": "集成核对输出缺少记录", "影响": "异常记录完整率不足",
        "状态": "已处置", "处置原因": "receive 失败分支未落记录", "处置结果": "补写记录后复核通过",
    })

    # 样例根/装配体：先经集成步生成 JZ-01 装配体（TC-05 正例基底）
    asm = SAMPLE / "装配体"
    if asm.exists():
        shutil.rmtree(asm)
    print("fixtures prepared:", SAMPLE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
