#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入门：路径锁、受保护文件、产出只走发布、无运行态先拦、Bash 拦明显写。

批次取法：目标路径最近的任务根优先，其次当前会话名下的活动批次。
目标落在另一会话的活动任务根内，按文档冲突拒绝。
无活动批次时：
    目标所在任务根有入口文件或运行台账，且目标不是管理文件，退 2，提示先跑 批次管理 开工；
    目标不在任何任务根内，放行。
有活动批次时：
    只许写当前步目录、临时、管理目录；产出只许走发布；状态台账拒直写。
Bash 只拦明显的重定向与写命令，不构成沙箱。
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-07 步骤卡与提示渲染件"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import (  # noqa: E402
    active_state, deny_stderr as deny, is_under, marker_state,
    owner_session, read_payload, remember_prewrite, state_at, event_branch)
from 路径登记 import path_of  # noqa: E402
from 脚本底座 import (  # noqa: E402
    EXEMPT_FILE, ROOT, Ledger, atomic_write_text, exempted, execution_discipline_hash,
    find_process_doc, find_table, parse_tables, read_json_file,
    read_progress, read_text, red_cards_open as open_red_cards,
    resolve_location, row_get,
)
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 段授权模型  # noqa: E402

PROTECTED = {
    "五查运行台账.jsonl", "批次状态.json", "红牌台账.jsonl",
    "通行证.md", "人工抽检台账.md", "取证事件.jsonl",
    "指南执行.json", "偷懒监视.jsonl", "settings.json",
    "工作项状态.json", "确认事件.jsonl", "停点台账.jsonl", "停点清单.json",
    "提示词事件.jsonl", "审查台账.jsonl", "依赖登记.jsonl",
}
EXEC_DIR = (ROOT / "00-文档编制工具" / "05-实现方案").resolve()
STATE_FILES = {
    "批次状态.json", "指南执行.json", "步骤进度.json",
    "子代理台账.jsonl", "开关台账.jsonl", "五查运行台账.jsonl",
    "偷懒监视.jsonl", "停点快照.json", "红牌台账.jsonl", "取证事件.jsonl",
    "工作项状态.json", "确认事件.jsonl", "停点台账.jsonl", "停点清单.json",
    "提示词事件.jsonl", "审查台账.jsonl", "偏差登记.jsonl", "发布回执.jsonl",
    "文档登记.jsonl", "提交历史.jsonl", "快照索引.jsonl", "依赖登记.jsonl",
}
MANAGE_DIRS = ("临时", "清单", "10-入口", "90-停点清单", "50-监视机制改进", "00-开工")
MANAGE_NAMES = ("入口文件.md", "00-入口文件.md")
DRAFT_STEP = "4.4"
RUNTIME_MARKERS = (
    "批次状态.json", "指南执行.json", "取证事件.jsonl", "五查运行台账.jsonl",
    "确认事件.jsonl", "停点台账.jsonl", "红牌台账.jsonl", "工作项状态.json",
)
DESTRUCTIVE_RE = re.compile(
    r"(?:^|[\s;&|])(?:mv|rm|rename)(?:\s|$)|\bos\.rename\b|\bshutil\.move\b"
    r"|\.rename\s*\(|\.unlink\s*\(|\.replace\s*\(")
_TAMPER_NAMES = sorted(PROTECTED | STATE_FILES | set(MANAGE_NAMES),
                       key=len, reverse=True)
TAMPER_NAME_RE = re.compile("|".join(re.escape(x) for x in _TAMPER_NAMES))


def step_key(s: str) -> tuple:
    try:
        return tuple(int(x) for x in str(s).split("."))
    except ValueError:
        return (999,)


def looks_draft(target: Path) -> bool:
    name = target.name.lower()
    return "草案" in target.name or "draft" in name


def segment_integrity(root: Path) -> int:
    """工作项上的段授权与停点台账交叉核对；对不上开牌拒写。"""
    msg = 段授权模型.segment_integrity(root)
    return deny(msg) if msg else 0

