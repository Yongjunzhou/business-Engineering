#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账读写：九类台账的承载文件、追加写入、哈希链校验、按文档阶段步骤检索与断点回读。

台账只追加、带哈希链，写入走 脚本底座.Ledger（经 IF-37 取 GJ-36 公共底座程序）。
读取时每条记录带 `_file` 与 `_line` 两个定位字段，证据位置写成「文件:行号」。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import Ledger, read_json_file  # noqa: E402

PROCESS_RECORD_CLASSES = {
    "读据": "研读记录 D-5-1 与 取证事件.jsonl 的 read 事件",
    "产出": "步目录产出文件，按 发布回执.jsonl 的 document 与 fp 登记",
    "生成说明": "生成说明 D-5-2",
    "回执": "审查回执 D-5-3、执行单回执、读者回执 D-3-1-13 与 过程末审核回执 D-5-14",
    "修改处置表": "生成说明 D-5-2 的修改处置表分节或 过程末修改处置表",
    "确认事件": "确认事件.jsonl",
}

LEDGER_CLASSES = {
    "审查台账": ["审查台账.jsonl"],
    "子代理台账": ["子代理台账.jsonl"],
    "运行台账": ["五查运行台账.jsonl", "构件生成运行台账.jsonl"],
    "取证事件": ["取证事件.jsonl"],
    "快照索引": ["快照索引.jsonl"],
    "文档登记": ["文档登记.jsonl", "提交历史.jsonl"],
    "文件指纹登记": ["发布回执.jsonl"],
    "钩子记录": ["取证事件.jsonl", "提示词事件.jsonl"],
    "授权事件台账": ["确认事件.jsonl", "停点台账.jsonl", "红牌台账.jsonl"],
}

REQUIRED_FIELDS = {
    "审查台账.jsonl": ("event", "step", "receipt_fp", "ts"),
    "子代理台账.jsonl": ("event", "agent_id", "ts"),
    "五查运行台账.jsonl": ("event",),
    "构件生成运行台账.jsonl": ("记录编号", "时刻", "事项", "结果", "操作角色"),
    "取证事件.jsonl": ("event", "ts"),
    "快照索引.jsonl": ("event", "document", "fp", "snapshot", "ts"),
    "文档登记.jsonl": ("event", "document", "version", "ts"),
    "提交历史.jsonl": ("event", "document", "ts"),
    "发布回执.jsonl": ("event", "document", "fp", "版本号", "发布包哈希", "发布人", "发布时刻"),
    "确认事件.jsonl": ("event", "confirmer", "nonce", "answer", "artifact_fp", "ts"),
    "停点台账.jsonl": ("event",),
    "红牌台账.jsonl": ("event",),
    "提示词事件.jsonl": ("event",),
}


PROCESS_CLASS_FILES = {
    "确认事件": "确认事件.jsonl",
}


def files_of(cls: str) -> list[str]:
    """类别名到承载文件的映射：九类台账名、过程记录类名与带后缀文件名。"""
    if cls in LEDGER_CLASSES:
        return list(LEDGER_CLASSES[cls])
    if cls in PROCESS_CLASS_FILES:
        return [PROCESS_CLASS_FILES[cls]]
    if cls in REQUIRED_FIELDS:
        return [cls]
    raise KeyError(f"未知台账类别：{cls}")


def _read_file(path: Path, file_name: str, cls: str = "") -> list[dict]:
    if not path.is_file():
        return []
    out: list[dict] = []
    for ln, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        s = raw.strip()
        if not s:
            continue
        try:
            rec = json.loads(s)
        except Exception:
            rec = {"_bad_json": s[:80]}
        if not isinstance(rec, dict):
            rec = {"_value": rec}
        rec["_file"] = file_name
        rec["_line"] = ln
        if cls:
            rec["_class"] = cls
        out.append(rec)
    return out


def read_class(task_root, cls: str) -> list[dict]:
    """读一类台账的全部记录，逐条带 _file、_line 与 _class。"""
    root = Path(task_root)
    out: list[dict] = []
    for name in files_of(cls):
        out.extend(_read_file(root / name, name, cls))
    return out


def append_record(task_root, cls: str, record: dict, file_name: str = "") -> dict:
    """按类追加一条记录。文件按类别首件或 file_name；缺必备字段即拒；任务根不存在即拒。"""
    root = Path(task_root)
    if not root.is_dir():
        raise FileNotFoundError(f"写入失败：任务根不存在：{root}")
    name = file_name or files_of(cls)[0]
    need = REQUIRED_FIELDS.get(name, ("event",))
    missing = [k for k in need if not str(record.get(k) or "").strip()]
    if missing:
        raise ValueError(f"{name} 缺必备字段：" + "、".join(missing))
    out = dict(record)
    out.setdefault("ts", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return Ledger(root / name).append(out)


def verify(task_root, cls: str) -> list[tuple[str, int, str]]:
    """校验一类台账的哈希链，返回 (文件, 行号, 错型) 清单；空表示链完整。"""
    root = Path(task_root)
    errs: list[tuple[str, int, str]] = []
    for name in files_of(cls):
        p = root / name
        if not p.is_file():
            continue
        for lineno, kind in Ledger(p).verify():
            errs.append((name, int(lineno), str(kind)))
    return errs


def locate(rec: dict) -> str:
    """记录的证据位置：文件路径与行段。"""
    return f"{rec.get('_file', '')}:{rec.get('_line', '')}"


def index_records(task_root, cls: str, document: str = "", stage: str = "",
                  step: str = "", item: str = "") -> list[dict]:
    """按文档、阶段、步骤、条目检索一类台账；空项不作限制，命中逐条带定位。"""
    terms = [str(x).strip() for x in (document, stage, step, item) if str(x).strip()]
    hits: list[dict] = []
    for rec in read_class(task_root, cls):
        text = json.dumps(rec, ensure_ascii=False, sort_keys=True)
        if all(t in text for t in terms):
            hits.append(rec)
    return hits


def resume_point(task_root) -> dict:
    """断点回读：从批次状态与工作项状态取当前步、步目录、工作项与最近事件。"""
    root = Path(task_root)
    st = read_json_file(root / "批次状态.json")
    ws = read_json_file(root / "工作项状态.json")
    focus = str(ws.get("focus") or st.get("work_item") or "")
    rec = (ws.get("work_items") or {}).get(focus) or {}
    events = rec.get("events") or []
    last = events[-1] if events else {}
    return {
        "current_step": str(st.get("current_step") or ""),
        "step_dir": str(st.get("step_dir") or ""),
        "work_item": focus,
        "status": str(rec.get("status") or ("active" if st.get("active") else "")),
        "last_event": str(last.get("event") or ""),
        "last_event_ts": str(last.get("ts") or ""),
    }
