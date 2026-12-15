#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 1.0 回归：五项负样（无确认停点、无子代理回执、自填确认、模板复制、主张表套话）。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/19-模型1.0回归/01-模型1.0回归.py

退出码：0 全过；1 有不符合。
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
REPO = TOOL.parents[1]
HOOK03 = TOOL / "05-钩子脚本" / "03-收工检查.py"
ROUTER = TOOL / "01-工作脚本" / "02-开工发卡" / "12-路由发卡.py"
CONFIRM = TOOL / "01-工作脚本" / "03-逐步执行" / "37-确认登记.py"
CHK79 = TOOL / "01-工作脚本" / "03-逐步执行" / "79-外部证据与模板核对.py"
CHK80 = TOOL / "01-工作脚本" / "03-逐步执行" / "80-主张表套话核对.py"
HOOK01 = TOOL / "05-钩子脚本" / "01-写入前查.py"


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def load_builder():
    spec = importlib.util.spec_from_file_location(
        "fixture", TOOL / "06-试样回归" / "00-夹具生成.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build


def case_no_stop_confirm() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-stop-")).resolve()
    try:
        manifest = {"kind": "执行清单", "steps": [
            {"id": "1.9", "name": "a", "action": "a", "inputs": [],
             "outputs": ["a.md"], "work_dir": "1.9", "monitor": "关"},
            {"id": "3.5", "name": "b", "action": "b", "inputs": [],
             "outputs": ["b.md"], "work_dir": "3.5", "monitor": "关"},
        ]}
        mp = root / "执行清单.json"
        mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        state = {
            "active": True, "batch": "b", "work_item": "b-3.5",
            "focus": "b-3.5", "manifest": str(mp), "task_root": str(root),
            "current_step": "3.5", "step_dir": str(root / "3.5"),
            "profile": "doc-authoring", "grade": "优秀",
            "stop_set": ["1.9"], "segment_required": False,
            "allowed_outputs": [], "split": "按特征",
        }
        (root / "批次状态.json").write_text(json.dumps(state, ensure_ascii=False),
                                          encoding="utf-8")
        (root / "步骤进度.json").write_text(json.dumps({
            "steps": {"1.9": {"status": "passed", "step_dir": str(root / "1.9")}}
        }, ensure_ascii=False), encoding="utf-8")
        r = run([ROUTER, "--task-root", root, "--batch", "b",
                 "--work-item", "b-3.5", "--profile", "doc-authoring"], cwd=str(root))
        ok = r.returncode == 1 and "未实名确认" in (r.stdout or "")
        return ok, f"rc={r.returncode} out={(r.stdout or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_no_subagent_receipt() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-sub-")).resolve()
    try:
        load_builder()(root, "1.9")
        mp = root / "执行清单.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        m["steps"][0]["split"] = "必拆"
        mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        (root / "1.9" / "审查拆分单.md").write_text(
            "| 路次 | 读入行段 | 审查范围 | 产出上限 | 检查项 |\n"
            "|---|---|---|---|---|\n"
            "| 1 | 产出1.md:1-1 | 内容 | 一份回执 | ①甲 ②乙 ③丙 |\n"
            "| 2 | 产出1.md:1-1 | 内容 | 一份回执 | ①甲 ②乙 ③丙 |\n\n"
            "未分配件：无\n", encoding="utf-8")
        payload = {"session_id": "fixture", "cwd": str(root),
                   "hook_event_name": "Stop"}
        r = subprocess.run([sys.executable, str(HOOK03)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=120)
        out = (r.stderr or "") + (r.stdout or "")
        ok = r.returncode == 2 and ("缺子代理台账" in out or "缺回执" in out)
        return ok, f"rc={r.returncode} err={out.strip()[:160]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_self_confirm() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-conf-")).resolve()
    try:
        step = root / "1.9"
        step.mkdir(parents=True)
        (root / "入口文件.md").write_text("# 入口\n", encoding="utf-8")
        art = step / "产出.md"
        art.write_text("# 产出\n", encoding="utf-8")
        r = run([CONFIRM, "--task-root", root, "--step-dir", step,
                 "--confirmer", "主笔", "--kind", "gate", "--stop-id", "S-1.9",
                 "--artifact", art, "--answer", "同意"])
        ok = r.returncode == 2 and "自填确认不成立" in (r.stdout or "")
        return ok, f"rc={r.returncode} out={(r.stdout or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_template_copy() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-tpl-")).resolve()
    try:
        for st in ("1.1", "1.2"):
            d = root / st
            d.mkdir(parents=True)
            (d / "产出.md").write_text(
                "# 产出\n\n本段文字在多个步骤里逐字重复，用来检验跨步模板复制是否被拦下。\n",
                encoding="utf-8")
        r = run([CHK79, "--task-root", root])
        ok = r.returncode == 1 and "跨步模板复制" in (r.stdout or "")
        return ok, f"rc={r.returncode} out={(r.stdout or '').strip()[:140]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_claim_boilerplate() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-claim-")).resolve()
    try:
        p = root / "主张表.md"
        rows = "\n".join(
            f"| C-{i:03d} | a{i} | 主张 {i} | 判断 | 本手册说明句，按手册判据陈述 | "
            f" | 按本手册判据与条款推出 | 全文 | 相关条款与判据 | 未发现反例 | 确定 |"
            for i in range(1, 6))
        p.write_text(
            "# 主张表\n\n| 编号 | 锚 | 主张 | 类型 | 归类理由 | 来源 | 推理 | 检索范围 | 检索词 | 结果 | 强度 |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|\n" + rows + "\n",
            encoding="utf-8")
        r = run([CHK80, p])
        ok = r.returncode == 1 and "全表套话" in (r.stdout or "")
        return ok, f"rc={r.returncode} out={(r.stdout or '').strip()[:140]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_write_script_blocked() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-write-")).resolve()
    try:
        (root / "批次状态.json").write_text(json.dumps({
            "active": True, "batch": "b", "owner": {"session_id": "test"},
            "task_root": str(root), "current_step": "1.1",
            "step_dir": str(root / "1.1"), "manifest": "",
            "exec_hash": "",
        }, ensure_ascii=False), encoding="utf-8")
        target = TOOL / "02-脚本底座" / "脚本底座.py"
        payload = {"session_id": "test", "cwd": str(root),
                   "tool_name": "Write",
                   "tool_input": {"file_path": str(target)}}
        r = subprocess.run([sys.executable, str(HOOK01)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=60)
        ok = r.returncode == 2 and "执行纪律文件只读" in (r.stderr or "")
        return ok, f"rc={r.returncode} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_exec_hash_mismatch() -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="m10-hash-")).resolve()
    try:
        (root / "1.1").mkdir()
        (root / "批次状态.json").write_text(json.dumps({
            "active": True, "batch": "b", "owner": {"session_id": "test"},
            "task_root": str(root), "current_step": "1.1",
            "step_dir": str(root / "1.1"), "manifest": "",
            "profile": "doc-authoring", "exec_hash": "deadbeefdeadbeef",
        }, ensure_ascii=False), encoding="utf-8")
        payload = {"session_id": "test", "cwd": str(root),
                   "hook_event_name": "Stop"}
        r = subprocess.run([sys.executable, str(HOOK03)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=60)
        ok = r.returncode == 2 and "执行纪律文件哈希已变" in (r.stderr or "")
        return ok, f"rc={r.returncode} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    cases = [
        ("无确认停点放行必拒", case_no_stop_confirm),
        ("无子代理回执放行必拒", case_no_subagent_receipt),
        ("自填确认必拒", case_self_confirm),
        ("模板复制必拒", case_template_copy),
        ("主张表全表套话必拒", case_claim_boilerplate),
        ("作者会话改脚本必拒", case_write_script_blocked),
        ("执行纪律哈希变动拒收工", case_exec_hash_mismatch),
    ]
    bad = 0
    for name, fn in cases:
        ok, detail = fn()
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok:
            print("      " + detail)
            bad += 1
    print(f"\n合计：{len(cases)} 项，符合 {len(cases) - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