def task_root_of(target: Path) -> Path | None:
    start = target if target.is_dir() else target.parent
    for anc in [start] + list(start.parents):
        if ((anc / "入口文件.md").is_file()
                or (anc / "10-入口" / "00-入口文件.md").is_file()
                or any((anc / m).is_file() for m in RUNTIME_MARKERS)
                or (anc / "90-停点清单").is_dir()):
            return anc
    return None


def has_runtime(anc: Path) -> bool:
    return (any((anc / m).is_file() for m in RUNTIME_MARKERS)
            or (anc / "90-停点清单").is_dir())


def in_task_context(p: Path, own_name: str) -> bool:
    """受保护台账的移动/删除只在任务根上下文内算绕门；任务根外单独的同名件不算。"""
    for anc in [p.parent] + list(p.parent.parents):
        if ((anc / "入口文件.md").is_file()
                or (anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "90-停点清单").is_dir()):
            return True
        if any(m != own_name and (anc / m).is_file() for m in RUNTIME_MARKERS):
            return True
    return False


def tamper_paths(cmd: str, cwd: Path) -> list[Path]:
    """从破坏性命令里找出入口文件与受保护台账的路径。"""
    out: list[Path] = []
    tokens = list(bash_targets(cmd))
    tokens += re.findall(r"[\w./\\一-鿿-]*?(?:入口文件\.md|00-入口文件\.md)", cmd)
    for t in tokens:
        t = t.strip("\"'`()[]{},;=")
        if not t or not TAMPER_NAME_RE.search(t):
            continue
        p = Path(t)
        if not p.is_absolute():
            p = cwd / p
        out.append(p.resolve())
    return out


def management_target(target: Path, root: Path) -> bool:
    if target.name in MANAGE_NAMES:
        return True
    return any(is_under(target, root / d) for d in MANAGE_DIRS)


def allowed_outputs(st: dict, root: Path) -> set[str]:
    outs = set()
    for x in st.get("allowed_outputs", []):
        x = str(x).strip()
        if not x or not any(k in x for k in (".md", "/", "\\")):
            continue
        p = Path(x)
        outs.add(str((p if p.is_absolute() else root / p).resolve()))
    return outs


def bash_targets(cmd: str) -> list[str]:
    # 只看 heredoc 之前的 shell 头；heredoc 正文里的 > 是代码，不是重定向。
    cmd = re.split(r"<<-?\s*['\"]?[A-Za-z_][A-Za-z0-9_]*['\"]?", cmd, maxsplit=1)[0]
    out = []
    for m in re.finditer(r"(?:^|[\s;&|])\d?>>?\s*(\"[^\"]+\"|'[^']+'|[^\s;&|]+)", cmd):
        t = m.group(1).strip("\"'")
        if not t.startswith("&"):
            out.append(t)
    for m in re.finditer(r"\btee\s+(?:-[a-zA-Z]+\s+)*(\"[^\"]+\"|'[^']+'|[^\s;&|]+)", cmd):
        out.append(m.group(1).strip("\"'"))
    for m in re.finditer(r"\bdd\s+[^;&|]*\bof=(\"[^\"]+\"|'[^']+'|[^\s;&|]+)", cmd):
        out.append(m.group(1).strip("\"'"))
    for m in re.finditer(r"\b(?:cp|install)\s+([^;&|]+)", cmd):
        parts = [p.strip("\"'") for p in m.group(1).split() if not p.startswith("-")]
        if len(parts) >= 2:
            out.append(parts[-1])
    # mv 同时改动源路径与目标路径：源路径被移走也是写入，不能再只查目标。
    for m in re.finditer(r"\bmv\s+([^;&|]+)", cmd):
        for p in m.group(1).split():
            if not p.startswith("-"):
                out.append(p.strip("\"'"))
    for m in re.finditer(r"\b(?:rm|touch|truncate|mkdir|rmdir)\s+([^;&|]+)", cmd):
        for p in m.group(1).split():
            if not p.startswith("-"):
                out.append(p.strip("\"'"))
    for m in re.finditer(r"\bsed\s+(?:-[a-zA-Z]*i[a-zA-Z]*)\s+([^;&|]+)", cmd):
        parts = [p.strip("\"'") for p in m.group(1).split() if not p.startswith("-")]
        if len(parts) >= 2:
            out.append(parts[-1])
    return out


