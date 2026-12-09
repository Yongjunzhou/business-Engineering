#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子代理闸回归：无单、单路未签、单路已签、双路、必拆单路、无运行态、缺回执、路次不符。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
AGENT_HOOK = TOOL / "05-钩子脚本" / "04-子代理闸.py"
STOP_HOOK = TOOL / "05-钩子脚本" / "05-子代理收工.py"
FEATURES = [
    "读入行段超过一件文档的一个章节",
    "审查范围超过一类任务",
    "产出上限超过一件",
    "两路必读同一份大文件而只按文档拆",
    "提示写不出精确行段",
]


def make_root(policy: str = "按特征") -> Path:
    root = Path(tempfile.mkdtemp(prefix="subagent-")).resolve()
    work = root / ".ai-agent" / "work" / "批次"
    work.mkdir(parents=True)
    (root / "1.1").mkdir()
    (root / "doc.md").write_text(
        "\n".join(f"line {i}" for i in range(1, 301)), encoding="utf-8")
    state = {
        "active": True, "batch": "subagent-test", "task_root": str(root),
        "step_dir": str(root / "1.1"), "current_step": "1.1",
        "profile": "doc-authoring", "monitor": "关", "monitor_mode": "",
        "split": policy, "split_sheet": "", "routes": [],
    }
    (work / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return root


def write_sheet(root: Path, routes: int, single: bool | None = None,
                signer: str = "", coverage: bool = True) -> Path:
    lines = ["| 路次 | 读入行段 | 审查范围 | 产出上限 | 检查项 |",
             "|---|---|---|---|---|"]
    for i in range(1, routes + 1):
        lines.append(f"| {i} | doc.md:{100 * (i - 1) + 1}-{100 * i} | 内容 | 一份回执 | ①甲 ②乙 ③丙 |")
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


def prompt(root: Path, route: int = 1) -> str:
    return (f"拆分单: {root / 'sheet.md'}\n"
            f"路次: {route}\n"
            f"回执: 1.1/receipt.md\n"
            f"\n请按指定行段审查。")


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


def agent_case(name: str, want: int, setup, prompt_text) -> int:
    root = make_root()
    try:
        setup(root)
        payload = {"session_id": "test", "cwd": str(root),
                   "hook_event_name": "PreToolUse", "tool_name": "Agent",
                   "tool_input": {"prompt": prompt_text(root)}}
        r = run_hook(AGENT_HOOK, payload, root)
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            print((r.stderr or r.stdout or "").strip()[:400])
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def stop_case(name: str, want: int, receipt_route: str | None) -> int:
    root = make_root()
    try:
        write_sheet(root, 2)
        text = prompt(root, 1)
        tp = transcript(root, text)
        if receipt_route is not None:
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


def main() -> int:
    bad = 0
    bad += agent_case("无单", 2, lambda r: write_sheet(r, 2),
                      lambda r: "请审查这份文档。")
    bad += agent_case("单路未签", 2,
                      lambda r: write_sheet(r, 1, single=True, signer=""),
                      prompt)
    bad += agent_case("单路已签", 0,
                      lambda r: write_sheet(r, 1, single=True, signer="测试人"),
                      prompt)
    bad += agent_case("双路", 0, lambda r: write_sheet(r, 2), prompt)

    def must_split(r):
        state = r / ".ai-agent" / "work" / "批次" / "批次状态.json"
        d = json.loads(state.read_text(encoding="utf-8"))
        d["split"] = "必拆"
        state.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        write_sheet(r, 1, single=True, signer="测试人")

    bad += agent_case("必拆单路", 2, must_split, prompt)

    def no_state(r):
        (r / ".ai-agent" / "work" / "批次" / "批次状态.json").unlink()
        write_sheet(r, 2)

    bad += agent_case("无运行态", 2, no_state, prompt)
    bad += stop_case("缺回执", 2, None)
    bad += stop_case("路次不符", 2, "2")
    bad += stop_case("回执对上", 0, "1")
    print("")
    total = 9
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
