#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-29 敏感材料登记与核对 重做：按 61 第 3 章顺序执行 26 条用例的程序命令，记录原始输出。

人工核对用例（09、10、11、12、16、17、18、19、20、23、24、25、26 的核对部分）由证据文件与核对脚本承载。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = Path(__file__).resolve().parent
SAMPLE = WORK / "样例-重做"
COMP = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-29 敏感材料登记与核对"
ENTRY = f"{COMP}/02-敏感材料.py"
REG = f".ai-agent/work/测试-20261230/测试-GJ-29/登记/敏感材料登记.json"
S = ".ai-agent/work/测试-20261230/测试-GJ-29/样例-重做"

runs: list[dict] = []


def run(case: str, label: str, args: list[str]) -> dict:
    argv = [sys.executable, ENTRY, *args]
    t0 = datetime.now()
    p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    t1 = datetime.now()
    rec = {
        "case": case, "label": label, "argv": argv[1:], "start": t0.isoformat(timespec="seconds"),
        "end": t1.isoformat(timespec="seconds"), "returncode": p.returncode,
        "stdout": p.stdout.strip(), "stderr": p.stderr.strip(),
    }
    runs.append(rec)
    return rec


def reset_dir(p: Path) -> None:
    if p.exists():
        shutil.rmtree(p)


