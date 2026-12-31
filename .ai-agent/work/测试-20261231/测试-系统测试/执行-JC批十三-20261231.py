#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令检查批十三重判（2026-12-31）。

按《01-系统测试规程》v2.5 第 3.7.6 节第 4 条与 01 相关方需求编制说明 §8 第 2 条口径：
记 0 项与 100% 的合规指标按全量核对，不设样本下限；只有要统计的比率才定样本下限。
批十二 11 条按样本下限定为需求缺口的用例中 10 条改记通过（读数沿用批十二证据）：
TC-JC-09、12、14、16、18、19、39、41、55 为 100% 合规指标，TC-JC-10 为 0 个指标（80 个 py 文件全量扫描 0 个）；
TC-JC-40 维持需求缺口，理由为入口页工期写「本轮会话」无时长基准。
先另存旧证据（执行结果.json/.txt）到 归档-批十二口径-20261231/，再覆写执行结果。
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
EVID = WORK / "检查证据/系统测试"
ARCH = WORK / "归档-批十二口径-20261231"
LEDGER = WORK / "测试运行台账.jsonl"
SUMMARY = HERE / "系统测试-命令检查-批十三汇总-20261231.json"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

REDJUDGE = ["TC-JC-09", "TC-JC-10", "TC-JC-12", "TC-JC-14", "TC-JC-16",
            "TC-JC-18", "TC-JC-19", "TC-JC-39", "TC-JC-41", "TC-JC-55"]
KEEP40 = "TC-JC-40"
EXPECT = {"合计": 73, "通过": 55, "需求缺口": 18, "不符合项": 0, "待定": 0}

NOTE_PASS = ("按《01-系统测试规程》v2.5 第 3.7.6 节第 4 条：记 0 项与 100% 的合规指标按全量核对，"
             "不设样本下限。批十二实得读数沿用，批十三改记通过，依确认记录 QR-13（待确认人签认）。")
NOTE_40 = ("按《01-系统测试规程》v2.5 第 3.7.6 节第 4 条：记 0 项与 100% 的合规指标按全量核对，"
           "不设样本下限。入口页工期写「本轮会话」，无时长基准，维持需求缺口。"
           "批十三改定依确认记录 QR-13（待确认人签认）。")


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def archive_old(cid: str) -> None:
    dst = ARCH / "检查证据-系统测试" / cid
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("执行结果.json", "执行结果.txt"):
        src = EVID / cid / name
        tgt = dst / name
        if src.is_file() and not tgt.exists():
            shutil.copy2(src, tgt)


def write_result(old: dict, cid: str) -> None:
    d = EVID / cid
    (d / "执行结果.json").write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"{cid} {old['用例名称']}（{old['指标编号']}）", "",
             f"期望结果：{old['期望结果']}",
             f"判定方式：{old['判定方式']}",
             f"取数对象：{old.get('取数对象', '')}",
             f"执行命令：{old.get('执行命令', '无命令')}",
             f"退出码：{old.get('退出码', '无命令')}",
             f"实际结果：{old.get('实际结果', '')}",
             f"处理结论：{old.get('处理结论', '')}",
             f"差异或缺项：{old.get('差异或缺项', '无')}",
             f"口径备注：{old.get('口径备注', '无')}",
             f"证据：{'; '.join(old.get('证据', [])) if old.get('证据') else '无'}", ""]
    (d / "执行结果.txt").write_text("\n".join(lines), encoding="utf-8")


