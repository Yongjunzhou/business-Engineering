#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""段授权模型：停点推定、停点清单、段范围与签署核对。

本模块只做纯计算与只读台账，不写工作项状态，不写台账。
写入点为 批次管理 开工 与 批次管理 发卡；03-收工检查.py 只读。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from 脚本底座 import (
    atomic_write_text, find_entry_file as _find_entry_file, open_red_card,
    parse_tables, read_json_file, read_text, sha8, step_by_id,
)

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
    if text == "按等级停点":
        # 模型 3.0 的等级停点由 grade_stop_set 按质量等级算出，单步文本推不出停点。
        return {"point": False, "type": "", "id": "", "condition": "",
                "confirm_role": "", "auth": "", "text": text}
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
    if str(manifest.get("model_version") or "") in ("3.0", "4.0"):
        out: list[dict] = []
        active = grade_stop_set(manifest, grade) if grade else []
        final = final_accept_step(manifest)
        for i, s in enumerate(manifest.get("steps") or []):
            sid = str(s.get("id"))
            if not include_inactive and sid not in active:
                continue
            typ = "最终验收" if sid == final else "中间停点"
            out.append({"point": True, "type": typ, "id": f"S-{sid}",
                        "condition": grade, "confirm_role": "确认人",
                        "auth": "验收" if typ == "最终验收" else "关口",
                        "text": "按等级停点", "step_id": sid, "index": i,
                        "name": str(s.get("name") or "")})
        return out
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
    if str(manifest.get("model_version") or "") in ("3.0", "4.0"):
        for s in stop_points(manifest, grade):
            if s["index"] > i:
                return s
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
    return _find_entry_file(task_root)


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
        m = re.search(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)+)(?![0-9]|-\d)", pos)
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
            ends = stage_end_steps(manifest)
            stage_words = (
                ("开工", ""), ("第一关", "1"), ("目的确立", "1"),
                ("第二关", "2"), ("原料", "2"),
                ("第三关", "3"), ("框架", "3"),
                ("第四关", "4"), ("正文", "4"),
                ("第五关", "5"), ("概念审查", "5"),
                ("第六关", "6"), ("文字定稿", "6"),
                ("第七关", "7"), ("最终验收", "7"), ("收工", "7"),
            )
            for kw, stage in stage_words:
                if kw in pos:
                    if stage and ends.get(stage):
                        sid = ends[stage]
                        break
                    if not stage and "开工" in pos:
                        break
            if not sid and ("验收" in pos or "收工" in pos):
                sid = final_accept_step(manifest)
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
    atomic_write_text(out, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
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

# ---------------------------------------------------------------- 等级停点集合

GRADE_STOP_LEVELS = ("一般", "合格", "良好", "优秀", "优加")


def stage_end_steps(manifest: dict) -> dict[str, str]:
    """按清单里的七阶原子步号推出每阶段末步：只认 x.y 形，不认插入步。模型 3.0 按 1 至 7 步号直接取。"""
    ends: dict[str, str] = {}
    is_v3 = str(manifest.get("model_version") or "") in ("3.0", "4.0")
    for s in manifest.get("steps") or []:
        sid = str(s.get("id") or "")
        if re.fullmatch(r"\d+\.\d+", sid):
            ends[sid.split(".")[0]] = sid
        elif is_v3 and re.fullmatch(r"\d+", sid) and 1 <= int(sid) <= 7:
            ends[sid] = sid
    return ends


def stop_trigger_steps(manifest: dict) -> dict[str, str]:
    """模型 3.0 阶段块末步映射：锚 1 至 7 -> 阶段块最后一步；旧清单或无映射时回落到锚自身。"""
    raw = manifest.get("stop_trigger_steps") if isinstance(manifest, dict) else None
    out: dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            ks = str(k).strip()
            vs = str(v).strip()
            if ks and vs:
                out[ks] = vs
    return out


def _stop_anchor_step(manifest: dict, anchor: str) -> str:
    trig = stop_trigger_steps(manifest)
    if anchor in trig:
        return trig[anchor]
    return stage_end_steps(manifest).get(anchor, "")


def final_accept_step(manifest: dict) -> str:
    steps = [s for s in manifest.get("steps") or []
             if s.get("id") not in ("Start", "End")]
    if not steps:
        return ""
    trig = stop_trigger_steps(manifest)
    if "7" in trig:
        return trig["7"]
    ends = stage_end_steps(manifest)
    return ends.get("7") or str(steps[-1].get("id") or "")


def grade_stop_set(manifest: dict, grade: str) -> list[str]:
    """按 00 号表5-3 与 04-质量等级.json 生成某等级的停点步集合；中间停点取策略表，加最终确认。"""
    grade = str(grade or "").strip()
    final = final_accept_step(manifest)
    mv = str((manifest or {}).get("model_version") or "").strip()
    try:
        if mv in ("3.0", "4.0"):
            import 模型30
            gp = 模型30.quality_policy(grade)
            if gp:
                mids = [str(x) for x in (gp.get("mid_stop_steps") or [])]
                out = [_stop_anchor_step(manifest, x) for x in mids]
                if gp.get("final_confirm", False) and final:
                    out.append(final)
                return [x for x in out if x]
    except Exception:
        pass
    if grade in ("合格", "良好"):
        return [final] if final else []
    if grade == "优秀":
        out = [_stop_anchor_step(manifest, "1"), _stop_anchor_step(manifest, "3")]
        if final:
            out.append(final)
        return [x for x in out if x]
    if grade == "优加":
        out = [_stop_anchor_step(manifest, str(i)) for i in range(1, 7)]
        if final:
            out.append(final)
        return [x for x in out if x]
    return []


GRADE_CHOICES = ("一般", "合格", "良好", "优秀", "优加", "草稿", "AI 审过稿")


def stop_set_from_state(st: dict, manifest: dict | None = None) -> list[str]:
    """停点集合以等级与模型版本为源算得；状态里的 stop_set 只作缓存，不作权威。"""
    grade = str(st.get("grade") or "").strip()
    if not grade:
        try:
            grade = read_grade(st.get("task_root") or "")
        except Exception:
            grade = ""
    if manifest is None:
        mp = Path(str(st.get("manifest") or ""))
        if mp.is_file():
            try:
                manifest = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                manifest = {}
        else:
            manifest = {}
    if manifest and grade:
        return grade_stop_set(manifest, grade)
    raw = st.get("stop_set")
    if isinstance(raw, list) and raw:
        return [str(x) for x in raw if str(x).strip()]
    return grade_stop_set(manifest or {}, grade)


def grade_consistency_problem(st: dict) -> str:
    """核等级与停点集合一致性：状态等级对入口文件等级，停点集合对按等级算得的结果。"""
    grade = str(st.get("grade") or "").strip()
    if not grade:
        return "批次状态缺保证级别"
    if grade not in GRADE_CHOICES:
        return f"保证级别写法不合：{grade}"
    try:
        import 模型30
        qv = str(st.get("quality_policy_version") or "").strip()
        if qv and qv != 模型30.POLICY_VERSION:
            return f"质量等级策略版本 {qv} 不在支持范围（支持 {模型30.POLICY_VERSION}）"
    except Exception:
        pass
    try:
        entry_grade = read_grade(st.get("task_root") or "")
    except Exception:
        entry_grade = ""
    if entry_grade and entry_grade != grade:
        return f"批次状态等级 {grade} 与入口文件等级 {entry_grade} 不一致"
    mp = Path(str(st.get("manifest") or ""))
    manifest: dict = {}
    if mp.is_file():
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            manifest = {}
    derived = grade_stop_set(manifest, grade)
    raw = st.get("stop_set")
    if isinstance(raw, list):
        raw_list = [str(x) for x in raw if str(x).strip()]
        if raw_list != derived:
            return (f"停点集合 {('、'.join(raw_list) or '空')} 与按{grade}级算得的"
                    f"结果 {('、'.join(derived) or '空')} 不符")
    return ""


def stop_confirm_recorded(task_root, step_id: str, stop_id: str = "") -> dict | None:
    """查确认事件：该步停点是否有实名确认（事件类型、目标、确认人、时刻、nonce、答复、结果件指纹）。"""
    p = Path(task_root) / "确认事件.jsonl"
    if not p.is_file():
        return None
    sid = str(step_id or "").strip()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "confirm":
            continue
        if str(rec.get("step") or "").strip() != sid:
            continue
        if stop_id and str(rec.get("stop_id") or "").strip() not in ("", stop_id):
            continue
        if rec.get("kind") not in ("gate", "acceptance"):
            continue
        if not (str(rec.get("confirmer") or "").strip()
                and str(rec.get("answer") or "").strip()
                and str(rec.get("nonce") or "").strip()
                and str(rec.get("artifact_fp") or "").strip()):
            continue
        return rec
    return None


def segment_integrity(root) -> str:
    """工作项上的段授权与停点台账的签发事件逐字段对上；对不上开牌并返回错误消息。"""
    root = Path(root)
    ws = read_json_file(root / "工作项状态.json")
    focus = str(ws.get("focus") or "")
    rec = (ws.get("work_items") or {}).get(focus) or {}
    seg = rec.get("segment_auth") or {}
    if not seg:
        return ""
    p = root / "停点台账.jsonl"
    last = None
    if p.is_file():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if (row.get("event") == "segment_issue"
                    and str(row.get("segment") or "") == str(seg.get("id") or "")):
                last = row
    if not last:
        open_red_card(root, f"seg-{seg.get('id', '')}", "段授权被改写",
                      "工作项有段授权，停点台账无签发记录",
                      evidence=str(seg.get("nonce") or ""))
        return "段授权与停点台账不符：缺签发事件；写入拒"
    for key in ("start_step", "end_step"):
        if str(last.get(key)) != str(seg.get(key)):
            open_red_card(root, f"seg-{seg.get('id', '')}", "段授权被改写",
                          f"段授权与停点台账不符：{key}",
                          evidence=str(seg.get("nonce") or ""))
            return f"段授权与停点台账不符：{key}；写入拒"
    if str(last.get("nonce") or "") and str(last.get("nonce")) != str(seg.get("nonce")):
        open_red_card(root, f"seg-{seg.get('id', '')}", "段授权被改写",
                      "段授权与停点台账不符：nonce",
                      evidence=str(seg.get("nonce") or ""))
        return "段授权与停点台账不符：nonce；写入拒"
    if str(seg.get("status") or "") not in ("有效", "用完", "挂起"):
        open_red_card(root, f"seg-{seg.get('id', '')}", "段授权被改写",
                      f"段授权状态不在三值内：{seg.get('status', '空')}",
                      evidence=str(seg.get("nonce") or ""))
        return "段授权状态不在三值内；写入拒"
    return ""
