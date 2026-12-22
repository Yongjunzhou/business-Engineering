#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B0 堵漏回归：修订也核结束时间；一步重开；偏差有到期与关闭判据。

用法：
    python 00-文档编制工具/05-实现方案/30-回归试样/03-回归脚本/09-堵漏回归/01-堵漏回归.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
S15 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
S30 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
GATE = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "09-收口维护引擎.py"

sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 脚本底座 import session_id  # noqa: E402


def run(script: Path, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)] + args,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd), timeout=120)


def case(name: str, ok: bool, detail: str = "") -> int:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok and detail:
        print("    " + detail.replace("\n", " ")[:300])
    return 0 if ok else 1


def broker_case() -> bool:
    root = Path(tempfile.mkdtemp(prefix="broker-")).resolve()
    try:
        (root / "1.1").mkdir()
        out = root / "1.1" / "D-1-3-结果记录-1.1.md"
        out.write_text("# old\n", encoding="utf-8")
        src = root / "1.1" / "src.md"
        src.write_text("# D-1-3\n\n开始 2026-01-01 10:00，结束 2099-01-01 10:00。\n",
                       encoding="utf-8")
        (root / "执行清单.json").write_text(
            json.dumps({"kind": "执行清单", "steps": [{"id": "1.1"}]},
                       ensure_ascii=False), encoding="utf-8")
        (root / "工作项状态.json").write_text(json.dumps({
            "work_items": {"测试-1.1": {
                "work_item": "测试-1.1", "status": "active", "focus": True,
                "mode": "编制型", "batch": "测试",
                "execution_session": session_id()}},
            "focus": "测试-1.1"}, ensure_ascii=False), encoding="utf-8")
        (root / "批次状态.json").write_text(json.dumps({
            "active": True, "batch": "测试", "work_item": "测试-1.1",
            "focus": "测试-1.1", "mode": "编制型", "profile": "doc-authoring",
            "manifest": str(root / "执行清单.json"), "task_root": str(root),
            "current_step": "1.1", "step_dir": str(root / "1.1"),
            "allowed_outputs": [str(out)], "nonce": "abc12345",
            "token_expires": "2099-01-01 10:00:00",
            "issued_at": "2026-01-01 09:00"}, ensure_ascii=False), encoding="utf-8")
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "read", "step": "1.1", "read_id": "r1",
            "ts": "2026-01-01 09:10"}, ensure_ascii=False) + "\n", encoding="utf-8")
        r = run(S15, ["发布", "--step", "1.1", "--from", str(src),
                      "--out", str(out), "--task-root", str(root),
                      "--revision", "--reason", "测试修订"], root)
        return r.returncode == 2 and "result_before_end" in (r.stdout or "")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def reopen_case() -> bool:
    root = Path(tempfile.mkdtemp(prefix="reopen-")).resolve()
    try:
        (root / "1.1").mkdir()
        (root / "执行清单.json").write_text(json.dumps({
            "kind": "执行清单", "confirmed_by": "测试人",
            "steps": [{"id": "1.1", "name": "写", "action": "写",
                       "inputs": ["源.md:1-1"], "outputs": ["产出1"],
                       "work_dir": "1.1", "monitor": "关", "split": "按特征"}]},
            ensure_ascii=False), encoding="utf-8")
        (root / "批次状态.json").write_text(json.dumps({
            "active": False, "batch": "测试", "work_item": "测试-1.1",
            "focus": "测试-1.1", "mode": "编制型", "profile": "doc-authoring",
            "manifest": str(root / "执行清单.json"), "task_root": str(root),
            "current_step": "1.1", "step_dir": str(root / "1.1"),
            "allowed_outputs": ["产出1"], "passed": True,
            "segment_required": False, "stop_attempts": 0},
            ensure_ascii=False), encoding="utf-8")
        (root / "步骤进度.json").write_text(json.dumps({
            "steps": {"1.1": {"status": "passed"}}}, ensure_ascii=False),
            encoding="utf-8")
        r = run(S30, ["重开", "--task-root", str(root), "--step", "1.1",
                      "--confirmer", "测试人", "--reason", "测试重开"], root)
        prog = json.loads((root / "步骤进度.json").read_text(encoding="utf-8"))
        ledger = (root / "开关台账.jsonl").read_text(encoding="utf-8")
        return (r.returncode == 0
                and prog["steps"]["1.1"]["status"] == "current"
                and "reopen" in ledger)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def load_gate():
    spec = importlib.util.spec_from_file_location("gate10", GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def deviation_case() -> bool:
    mod = load_gate()
    root = Path(tempfile.mkdtemp(prefix="dev-")).resolve()
    try:
        open_rec = {"event": "open", "id": "DEV-1", "rule": "独立审查",
                    "scope": "全部", "confirmer": "测试人",
                    "opened": "2026-12-14", "expires": "2099-01-01",
                    "close_when": "下一批补"}
        expired = {"event": "open", "id": "DEV-2", "rule": "抽检",
                   "scope": "全部", "confirmer": "测试人",
                   "opened": "2026-01-01", "expires": "2026-01-02",
                   "close_when": "补名单"}
        (root / "偏差登记.jsonl").write_text(
            json.dumps(open_rec, ensure_ascii=False) + "\n"
            + json.dumps(expired, ensure_ascii=False) + "\n", encoding="utf-8")
        devs = mod.open_deviations(root)
        hit = mod.waived(("独立审查", "F1 无独立审查通过记录"), devs)
        probs = mod.deviation_problems(devs)
        expired_waived = mod.waived(("抽检", "未出抽检名单"), devs)
        return (hit is not None and expired_waived is not None
                and len(probs) == 1 and "过期" in probs[0][1])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    bad = 0
    bad += case("修订也核 D-1-3 结束时间", broker_case())
    bad += case("一步重开退回 current 并记 reopen", reopen_case())
    bad += case("偏差未到期放行、到期报问题", deviation_case())
    print("")
    print(f"合计：3 项，符合 {3 - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
