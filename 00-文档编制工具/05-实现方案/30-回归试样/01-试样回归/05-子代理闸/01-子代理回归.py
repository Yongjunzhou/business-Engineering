#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理闸回归：拆分、单件与助力三模式，均不依赖批次。

覆盖：缺单、单路未签、单路已签、双路、必拆单路、每路不足三条、缺覆盖、
缺授权；单件有授权、无授权、回执越界、目标不存在、缺独立；助力正样、
缺任务、缺产出、产出越界、带路次；
收工缺回执、路次不符、回执对上、单件回执在、单件缺回执、助力无回执、助力判断词告警。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
AGENT_HOOK = TOOL / "10-运行程序" / "03-钩子脚本" / "04-子代理闸.py"
STOP_HOOK = TOOL / "10-运行程序" / "03-钩子脚本" / "05-子代理收工.py"
FEATURES = [
    "读入行段超过一件文档的一个章节",
    "审查范围超过一类任务",
    "产出上限超过一件",
    "两路必读同一份大文件而只按文档拆",
    "提示写不出精确行段",
]


def make_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="subagent-")).resolve()
    (root / "1.1").mkdir()
    (root / "doc.md").write_text(
        "\n".join(f"line {i}" for i in range(1, 301)), encoding="utf-8")
    return root


def write_sheet(root: Path, routes: int, checks: str = "①甲 ②乙 ③丙",
                single: bool | None = None, signer: str = "",
                coverage: bool = True) -> Path:
    lines = ["| 路次 | 读入行段 | 审查范围 | 产出上限 | 检查项 |",
             "|---|---|---|---|---|"]
    for i in range(1, routes + 1):
        lines.append(f"| {i} | doc.md:{100 * (i - 1) + 1}-{100 * i} | 内容 | 一份回执 | {checks} |")
    lines.append("")
    if coverage:
        lines.append("未分配件：无")
    if single is not None:
        lines.append("## 单路理由")
        for f in FEATURES:
            lines.append(f"- {f}：{'不成立' if single else '成立'}")
        lines.append(f"确认人签字：{signer}")
    p = root / "sheet.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def prompt_split(root: Path, route: int = 1, task: str = "用户指令 测试 2026-12-12「同意」",
                 policy: str = "", sheet: str | None = None) -> str:
    s = f"模式: 拆分\n拆分单: {sheet or root / 'sheet.md'}\n路次: {route}\n回执: 1.1/receipt.md\n"
    if task:
        s += f"任务: {task}\n"
    if policy:
        s += f"拆分策略: {policy}\n"
    return s + "\n请按指定行段审查。"


def prompt_single(root: Path, target: str = "doc.md",
                  receipt: str = "1.1/receipt.md",
                  task: str = "用户指令 测试 2026-12-12「同意」",
                  independent: str = "是") -> str:
    s = "模式: 单件\n"
    s += f"目标: {target}\n回执: {receipt}\n"
    if task:
        s += f"任务: {task}\n"
    if independent is not None:
        s += f"独立: {independent}\n"
    return s + "\n请做独立评审。"


def prompt_assist(root: Path, task: str = "用户指令 测试 2026-12-12「同意」",
                  output: str = "材料", extra: str = "") -> str:
    s = "模式: 助力\n"
    if task:
        s += f"任务: {task}\n"
    if output:
        s += f"产出: {output}\n"
    return s + extra + "\n请取材料，不作判断。"


def transcript(root: Path, text: str) -> Path:
    p = root / "agent.jsonl"
    rec = {"type": "user", "message": {"role": "user", "content": [
        {"type": "text", "text": text}]}}
    p.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def run_hook(hook: Path, payload: dict, root: Path):
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    return subprocess.run(
        [sys.executable, str(hook)], input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(root), timeout=60,
    )


