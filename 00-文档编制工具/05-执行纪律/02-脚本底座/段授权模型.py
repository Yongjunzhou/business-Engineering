#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""段授权模型：停点推定、停点清单、段范围与签署核对。

本模块只做纯计算与只读台账，不写工作项状态，不写台账。
写入点只有 11-批次开工.py 与 12-路由发卡.py；03-收工检查.py 只读。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from 脚本底座 import parse_tables, read_text, sha8, step_by_id

STOP_TYPES = ("开工确认", "中间停点", "最终验收", "例外")
STOP_LIST_COLUMNS = (
    "位置", "类型", "停点判定", "触发条件", "确认角色",
    "展示内容", "记录落点", "授权事件", "实名记录", "结果件指纹",
)


def _stop_text(step: dict) -> str:
    return str(step.get("stop") or "").strip()


def stop_info(step: dict) -> dict:
    """一步的停点信息。显式字段优先；旧清单按 stop 文本推。"""
    text = _stop_text(step)
    explicit = str(step.get("stop_point") or "").strip()
    if explicit in ("停", "不停"):
        point = explicit == "停"
    else:
        point = bool(text) and "不停" not in text and ("停" in text or "验收" in text)
    typ = str(step.get("stop_type") or "").strip()
    if point and not typ:
        typ = "最终验收" if ("最终验收" in text or "验收" in text) else "中间停点"
    if not point:
        typ = ""
    cond = str(step.get("stop_condition") or "").strip()
    if point and not cond and ("优秀" in text or "优加" in text):
        cond = "优秀、优加"
    role = str(step.get("confirm_role") or "").strip() or ("确认人" if point else "")
    auth = str(step.get("stop_auth") or "").strip()
    if point and not auth:
        auth = "验收" if typ == "最终验收" else "关口"
    sid = str(step.get("stop_id") or "").strip()
    if point and not sid:
        sid = f"S-{step.get('id', '')}"
    return {
        "point": point,
        "type": typ,
        "id": sid,
        "condition": cond,
        "confirm_role": role,
        "auth": auth,
        "text": text,
    }


def active_stop(info: dict, grade: str = "") -> bool:
    if not info.get("point"):
        return False
    cond = str(info.get("condition") or "")
    if cond:
        return bool(grade) and grade in cond
    return True


def step_index(manifest: dict, step_id) -> int:
    for i, s in enumerate(manifest.get("steps") or []):
        if str(s.get("id")) == str(step_id):
            return i
    return -1


def stop_points(manifest: dict, grade: str = "", include_inactive: bool = False) -> list[dict]:
    out: list[dict] = []
    for i, s in enumerate(manifest.get("steps") or []):
        info = stop_info(s)
        if not info["point"]:
            continue
        if not include_inactive and not active_stop(info, grade):
            continue
        out.append({**info, "step_id": str(s.get("id")), "index": i,
                    "name": str(s.get("name") or "")})
    return out


def next_stop(manifest: dict, after_step, grade: str = "") -> dict | None:
    i = step_index(manifest, after_step)
    if i < 0:
        return None
    for s in (manifest.get("steps") or [])[i + 1:]:
        info = stop_info(s)
        if active_stop(info, grade):
            return {**info, "step_id": str(s.get("id")),
                    "index": step_index(manifest, s.get("id")),
                    "name": str(s.get("name") or "")}
    return None


def segment_end(manifest: dict, start_step, grade: str = "") -> dict | None:
    """段的终止步：下一个生效停点；没有停点取末步，类型写末步。"""
    nxt = next_stop(manifest, start_step, grade)
    if nxt:
        return nxt
    steps = manifest.get("steps") or []
    if not steps:
        return None
    last = steps[-1]
    return {"point": True, "type": "末步", "id": "", "condition": "",
            "confirm_role": "确认人", "auth": "无",
            "step_id": str(last.get("id")), "index": len(steps) - 1,
            "name": str(last.get("name") or "")}


