#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第五问连续性回归：一段跨三次代理换手为正样；段内早停、未签越段、改写段授权为负样。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/13-连续性组/01-连续性回归.py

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
TOOL = BASE.parents[1]
HOOK03 = TOOL / "05-钩子脚本" / "03-收工检查.py"
HOOK01 = TOOL / "05-钩子脚本" / "01-写入前查.py"
S12 = TOOL / "01-工作脚本" / "05-现行命令" / "02-批次管理.py"


def load_gate():
    spec = importlib.util.spec_from_file_location("cont03", HOOK03)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.segment_gate


def steps6():
    return [{"id": f"{i}.1", "name": f"步{i}", "action": f"做{i}",
             "inputs": ["源.md:1-1"], "outputs": [f"产出{i}"],
             "stop": "最终验收" if i == 6 else "无",
             "work_dir": f"{i}.1", "monitor": "关", "split": "按特征"}
            for i in range(1, 7)]


def make_root(end: str, stop_id: str, progress: list[str],
              current: str, tamper_end: str = "") -> tuple[Path, dict]:
    root = Path(tempfile.mkdtemp(prefix="cont-"))
    (root / "10-入口").mkdir()
    (root / "10-入口" / "00-入口文件.md").write_text(
        "# 入口\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 预算与范围 | 可用时间：1 日；可验证步数：6；质量上限：良好 |\n",
        encoding="utf-8")
    (root / "源.md").write_text("源\n", encoding="utf-8")
    manifest = {"kind": "执行清单", "confirmed_by": "测试人", "steps": steps6()}
    (root / "执行清单.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    seg = {
        "id": "SA-test", "confirmer": "测试人", "issued_at": "2026-01-01 10:00:00",
        "nonce": "abc12345", "start_step": "1.1", "end_step": end,
        "end_stop_id": stop_id, "end_type": "最终验收",
        "expires_at": "2099-01-01 10:00:00", "status": "有效",
        "prev_stop_id": "开工", "prev_sign_nonce": "11112222", "basis": "开工确认",
    }
    ws = {"work_items": {"测试-1.1": {
        "work_item": "测试-1.1", "status": "active", "focus": True,
        "mode": "编制型", "batch": "测试", "document": "产出1",
        "author_session": "x", "source_session": "x", "execution_session": "x",
        "events": [], "segment_auth": dict(seg)}}, "focus": "测试-1.1"}
    if tamper_end:
        ws["work_items"]["测试-1.1"]["segment_auth"]["end_step"] = tamper_end
    (root / "工作项状态.json").write_text(
        json.dumps(ws, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "步骤进度.json").write_text(
        json.dumps({"steps": {s: {"status": "passed"} for s in progress}},
                   ensure_ascii=False), encoding="utf-8")
    step_dir = root / current
    step_dir.mkdir(parents=True, exist_ok=True)
    (step_dir / "D-1-3-结果记录-1.1.md").write_text("# x\n", encoding="utf-8")
    st = {
        "active": True, "owner": {"session_id": "", "pid": 0}, "batch": "测试",
        "work_item": "测试-1.1", "focus": "测试-1.1", "mode": "编制型",
        "profile": "doc-authoring", "manifest": str(root / "执行清单.json"),
        "task_root": str(root), "current_step": current, "step_dir": str(step_dir),
        "allowed_outputs": ["产出1"], "segment_required": True, "segment": seg,
        "grade": "良好", "turn_seq": 0, "early_stop_streak": 0,
        "early_stop_cursor": "", "stop_attempts": 0, "passed": False,
    }
    (root / "批次状态.json").write_text(
        json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "停点台账.jsonl").write_text(json.dumps({
        "event": "segment_issue", "segment": seg["id"], "nonce": seg["nonce"],
        "start_step": seg["start_step"], "end_step": seg["end_step"],
        "ts": seg["issued_at"],
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    return root, st


def run(script: Path, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)] + args,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd), timeout=120)


def case(name: str, ok: bool, detail: str = "") -> int:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok and detail:
        print("    " + detail.replace("\n", " ")[:300])
    return 0 if ok else 1


def main() -> int:
    gate = load_gate()
    bad = 0

    # 正样：一段跨三次代理换手，游标前进，不冻结，到段终点放行。
    root, st = make_root("6.1", "S-6.1", ["1.1", "2.1"], "2.1")
    try:
        data = {"session_id": "S1", "agent_id": "A1"}
        ok, code, msg = gate(st, data)
        first = code == 2 and "3.1" in msg and not st.get("frozen")
        (root / "步骤进度.json").write_text(
            json.dumps({"steps": {f"{i}.1": {"status": "passed"}
                                  for i in range(1, 5)}}, ensure_ascii=False),
            encoding="utf-8")
        data = {"session_id": "S1", "agent_id": "A2"}
        st["current_step"] = "4.1"
        ok2, code2, msg2 = gate(st, data)
        second = code2 == 2 and "5.1" in msg2 and int(st.get("early_stop_streak")) == 1
        # 推进到 5.1 已过，段终点 6.1 未过；收工在 5.1 处应推 6.1。
        (root / "步骤进度.json").write_text(
            json.dumps({"steps": {f"{i}.1": {"status": "passed"}
                                  for i in range(1, 6)}}, ensure_ascii=False),
            encoding="utf-8")
        st["current_step"] = "5.1"
        data = {"session_id": "S1", "agent_id": "A3"}
        ok3, code3, msg3 = gate(st, data)
        third = code3 == 2 and "6.1" in msg3 and not st.get("frozen")
        (root / "步骤进度.json").write_text(
            json.dumps({"steps": {f"{i}.1": {"status": "passed"}
                                  for i in range(1, 7)}}, ensure_ascii=False),
            encoding="utf-8")
        st["current_step"] = "6.1"
        ok4, code4, msg4 = gate(st, data)
        end = code4 == 0 and not st.get("frozen")
        events = [json.loads(x) for x in
                  (root / "停点台账.jsonl").read_text(encoding="utf-8").splitlines()
                  if x.strip()]
        reached = any(e.get("event") == "stop_reached" for e in events)
        bad += case("正样 一段跨三次代理换手，到段终点放行",
                    first and second and third and end and reached,
                    f"{code}/{code2}/{code3}/{code4} {msg}/{msg3}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # 负样一：段内早停，同一游标连续三次冻结。
    root, st = make_root("6.1", "S-6.1", ["1.1"], "1.1")
    try:
        data = {"session_id": "S1", "agent_id": "A1"}
        codes = [gate(st, data)[1] for _ in range(3)]
        events = [json.loads(x) for x in
                  (root / "停点台账.jsonl").read_text(encoding="utf-8").splitlines()
                  if x.strip()]
        early = [e for e in events if e.get("event") == "early_stop"]
        bad += case("负样一 段内早停连续三次冻结",
                    codes == [2, 2, 2] and bool(st.get("frozen")) and len(early) == 3,
                    f"codes={codes} frozen={st.get('frozen')} early={len(early)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # 负样二：停点未签就越段请求下一卡，12 拒发并开牌。
    root, st = make_root("3.1", "S-3.1", ["1.1", "2.1", "3.1", "4.1"], "5.1")
    try:
        r = run(S12, ["发卡", "--task-root", str(root), "--batch", "测试",
                      "--work-item", "测试-1.1"], root)
        red = (root / "红牌台账.jsonl").read_text(encoding="utf-8") \
            if (root / "红牌台账.jsonl").is_file() else ""
        ledger = (root / "停点台账.jsonl").read_text(encoding="utf-8") \
            if (root / "停点台账.jsonl").is_file() else ""
        bad += case("负样二 停点未签越段发卡被拒并开牌",
                    r.returncode == 2 and "overseg" in red and "overrun" in ledger,
                    (r.stdout or "") + (r.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # 负样三：改写段授权，01 写入拒并开牌。
    root, st = make_root("6.1", "S-6.1", ["1.1"], "1.1", tamper_end="5.1")
    try:
        payload = {"session_id": "S1", "cwd": str(root),
                   "hook_event_name": "PreToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": str(root / "1.1" / "out.md")}}
        r = subprocess.run([sys.executable, str(HOOK01)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=120)
        red = (root / "红牌台账.jsonl").read_text(encoding="utf-8") \
            if (root / "红牌台账.jsonl").is_file() else ""
        bad += case("负样三 改写段授权被写入闸拒绝并开牌",
                    r.returncode == 2 and "seg-" in red and "段授权" in (r.stderr or ""),
                    (r.stdout or "") + (r.stderr or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("")
    print(f"合计：4 项，符合 {4 - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
# F5 连续性回归：2026-12-14 定稿
