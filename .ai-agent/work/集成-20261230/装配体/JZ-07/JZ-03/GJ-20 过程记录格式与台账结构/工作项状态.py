#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项状态：四对象里的工作项、焦点与状态迁移。

状态文件放任务根 `工作项状态.json`；只由 批次管理 等脚本写，AI 不直写。
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
import sys

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import atomic_write_text  # noqa: E402


def state_path(task_root) -> Path:
    return Path(task_root) / "工作项状态.json"


def read_state(task_root) -> dict:
    p = state_path(task_root)
    if not p.is_file():
        return {"work_items": {}, "focus": ""}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"work_items": {}, "focus": ""}
    data.setdefault("work_items", {})
    data.setdefault("focus", "")
    return data


def write_state(task_root, data: dict) -> None:
    atomic_write_text(state_path(task_root),
                      json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def new_work_item(task_root, work_item: str, document: str, mode: str,
                  batch: str, session: str) -> dict:
    data = read_state(task_root)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec = {
        "work_item": work_item,
        "document": document,
        "mode": mode,
        "batch": batch,
        "status": "active",
        "author_session": session,
        "source_session": session,
        "execution_session": session,
        "focus": True,
        "created_at": now,
        "segment_auth": None,
        "events": [{"event": "open", "mode": mode, "session": session, "ts": now}],
    }
    data["work_items"][work_item] = rec
    data["focus"] = work_item
    write_state(task_root, data)
    return rec


def set_focus(task_root, work_item: str, session: str = "") -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return False
    for item in data["work_items"].values():
        item["focus"] = False
    rec["focus"] = True
    rec.setdefault("events", []).append({
        "event": "focus", "session": session,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    data["focus"] = work_item
    write_state(task_root, data)
    return True


def handoff(task_root, work_item: str, new_session: str, confirmer: str, reason: str) -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return False
    rec["execution_session"] = new_session
    rec["focus"] = True
    rec["status"] = "active"
    rec.setdefault("events", []).append({
        "event": "handoff", "session": new_session,
        "confirmer": confirmer, "reason": reason,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    data["focus"] = work_item
    write_state(task_root, data)
    return True


def pause(task_root, work_item: str, confirmer: str, reason: str = "") -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return False
    rec["status"] = "paused"
    rec["focus"] = False
    rec.setdefault("events", []).append({
        "event": "pause",
        "confirmer": confirmer,
        "reason": reason,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    if data.get("focus") == work_item:
        data["focus"] = ""
    write_state(task_root, data)
    return True


def close(task_root, work_item: str, session: str = "") -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return False
    rec["status"] = "completed"
    rec["focus"] = False
    rec.setdefault("events", []).append({
        "event": "close", "session": session,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    if data.get("focus") == work_item:
        data["focus"] = ""
    write_state(task_root, data)
    return True


def complete(task_root, work_item: str, confirmer: str, evidence: str = "") -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return False
    rec["status"] = "completed"
    rec["focus"] = False
    rec["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec.setdefault("events", []).append({
        "event": "complete",
        "confirmer": confirmer,
        "evidence": evidence,
        "ts": rec["completed_at"],
    })
    if data.get("focus") == work_item:
        data["focus"] = ""
    write_state(task_root, data)
    return True


def issue_segment(task_root, work_item: str, confirmer: str, start_step: str,
                  end_step: str, end_stop_id: str = "", end_type: str = "",
                  prev_stop_id: str = "", prev_sign_nonce: str = "",
                  basis: str = "", ttl_hours: int = 8,
                  nonce: str = "") -> dict | None:
    """签发一条段授权。只由 批次管理 开工 与 批次管理 发卡 调用；AI 不直写。"""
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    if not rec:
        return None
    now = datetime.now()
    nonce = nonce or uuid.uuid4().hex[:8]
    seg = {
        "id": f"SA-{nonce}",
        "confirmer": confirmer.strip(),
        "issued_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "nonce": nonce,
        "start_step": str(start_step),
        "end_step": str(end_step),
        "end_stop_id": str(end_stop_id),
        "end_type": str(end_type),
        "expires_at": (now + timedelta(hours=ttl_hours)).strftime("%Y-%m-%d %H:%M:%S"),
        "status": "有效",
        "prev_stop_id": str(prev_stop_id),
        "prev_sign_nonce": str(prev_sign_nonce),
        "basis": str(basis),
    }
    rec["segment_auth"] = seg
    rec.setdefault("events", []).append({
        "event": "segment_issue",
        "segment": seg["id"],
        "start_step": seg["start_step"],
        "end_step": seg["end_step"],
        "confirmer": seg["confirmer"],
        "ts": seg["issued_at"],
    })
    write_state(task_root, data)
    return seg


def set_segment_status(task_root, work_item: str, status: str,
                       reason: str = "") -> bool:
    data = read_state(task_root)
    rec = data["work_items"].get(work_item)
    seg = (rec or {}).get("segment_auth") or {}
    if not rec or not seg:
        return False
    if status not in ("有效", "用完", "挂起"):
        return False
    seg["status"] = status
    rec["segment_auth"] = seg
    rec.setdefault("events", []).append({
        "event": "segment_status",
        "segment": seg.get("id", ""),
        "status": status,
        "reason": reason,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    write_state(task_root, data)
    return True