def read9() -> dict[str, tuple[str, str]]:
    """从批十二证据汇总文件复算 9 条读数，返回 用例编号 -> (实际结果, 读数摘要)。"""
    out: dict[str, tuple[str, str]] = {}

    j = load(EVID / "TC-JC-09/跨平台运行记录汇总.json")
    n, ok, rate = j["步骤数"], j["通过"], j["通过率"]
    dist = j.get("平台分布", {})
    assert n == 7 and ok == 7 and rate == 100.0, j
    out["TC-JC-09"] = (
        f"实得跨平台运行记录 {n} 步（Windows {dist.get('Windows', 0)} 步、macOS {dist.get('macOS', 0)} 步），"
        f"通过 {ok} 步，通过率 {rate}%；按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-10/平台差异文件清单.json")
    n, hits, branch = j["扫描 py 文件数"], j["平台差异文件清单"], j.get("多平台适配分支文件", [])
    assert n == 80 and len(hits) == 0, j
    branch_names = "、".join(Path(x).name for x in branch) or "无"
    out["TC-JC-10"] = (
        f"全量静态扫描 {n} 个 py 文件，平台专有路径或分支 {len(hits)} 处，换平台改动文件数 {len(hits)} 个；"
        f"多平台适配分支文件 {len(branch)} 个（{branch_names}）已按运行系统分支适配，不需改动；"
        f"Windows、Git Bash、Python 3 运行正常，macOS 运行记录见 TC-JC-09 证据 6 步通过。"
        f"按 0 项合规指标全量核对，不设样本下限，读数达期望值域 0 个。",
        f"全量 {n} 文件 0 个")

    j = load(EVID / "TC-JC-12/依赖缺失处置记录.json")
    n, ok, rate = j["用例数"], j["正确处置数"], j["正确率"]
    assert n == 2 and ok == 2 and rate == 100.0, j
    out["TC-JC-12"] = (
        f"注入必需依赖缺失与可选依赖缺失两类用例，正确处置 {ok}/{n} = {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-14/外部接口变更清单.json")
    n, miss = j["变更数"], j["漏识别数"]
    ok = n - miss
    rate = round(ok / n * 100, 1) if n else 0
    assert n == 2 and ok == 2 and rate == 100.0, j
    out["TC-JC-14"] = (
        f"两版接口清单比对出变更项 {n} 项，逐条登记，漏识别 {miss} 项，识别率 {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-16/旧版本数据读取汇总.json")
    n, ok, rate = j["旧版样本数"], j["读取成功"], j["可读率"]
    assert n == 77 and ok == 77 and rate == 100.0, j
    out["TC-JC-16"] = (
        f"抽取旧版数据 {n} 份，读取成功 {ok} 份，可读率 {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-18/旧版证据抽查汇总.json")
    n, ok, rate = j["归档旧编号证据目录"], j["可回溯"], j["可追溯率"]
    assert n == 28 and ok == 28 and rate == 100.0, j
    out["TC-JC-18"] = (
        f"抽查旧版证据 {n} 条，可回溯 {ok} 条，可追溯率 {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-19/升级回退记录.json")
    n, ok, rate = j["升级回退次数"], j["成功回退"], j["成功率"]
    assert n == 1 and ok == 1 and rate == 100.0, j
    out["TC-JC-19"] = (
        f"升级失败注入后自动回退，记录状态「{j.get('升级记录状态', '')}」、回退完成 {j.get('回退完成')}，"
        f"文件恢复一致 {j.get('文件恢复一致')}；成功率 {ok}/{n} = {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-39/开工记录核对.json")
    n, ok = j["开工记录数"], j["两栏非空份数"]
    rate = round(ok / n * 100, 1) if n else 0
    assert n == 1 and ok == 1 and rate == 100.0, j
    out["TC-JC-39"] = (
        f"开工记录 {n} 份，工期与范围两栏非空 {ok} 份，填写率 {ok}/{n} = {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-41/超限告知与重约记录.json")
    n, ok = j["超限次数"], j["已告知重约次数"]
    rate = round(ok / n * 100, 1) if n else 0
    assert n == 1 and ok == 1 and rate == 100.0, j
    out["TC-JC-41"] = (
        f"核对超限告知记录 {ok} 份，预告与重约两栏齐全，告知重约率 {ok}/{n} = {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")

    j = load(EVID / "TC-JC-55/退役清单核对.json")
    n, ok, rate = j["应列项数"], j["齐全项数"], j["完整率"]
    assert n == 7 and ok == 7 and rate == 100.0, j
    out["TC-JC-55"] = (
        f"退役清单列 {n} 项，齐全 {ok} 项，完整率 {rate}%；"
        f"按 100% 合规指标全量核对，不设样本下限，读数达期望值域 100%。",
        f"{ok}/{n}")
    return out


def append_ledger(item: str, result: str) -> bool:
    lines = LEDGER.read_text(encoding="utf-8").splitlines() if LEDGER.exists() else []
    for ln in lines:
        try:
            if json.loads(ln).get("事项") == item:
                return False
        except Exception:
            continue
    rec = {"记录编号": "CS-01", "时刻": NOW, "事项": item, "结果": result, "操作角色": "工具维护者"}
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def classify(res: dict) -> str:
    c = res.get("处理结论", "")
    if c.startswith("通过"):
        return "通过"
    if c.startswith("需求缺口"):
        return "需求缺口"
    if c.startswith("不通过"):
        return "不符合项"
    return "待定"