def plan_paths(st: dict, root: Path) -> tuple[list[Path] | None, Path]:
    step = str(st.get("current_step") or "")
    step_dir = Path(str(st.get("step_dir") or ""))
    p = find_process_doc(step_dir, "D-1-2", step)
    if not p.is_file():
        return None, p
    t = find_table(parse_tables(read_text(p)), "产出文档")
    if not t:
        return [], p
    out = []
    for _, cells in t["rows"]:
        raw = row_get(cells, t["header"], "产出文档")
        for v in re.split(r"[、，;；]", raw):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            if loc:
                out.append(Path(loc["path"]).resolve())
            else:
                # 新件在首次写入前还不存在，计划落点按路径收下，不按存在与否筛。
                out.append((root / v).resolve())
    return out, p


def step_read_exists(root: Path, step: str, issued: str) -> bool:
    p = root / "取证事件.jsonl"
    if not p.is_file():
        return False
    cut = str(issued or "")[:16]
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "read" or str(rec.get("step")) != str(step):
            continue
        if cut and str(rec.get("ts") or "")[:16] < cut:
            continue
        return True
    return False


def superseded(root: Path, old_step: str, path: Path) -> bool:
    p = root / "开关台账.jsonl"
    if not p.is_file():
        return False
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "supersede":
            continue
        if str(rec.get("old_step")) != str(old_step):
            continue
        try:
            if Path(str(rec.get("path"))).resolve() == path.resolve():
                return True
        except Exception:
            continue
    return False


def prior_conflict(root: Path, step: str, target: Path) -> tuple[str, Path] | None:
    prog = read_progress(root)
    for sid, rec in (prog.get("steps") or {}).items():
        if str(sid) == str(step) or rec.get("status") != "passed":
            continue
        for out in rec.get("outputs") or []:
            try:
                p = Path(str(out.get("path") or "")).resolve()
            except Exception:
                continue
            if str(p) == str(target) or is_under(target, p):
                if not superseded(root, str(sid), p):
                    return str(sid), p
    return None


def precheck_target(target: Path, st: dict, root: Path) -> int:
    plans, plan_file = plan_paths(st, root)
    if plans is None:
        return deny(f"写入前置：缺计划 {plan_file.name}；先写计划，或 批次管理 重开")
    if not plans:
        return deny("写入前置：计划没有产出文档表；先补计划")
    if not any(str(target) == str(p) or is_under(target, p) for p in plans):
        return deny(f"写入前置：{target} 不在本步计划；先补计划，或 批次管理 重开")
    step = str(st.get("current_step") or "")
    if not (root / "计划快照" / step / "清单.json").is_file():
        return deny("写入前置：缺计划快照；先 批次管理 快照")
    if not step_read_exists(root, step, str(st.get("issued_at") or "")):
        return deny("写入前置：本步没有取引事件；先取引句再写")
    hit = prior_conflict(root, str(st.get("current_step") or ""), target)
    if hit:
        return deny(f"写入前置：{target} 属于前步 {hit[0]} 的产出；先 批次管理 覆盖")
    return 0


def _planned_receipt_paths(st: dict) -> set[str]:
    """本步拆分方案内各路 D-5-3 回执与执行单回执的规范化路径。"""
    out: set[str] = set()
    try:
        info = 公共底座.parse_review_plan(st)
        cur_round = int(st.get("review_round") or 1)
        for r in info.get("routes") or []:
            rp = 公共底座.resolve_receipt_path(st, r.get("receipt") or "")
            if rp is not None:
                out.add(str(Path(rp).resolve()))
            if r.get("route"):
                ep = 公共底座.execution_receipt_path(st, r.get("route"), cur_round)
                out.add(str(Path(ep).resolve()))
    except Exception:
        pass
    return out


