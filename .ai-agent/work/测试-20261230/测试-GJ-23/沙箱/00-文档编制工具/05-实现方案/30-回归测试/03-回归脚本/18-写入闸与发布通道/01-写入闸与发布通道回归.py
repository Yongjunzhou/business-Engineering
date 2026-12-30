#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入闸与发布通道回归：Bash 分档正负样。"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "10-运行程序" / "03-钩子脚本" / "01-写入前查.py"


def load_hook():
    spec = importlib.util.spec_from_file_location("write_gate", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_cmd(args, stdin=None, env=None):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          input=stdin, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120,
                          env=env)


def _sha8(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def _publish_fixture() -> Path:
    root = Path(tempfile.mkdtemp(prefix="pub-e2e-")).resolve()
    (root / "1").mkdir()
    out = root / "out.md"
    draft = root / "1" / "draft.md"
    draft.write_text("正文 v1\n", encoding="utf-8")
    (root / "批次状态.json").write_text(json.dumps({
        "active": True, "batch": "b", "work_item": "w1", "current_step": "1",
        "step_dir": str(root / "1"), "allowed_outputs": [str(out)],
        "issued_at": "2020-01-01 00:00", "light_mode": True, "model_version": "3.0",
    }, ensure_ascii=False), encoding="utf-8")
    (root / "工作项状态.json").write_text(json.dumps({
        "focus": "w1", "work_items": {"w1": {
            "work_item": "w1", "document": str(out), "status": "active",
            "mode": "编制型", "batch": "b", "execution_session": "s1"}},
    }, ensure_ascii=False), encoding="utf-8")
    return root


def _close_fixture(*, publish=True, done=True, extra_untracked=False) -> Path:
    root = Path(tempfile.mkdtemp(prefix="close-e2e-")).resolve()
    (root / "1").mkdir()
    out = root / "out.md"
    out.write_text("交付正文\n", encoding="utf-8")
    fp = _sha8(out)
    (root / "批次状态.json").write_text(json.dumps({
        "active": True, "model_version": "3.0", "task_root": str(root),
        "allowed_outputs": [str(out)], "work_item": "w1", "light_mode": False,
    }, ensure_ascii=False), encoding="utf-8")
    (root / "工作项状态.json").write_text(json.dumps({
        "focus": "w1", "work_items": {"w1": {
            "work_item": "w1", "status": "active", "mode": "编制型",
            "batch": "b", "document": str(out)}},
    }, ensure_ascii=False), encoding="utf-8")
    (root / "步骤进度.json").write_text(json.dumps({
        "steps": {"1": {"status": "passed", "run_id": "r1", "step_dir": str(root / "1")}},
    }, ensure_ascii=False), encoding="utf-8")
    (root / "审查台账.jsonl").write_text(
        json.dumps({"event": "review", "step": "1"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    if publish:
        (root / "发布回执.jsonl").write_text(
            json.dumps({"event": "publish", "ok": True, "document": str(out), "fp": fp},
                       ensure_ascii=False) + "\n", encoding="utf-8")
        (root / "取证事件.jsonl").write_text(
            json.dumps({"event": "publish", "file": "out.md", "fp": fp},
                       ensure_ascii=False) + "\n", encoding="utf-8")
    if done:
        (root / "提交历史.jsonl").write_text(
            json.dumps({"event": "commit", "status": "done", "work_item": "w1"},
                       ensure_ascii=False) + "\n", encoding="utf-8")
    if extra_untracked:
        (root / "extra.md").write_text("脚本改稿无事件\n", encoding="utf-8")
    return root


def run_e2e_samples() -> int:
    bad = 0
    # R-03 发布代理正本端到端
    root = _publish_fixture()
    try:
        draft = root / "1" / "draft.md"
        out = root / "out.md"
        env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s1", PYTHONUTF8="1")
        payload = {"step": "1", "from": str(draft), "out": str(out), "task_root": str(root)}
        r = _run_cmd([ROOT / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "10-发布代理.py", "正本"],
                     stdin=json.dumps(payload), env=env)
        recs = [json.loads(x) for x in (root / "发布回执.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "发布回执.jsonl").is_file() else []
        evs = [json.loads(x) for x in (root / "取证事件.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "取证事件.jsonl").is_file() else []
        ok = (r.returncode == 0 and out.is_file() and out.read_text(encoding="utf-8") == "正文 v1\n"
              and bool(recs) and recs[-1].get("event") == "publish" and recs[-1].get("fp") == _sha8(out)
              and any(e.get("event") == "publish" for e in evs))
        print(("PASS  " if ok else "FAIL  ") + "R-03 发布代理正本端到端：写正本、发布回执与取证事件")
        if not ok:
            bad += 1
            print("      " + (r.stdout or r.stderr or "")[:200])
        try:
            out.chmod(0o644)
        except OSError:
            pass
    finally:
        shutil.rmtree(root, ignore_errors=True)
    # R-04 收口缺发布
    root = _close_fixture(publish=False)
    try:
        r = _run_cmd([ROOT / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py",
                      "收口", "--task-root", root, "--work-item", "w1",
                      "--confirmer", "用户", "--evidence", "x"])
        ok = r.returncode == 1 and "未走发布代理正本" in ((r.stdout or "") + (r.stderr or ""))
        print(("PASS  " if ok else "FAIL  ") + "R-04 收口缺发布：未走发布代理正本拒收口")
        if not ok:
            bad += 1
            print("      " + (r.stdout or r.stderr or "")[:200])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    # R-05 Bash 改稿无事件
    root = _close_fixture(extra_untracked=True)
    try:
        r = _run_cmd([ROOT / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py",
                      "收口", "--task-root", root, "--work-item", "w1",
                      "--confirmer", "用户", "--evidence", "x"])
        ok = r.returncode == 1 and "无事件改动" in ((r.stdout or "") + (r.stderr or ""))
        print(("PASS  " if ok else "FAIL  ") + "R-05 Bash 改稿无事件：现行指纹与写发事件不符拒收口")
        if not ok:
            bad += 1
            print("      " + (r.stdout or r.stderr or "")[:200])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    # R-06 缺 done 提交
    root = _close_fixture(done=False)
    try:
        r = _run_cmd([ROOT / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py",
                      "收口", "--task-root", root, "--work-item", "w1",
                      "--confirmer", "用户", "--evidence", "x"])
        ok = r.returncode == 1 and "没有本工作项的 done 提交" in ((r.stdout or "") + (r.stderr or ""))
        print(("PASS  " if ok else "FAIL  ") + "R-06 缺 done 提交：无本工作项 done 提交拒收口")
        if not ok:
            bad += 1
            print("      " + (r.stdout or r.stderr or "")[:200])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return bad


def main() -> int:
    mod = load_hook()
    mod.active_state = lambda **kw: (None, {"active": True, "phase": "可产出"})
    cases = [
        ("python heredoc 写正文", "python3 - <<'EOF'\nopen('x','w').write('a')\nEOF", 2),
        ("ls 只读", "ls -la", 0),
        ("git status 只读", "git status --short", 0),
        ("官方命令入口", "python3 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 查看", 0),
        ("官方入口串接命令", "python3 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 查看; rm -rf x", 2),
        ("重定向", "echo hi > a.txt", 2),
    ]
    bad = 0
    for name, cmd, want in cases:
        rc = mod.bash_write_gate(cmd, Path("/tmp"), "sid")
        ok = (rc == 0) == (want == 0)
        print(("PASS  " if ok else "FAIL  ") + name + f" 期望 {want}，实际 {rc}")
        if not ok:
            bad += 1
    # 全阶段：已通过阶段仍拦脚本改文件，收尾提交的 git 单个调用放行
    mod.active_state = lambda **kw: (None, {"active": True, "phase": "已通过"})
    late_cases = [
        ("已通过阶段 python heredoc 写正文", "python3 - <<'EOF'\nopen('x','w').write('a')\nEOF", 2),
        ("已通过阶段 git commit", "git commit -m \"x\"", 0),
        ("已通过阶段 git push --force", "git push --force origin master", 2),
    ]
    for name, cmd, want in late_cases:
        rc = mod.bash_write_gate(cmd, Path("/tmp"), "sid")
        ok = (rc == 0) == (want == 0)
        print(("PASS  " if ok else "FAIL  ") + name + f" 期望 {want}，实际 {rc}")
        if not ok:
            bad += 1
    # A-07 交付文档定位回退：入口文件只有「所写文档」行也能定位
    import tempfile, shutil
    sys.path.insert(0, str(ROOT / "10-运行程序" / "02-脚本底座"))
    import 模型30
    tr = Path(tempfile.mkdtemp(prefix="deliv-"))
    try:
        doc = tr / "12-健康工程" / "01-研究报告" / "00-test.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("# t\n", encoding="utf-8")
        (tr / "入口文件.md").write_text(
            "| 栏目 | 填写内容 |\n|---|---|\n| 所写文档 | 12-健康工程/01-研究报告/00-test.md，测试 |\n",
            encoding="utf-8")
        got = 模型30.deliverable_targets({"task_root": str(tr), "allowed_outputs": []})
        ok = bool(got) and Path(got[0]).resolve() == doc.resolve()
        print(("PASS  " if ok else "FAIL  ") + "交付文档定位回退「所写文档」行")
        if not ok:
            bad += 1
    finally:
        shutil.rmtree(tr, ignore_errors=True)
    bad += run_e2e_samples()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
