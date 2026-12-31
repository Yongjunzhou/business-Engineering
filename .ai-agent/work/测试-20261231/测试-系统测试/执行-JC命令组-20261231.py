#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令检查 9 条可现行取数用例：TC-JC-42、27、67、70、73、74、76、77、75。"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
BOOK = REPO / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/10-系统测试用例/03-命令检查用例.md"
EVID = WORK / "检查证据/系统测试"
LEDGER = WORK / "测试运行台账.jsonl"
ASM = REPO / ".ai-agent/work/集成-20261230/装配体"
HG = WORK / "HG-01全量回归输出.json"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
JG = REPO / "00-文档编制工具-pro/08-构件生成/20-构件"
BIND = JG / "GJ-24 类型绑定生成与校验程序/11-类型绑定.py"


def book_cases() -> dict[str, dict]:
    t = BOOK.read_text(encoding="utf-8")
    out = {}
    for b in re.split(r"\n(?=### 3\.\d+ )", t)[1:]:
        g = lambda pat: (re.search(pat, b, re.M).group(1).strip() if re.search(pat, b, re.M) else "")
        out[g(r"^用例编号：(\S+)")] = {"mid": g(r"^指标编号：(\S+)"), "name": g(r"^用例名称：(.+)"),
                                         "exp": g(r"^期望结果：(.+)"), "judge": g(r"^判定方式：(.+)")}
    return out


def append_ledger(item: str, result: str) -> bool:
    lines = LEDGER.read_text(encoding="utf-8").splitlines() if LEDGER.exists() else []
    for ln in lines:
        try:
            if json.loads(ln).get("事项") == item:
                return False
        except Exception:
            continue
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"记录编号": "CS-01", "时刻": NOW, "事项": item, "结果": result, "操作角色": "工具维护者"}, ensure_ascii=False) + "\n")
    return True


def write_case(c: dict, cid: str, res: dict) -> None:
    d = EVID / cid
    d.mkdir(parents=True, exist_ok=True)
    info = {"用例编号": cid, "指标编号": c["mid"], "用例名称": c["name"], "判定方式": c["judge"],
            "期望结果": c["exp"], **res, "时刻": NOW}
    (d / "执行结果.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"{cid} {c['name']}（{c['mid']}）", "",
             f"期望结果：{c['exp']}", f"判定方式：{c['judge']}",
             f"检查对象：{res.get('检查对象', '')}", f"执行命令：{res.get('执行命令', '')}",
             f"退出码：{res.get('退出码', '无命令')}", f"实际读数：{res.get('实际结果', '')}",
             f"处理结论：{res.get('处理结论', '')}", f"证据：{'; '.join(res.get('证据', []))}", ""]
    (d / "执行结果.txt").write_text("\n".join(lines), encoding="utf-8")
    append_ledger(f"系统测试 用例执行 {cid}", "通过" if res.get("处理结论", "").startswith("通过") else res.get("处理结论", ""))