def write_gate_check(target: Path, st: dict, root: Path, state_path: Path | None,
                  step_dir: Path, is_subagent: bool) -> int:
    """写入前置：回执与台账保护、首动作锁、读迹闸与阶段推进。"""
    phase = str(st.get("phase") or "待读依据")
    fr_phase = str(st.get("final_review_phase") or "")
    in_final = (公共底座.uses_quality_policy(st)
                and fr_phase in ("过程末待审查", "过程末待修改", "过程末待复核"))
    if in_final:
        exp_receipt = 公共底座.final_review_receipt_path(st)
        if fr_phase == "过程末待复核":
            if is_subagent:
                if str(Path(target).resolve()) in 公共底座.narrow_receipt_paths(st, final=True):
                    return 0
                if is_under(target, root / "临时"):
                    return 0
                return deny("过程末待复核阶段复核子代理只许写 F1-R2 必改复核回执与任务根 临时/ 区；"
                            "被审件、处置表与台账不可写。")
            return deny(公共底座.narrow_recheck_instruction(
                st, prefix=f"过程末待复核阶段：写入 {target.name} 被拒；只许起必改复核子代理。",
                final=True))
        if is_subagent:
            if fr_phase == "过程末待审查" and Path(target).resolve() == exp_receipt.resolve():
                return 0
            if is_under(target, root / "临时"):
                return 0
            return deny("过程末待审查阶段审查子代理只许写 "
                        "过程末审核/F1-R1-审核回执.md 与任务根 临时/ 区；被审件、处置表与台账不可写。")
        if fr_phase == "过程末待修改":
            if is_under(target, root / "临时"):
                return 0
            if Path(target).resolve() == 公共底座.final_review_disposition_path(st).resolve():
                return 0
        return deny(公共底座.final_review_instruction(
            st, prefix=("过程末文档质量审核阶段："
                        f"写入 {target.name} 不在放行范围；过程末待审查只许起 F1 子代理，"
                        "过程末待修改只许写 临时/ 与 过程末审核/过程末修改处置表.md。")))
    if phase == "待复核":
        if is_subagent:
            if str(Path(target).resolve()) in 公共底座.narrow_receipt_paths(st):
                return 0
            if is_under(target, root / "临时"):
                return 0
            return deny("待复核阶段必改复核子代理只许写本路必改复核回执与任务根 临时/ 区；"
                        "被审件、生成说明、拆分方案与台账不可写。")
        return deny(公共底座.narrow_recheck_instruction(
            st, prefix=f"首动作锁：步 {st.get('current_step')} 处于待复核，"
                       f"只许调用 Agent 起必改复核子代理；写入 {target.name} 被拒。"))
    if is_subagent:
        if phase == "待审查":
            if str(Path(target).resolve()) in _planned_receipt_paths(st):
                return 0
            if is_under(target, root / "临时"):
                return 0
            return deny("待审查阶段审查子代理只许写本路回执与任务根 临时/ 区；"
                        "被审件、生成说明、拆分方案、他路回执与台账不可写。")
        if 公共底座.is_review_protected(target):
            if "审查回执" in Path(target).parts:
                return 0
            return deny("审查台账与子代理台账只由钩子写；子代理不可写。")
    elif 公共底座.is_review_protected(target):
        return deny("审查回执、过程末审核回执、审查台账与子代理台账只由审查子代理与钩子写；"
                    "主会话不可写。")
    if phase == "待审查":
        return deny(公共底座.next_review_instruction(
            st, prefix=f"首动作锁：步 {st.get('current_step')} 处于待审查，"
                       f"只许调用 Agent 起审查子代理；写入 {target.name} 被拒。"))
    if is_under(target, root / "临时") or management_target(target, root):
        return 0
    if is_under(target, step_dir / "执行单回执"):
        if 公共底座.is_main_exec_receipt(target, step_dir):
            return 0
        return deny("主笔执行单回执只许写 步骤目录/执行单回执/<视图号>-回执.md；"
                    "其余路径拒写。")
    if not 公共底座.is_formal_output(target, step_dir):
        return 0
    res = 公共底座.check_read_gate(st)
    if not res.get("ok"):
        return deny("读迹闸：必读依据未读全，拒写正式产出：\n"
                    + 公共底座.format_read_missing(res)
                    + "\n先按路由卡必读依据清单用 取证发布 取引句 留读迹与 read_id，"
                      "写研读记录后再写正式产出。")
    if phase == "待读依据" and state_path is not None and 公共底座.advance_read_phase(st):
        try:
            atomic_write_text(state_path,
                              json.dumps(st, ensure_ascii=False, indent=2))
        except Exception:
            pass
    return 0