def main() -> int:
    readings = read9()

    # 一、另存旧证据并覆写 9 条
    for cid in REDJUDGE:
        archive_old(cid)
        old = load(EVID / cid / "执行结果.json")
        actual, frac = readings[cid]
        if cid == "TC-JC-10":
            old["取数对象"] = "平台差异文件清单（全量扫描 80 个 py 文件；Windows、Git Bash、Python 3 运行记录与 macOS 运行记录）"
        old["实际结果"] = actual
        old["处理结论"] = "通过；通过项 1 项；不符合项 0 项"
        old["差异或缺项"] = "无"
        old["口径备注"] = NOTE_PASS
        old["时刻"] = NOW
        write_result(old, cid)
        print(f"[重判] {cid} {frac} -> 通过")

    # 二、TC-JC-40 维持需求缺口，理由改写；旧证据另存
    archive_old(KEEP40)
    j40 = load(EVID / KEEP40 / "开工约定与办理时刻核对.json")
    n40 = j40.get("实得样本", 1)
    steps40 = j40.get("办理时刻", {}).get("步骤数")
    old40 = load(EVID / KEEP40 / "执行结果.json")
    old40["实际结果"] = (f"实得开工约定记录 {n40} 份（入口文件「预算与范围」栏工期写「本轮会话」，无时长基准）；"
                         f"办理时刻 {steps40} 步。实际用时守约率无时长基准可比，无法取数。")
    old40["处理结论"] = "需求缺口；不符合项 0 项"
    old40["差异或缺项"] = "入口页工期写「本轮会话」，无时长基准，不是样本 1 份的问题"
    old40["口径备注"] = NOTE_40
    old40["时刻"] = NOW
    write_result(old40, KEEP40)
    print("[维持] TC-JC-40 需求缺口（工期写「本轮会话」无时长基准）")

    # 三、核验 TC-JC-10 已重判通过
    r10 = load(EVID / "TC-JC-10/执行结果.json")
    assert classify(r10) == "通过", r10.get("处理结论")
    print("[已判] TC-JC-10 全量 80 文件 0 个 -> 通过")

    # 四、汇总：扫描 73 条执行结果
    by: dict[str, list[str]] = {"通过": [], "需求缺口": [], "不符合项": [], "待定": []}
    for i in range(1, 74):
        cid = f"TC-JC-{i:02d}"
        p = EVID / cid / "执行结果.json"
        if not p.is_file():
            raise SystemExit(f"缺证据：{p}")
        by[classify(load(p))].append(cid)
    summary = {"时刻": NOW, "合计": sum(len(v) for v in by.values()),
               "通过": len(by["通过"]), "需求缺口": len(by["需求缺口"]),
               "不符合项": len(by["不符合项"]), "待定": len(by["待定"]),
               "通过明细": sorted(by["通过"]), "需求缺口明细": sorted(by["需求缺口"]),
               "不符合项明细": sorted(by["不符合项"]), "待定明细": sorted(by["待定"])}
    for k, v in EXPECT.items():
        if summary[k] != v:
            raise SystemExit(f"计数不符：{k} 期望 {v} 实得 {summary[k]}")
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 五、台账追加一行（不删旧行）
    added = append_ledger("系统测试 用例执行（批十三重判）", "通过")
    print(f"[台账] 追加一行：{added}")

    # 六、归档说明
    ARCH.mkdir(parents=True, exist_ok=True)
    readme = ARCH / "README.md"
    if not readme.exists():
        readme.write_text(
            "# 批十二口径旧证据归档（2026-12-31）\n\n"
            "本目录存放批十三重判前按《01-系统测试规程》v2.4 第 3.7.6 节第 4 条样本下限定为需求缺口的执行结果原件，"
            "供查询旧证据。\n\n"
            "| 项 | 位置 | 说明 |\n|---|---|---|\n"
            "| 旧执行结果 | `检查证据-系统测试/<用例编号>/执行结果.json` 与 `.txt` | "
            "批十二 2026-12-31T22:42:48 口径原件；10 条重判通过与 TC-JC-40 改理由前的文本 |\n\n"
            "现行执行结果仍在 `检查证据/系统测试/<用例编号>/`，由批十三脚本覆写。\n",
            encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