def find_entry_file(task_root) -> Path | None:
    root = Path(task_root)
    for cand in (root / "10-入口" / "00-入口文件.md", root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def read_grade(task_root) -> str:
    p = find_entry_file(task_root)
    if not p:
        return ""
    text = read_text(p)
    for t in parse_tables(text):
        for _, row in t["rows"]:
            if not row:
                continue
            head = row[0].strip()
            if head in ("质量等级", "等级") and len(row) > 1:
                return row[1].strip()
    m = re.search(r"质量等级[：:]\s*([^\n|；;]+)", text)
    return m.group(1).strip() if m else ""


def read_stop_list(task_root) -> dict:
    """读入口页表5-4。返回 rows、source、source_fp；缺件或缺列时 errors 非空。"""
    p = find_entry_file(task_root)
    out = {"rows": [], "source": "", "source_fp": "", "errors": []}
    if not p:
        out["errors"].append("缺入口文件，读不到表5-4")
        return out
    out["source"] = str(p)
    out["source_fp"] = sha8(p)
    text = read_text(p)
    table = None
    for t in parse_tables(text):
        header = [h.strip() for h in t["header"]]
        if all(any(col in h for h in header) for col in STOP_LIST_COLUMNS):
            table = t
            break
    if table is None:
        out["errors"].append("入口页缺表5-4 十列停点清单")
        return out
    header = [h.strip() for h in table["header"]]

    def cell(row, name):
        for i, h in enumerate(header):
            if name in h:
                return row[i].strip() if i < len(row) else ""
        return ""

    for ln, row in table["rows"]:
        if not row or not any(x.strip() for x in row):
            continue
        rec = {col: cell(row, col) for col in STOP_LIST_COLUMNS}
        rec["line"] = ln
        out["rows"].append(rec)
    if not out["rows"]:
        out["errors"].append("表5-4 没有数据行")
    return out


def map_stop_rows(manifest: dict, rows: list[dict]) -> list[dict]:
    """把表5-4 的停点行对到步；开工确认与例外不占步。"""
    out = []
    for r in rows:
        pos = str(r.get("位置") or "").strip()
        typ = str(r.get("类型") or "").strip()
        judge = str(r.get("停点判定") or "").strip()
        rec = {**r, "step_id": "", "stop_id": "", "error": ""}
        if "不停" in judge or typ in ("开工确认", "例外"):
            out.append(rec)
            continue
        sid = ""
        m = re.search(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)+)(?![0-9])", pos)
        if m and step_index(manifest, m.group(1)) >= 0:
            sid = m.group(1)
        if not sid:
            for s in manifest.get("steps") or []:
                key = str(s.get("id") or "")
                if key and re.search(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", pos):
                    sid = key
                    break
        if not sid:
            for s in manifest.get("steps") or []:
                name = str(s.get("name") or "")
                if name and name in pos:
                    sid = str(s.get("id"))
                    break
        if not sid:
            for s in manifest.get("steps") or []:
                stop_text = str(s.get("stop") or "")
                if pos and pos in stop_text:
                    sid = str(s.get("id"))
                    break
        if not sid:
            rec["error"] = f"停点行对不上步：{pos or '（位置空）'}"
            out.append(rec)
            continue
        info = stop_info(step_by_id(manifest, sid) or {})
        rec["step_id"] = sid
        rec["stop_id"] = info["id"]
        out.append(rec)
    return out


def stop_list_gaps(manifest: dict, mapped: list[dict], grade: str = "") -> list[str]:
    """表5-4 与清单的生效停点对不上时列出缺口。"""
    errors = [r["error"] for r in mapped if r.get("error")]
    active = stop_points(manifest, grade)
    listed = {r.get("step_id") for r in mapped
              if r.get("step_id") and "停" in str(r.get("停点判定") or "")}
    for s in active:
        if s["step_id"] not in listed:
            errors.append(f"停点清单缺步 {s['step_id']} 的停点行")
    if not any("停" in str(r.get("停点判定") or "") and r.get("step_id") for r in mapped):
        errors.append("表5-4 没有一个有效的停点行")
    return errors


def write_stop_list(task_root, mapped: list[dict], source: str, source_fp: str,
                    grade: str) -> Path:
    root = Path(task_root)
    out = root / "90-停点清单" / "停点清单.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "frozen_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
        "source_fp": source_fp,
        "grade": grade,
        "rows": mapped,
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    return out


def read_stop_list_json(task_root) -> dict:
    p = Path(task_root) / "90-停点清单" / "停点清单.json"
    if not p.is_file():
        return {"rows": [], "errors": ["缺停点清单.json"]}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"rows": [], "errors": [f"停点清单读不了：{exc}"]}
    data.setdefault("rows", [])
    return data


def get_segment(task_root, work_item: str = "") -> tuple[dict, str]:
    """读工作项上的段授权；返回段与工作项号。"""
    from 工作项状态 import read_state
    data = read_state(task_root)
    wi = work_item or str(data.get("focus") or "")
    rec = (data.get("work_items") or {}).get(wi) or {}
    return (rec.get("segment_auth") or {}), wi


