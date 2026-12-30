#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-34 回归与试跑测试程序构件测试（重做）夹具准备。

在仓库根运行：python .ai-agent/work/测试-20261230/测试-GJ-34/准备夹具-重做.py
夹具根：.ai-agent/work/测试-20261230/测试-GJ-34/样例-重做/
不改动仓库源文件；只复制或改写本作业根下的夹具。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
SAMPLE = HERE / "样例-重做"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_json(path: Path, data) -> None:
    write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def sha8(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()[:8]


def main() -> int:
    SAMPLE.mkdir(parents=True, exist_ok=True)

    # 1 合规层装配体 JZ-01：取工作根既有 JZ-01 装配体副本，去掉测试侧回执，补齐清单交接物摘要
    src_asm = WORK / "装配体" / "JZ-01"
    dst_asm = SAMPLE / "装配体" / "JZ-01"
    if dst_asm.exists():
        shutil.rmtree(dst_asm)
    shutil.copytree(src_asm, dst_asm)
    for extra in ("层验证回执.json",):
        p = dst_asm / extra
        if p.exists():
            p.unlink()
    rec = json.loads((dst_asm / "集成记录.json").read_text(encoding="utf-8"))
    lst = json.loads((dst_asm / "待发布版本清单.json").read_text(encoding="utf-8"))
    lst["交接物摘要"] = rec.get("交接物摘要", "")
    write_json(dst_asm / "待发布版本清单.json", lst)

    # 2 不合规层装配体：缺直接下级、集成记录与清单不合规
    bad = SAMPLE / "装配体不合规"
    if bad.exists():
        shutil.rmtree(bad)
    (bad / "GJ-04 判据参数与登记表").mkdir(parents=True)
    write(bad / "GJ-04 判据参数与登记表" / "00-路径登记表.json", "{}\n")
    write_json(bad / "集成记录.json", {"层节点编号": "JZ-01", "层版本": "v0.9"})
    write_json(bad / "待发布版本清单.json", {"版本号": "v0.1", "层节点编号": "JZ-01"})
    write(bad / "说明.md",
          "# 装配体不合规（夹具）\n\n缺直接下级 GJ-30、GJ-36；集成记录层版本不符且缺交接物摘要；"
          "待发布版本清单缺要素；检查项文件不合规。\n")

    # 3 规则文件清单与含失败清单
    rules = [
        "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
        "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md",
        "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md",
        "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md",
    ]
    lines = ["# 规则改版批次：B-20261230-01", "# 规则文件清单与指纹（sha256 前八位）", "# 回归范围：全量回归"]
    for rel in rules:
        p = REPO / rel
        if not p.is_file():
            print("规则文件不在：", rel)
            return 1
        lines.append(f"{rel}\t{sha8(p)}")
    write(SAMPLE / "规则清单.txt", "\n".join(lines) + "\n")
    fail_lines = ["# 规则改版批次：B-20261230-02", "# 规则文件清单与指纹（sha256 前八位）",
                  "# 回归范围：全量回归（含 FAIL 项）", "# 说明：本清单用于 IF-39 回归不通过反例，回归用例含 FAIL 项"]
    for rel in rules:
        fail_lines.append(f"{rel}\t{sha8(REPO / rel)}\tFAIL")
    write(SAMPLE / "规则清单含失败.txt", "\n".join(fail_lines) + "\n")

    # 4 试运行各步骤交付记录（TC-01、TC-04、TC-08、TC-12）
    step_rows = [
        (1, "逐层装配体验证", "层验证记录与层验证回执", 20, 20),
        (2, "全量回归", "全量回归结果（含回归日志）", 20, 20),
        (3, "系统测试", "测试记录", 20, 19),
        (4, "试跑验证", "试跑验证记录", 20, 20),
        (5, "登记待发布版本", "待发布版本", 20, 20),
        (6, "写版本清单", "版本清单", 20, 20),
    ]
    delivery = {
        "记录编号": "SY-20261230-01",
        "批次": "试运行-20261230",
        "步骤记录": [
            {"序号": i, "步骤": name, "产出": out, "交付次数": n, "一次合格次数": k,
             "一次合格率": f"{round(k / n * 100)}%", "失败跳步次数": 0}
            for i, name, out, n, k in step_rows
        ],
    }
    write_json(SAMPLE / "试运行记录" / "各步骤交付记录.json", delivery)
    md = ["# 试运行各步骤交付记录", "", "| 序号 | 步骤 | 产出 | 交付次数 | 一次合格次数 | 一次合格率 | 失败跳步次数 |",
          "|---|---|---|---|---|---|---|"]
    for r in delivery["步骤记录"]:
        md.append(f"| {r['序号']} | {r['步骤']} | {r['产出']} | {r['交付次数']} | {r['一次合格次数']} | {r['一次合格率']} | {r['失败跳步次数']} |")
    write(SAMPLE / "试运行记录" / "各步骤交付记录.md", "\n".join(md) + "\n")
    trial = []
    for i in range(1, 21):
        trial.append({"序号": i, "步骤": "试跑验证", "第一次通过": i != 7,
                      "备注": "第 7 次首跑不合格，修改后重做通过" if i == 7 else "首跑通过"})
    write(SAMPLE / "试运行记录" / "试跑验证记录-20次.jsonl",
          "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in trial))

    # 5 步骤乱序、跳步、失败记录（TC-02）
    six = ["逐层装配体验证", "全量回归", "系统测试", "试跑验证", "登记待发布版本", "写版本清单"]
    order_bad = ["全量回归", "逐层装配体验证", "系统测试", "试跑验证", "登记待发布版本", "写版本清单"]
    skip = ["逐层装配体验证", "全量回归", "试跑验证", "登记待发布版本", "写版本清单"]
    write_json(SAMPLE / "步骤乱序" / "步骤记录-乱序.json",
               {"记录编号": "CS-乱序", "步骤": [{"步骤": n, "结果": "通过"} for n in order_bad]})
    write_json(SAMPLE / "步骤乱序" / "步骤记录-跳步.json",
               {"记录编号": "CS-跳步", "步骤": [{"步骤": n, "结果": "通过"} for n in skip]})
    fail_rec = []
    for n in six:
        if n == "系统测试":
            fail_rec.append({"步骤": n, "结果": "不通过"})
        elif n in ("逐层装配体验证", "全量回归"):
            fail_rec.append({"步骤": n, "结果": "通过"})
        else:
            fail_rec.append({"步骤": n, "结果": "未执行"})
    write_json(SAMPLE / "步骤乱序" / "步骤记录-失败.json", {"记录编号": "CS-失败", "步骤": fail_rec})
    write(SAMPLE / "步骤乱序" / "说明.md",
          "# 步骤乱序夹具\n\n- 步骤记录-乱序.json：全量回归与逐层装配体验证对调。\n"
          "- 步骤记录-跳步.json：缺系统测试一步。\n- 步骤记录-失败.json：系统测试不通过，其后步骤未执行。\n")

    # 6 低合格率样例（TC-10、TC-11）
    write_json(SAMPLE / "低合格率样例" / "一次合格率记录.json", {
        "记录编号": "DH-20261230-01",
        "步骤记录": [
            {"步骤": "逐层装配体验证", "交付次数": 20, "一次合格次数": 20, "一次合格率": "100%"},
            {"步骤": "系统测试", "交付次数": 10, "一次合格次数": 9, "一次合格率": "90%", "低于门槛": True,
             "处置": "判未通过，修改后重做", "重做后一次合格率": "100%"},
        ],
    })
    write(SAMPLE / "低合格率样例" / "说明.md",
          "# 低合格率样例\n\n系统测试步骤一次合格率 9/10 = 90%，低于 95% 门槛，按 01-测试流程约定 第 4 节判未通过，修改后重做。\n")

    # 7 记录与清单样例（TC-08、TC-19、TC-25）
    write_json(SAMPLE / "记录与清单样例" / "测试记录样例.json", {
        "记录编号": "CS-01", "批次号": "B-20261230-01", "步骤": "系统测试", "结论": "通过",
        "不通过项数": 0, "日志路径": "回归日志.txt", "执行人员": "测试执行人员 2026-12-30"})
    write_json(SAMPLE / "记录与清单样例" / "试跑验证记录样例.json", {
        "记录编号": "SP-01", "批次号": "B-20261230-01", "步骤": "试跑验证", "结论": "通过",
        "不通过项数": 0, "日志路径": "试跑日志.txt", "执行人员": "测试执行人员 2026-12-30"})
    write_json(SAMPLE / "记录与清单样例" / "版本清单样例.json", {
        "版本号": "v1.0", "版本清单": "v1.0 版工具：JZ-01 至 JZ-07 层装配体与 36 件构件",
        "测试结果": "通过", "试跑验证": "通过", "登记日期": "2026-12-30", "确认人": "确认人甲"})

    full = {
        "待发布版本": {"版本号": "v1.0", "登记日期": "2026-12-30", "登记人": "测试执行人员"},
        "版本清单": {"版本号": "v1.0", "版本清单": "v1.0 版工具：JZ-01 至 JZ-07 层装配体与 36 件构件",
                     "测试结果": "通过", "试跑验证": "通过", "登记日期": "2026-12-30", "确认人": "确认人甲"},
        "回归结果": {"批次": "B-20261230-01", "通过项数": 44, "不通过项数": 0, "不通过明细": [],
                     "回归日志路径": "回归日志.txt", "退出码": 0},
        "测试记录": {"记录编号": "CS-01", "批次号": "B-20261230-01", "步骤": "系统测试", "结论": "通过",
                     "不通过项数": 0, "日志路径": "回归日志.txt", "执行人员": "测试执行人员 2026-12-30"},
        "试跑验证记录": {"记录编号": "SP-01", "批次号": "B-20261230-01", "步骤": "试跑验证", "结论": "通过",
                         "不通过项数": 0, "日志路径": "试跑日志.txt", "执行人员": "测试执行人员 2026-12-30"},
    }
    write_json(SAMPLE / "交付记录" / "交付记录-完整.json", full)
    mut = json.loads(json.dumps(full, ensure_ascii=False))
    del mut["版本清单"]["确认人"]
    mut["试跑验证记录"]["结论"] = "不通过"
    mut["试跑验证记录"]["不通过项数"] = 1
    write_json(SAMPLE / "交付记录" / "交付记录-变异.json", mut)

    # 8 回归闭合样例（TC-07）
    log_sample = SAMPLE / "回归闭合样例" / "回归日志-样例.txt"
    write(log_sample, "PASS  样例\n\n合计：44 项，符合 44，不符合 0\n")
    write_json(SAMPLE / "回归闭合样例" / "运行记录-闭合.json", {
        "批次": "B-闭合样例", "通过项数": 44, "不通过项数": 0, "不通过明细": [],
        "回归日志路径": str(log_sample), "退出码": 0})
    write_json(SAMPLE / "回归闭合样例" / "运行记录-缺日志路径.json", {
        "批次": "B-缺日志路径", "通过项数": 44, "不通过项数": 0, "不通过明细": [],
        "回归日志路径": "", "退出码": 0})
    write_json(SAMPLE / "回归闭合样例" / "运行记录-日志未落盘.json", {
        "批次": "B-日志未落盘", "通过项数": 44, "不通过项数": 0, "不通过明细": [],
        "回归日志路径": str(HERE / "回归日志-不存在.txt"), "退出码": 0})

    # 9 接口清单改动样例（TC-26）
    src_list = (REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" /
                "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md")
    text = src_list.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    kept = [ln for ln in lines if not ln.startswith("| `sha8(path) -> 'str'`")]
    write(SAMPLE / "接口清单改动样例" / "01-公共底座组件接口清单-删接口sha8.md", "".join(kept))
    mut_lines = []
    for ln in lines:
        if ln.startswith("| `ensure_utf8() -> 'None'`"):
            ln = ln.replace("GJ-34/00-夹具生成.py", "GJ-34/00-回归测试.py")
        mut_lines.append(ln)
    write(SAMPLE / "接口清单改动样例" / "01-公共底座组件接口清单-改调用点.md", "".join(mut_lines))
    write(SAMPLE / "接口清单改动样例" / "说明.md",
          "# 接口清单改动样例\n\n- 删接口sha8.md：删去 sha8 接口整行（缺项）。\n"
          "- 改调用点.md：ensure_utf8 行调用点 GJ-34/00-夹具生成.py 改写为 GJ-34/00-回归测试.py（不一致）。\n")

    print("夹具已生成：", SAMPLE)
    for d, _, fs in os.walk(SAMPLE):
        rel = Path(d).relative_to(SAMPLE)
        if len(fs) and rel.parts and rel.parts[0] == "装配体":
            continue
        print("  ", rel, len(fs), "files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
