#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布 broker：唯一写正本的非交互入口。

JSON 入，回执出，退出码 0 或 2。
输入字段：step、from、out、task_root；可选 token_expires（YYYY-MM-DD HH:MM:SS）。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, atomic_write_text, claim_document, document_conflict,
    ensure_utf8, session_id, sha8,
)
from 工作项状态 import read_state  # noqa: E402


def fail(code: str, message: str) -> int:
    print(json.dumps({"ok": False, "code": code, "error": message}, ensure_ascii=False))
    return 2


def open_red_cards(task_root: Path) -> list[dict]:
    p = task_root / "红牌台账.jsonl"
    if not p.is_file():
        return []
    issued, closed = {}, set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued[rec.get("card_id")] = rec
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return [v for k, v in issued.items() if k not in closed]


def main() -> int:
    ensure_utf8()
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except Exception:
        return fail("bad_json", "输入不是 JSON")
    for key in ("step", "from", "out", "task_root"):
        if not payload.get(key):
            return fail("missing_field", f"缺字段：{key}")

    task_root = Path(payload["task_root"]).resolve()
    src = Path(payload["from"])
    if not src.is_absolute():
        src = (task_root / src).resolve()
    if not src.is_file():
        return fail("no_source", f"暂存稿不存在：{src}")
    out = Path(payload["out"])
    if not out.is_absolute():
        out = (task_root / out).resolve()

    state = read_state(task_root)
    focus = state.get("focus") or ""
    rec = (state.get("work_items") or {}).get(focus)
    if not rec:
        # 旧批次没有工作项状态：按批次状态回退，兼容 B4 前开工的批次。
        batch_file = task_root / "批次状态.json"
        if batch_file.is_file():
            try:
                batch = json.loads(batch_file.read_text(encoding="utf-8"))
            except Exception:
                batch = {}
            if batch.get("active"):
                focus = str(batch.get("work_item") or batch.get("batch") or "batch")
                rec = {
                    "work_item": focus,
                    "status": "active",
                    "mode": str(batch.get("mode") or "编制型"),
                }
    if not rec:
        return fail("no_work_item", "没有活动工作项或焦点")
    if rec.get("status") != "active":
        return fail("not_active", f"工作项状态不是 active：{rec.get('status')}")
    exec_sess = str(rec.get("execution_session") or "").strip()
    if exec_sess and exec_sess != session_id():
        return fail("old_session", f"工作项已由会话 {exec_sess} 持用；旧会话不写")
    if rec.get("mode") == "审阅型":
        return fail("read_only", "审阅型工作项只读，不发布")

    if open_red_cards(task_root):
        return fail("red_card", "有未闭合红牌")

    expires = str(payload.get("token_expires") or "").strip()
    if expires:
        try:
            if datetime.strptime(expires, "%Y-%m-%d %H:%M:%S") < datetime.now():
                return fail("token_expired", "写入令牌已过期")
        except ValueError:
            return fail("bad_token", "token_expires 格式不对")

    sid = session_id()
    conf = document_conflict(out, sid, task_root)
    if conf and str(conf.get("session_id", "")).strip() != sid:
        return fail("document_conflict",
                    f"文档 {out} 已由会话 {conf.get('session_id') or '无主'} 占用")
    claim_state = {
        "owner": {"session_id": sid},
        "task_root": str(task_root),
        "batch": str(rec.get("batch") or rec.get("work_item") or ""),
    }
    ok, why = claim_document(out, claim_state, task_root)
    if not ok:
        return fail("document_conflict", why)

    text = src.read_text(encoding="utf-8", errors="replace")
    atomic_write_text(out, text)
    fp = sha8(out)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    receipt = {
        "ok": True,
        "event": "publish",
        "step": payload["step"],
        "document": str(out),
        "work_item": focus,
        "mode": rec.get("mode", ""),
        "fp": fp,
        "ts": now,
    }
    Ledger(task_root / "取证事件.jsonl").append({**receipt, "event": "publish", "out": str(out)})
    Ledger(task_root / "发布回执.jsonl").append(receipt)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