def _record_block(root: Path, target: Path, msg: str) -> int:
    """拦截时把越界事件写入任务根运行台账，返回拒绝退出码 2。"""
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        Ledger(Path(root) / "五查运行台账.jsonl").append({
            "event": "write_blocked",
            "role": "hook",
            "target": str(target),
            "reason": str(msg).splitlines()[0][:200] if str(msg).strip() else "",
            "ts": now,
            "ts_full": now,
        })
    except Exception:
        pass
    return deny(msg)


def lock_check(target: Path, st: dict, state_path: Path | None = None,
               is_subagent: bool = False) -> int:
    root = Path(st["task_root"]).resolve()

    def block(msg: str) -> int:
        return _record_block(root, target, msg)
    step_dir = Path(st["step_dir"]).resolve()
    if open_red_cards(root):
        return block("有未闭合红牌；写入拒")
    if st.get("exec_hash") and execution_discipline_hash(st.get("model_version")) != str(st.get("exec_hash")):
        return block("实现方案文件哈希已变：冻结值不符，写入拒；停批等确认人")
    if is_under(target, EXEC_DIR):
        return block("实现方案文件只读：作者会话不得改检查脚本、钩子或判据参数")
    # 记忆写回不属于任务产出：工作批次活动期间也放行，待审查阶段另由首动作锁拦。
    if is_under(target, ROOT / ".claude" / "memory") or "claude-memory" in target.parts:
        return 0
    card_problem = 公共底座.early_write_card_problem(st, target)
    if card_problem:
        return block(card_problem)
    rc = segment_integrity(root)
    if rc != 0:
        return rc
    ws = read_json_file(root / "工作项状态.json")
    if ws.get("work_items") and not ws.get("focus"):
        return block("没有焦点工作项；先聚焦或交接")
    if ws.get("focus"):
        rec = (ws.get("work_items") or {}).get(ws.get("focus")) or {}
        if rec.get("status") and rec.get("status") != "active":
            return block(f"工作项状态是 {rec.get('status')}；不能写")
        if (rec.get("mode") == "审阅型"
                and not (target.name.endswith("回执.md") or "回执" in target.parts)):
            return block("审阅型只读；只许写回执")
        for d in root.iterdir():
            if (d.is_dir() and d.resolve() != step_dir
                    and (d / "路由卡.md").is_file() and is_under(target, d)):
                if superseded(root, d.name, target):
                    continue
                return block(f"非焦点工作项：{d.name}；焦点是 {ws.get('focus')}")
    if target.name in PROTECTED:
        return block(f"受保护文件，不许直写：{target.name}")
    if str(target) in allowed_outputs(st, root):
        return block("产出只许用 发布代理 正本 写：先写暂存稿，再发布。")
    if exempted(target):
        rc = write_gate_check(target, st, root, state_path, step_dir, is_subagent)
        if rc != 0:
            return rc
        return 0
    if 公共底座.uses_quality_policy(st):
        fr_phase = str(st.get("final_review_phase") or "")
        if fr_phase in ("过程末待审查", "过程末待修改", "过程末待复核"):
            return write_gate_check(target, st, root, state_path, step_dir, is_subagent)
        fdir = (root / "过程末审核").resolve()
        if is_under(target, fdir):
            return write_gate_check(target, st, root, state_path, step_dir, is_subagent)
    if management_target(target, root):
        return 0
    for tf in st.get("target_files") or []:
        if is_under(target, (root / str(tf)).resolve()):
            if st.get("write_precheck"):
                rc = precheck_target(target, st, root)
                if rc != 0:
                    return rc
            return 0
    rework_dirs = [(root / str(sid)).resolve()
                   for sid in (st.get("rework_range") or [])]
    if (is_under(target, step_dir)
            or any(is_under(target, d) for d in rework_dirs)
            or is_under(target, root / "临时")):
        rc = write_gate_check(target, st, root, state_path, step_dir, is_subagent)
        if rc != 0:
            return rc
        return 0
    rc = write_gate_check(target, st, root, state_path, step_dir, is_subagent)
    if rc != 0:
        return rc
    for d in root.iterdir():
        if d.is_dir() and is_under(target, d) and superseded(root, d.name, target):
            return 0
    return block(f"路径锁：当前步 {st.get('current_step')}，"
                f"只许写 {step_dir}、临时/ 与管理目录；"
                f"要按次豁免，请确认人答同意、好、OK 或继续。")


