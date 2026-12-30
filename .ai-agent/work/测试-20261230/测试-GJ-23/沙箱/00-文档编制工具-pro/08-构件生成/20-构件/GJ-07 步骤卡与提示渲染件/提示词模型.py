#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置判定：任务分类、指南识别、开工确认卡、会话待确认与入口预检。

本模块只做纯判定与读，不写工作项状态；由 06-提示词前置 钩子调用。
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    atomic_write_text, find_entry_file, manifest_path_for_binding, parse_tables,
    read_text, run_checks, sha8,
)
import 判据摘录  # noqa: E402
from 路径登记 import path_of, rel_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]


def _prompt_ledger() -> Path:
    return ROOT / ".ai-agent" / "work" / ".运行态" / "提示词事件.jsonl"


def record_prompt(data: dict) -> None:
    """把带「豁免」字样的用户提示词记成事件；只有肯定语气的才标为请求。

    这份台账只由本钩子写，AI 不得直写；37 号登记豁免时凭此核对原话。
    """
    prompt = str(data.get("prompt") or "")
    if "豁免" not in prompt:
        return
    neg = bool(re.search(
        r"(不要|禁止|杜绝|不许|不得|别再|不能|勿)[^。；\n]{0,12}豁免",
        prompt))
    pos = (not neg) and bool(re.search(
        r"(要求|批准|同意|允许|这次|本轮|可以|走|给|准)[^。；\n]{0,12}豁免",
        prompt))
    ts = datetime.now()
    rec = {
        "event": "prompt",
        "ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "session_id": str(data.get("session_id") or ""),
        "nonce": hashlib.sha256(
            (prompt + str(data.get("session_id") or "") + ts.isoformat()).encode("utf-8")
        ).hexdigest()[:8],
        "prompt_sha": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "prompt": prompt,
        "exemption_requested": pos,
    }
    p = _prompt_ledger()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        return


TOOL = Path(__file__).resolve().parents[1] / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"

AUTHORING_SKILLS = re.compile(r"/(?:doc-authoring|next-chapter)\b")
WRITE_VERB = r"(?<![填书描抄默])写"
AUTHORING_VERBS = re.compile(
    r"(编制|撰写|新编|重写|改写|修订|起草|编写|写一份|写份|" + WRITE_VERB + ")")
DOC_TARGET = re.compile(
    r"(\.md\b|00-文档编制工具|报告|书稿|教材|手册|规范|文档|skill|"
    r"第[一二三四五六七八九十\d]+章|这份文档|该文档)")
QUESTION = re.compile(r"(分析|解释|为什么|是什么|怎么理解|讨论|评估|看看|判断)")
DISCUSS = re.compile(r"(先记着|后续再处理|这个问题|怎么办|有的[\s\S]{0,30}有的|是不是|能不能)")
# 问「怎么没有提示」「要不要改设置」这类元问题是讨论，不是编制任务。
META_Q = re.compile(
    r"(提示|确认卡|开工确认|入口预检|钩子|脚本|设置)")
META_ASK = re.compile(
    r"(怎么|为什么|为何|怎么没有|没有提示|是不是|是否|有没有|怎么办)")

# 提示词是否在要求「按作业指南编制文档」，2026-12-22 用户定归主模型判语义，钩子与拟案都不拿它拦截；
# 这条正则只作句式提示留档，不是启用门槛；「依据、使用、按照作业指南」等类似说法同义。
EXPLICIT_GUIDE_TRIGGER = re.compile(
    r"(?:依据|根据|按照|遵照|参照|依照|按|照|依)\s*"
    r"(?:00\s*号\s*|00-)?[《【]?\s*(?:文档编制)?作业指南(?:\.md)?\s*[》】]?"
    r"[，,]?\s*(?:的要求|要求|规定)?\s*"
    r"[^，。；\n]{0,20}?"
    r"(?:来|去|严格|逐条|按要求)?\s*"
    r"(?:编制(?!手册|指南)|撰写|新编|重写|改写|修订|起草|编写)"
)
# 兼容旧名：旧宽口径只留作历史引用，判任务一律走 EXPLICIT_GUIDE_TRIGGER。
REF_GUIDE = EXPLICIT_GUIDE_TRIGGER
REF_GUIDE_VERB = (
    r"(?:编制(?!手册|指南)|撰写|新编|重写|改写|修订|起草|编写(?!手册|指南)"
    r"|写一份|写份|" + WRITE_VERB + ")")
REF_GUIDE_SPAN = re.compile(
    r"(?:依据|根据|按照|遵照|参照|依照|按|照|依)\s*"
    r"([^，。；\n]{1,80}?)(?=" + REF_GUIDE_VERB + r"|[，。；\n]|$)")
