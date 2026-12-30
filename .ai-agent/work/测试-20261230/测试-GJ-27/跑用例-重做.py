# -*- coding: utf-8 -*-
"""GJ-27 构件测试命令执行驱动（2026-12-30 重做）。

按 61-构件测试用例.md 各用例操作命令原文执行，记录退出码、标准输出、标准错误与耗时。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"e:\mywork\business-engineering")
HERE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-27"
S = HERE / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-27 退役归档流程与档案索引"
ENTRY = COMP / "02-退役归档.py"
RAW = HERE / "原始输出"


def run(label: str, args: list[str]) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, str(ENTRY)] + args
    t0 = time.perf_counter()
    cp = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, env=env)
    dt = time.perf_counter() - t0
    out = cp.stdout.decode("utf-8", errors="replace")
    err = cp.stderr.decode("utf-8", errors="replace")
    rec = {"label": label, "args": args, "exit": cp.returncode, "seconds": round(dt, 4),
           "stdout": out, "stderr": err}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{label}.txt").write_text(
        f"命令：python {ENTRY.relative_to(ROOT).as_posix()} {' '.join(args)}\n"
        f"退出码：{cp.returncode}\n耗时秒：{dt:.4f}\n"
        f"--- stdout ---\n{out}\n--- stderr ---\n{err}\n", encoding="utf-8")
    return rec


def main() -> None:
    results: dict[str, object] = {}
    results["TC-GJ-27-01"] = run("TC-GJ-27-01", [
        "退役", "--files", f"{S / '退役' / '旧件甲.md'},{S / '退役' / '旧件乙.md'}",
        "--archive-dir", str(HERE / "档案"), "--active-list", str(S / "在役正本.txt"),
        "--scan-root", str(S / "退役")])
    results["TC-GJ-27-02"] = run("TC-GJ-27-02", [
        "退役", "--files", str(S / "在役" / "在役正本.md"),
        "--archive-dir", str(HERE / "档案-在役"), "--active-list", str(S / "在役正本.txt"),
        "--scan-root", str(S / "在役")])
    results["TC-GJ-27-03"] = run("TC-GJ-27-03", [
        "退役", "--files", str(S / "断链" / "旧件.md"),
        "--archive-dir", str(HERE / "档案-断链"), "--scan-root", str(S / "断链")])

    runs04 = []
    for i in range(1, 11):
        runs04.append(run(f"TC-GJ-27-04-第{i:02d}次", [
            "退役", "--files", f"{S / '退役' / '旧件甲.md'},{S / '退役' / '旧件乙.md'}",
            "--archive-dir", str(HERE / "档案-计时"), "--scan-root", str(S / "退役")]))
    results["TC-GJ-27-04"] = runs04

    results["TC-GJ-27-05"] = run("TC-GJ-27-05", [
        "停用", "--archive-dir", str(HERE / "停用档案"), "--work-root", str(S / "任务根-空"),
        "--data-dir", str(S / "数据"), "--entry", str(ENTRY)])
    results["TC-GJ-27-06"] = run("TC-GJ-27-06", [
        "停用", "--archive-dir", str(HERE / "停用档案-在编"), "--work-root", str(S / "任务根-在编"),
        "--data-dir", str(S / "数据")])
    results["TC-GJ-27-07"] = run("TC-GJ-27-07", [
        "查询", "--archive-dir", str(HERE / "无索引档案"), "--keyword", "文档"])
    results["TC-GJ-27-08a"] = run("TC-GJ-27-08a", [
        "查询", "--archive-dir", str(HERE / "停用档案"), "--keyword", "文档"])
    results["TC-GJ-27-08b"] = run("TC-GJ-27-08b", [
        "查询", "--archive-dir", str(HERE / "停用档案"), "--keyword", "无此关键词"])

    # TC-13 五类异常逐项
    r13 = {}
    r13["缺参数"] = run("TC-GJ-27-13-缺参数", [
        "退役", "--archive-dir", str(HERE / "异常-缺参数")])
    r13["待退役文件不在"] = run("TC-GJ-27-13-待退役文件不在", [
        "退役", "--files", str(S / "缺失" / "旧件无.md"),
        "--archive-dir", str(HERE / "档案-缺失"), "--scan-root", str(S / "缺失")])
    r13["命中在役正本"] = run("TC-GJ-27-13-命中在役正本", [
        "退役", "--files", str(S / "在役" / "在役正本.md"),
        "--archive-dir", str(HERE / "档案-在役"), "--active-list", str(S / "在役正本.txt"),
        "--scan-root", str(S / "在役")])
    r13["断链命中"] = run("TC-GJ-27-13-断链命中", [
        "断链核对", "--names", "旧件.md", "--scan-root", str(S / "断链")])
    r13["在编非零"] = run("TC-GJ-27-13-在编非零", [
        "停用", "--archive-dir", str(HERE / "停用档案-在编"), "--work-root", str(S / "任务根-在编"),
        "--data-dir", str(S / "数据")])
    results["TC-GJ-27-13"] = r13

    results["TC-GJ-27-14"] = run("TC-GJ-27-14", [
        "停用", "--archive-dir", str(HERE / "停用档案-反例"), "--work-root", str(S / "任务根-在编"),
        "--data-dir", str(S / "数据")])
    results["TC-GJ-27-15"] = run("TC-GJ-27-15", [
        "退役", "--files", str(S / "缺失" / "旧件无.md"),
        "--archive-dir", str(HERE / "档案-缺失"), "--scan-root", str(S / "缺失")])
    results["TC-GJ-27-20"] = run("TC-GJ-27-20", [
        "停用", "--archive-dir", str(HERE / "停用档案-未结"), "--work-root", str(S / "任务根-在编"),
        "--data-dir", str(S / "数据")])
    results["TC-GJ-27-21"] = run("TC-GJ-27-21", ["-h"])
    results["TC-GJ-27-22"] = run("TC-GJ-27-22", [
        "断链核对", "--scan-root", str(S / "退役")])

    # TC-18 配套运行：以确认登记样例运行停用，查输出是否登记确认人实名等
    results["TC-GJ-27-18-run"] = run("TC-GJ-27-18-停用", [
        "停用", "--archive-dir", str(HERE / "停用档案-确认登记"), "--work-root", str(S / "任务根-空"),
        "--data-dir", str(S / "数据"), "--entry", str(ENTRY)])

    (HERE / "原始输出-重做.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for k, v in results.items():
        if isinstance(v, dict):
            print(k, v.get("exit"), v.get("seconds"))
        elif isinstance(v, list):
            print(k, [x["exit"] for x in v], round(sum(x["seconds"] for x in v), 4))
        elif isinstance(v, dict):
            pass
    for k, v in results["TC-GJ-27-13"].items():
        print("TC-13", k, v["exit"], v["seconds"])


if __name__ == "__main__":
    main()
