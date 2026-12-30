#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多会话回归：各认各的批次；跨会话同一任务根或同一文档被拦；占用可查可释放。

用法：
    python 00-文档编制工具/05-实现方案/30-回归测试/03-回归脚本/03-多会话组/01-多会话回归.py

退出码：0 全部符合预期；1 有不符合。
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
sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 脚本底座 import load_profile, sha8  # noqa: E402

HOOK00 = TOOL / "10-运行程序" / "03-钩子脚本" / "00-会话启动.py"
HOOK01 = TOOL / "10-运行程序" / "03-钩子脚本" / "01-写入前查.py"
HOOK03 = TOOL / "10-运行程序" / "03-钩子脚本" / "03-收工检查.py"
S11 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
S15 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
S30 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
FAIL_GATE = "python -c \"import sys; sys.exit(1)\""


def run_script(script, args, root, sid=""):
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    if sid:
        env["CLAUDE_CODE_SESSION_ID"] = sid
    return subprocess.run(
        [sys.executable, str(script)] + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(root), timeout=120,
    )


def run_hook(hook, payload, root):
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    return subprocess.run(
        [sys.executable, str(hook)],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(root), timeout=120,
    )


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def make_task(root, name, sid, monitor="关", gate=FAIL_GATE):
    task = root / ".ai-agent" / "work" / name
    (task / "10-入口").mkdir(parents=True)
    (task / "10-入口" / "00-入口文件.md").write_text(
        "# 入口\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 质量等级 | 合格 |\n"
        "| 预算与范围 | 可用时间：1 天；可验证步数：1；质量上限：合格 |\n",
        encoding="utf-8")
    step = task / "1.1"
    step.mkdir()
    (task / "临时").mkdir()
    write_json(task / "manifest.json", {
        "kind": "执行清单",
        "confirmed_by": "测试人",
        "steps": [{"id": "1.1", "monitor": monitor, "gate": [gate]}],
    })
    state = {
        "active": True, "owner": {"session_id": sid, "pid": 0},
        "batch": f"{name}-批次", "profile": "doc-authoring",
        "task_root": str(task), "manifest": str(task / "manifest.json"),
        "current_step": "1.1", "step_dir": str(step),
        "monitor": monitor, "monitor_mode": "strict" if monitor == "开" else "",
        "semantic_review_required": False, "split": "按特征",
        "split_sheet": "", "routes": [], "rework_range": [], "stage_exit": "",
        "stop_attempts": 0, "passed": False, "allowed_outputs": [],
        "read_before_write": False,
    }
    write_json(task / "批次状态.json", state)
    write_json(task / "指南执行.json", {
        "guide": "test", "profile": "doc-authoring",
        "task_root": str(task), "step_dir": str(step),
        "monitor_mode": state["monitor_mode"],
        "owner": {"session_id": sid, "pid": 0},
    })
    (step / "D-1-3-结果记录-1.1.md").write_text(
        "# 执行结果\n\n开始 2026-01-01 10:00 结束 2026-01-01 10:01\n",
        encoding="utf-8")
    return task


def case(name, want, r, needle=""):
    blob = (r.stdout or "") + (r.stderr or "")
    ok = r.returncode == want and (not needle or needle in blob)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
    if not ok:
        print("    " + blob.strip().replace("\n", " ")[:300])
    return 0 if ok else 1


def write_payload(sid, path, cwd):
    return {"session_id": sid, "cwd": str(cwd), "hook_event_name": "PreToolUse",
            "tool_name": "Write", "tool_input": {"file_path": str(path)}}


def stop_payload(sid, cwd):
    return {"session_id": sid, "cwd": str(cwd), "hook_event_name": "Stop"}