def agent_case(name: str, want: int, setup, prompt_fn) -> int:
    root = make_root()
    try:
        setup(root)
        payload = {"session_id": "test", "cwd": str(root),
                   "hook_event_name": "PreToolUse", "tool_name": "Agent",
                   "tool_input": {"prompt": prompt_fn(root)}}
        r = run_hook(AGENT_HOOK, payload, root)
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            print((r.stderr or r.stdout or "").strip()[:400])
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def stop_case(name: str, want: int, mode: str, receipt_route: str | None) -> int:
    root = make_root()
    try:
        if mode == "拆分":
            write_sheet(root, 2)
            text = prompt_split(root, 1)
        elif mode == "助力":
            text = prompt_assist(root)
        else:
            text = prompt_single(root)
        tp = transcript(root, text)
        if receipt_route is not None and mode != "助力":
            (root / "1.1" / "receipt.md").write_text(
                f"路次：{receipt_route}\n\n发现清单：无\n", encoding="utf-8")
        payload = {"session_id": "test", "cwd": str(root),
                   "hook_event_name": "SubagentStop",
                   "agent_transcript_path": str(tp),
                   "last_assistant_message": "", "agent_id": "a1"}
        r = run_hook(STOP_HOOK, payload, root)
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            print((r.stderr or r.stdout or "").strip()[:400])
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def assist_warn_case() -> int:
    root = make_root()
    try:
        tp = transcript(root, prompt_assist(root))
        with tp.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "type": "assistant",
                "message": {"role": "assistant",
                            "content": [{"type": "text", "text": "审查结论：退回。"}]},
            }, ensure_ascii=False) + "\n")
        payload = {"session_id": "test", "cwd": str(root),
                   "hook_event_name": "SubagentStop",
                   "agent_transcript_path": str(tp),
                   "last_assistant_message": "", "agent_id": "a2"}
        r = run_hook(STOP_HOOK, payload, root)
        ok = r.returncode == 0 and "助力告警" in (r.stderr or "")
        print(f"{'PASS' if ok else 'FAIL'}  助力判断词告警  期望 0 且告警，实际 {r.returncode}")
        if not ok:
            print((r.stderr or r.stdout or "").strip()[:400])
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    bad = 0
    bad += agent_case("拆分缺单", 2,
                      lambda r: None,
                      lambda r: prompt_split(r))
    bad += agent_case("拆分单路未签", 2,
                      lambda r: write_sheet(r, 1, single=True, signer=""),
                      lambda r: prompt_split(r))
    bad += agent_case("拆分单路已签", 0,
                      lambda r: write_sheet(r, 1, single=True, signer="测试人"),
                      lambda r: prompt_split(r))
    bad += agent_case("拆分双路", 0,
                      lambda r: write_sheet(r, 2),
                      lambda r: prompt_split(r))
    bad += agent_case("拆分必拆单路", 2,
                      lambda r: write_sheet(r, 1, single=True, signer="测试人"),
                      lambda r: prompt_split(r, policy="必拆"))
    bad += agent_case("拆分每路不足三条", 2,
                      lambda r: write_sheet(r, 2, checks="①甲"),
                      lambda r: prompt_split(r))
    bad += agent_case("拆分缺覆盖", 2,
                      lambda r: write_sheet(r, 2, coverage=False),
                      lambda r: prompt_split(r))
    bad += agent_case("拆分缺任务", 2,
                      lambda r: write_sheet(r, 2),
                      lambda r: prompt_split(r, task=""))
    bad += agent_case("单件有任务", 0,
                      lambda r: None,
                      lambda r: prompt_single(r))
    bad += agent_case("单件缺任务", 2,
                      lambda r: None,
                      lambda r: prompt_single(r, task=""))
    bad += agent_case("单件回执越界", 2,
                      lambda r: None,
                      lambda r: prompt_single(r, receipt="../outside.md"))
    bad += agent_case("单件目标不存在", 2,
                      lambda r: None,
                      lambda r: prompt_single(r, target="missing.md"))
    bad += agent_case("单件缺独立", 2,
                      lambda r: None,
                      lambda r: prompt_single(r, independent=None))
    bad += stop_case("拆分缺回执", 2, "拆分", None)
    bad += stop_case("拆分路次不符", 2, "拆分", "2")
    bad += stop_case("拆分回执对上", 0, "拆分", "1")
    bad += stop_case("单件回执在", 0, "单件", "单件")
    bad += stop_case("单件缺回执", 2, "单件", None)
    bad += agent_case("助力正样", 0,
                      lambda r: None,
                      lambda r: prompt_assist(r))
    bad += agent_case("助力缺任务", 2,
                      lambda r: None,
                      lambda r: prompt_assist(r, task=""))
    bad += agent_case("助力缺产出", 2,
                      lambda r: None,
                      lambda r: prompt_assist(r, output=""))
    bad += agent_case("助力产出越界", 2,
                      lambda r: None,
                      lambda r: prompt_assist(r, output="审查结论"))
    bad += agent_case("助力带路次", 2,
                      lambda r: None,
                      lambda r: prompt_assist(r, extra="路次: 1\n"))
    bad += stop_case("助力无回执放行", 0, "助力", None)
    bad += assist_warn_case()
    bad += agent_case("助力扫描缺独立", 2,
                      lambda r: (r / "scan.md").write_text("scan\n", encoding="utf-8"),
                      lambda r: prompt_assist(r, output="扫描", extra="产出件: scan.md\n"))
    bad += agent_case("助力扫描缺产出件", 2,
                      lambda r: None,
                      lambda r: prompt_assist(r, output="扫描", extra="独立: 是\n"))
    bad += agent_case("助力扫描正样", 0,
                      lambda r: (r / "scan.md").write_text("scan\n", encoding="utf-8"),
                      lambda r: prompt_assist(r, output="扫描",
                                              extra="独立: 是\n产出件: scan.md\n"))
    print("")
    total = 28
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
