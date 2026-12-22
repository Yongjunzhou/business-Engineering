#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入闸与发布通道回归：Bash 分档正负样。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "10-运行程序" / "03-钩子脚本" / "01-写入前查.py"


def load_hook():
    spec = importlib.util.spec_from_file_location("write_gate", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