def segment_problem(segment: dict, manifest: dict, cursor: str) -> str:
    """核段：状态、有效期、游标位置。返回空串表示通过。"""
    if not segment:
        return "段授权未签发"
    if str(segment.get("status") or "") != "有效":
        return f"段授权状态是 {segment.get('status', '空')}"
    exp = str(segment.get("expires_at") or "")
    if exp:
        try:
            if datetime.now() > datetime.strptime(exp, "%Y-%m-%d %H:%M:%S"):
                return f"段授权已过期：{exp}"
        except ValueError:
            return f"段授权有效期写法不合：{exp}"
    start_i = step_index(manifest, segment.get("start_step"))
    end_i = step_index(manifest, segment.get("end_step"))
    cur_i = step_index(manifest, cursor)
    if start_i < 0 or end_i < 0 or cur_i < 0:
        return "段授权或游标的步不在清单里"
    if cur_i < start_i:
        return f"游标 {cursor} 在段起点 {segment.get('start_step')} 之前"
    if cur_i > end_i:
        return f"游标 {cursor} 越过段终点 {segment.get('end_step')}"
    return ""


def stop_card_nonces(task_root, segment_id: str) -> list[str]:
    p = Path(task_root) / "停点台账.jsonl"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "stop_card":
            continue
        if str(rec.get("segment") or "") != str(segment_id):
            continue
        n = str(rec.get("evidence") or rec.get("nonce") or "")
        if n:
            out.append(n)
    return out


def segment_signature(task_root, segment: dict, stop_id: str) -> dict | None:
    """按该段发过的停点卡 nonce 找签署事件；旧段没有卡时退回段 nonce。"""
    for n in stop_card_nonces(task_root, str(segment.get("id") or "")):
        rec = stop_signed(task_root, stop_id, n)
        if rec:
            return rec
    return stop_signed(task_root, stop_id, str(segment.get("nonce") or ""))


def stop_signed(task_root, stop_id: str, nonce: str) -> dict | None:
    """找同一停点号、同一 nonce、确认人与结果件指纹齐备的确认事件。"""
    p = Path(task_root) / "确认事件.jsonl"
    if not p.is_file():
        return None
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "confirm":
            continue
        if str(rec.get("nonce") or "") != str(nonce):
            continue
        if str(rec.get("stop_id") or "") not in ("", str(stop_id)):
            continue
        if str(rec.get("stop_id") or "") == "" and stop_id not in str(rec.get("note") or ""):
            continue
        if not str(rec.get("confirmer") or "").strip():
            continue
        if not str(rec.get("artifact_fp") or "").strip():
            continue
        return rec
    return None


def latest_segment_event(task_root, segment_id: str) -> dict | None:
    p = Path(task_root) / "停点台账.jsonl"
    if not p.is_file():
        return None
    last = None
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "segment_issue" and str(rec.get("segment") or "") == str(segment_id):
            last = rec
    return last


def registered_pause(task_root, batch: str = "", after_ts: str = "") -> dict | None:
    """找登记过的交接或例外；只认脚本登记，不认对话自述。"""
    p = Path(task_root) / "停点台账.jsonl"
    if p.is_file():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") != "exception":
                continue
            if after_ts and str(rec.get("ts") or "") < after_ts:
                continue
            if str(rec.get("status") or "放行") == "放行":
                return rec
    from 工作项状态 import read_state
    data = read_state(task_root)
    for wi, rec in (data.get("work_items") or {}).items():
        for ev in rec.get("events") or []:
            if ev.get("event") == "handoff":
                if after_ts and str(ev.get("ts") or "") < after_ts:
                    continue
                return {"event": "handoff", "work_item": wi, **ev}
    sw = Path(task_root) / "开关台账.jsonl"
    if sw.is_file():
        for line in sw.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") != "handoff":
                continue
            if batch and str(rec.get("batch") or "") not in ("", str(batch)):
                continue
            if after_ts and str(rec.get("ts") or "") < after_ts:
                continue
            return rec
    return None


def segment_summary(segment: dict) -> str:
    if not segment:
        return "无段授权"
    return (f"{segment.get('id', '')}｜{segment.get('start_step', '')} 至 "
            f"{segment.get('end_step', '')}｜{segment.get('status', '')}")
# F1 段授权落地：2026-12-14 定稿（定2）
