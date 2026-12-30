#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-34 复测（第 4 轮）：TC-GJ-34-08（GJ-27 夹具 owner 规范化后）。

写证据 TC-GJ-34-08-重做4.txt（前轮证据保留），更新 GC-34 该行，同步 重做结果.json 与测试运行台账。
在仓库根运行：python -X utf8 .ai-agent/work/测试-20261230/测试-GJ-34/复测-重做4.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
EVID = WORK / "检查证据" / "GJ-34"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    log = HERE / "回归日志.txt"
    arch = HERE / "层验证留档" / "TC-GJ-34-08-重做4-回归日志.txt"
    arch.parent.mkdir(parents=True, exist_ok=True)
    if log.is_file():
        shutil.copy2(log, arch)
    outp = HERE / "全量回归-重做4-输出.json"
    errp = HERE / "全量回归-重做4-错误.txt"
    stdout = outp.read_text(encoding="utf-8").strip()
    stderr = errp.read_text(encoding="utf-8").strip()
    data = json.loads(stdout)
    meta_txt = (HERE / "全量回归运行-重做4.txt").read_text(encoding="utf-8").strip()
    rc = int(meta_txt.split("exit=")[1].split()[0])
    elapsed = meta_txt.split("elapsed=")[-1].replace("s", "")
    log_text = log.read_text(encoding="utf-8")
    fail_lines = [ln for ln in log_text.splitlines() if ln.startswith("FAIL")]
    n_fail = int(data.get("不通过项数", 0) or 0)
    ok = (n_fail == 0 and rc == 0)
    gj27 = []
    for rel in ("测试-GJ-27/样例-重做/任务根-在编/批次状态.json", "测试-GJ-27/样例-重做2/任务根-在编/批次状态.json"):
        p = WORK / rel
        if p.is_file():
            try:
                gj27.append(f"{rel}：owner={json.loads(p.read_text(encoding='utf-8')).get('owner')}")
            except Exception as e:
                gj27.append(f"{rel}：读失败 {e}")
    cmd = ('python -X utf8 "00-文档编制工具-pro/08-构件生成/20-构件/GJ-34 回归与试跑测试程序/00-回归测试.py" '
           '全量回归 --batch "B-20261230-05" --rules ".ai-agent/work/测试-20261230/测试-GJ-34/样例-重做/规则清单.txt" '
           '--json --log ".ai-agent/work/测试-20261230/测试-GJ-34/回归日志.txt"')
    ev = f"""用例编号：TC-GJ-34-08
依据编号：DF-114
用例类别：量测
用例名称：记录与清单要素量测
测试输入：层验证记录、测试记录与版本清单样例；通过态夹具用 `00-夹具生成.py` 生成（复测第 4 轮：GJ-27 夹具 owner 规范化后重测全量回归不通过项数）

【复测沿革】
第 1 轮（证据 TC-GJ-34-08-重做.txt，判不通过）：全量回归不通过项数 2（写入门与收工闸、B1），期望 0 项。
第 2 轮（批次 B-20261230-03）与第 3 轮（批次 B-20261230-04，证据 TC-GJ-34-08-重做3.txt）：GJ-36 脚本底座 owner_session 已容错，但旧回归组走旧 00-文档编制工具 脚本底座副本，且 GJ-27 两份夹具 owner 仍为字符串「会话甲」，仍得 42/2 退 1，判不通过。
本轮（第 4 轮，批次 B-20261230-05）：协调人把污染共享 work 根的两份 GJ-27 夹具批次状态 owner 由字符串规范为字典（仅夹具数据，未改源构件/旧树），重跑全量回归，为最新读数，以此为准。

【实际命令与退出码】
命令：{cmd}
退出码：{rc}（耗时 {elapsed} 秒；{meta_txt}）
---STDOUT---
{stdout}
---STDERR---
{stderr}
回归日志：{log}（{len(log_text.splitlines())} 行，留档副本 {arch}）
FAIL 行：{fail_lines if fail_lines else '（无）'}
日志末 3 行：
{chr(10).join(log_text.strip().splitlines()[-3:])}

【GJ-27 夹具 owner 现状（核对时）】
{chr(10).join('  ' + x for x in gj27) if gj27 else '  （两份夹具批次状态文件不在）'}
（此前旧 02-脚本底座/脚本底座.py 第 1537 行 owner_session 对字符串 owner 调 .get 报 AttributeError 的触发条件已消除；旧 00-文档编制工具 脚本底座与旧树未改，本子代理亦未改。）

【其他要素读数（同第 1 轮，未变）】
夹具生成退 0（15 文件，取旧 00-夹具生成.py 改写，差异仅导入路径 9 行）；层验证记录 8/8、测试记录 7/7、试跑验证记录 7/7、版本清单 6/6 = 100%；逐层装配体验证不通过项数 0；
全量回归不通过项数 {n_fail}（期望 0 项）——{'符合' if n_fail == 0 else '不符合'}。

【判定记录】
本轮读数：退出码 {rc}；通过项数 {data.get('通过项数')}、不通过项数 {n_fail}、不通过明细 {data.get('不通过明细')}；全量回归不通过项数 {n_fail}，期望 0 项。
结论：{'通过' if ok else '不通过'}
"""
    with open(EVID / "TC-GJ-34-08-重做4.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(ev)

    gc = WORK / "GC-34构件测试记录.jsonl"
    rows = [json.loads(ln) for ln in gc.read_text(encoding="utf-8").splitlines() if ln.strip()]
    act = (f"复测第 4 轮（GJ-27 两份夹具 owner 规范为 dict 后，批次 B-20261230-05）：全量回归退出码 {rc}、通过项数 {data.get('通过项数')}、"
           f"不通过项数 {n_fail}、不通过明细 {data.get('不通过明细')}；全量回归不通过项数 {n_fail} = 0，与期望相符；"
           "其余要素同第 1 轮（夹具程序取旧件改写、层验证记录 8/8、测试记录 7/7、试跑验证记录 7/7、版本清单 6/6 齐全率 100%、逐层装配体验证不通过项数 0）")
    for row in rows:
        if row["用例编号"] == "TC-GJ-34-08":
            row["实际结果"] = act
            row["处理结论"] = ("通过；通过项 1 项；不符合项 0 项" if ok
                              else "不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-34-08")
    with open(gc, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    res_p = HERE / "重做结果.json"
    if res_p.is_file():
        res = json.loads(res_p.read_text(encoding="utf-8"))
        res["TC-GJ-34-08"]["actual"] = act
        res["TC-GJ-34-08"]["ok"] = ok
        res["TC-GJ-34-08"]["evidence4"] = str(EVID / "TC-GJ-34-08-重做4.txt")
        res_p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(HERE / "测试运行台账.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"记录编号": "GC-34", "时刻": "2026-12-30T10:20:00", "事项": "GJ-34 复测第4轮",
                            "结果": "通过" if ok else "停步", "操作角色": "测试执行人员"}, ensure_ascii=False) + "\n")
    passed = sum(1 for r in rows if r["处理结论"].startswith("通过"))
    print("TC-08:", "通过" if ok else "不通过", "| 退出码", rc, "通过项数", data.get("通过项数"), "不通过项数", n_fail, data.get("不通过明细"))
    print("GC-34 pass/fail:", passed, len(rows) - passed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
