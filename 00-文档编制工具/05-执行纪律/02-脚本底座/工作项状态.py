#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项状态：四对象里的工作项、焦点与状态迁移。

状态文件放任务根 `工作项状态.json`；只由 11、30、31 写，AI 不直写。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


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
    p = state_path(task_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