def start(task, sid, output, extra=()):
    guide = task.parents[2] / "指南.md"
    manifest = task.parents[2] / "执行清单.json"
    prof = load_profile("doc-authoring")
    return run_script(S11, [
        "开工", "--guide", guide, "--profile", prof["name"], "--batch", task.name,
        "--task-root", task, "--output", output, "--manifest", manifest,
        "--legacy20",
    ] + list(extra), task.parents[2], sid=sid)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="multi-")).resolve()
    bad = 0
    try:
        甲 = make_task(root, "甲", "A")
        乙 = make_task(root, "乙", "B")

        bad += case("写入-本步放行", 0,
                    run_hook(HOOK01, write_payload("A", 甲 / "1.1" / "out.md", 甲), root))
        bad += case("写入-跨会话同一任务根", 2,
                    run_hook(HOOK01, write_payload("A", 乙 / "1.1" / "out.md", 乙), root),
                    "文档冲突")
        bad += case("写入-各写各的", 0,
                    run_hook(HOOK01, write_payload("B", 乙 / "1.1" / "out2.md", 乙), root))
        bad += case("写入-无批次会话放行", 0,
                    run_hook(HOOK01, write_payload("C", root / "scratch.md", root), root))

        before = (read_json(甲 / "批次状态.json"),
                  read_json(乙 / "批次状态.json"))
        r = run_hook(HOOK03, stop_payload("C", root), root)
        after = (read_json(甲 / "批次状态.json"),
                 read_json(乙 / "批次状态.json"))
        ok = r.returncode == 0 and before == after
        print(f"{'PASS' if ok else 'FAIL'}  收工-无批次会话不碰别人  期望 0 且状态不动，"
              f"实际 {r.returncode}")
        bad += 0 if ok else 1

        before_b = read_json(乙 / "批次状态.json")
        r = run_hook(HOOK03, stop_payload("A", 甲), root)
        after_a = read_json(甲 / "批次状态.json")
        after_b = read_json(乙 / "批次状态.json")
        ok = (r.returncode == 2 and after_a.get("stop_attempts") == 1
              and after_b == before_b)
        print(f"{'PASS' if ok else 'FAIL'}  收工-各动各的状态  期望甲 2 且乙不动，"
              f"实际 {r.returncode}")
        bad += 0 if ok else 1

        r = run_hook(HOOK00, {"session_id": "B", "cwd": str(root)}, root)
        ok = "乙-批次" in (r.stdout or "") and "甲-批次" not in (r.stdout or "")
        print(f"{'PASS' if ok else 'FAIL'}  启动-报自己的批次  期望只报乙")
        bad += 0 if ok else 1

        r = run_hook(HOOK00, {"session_id": "C", "cwd": str(root)}, root)
        ok = "甲-批次" not in (r.stdout or "") and "乙-批次" not in (r.stdout or "")
        print(f"{'PASS' if ok else 'FAIL'}  启动-不报别人的批次  期望不报甲乙")
        bad += 0 if ok else 1

        guide = root / "指南.md"
        guide.write_text("# 指南\n", encoding="utf-8")
        prof = load_profile("doc-authoring")
        write_json(root / "执行清单.json", {
            "kind": "执行清单",
            "confirmed_by": "测试人",
            "guide": {"fp": sha8(guide)},
            "profile": prof["name"],
            "mode": prof.get("mode", "base"),
            "steps": [{"id": "1.1", "name": "写", "action": "写",
                       "work_dir": "1.1", "inputs": ["src.md:1-1"],
                       "monitor": "关", "split": "按特征"}],
        })
        丙1 = root / ".ai-agent" / "work" / "丙1"
        丙2 = root / ".ai-agent" / "work" / "丙2"
        丙3 = root / ".ai-agent" / "work" / "丙3"
        for t in (丙1, 丙2, 丙3):
            t.mkdir(parents=True)
            (t / "src.md").write_text("源\n", encoding="utf-8")
            (t / "入口文件.md").write_text(
                "# 入口\n\n| 栏目 | 填写内容 |\n|---|---|\n"
                "| 质量等级 | 良好 |\n"
                "| 预算与范围 | 可用时间：1 天；可验证步数：1；质量上限：良好 |\n\n"
                "| 位置 | 类型 | 停点判定 | 触发条件 | 确认角色 | 展示内容 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n"
                "| 1.1 | 最终验收 | 停 | | 确认人 | | | 验收 | | |\n",
                encoding="utf-8")
        shared = root / "共享文档.md"

        r = start(丙1, "H1", shared)
        ok = r.returncode == 0 and read_json(丙1 / "批次状态.json").get(
            "owner", {}).get("session_id") == "H1"
        print(f"{'PASS' if ok else 'FAIL'}  开工-首开并记占用者  期望 0")
        bad += 0 if ok else 1

        bad += case("开工-同根二会话拒绝", 2, start(丙1, "H2", shared), "接管")
        bad += case("开工-异根异文档放行", 0,
                    start(丙2, "H2", 丙2 / "产出2.md"))
        bad += case("开工-异根同文档拒绝", 2,
                    start(丙3, "H3", shared), "文档")

        丁 = make_task(root, "丁", "H1")
        戊 = make_task(root, "戊", "H2")
        for t in (丁, 戊):
            (t / "src.md").write_text("第一行\n第二行\n", encoding="utf-8")
            (t / "draft.md").write_text("草稿\n", encoding="utf-8")
            st = read_json(t / "批次状态.json")
            st["allowed_outputs"] = [str(shared)]
            write_json(t / "批次状态.json", st)
            run_script(S15, ["取引句", "--step", "1.1", "--file", "src.md",
                             "--lines", "1-1", "--for", "测试", "--task-root", t], root)

        bad += case("发布-同会话续签", 0,
                    run_script(S15, ["发布", "--step", "1.1", "--from", "draft.md",
                                     "--out", shared, "--task-root", 丁], root, sid="H1"))
        bad += case("发布-跨会话同文档拒绝", 2,
                    run_script(S15, ["发布", "--step", "1.1", "--from", "draft.md",
                                     "--out", shared, "--task-root", 戊], root, sid="H2"),
                    "占用")

        bad += case("开工-确认人接管", 0,
                    start(丙1, "H4", shared,
                          ["--takeover", "--confirmer", "测试人", "--reason", "换会话"]))

        r = run_script(S30, ["查看", "--root", root], root)
        ok = "丙1" in (r.stdout or "") and str(shared) in (r.stdout or "")
        print(f"{'PASS' if ok else 'FAIL'}  占用-查看列出批次与文档  期望 0")
        bad += 0 if ok else 1

        r = run_script(S30, ["释放", "--task-root", 丙1,
                             "--confirmer", "测试人", "--reason", "换会话"], root)
        st = read_json(丙1 / "批次状态.json")
        claims = read_json(root / ".ai-agent" / "work" / ".运行态" / "占用.json")
        ok = (r.returncode == 0 and st.get("active") is False
              and str(shared) not in (claims.get("documents") or {}))
        print(f"{'PASS' if ok else 'FAIL'}  占用-释放收回状态与文档  期望 0")
        bad += 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)

    total = 17
    print("")
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