_NULL_SINKS = ("/dev/null", "/dev/stdout", "/dev/stderr", "nul", "nul:", "nul:/")


def is_null_sink(raw) -> bool:
    """空设备重定向目标：/dev/null、/dev/stdout、/dev/stderr 与 Windows 的 NUL。"""
    s = str(raw or "").strip().strip("\"'").replace("\\", "/").lower()
    return s in _NULL_SINKS or s.startswith("nul:") or s.endswith("/dev/null")


def check_target(target: Path, sid: str, cwd: Path, is_subagent: bool = False) -> int:
    if str(target) in ("/dev/null", "/dev/stdout", "/dev/stderr") or target.name.upper() == "NUL":
        return 0
    if is_null_sink(str(target)):
        return 0
    # 豁免文件只认 37 号实名事件；AI 不得直写，也不得借 Bash 旁路写。
    if target == (ROOT / EXEMPT_FILE).resolve():
        return deny("豁免文件只认 02-批次管理.py 确认 --kind exemption 的实名事件；AI 不得直写。")
    if target.name in STATE_FILES:
        return deny(f"状态与台账由脚本写，不许直写：{target.name}")
    if target.name.startswith("审查台账"):
        return deny(f"审查台账只由子代理收工钩子写，不许直写：{target.name}")

    tr = task_root_of(target)
    if tr and open_red_cards(tr):
        return deny(f"有未闭合红牌：{tr}；写入拒")

    sp, here = state_at(target)
    if here and here.get("active"):
        owner = owner_session(here)
        if owner and owner != sid and not is_subagent:
            return deny(
                f"文档冲突：{target} 落在另一会话的活动任务根内。"
                f"任务根 {here.get('task_root')}｜批次 {here.get('batch')}｜"
                f"步 {here.get('current_step')}｜会话 {owner}。"
                f"先跑 批次管理 查看；由占用方收口，或由确认人释放。")
        return lock_check(target, here, sp, is_subagent)

    sp, own = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if own:
        if own.get("exec_hash") and execution_discipline_hash(own.get("model_version")) != str(own.get("exec_hash")):
            return deny("实现方案文件哈希已变：冻结值不符，写入拒；停批等确认人")
        if is_under(target, EXEC_DIR):
            return deny("实现方案文件只读：作者会话不得改检查脚本、钩子或判据参数")
        return lock_check(target, own, sp, is_subagent)

    if exempted(target):
        return 0
    marker_path, _ = marker_state(anchor=target, session_id=sid)
    if marker_path:
        return deny("作业指南已开工但批次未激活；先跑 批次管理 开工；"
                    "要按次豁免，请确认人答同意、好、OK 或继续。")
    root = task_root_of(target)
    if root and not management_target(target, root):
        return deny("未开工：任务根已有入口文件；先跑 批次管理 开工；"
                    "要按次豁免，请确认人答同意、好、OK 或继续。")
    if is_under(target, ROOT) and not is_under(target, ROOT / ".ai-agent"):
        from 提示词模型 import mechanism_enabled, read_approved_list
        if mechanism_enabled(sid):
            approved = {str(Path(x).resolve()) for x in (read_approved_list().get("files") or [])}
            if str(target.resolve()) not in approved:
                return deny("未申请：改仓库文件前先运行 批次管理 拟案/申请（修订或维护），"
                            "待用户答「是」形成批准清单后再写。")
    return 0


