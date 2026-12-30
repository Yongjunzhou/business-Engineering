#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-32 重做：逐条调用 核对脚本.py，写 检查证据、GC-32 构件测试记录、测试运行台账。"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
TASK = REPO / ".ai-agent/work/测试-20261230"
COMP = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-32 设计定义与依据编制流程"
CASES_MD = COMP / "61-构件测试用例.md"
EVID = TASK / "检查证据/GJ-32"
GC_PATH = TASK / "GC-32构件测试记录.jsonl"
LEDGER = HERE / "测试运行台账.jsonl"


def parse_cases() -> list[dict]:
    t = CASES_MD.read_text(encoding="utf-8")
    body = t.split("## 3 测试用例")[1].split("## 4 覆盖核对")[0]
    blocks = re.split(r"\n(?=用例编号：)", body)
    out = []
    for b in blocks:
        if not b.strip().startswith("用例编号："):
            continue
        c = {}
        for k in ["用例编号", "依据编号", "用例类别", "用例名称", "测试输入", "操作命令", "期望结果", "对应记录"]:
            m = re.search(rf"{k}：([^\n]+)", b)
            c[k] = m.group(1).strip() if m else ""
        out.append(c)
    return out


def main() -> int:
    cases = parse_cases()
    assert len(cases) == 24, len(cases)
    EVID.mkdir(parents=True, exist_ok=True)
    gc_lines = []
    raw = {}
    summary = []
    for i, c in enumerate(cases, 1):
        cid = c["用例编号"]
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        proc = subprocess.run(
            [sys.executable, str(HERE / "核对脚本.py"), cid],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(REPO), env=env,
        )
        out = proc.stdout.replace("\r\n", "\n").strip()
        lines = [l for l in out.splitlines() if l.strip() and not l.startswith("=== ")]
        verdict_lines = [l for l in lines if l.startswith("判定：")]
        verdict = verdict_lines[-1].split("：", 1)[1].strip() if verdict_lines else "不通过"
        reading = lines[:-1] if verdict_lines else lines
        actual = "".join(reading).replace("。\n", "。")
        passed = verdict == "通过"
        if passed:
            actual = actual + " 与期望一致；无差异。"
            conclusion = "通过；通过项 1 项；不符合项 0 项"
        else:
            conclusion = f"不通过；通过项 0 项；不符合项 1 项；停在 {cid}"
        raw[cid] = {"exit": proc.returncode, "stdout": out, "stderr": proc.stderr.strip(), "passed": passed}
        ev = (
            f"用例编号：{cid}\n依据编号：{c['依据编号']}\n用例类别：{c['用例类别']}\n用例名称：{c['用例名称']}\n测试输入：{c['测试输入']}\n\n"
            f"【实际命令与退出码】\n命令：python .ai-agent/work/测试-20261230/测试-GJ-32/核对脚本.py {cid}\n退出码：{proc.returncode}\n"
            f"---STDOUT---\n{out}\n---STDERR---\n{proc.stderr.strip()}\n\n"
            f"【夹具与源件】\n构件源件：00-文档编制工具-pro/08-构件生成/20-构件/GJ-32 设计定义与依据编制流程/（01、02、03、00 四份）\n"
            f"夹具：.ai-agent/work/测试-20261230/测试-GJ-32/样例-重做/（按 61 第 2 章备，逐例见上方读数所引路径）\n\n"
            f"【判定记录】\n{out.split('=== ' + cid + ' ===')[-1].strip()}\n结论：{verdict}\n"
        )
        (EVID / f"{cid}-重做.txt").write_text(ev, encoding="utf-8", newline="\n")
        gc_lines.append({
            "记录编号": "GC-32", "构件编号": "GJ-32", "构件版本": "v1.0", "用例编号": cid,
            "依据编号": c["依据编号"], "用例类别": c["用例类别"], "测试输入": c["测试输入"],
            "期望结果": c["期望结果"], "实际结果": actual, "处理结论": conclusion,
            "执行人员": "测试执行人员 2026-12-30", "记录状态": "已登记",
        })
        summary.append((cid, c["依据编号"], c["用例类别"], verdict))
    GC_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in gc_lines) + "\n", encoding="utf-8", newline="\n")
    (HERE / "原始输出-重做.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    ledger = [
        {"记录编号": "GC-32", "时刻": now, "事项": "GJ-32 接收", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-32", "时刻": now, "事项": "GJ-32 核对", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-32", "时刻": now, "事项": "GJ-32 用例执行", "结果": "通过" if all(s[3] == "通过" for s in summary) else "停步", "操作角色": "测试执行人员"},
        {"记录编号": "GC-32", "时刻": now, "事项": "GJ-32 记录", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-32", "时刻": now, "事项": "GJ-32 交回", "结果": "通过" if all(s[3] == "通过" for s in summary) else "停步", "操作角色": "测试执行人员"},
    ]
    LEDGER.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ledger) + "\n", encoding="utf-8", newline="\n")
    n_pass = sum(1 for s in summary if s[3] == "通过")
    print(f"用例 {len(summary)} 条；通过 {n_pass} 条；不通过 {len(summary) - n_pass} 条")
    for s in summary:
        print("  ", " ".join(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