DOC_SPAN = re.compile(
    r"(?:重写|改写|修订|编制|撰写|新编|起草|编写|写一份|写份|" + WRITE_VERB + r")\s*"
    r"([^，。；\n]{1,80})")
CONTEXT_BLOCK = re.compile(
    r"<(ide_opened_file|ide_selection|system-reminder)>[\s\S]*?</\1>")
# 后台任务完成通知、子代理消息与钩子回注不是用户开口，不得当编制任务判。
NON_USER_NOTICE = re.compile(
    r"<task-notification>|SYSTEM NOTIFICATION - NOT USER INPUT"
    r"|Another Claude session sent a message:"
    r"|UserPromptSubmit hook additional context:"
    r"|This is an automated background-task event")

PENDING = ROOT / ".ai-agent" / "work" / ".运行态" / "开工确认.json"
ANALYSIS_PENDING = ROOT / ".ai-agent" / "work" / ".运行态" / "待拟案.json"
WORKSPACE_BASELINE = ROOT / ".ai-agent" / "work" / ".运行态" / "工作区基线.json"
APPROVED_LIST = ROOT / ".ai-agent" / "work" / ".运行态" / "批准清单.json"
MECHANISM_STATE = ROOT / ".ai-agent" / "work" / ".运行态" / "机制启用.json"

# 指南名称词到手册文件的映射；编号写法另由目录扫描解析。
GUIDE_ALIASES = (
    (re.compile(r"作业指南(?!概要设计)|文档编制作业指南|00\s*号"), "00", "guide"),
    (re.compile(r"路由说明|路由"), "01", "guide"),
    (re.compile(r"通用模型|文档编制通用模型"), "05", "guide"),
    (re.compile(r"概要设计"), "00", "fascicle"),
    (re.compile(r"分层与调用接口"), "04", "guide"),
)
FASCICLE_REF = re.compile(r"(?<!\d)(\d{2})\s*号\s*概要设计")

AFFIRM = re.compile(r"^(是|好|好的|可以|同意|开工|确认|行|开始|开始改|ok|OK)[。！!，,\s]*$")
DENY = re.compile(r"^(不是|不|取消|不开工|暂不|先不|否)[。！!，,\s]*$")
DOC_RE = re.compile(r"[\w\-./一-鿿]+\.md")

SEVEN = (
    ("七样参数", (r"七样参数", r"所写文档[\s\S]{0,80}上位依据")),
    ("阶段产出表", (r"阶段产出",)),
    ("依据登记", (r"依据登记",)),
    ("等级登记", (r"等级登记", r"质量等级")),
    ("风险登记", (r"风险登记", r"风险级")),
    ("停点清单", (r"停点清单",)),
    ("清单冻结回执", (r"冻结",)),
)


def read_pending() -> dict | None:
    try:
        rec = json.loads(PENDING.read_text(encoding="utf-8"))
    except Exception:
        return None
    return rec if isinstance(rec, dict) else None


def write_pending(rec: dict) -> None:
    try:
        atomic_write_text(PENDING, json.dumps(rec, ensure_ascii=False, indent=2))
    except Exception:
        return


def clear_pending() -> None:
    try:
        PENDING.unlink()
    except Exception:
        return