_OFFICIAL_ENTRY = re.compile(r"01-命令入口/(?:0[1-9]|1[01])-[^\s'\"]+\.py")


def _official_entry(cmd: str) -> bool:
    """官方命令入口：旧入口路径或 GJ-04 命令映射登记的命令入口文件。"""
    if _OFFICIAL_ENTRY.search(cmd):
        return True
    try:
        m = json.loads(read_text(path_of("mapping.commands")))
        files = [str(v.get("file") or "").replace("\\", "/")
                 for v in (m.get("commands") or {}).values()]
    except Exception:
        files = []
    c = cmd.replace("\\", "/")
    return any(f and f in c for f in files)


def bash_write_gate(cmd: str, cwd: Path, sid: str) -> int:
    """活动批次全阶段：Bash 只放只读命令、官方命令入口与收尾提交的单个调用。"""
    _, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if not st or not st.get("active"):
        return 0
    c = (cmd or "").strip()
    if not c:
        return 0
    # 空设备重定向不算写文件：去掉 /dev/null 与 2>&1 后再判。
    c = re.sub(r"\s*\d?>>?\s*/dev/null", "", c)
    c = re.sub(r"\s*\d?>&\d+", "", c).strip()
    if not c:
        return 0
    if _official_entry(c):
        if not re.search(r"(?:;|&&|\|\||\||`|\$\(|>|<|\n)", c) and not re.search(r"\b(?:python3?|node)\s+(?:-c|-e)\b", c):
            return 0
        return deny("Bash 写入闸：官方命令入口调用不得串联其他命令或重定向；分条调用")
    parts = c.split()
    first = parts[0].strip("'\"").split("/")[-1] if parts else ""
    sep = re.search(r"(?:>|\btee\b|\bcp\b|\bmv\b|\brm\b|\bdd\b|\bchmod\b|\btouch\b|\bmkdir\b|\bsed\s+-i|;|&&|\|\||`)", c)
    if first == "git":
        sub = parts[1] if len(parts) > 1 else ""
        if sub in ("status", "log", "diff", "show", "rev-parse", "ls-remote", "branch", "remote", "describe", "grep", "blame") and not sep:
            return 0
        if sub in ("add", "commit", "push") and not sep and not re.search(r"(?:--amend|--force|\bpush\s+-f\b)", c):
            return 0
    if first in ("ls", "cat", "head", "tail", "pwd", "grep", "rg", "find", "wc", "stat", "date", "which", "diff", "file", "du", "tree", "echo", "printf") and not sep:
        return 0
    if first == "sed" and not re.search(r"(?:-i|>|;|&&|\|\|)", c):
        return 0
    return deny("Bash 写入闸：活动批次期间不许用 Bash 里的任意脚本或写命令改文件；任务根内正式产出用 Write/Edit，前步回写先覆盖登记，整份交付文档用发布代理正本，其他命令只许只读或走官方命令入口")


