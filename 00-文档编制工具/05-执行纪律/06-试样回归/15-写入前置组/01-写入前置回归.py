#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 写入前置回归：先计划、先读据、前步保护。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/15-写入前置组/01-写入前置回归.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
HOOK01 = TOOL / "05-钩子脚本" / "01-写入前查.py"
S30 = TOOL / "01-工作脚本" / "02-开工发卡" / "30-工作项管理.py"


def make_root(plan: bool = True, read: bool = True,
              prior: bool = False) -> Path:
    root = Path(tempfile.mkdtemp(prefix="pre-")).resolve()
    (root / "1.1").mkdir()
    target = root / "target.py"
    if plan:
        (root / "1.1" / "D-1-2-计划清单-1.1.md").write_text(
            "# D-1-2\n\n| 项目编号 | 计划事项 | 依据条款 | 产出文档 | 判据条款 | 审查角色 |\n"
            "|---|---|---|---|---|---|\n"
            "| P-01 | 写目标 | 测试 | target.py | 测试 | 主笔 |\n",
            encoding="utf-8")
    snap = root / "计划快照" / "1.1"
    snap.mkdir(parents=True, exist_ok=True)
    (snap / "清单.json").write_text(json.dumps({
        "step": "1.1", "files": [{"path": str(target), "fp": ""}]},
        ensure_ascii=False), encoding="utf-8")
    if read:
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "read", "step": "1.1", "read_id": "r1",
            "ts": "2026-12-14 10:00"}, ensure_ascii=False) + "\n",
            encoding="utf-8")
    steps = {}
    if prior:
        steps["0.1"] = {"status": "passed",
                        "outputs": [{"path": str(target), "fp": "00000000"}]}
    (root / "步骤进度.json").write_text(
        json.dumps({"steps": steps}, ensure_ascii=False), encoding="utf-8")
    (root / "执行清单.json").write_text(json.dumps({
        "kind": "执行清单", "steps": [{"id": "1.1", "outputs": ["产出1"]}]},
        ensure_ascii=False), encoding="utf-8")
    (root / "工作项状态.json").write_text(json.dumps({
        "work_items": {"测试-1.1": {
            "work_item": "测试-1.1", "status": "active", "focus": True,
            "mode": "编制型", "batch": "测试"}},
        "focus": "测试-1.1"}, ensure_ascii=False), encoding="utf-8")
    (root / "批次状态.json").write_text(json.dumps({
        "active": True, "batch": "测试", "work_item": "测试-1.1",
        "focus": "测试-1.1", "mode": "编制型", "profile": "doc-authoring",
        "manifest": str(root / "执行清单.json"), "task_root": str(root),
        "current_step": "1.1", "step_dir": str(root / "1.1"),
        "allowed_outputs": [], "target_files": [str(target)],
        "write_precheck": True, "issued_at": "2026-12-14 10:00",
        "segment_required": False, "stop_attempts": 0},
        ensure_ascii=False), encoding="utf-8")
    return root


def run_hook(root: Path) -> subprocess.CompletedProcess:
    target = root / "target.py"
    payload = {"session_id": "S1", "cwd": str(root),
               "hook_event_name": "PreToolUse", "tool_name": "Write",
               "tool_input": {"file_path": str(target)}}
    return subprocess.run([sys.executable, str(HOOK01)],
                          input=json.dumps(payload, ensure_ascii=False),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(root), timeout=120)