def main() -> None:
    # 清空上次执行产物（仅本作业根内）
    for d in ("登记", "登记-异常", "登记-变异-IF20", "登记-变异-IF21", "干净仓库-变异"):
        reset_dir(WORK / d)
    for f in (SAMPLE / "空登记/敏感材料处置记录.jsonl",):
        if f.exists():
            f.unlink()

    # TC-GJ-29-01
    run("TC-GJ-29-01", "登记受控根内材料甲", [
        "登记", "--registry", REG, "--id", "CL-01", "--name", "材料甲",
        "--location", f"{S}/受控/材料甲.txt", "--scope", "CL-01", "--controlled-root", f"{S}/受控"])

    # TC-GJ-29-02
    run("TC-GJ-29-02", "受控根外登记材料乙", [
        "登记", "--registry", REG, "--id", "CL-02", "--name", "材料乙",
        "--location", f"{S}/公开/材料乙.txt", "--scope", "CL-02", "--controlled-root", f"{S}/受控"])

    # TC-GJ-29-03
    run("TC-GJ-29-03", "登记 --scope 空值", [
        "登记", "--registry", REG, "--id", "CL-03", "--name", "材料丙",
        "--location", f"{S}/受控/材料甲.txt", "--scope", "", "--controlled-root", f"{S}/受控"])

    # TC-GJ-29-04：登记样例 10 份（均在受控根内），再查看
    for i in range(1, 11):
        run("TC-GJ-29-04", f"登记样材{i:02d}", [
            "登记", "--registry", REG, "--id", f"CL-{10 + i}", "--name", f"样材{i:02d}",
            "--location", f"{S}/受控/样材{i:02d}.txt", "--scope", f"CL-{10 + i}",
            "--controlled-root", f"{S}/受控"])
    run("TC-GJ-29-04", "查看登记单", ["查看", "--registry", REG])

    # TC-GJ-29-05
    run("TC-GJ-29-05", "访问 CL-01 有效授权 SQ-01", [
        "访问", "--registry", REG, "--id", "CL-01", "--requester", "张三",
        "--auth-ledger-dir", f"{S}/授权台账", "--auth-id", "SQ-01"])

    # TC-GJ-29-06
    run("TC-GJ-29-06", "访问 CL-01 过期授权 SQ-02", [
        "访问", "--registry", REG, "--id", "CL-01", "--requester", "李四",
        "--auth-ledger-dir", f"{S}/授权台账过期", "--auth-id", "SQ-02"])

    # TC-GJ-29-07
    run("TC-GJ-29-07", "核对公开仓库（命中）", [
        "核对", "--registry", REG, "--repo", f"{S}/公开仓库"])

    # TC-GJ-29-08
    run("TC-GJ-29-08", "核对干净仓库（无命中）", [
        "核对", "--registry", REG, "--repo", f"{S}/干净仓库"])

    # TC-GJ-29-13：六类异常样例依次运行，处置记录集中在 登记-异常/敏感材料处置记录.jsonl
    REX = ".ai-agent/work/测试-20261230/测试-GJ-29/登记-异常/敏感材料登记.json"
    run("TC-GJ-29-13", "异常1 缺字段", [
        "登记", "--registry", REX, "--id", "CL-03", "--name", "材料丙",
        "--location", f"{S}/受控/材料甲.txt", "--scope", "", "--controlled-root", f"{S}/受控"])
    run("TC-GJ-29-13", "异常2 位置不可达", [
        "登记", "--registry", REX, "--id", "CL-04", "--name", "材料丁",
        "--location", f"{S}/不存在/材料丁.txt", "--scope", "CL-04", "--controlled-root", f"{S}/受控"])
    run("TC-GJ-29-13", "异常3 非受控位置", [
        "登记", "--registry", REX, "--id", "CL-02", "--name", "材料乙",
        "--location", f"{S}/公开/材料乙.txt", "--scope", "CL-02", "--controlled-root", f"{S}/受控"])
    # 为异常4、异常5 先合法登记 CL-01 进 登记-异常 登记单（setup，非异常项）
    run("TC-GJ-29-13", "setup 登记 CL-01", [
        "登记", "--registry", REX, "--id", "CL-01", "--name", "材料甲",
        "--location", f"{S}/受控/材料甲.txt", "--scope", "CL-01", "--controlled-root", f"{S}/受控"])
    run("TC-GJ-29-13", "异常4 无授权访问", [
        "访问", "--registry", REX, "--id", "CL-01", "--requester", "李四",
        "--auth-ledger-dir", f"{S}/授权台账过期", "--auth-id", "SQ-02"])
    run("TC-GJ-29-13", "异常5 公开仓库命中", [
        "核对", "--registry", REX, "--repo", f"{S}/公开仓库"])
    empty_reg = WORK / "登记-异常/空登记单.json"
    empty_reg.parent.mkdir(parents=True, exist_ok=True)
    empty_reg.write_text(json.dumps({"items": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run("TC-GJ-29-13", "异常6 登记单为空", [
        "核对", "--registry", ".ai-agent/work/测试-20261230/测试-GJ-29/登记-异常/空登记单.json", "--repo", f"{S}/干净仓库"])

    # TC-GJ-29-14
    run("TC-GJ-29-14", "核对空登记单与干净仓库", [
        "核对", "--registry", f"{S}/空登记/敏感材料登记.json", "--repo", f"{S}/干净仓库"])

    # TC-GJ-29-15
    run("TC-GJ-29-15", "登记位置不可达材料丁", [
        "登记", "--registry", REG, "--id", "CL-04", "--name", "材料丁",
        "--location", f"{S}/不存在/材料丁.txt", "--scope", "CL-04", "--controlled-root", f"{S}/受控"])

    # TC-GJ-29-21
    run("TC-GJ-29-21", "入口 -h", ["-h"])

    # TC-GJ-29-22
    run("TC-GJ-29-22", "核对缺 --repo", ["核对", "--registry", REG])

    # TC-GJ-29-23：变异授权事件台账
    run("TC-GJ-29-23", "访问·台账缺确认人 SQ-03", [
        "访问", "--registry", REG, "--id", "CL-01", "--requester", "张三",
        "--auth-ledger-dir", f"{S}/授权台账变异-缺确认人", "--auth-id", "SQ-03"])
    run("TC-GJ-29-23", "访问·台账授权范围改 CL-99 SQ-04", [
        "访问", "--registry", REG, "--id", "CL-01", "--requester", "张三",
        "--auth-ledger-dir", f"{S}/授权台账变异-改授权范围", "--auth-id", "SQ-04"])

    # TC-GJ-29-24：登记单访问记录删去 访问记录 字段（变异），查看
    M20 = WORK / "登记-变异-IF20"
    M20.mkdir(parents=True, exist_ok=True)
    reg_d = json.loads((WORK / "登记/敏感材料登记.json").read_text(encoding="utf-8"))
    for it in reg_d["items"]:
        if it.get("材料编号") == "CL-01":
            it.pop("访问记录", None)
    (M20 / "敏感材料登记.json").write_text(json.dumps(reg_d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 访问台账变异：删去 授权引证
    ledger_lines = (WORK / "登记/访问台账.jsonl").read_text(encoding="utf-8").splitlines()
    mut_lines = []
    for ln in ledger_lines:
        if ln.strip():
            r = json.loads(ln)
            r.pop("授权引证", None)
            mut_lines.append(json.dumps(r, ensure_ascii=False))
    (M20 / "访问台账-缺授权引证.jsonl").write_text("\n".join(mut_lines) + "\n", encoding="utf-8")
    run("TC-GJ-29-24", "查看·登记单删去访问记录字段", [
        "查看", "--registry", ".ai-agent/work/测试-20261230/测试-GJ-29/登记-变异-IF20/敏感材料登记.json"])
    run("TC-GJ-29-24", "查看·原登记单（对照）", ["查看", "--registry", REG])

    # TC-GJ-29-25：访问台账 1 行变异（删去 授权引证 / 改访问人），组件无读访问台账命令，查看登记单作对照
    M21 = WORK / "登记-变异-IF21"
    M21.mkdir(parents=True, exist_ok=True)
    r0 = json.loads(ledger_lines[0])
    r_mut1 = dict(r0); r_mut1.pop("授权引证", None)
    r_mut2 = dict(r0); r_mut2["访问人"] = "王五"
    (M21 / "访问台账-缺授权引证.jsonl").write_text(json.dumps(r_mut1, ensure_ascii=False) + "\n", encoding="utf-8")
    (M21 / "访问台账-改访问人.jsonl").write_text(json.dumps(r_mut2, ensure_ascii=False) + "\n", encoding="utf-8")
    run("TC-GJ-29-25", "查看·登记单（对照）", ["查看", "--registry", REG])

    # TC-GJ-29-26：干净仓库变异（加入含材料甲文档），核对
    VAR = WORK / "干净仓库-变异"
    shutil.copytree(SAMPLE / "干净仓库", VAR)
    (VAR / "附带-引用.md").write_text("# 附带文档\n\n本文件正文出现材料甲字样。\n", encoding="utf-8")
    run("TC-GJ-29-26", "核对·干净仓库变异（含材料甲）", [
        "核对", "--registry", REG, "--repo", ".ai-agent/work/测试-20261230/测试-GJ-29/干净仓库-变异"])

    (WORK / "原始输出-重做.json").write_text(
        json.dumps(runs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in runs:
        print(f"[{r['case']}] {r['label']} -> {r['returncode']} | {r['stdout'][:120]} {r['stderr'][:120]}")


if __name__ == "__main__":
    main()