def main() -> int:
    data = read_payload()
    if not data:
        return 0
    if data.get("tool_name") == "Bash":
        cmd = str((data.get("tool_input") or {}).get("command", ""))
        cwd = Path(data.get("cwd") or os.getcwd()).resolve()
        tg = []
        for t in bash_targets(cmd):
            if is_null_sink(t):
                continue
            tg.append(str((Path(t) if Path(t).is_absolute() else cwd / t).resolve()))
        if re.search(r"open\s*\([^)]*['\"][wax]", cmd) or "受保护区" in cmd:
            for m in re.finditer(r"['\"]([^'\"]*受保护区[^'\"]*)['\"]", cmd):
                tg.append(str((cwd / m.group(1)).resolve()))
        data["_bash_write_targets"] = tg
    _eb = event_branch(data, '写入前查')
    if _eb is not None:
        return _eb
    tool = data.get("tool_name", "")
    if tool not in ("Write", "Edit", "NotebookEdit", "Bash"):
        return 0
    inp = data.get("tool_input") or {}
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()
    sid = str(data.get("session_id") or "").strip()
    is_subagent = bool(str(data.get("agent_id") or "").strip()
                       or str(data.get("agent_type") or "").strip())
    if tool == "Bash":
        cmd = str(inp.get("command", ""))
        confirmation = "02-批次管理.py" in cmd and "确认" in cmd
        if ("闸门豁免" in cmd or EXEMPT_FILE in cmd) and not confirmation:
            writes = bool(bash_targets(cmd)) or bool(re.search(
                r"(open\s*\([^)]*['\"]w|write_text|json\.dump|\.write\s*\()", cmd))
            if writes:
                return deny("豁免文件只认 02-批次管理.py 确认 --kind exemption 的实名事件；"
                            "禁止用 Bash 直写或改豁免文件。")
        if "提示词事件" in cmd and "06-提示词前置.py" not in cmd:
            writes = bool(bash_targets(cmd)) or bool(re.search(
                r"(open\s*\([^)]*['\"]w|write_text|json\.dump|\.write\s*\()", cmd))
            if writes:
                return deny("提示词台账只由 06 提示词前置钩子写；AI 不得直写或改写。")
        if re.search(
                r"(?:>>?\s*[^\s]*(?:05-实现方案|02-脚本底座)"
                r"|(?:sed\s+-i|tee|cp|mv)\s+[^\n]*(?:05-实现方案|02-脚本底座)"
                r"|open\s*\([^)]*(?:05-实现方案|02-脚本底座)[^)]*['\"][wa]"
                r"|write_text[^\n]*(?:05-实现方案|02-脚本底座))", cmd):
            _, own = active_state(anchor=cwd, session_id=sid, fallback_single=True)
            if own and own.get("active"):
                return deny("实现方案文件只读：禁止用 Bash 直写或改检查脚本、钩子与判据参数")
        # 移动、改名或删除入口文件与受保护台账，使任务根失去写入门锚点后再写，按绕门拒。
        if DESTRUCTIVE_RE.search(cmd):
            for p in tamper_paths(cmd, cwd):
                name = p.name
                if name in MANAGE_NAMES:
                    if any(has_runtime(anc) or (anc / name).is_file()
                           or (anc / "10-入口" / "00-入口文件.md").is_file()
                           for anc in [p.parent] + list(p.parent.parents)):
                        return deny("任务根入口文件不得移动、改名或删除：这会绕过写入前查；"
                                    "先走正常批次流程，或由确认人按流程办")
                elif name in PROTECTED or name in STATE_FILES:
                    if in_task_context(p, name):
                        return deny(f"受保护文件不得移动、改名或删除：{name}；这属于改写受保护路径")
        targets = [
            Path(t) if Path(t).is_absolute() else (cwd / t)
            for t in bash_targets(cmd) if not is_null_sink(t)
        ]
        for target in targets:
            rc = check_target(target.resolve(), sid, cwd, is_subagent)
            if rc != 0:
                return rc
        rc = bash_write_gate(cmd, cwd, sid)
        if rc != 0:
            return rc
        return 0
    raw = inp.get("file_path") or inp.get("notebook_path")
    if not raw:
        return 0
    target = Path(raw).resolve()
    rc = check_target(target, sid, cwd, is_subagent)
    if rc == 0:
        _, st = state_at(target)
        if not st:
            _, st = active_state(anchor=target, session_id=sid, fallback_single=True)
        tr0 = Path(str((st or {}).get("task_root") or ""))
        in_scope = bool(st) and (
            bool(st.get("active"))
            or (tr0.is_dir() and is_under(target, tr0.resolve())))
        if in_scope:
            remember_prewrite(target, sid, tool)
    return rc


if __name__ == "__main__":
    sys.exit(main())
# F3 写入保护与台账：2026-12-14 定稿