def write_analysis_pending(data: dict) -> None:
    """记下待主模型语义分析的这一句原话，供 批次管理 拟案 读取。"""
    rec = {
        "session_id": str(data.get("session_id") or ""),
        "prompt": str(data.get("prompt") or ""),
        "cwd": str(data.get("cwd") or ""),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        ANALYSIS_PENDING.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(ANALYSIS_PENDING, json.dumps(rec, ensure_ascii=False, indent=2))
    except Exception:
        return


def read_analysis_pending() -> dict | None:
    try:
        rec = json.loads(ANALYSIS_PENDING.read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) else None
    except Exception:
        return None


def clear_analysis_pending() -> None:
    try:
        ANALYSIS_PENDING.unlink()
    except Exception:
        return


def workspace_snapshot() -> dict:
    """当前工作区里未提交改动与新件的指纹简表，供收工对账。"""
    out: dict[str, str] = {}
    try:
        r = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain", "-uall"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except Exception:
        return out
    for line in (r.stdout or "").splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        p = Path(path)
        p = p if p.is_absolute() else ROOT / p
        if p.is_file():
            try:
                out[str(p.resolve().relative_to(ROOT)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            except Exception:
                out[path] = ""
        else:
            out[path] = "missing"
    return out


def write_workspace_baseline(session_id: str = "") -> None:
    try:
        WORKSPACE_BASELINE.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(WORKSPACE_BASELINE, json.dumps(
            {"session_id": str(session_id or ""),
             "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             "files": workspace_snapshot()},
            ensure_ascii=False, indent=2))
    except Exception:
        return


def read_workspace_baseline() -> dict:
    try:
        rec = json.loads(WORKSPACE_BASELINE.read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) else {}
    except Exception:
        return {}


def read_approved_list() -> dict:
    try:
        rec = json.loads(APPROVED_LIST.read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) else {}
    except Exception:
        return {}


def write_mechanism_state(session_id: str = "", prompt: str = "") -> dict:
    """记下本会话已由拟案登记启用本机制：主模型判语义提出，拟案写入，用户答「是」才开工。"""
    rec = {
        "session_id": str(session_id or ""),
        "prompt_sha": hashlib.sha256(str(prompt or "").encode("utf-8")).hexdigest()[:16],
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        MECHANISM_STATE.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(MECHANISM_STATE, json.dumps(rec, ensure_ascii=False, indent=2))
    except Exception:
        return {}
    return rec


def read_mechanism_state() -> dict:
    try:
        rec = json.loads(MECHANISM_STATE.read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) else {}
    except Exception:
        return {}


def clear_mechanism_state() -> None:
    try:
        MECHANISM_STATE.unlink()
    except Exception:
        return


def mechanism_enabled(session_id: str) -> bool:
    """本机制在拟案登记后、只对该会话启用；用户答「不是」或换会话即清，不设时间限制。"""
    rec = read_mechanism_state()
    return bool(rec) and str(rec.get("session_id") or "") == str(session_id or "")


def is_guide_authoring_trigger(prompt: str) -> bool:
    """旧句式提示：仅作启发，不作启用门槛；判语义归主模型（2026-12-22 用户定）。"""
    return bool(EXPLICIT_GUIDE_TRIGGER.search(clean_prompt(prompt)))


def write_approved_list(files: list, nonce: str = "") -> dict:
    rec = {
        "files": [str(f) for f in files],
        "nonce": str(nonce),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        APPROVED_LIST.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(APPROVED_LIST, json.dumps(rec, ensure_ascii=False, indent=2))
    except Exception:
        return {}
    return rec


def clean_prompt(prompt: str) -> str:
    """去掉 IDE 注入的已打开文件与选区块，只留用户这句话。"""
    return CONTEXT_BLOCK.sub("", prompt).strip()


def manual_catalog() -> tuple[dict[str, tuple[str, str, Path]], dict[str, tuple[str, str, Path]]]:
    """从冻结手册目录按两位编号建两张表：规定表收分册层以外各层，分册表收分册层。

    返回 (规定表, 分册表)，每项为相对路径、显示名与路径，不读设计正本。
    """
    guides: dict[str, tuple[str, str, Path]] = {}
    fascicles: dict[str, tuple[str, str, Path]] = {}
    for rec in 判据摘录.manual_catalog_records():
        num = str(rec.get("num") or "").strip()
        rel = str(rec.get("path") or "").strip()
        name = str(rec.get("name") or "").strip()
        layer = str(rec.get("layer") or "").strip()
        if not num or not rel:
            continue
        types_layer = Path(rel_path("design.types_dir")).name
        if not layer and ("/" + types_layer + "/") in ("/" + rel.replace("\\", "/")):
            layer = types_layer
        target = fascicles if layer == types_layer else guides
        target[num] = (rel, name or f"{num} 号《{Path(rel).stem}》", Path(rel))
    return guides, fascicles


def _rel_key(raw) -> str:
    s = str(raw or "").replace("\\", "/").strip()
    if not s:
        return ""
    p = Path(s)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(ROOT.resolve()).as_posix()
        except Exception:
            return s
    return s.lstrip("./")


def resolve_manual(text: str,
                   guides: dict[str, tuple[str, str, Path]],
                   fascicles: dict[str, tuple[str, str, Path]] | None = None
                   ) -> tuple[str, str] | None:
    """把一句话里的手册引用解析到文件：先看 .md 路径与「NN 号概要设计」，再看编号、题名与别名。"""
    fascicles = fascicles or {}
    for m in re.finditer(r"[\w\-./一-鿿]+\.md", text):
        raw = m.group(0)
        key = _rel_key(raw)
        for table in (guides, fascicles):
            for rel, name, _mp in table.values():
                if _rel_key(rel) == key:
                    return rel, name
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT / raw
        if p.is_file():
            try:
                return p.resolve().relative_to(ROOT.resolve()).as_posix(), raw
            except ValueError:
                return str(p.resolve()), raw
    m = FASCICLE_REF.search(text)
    if m and m.group(1) in fascicles:
        return fascicles[m.group(1)][0], fascicles[m.group(1)][1]
    for m in re.finditer(r"(?<!\d)(\d{2})(?!\d)", text):
        num = m.group(1)
        if num in guides:
            return guides[num][0], guides[num][1]
    for table in (guides, fascicles):
        for rel, name, mp in table.values():
            title = mp.stem.split("-", 1)[1] if "-" in mp.stem else mp.stem
            if title and title in text:
                return rel, name
    for pat, num, kind in GUIDE_ALIASES:
        if pat.search(text):
            table = fascicles if kind == "fascicle" else guides
            if num in table:
                return table[num][0], table[num][1]
    return None


def resolve_doc_file(text: str,
                     guides: dict[str, tuple[str, str, Path]],
                     fascicles: dict[str, tuple[str, str, Path]] | None = None
                     ) -> tuple[str, str] | None:
    """把文档指称解析成已有手册文件；只认手册名或编号，不把报告类型当文件。"""
    fascicles = fascicles or {}
    if ("手册" not in text and "指南" not in text
            and not re.search(r"(?<!\d)\d{2}\s*号", text)):
        return None
    for m in re.finditer(r"[\w\-./一-鿿]+\.md", text):
        raw = m.group(0)
        key = _rel_key(raw)
        for table in (guides, fascicles):
            for rel, _name, mp in table.values():
                if _rel_key(rel) == key:
                    return str((ROOT / mp).resolve()), rel
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT / raw
        if p.is_file():
            return str(p.resolve()), raw
    m = FASCICLE_REF.search(text)
    if m and m.group(1) in fascicles:
        rel, _name, p = fascicles[m.group(1)]
        return str(p.resolve()), rel
    for m in re.finditer(r"(?<!\d)(\d{2})(?!\d)", text):
        num = m.group(1)
        if num in guides:
            rel, _name, p = guides[num]
            return str(p.resolve()), rel
    for table in (guides, fascicles):
        for rel, _name, mp in table.values():
            title = mp.stem.split("-", 1)[1] if "-" in mp.stem else mp.stem
            if title and title in text:
                return str(mp.resolve()), rel
    for pat, num, kind in GUIDE_ALIASES:
        if pat.search(text):
            table = fascicles if kind == "fascicle" else guides
            if num in table:
                rel, _name, p = table[num]
                return str(p.resolve()), rel
    return None


def infer_guide(prompt: str) -> tuple[str, str]:
    text = clean_prompt(prompt)
    guides, fascicles = manual_catalog()
    m = REF_GUIDE_SPAN.search(text)
    if m:
        got = resolve_manual(m.group(1), guides, fascicles)
        if got:
            return got
        raw = m.group(1).strip()
        if raw:
            return "", f"{raw}（未对应到文件）"
    # 没写「依据」时，把正在被编写的手册从取指南的文本里摘掉，
    # 免得把「重写 14 号手册」里的 14 当成指南。
    fallback = text
    dm = DOC_SPAN.search(text)
    if dm and resolve_doc_file(dm.group(1), guides, fascicles):
        fallback = text[:dm.start(1)] + " " + text[dm.end(1):]
    got = resolve_manual(fallback, guides, fascicles)
    if got:
        return got
    return "", "未定"


def infer_doc(prompt: str, cwd: Path) -> tuple[str, str]:
    text = clean_prompt(prompt)
    guides, fascicles = manual_catalog()
    for m in DOC_SPAN.finditer(text):
        got = resolve_doc_file(m.group(1), guides, fascicles)
        if got:
            return got
    for m in DOC_SPAN.finditer(text):
        d = DOC_RE.search(m.group(1))
        if d:
            raw = d.group(0)
            p = Path(raw)
            if not p.is_absolute():
                p = cwd / raw
            return (str(p.resolve()) if p.is_file() else raw), raw
    d = DOC_RE.search(text)
    if d:
        raw = d.group(0)
        p = Path(raw)
        if not p.is_absolute():
            p = cwd / raw
        return (str(p.resolve()) if p.is_file() else raw), raw
    return "", ""


def entry_file(task_root: Path) -> Path | None:
    return find_entry_file(task_root)


SEVEN_NAMES = ("七样参数", "阶段产出表", "依据登记", "等级登记", "风险登记",
               "停点清单", "步骤清单冻结回执")
SEVEN_PARAMS = ("所写文档", "上位依据", "原料", "结构模板", "角色", "特有判据", "裁剪")
_PLACEHOLDER_VALS = {"", "—", "-", "无", "待填", "待补", "未填", "TBD", "TODO"}


def _sp_section(text: str, name: str) -> str:
    """按标题取一节；标题含项目名，到同级或更高级标题止。"""
    lines = text.splitlines()
    start, level = None, 0
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.*)$", line.strip())
        if m and name in m.group(2):
            start, level = i, len(m.group(1))
            break
    if start is None:
        return ""
    end = len(lines)
    for j in range(start + 1, len(lines)):
        m = re.match(r"^(#{1,4})\s+", lines[j].strip())
        if m and len(m.group(1)) <= level:
            end = j
            break
    return "\n".join(lines[start + 1:end])


def _sp_has_rows(tables: list[dict]) -> bool:
    return any(any(str(c).strip() for c in cells)
               for t in tables for _, cells in (t.get("rows") or []))


def _sp_kv(tables: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    for t in tables:
        for _, cells in t.get("rows") or []:
            if len(cells) >= 2:
                k = str(cells[0]).strip().strip("*").strip()
                v = str(cells[1]).strip().strip("*").strip()
                if k and k not in out:
                    out[k] = v
    return out


def _filled(v, allow_wu: bool = False) -> bool:
    s = str(v if v is not None else "").strip()
    if allow_wu and s == "无":
        return True
    if not s or s in _PLACEHOLDER_VALS:
        return False
    return not any(w in s for w in ("待填", "待补", "待签", "TBD", "TODO"))


def _sp_has_col(tables: list[dict], *want: str) -> bool:
    for t in tables:
        hdr = [str(h).strip() for h in (t.get("header") or [])]
        if all(any(w in h for h in hdr) for w in want):
            if any(any(str(c).strip() for c in cells) for _, cells in (t.get("rows") or [])):
                return True
    return False


def _seven_item_ok(name: str, section: str, tables: list[dict], kv: dict[str, str]) -> bool:
    if not section or not _sp_has_rows(tables):
        return False
    if name == "七样参数":
        return all(_filled(kv.get(k), allow_wu=True) for k in SEVEN_PARAMS)
    if name == "阶段产出表":
        return _sp_has_col(tables, "阶段")
    if name == "依据登记":
        for t in tables:
            hdr = [str(h).strip() for h in (t.get("header") or [])]
            if not any("指纹" in h for h in hdr):
                continue
            if not any(("文件" in h or "路径" in h) for h in hdr):
                continue
            for _, cells in t.get("rows") or []:
                if any(re.fullmatch(r"[0-9a-fA-F]{8}", str(c).strip().strip("`"))
                       for c in cells):
                    return True
        return False
    if name == "等级登记":
        return _filled(kv.get("质量等级") or kv.get("等级")) and _filled(kv.get("确认人"))
    if name == "风险登记":
        return _filled(kv.get("风险级")) and _filled(kv.get("确认人"))
    if name == "停点清单":
        return _sp_has_col(tables, "位置", "停点判定")
    if name == "步骤清单冻结回执":
        return _filled(kv.get("确认人")) and _filled(kv.get("确认日期") or kv.get("清单指纹"))
    return True


def check_seven(task_root: Path) -> list[str]:
    """七件结构核：表A-1 七行俱在且非空，各节表齐且关键字段有实值。"""
    p = entry_file(task_root)
    if p is None:
        return list(SEVEN_NAMES)
    text = read_text(p)
    a1 = None
    for t in parse_tables(text):
        hdr = [str(h).strip() for h in (t.get("header") or [])]
        if "栏目" in hdr and "填写内容" in hdr:
            a1 = t
            break
    if a1 is None:
        return list(SEVEN_NAMES)
    a1map: dict[str, str] = {}
    for _, cells in a1.get("rows") or []:
        if len(cells) >= 2 and str(cells[0]).strip():
            a1map[str(cells[0]).strip()] = str(cells[1]).strip()
    missing: list[str] = []
    for name in SEVEN_NAMES:
        val = a1map.get(name, "")
        if not _filled(val):
            missing.append(name)
            continue
        section = _sp_section(text, name)
        tables = parse_tables(section) if section else []
        kv = _sp_kv(tables)
        if not _seven_item_ok(name, section, tables, kv):
            missing.append(name)
    return missing



BIND_DIR = path_of("binding.dir")


def infer_binding(text: str):
    """按类型绑定目录索引找类型绑定；支持「类型为 X」与类型名/路由行包含匹配。

    用户口语里常把类型说成「问题与方案类报告」，把修饰词「类」「报告」「文档」「手册」「指南」去掉后
    与路由行、类型名比对，免得因为多一个「类」字落到「其他」。
    """
    def _norm(s: str) -> str:
        return re.sub(r"[类报告文档手册指南\s]", "", str(s or ""))

    m = re.search(r"类型\s*(?:为|是|[:：])\s*([^，。；\s]+)", text or "")
    want = m.group(1).strip() if m else ""
    if not BIND_DIR.is_dir():
        return None
    for p in sorted(BIND_DIR.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        route = d.get("route") or {}
        hay = " ".join(str(route.get(k) or "") for k in ("row", "type_name", "variant")) + " " + str(d.get("binding_id") or "")
        if want and (want in hay or (_norm(want) and _norm(want) in _norm(hay))):
            return d, p
        if not want and any(
            str(route.get(k) or "")
            and (str(route.get(k)) in (text or "")
                 or (_norm(route.get(k)) and _norm(route.get(k)) in _norm(text or "")))
            for k in ("row", "type_name")
        ):
            return d, p
    return None


def list_binding_ids() -> list[str]:
    """列出现行类型绑定 id，供主模型与提示词钩子说明可选类型。"""
    out = []
    if BIND_DIR.is_dir():
        for p in sorted(BIND_DIR.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            out.append(str(d.get("binding_id") or p.stem))
    return out


def resolve_binding_choice(spec: str):
    """按主模型给出的类型说法找绑定；不靠原话猜。空或「其他」返回 None。"""
    s = str(spec or "").strip()
    if s in ("无", "无绑定"):
        return None
    if not s or s == "其他":
        gb = None
        if BIND_DIR.is_dir():
            for p in sorted(BIND_DIR.glob("*.json")):
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if str((d.get("route") or {}).get("row") or "") == "其他":
                    gb = (d, p)
                    break
        return gb

    def _norm(x: str) -> str:
        return re.sub(r"[类报告文档手册指南\s]", "", str(x or ""))

    if not BIND_DIR.is_dir():
        raise ValueError("类型绑定目录不存在")
    exact, loose = [], []
    for p in sorted(BIND_DIR.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        route = d.get("route") or {}
        fields = [str(d.get("binding_id") or ""), p.stem,
                  str(route.get("row") or ""), str(route.get("type_name") or ""),
                  str(route.get("variant") or "")]
        if s in fields:
            exact.append((d, p))
        elif _norm(s) and any(_norm(s) == _norm(x) for x in fields if x):
            exact.append((d, p))
        elif _norm(s) and any(_norm(s) in _norm(x) for x in fields if x):
            loose.append((d, p))
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise ValueError("类型说法匹配多路：" + "、".join(d.get("binding_id", "") for d, _ in exact))
    if len(loose) == 1:
        return loose[0]
    if len(loose) > 1:
        raise ValueError("类型说法匹配多路：" + "、".join(d.get("binding_id", "") for d, _ in loose))
    raise ValueError("找不到类型绑定：" + s + "；可用：" + "、".join(list_binding_ids()))


def build_proposal(prompt: str, cwd: Path, data: dict) -> dict:
    text = clean_prompt(prompt)
    guide, gname = infer_guide(prompt)
    got = infer_binding(text)
    binding = {}
    route_row = "其他"
    if got:
        bdata, bp = got
        guide = 判据摘录.default_guide_rel()
        gname = "00 号《文档编制作业指南》"
        route = bdata.get("route") or {}
        route_row = str(route.get("row") or route.get("type_name") or "")
        binding = {
            "binding_id": str(bdata.get("binding_id") or ""),
            "binding_path": str(bp.relative_to(ROOT)).replace("\\", "/") if bp.is_relative_to(ROOT) else str(bp),
            "binding_fp": sha8(bp),
            "type_manual": str((bdata.get("manual") or {}).get("path") or ""),
            "variant": str(route.get("variant") or ""),
            "step_list_dir": str(bdata.get("step_list_dir") or ""),
        }
    elif not guide:
        # 类型不明按「其他」行办，配 09 号通用规定；每次编制都配一本规定。
        guide = 判据摘录.default_guide_rel()
        gname = "00 号《文档编制作业指南》"
        gb = resolve_binding_choice("其他")
        if gb:
            bdata, bp = gb
            route = bdata.get("route") or {}
            route_row = str(route.get("row") or route.get("type_name") or "其他")
            binding = {
                "binding_id": str(bdata.get("binding_id") or ""),
                "binding_path": str(bp.relative_to(ROOT)).replace("\\", "/") if bp.is_relative_to(ROOT) else str(bp),
                "binding_fp": sha8(bp),
                "type_manual": str((bdata.get("manual") or {}).get("path") or ""),
                "variant": str(route.get("variant") or ""),
                "step_list_dir": str(bdata.get("step_list_dir") or ""),
            }
    doc_abs, doc_show = infer_doc(prompt, cwd)
    m = re.search(r"(?:名称为|名称是|报告名[为是]?)\s*([^，。；\n]+)", text)
    if m:
        nm = m.group(1).strip()
        if not doc_show or doc_show in ("未定", ""):
            doc_show = nm + ".md"
            doc_abs = str(cwd / doc_show)
    level = next((x for x in ("优加", "优秀", "良好", "合格", "一般")
                  if x in text), "")
    if not level:
        if got and isinstance((got[0].get("overrides") or {}).get("level_default"), str):
            level = str(got[0]["overrides"]["level_default"])
        else:
            level = "良好"
    slug = Path(doc_show).stem if doc_show else "文档"
    day = datetime.now().strftime("%Y%m%d")
    root = ROOT / ".ai-agent" / "work" / f"{slug}-{day}"
    missing = check_seven(root)
    nonce = hashlib.sha256(
        (prompt + str(data.get("session_id") or "")).encode("utf-8")
    ).hexdigest()[:8]
    rec = {
        "session_id": str(data.get("session_id") or ""),
        "guide": guide,
        "guide_name": gname,
        "route_row": route_row,
        "binding": binding,
        "doc": doc_show,
        "doc_abs": doc_abs,
        "level": level,
        "task_root": str(root),
        "batch": f"{slug}-{day}",
        "profile": "doc-authoring",
        "missing": missing,
        "nonce": nonce,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return rec


def emit_to_user_and_context(text: str, note: str = "") -> None:
    """同一份提示既给用户看（systemMessage），也进模型上下文（additionalContext）。

    note 只进模型上下文。给模型的指令不挪到用户那份里，免得两处混写。
    """
    context = text + ("\n" + note if note else "")
    print(json.dumps({
        "systemMessage": text,
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        },
    }, ensure_ascii=False))


def confirmation_card(rec: dict) -> str:
    lines = ["入口预检：检测到依据指南编制文档的任务。",
             "是否严格按照作业指南编制文档？",
             f"主指南：{rec['guide_name']}",
             f"性质：{rec.get('kind') or '编制'}",
             f"路由行：{rec.get('route_row') or '其他'}",
             f"类型绑定：{((rec.get('binding') or {}).get('binding_id') or '无')}",
             f"文档：{rec['doc'] or '未定，请指明路径'}",
             f"等级：{rec['level']}",
             f"任务根：{rec['task_root']}",
             f"批次：{rec['batch']}"]
    if rec["missing"]:
        lines.append("七件：缺 " + "、".join(rec["missing"]))
        lines.append("补齐七件后回复「是」开工；回复「不是」取消；或直接说改哪一项。")
    else:
        lines.append("七件：齐")
        lines.append("回复「是」开工；回复「不是」取消；或直接说改哪一项。")
    return "\n".join(lines)


def _record_grade_basis(rec: dict, answer: str) -> bool:
    """优秀与优加：把确认人对确认卡的肯定答复登记为 等级与依据 实名确认。"""
    root = Path(str(rec.get("task_root") or ""))
    entry = entry_file(root)
    if entry is None or not entry.is_file():
        return False
    tool = (Path(__file__).resolve().parents[1]
            / "01-工作脚本" / "01-命令入口" / "02-批次管理.py")
    cmd = [sys.executable, str(tool), "确认",
           "--task-root", str(root), "--step-dir", str(entry.parent),
           "--confirmer", "用户", "--kind", "grade_basis",
           "--artifact", str(entry), "--answer", str(answer or "是"),
           "--note", f"开工确认卡肯定答复；拟保证级别 {rec.get('level', '')}"]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=60)
    except Exception:
        return False
    return cp.returncode == 0


def start_batch(rec: dict, answer: str = "") -> list[str]:
    if not rec.get("guide"):
        return ["入口预检：指南未定，未开工。"]
    doc = rec.get("doc_abs") or rec.get("doc")
    if not doc:
        return ["入口预检：文档未定，未开工。"]
    root = Path(rec["task_root"])
    binding = rec.get("binding") or {}
    route_row = str(rec.get("route_row") or "")
    manifest = None
    if binding.get("binding_path"):
        try:
            bpath = Path(binding["binding_path"])
            if not bpath.is_absolute():
                bpath = ROOT / bpath
            bdata = json.loads(bpath.read_text(encoding="utf-8"))
            manifest = manifest_path_for_binding(bdata)
        except Exception as exc:
            return [f"入口预检：类型绑定读不了或清单未合成（{exc}）"]
    else:
        manifest = root / "清单" / "执行清单.json"
        if not manifest.is_file():
            cands = sorted(root.glob("manifests/*.json"))
            manifest = cands[0] if cands else None
        if manifest is None and route_row == "其他":
            from 脚本底座 import step_list_dir
            g00_rel = 判据摘录.default_guide_rel()
            g00 = ROOT / g00_rel if g00_rel else None
            if g00 is not None:
                for name in (path_of("steplist.general").name,):
                    cand = step_list_dir(g00) / name
                    if cand.is_file():
                        manifest = cand
                        break
    if manifest is None or not Path(manifest).is_file():
        return ["入口预检：清单未冻结，未开工。先按 00 号 5.2 解析并冻结清单。"]
    if (str(rec.get("level") or "").strip() in ("优秀", "优加")
            and str(rec.get("kind") or "") != "维护"):
        if not _record_grade_basis(rec, answer):
            return ["入口预检：等级与依据实名确认未登记，未开工。"]
    tool = (Path(__file__).resolve().parents[1]
            / "01-工作脚本" / "01-命令入口" / "02-批次管理.py")
    profile = rec.get("profile") or "doc-authoring"
    mdata: dict = {}
    try:
        mdata = json.loads(Path(manifest).read_text(encoding="utf-8"))
        if mdata.get("profile"):
            profile = str(mdata["profile"])
    except Exception:
        pass
    cmd = [sys.executable, str(tool), "开工",
           "--guide", str(ROOT / rec["guide"]),
           "--route-row", route_row or "其他",
           "--profile", profile,
           "--batch", rec["batch"],
           "--task-root", str(root),
           "--output", str(doc),
           "--manifest", str(manifest),
           "--confirmer", "用户"]
    if binding.get("binding_path"):
        cmd[cmd.index("--route-row") + 1:cmd.index("--route-row") + 2] = [route_row or "绑定"]
        cmd += ["--binding", str(ROOT / binding["binding_path"]) if not Path(binding["binding_path"]).is_absolute() else str(binding["binding_path"])]
    if str(mdata.get("model_version") or "") == "4.0":
        cmd.append("--force")
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    except Exception as exc:
        return [f"入口预检：批次开工未跑（{exc}）"]
    out = (cp.stdout or cp.stderr or "").strip().splitlines()
    status = "开工成功" if cp.returncode == 0 else f"开工失败（退出 {cp.returncode}）"
    return [f"入口预检：{status}"] + ["  " + x for x in out[-12:]]


def classify(prompt: str, root: Path | None) -> str:
    """判这一条提示词是否触发本机制。有活动批次即活动任务。"""
    if root:
        return "active"
    text = clean_prompt(prompt)
    if is_guide_authoring_trigger(prompt):
        return "new"
    if AUTHORING_SKILLS.search(text):
        return "new"
    return "none"


def precheck_active(root: Path, st: dict, step_id: str) -> list[str]:
    """活动批次：跑五查；有承重句表与成品时，再跑 证据核对 承重句签收。"""
    lines: list[str] = []
    step_dir = Path(str(st.get("step_dir") or root))
    cp = run_checks(str(step_dir), mode="strict", ledger=False,
                    batch=str(st.get("batch") or ""),
                    profile=str(st.get("profile") or "doc-authoring"),
                    timeout=10)
    if cp.returncode == 0:
        lines.append("入口预检：五查通过")
    else:
        lines.append(f"入口预检：五查失败（退出 {cp.returncode}）")
        out = (cp.stdout or cp.stderr or "").strip().splitlines()
        lines += ["  " + x for x in out[-10:]]

    table = None
    for cand in (step_dir / "承重句表.md", root / "承重句表.md"):
        if cand.is_file():
            table = cand
            break
    if table is None:
        table = next(iter(step_dir.rglob("承重句表.md")), None)
    doc = Path(str(st.get("document") or st.get("doc") or st.get("output") or ""))
    if not doc.is_absolute():
        doc = root / doc
    if table and doc.is_file() and TOOL.is_file():
        try:
            cp2 = subprocess.run(
                [sys.executable, str(TOOL), "承重句签收", "--table", str(table), "--doc", str(doc)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=10)
            if cp2.returncode == 0:
                lines.append("入口预检：承重句签收通过")
            else:
                lines.append(f"入口预检：承重句签收失败（退出 {cp2.returncode}）")
                out = (cp2.stdout or cp2.stderr or "").strip().splitlines()
                lines += ["  " + x for x in out[-10:]]
        except Exception as exc:
            lines.append(f"入口预检：承重句签收未跑（{exc}）")
    return lines


def task_root_from(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if (anc / "批次状态.json").is_file():
            return anc
    return None

