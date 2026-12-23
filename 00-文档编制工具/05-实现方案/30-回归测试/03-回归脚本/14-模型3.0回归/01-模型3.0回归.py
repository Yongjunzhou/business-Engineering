#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 3.0 回归：覆盖方案 8.1 十条用例与清单必读行段。

用法：
    python 00-文档编制工具/05-实现方案/30-回归测试/03-回归脚本/14-模型3.0回归/01-模型3.0回归.py

退出码：0 全过；1 有不符合。
"""
from __future__ import annotations

import importlib.util
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
HOOK01 = TOOL / "10-运行程序" / "03-钩子脚本" / "01-写入前查.py"
HOOK03 = TOOL / "10-运行程序" / "03-钩子脚本" / "03-收工检查.py"
HOOK04 = TOOL / "10-运行程序" / "03-钩子脚本" / "04-子代理闸.py"
HOOK05 = TOOL / "10-运行程序" / "03-钩子脚本" / "05-子代理收工.py"
HOOK07 = TOOL / "10-运行程序" / "03-钩子脚本" / "07-首动作锁.py"
CHK05 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"
PARSE13 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "01-清单接入.py"
GUIDE = REPO / "00-文档编制工具" / "02-系统需求" / "00-文档编制作业指南.md"

sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
import 模型30  # noqa: E402
import 规则集视图 as V  # noqa: E402

_LF_SPEC = importlib.util.spec_from_file_location(
    "legacy_fixture", TOOL / "30-回归测试" / "03-回归脚本" / "06-节点锚冻结" / "02-旧版夹具.py")
legacy_fx = importlib.util.module_from_spec(_LF_SPEC)
_LF_SPEC.loader.exec_module(legacy_fx)


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def hook(script: Path, payload: dict, cwd: Path):
    return subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(cwd), timeout=120)


# ---------------------------------------------------------------- 夹具

def step_manifest() -> list[dict]:
    return [
        {
            "id": "1", "name": "目的确立", "stage": "目的确立",
            "action": "1A 题旨与框架",
            "outputs": ["内涵一页"],
            "substeps": [{"id": "1A", "name": "题旨与框架", "orig_steps": "1.1–1.5",
                          "outputs": ["内涵一页"]}],
            "required_reading": [
                {"kind": "规则", "path": "依据/规则.md", "start": 1, "end": 10,
                 "purpose": "本步判据"},
            ],
            "generation_note": True, "max_rounds": 3, "work_dir": "1",
            "stop": "按等级停点",
        },
        {
            "id": "2", "name": "原料选取", "stage": "原料选取",
            "action": "2A 全库点检",
            "outputs": ["点检表"],
            "substeps": [{"id": "2A", "name": "全库点检", "orig_steps": "2.1–2.3",
                          "outputs": ["点检表"]}],
            "required_reading": [
                {"kind": "规则", "path": "依据/规则.md", "start": 1, "end": 10,
                 "purpose": "本步判据"},
            ],
            "generation_note": True, "max_rounds": 3, "work_dir": "2",
            "stop": "按等级停点",
        },
    ]


def write_manifest(root: Path, steps: list[dict] | None = None) -> Path:
    mp = root / "执行清单.json"
    data = {
        "kind": "来源清单", "model_version": "3.0", "profile": "doc-authoring",
        "mode": "base",
        "guide": {"path": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
                  "fp": "00000000", "section_anchor": ""},
        "confirmed_by": "用户", "confirmed_at": "2026-12-16T09:00:00",
        "count": len(steps or step_manifest()),
        "steps": steps or step_manifest(),
    }
    mp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return mp


def make_root(phase: str = "待读依据", step: str = "1", round_no: int = 0,
              steps: list[dict] | None = None) -> Path:
    root = Path(tempfile.mkdtemp(prefix="m30-")).resolve()
    (root / "入口文件.md").write_text(
        "# 入口文件\n\n| 栏目 | 内容 |\n|---|---|\n"
        "| 预算与范围 | 可用时间：2小时；可验证步数：7；质量上限：良好 |\n"
        "| 质量等级 | 良好 |\n", encoding="utf-8")
    (root / "依据").mkdir()
    (root / "依据" / "规则.md").write_text(
        "".join(f"规则第 {i} 行：必遵要点。\n" for i in range(1, 21)), encoding="utf-8")
    sd = root / step
    sd.mkdir()
    (sd / "路由卡.md").write_text(
        "# 路由卡 1\n\n| 栏目 | 内容 |\n|---|---|\n| 步号 | 1 |\n"
        "| 本步产出将接受独立审查 | 本步产出须通过过程符合性审查与文档质量审查两类独立子代理审查。 |\n",
        encoding="utf-8")
    write_manifest(root, steps)
    write_state(root, phase, step=step, round_no=round_no)
    return root


def write_state(root: Path, phase: str, step: str = "1", round_no: int = 0,
                **extra) -> dict:
    sd = root / step
    state = {
        "active": True, "batch": "b", "work_item": f"b-{step}",
        "focus": f"b-{step}",
        "owner": {"session_id": "test", "pid": 0, "started_at": "2026-12-16 09:00"},
        "profile": "doc-authoring", "grade": "良好",
        "model_version": "3.0", "task_root": str(root),
        "manifest": str(root / "执行清单.json"),
        "current_step": step, "step_dir": str(sd), "work_dir": str(sd),
        "allowed_outputs": [], "exec_hash": "",
        "phase": phase, "review_round": round_no, "review_plan": "",
        "snapshot_fp": "", "final_receipts": [], "read_requirements": [],
        "stop_attempts": 0, "passed": False,
        "issued_at": "2026-12-16 09:00", "segment_required": False,
        "allowed_agent_ids": [], "target_files": [],
    }
    state.update(extra)
    (root / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def read_state(root: Path) -> dict:
    return json.loads((root / "批次状态.json").read_text(encoding="utf-8"))


def write_reads(root: Path, step: str = "1", read_id: str = "r-1a-001",
                lines: tuple[int, int] = (1, 10)) -> None:
    rec = {"event": "read", "step": step, "read_id": read_id,
           "file": "依据/规则.md", "lines": [lines[0], lines[1]],
           "quote": "规则第 1 行：必遵要点。", "fp": "abcd1234",
           "intent": "读必读依据", "ts": "2026-12-16 10:00"}
    (root / "取证事件.jsonl").write_text(
        json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")


def write_research(sd: Path, read_id: str = "r-1a-001") -> Path:
    p = sd / "研读记录.md"
    p.write_text(
        "# 研读记录（步 1）\n\n"
        "| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
        "|---|---|---|---|---|---|\n"
        f"| 规则 | 依据/规则.md | 1-10 | 按判据写 | 内涵一页 | {read_id} |\n\n"
        "理解摘要：\n\n| 序号 | 摘要 |\n|---|---|\n| 1 | 必读规则已读全并留读迹。 |\n",
        encoding="utf-8")
    return p


def write_output(sd: Path, name: str = "内涵一页.md") -> Path:
    p = sd / name
    p.write_text(
        "# 内涵一页\n\n"
        "本页把本步要立的内涵写到结构层，讲清对象由哪些部分组成、各部分之间怎样相互支撑，"
        "以及为什么这样组织才把目的立住，避免只写现象与口号。\n",
        encoding="utf-8")
    return p


def write_gen(sd: Path) -> Path:
    p = sd / "生成说明.md"
    p.write_text(
        "# 生成说明（步 1）\n\n"
        "| 产出位置 | 依据类别 | 依据来源（文件与行段、模板栏或范例落点） | 落实方式 | 取舍与未落项 | 待确认 |\n"
        "|---|---|---|---|---|---|\n"
        "| 内涵一页 | 规则 | 依据/规则.md 行 1-10 | 按必读规则逐条落实 | 无 | 无 |\n",
        encoding="utf-8")
    return p


def write_plan(root: Path, sd: Path, round_no: int = 1,
               drop_route: str = "", coverage_gap: bool = False) -> Path:
    routes = []
    for rid, cls in (("P1", "过程符合性审查"), ("P2", "过程符合性审查"),
                     ("Q1", "文档质量审查"), ("Q2", "文档质量审查")):
        if rid == drop_route:
            continue
        routes.append(f"| {rid} | {cls} | R{round_no} | 内涵一页.md:1-40 | 本路判据 | 3 | "
                      f"审查回执/{rid}-R{round_no}.md |")
    cov_item = "别的件" if coverage_gap else "内涵一页"
    text = (
        f"# 审查拆分方案（步 1，第 {round_no} 轮）\n\n"
        "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n"
        "|---|---|---|---|---|---|---|\n"
        + "\n".join(routes) + "\n\n"
        "覆盖清单：\n\n"
        "| 产出件或章节 | 覆盖路次 |\n|---|---|\n"
        f"| {cov_item} | P1、P2、Q1、Q2 |\n"
    )
    p = sd / "审查拆分方案.md"
    p.write_text(text, encoding="utf-8")
    return p


def receipt_text(cls: str, route: str, round_no: int, conclusion: str = "合格",
                 must_fix: int = 0, fingerprint: str = "12345678") -> str:
    finding = ("| F1 | 必改 | 内涵一页 行 3 | 缺一处线索 | 补线索 |\n"
               if must_fix else "| F1 | 建议 | 内涵一页 行 3 | 可更具体 | 酌改 |\n")
    return (
        f"# {'过程符合性审查回执' if cls == '过程符合性审查' else '文档质量审查回执'}\n\n"
        "| 栏目 | 内容 |\n|---|---|\n"
        f"| 类别 | {cls} |\n"
        f"| 轮次 | R{round_no} |\n"
        f"| 路次 | {route} |\n"
        "| 被审范围与输入行段 | 内涵一页.md 1-40 |\n"
        f"| 被审件指纹 | {fingerprint} |\n"
        "| agent_id |  |\n"
        f"| 审查会话号与父会话号 | S-{route}-R{round_no} / S-MAIN |\n"
        f"| 结论 | {conclusion} |\n"
        "| 毒样报出情况 | 三处全报 |\n"
        "| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
        "核对项：\n\n"
        "| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
        f"| {route}-01 | 一 | 判据一 | 行 1 | 通过 |\n"
        f"| {route}-02 | 二 | 判据二 | 行 2 | 通过 |\n"
        f"| {route}-03 | 三 | 判据三 | 行 3 | 通过 |\n\n"
        "发现清单：\n\n"
        "| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
        "|---|---|---|---|---|\n"
        + finding
    )


def finish_review(root: Path, route: str, cls: str, round_no: int,
                  agent_id: str, conclusion: str = "合格", must_fix: int = 0):
    sd = root / "1"
    rec_dir = sd / "审查回执"
    rec_dir.mkdir(parents=True, exist_ok=True)
    receipt = rec_dir / f"{route}-R{round_no}.md"
    fp = "12345678"
    sp = root / "批次状态.json"
    if sp.is_file():
        try:
            fp = str(json.loads(sp.read_text(encoding="utf-8")).get("snapshot_fp") or fp)
        except Exception:
            pass
    receipt.write_text(receipt_text(cls, route, round_no, conclusion, must_fix,
                                    fingerprint=fp), encoding="utf-8")
    prompt = (
        f"模式: 单件\n类别: {cls}\n轮次: R{round_no}\n路次: {route}\n"
        f"任务根: {root}\n目标: {sd}\n回执: {receipt}\n"
        f"任务: 工作项 b-1\n独立: 是\n"
    )
    payload = {"cwd": str(root), "session_id": "test", "agent_id": agent_id,
               "agent_transcript_path": "", "last_assistant_message": prompt}
    r = hook(HOOK05, payload, root)
    return r, receipt, prompt


def finish_all(root: Path, round_no: int = 1, agent_prefix: str = "a",
               overrides: dict | None = None) -> None:
    overrides = overrides or {}
    for i, (rid, cls) in enumerate((
            ("P1", "过程符合性审查"), ("P2", "过程符合性审查"),
            ("Q1", "文档质量审查"), ("Q2", "文档质量审查"))):
        opts = overrides.get(rid, {})
        r, _, _ = finish_review(
            root, rid, cls, round_no, f"{agent_prefix}-{i + 1}",
            conclusion=opts.get("conclusion", "合格"),
            must_fix=opts.get("must_fix", 0))
        if r.returncode != 0:
            raise RuntimeError(f"子代理收工夹具未过：{rid}：{r.stderr}")


def ready_step(root: Path, phase: str = "可产出", round_no: int = 0,
               with_plan: bool = False, round_plan: int | None = None) -> Path:
    """补齐读迹、研读记录、产出与生成说明。"""
    write_reads(root)
    sd = root / "1"
    write_research(sd)
    write_output(sd)
    write_gen(sd)
    if with_plan:
        rp = round_plan if round_plan is not None else (round_no or 1)
        write_plan(root, sd, rp)
    return sd


def set_snapshot(root: Path, round_no: int = 1, **kw) -> dict:
    st = read_state(root)
    st["review_round"] = round_no
    st["snapshot_fp"] = 模型30.compute_snapshot_fp(st)
    st.update(kw)
    (root / "批次状态.json").write_text(
        json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    return st


# ---------------------------------------------------------------- 用例

def case_unread_blocks_output() -> tuple[bool, str]:
    root = make_root("待读依据")
    try:
        sd = root / "1"
        write_research(sd)  # 先有研读记录表，但还没有读事件
        target = sd / "内涵一页.md"
        payload = {"cwd": str(root), "session_id": "test", "tool_name": "Write",
                   "tool_input": {"file_path": str(target)}}
        r1 = hook(HOOK01, payload, root)
        ok1 = r1.returncode == 2 and "读迹闸" in (r1.stderr or "")
        # 只读 1-5 行：缺 6-10 行段
        write_reads(root, lines=(1, 5))
        r2 = hook(HOOK01, payload, root)
        ok2 = r2.returncode == 2 and "6-10" in (r2.stderr or "")
        # 读全但研读记录未列 read_id
        write_reads(root, lines=(1, 10))
        (sd / "研读记录.md").write_text("# 研读记录\n\n没有读据表。\n", encoding="utf-8")
        r3 = hook(HOOK01, payload, root)
        ok3 = r3.returncode == 2 and "研读记录" in (r3.stderr or "")
        # 读迹与研读记录齐：放行并转 可产出
        write_research(sd)
        r4 = hook(HOOK01, payload, root)
        ok4 = r4.returncode == 0 and read_state(root).get("phase") == "可产出"
        ok = ok1 and ok2 and ok3 and ok4
        return ok, f"rc={r1.returncode}/{r2.returncode}/{r3.returncode}/{r4.returncode} " \
                   f"err1={(r1.stderr or '').strip()[:80]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_missing_gen_note() -> tuple[bool, str]:
    root = make_root("可产出")
    try:
        sd = root / "1"
        write_reads(root)
        write_research(sd)
        write_output(sd)  # 缺生成说明
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r = hook(HOOK03, payload, root)
        ok = r.returncode == 2 and "生成说明" in (r.stderr or "")
        # 补齐生成说明与拆分方案后，收工转待审查并给出下一路调用
        write_gen(sd)
        write_plan(root, sd, 1)
        r2 = hook(HOOK03, payload, root)
        st = read_state(root)
        ok2 = (r2.returncode == 2 and "下一路审查调用" in (r2.stderr or "")
               and st.get("phase") == "待审查" and st.get("review_round") == 1
               and bool(st.get("snapshot_fp")))
        return ok and ok2, f"rc={r.returncode}/{r2.returncode} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_first_action_lock() -> tuple[bool, str]:
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, phase="待读依据")
        write_state(root, "待审查", round_no=1)
        write_plan(root, sd, 1)
        payload_read = {"cwd": str(root), "session_id": "test", "tool_name": "Read",
                        "tool_input": {"file_path": str(sd / "内涵一页.md")}}
        r_read = hook(HOOK07, payload_read, root)
        payload = {"cwd": str(root), "session_id": "test", "tool_name": "Bash",
                   "tool_input": {"command": "ls"}}
        r1 = hook(HOOK07, payload, root)
        out1 = (r1.stdout or "") + (r1.stderr or "")
        ok1 = (r_read.returncode == 0 and r1.returncode == 2 and "首动作锁" in out1
               and "下一路审查调用" in out1 and "permissionDecision" in out1)
        payload_agent = {"cwd": str(root), "session_id": "test",
                         "tool_name": "Agent", "tool_input": {}}
        r2 = hook(HOOK07, payload_agent, root)
        ok2 = r2.returncode == 0
        # 写入门同样拒写
        payload_w = {"cwd": str(root), "session_id": "test", "tool_name": "Write",
                     "tool_input": {"file_path": str(sd / "内涵一页.md")}}
        r3 = hook(HOOK01, payload_w, root)
        ok3 = r3.returncode == 2 and "首动作锁" in (r3.stderr or "")
        return ok1 and ok2 and ok3, f"rc={r1.returncode}/{r2.returncode}/{r3.returncode} out={out1[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_quality_fail_blocks_pass() -> tuple[bool, str]:
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        set_snapshot(root, 1)
        finish_all(root, round_no=1,
                   overrides={"Q2": {"conclusion": "不合格"}})
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r = hook(HOOK03, payload, root)
        st = read_state(root)
        ok = (r.returncode == 2 and "待修改" in (r.stderr or "")
              and st.get("phase") == "待修改" and not st.get("passed"))
        return ok, f"rc={r.returncode} phase={st.get('phase')} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_plan_gap_not_closed() -> tuple[bool, str]:
    # 子例一：缺一路回执
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        set_snapshot(root, 1)
        finish_review(root, "P1", "过程符合性审查", 1, "a-1")
        finish_review(root, "P2", "过程符合性审查", 1, "a-2")
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r1 = hook(HOOK03, payload, root)
        ok1 = r1.returncode == 2 and "未闭合" in (r1.stderr or "")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    # 子例二：覆盖清单有缺口
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=False)
        write_plan(root, sd, 1, coverage_gap=True)
        set_snapshot(root, 1)
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r2 = hook(HOOK03, payload, root)
        ok2 = r2.returncode == 2 and "覆盖清单" in (r2.stderr or "")
        return ok1 and ok2, f"rc={r1.returncode}/{r2.returncode} err2={(r2.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_receipt_protected_and_done() -> tuple[bool, str]:
    root = make_root("可产出")
    try:
        sd = root / "1"
        ready_step(root, phase="可产出")
        rec = sd / "审查回执"
        rec.mkdir(parents=True, exist_ok=True)
        target = rec / "P1-R1.md"
        payload = {"cwd": str(root), "session_id": "test", "tool_name": "Write",
                   "tool_input": {"file_path": str(target)}}
        r1 = hook(HOOK01, payload, root)
        ok1 = r1.returncode == 2 and "审查回执" in (r1.stderr or "")
        # 子代理写回执放行
        payload_sub = dict(payload, agent_id="a-1")
        r2 = hook(HOOK01, payload_sub, root)
        ok2 = r2.returncode == 0
        # 主会话写审查台账被拒
        ledger = root / "审查台账.jsonl"
        payload_l = {"cwd": str(root), "session_id": "test", "tool_name": "Write",
                     "tool_input": {"file_path": str(ledger)}}
        r3 = hook(HOOK01, payload_l, root)
        ok3 = r3.returncode == 2 and "审查台账" in (r3.stderr or "")
        # 无 agent_id 的子代理收工被拒
        rec2 = sd / "审查回执"
        receipt = rec2 / "P1-R1.md"
        receipt.write_text(receipt_text("过程符合性审查", "P1", 1), encoding="utf-8")
        prompt = (f"模式: 单件\n类别: 过程符合性审查\n轮次: R1\n路次: P1\n"
                  f"任务根: {root}\n目标: {sd}\n回执: {receipt}\n"
                  f"任务: 工作项 b-1\n独立: 是\n")
        p5 = {"cwd": str(root), "session_id": "test",
              "agent_transcript_path": "", "last_assistant_message": prompt}
        r4 = hook(HOOK05, p5, root)
        ok4 = r4.returncode == 2 and "agent_id" in (r4.stderr or "")
        return ok1 and ok2 and ok3 and ok4, \
            f"rc={r1.returncode}/{r2.returncode}/{r3.returncode}/{r4.returncode} " \
            f"err={(r4.stderr or '').strip()[:100]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_done_without_agent_id_not_counted() -> tuple[bool, str]:
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        set_snapshot(root, 1)
        finish_all(root, round_no=1)
        ledger = root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
        rows = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
        for row in rows:
            if row.get("event") == "done" and str(row.get("route")) == "Q2":
                row["agent_id"] = ""
        ledger.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                          encoding="utf-8")
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r = hook(HOOK03, payload, root)
        ok = r.returncode == 2 and "未闭合" in (r.stderr or "") and "agent_id" in (r.stderr or "")
        return ok, f"rc={r.returncode} err={(r.stderr or '').strip()[:140]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_round3_freezes() -> tuple[bool, str]:
    """旧批优加轮次上限仍有必改：转待修改，按回执修改后收工直接过关，不再复审。"""
    root = make_root("待审查", round_no=3)
    try:
        write_state(root, "待审查", round_no=3, grade="优加")
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n| 栏目 | 内容 |\n|---|---|\n| 质量等级 | 优加 |\n",
            encoding="utf-8")
        sd = root / "1"
        ready_step(root, with_plan=False)
        write_plan(root, sd, 3)
        set_snapshot(root, 3)
        finish_all(root, round_no=3, overrides={"Q1": {"must_fix": 1}})
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r = hook(HOOK03, payload, root)
        st = read_state(root)
        ok = (r.returncode == 2 and st.get("phase") == "待修改"
              and "达本等级审查轮次上限（3 轮）" in (r.stderr or "")
              and not st.get("passed"))
        return ok, f"rc={r.returncode} phase={st.get('phase')} err={(r.stderr or '').strip()[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_cap_rework_gate() -> tuple[bool, str]:
    """达等级轮次上限：须按回执修改审核问题并写修改处置表，核过才进入下一阶段。"""
    root = make_root("待审查", round_no=1)
    try:
        write_state(root, "待审查", round_no=1, grade="良好")
        sd = root / "1"
        ready_step(root, with_plan=False)
        write_plan(root, sd, 1)
        set_snapshot(root, 1)
        finish_all(root, round_no=1, overrides={"Q1": {"must_fix": 1}})
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r1 = hook(HOOK03, payload, root)
        st1 = read_state(root)
        ok1 = (r1.returncode == 2 and st1.get("phase") == "待修改"
               and st1.get("rework_reason") == "审查必改"
               and any(str(i.get("key")) == "Q1-F1"
                       for i in (st1.get("rework_items") or [])))
        # 未改产出直接收工：冻结快照未变，拒
        r2 = hook(HOOK03, payload, root)
        ok2 = (r2.returncode == 2 and "冻结快照未变化" in (r2.stderr or "")
               and not read_state(root).get("passed"))
        # 改了产出但缺修改处置表：拒
        out = sd / "内涵一页.md"
        out.write_text(out.read_text(encoding="utf-8")
                       + "\n补：按 Q1-F1 修改第三条线索。\n", encoding="utf-8")
        r3 = hook(HOOK03, payload, root)
        ok3 = (r3.returncode == 2 and "修改处置表" in (r3.stderr or "")
               and not read_state(root).get("passed"))
        # 修改处置表缺必改项：拒
        (sd / "修改处置表.md").write_text(
            "# 修改处置表（步 1）\n\n"
            "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
            "| P1-F9 | P1 | 别的项 | 补一处线索 | 内涵一页.md 行 3 |\n", encoding="utf-8")
        r4 = hook(HOOK03, payload, root)
        ok4 = (r4.returncode == 2 and "缺必改项" in (r4.stderr or "")
               and not read_state(root).get("passed"))
        # 完整处置表且产出已改：过步，到良好级阶段 1 中间停点发停点卡
        (sd / "修改处置表.md").write_text(
            "# 修改处置表（步 1）\n\n"
            "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
            "| Q1-F1 | Q1 | 缺一处线索 | 在内涵一页第三条补线索 | 内涵一页.md 行 3 |\n",
            encoding="utf-8")
        r5 = hook(HOOK03, payload, root)
        st5 = read_state(root)
        prog = json.loads((root / "步骤进度.json").read_text(encoding="utf-8")) \
            if (root / "步骤进度.json").is_file() else {}
        ok5 = (r5.returncode == 0
               and "已发停点卡" in (r5.stderr or "")
               and "中间停点" in (r5.stderr or "")
               and st5.get("current_step") == "1"
               and ((prog.get("steps") or {}).get("1") or {}).get("status") == "passed"
               and bool(st5.get("cap_closure")))
        ok = ok1 and ok2 and ok3 and ok4 and ok5
        return ok, (f"1={ok1} 2={ok2} 3={ok3} 4={ok4} 5={ok5} "
                    f"r1={(r1.stderr or '').strip()[:80]} r2={(r2.stderr or '').strip()[:80]} "
                    f"r4={(r4.stderr or '').strip()[:120]} r5={(r5.stderr or '').strip()[:140]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_cap_rework_in_gen_note() -> tuple[bool, str]:
    """达上限时修改处置表写在生成说明分节，不再另立独立文件。"""
    root = make_root("待审查", round_no=1)
    try:
        write_state(root, "待审查", round_no=1, grade="良好")
        sd = root / "1"
        ready_step(root, with_plan=False)
        write_plan(root, sd, 1)
        set_snapshot(root, 1)
        finish_all(root, round_no=1, overrides={"Q1": {"must_fix": 1}})
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r1 = hook(HOOK03, payload, root)
        out = sd / "内涵一页.md"
        out.write_text(out.read_text(encoding="utf-8")
                       + "\n补：按 Q1-F1 修改第三条线索。\n", encoding="utf-8")
        gen = sd / "生成说明.md"
        gen.write_text(gen.read_text(encoding="utf-8") + (
            "\n\n修改处置表：\n\n"
            "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n"
            "|---|---|---|---|---|\n"
            "| Q1-F1 | Q1 | 缺一处线索 | 在内涵一页第三条补线索 | 内涵一页.md 行 3 |\n"
        ), encoding="utf-8")
        r2 = hook(HOOK03, payload, root)
        st2 = read_state(root)
        prog = json.loads((root / "步骤进度.json").read_text(encoding="utf-8")) \
            if (root / "步骤进度.json").is_file() else {}
        ok = (r1.returncode == 2 and r1.stderr.find("待修改") >= 0
              and r2.returncode == 0
              and "已发停点卡" in (r2.stderr or "")
              and "中间停点" in (r2.stderr or "")
              and ((prog.get("steps") or {}).get("1") or {}).get("status") == "passed"
              and not (sd / "修改处置表.md").exists())
        return ok, f"r1={r1.returncode} r2={r2.returncode} step={st2.get('current_step')} err={(r2.stderr or '')[:160]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_grade_stop_consistency() -> tuple[bool, str]:
    """等级与停点集合核一致性：状态等级对入口文件，停点集合对算得结果。"""
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        set_snapshot(root, 1)
        finish_all(root, round_no=1)
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        st = read_state(root)
        st["grade"] = "优秀"
        (root / "批次状态.json").write_text(
            json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        r1 = hook(HOOK03, payload, root)
        ok1 = r1.returncode == 2 and "等级或停点集合核对未过" in (r1.stderr or "")
        manifest = json.loads((root / "执行清单.json").read_text(encoding="utf-8"))
        from 段授权模型 import grade_stop_set
        derived = grade_stop_set(manifest, "良好")
        wrong = ["1"] if derived != ["1"] else ["2"]
        st["grade"] = "良好"
        st["stop_set"] = wrong
        (root / "批次状态.json").write_text(
            json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        r2 = hook(HOOK03, payload, root)
        ok2 = r2.returncode == 2 and "停点集合" in (r2.stderr or "")
        return ok1 and ok2, f"r1={r1.returncode} r2={r2.returncode} err={(r2.stderr or '')[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_all_pass_auto_next() -> tuple[bool, str]:
    root = make_root("可产出")
    try:
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n| 栏目 | 内容 |\n|---|---|\n"
            "| 预算与范围 | 可用时间：2小时；可验证步数：7；质量上限：良好 |\n"
            "| 质量等级 | 合格 |\n", encoding="utf-8")
        write_state(root, "可产出", grade="合格")
        ready_step(root)
        payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
        r = hook(HOOK03, payload, root)
        st = read_state(root)
        card2 = root / "2" / "路由卡.md"
        prog = json.loads((root / "步骤进度.json").read_text(encoding="utf-8")) \
            if (root / "步骤进度.json").is_file() else {}
        ok = (r.returncode == 2
              and "已自动发下一步卡" in (r.stderr or "")
              and card2.is_file()
              and st.get("current_step") == "2"
              and st.get("phase") == "待读依据"
              and ((prog.get("steps") or {}).get("1") or {}).get("status") == "passed")
        return ok, (f"rc={r.returncode} step={st.get('current_step')} "
                    f"phase={st.get('phase')} err={(r.stderr or '').strip()[:160]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_stop_sets() -> tuple[bool, str]:
    manifest = {"model_version": "3.0", "steps": [{"id": str(i)} for i in range(1, 8)]}
    from 段授权模型 import grade_stop_set
    ok = (grade_stop_set(manifest, "一般") == []
          and grade_stop_set(manifest, "合格") == ["7"]
          and grade_stop_set(manifest, "良好") == ["1", "7"]
          and grade_stop_set(manifest, "优秀") == ["1", "3", "7"]
          and grade_stop_set(manifest, "优加") == [str(i) for i in range(1, 8)])
    return ok, ""


def case_model20_unchanged() -> tuple[bool, str]:
    spec = importlib.util.spec_from_file_location(
        "m10", TOOL / "30-回归测试" / "03-回归脚本" / "13-模型1.0回归" / "01-模型1.0回归.py")
    m10 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m10)
    root = m10.make_model20_root("good")
    try:
        r = run([CHK05, "总跑", root / "1.1", "--no-ledger"])
        ok1 = r.returncode == 0
    finally:
        shutil.rmtree(root, ignore_errors=True)
    # 2.0 旧清单指纹与新指南不符时按步骤表锚兼容（28 的 check_source）
    spec28 = importlib.util.spec_from_file_location(
        "m28", TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "01-清单接入引擎.py")
    m28 = importlib.util.module_from_spec(spec28)
    spec28.loader.exec_module(m28)
    tmp = Path(tempfile.mkdtemp(prefix="m30-m20-"))
    try:
        guide = legacy_fx.write_guide(tmp / "旧版指南.md")
        manifest = legacy_fx.build_manifest(guide)
        guide.write_text(
            legacy_fx.GUIDE_TEXT.replace("开工先读用户提示词", "开工先读用户提示词（改）"),
            encoding="utf-8")
        m28.check_source(manifest, "base")
        ok2 = True
    except Exception:
        ok2 = False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ok1 and ok2, f"model20_rc={r.returncode} compat={ok2}"


def _legacy_v3_guide_text() -> str:
    """旧 3.0 三列表式（步、步名、工序）夹具，供显式 --model-version 3.0 解析用例。"""
    rows = [
        ("1", "目的确立", "1A 题旨与框架（1.1–1.5）"),
        ("2", "原料选取", "2A 全库点检（2.1–2.3）"),
        ("3", "框架设计", "3A 框架与标题（3.1–3.4）"),
        ("4", "正文编写", "4A 底本与量测（4.1–4.2）"),
        ("5", "概念审查", "5A 概念与定义（5.1–5.3）"),
        ("6", "文字定稿", "6A 名实与边界（6.1–6.4）"),
        ("7", "成稿交付", "7A 读者终读（7.1–7.2）"),
    ]
    out = ["# 旧版指南（模型 3.0 表式夹具）", "", "| 步 | 步名 | 工序 |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    for i in range(1, 8):
        out += ["", f"### 7.{i} 阶段夹具", "", f"第 {i} 阶段判据夹具。"]
    return "\n".join(out) + "\n"


def case_three_oh_manifest() -> tuple[bool, str]:
    """11 模型 3.0 旧三列表式经显式 --model-version 3.0 解析，必读行段齐。"""
    tmp = Path(tempfile.mkdtemp(prefix="m30-man-"))
    try:
        fx = tmp / "旧版指南.md"
        fx.write_text(_legacy_v3_guide_text(), encoding="utf-8")
        out = tmp / "清单.json"
        cmd = [sys.executable, str(PARSE13), "解析", "--guide", str(fx),
               "--profile", "doc-authoring", "--model-version", "3.0"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
        r2 = subprocess.run(cmd + ["--confirm", "--confirmer", "用户", "--out", str(out)],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=60)
        data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        steps = data.get("steps") or []
        ok = (r.returncode == 0 and "步数 7" in (r.stdout or "")
              and r2.returncode == 0 and data.get("model_version") == "3.0"
              and data.get("count") == 7 and len(steps) == 7
              and str((steps[0].get("substeps") or [{}])[0].get("id", "")).startswith("1A"))
        line_cache: dict[str, list[str]] = {}
        for s in steps:
            reqs = s.get("required_reading") or []
            if not reqs:
                ok = False
            for rq in reqs:
                p = Path(str(rq.get("path") or ""))
                if not p.is_absolute():
                    p = REPO / p
                if not p.is_file():
                    ok = False
                    continue
                if str(p) not in line_cache:
                    line_cache[str(p)] = p.read_text(encoding="utf-8").splitlines()
                if not (1 <= int(rq.get("start", 0)) <= int(rq.get("end", 0)) <= len(line_cache[str(p)])):
                    ok = False
        return ok, f"rc={r.returncode}/{r2.returncode} mv={data.get('model_version')}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_subagent_gate_v3() -> tuple[bool, str]:
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        st = set_snapshot(root, 1)
        good = (f"模式: 单件\n类别: 过程符合性审查\n轮次: R1\n路次: P1\n"
                f"任务根: {root}\n目标: {sd}\n被审件指纹: {st.get('snapshot_fp', '')}\n"
                f"回执: {sd}/审查回执/P1-R1.md\n"
                f"任务: 工作项 b-1\n独立: 是\n")
        p_good = {"cwd": str(root), "session_id": "test", "tool_name": "Agent",
                  "tool_input": {"prompt": good}}
        r1 = hook(HOOK04, p_good, root)
        bad = good.replace("轮次: R1", "轮次: R2")
        r2 = hook(HOOK04, dict(p_good, tool_input={"prompt": bad}), root)
        bad_route = good.replace("路次: P1", "路次: Q1")
        r3 = hook(HOOK04, dict(p_good, tool_input={"prompt": bad_route}), root)
        ok = (r1.returncode == 0 and r2.returncode == 2 and r3.returncode == 2)
        return ok, f"rc={r1.returncode}/{r2.returncode}/{r3.returncode} " \
                   f"err3={(r3.stdout or '')[:120]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_s3_legacy_gate() -> tuple[bool, str]:
    """模型 2.0 清单新开批次无 --legacy20 被拒；显式 legacy 开关放行。"""
    tmp = Path(tempfile.mkdtemp(prefix="s3-gate-")).resolve()
    try:
        root = tmp / "root"
        root.mkdir()
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n| 栏目 | 填写内容 |\n|---|---|\n"
            "| 质量等级 | 良好 |\n| 预算与范围 | 可用时间：1 天；可验证步数：3；质量上限：良好 |\n\n"
            "| 位置 | 类型 | 停点判定 | 触发条件 | 确认角色 | 展示内容 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| 7.4 | 最终验收 | 停 | | 确认人 | | | 验收 | | |\n",
            encoding="utf-8")
        guide = legacy_fx.write_guide(tmp / "旧版指南.md")
        m = legacy_fx.build_manifest(guide)
        mp = tmp / "manifest.json"
        mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        cmd = [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"), "开工",
               "--guide", str(guide), "--profile", "doc-authoring", "--batch", "p",
               "--task-root", str(root), "--output", "x.md", "--manifest", str(mp)]
        r1 = run(cmd)
        ok1 = r1.returncode == 2 and "已冻结" in ((r1.stdout or "") + (r1.stderr or ""))
        r2 = run(cmd + ["--legacy20"])
        ok2 = r2.returncode == 0
        return ok1 and ok2, f"noflag={r1.returncode} flag={r2.returncode}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_s3_parse13_default() -> tuple[bool, str]:
    """14 缺省按 4.0 解析；显式 3.0 只解旧表式且拒现行表；旧 2.0 表须显式 2.0。"""
    tmp = Path(tempfile.mkdtemp(prefix="s3-p13-")).resolve()
    try:
        out = tmp / "manifest.json"
        r1 = run([str(PARSE13), "解析", "--guide", str(GUIDE),
                  "--profile", "doc-authoring", "--out", str(out),
                  "--confirm", "--confirmer", "测试"])
        ok1 = r1.returncode == 0 and out.is_file()
        m = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        ok1 = ok1 and m.get("model_version") == "4.0" and m.get("count") == 7
        out3 = tmp / "m3.json"
        r3 = run([str(PARSE13), "解析", "--guide", str(GUIDE),
                  "--profile", "doc-authoring", "--model-version", "3.0", "--out", str(out3)])
        ok3 = r3.returncode != 0 and not out3.exists()
        fx = tmp / "old-v3.md"
        fx.write_text(_legacy_v3_guide_text(), encoding="utf-8")
        out4 = tmp / "m3ok.json"
        r4 = run([str(PARSE13), "解析", "--guide", str(fx),
                  "--profile", "doc-authoring", "--model-version", "3.0",
                  "--out", str(out4), "--confirm", "--confirmer", "测试"])
        m4 = json.loads(out4.read_text(encoding="utf-8")) if out4.is_file() else {}
        ok4 = r4.returncode == 0 and m4.get("model_version") == "3.0" and m4.get("count") == 7
        old_guide = tmp / "old-guide.md"
        old_guide.write_text(
            "# 旧式指南\n\n"
            "| 步号 | 步骤名称 | 动作 | 输入 | 产出 | 判据 | 证据落点 | 角色 | 停点与授权 | 禁读项 |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| 1 | 目的确立 | 写目的 | 路由表 | 题旨与依据 | 本手册 1.1 | 工作现场 | 主笔 | 无 | 别步产出 |\n",
            encoding="utf-8")
        out2 = tmp / "m2.json"
        r2 = run([str(PARSE13), "解析", "--guide", str(old_guide),
                  "--profile", "doc-authoring", "--out", str(out2)])
        r5 = run([str(PARSE13), "解析", "--guide", str(old_guide),
                  "--profile", "doc-authoring", "--model-version", "2.0", "--out", str(out2)])
        ok2 = r2.returncode != 0 and r5.returncode == 0
        return (ok1 and ok3 and ok4 and ok2,
                f"v4={r1.returncode} v3now={r3.returncode} v3old={r4.returncode} old2={r2.returncode}/{r5.returncode}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_s3_hash_sets() -> tuple[bool, str]:
    """哈希按版本分集：三集各自独占清单互不影响，legacy20 与旧 49 步归属不入 4.0 集。"""
    import 脚本底座  # noqa: E402
    f3 = {p.relative_to(TOOL).as_posix() for p in 脚本底座.execution_hash_files("3.0")}
    f2 = {p.relative_to(TOOL).as_posix() for p in 脚本底座.execution_hash_files("2.0")}
    f4 = {p.relative_to(TOOL).as_posix() for p in 脚本底座.execution_hash_files("4.0")}
    src4 = tool_rel("steplist.general")
    src3 = tool_rel("steplist.legacy_source")
    old_profiles = tuple(tool_rel("params.root") + "/" + x for x in ("01-通用指南", "02-报告手册", "05-规格数据"))
    ok = ("10-运行程序/02-脚本底座/模型30.py" in f3 and "10-运行程序/02-脚本底座/模型30.py" in f2
          and "10-运行程序/02-脚本底座/模型30.py" in f4
          and "10-运行程序/02-脚本底座/规则集视图.py" in f3 and "10-运行程序/02-脚本底座/规则集视图.py" in f2
          and "10-运行程序/02-脚本底座/规则集视图.py" in f4
          and "10-运行程序/02-脚本底座/legacy20.py" in f2 and "10-运行程序/02-脚本底座/legacy20.py" not in f3
          and "10-运行程序/02-脚本底座/legacy20.py" not in f4
          and src3 in f3 and src3 not in f2 and src3 not in f4
          and src4 in f4 and src4 not in f3 and src4 not in f2
          and "20-判据资料/02-步骤清单/00-作业指南/01-来源清单.json" not in f3 | f2 | f4
          and tool_rel("rules.legacy_registry") not in f3
          and tool_rel("rules.legacy_registry") in f2
          and tool_rel("rules.legacy_registry") not in f4
          and not any(x.startswith(old_profiles) for x in f3 | f2 | f4)
          and not any((TOOL / x).exists() for x in old_profiles + (
              "20-判据资料/02-步骤清单/00-作业指南/01-来源清单.json",))
          and "20-判据资料/02-步骤清单/10-报告手册/03-执行清单.json" not in f2
          and "20-判据资料/02-步骤清单/10-报告手册/03-执行清单.json" not in f3
          and not any(x.startswith(tool_rel("binding.dir")) for x in f3 | f2 | f4)
          and tool_rel("steplist.trace") in f3
          and tool_rel("steplist.trace") not in f2)
    return ok, f"3.0={len(f3)} 2.0={len(f2)} 4.0={len(f4)}"


def case_s3_hash_isolation() -> tuple[bool, str]:
    """改 3.0 独占件只改 3.0 集哈希，改 2.0 独占件只改 2.0 集哈希。"""
    import hashlib
    import 脚本底座  # noqa: E402
    f3 = 脚本底座.execution_hash_files("3.0")
    f2 = 脚本底座.execution_hash_files("2.0")
    r3 = {p.relative_to(TOOL).as_posix() for p in f3}
    r2 = {p.relative_to(TOOL).as_posix() for p in f2}
    only3 = sorted(r3 - r2)
    only2 = sorted(r2 - r3)
    if not only3 or not only2:
        return False, f"独占件缺：3.0={only3[:2]} 2.0={only2[:2]}"

    def calc(files, mutate):
        h = hashlib.sha256()
        for p in files:
            rel = p.relative_to(TOOL).as_posix()
            data = p.read_bytes().replace(b"\r\n", b"\n")
            if rel == mutate:
                data += b"\n#mutate\n"
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            h.update(data)
            h.update(b"\0")
        return h.hexdigest()[:16]

    m3, m2 = only3[0], only2[0]
    h30, h20 = calc(f3, ""), calc(f2, "")
    ok_a = calc(f3, m3) != h30 and calc(f2, m3) == h20
    ok_b = calc(f2, m2) != h20 and calc(f3, m2) == h30
    return ok_a and ok_b, f"only3={m3} only2={m2} a={ok_a} b={ok_b}"


def case_s3_default_start() -> tuple[bool, str]:
    """manifest_path_for 对 00 号默认解析到 4.0 清单；其他行不带 --manifest 可开工。"""
    import 脚本底座  # noqa: E402
    mp = 脚本底座.manifest_path_for(GUIDE)
    if mp.name != path_of("steplist.general").name:
        return False, f"默认清单={mp.name}"
    root_tmp = Path(tempfile.mkdtemp(prefix="s3-start-")).resolve()
    try:
        root = root_tmp / "root"
        root.mkdir()
        fp = hashlib.sha256(GUIDE.read_bytes()).hexdigest()[:8]
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n## 表A-1 入口页\n\n"
            "| 栏目 | 填写内容 |\n|---|---|\n"
            "| 所写文档 | 测试文档 |\n"
            "| 七样参数 | 见下表 七样参数 |\n"
            "| 阶段产出表 | 见下表 阶段产出表 |\n"
            "| 依据登记 | 见下表 依据登记 |\n"
            "| 等级登记 | 见下表 等级登记 |\n"
            "| 风险登记 | 见下表 风险登记 |\n"
            "| 停点清单 | 见下表 停点清单 |\n"
            "| 预算与范围 | 可用时间：1 小时；可验证步数：7；质量上限：良好 |\n"
            "| 步骤清单冻结回执 | 见下表 步骤清单冻结回执 |\n\n"
            "## 七样参数\n\n"
            "| 参数名称 | 填写内容 |\n|---|---|\n"
            "| 所写文档 | 测试文档 |\n| 上位依据 | 00 号作业指南 |\n"
            "| 原料 | 无 |\n| 结构模板 | 研究报告模板 |\n"
            "| 角色 | 主笔、确认人 |\n| 特有判据 | 无 |\n| 裁剪 | 无 |\n\n"
            "## 阶段产出表\n\n"
            "| 阶段 | 交付内容 | 存放位置 | 判定依据 | 证据材料 |\n|---|---|---|---|---|\n"
            "| 1 目的确立 | 题旨与依据 | 工作件 | 6.1 | 展示件 |\n\n"
            "## 依据登记\n\n"
            "| 文件名 | 版本 | 指纹 | 登记时间 |\n|---|---|---|---|\n"
            f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | 现行 | {fp} | 2026-12-21 |\n\n"
            "## 等级登记\n\n| 项目 | 内容 |\n|---|---|\n"
            "| 质量等级 | 良好 |\n| 依据 | 测试登记 |\n| 确认人 | 测试人 |\n\n"
            "## 风险登记\n\n| 项目 | 内容 |\n|---|---|\n"
            "| 风险级 | 中 |\n| 依据 | 测试登记 |\n| 确认人 | 测试人 |\n\n"
            "## 停点清单\n\n"
            "| 位置 | 类型 | 停点判定 | 触发条件 | 确认角色 | 展示内容 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| 第 1 步 | 中间停点 | 停 | | 确认人 | | | 关口 | | |\n"
            "| 第 7 步 | 最终验收 | 停 | | 确认人 | | | 验收 | | |\n\n"
            "## 步骤清单冻结回执\n\n| 项目 | 内容 |\n|---|---|\n"
            "| 清单指纹 | 见清单 |\n| 确认人 | 测试人 |\n| 确认日期 | 2026-12-21 |\n",
            encoding="utf-8")
        cmd = [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"), "开工",
               "--guide", str(GUIDE), "--route-row", "其他",
               "--profile", "doc-authoring", "--batch", "s3b",
               "--task-root", str(root), "--output", str(root_tmp / "out.md"),
               "--input", "00-文档编制工具/02-系统需求/00-文档编制作业指南.md:1-10"]
        r = run(cmd)
        ok = r.returncode == 0 and (root / "批次状态.json").is_file()
        return ok, f"rc={r.returncode} out={(r.stdout or r.stderr or '').strip()[:160]}"
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)


def case_subagent_review_write_limited() -> tuple[bool, str]:
    """待审查阶段子代理只许写本路回执，不得改被审件或其他路回执。"""
    root = make_root("待审查", round_no=1)
    try:
        sd = root / "1"
        ready_step(root, with_plan=True, round_plan=1)
        set_snapshot(root, 1)
        out = sd / "内涵一页.md"
        p_out = {"cwd": str(root), "session_id": "test", "agent_id": "a-1",
                 "tool_name": "Write", "tool_input": {"file_path": str(out)}}
        r1 = hook(HOOK01, p_out, root)
        ok1 = r1.returncode == 2
        own = sd / "审查回执" / "P1-R1.md"
        p_own = {"cwd": str(root), "session_id": "test", "agent_id": "a-1",
                 "tool_name": "Write", "tool_input": {"file_path": str(own)}}
        r2 = hook(HOOK01, p_own, root)
        ok2 = r2.returncode == 0
        other = sd / "审查回执" / "XX-R1.md"
        p_other = {"cwd": str(root), "session_id": "test", "agent_id": "a-1",
                   "tool_name": "Write", "tool_input": {"file_path": str(other)}}
        r3 = hook(HOOK01, p_other, root)
        ok3 = r3.returncode == 2
        tmp_out = root / "临时" / "校验输出.txt"
        p_tmp = {"cwd": str(root), "session_id": "test", "agent_id": "a-1",
                 "tool_name": "Write", "tool_input": {"file_path": str(tmp_out)}}
        r4 = hook(HOOK01, p_tmp, root)
        ok4 = r4.returncode == 0
        return ok1 and ok2 and ok3 and ok4, f"rc={r1.returncode}/{r2.returncode}/{r3.returncode}/{r4.returncode}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_grade_open_gate() -> tuple[bool, str]:
    """开工等级取一般、合格、良好、优秀、优加五级，五级都开批次；草稿与 AI 审过稿不作开工等级。"""
    tmp = Path(tempfile.mkdtemp(prefix="s3-grade-")).resolve()
    try:
        guide = legacy_fx.write_guide(tmp / "旧版指南.md")
        m = legacy_fx.build_manifest(guide)
        results = {}
        for grade in ("一般", "合格", "草稿", "AI 审过稿", "良好"):
            root = tmp / grade.replace(" ", "_")
            root.mkdir()
            (root / "入口文件.md").write_text(
                "# 入口文件\n\n| 栏目 | 填写内容 |\n|---|---|\n"
                f"| 质量等级 | {grade} |\n"
                "| 预算与范围 | 可用时间：1 天；可验证步数：3；质量上限：良好 |\n\n"
                "| 位置 | 类型 | 停点判定 | 触发条件 | 确认角色 | 展示内容 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n"
                "| 7.4 | 最终验收 | 停 | | 确认人 | | | 验收 | | |\n",
                encoding="utf-8")
            mp = tmp / f"manifest-{grade.replace(' ', '_')}.json"
            mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
            cmd = [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"), "开工",
                   "--guide", str(guide), "--profile", "doc-authoring", "--batch", "g",
                   "--task-root", str(root), "--output", "x.md", "--manifest", str(mp),
                   "--legacy20"]
            r = run(cmd)
            results[grade] = (r.returncode, (r.stdout or "") + (r.stderr or ""))
        ok = all(results[g][0] == 0 for g in ("一般", "合格", "良好"))
        ok = ok and all(results[g][0] == 1 and "不作开工等级" in results[g][1]
                        for g in ("草稿", "AI 审过稿"))
        return ok, str({g: results[g][0] for g in results})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)



# ---------------------------------------------------------------- 规则集执行单重构新增用例

VIEW_RULE = "03"
STEP_VIEW_SPEC = {
    "1": ["02-M1A", "02-M1B", "02-M1C"], "2": [], "3": ["01-M3"],
    "4": ["01-M4A", "01-M4B"], "5": [],
    "6": ["01-M6A", "01-M6B", "01-M6C", "01-M6D"], "7": [],
}


def _view_plan_text(drop_view_from: str = "", drop_route: str = "",
                    wrong_checks: bool = False, bad_view: str = "",
                    bad_action: bool = False) -> str:
    r = V.parse_rule_set("03")
    routes = []
    for vid in ("03-P1", "03-P2", "03-P3", "03-P4"):
        route = vid.replace("03-", "")
        if route == drop_route:
            continue
        v = r["views"][vid]
        aids = v["action_ids"][:3]
        if bad_action:
            aids = [aids[0], "03-99", aids[2]]
        crit = f"{bad_view or vid}；{'、'.join(aids)}；00 号 7.2"
        if vid == drop_view_from:
            crit = f"{'、'.join(aids)}；00 号 7.2"
        checks = len(v["action_ids"]) + (1 if wrong_checks else 0)
        routes.append(f"| {route} | 过程符合性审查 | R1 | 内涵一页.md:1-40 | {crit} | {checks} | "
                      f"审查回执/{route}-R1.md |")
    for rid in ("Q1", "Q2"):
        routes.append(f"| {rid} | 文档质量审查 | R1 | 内涵一页.md:1-40 | 本路判据 | 3 | "
                      f"审查回执/{rid}-R1.md |")
    return ("# 审查拆分方案（步 1，第 1 轮）\n\n"
            "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n|---|---|---|---|---|---|---|\n"
            + "\n".join(routes) + "\n\n覆盖清单：\n\n"
            "| 产出件或章节 | 覆盖路次 |\n|---|---|\n| 内涵一页 | P1、P2、P3、P4、Q1、Q2 |\n")


def _write_view_plan(root: Path, **kw) -> Path:
    p = root / "1" / "审查拆分方案.md"
    p.write_text(_view_plan_text(**kw), encoding="utf-8")
    return p


def _view_mode_ready() -> Path:
    root = make_root("待审查", round_no=1)
    sd = root / "1"
    ready_step(root, phase="待审查", with_plan=False)
    _write_view_plan(root)
    st = read_state(root)
    st["rule_views"] = True
    (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    st = set_snapshot(root, 1)
    st["rule_views"] = True
    (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    return root


def _view_receipt_text(cls: str, route: str, round_no: int, root: Path,
                       view: str | None = None, blank_check_ev: bool = False,
                       blank_check_result: bool = False, bad_check_id: bool = False) -> str:
    fp = "12345678"
    sp = root / "批次状态.json"
    if sp.is_file():
        try:
            fp = str(json.loads(sp.read_text(encoding="utf-8")).get("snapshot_fp") or fp)
        except Exception:
            pass
    finding = "| F1 | 建议 | 内涵一页 行 3 | 可更具体 | 酌改 |\n"
    if view:
        r = V.parse_rule_set("03")
        acts = r["views"][view]["action_ids"][:3]
        rows = []
        for i, a in enumerate(acts):
            cid = "99-99" if (bad_check_id and i == 0) else a
            ev = " " if (blank_check_ev and i == 0) else f"行 {i + 1}"
            res = " " if (blank_check_result and i == 0) else "通过"
            rows.append(f"| {cid} | 检查项 {i + 1} | 判据 {i + 1} | {ev} | {res} |")
        rows_s = "\n".join(rows)
    else:
        rows_s = "\n".join(f"| {route}-0{i} | 检查项{i} | 判据{i} | 行 {i} | 通过 |" for i in (1, 2, 3))
    return (f"# 回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            f"| 类别 | {cls} |\n| 轮次 | R{round_no} |\n| 路次 | {route} |\n"
            "| 被审范围与输入行段 | 内涵一页.md 1-40 |\n"
            f"| 被审件指纹 | {fp} |\n| agent_id |  |\n"
            f"| 审查会话号与父会话号 | S-{route}-R{round_no} / S-MAIN |\n"
            f"| 结论 | 合格 |\n| 毒样报出情况 | 三处全报 |\n| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
            "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
            f"{rows_s}\n\n发现清单：\n\n"
            "| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n|---|---|---|---|---|\n"
            f"{finding}")


def _exec_receipt_text(view: str, blank_ev: bool = False, tamper_text: bool = False,
                       structure_only: bool = False) -> str:
    txt = V.make_execution_receipt_text(str(view)[:2], view)
    out = []
    for line in txt.splitlines():
        if line.startswith("| ") and line.split("|")[1].strip().isdigit():
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if tamper_text:
                c[1] = str(c[1]) + "改"
            c[2] = "适用"
            c[3] = " " if blank_ev else "受审文件 行 1"
            c[5] = "无"
            line = "| " + " | ".join(c) + " |"
        out.append(line)
    return "\n".join(out) + "\n"


def _finish_view(root: Path, route: str, cls: str, view: str | None, round_no: int,
                 agent_id: str, **kw) -> int:
    sd = root / "1"
    rec_dir = sd / "审查回执"
    rec_dir.mkdir(parents=True, exist_ok=True)
    receipt = rec_dir / f"{route}-R{round_no}.md"
    receipt.write_text(_view_receipt_text(cls, route, round_no, root, view=view,
                                          blank_check_ev=kw.get("blank_check_ev", False),
                                          blank_check_result=kw.get("blank_check_result", False),
                                          bad_check_id=kw.get("bad_check_id", False)), encoding="utf-8")
    if view:
        ep = rec_dir / f"{route}-R{round_no}-执行单回执.md"
        ep.write_text(_exec_receipt_text(view, blank_ev=kw.get("blank_exec_ev", False),
                                         tamper_text=kw.get("tamper_exec_text", False)), encoding="utf-8")
    prompt = (f"模式: 单件\n类别: {cls}\n轮次: R{round_no}\n路次: {route}\n"
              f"任务根: {root}\n目标: {sd}\n回执: {receipt}\n"
              f"任务: 工作项 b-1\n独立: 是\n")
    payload = {"cwd": str(root), "session_id": "test", "agent_id": agent_id,
               "agent_transcript_path": "", "last_assistant_message": prompt}
    r = hook(HOOK05, payload, root)
    return r.returncode


def _fill_review_all(root: Path) -> None:
    for i, vid in enumerate(("03-P1", "03-P2", "03-P3", "03-P4")):
        route = vid.replace("03-", "")
        _finish_view(root, route, "过程符合性审查", vid, 1, f"a-{i+1}")
    for i, rid in enumerate(("Q1", "Q2")):
        _finish_view(root, rid, "文档质量审查", None, 1, f"a-q{i+1}")


def case_view_reading_rules() -> tuple[bool, str]:
    """五级都读同一组审查规则；来源清单必读含 00 号 7.1、7.2、7.3、7.7 与 03 号 §3 至 §6、§11、§12。"""
    import 脚本底座 as B
    reg = B.load_rule_registry()
    rr = reg.get("review_rules") or {}
    want = [{"file": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
             "clauses": "7.1、7.2、7.3、7.7"},
            {"file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md",
             "clauses": "§3、§4"},
            {"file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/04-规则集-内容与边界.md",
             "clauses": "§5、§6"},
            {"file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md",
             "clauses": "§11、§12"}]
    oks = []
    for lvl in ("一般", "合格", "良好", "优秀", "优加"):
        got = (rr.get(lvl) or {}).get("clauses") or []
        oks.append(got == want)
    tmp = Path(tempfile.mkdtemp(prefix="view-read-"))
    try:
        out = tmp / "m.json"
        r = run([str(PARSE13), "解析", "--guide", str(GUIDE), "--profile", "doc-authoring",
                 "--model-version", "4.0", "--confirm", "--confirmer", "测试", "--out", str(out)])
        data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        steps = data.get("steps") or []
        hits = 0
        for s in steps:
            rs = s.get("required_reading") or []
            paths = [(str(x.get("path")), str(x.get("purpose") or "")) for x in rs]
            has03 = all(any(("过程与依据.md" in p and f"§{k}" in z) or ("内容与边界.md" in p and f"§{k}" in z) or ("检测与组织.md" in p and f"§{k}" in z) for p, z in paths) for k in ("3", "4", "5", "6", "11", "12"))
            has00 = all(any(f"50-判据摘录/00-文档编制作业指南/7.{k}.md" in p and f"§7.{k}" in z
                            for p, z in paths) for k in ("1", "2", "3"))
            has00 = has00 and any("50-判据摘录/00-文档编制作业指南/7.7.md" in p
                                  and ("§7.7" in z or "按等级三类审查" in z) for p, z in paths)
            has00 = has00 and all("00-指南手册" not in p and "02-系统需求" not in p for p, _ in paths)
            if has03 and has00:
                hits += 1
        return (r.returncode == 0 and all(oks) and len(steps) == 7 and hits == 7,
                f"levels={oks} steps={len(steps)} hits={hits}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_view_card_blocks() -> tuple[bool, str]:
    """主笔贴块：七步卡的视图集合正确、原文与指纹一致、无无关视图；工具动作不进视图。"""
    import importlib.util as _iu
    bm_p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "02-批次管理引擎.py"
    spec = _iu.spec_from_file_location("bm30", str(bm_p))
    bm = _iu.module_from_spec(spec)
    spec.loader.exec_module(bm)
    mp = path_of("steplist.general")
    if not mp.is_file():
        return False, "缺来源清单"
    man = json.loads(mp.read_text(encoding="utf-8"))
    steps = {str(s["id"]): s for s in man.get("steps") or []}
    errs = []
    for grade in ("一般", "合格", "良好", "优秀", "优加"):
        for sid, want in STEP_VIEW_SPEC.items():
            views = V.step_views(sid)
            text = bm.card_text_v3(steps[sid], f"b-{sid}", "n1", "2026-12-18 09:00", grade,
                                   "b", sid, "主笔", "out.md", "", sid,
                                   profile={"review_rounds": {"良好": 1, "优秀": 2, "优加": 3}},
                                   views=views)
            got = [v["view_id"] for v in views]
            if got != want:
                errs.append(f"{grade}/{sid} 视图 {got} != {want}")
            if "本阶段执行单提示词（原文）" not in text:
                errs.append(f"{grade}/{sid} 缺区块")
            for vid in want:
                if not V.verify_block(vid[:2], vid, text)[0]:
                    errs.append(f"{grade}/{sid} 块 {vid} 原文不符")
            for other in ("02-M1A", "01-M3", "01-M4A", "01-M6A"):
                if other not in want and other in text:
                    errs.append(f"{grade}/{sid} 含无关视图 {other}")
    for rid in ("01", "02", "03"):
        r = V.parse_rule_set(rid)
        all_view_actions = [a for v in r["views"].values() for a in v["action_ids"]]
        for a in all_view_actions:
            if r["actions"].get(a, {}).get("role") == V.TOOL_ROLE:
                errs.append(f"{rid} 工具动作入视图 {a}")
    # 工具动作仍可查到原文
    r1 = V.parse_rule_set("01")
    if not r1["actions"].get("01-38", {}).get("text"):
        errs.append("01-38 原文查不到")
    return (not errs, "; ".join(errs[:4]))


def case_view_plan_and_closure() -> tuple[bool, str]:
    """拆分方案视图五项核、子代理闸正负样、D-5-3 与执行单回执双件闭合。"""
    root = _view_mode_ready()
    try:
        st = read_state(root)
        e_ok = 模型30.validate_review_plan(st)
        _write_view_plan(root, drop_view_from="03-P1")
        e1 = 模型30.validate_review_plan(read_state(root))
        _write_view_plan(root, wrong_checks=True)
        e2 = 模型30.validate_review_plan(read_state(root))
        _write_view_plan(root, bad_view="03-P9")
        e3 = 模型30.validate_review_plan(read_state(root))
        _write_view_plan(root, bad_action=True)
        e4 = 模型30.validate_review_plan(read_state(root))
        _write_view_plan(root, drop_route="P4")
        e5 = 模型30.validate_review_plan(read_state(root))
        _write_view_plan(root)
        st = read_state(root)
        prompt = 模型30.next_review_instruction(st)
        field = "执行单: 03-P1"
        if field not in prompt or "执行单回执" not in prompt:
            return False, "审查起手缺执行单两栏"
        # 构造实际 Agent prompt（去掉行首缩进）
        lines = prompt.splitlines()
        idx = lines.index("  prompt: |") + 1
        body = []
        for line in lines[idx:]:
            if line.startswith("---- 执行单提示词块"):
                break
            body.append(line[4:] if line.startswith("    ") else line)
        hdr = "\n".join(body).rstrip()
        block = V.render_prompt_block("03", "03-P1")
        good = hdr + "\n\n" + block
        p_good = {"cwd": str(root), "session_id": "test", "tool_name": "Agent",
                  "tool_input": {"prompt": good}}
        g1 = hook(HOOK04, p_good, root)
        g2 = hook(HOOK04, dict(p_good, tool_input={"prompt": good.replace("执行单: 03-P1", "执行单: 03-P2")}), root)
        g3 = hook(HOOK04, dict(p_good, tool_input={"prompt": good.replace("执行单: 03-P1", "")}), root)
        g4 = hook(HOOK04, dict(p_good, tool_input={"prompt": good.replace(block, block.replace(
            V.parse_rule_set("03")["actions"]["03-04"]["text"], "改"))}), root)
        _fill_review_all(root)
        s_ok = 模型30.review_closure(st)
        ep = root / "1" / "审查回执" / "P1-R1-执行单回执.md"
        bak = ep.read_text(encoding="utf-8")
        ep.unlink()
        s_miss = 模型30.review_closure(st)
        ep.write_text(_exec_receipt_text("03-P1", blank_ev=True), encoding="utf-8")
        s_ev = 模型30.review_closure(st)
        ep.write_text(_exec_receipt_text("03-P1", tamper_text=True), encoding="utf-8")
        s_tamper = 模型30.review_closure(st)
        ep.write_text(bak, encoding="utf-8")
        rp = root / "1" / "审查回执" / "P1-R1.md"
        rbak = rp.read_text(encoding="utf-8")
        pending_row = "| 待裁 | 用户抽查 | 用户抽查可翻转 | 行 1 | 待用户抽裁 |"
        rp.write_text(rbak.replace("\n\n发现清单：", "\n" + pending_row + "\n\n发现清单：", 1),
                      encoding="utf-8")
        s_pending = 模型30.review_closure(st)
        rp.write_text(_view_receipt_text("过程符合性审查", "P1", 1, root, view="03-P1",
                                         blank_check_ev=True), encoding="utf-8")
        s_chk = 模型30.review_closure(st)
        rp.write_text(_view_receipt_text("过程符合性审查", "P1", 1, root, view="03-P1",
                                         blank_check_result=True), encoding="utf-8")
        s_res = 模型30.review_closure(st)
        rp.write_text(rbak, encoding="utf-8")
        ok = (not e_ok and any("缺视图号" in x for x in e1)
              and any("不符" in x for x in e2)
              and any("不存在" in x for x in e3)
              and any("不存在" in x or "不在视图" in x for x in e4)
              and any("必查动作未覆盖" in x for x in e5)
              and g1.returncode == 0 and g2.returncode == 2 and g3.returncode == 2 and g4.returncode == 2
              and s_ok["closed"] and s_pending["closed"]
              and not s_miss["closed"] and not s_ev["closed"]
              and not s_tamper["closed"] and not s_chk["closed"] and not s_res["closed"])
        return ok, f"plan={bool(e_ok)}/{bool(e1)}/{bool(e2)}/{bool(e3)}/{bool(e4)}/{bool(e5)} gate={g1.returncode}/{g2.returncode}/{g3.returncode}/{g4.returncode} closure={s_ok['closed']}/{s_pending['closed']}/{s_miss['closed']}/{s_ev['closed']}/{s_tamper['closed']}/{s_chk['closed']}/{s_res['closed']}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_view_receipt_write_and_five_check() -> tuple[bool, str]:
    """主笔执行单回执可写可检、不进正式产出与快照；篡改卡面视图被五查拒。"""
    root = make_root("可产出")
    try:
        sd = root / "1"
        ready_step(root, phase="可产出")
        mp = path_of("steplist.general")
        man = json.loads(mp.read_text(encoding="utf-8"))
        step1 = next(s for s in man["steps"] if str(s.get("id")) == "1")
        import importlib.util as _iu
        bm_p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "02-批次管理引擎.py"
        spec = _iu.spec_from_file_location("bm30b", str(bm_p))
        bm = _iu.module_from_spec(spec); spec.loader.exec_module(bm)
        views = V.step_views("1")
        card_text = bm.card_text_v3(step1, "b-1", "n", "2026-12-18 09:00", "良好",
                                    "b", "1", "主笔", "out.md", "", "1",
                                    profile={"review_rounds": {"良好": 1, "优秀": 2, "优加": 3}},
                                    views=views)
        (sd / "路由卡.md").write_text(card_text, encoding="utf-8")
        st = read_state(root)
        st["rule_views"] = True
        st["step_views"] = views
        (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        good = sd / "执行单回执" / "02-M1A-回执.md"
        good.parent.mkdir(parents=True, exist_ok=True)
        p = {"cwd": str(root), "session_id": "test", "tool_name": "Write",
             "tool_input": {"file_path": str(good)}}
        w1 = hook(HOOK01, p, root)
        w2 = hook(HOOK01, dict(p, tool_input={"file_path": str(sd / "执行单回执" / "bad.md")}), root)
        before = 模型30.compute_snapshot_fp(st)
        good.write_text(_exec_receipt_text("02-M1A", blank_ev=True), encoding="utf-8")
        after = 模型30.compute_snapshot_fp(st)
        # 空回执被检
        bad_rc = bool(V.check_receipt("02", "02-M1A", good))
        # 填齐三视图
        for vid in ("02-M1A", "02-M1B", "02-M1C"):
            (sd / "执行单回执" / f"{vid}-回执.md").write_text(
                _exec_receipt_text(vid), encoding="utf-8")
        fc_p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "04-五查总跑引擎.py"
        fspec = _iu.spec_from_file_location("fc30", str(fc_p))
        fc = _iu.module_from_spec(fspec); fspec.loader.exec_module(fc)
        fs = fc._model30_check(sd, root, st)
        no_receipt_ok = not [x for x in fs if x["rule"] in ("missing_exec_receipt", "exec_receipt")]
        # 删一个回执应报必改
        (sd / "执行单回执" / "02-M1C-回执.md").unlink()
        fs2 = fc._model30_check(sd, root, st)
        missing_reported = bool([x for x in fs2 if x["rule"] == "missing_exec_receipt"])
        # 篡改卡面
        bad_card = card_text.replace(V.parse_rule_set("02")["actions"]["02-01"]["text"],
                                     V.parse_rule_set("02")["actions"]["02-01"]["text"] + "改", 1)
        (sd / "路由卡.md").write_text(bad_card, encoding="utf-8")
        fs3 = fc._model30_check(sd, root, st)
        tamper_reported = bool([x for x in fs3 if x["rule"] == "prompt_block_mismatch"])
        ok = (w1.returncode == 0 and w2.returncode == 2 and before == after
              and bad_rc and no_receipt_ok and missing_reported and tamper_reported
              and good not in 模型30.formal_outputs(sd))
        return ok, f"w={w1.returncode}/{w2.returncode} fp={before[:6]}/{after[:6]} rcpt_bad={bad_rc} miss={missing_reported} tamper={tamper_reported}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_manifest_audit_and_admission() -> tuple[bool, str]:
    """清单重出后审计与准入通过。"""
    r1 = run([str(PARSE13), "审计"])
    audit_ok = r1.returncode == 0 and "待办 0" in (r1.stdout or "")
    if not audit_ok:
        return False, f"审计 rc={r1.returncode} {(r1.stdout or r1.stderr)[-120:]}"
    src = path_of("steplist.general")
    chk = path_of("steplist.checklist")
    r2 = run([str(PARSE13), "准入", "--guide", str(GUIDE), "--manifest", str(src),
              "--checklist", str(chk), "--json"])
    return (r2.returncode == 0, f"准入 rc={r2.returncode} {(r2.stdout or r2.stderr)[-120:]}")




# ---------------------------------------------------------------- 质量等级重排回归

def _q_write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _q_exec_receipt(view: str) -> str:
    txt = V.make_execution_receipt_text(str(view)[:2], view)
    out = []
    for line in txt.splitlines():
        if line.startswith("| ") and line.split("|")[1].strip().isdigit():
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            c[2] = "适用"; c[3] = "受审文件 行 1"; c[5] = "无"
            line = "| " + " | ".join(c) + " |"
        out.append(line)
    return "\n".join(out) + "\n"


def _q_receipt(cls: str, route: str, rnd: int, fp: str, acts, must_fix=False,
               conclusion="合格", agent="a1") -> str:
    rows = "\n".join(f"| {a} | 检查项 | 判据 | 行 1 | 通过 |" for a in acts)
    finding = ("| F1 | 必改 | 内涵一页 行 3 | 缺一处 | 补一处 |" if must_fix
               else "| F1 | 建议 | 内涵一页 行 3 | 可更具体 | 酌改 |")
    return (f"# {cls}回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            f"| 类别 | {cls} |\n| 轮次 | R{rnd} |\n| 路次 | {route} |\n"
            f"| 被审范围与输入行段 | 内涵一页.md 1-40 |\n| 被审件指纹 | {fp} |\n"
            f"| agent_id | {agent} |\n| 审查会话号与父会话号 | S-{route}-R{rnd} / S-MAIN |\n"
            f"| 结论 | {conclusion} |\n| 毒样报出情况 | 未设 |\n| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
            "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
            f"{rows}\n\n发现清单：\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n|---|---|---|---|---|\n{finding}\n")


def _q_add_final_ledger(root: Path, agent="a1"):
    dp = root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    dp.parent.mkdir(parents=True, exist_ok=True)
    with dp.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"event": "done", "agent_id": agent, "route": "F1", "round": 1,
                            "review_class": "文档质量审查"}, ensure_ascii=False) + "\n")
    rp = root / "审查台账.jsonl"
    with rp.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"event": "review", "step": "过程末", "class": "文档质量审查",
                            "route": "F1", "round": 1, "agent_id": agent}, ensure_ascii=False) + "\n")


def case_quality_policy_matrix() -> tuple[bool, str]:
    """五级策略矩阵、每类一轮、停点与旧批隔离。"""
    import 段授权模型 as D
    want_cls = {"一般": [], "合格": [], "良好": ["规则复核"],
                "优秀": ["规则复核", "过程符合性审查", "文档质量审查"],
                "优加": ["规则复核", "过程符合性审查", "文档质量审查"]}
    errs = []
    for g, cls_list in want_cls.items():
        st = {"model_version": "3.0", "quality_policy_version": 模型30.POLICY_VERSION, "grade": g}
        if 模型30.stage_review_classes(st) != cls_list:
            errs.append(f"{g} 类别 {模型30.stage_review_classes(st)}")
        if 模型30.review_round_limit(st) != (1 if cls_list else 0):
            errs.append(f"{g} 轮次 {模型30.review_round_limit(st)}")
        gp = 模型30.quality_policy(g)
        if not gp or gp.get("final_review") is not True:
            errs.append(f"{g} 策略缺 final_review")
    m = {"model_version": "3.0", "steps": [{"id": str(i)} for i in range(1, 8)]}
    if D.grade_stop_set(m, "合格") != ["7"]:
        errs.append("合格停点")
    if D.grade_stop_set(m, "良好") != ["1", "7"]:
        errs.append("良好停点")
    if D.grade_stop_set(m, "优秀") != ["1", "3", "7"]:
        errs.append("优秀停点")
    if D.grade_stop_set(m, "优加") != [str(i) for i in range(1, 8)]:
        errs.append("优加停点")
    if D.grade_stop_set(m, "一般") != []:
        errs.append("一般停点")
    old = {"model_version": "3.0", "grade": "优加"}
    if 模型30.uses_quality_policy(old) or 模型30.stage_review_classes(old) != ["过程符合性审查", "文档质量审查"] or 模型30.review_round_limit(old) != 3:
        errs.append("旧批隔离不成立")
    return (not errs, "；".join(errs))


def _q_rule_root(grade="良好", step="2"):
    root = Path(tempfile.mkdtemp(prefix="q-rule-"))
    sd = root / step
    sd.mkdir(parents=True)
    _q_write(root / "out.md", "交付正文\n")
    manifest = {"model_version": "3.0", "steps": [
        {"id": str(i), "name": f"步{i}", "outputs": ["内涵一页"], "substeps": []} for i in range(1, 8)]}
    _q_write(root / "manifest.json", json.dumps(manifest, ensure_ascii=False))
    st = {"active": True, "model_version": "3.0", "quality_policy_version": 模型30.POLICY_VERSION,
          "grade": grade, "current_step": step, "step_dir": str(sd), "task_root": str(root),
          "manifest": str(root / "manifest.json"), "batch": "b", "work_item": "b-1",
          "rule_views": True, "review_round": 1, "snapshot_fp": "12345678",
          "allowed_outputs": [str(root / "out.md")], "final_review_phase": "未开始",
          "final_review_round": 0, "final_review_plan": {}, "phase": "待审查"}
    _q_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
    _q_write(root / "确认事件.jsonl", json.dumps({
        "event": "confirm", "kind": "single_route", "step": step,
        "artifact": "审查拆分方案.md", "confirmer": "张三", "answer": "同意单路复核",
        "nonce": "sr000001"}, ensure_ascii=False) + "\n")
    return root, st, sd


def case_rule_review_plan_and_closure() -> tuple[bool, str]:
    """规则核对视图分路不变量（并集等于原全表、两两不相交）、三路方案校验、闭合与 T 步视图。"""
    expected = {
        "01": ([f"01-{i:02d}" for i in range(2, 36)] + ["01-40", "01-41", "01-42", "01-43"]),
        "02": ([f"02-{i:02d}" for i in list(range(2, 6)) + list(range(7, 30))] + ["02-31", "02-32", "02-34"]),
        "03": ["03-04", "03-17", "03-19", "03-20", "03-21", "03-23", "03-24", "03-26",
               "03-28", "03-31", "03-33", "03-37"],
    }
    inv_errs = []
    for rid, acts in expected.items():
        rset = V.parse_rule_set(rid)
        checks = [v for v in rset["views"].values() if v["role"] == "规则核对者"]
        union: set[str] = set()
        for v in checks:
            s = set(v["action_ids"])
            if union & s:
                inv_errs.append(f"{rid} 视图相交 {v['view_id']}")
            union |= s
        if union != set(acts):
            inv_errs.append(f"{rid} 并集差 {len(union ^ set(acts))} 条")
    root, st, sd = _q_rule_root()
    try:
        r = V.parse_rule_set("03")
        va, vb, vc = (r["views"][x] for x in ("03-R1a", "03-R1b", "03-R1c"))
        rows = (
            f"| C9 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1a；03-04、03-17、03-19 | {len(va['action_ids'])} | 审查回执/C9-R1-审核回执.md |\n"
            f"| C10 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1b；03-23、03-24、03-26 | {len(vb['action_ids'])} | 审查回执/C10-R1-审核回执.md |\n"
            f"| C11 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1c；03-28、03-31、03-37 | {len(vc['action_ids'])} | 审查回执/C11-R1-审核回执.md |\n"
        )
        plan = ("# 审查拆分方案（步 2，第 1 轮）\n\n"
                "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n"
                "|---|---|---|---|---|---|---|\n" + rows + "\n"
                "覆盖清单：\n\n| 产出件或章节 | 覆盖路次 |\n|---|---|\n| 内涵一页 | C9、C10、C11 |\n")
        _q_write(sd / "审查拆分方案.md", plan)
        e_ok = 模型30.validate_review_plan(st, require_coverage=True)
        e_yx = 模型30.validate_review_plan({**st, "grade": "优秀"}, require_coverage=True)
        _q_write(sd / "审查拆分方案.md", plan.replace("03-R1a", "01-R1a"))
        e_bad = 模型30.validate_review_plan(st, require_coverage=True)
        _q_write(sd / "审查拆分方案.md", plan)
        rec = sd / "审查回执"; rec.mkdir(parents=True, exist_ok=True)
        led, revs = [], []
        for route, view, acts, aid in (
                ("C9", "03-R1a", ["03-04", "03-17", "03-19"], "a1"),
                ("C10", "03-R1b", ["03-23", "03-24", "03-26"], "a2"),
                ("C11", "03-R1c", ["03-28", "03-31", "03-37"], "a3")):
            _q_write(rec / f"{route}-R1-执行单回执.md", _q_exec_receipt(view))
            _q_write(rec / f"{route}-R1-审核回执.md",
                     _q_receipt("规则复核", route, 1, "12345678", acts, agent=aid))
            led.append({"event": "done", "agent_id": aid, "route": route, "round": 1,
                        "review_class": "规则复核",
                        "receipt": str(rec / f"{route}-R1-审核回执.md")})
            revs.append({"event": "review", "step": "2", "class": "规则复核",
                         "route": route, "round": 1, "agent_id": aid})
        _q_write(root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl",
                 "\n".join(json.dumps(x, ensure_ascii=False) for x in led) + "\n")
        _q_write(root / "审查台账.jsonl",
                 "\n".join(json.dumps(x, ensure_ascii=False) for x in revs) + "\n")
        s_ok = 模型30.review_closure(st)
        (rec / "C11-R1-执行单回执.md").unlink()
        s_miss = 模型30.review_closure(st)
        tmanifest = {"model_version": "3.0", "stage_blocks": {"4": ["4", "T-01"]},
                     "steps": [{"id": "T-01", "stage": "正文编写", "outputs": ["内涵一页"]}]}
        _q_write(root / "manifest.json", json.dumps(tmanifest, ensure_ascii=False))
        tst = {**st, "current_step": "T-01", "step_dir": str(sd)}
        tviews = 模型30.rule_review_views_for_step("T-01", state=tst)
        expect_views = ["01-R1a", "01-R1b", "01-R1c", "01-R1d", "01-R1e",
                        "03-R1a", "03-R1b", "03-R1c"]
        ok = (not inv_errs and not e_ok and bool(e_yx) and e_bad and s_ok["closed"]
              and not s_miss["closed"] and tviews == expect_views)
        return ok, f"inv={inv_errs[:2]} plan={bool(e_ok)}/{bool(e_yx)}/{bool(e_bad)} e_ok={e_ok[:3]} closure={s_ok['closed']}/{s_miss['closed']} tviews={tviews}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_final_review_closure_rules() -> tuple[bool, str]:
    """过程末审核闭合：指纹、必改处置、缺交付与双必改覆盖。"""
    root, st, sd = _q_rule_root(grade="合格")
    try:
        st["final_review_phase"] = "过程末待审查"
        _q_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
        rp = 模型30.final_review_receipt_path(st)
        fp = 模型30.deliverable_fp(st)
        _q_write(rp, _q_receipt("文档质量审查", "F1", 1, fp, ["01-02"]))
        _q_add_final_ledger(root)
        c_ok = 模型30.final_review_closure(st)["closed"]
        _q_write(rp, _q_receipt("文档质量审查", "F1", 1, "deadbeef", ["01-02"]))
        c_fp = 模型30.final_review_closure(st)["closed"]
        _q_write(rp, _q_receipt("文档质量审查", "F1", 1, fp, ["01-02"], must_fix=True))
        c_nodp = 模型30.final_review_closure(st)["closed"]
        dp = 模型30.final_review_disposition_path(st)
        _q_write(dp, "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
                     f"| F1-F1 | F1 | 缺一处 | 补齐并复算 | 行3 |\n指纹 {fp} -> {fp}\n")
        c_same = 模型30.final_review_closure(st)["closed"]
        _q_write(root / "out.md", "交付正文修改后\n")
        fp2 = 模型30.deliverable_fp(st)
        _q_write(dp, "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
                     f"| F1-F1 | F1 | 缺一处 | 补齐并复算 | 行3 |\n指纹 {fp} -> {fp2}\n")
        c_fix = 模型30.final_review_closure(st)["closed"]
        two = _q_receipt("文档质量审查", "F1", 1, fp, ["01-02"], must_fix=True).replace(
            "| F1 | 必改 | 内涵一页 行 3 | 缺一处 | 补一处 |",
            "| F1 | 必改 | 内涵一页 行 3 | 缺一处 | 补一处 |\n| F2 | 必改 | 内涵一页 行 4 | 缺两处 | 补两处 |")
        _q_write(rp, two)
        _q_write(dp, "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
                     f"| F1-F2 | F1 | 缺两处 | 补齐并复算 | 行4 |\n指纹 {fp} -> {fp2}\n")
        c_two = 模型30.final_review_closure(st)["closed"]
        (root / "out.md").unlink()
        c_nodel = 模型30.final_review_closure(st)["closed"]
        ok = c_ok and not c_fp and not c_nodp and not c_same and c_fix and not c_two and not c_nodel
        return ok, f"ok={c_ok} fp={c_fp} nodp={c_nodp} same={c_same} fix={c_fix} two={c_two} nodel={c_nodel}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_final_review_hooks_and_gate() -> tuple[bool, str]:
    """过程末审核写入边界、首动作锁与子代理闸。"""
    root, st, sd = _q_rule_root(grade="良好", step="7")
    try:
        st.update({"phase": "已通过", "final_review_phase": "过程末待审查", "final_review_round": 1})
        _q_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
        rp = 模型30.final_review_receipt_path(st)
        def h(script, payload):
            return hook(script, {"cwd": str(root), "session_id": "t", **payload}, root)
        ok_sub = h(HOOK01, {"tool_name": "Write", "agent_id": "a1", "tool_input": {"file_path": str(rp)}})
        bad_doc = h(HOOK01, {"tool_name": "Write", "agent_id": "a1", "tool_input": {"file_path": str(root / "out.md")}})
        ok_manage = h(HOOK01, {"tool_name": "Write", "agent_id": "a1", "tool_input": {"file_path": str(root / "临时" / "x.md")}})
        bad_main = h(HOOK01, {"tool_name": "Write", "tool_input": {"file_path": str(rp)}})
        lock_wait = h(HOOK07, {"tool_name": "Write"})
        st["final_review_phase"] = "过程末待修改"
        _q_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
        ok_tmp = h(HOOK01, {"tool_name": "Write", "tool_input": {"file_path": str(root / "临时" / "draft.md")}})
        ok_dp = h(HOOK01, {"tool_name": "Write", "tool_input": {"file_path": str(模型30.final_review_disposition_path(st))}})
        bad_manage2 = h(HOOK01, {"tool_name": "Write", "tool_input": {"file_path": str(root / "清单" / "x.json")}})
        lock_mod = h(HOOK07, {"tool_name": "Write"})
        gate_fin = h(HOOK04, {"tool_name": "Agent", "tool_input": {"prompt":
            f"模式: 单件\n类别: 文档质量审查\n轮次: R1\n路次: F1\n任务根: {root}\n目标: {root / 'out.md'}\n回执: {rp}\n任务: 工作项 b-1\n独立: 是\n"}})
        gate_assist = h(HOOK04, {"tool_name": "Agent", "tool_input": {"prompt":
            "模式: 助力\n任务: 工作项 b-1\n产出: 材料\n"}})
        ok = (ok_sub.returncode == 0 and bad_doc.returncode == 2 and ok_manage.returncode == 0
              and bad_main.returncode == 2 and lock_wait.returncode == 2
              and ok_tmp.returncode == 0 and ok_dp.returncode == 0 and bad_manage2.returncode == 2
              and lock_mod.returncode == 0 and gate_fin.returncode == 2 and gate_assist.returncode == 2)
        return ok, f"sub={ok_sub.returncode} doc={bad_doc.returncode} mg={ok_manage.returncode} main={bad_main.returncode} lock={lock_wait.returncode} tmp={ok_tmp.returncode} dp={ok_dp.returncode} mg2={bad_manage2.returncode} lock2={lock_mod.returncode} gate={gate_fin.returncode} assist={gate_assist.returncode}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_light_mode_final_review() -> tuple[bool, str]:
    """一般轻量流程过程末审核门与五级新卡面。"""
    root, st, sd = _q_rule_root(grade="一般", step="1")
    try:
        st.update({"light_mode": True, "phase": "", "current_step": "1"})
        _q_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
        payload = {"session_id": "t", "cwd": str(root), "hook_event_name": "Stop"}
        r1 = hook(HOOK03, payload, root)
        st2 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        rp = 模型30.final_review_receipt_path(st2)
        _q_write(rp, _q_receipt("文档质量审查", "F1", 1, 模型30.deliverable_fp(st2), ["01-02"]))
        _q_add_final_ledger(root)
        r2 = hook(HOOK03, payload, root)
        st3 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        import importlib.util as _iu
        spec = _iu.spec_from_file_location("bm30c", str(TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "02-批次管理引擎.py"))
        bm = _iu.module_from_spec(spec); spec.loader.exec_module(bm)
        step = {"id": "1", "name": "目的确立", "outputs": ["x"], "substeps": []}
        card_ok = True
        for g, marker in [("一般", "本阶段产出不设阶段独立审查"), ("合格", "本阶段产出不设阶段独立审查"),
                          ("良好", "本阶段产出将接受规则复核"),
                          ("优秀", "三类独立审核"), ("优加", "三类独立审核")]:
            card = bm.card_text_v3(step, "b-1", "n", "now", g, "b", "1", "主笔", "out.md", "", "1",
                                   views=[], policy_version=模型30.POLICY_VERSION)
            cst = {"model_version": "3.0", "quality_policy_version": 模型30.POLICY_VERSION, "grade": g,
                   "current_step": "1"}
            if marker not in card or 模型30.review_card_problem(cst, card):
                card_ok = False
        ok = (r1.returncode == 2 and st2.get("final_review_phase") == "过程末待审查"
              and r2.returncode == 0 and st3.get("final_review_phase") == "已闭合" and card_ok)
        return ok, f"r1={r1.returncode} phase={st2.get('final_review_phase')} r2={r2.returncode} phase2={st3.get('final_review_phase')} card={card_ok}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_stop_card_text() -> tuple[bool, str]:
    """阶段卡停点栏按等级显示停或不停（策略版本 1.2）。"""
    import importlib.util as _iu
    bm_p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "02-批次管理引擎.py"
    spec = _iu.spec_from_file_location("bm_stop", str(bm_p))
    bm = _iu.module_from_spec(spec)
    spec.loader.exec_module(bm)
    expect = {"一般": set(), "合格": {"7"}, "良好": {"1", "7"},
              "优秀": {"1", "3", "7"}, "优加": {str(i) for i in range(1, 8)}}
    errs = []
    for g, stops in expect.items():
        for sid in [str(i) for i in range(1, 8)]:
            step = {"id": sid, "name": f"阶段{sid}", "outputs": ["x"],
                    "substeps": [], "stop": "按等级停点"}
            card = bm.card_text_v3(step, "b-1", "n", "now", g, "b", sid, "主笔", "out.md",
                                   "", sid, views=[], policy_version=模型30.POLICY_VERSION)
            row = next((ln for ln in card.splitlines() if ln.startswith("| 停点与授权 |")), "")
            want = "停点：停" if sid in stops else "停点：不停"
            if want not in row:
                errs.append(f"{g}/{sid} 期望{want}，实际{row}")
    step = {"id": "1", "name": "阶段1", "outputs": ["x"], "substeps": [], "stop": "按等级停点"}
    old = bm.card_text_v3(step, "b-1", "n", "now", "合格", "b", "1", "主笔", "out.md",
                          "", "1", views=[], policy_version="")
    if "按等级停点" not in old:
        errs.append("旧政策版本卡面被改动")
    return (not errs, "; ".join(errs[:3]))



def main() -> int:
    cases = [
        ("1 未读全必读依据不能写产出", case_unread_blocks_output),
        ("2 缺生成说明不能进审查", case_missing_gen_note),
        ("3 待审阶段非 Agent 工具被拒且给下一路参数", case_first_action_lock),
        ("4 过程合格质量不合格不能过步", case_quality_fail_blocks_pass),
        ("5 拆分方案缺一路或覆盖缺口不闭合", case_plan_gap_not_closed),
        ("6 主会话代写回执或台账被拒、无 agent_id 的 done 不算",
         case_receipt_protected_and_done),
        ("6b 台账 done 无 agent_id 不闭合", case_done_without_agent_id_not_counted),
        ("7 优加三轮上限仍有必改转待修改不再复审", case_round3_freezes),
        ("7b 达上限须按回执修改审核问题并写修改处置表才进入下一阶段", case_cap_rework_gate),
        ("7c 修改处置表写在生成说明分节内即可过", case_cap_rework_in_gen_note),
        ("7d 等级与停点集合核一致性", case_grade_stop_consistency),
        ("8 合格过机械关后自动发下一步卡", case_all_pass_auto_next),
        ("9 五档 stop_set 七步映射", case_stop_sets),
        ("10 模型 2.0 旧批次行为不变且旧指纹按锚兼容", case_model20_unchanged),
        ("11 模型 3.0 旧表式显式解析且必读行段齐", case_three_oh_manifest),
        ("12 子代理闸核类别轮次路次与回执路径", case_subagent_gate_v3),
        ("13 模型 2.0 新开批次由 legacy 开关控制", case_s3_legacy_gate),
        ("14 清单解析缺省 4.0，显式 3.0 只解旧表式，旧 2.0 表须显式 2.0", case_s3_parse13_default),
        ("15 实现方案哈希按版本分集", case_s3_hash_sets),
        ("16 哈希独占件互不影响", case_s3_hash_isolation),
        ("17 默认清单与 批次管理 开工 不带 manifest", case_s3_default_start),
        ("18 待审查阶段子代理只写本路回执", case_subagent_review_write_limited),
        ("19 五级都可开工，草稿与 AI 审过稿不作开工等级", case_grade_open_gate),
        ("20 五级共读审查规则与必读行段", case_view_reading_rules),
        ("21 主笔贴块七步卡视图正确", case_view_card_blocks),
        ("22 视图拆分方案、审查起手与双回执闭合", case_view_plan_and_closure),
        ("23 主笔执行单回执可写可检与篡改卡面被五查拒", case_view_receipt_write_and_five_check),
        ("24 清单重出后审计与准入通过", case_manifest_audit_and_admission),
        ("25 五级策略矩阵与旧批口径隔离", case_quality_policy_matrix),
        ("26 规则复核方案、闭合与 T 步映射", case_rule_review_plan_and_closure),
        ("27 过程末审核闭合指纹与必改处置", case_final_review_closure_rules),
        ("28 过程末审核写入边界与子代理闸", case_final_review_hooks_and_gate),
        ("29 一般轻量过程末审核门与五级新卡面", case_light_mode_final_review),
        ("30 阶段卡停点栏按等级显示停或不停", case_stop_card_text),
    ]
    bad = 0
    for name, fn in cases:
        try:
            ok, detail = fn()
        except Exception as exc:  # 夹具异常按不符合记
            ok, detail = False, f"异常 {exc}"
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok:
            print("      " + str(detail)[:400])
            bad += 1
    print(f"合计 {len(cases)} 项，通过 {len(cases) - bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
# F6 模型 3.0 回归：2026-12-16
