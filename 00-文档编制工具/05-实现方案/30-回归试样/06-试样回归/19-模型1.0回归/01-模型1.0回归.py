#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 1.0 回归：五项负样（无确认停点、无子代理回执、自填确认、模板复制、主张表套话）。

用法：
    python 00-文档编制工具/05-实现方案/30-回归试样/06-试样回归/19-模型1.0回归/01-模型1.0回归.py

退出码：0 全过；1 有不符合。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
HOOK03 = TOOL / "10-运行程序" / "05-钩子脚本" / "03-收工检查.py"
ROUTER = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
CONFIRM = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
CHK05 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"
CHK79 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
CHK80 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
HOOK01 = TOOL / "10-运行程序" / "05-钩子脚本" / "01-写入前查.py"


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def load_builder():
    spec = importlib.util.spec_from_file_location(
        "fixture", TOOL / "30-回归试样" / "06-试样回归" / "00-夹具生成.py")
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
        r = run([ROUTER, "发卡", "--task-root", root, "--batch", "b",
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
        r = run([CONFIRM, "确认", "--task-root", root, "--step-dir", step,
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
        r = run([CHK79, "外部证据核对", "--task-root", root])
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
        r = run([CHK80, "主张表套话", p])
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
        target = TOOL / "10-运行程序" / "02-脚本底座" / "脚本底座.py"
        payload = {"session_id": "test", "cwd": str(root),
                   "tool_name": "Write",
                   "tool_input": {"file_path": str(target)}}
        r = subprocess.run([sys.executable, str(HOOK01)],
                           input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(root), timeout=60)
        ok = r.returncode == 2 and "实现方案文件只读" in (r.stderr or "")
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
        ok = r.returncode == 2 and "实现方案文件哈希已变" in (r.stderr or "")
        return ok, f"rc={r.returncode} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def make_model20_root(kind: str = "good") -> Path:
    """模型 2.0 五查试样：句式、读据、缺口登记、取证事件与路由卡齐的最小步。"""
    root = Path(tempfile.mkdtemp(prefix="m10-m20-")).resolve()
    step = root / "1.1"
    step.mkdir(parents=True)
    (root / "入口文件.md").write_text(
        "# 入口文件\n\n| 栏目 | 内容 |\n|---|---|\n| 拟保证级别 | AI 审过稿 |\n",
        encoding="utf-8")
    src = root / "源材料.md"
    src_bytes = (
        "# 源材料\n\n"
        "系统工程师负责跨学科整合并在全生存周期内对系统整体负责。\n"
    ).encode("utf-8")
    src.write_bytes(src_bytes)
    fp = hashlib.sha256(src_bytes).hexdigest()[:8]
    quote = "系统工程师负责跨学科整合并在全生存周期内对系统整体负责。"
    body = (
        "# 正文\n\n"
        "系统工程师对系统整体在全生存周期内承担跨学科整合责任，这一表述来自源材料第 3 行的定义句，"
        "本步只陈述这一句，不改写原文，也不补充源材料没有写出的职责。\n"
    )
    if kind == "placeholder":
        body = "# 正文\n\n本步是一份模型 1.0 试跑正文。\n"
    elif kind == "selfpass":
        body += "\n五查结果：全部通过。\n"
    (step / "产出.md").write_text(body, encoding="utf-8")
    cite = (
        "# 引文定位\n\n"
        "| 项目编号 | 文件路径 | 读到行号 | 指纹前八位 | read_id | 原文引句 |\n"
        "|---|---|---|---|---|---|\n"
        f"| R-01 | {src} | 3-3 | {fp} | r1 | {quote} |\n"
    )
    (step / "引文定位.md").write_text(cite, encoding="utf-8")
    gap = (
        "# 缺口登记\n\n"
        "| 编号 | 位置 | 缺什么 | 影响哪句主张 | 已检索范围 | 待谁补 |\n"
        "|---|---|---|---|---|---|\n"
        "| G-01 | 正文第 1 节 | 未核标准原文 | 系统工程师职责表述 | 已读源材料全文 | 主笔 |\n"
    )
    (root / "缺口登记.md").write_text(gap, encoding="utf-8")
    (step / "路由卡.md").write_text(
        "# 路由卡 1.1\n\n| 栏目 | 内容 |\n|---|---|\n| 步号 | 1.1 |\n",
        encoding="utf-8")
    events = [
        {"event": "read", "step": "1.1", "read_id": "r1", "intent": "写作前研读",
         "file": str(src), "lines": [3, 3], "fp": fp, "quote": quote,
         "ts": "2026-12-15 10:00:00"},
    ]
    if kind == "selfconfirm":
        events.append({"event": "confirm", "kind": "gate", "confirmer": "主笔",
                       "answer": "同意", "nonce": "abc12345",
                       "artifact_fp": "deadbeef", "step": "1.1"})
    (root / "取证事件.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
        encoding="utf-8")
    if kind == "selfconfirm":
        (root / "确认事件.jsonl").write_text(
            json.dumps({"event": "confirm", "kind": "gate", "confirmer": "主笔",
                        "answer": "同意", "nonce": "abc12345",
                        "artifact_fp": "deadbeef", "step": "1.1"},
                       ensure_ascii=False) + "\n", encoding="utf-8")
    state = {
        "active": True, "batch": "m20", "task_root": str(root),
        "current_step": "1.1", "step_dir": str(step),
        "model_version": "2.0", "allowed_outputs": ["1.1/产出.md"],
    }
    (root / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False), encoding="utf-8")
    if kind == "missing_cite":
        (step / "引文定位.md").unlink()
    if kind == "missing_gap":
        (root / "缺口登记.md").unlink()
    if kind == "template_copy":
        other = root / "1.2"
        other.mkdir()
        line = ("系统工程师对系统整体在全生存周期内承担跨学科整合责任，这一表述来自源材料第 3 行的定义句，"
                "本步只陈述这一句，不改写原文，也不补充源材料没有写出的职责。")
        (other / "产出.md").write_text("# 正文\n\n" + line + "\n", encoding="utf-8")
    return root


def run_model20_case(kind: str, want_fail: bool, expect: str) -> tuple[bool, str]:
    root = make_model20_root(kind)
    try:
        r = run([CHK05, "总跑", root / "1.1", "--no-ledger"])
        out = (r.stdout or "") + (r.stderr or "")
        ok = (r.returncode == 1) if want_fail else (r.returncode == 0)
        if want_fail:
            ok = ok and expect in out
        return ok, f"rc={r.returncode} out={out.strip()[:200]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_model20_good() -> tuple[bool, str]:
    return run_model20_case("good", False, "")


def case_model20_placeholder() -> tuple[bool, str]:
    return run_model20_case("placeholder", True, "insubstantial_output")


def case_model20_selfpass() -> tuple[bool, str]:
    return run_model20_case("selfpass", True, "自说通过")


def case_model20_missing_cite() -> tuple[bool, str]:
    return run_model20_case("missing_cite", True, "missing_cite")


def case_model20_missing_gap() -> tuple[bool, str]:
    return run_model20_case("missing_gap", True, "missing_gap")


def case_model20_template_copy() -> tuple[bool, str]:
    return run_model20_case("template_copy", True, "模板复制")


def case_model20_self_confirm() -> tuple[bool, str]:
    return run_model20_case("selfconfirm", True, "自填确认")


def main() -> int:
    cases = [
        ("无确认停点放行必拒", case_no_stop_confirm),
        ("无子代理回执放行必拒", case_no_subagent_receipt),
        ("自填确认必拒", case_self_confirm),
        ("模板复制必拒", case_template_copy),
        ("主张表全表套话必拒", case_claim_boilerplate),
        ("作者会话改脚本必拒", case_write_script_blocked),
        ("实现方案哈希变动拒收工", case_exec_hash_mismatch),
        ("模型 2.0 五查 正样通过", case_model20_good),
        ("模型 2.0 五查 占位短文必拒", case_model20_placeholder),
        ("模型 2.0 五查 自说通过必拒", case_model20_selfpass),
        ("模型 2.0 五查 缺引文定位必拒", case_model20_missing_cite),
        ("模型 2.0 五查 缺缺口登记必拒", case_model20_missing_gap),
        ("模型 2.0 五查 跨步模板复制必拒", case_model20_template_copy),
        ("模型 2.0 五查 自填确认必拒", case_model20_self_confirm),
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
