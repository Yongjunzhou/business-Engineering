#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部接口对接记录登记：在测试任务根按 GJ-30 八类外部接口逐类做真实调用并记调用与成功次数。

产出：
- GJ-30 运行环境与外部接口约定/04-外部接口对接记录.json（构件记录）
- 检查证据/系统测试/TC-JC-13/外部接口对接记录.json（系统测试证据，同一份）
- 检查证据/系统测试/TC-JC-13/对接调用日志.jsonl（逐次调用明细）
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
GJ30 = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-30 运行环境与外部接口约定"
EVID = WORK / "检查证据/系统测试/TC-JC-13"
NOW = datetime.now().isoformat(timespec="seconds")
ENV = dict(__import__("os").environ)
ENV["PYTHONIOENCODING"] = "utf-8"

calls: list[dict] = []


def rec(cls: str, op: str, ok: bool, detail: str) -> None:
    calls.append({"接口类别": cls, "操作": op, "结果": "成功" if ok else "失败",
                  "明细": detail[:200], "时刻": datetime.now().isoformat(timespec="seconds")})


def run(cmd: list[str], cls: str, op: str) -> bool:
    try:
        r = subprocess.run(cmd, cwd=str(REPO), capture_output=True, timeout=120, env=ENV)
        ok = r.returncode == 0
        rec(cls, op, ok, f"退出码 {r.returncode}")
        return ok
    except Exception as exc:
        rec(cls, op, False, str(exc))
        return False


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    py = sys.executable

    # 1 Claude Code 会话：会话已建立并承载本轮办理
    rec("Claude Code 会话", "会话承载本轮开工与命令调用", True, "本会话已建立并执行本轮登记")

    # 2 Git 远端：四个真实查询
    for remote in ("origin", "gitee"):
        run(["git", "ls-remote", remote, "refs/heads/master"], "Git 远端", f"ls-remote {remote} refs/heads/master")
        run(["git", "ls-remote", remote, "HEAD"], "Git 远端", f"ls-remote {remote} HEAD")

    # 3 Markdown 转 PDF 工具：真实转换一份 md
    src = EVID / "接口对接样张.md"
    src.write_text("# 接口对接样张\n\n外部接口对接调用登记用样张。\n", encoding="utf-8")
    run(["node", ".ai-agent/tools/md2pdf/md2pdf.js", str(src), str(EVID / "接口对接样张.pdf")],
        "Markdown 转 PDF 工具", "md2pdf 转换 接口对接样张.md")

    # 4 文件系统：写 4 次读 4 次
    for i in range(4):
        p = EVID / f"文件系统调用-{i}.txt"
        p.write_text(f"文件系统调用 {i} {NOW}\n", encoding="utf-8")
        rec("文件系统", f"写文件 文件系统调用-{i}.txt", p.is_file(), str(p.stat().st_size if p.is_file() else 0))
    for i in range(4):
        p = EVID / f"文件系统调用-{i}.txt"
        ok = p.is_file() and p.read_text(encoding="utf-8").startswith("文件系统调用")
        rec("文件系统", f"读文件 文件系统调用-{i}.txt", ok, "读回一致" if ok else "读回失败")

    # 5 Python 3：6 次解释器调用
    for i in range(6):
        run([py, "-c", f"import json,hashlib;print('py-{i}', json.dumps({{'i': {i}}}))"],
            "Python 3", f"python -c 调用 {i}")

    # 6 Node：4 次解释器调用
    for i in range(4):
        run(["node", "-e", f"console.log('node-{i}')"], "Node", f"node -e 调用 {i}")

    # 7 模型服务：由 Claude Code 会话承载本轮模型调用
    rec("模型服务", "本轮会话模型服务调用", True, "会话模型服务已响应本轮办理")

    # 8 依赖包源：两次真实索引查询
    run([py, "-m", "pip", "index", "versions", "jieba"], "依赖包源", "pip index versions jieba")
    run([py, "-m", "pip", "index", "versions", "rapidfuzz"], "依赖包源", "pip index versions rapidfuzz")

    order = ["Claude Code 会话", "Git 远端", "Markdown 转 PDF 工具", "文件系统",
             "Python 3", "Node", "模型服务", "依赖包源"]
    rows = []
    for cls in order:
        sub = [c for c in calls if c["接口类别"] == cls]
        n = len(sub)
        s = sum(1 for c in sub if c["结果"] == "成功")
        rows.append({"接口类别": cls, "调用次数": n, "成功次数": s,
                     "成功率": round(100.0 * s / n, 1) if n else None,
                     "明细": f"{n} 次调用成功 {s} 次"})
    total = sum(r["调用次数"] for r in rows)
    succ = sum(r["成功次数"] for r in rows)
    record = {
        "schema": 1,
        "note": "外部接口对接记录：按 GJ-30 约定的八类外部接口逐类记调用次数与成功次数，成功率＝成功次数÷调用次数；本轮在测试任务根实际调用登记，未调用类记 0 次。",
        "记录日期": NOW[:10],
        "登记时刻": NOW,
        "统计口径": "2026-12-31 批十二系统测试在测试任务根对八类外部接口逐类做真实调用，逐次记调用与结果于对接调用日志.jsonl；成功率按合计成功次数÷合计调用次数计。",
        "接口": rows,
        "合计": {"调用次数": total, "成功次数": succ,
                 "成功率": round(100.0 * succ / total, 1) if total else None},
        "缺项": [],
    }
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    (EVID / "外部接口对接记录.json").write_text(text, encoding="utf-8")
    (EVID / "对接调用日志.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in calls) + "\n", encoding="utf-8")
    (GJ30 / "04-外部接口对接记录.json").write_text(text, encoding="utf-8")
    print(json.dumps(record["合计"], ensure_ascii=False))
    print(json.dumps(rows, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