def make_unstarted_root() -> Path:
    """未开工任务根：有入口文件与运行痕迹，没有活动批次。"""
    root = Path(tempfile.mkdtemp(prefix="pre-bypass-")).resolve()
    (root / "入口文件.md").write_text("# 入口\n", encoding="utf-8")
    (root / "1.1").mkdir()
    (root / "取证事件.jsonl").write_text(json.dumps({
        "event": "read", "step": "1.1", "read_id": "r1",
        "ts": "2026-12-15 10:00:00"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    return root


def run_bash(root: Path, cmd: str) -> subprocess.CompletedProcess:
    payload = {"session_id": "S1", "cwd": str(root),
               "hook_event_name": "PreToolUse", "tool_name": "Bash",
               "tool_input": {"command": cmd}}
    return subprocess.run([sys.executable, str(HOOK01)],
                          input=json.dumps(payload, ensure_ascii=False),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(root), timeout=120)


def run_write(root: Path, target: Path) -> subprocess.CompletedProcess:
    payload = {"session_id": "S1", "cwd": str(root),
               "hook_event_name": "PreToolUse", "tool_name": "Write",
               "tool_input": {"file_path": str(target)}}
    return subprocess.run([sys.executable, str(HOOK01)],
                          input=json.dumps(payload, ensure_ascii=False),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(root), timeout=120)


def case(name: str, ok: bool, detail: str = "") -> int:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok and detail:
        print("    " + detail.replace("\n", " ")[:300])
    return 0 if ok else 1


def main() -> int:
    bad = 0
    root = make_root(plan=False)
    try:
        r = run_hook(root)
        bad += case("缺计划拒写", r.returncode == 2 and "缺计划" in (r.stderr or ""),
                    (r.stdout or "") + (r.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root = make_root(plan=True, read=False)
    try:
        r = run_hook(root)
        bad += case("缺本步读据拒写",
                    r.returncode == 2 and "取引事件" in (r.stderr or ""),
                    (r.stdout or "") + (r.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root = make_root(plan=True, read=True)
    try:
        r = run_hook(root)
        bad += case("计划与读据齐放行", r.returncode == 0,
                    (r.stdout or "") + (r.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root = make_root(plan=True, read=True, prior=True)
    try:
        r = run_hook(root)
        bad += case("前步产出未覆盖拒写",
                    r.returncode == 2 and "前步" in (r.stderr or ""),
                    (r.stdout or "") + (r.stderr or ""))
        cov = subprocess.run(
            [sys.executable, str(S30), "覆盖", "--task-root", str(root),
             "--old-step", "0.1", "--path", str(root / "target.py"),
             "--confirmer", "测试人", "--reason", "测试覆盖"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", cwd=str(root), timeout=120)
        r2 = run_hook(root)
        bad += case("登记覆盖后放行",
                    cov.returncode == 0 and r2.returncode == 0,
                    (cov.stdout or "") + (r2.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root = make_unstarted_root()
    try:
        escaped = root.parent / "escaped-entry.md"
        r = run_bash(root, f"mv {root / '入口文件.md'} {escaped}")
        bad += case("移走入口文件拒",
                    r.returncode == 2 and "入口文件" in (r.stderr or ""),
                    (r.stdout or "") + (r.stderr or ""))
        (root / "入口文件.md").unlink()
        r2 = run_write(root, root / "报告.md")
        bad += case("入口文件不在仍拦未开工直写",
                    r2.returncode == 2 and "未开工" in (r2.stderr or ""),
                    (r2.stdout or "") + (r2.stderr or ""))
        r3 = run_write(root, root / "入口文件.md")
        bad += case("正常补入口文件不误伤", r3.returncode == 0,
                    (r3.stdout or "") + (r3.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root = make_unstarted_root()
    try:
        (root / "临时").mkdir()
        (root / "临时" / "a.md").write_text("# a\n", encoding="utf-8")
        r = run_bash(root, f"mv {root / '临时' / 'a.md'} {root / '临时' / 'b.md'}")
        bad += case("临时目录内改名不误伤", r.returncode == 0,
                    (r.stdout or "") + (r.stderr or ""))
        state = root / "批次状态.json"
        state.write_text(json.dumps({"active": False, "batch": "b"},
                                    ensure_ascii=False), encoding="utf-8")
        r2 = run_bash(root, f"mv {state} {root.parent / 'escaped-state.json'}")
        bad += case("移走受保护台账拒",
                    r2.returncode == 2 and "受保护" in (r2.stderr or ""),
                    (r2.stdout or "") + (r2.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("")
    print(f"合计：9 项，符合 {9 - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