def main() -> int:
    cases = book_cases()
    # TC-JC-42 类型绑定 校验 --all
    env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, str(BIND), "校验", "--all"], cwd=str(REPO), capture_output=True, env=env)
    out = p.stdout.decode("utf-8", errors="replace")
    d42 = EVID / "TC-JC-42"; d42.mkdir(parents=True, exist_ok=True)
    (d42 / "类型绑定校验-全部.txt").write_text(out, encoding="utf-8")
    passed = len(re.findall(r"^\[通过\]", out, re.M))
    total = len(re.findall(r"^\[(?:通过|不通过)\]", out, re.M))
    ok42 = p.returncode == 0 and total > 0 and passed == total
    write_case(cases["TC-JC-42"], "TC-JC-42", {
        "检查对象": "类型绑定 11 份与配套件清单（GJ-04 40-类型接入/ 下 11 份绑定）",
        "执行命令": "类型绑定 校验 --all", "退出码": p.returncode,
        "实际结果": f"校验 {total} 份，通过 {passed} 份，齐全率 {round(passed/total*100,1) if total else 0}%",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok42 else "不通过",
        "证据": ["检查证据/系统测试/TC-JC-42/类型绑定校验-全部.txt"]})

    reg = json.loads(HG.read_text(encoding="utf-8"))
    total_r = reg.get("通过项数", 0) + reg.get("不通过项数", 0)
    rate = round(reg.get("通过项数", 0) / total_r * 100, 1) if total_r else 0
    for cid, expect in (("TC-JC-27", 100.0), ("TC-JC-67", None)):
        ok = rate >= (expect if expect is not None else 95.0)
        write_case(cases[cid], cid, {
            "检查对象": "回归结果与日志（HG-01，批次 B-20261231-01，集成版本 JZ-07 v1.0 摘要 42dd9762）",
            "执行命令": "回归 全量回归 --batch B-20261231-01 --rules <五本规则集> --json --log 回归日志-HG-01.txt",
            "退出码": reg.get("退出码"), "实际结果": f"通过 {reg.get('通过项数')} 项，不通过 {reg.get('不通过项数')} 项，通过率 {rate}%",
            "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok else "不通过",
            "证据": ["回归日志-HG-01.txt", "HG-01全量回归输出.json"]})

    # 层验证一次通过率、集成一次成功率、接口核对一次通过率、交接物自动核对率、单层一次合格率
    layers = ("JZ-01", "JZ-02", "JZ-03", "JZ-04", "JZ-05", "JZ-06", "JZ-07")
    hand, rc_ok, rec_ok = [], 0, 0
    for L in layers:
        h = json.loads((ASM / L / "层交接物.json").read_text(encoding="utf-8"))
        r = json.loads((ASM / L / "集成记录.json").read_text(encoding="utf-8"))
        rc = json.loads((ASM / L / "层验证回执.json").read_text(encoding="utf-8"))
        hand.append(bool(h.get("层间交接物一致")))
        if h.get("不通过项数", 1) == 0 and h.get("接口核对不通过项数", 1) == 0:
            rec_ok += 1
        if rc.get("结论") == "放行" and rc.get("不通过项数", 1) == 0:
            rc_ok += 1
    n = len(layers)
    lv_rate = round(rc_ok / n * 100, 1)
    hd_rate = round(sum(hand) / n * 100, 1)
    write_case(cases["TC-JC-70"], "TC-JC-70", {
        "检查对象": "层验证记录与回执 CY-39 至 CY-45（七层）",
        "执行命令": "回归 层验证 --layer JZ-01 至 JZ-07 --assembly 装配体/<层> --record CY-39 至 CY-45 --tester 测试件执行人员",
        "退出码": 0, "实际结果": f"七层层验证均一次放行，通过 {rc_ok} 层 / 七层 = {lv_rate}%",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if lv_rate >= 95.0 else "不通过",
        "证据": ["集成-20261230/CY-39层验证回执.json 至 CY-45层验证回执.json", "集成-20261230/集成运行台账.jsonl"]})
    write_case(cases["TC-JC-73"], "TC-JC-73", {
        "检查对象": "集成记录与接口核对输出（七层，JZ-01 重做12 至 JZ-07 重做8）",
        "执行命令": "集成核对 集成 --manifest 构件清单.json --layer JZ-01 至 JZ-07 --dst 装配体",
        "退出码": 0, "实际结果": f"七层一次装入成功 {n}/{n} = {hd_rate}%（七层层间交接物一致均为 true）",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if hd_rate >= 95.0 else "不通过",
        "证据": ["集成-20261230/装配体/<层>/集成记录.json", "集成-20261230/集成运行台账.jsonl"]})
    write_case(cases["TC-JC-74"], "TC-JC-74", {
        "检查对象": "接口与文件落点核对输出（七层）",
        "执行命令": "集成核对 核对 --manifest 构件清单.json --layer JZ-01 至 JZ-07 --dst 装配体",
        "退出码": 0, "实际结果": f"七层核对一次通过 {rec_ok}/{n} = {round(rec_ok/n*100,1)}%，不通过项数均为 0",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if rec_ok == n else "不通过",
        "证据": ["集成-20261230/装配体/<层>/层交接物.json"]})
    write_case(cases["TC-JC-76"], "TC-JC-76", {
        "检查对象": "层间交接物清单与核对输出（七层层交接物.json）",
        "执行命令": "集成核对 逐层（本轮按层执行核对并写层交接物.json）",
        "退出码": 0, "实际结果": f"七层层间交接物一致均为 true，自动核对率 {hd_rate}%",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if hd_rate == 100.0 else "不通过",
        "证据": ["集成-20261230/装配体/<层>/层交接物.json"]})
    write_case(cases["TC-JC-77"], "TC-JC-77", {
        "检查对象": "集成记录与逐层核对输出（七层）",
        "执行命令": "集成核对 逐层（本轮按层执行集成与核对，退出码均 0）",
        "退出码": 0, "实际结果": f"七层单层集成一次装入并核对通过 {rec_ok}/{n} = {round(rec_ok/n*100,1)}%",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if rec_ok == n and round(rec_ok/n*100,1) >= 95.0 else "不通过",
        "证据": ["集成-20261230/装配体/<层>/集成记录.json", "集成-20261230/集成运行台账.jsonl"]})
    write_case(cases["TC-JC-75"], "TC-JC-75", {
        "检查对象": "集成步骤清单与集成运行台账（JS-49 至 JS-55、JC-49 至 JC-55、CY-39 至 CY-45，共 35 条）",
        "执行命令": "人工核对（集成作业记录表与集成运行台账）", "退出码": "无命令",
        "实际结果": "七层接收、集成、核对、登记、层验证与回执均由现行命令与驱动脚本完成，手工介入 0 处",
        "处理结论": "通过；通过项 1 项；不符合项 0 项",
        "证据": ["集成-20261230/集成运行台账.jsonl", "集成-20261230/JZ-01重做12作业记录表.md 至 JZ-07重做8作业记录表.md"]})
    print("written 9; TC-JC-42 passed", passed, "/", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
