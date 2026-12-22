#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次共用：模型 3.0 与 4.0 主路径与旧批共用的收工、停点卡、续跑与子代理台账辅助。"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from 脚本底座 import (
    ROOT, Ledger, atomic_write_text, find_process_doc, find_table, first_unpassed,
    is_under, parse_tables, read_jsonl, read_progress, read_text, resolve_location,
    row_get, sha8, stop_event,
)
from 段授权模型 import final_accept_step, stop_confirm_recorded, stop_set_from_state
import 模型30


def save(path: Path, st: dict) -> None:
    write_json(path, st)


def task_root_from(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if ((anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "入口文件.md").is_file()):
            return anc
    return None


def planned_outputs(st: dict) -> list[dict]:
    """从本步 D-1-2 的产出文档列取计划落点与指纹，供前步保护用。"""
    step = str(st.get("current_step") or "")
    step_dir = Path(str(st.get("step_dir") or ""))
    p = find_process_doc(step_dir, "D-1-2", step)
    if not p.is_file():
        return []
    t = find_table(parse_tables(read_text(p)), "产出文档")
    if not t:
        return []
    root = Path(str(st.get("task_root") or ""))
    out = []
    for _, cells in t["rows"]:
        raw = row_get(cells, t["header"], "产出文档")
        for v in re.split(r"[、，;；]", raw):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            path = Path(loc["path"]).resolve() if loc else (root / v).resolve()
            if path.is_file():
                out.append({"path": str(path), "fp": sha8(path)})
    return out


def grade_stop_gate(st: dict, data: dict) -> str:
    """等级停点核：当前步在 stop_set 且未实名确认时发停点卡，返回等待说明；已确认或非停点返回空串。"""
    manifest_path = Path(str(st.get("manifest") or ""))
    manifest = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            manifest = {}
    stop_set = stop_set_from_state(st, manifest)
    cur = str(st.get("current_step") or "")
    if not stop_set or cur not in stop_set:
        return ""
    conf = stop_confirm_recorded(st.get("task_root") or "", cur)
    if conf:
        ev = str(conf.get("nonce") or "")
        if not _stop_signed_recorded(st.get("task_root") or "", ev):
            stop_event(st["task_root"], "stop_signed",
                       work_item=st.get("work_item", ""),
                       session=str(data.get("session_id") or ""),
                       turn=int(st.get("turn_seq", 0)),
                       segment=str((st.get("segment") or {}).get("id") or ""),
                       start_step="", end_step=cur, cursor=cur, stop_judge="签",
                       exception="无", reason="停点已有实名确认", release="放行",
                       next_action="推下一步", evidence=ev)
        return ""
    if str(st.get("model_version") or "") == "4.0":
        return _grade_stop_gate_v4(st, data, manifest, cur)
    step_dir = Path(str(st.get("step_dir") or ""))
    step_dir.mkdir(parents=True, exist_ok=True)
    nonce = str(st.get("stop_card_nonce") or uuid.uuid4().hex[:8])
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    is_final = cur == final_accept_step(manifest)
    typ = "最终验收" if is_final else "中间停点"
    sid = f"S-{cur}"
    card = step_dir / "停点卡.md"
    card.write_text(f"""# 停点卡 {sid}

| 栏目 | 内容 |
|---|---|
| 停点号 | {sid} |
| 位置 | 步 {cur} |
| 类型 | {typ} |
| 等级 | {st.get('grade', '')} |
| 停点判定 | 停 |
| 触发条件 | 本步产出齐并过关 |
| 确认角色 | 确认人 |
| 展示内容 | 本步产出与证据；结果件指纹 |
| 记录落点 | 入口文件、确认事件、停点台账 |
| 授权事件 | {"验收" if is_final else "关口"} |
| nonce | {nonce} |
| 发卡时间 | {now} |

本卡只展示，不推进。确认人答后，用 02-批次管理.py 确认 登记：
```bash
python 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 确认 \\
  --task-root {st.get("task_root", "")} --step-dir {step_dir} --confirmer <姓名> \\
  --kind {"acceptance" if is_final else "gate"} --stop-id {sid} --nonce {nonce} \\
  --artifact <结果件> --answer <原话>
```
""", encoding="utf-8")
    st["card_kind"] = "停点卡"
    st["stop_card_nonce"] = nonce
    st["stop_waiting"] = True
    stop_event(st["task_root"], "stop_card", work_item=st.get("work_item", ""),
               session=str(data.get("session_id") or ""),
               turn=int(st.get("turn_seq", 0)),
               segment=str((st.get("segment") or {}).get("id") or ""),
               start_step="", end_step=cur, cursor=cur, stop_judge="停",
               exception="无", reason=f"{st.get('grade', '')}级停点，等确认人签",
               release="阻断", next_action=f"等签 {sid}",
               evidence=nonce)
    return (f"步 {cur} 是{st.get('grade', '')}级{typ}，已发停点卡 {card}；"
            f"等确认人签，未签不发下一卡。登记命令已写入停点卡。")


def _grade_stop_gate_v4(st: dict, data: dict, manifest: dict, cur: str) -> str:
    """模型 4.0 停点卡：带停点议单指针、议项数、轮次与停点状态，区分待答复、待处置与待签。"""
    from 停点议单 import agenda_path, parse_agenda, render_stop_card, unclosed_items

    task_root = str(st.get("task_root") or "")
    step_dir = Path(str(st.get("step_dir") or ""))
    step_dir.mkdir(parents=True, exist_ok=True)
    sid = f"S-{cur}"
    is_final = cur == final_accept_step(manifest)
    typ = str(st.get("stop_type") or ("最终验收" if is_final else "中间停点"))

    # 已在停点等待：不改卡、不换 nonce，只按当前停点状态回报。
    if st.get("card_kind") == "停点卡" and st.get("stop_state"):
        state = str(st.get("stop_state") or "")
        rnd = int(st.get("stop_round") or 1)
        if state == "待处置":
            return (f"停点 {sid} 第 {rnd} 轮答复待处置：主笔按停点议单逐条处置后运行 "
                    f"批次管理 发卡 回送，未闭不发下一卡。")
        if state in ("待答复", "待签"):
            tail = "答复或签字" if state == "待答复" else "签字"
            return (f"停点 {sid} 第 {rnd} 轮（{state}）：已发停点卡，等确认人{tail}，"
                    f"未签不发下一卡。")
        if state == "已签":
            return f"停点 {sid} 已签但确认事件未见：核对确认登记。"

    agenda = parse_agenda(agenda_path(step_dir))
    if not agenda.get("exists"):
        return (f"步 {cur} 是{st.get('grade', '')}级{typ}停点，到段终点先交停点议单："
                f"主笔先写 {step_dir.name}/停点议单.md（D-4-11），"
                "再运行 批次管理 发卡 发停点卡；议单缺件不发卡，不置停点状态。")
    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    card = step_dir / "停点卡.md"
    card.write_text(render_stop_card(
        task_root=task_root, step_dir=step_dir, step_id=cur, sid=sid, typ=typ,
        grade=str(st.get("grade") or ""), nonce=nonce, now=now, round_no=1,
        state_label="待答复", agenda=agenda), encoding="utf-8")
    st["card_kind"] = "停点卡"
    st["stop_card_nonce"] = nonce
    st["stop_waiting"] = True
    st["stop_state"] = "待答复"
    st["stop_round"] = 1
    st["stop_type"] = typ
    st["stop_agenda_fp"] = str(agenda.get("fp") or "")
    stop_event(task_root, "stop_card", work_item=st.get("work_item", ""),
               session=str(data.get("session_id") or ""),
               turn=int(st.get("turn_seq", 0)),
               segment=str((st.get("segment") or {}).get("id") or ""),
               start_step="", end_step=cur, cursor=cur, stop_judge="停",
               exception="无", reason=f"{st.get('grade', '')}级停点，等确认人答复或签",
               release="阻断", next_action=f"等答复或签 {sid}",
               evidence=nonce, round=1, stop_id=sid,
               agenda_fp=str(agenda.get("fp") or ""),
               agenda_items=len(unclosed_items(agenda)))
    return (f"步 {cur} 是{st.get('grade', '')}级{typ}，已发停点卡 {card}；"
            f"等确认人答复或签字，未签不发下一卡。")


def auto_continue_next(st: dict) -> str:
    """本步通过后若还有未过步，返回续跑提示；到末步或清单读不了时返回空串放行。"""
    root = Path(str(st.get("task_root") or ""))
    mp = Path(str(st.get("manifest") or ""))
    if not mp.is_absolute():
        mp = root / mp
    if not mp.is_file():
        return ""
    try:
        manifest = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:
        return ""
    steps = [s for s in manifest.get("steps", [])
             if s.get("id") not in ("Start", "End")]
    nxt = first_unpassed(steps, read_progress(root))
    if not nxt:
        return ""
    nid = str(nxt.get("id") or "")
    if not nid:
        return ""
    batch = str(st.get("batch") or "")
    wi = f"{batch}-{nid}"
    return (f"步 {st.get('current_step', '')} 已过步。下一未过步 {nid} {nxt.get('name', '')} 自动续跑："
            f"直接跑 批次管理 发卡 取卡并推进，不等用户回复；只在最终验收或例外停点停下。\n"
            f"命令：python 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 发卡 "
            f"--task-root \"{root}\" --batch \"{batch}\" --work-item \"{wi}\" --manifest \"{mp}\"")


def resolve(raw: str, bases: list[Path], must_exist: bool = False) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    for base in bases:
        cand = (Path(base) / raw).resolve()
        if cand.exists():
            return cand
    cand = (Path(bases[0]) / raw).resolve()
    return cand


def task_ok(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    prefixes = ("工作项", "批次", "用户指令", "确认人", "任务单")
    return any(s.startswith(p) and len(s) > len(p) for p in prefixes)


def independent_ok(text: str) -> bool:
    s = (text or "").strip().lower()
    if not s:
        return False
    return not any(n in s for n in ("不独立", "否", "无", "no"))


def _stop_signed_recorded(task_root: str, evidence: str) -> bool:
    p = Path(str(task_root or "")) / "停点台账.jsonl"
    if not p.is_file():
        return False
    ev = str(evidence or "")
    for rec in read_jsonl(p):
        if (rec.get("event") == "stop_signed"
                and str(rec.get("evidence") or "") == ev):
            return True
    return False


def ledger_path(root: Path) -> Path:
    """子代理台账锚仓根：任务根在仓内时落仓根 .运行态，仓外夹具仍落任务根下。"""
    tr = Path(root).resolve()
    if is_under(tr, ROOT):
        p = ROOT / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    else:
        p = tr / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def record(root: Path, mode: str, header: dict, receipt: Path | None,
           target: Path | None, route: str, prompt: str, sid: str) -> None:
    Ledger(ledger_path(root)).append({
        "event": "start",
        "mode": mode,
        "route": route,
        "task_root": str(root),
        "target": str(target) if target else "",
        "receipt": str(receipt) if receipt else "",
        "task": header.get("任务", "") or header.get("授权", ""),
        "output": header.get("产出", ""),
        "independent": header.get("独立", ""),
        "review_class": header.get("类别", "") or header.get("审查类别", ""),
        "round": 模型30.parse_round(header.get("轮次")) or "",
        "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "session": sid,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


def allows_new_batch(model_version: str, legacy_flag: bool = False) -> bool:
    """模型 2.0 不再新开批次；仅显式 legacy 开关放行维护与回归。"""
    return str(model_version or "2.0") != "2.0" or bool(legacy_flag)


def confirmer_problem(confirmer: str) -> str:
    """核确认人是否实名：空、泛称或作者自称都拒；返回空串表示通过。"""
    if not confirmer:
        return "确认人为空"
    bad_conf = ("主笔", "AI", "Claude", "模型", "助手", "作者", "自查", "自动")
    if confirmer in ("确认人", "待", "无") or any(x in confirmer for x in bad_conf):
        return f"确认人不是实名确认人：{confirmer}；自填确认不成立"
    return ""


def signer_problem(args) -> str:
    """核 --reason 与实名确认人；返回空串表示通过。"""
    if not str(args.reason or "").strip():
        return "缺 --reason"
    return confirmer_problem(str(args.confirmer or "").strip())


def write_json(path: Path, data: dict) -> None:
    """写状态文件：统一 UTF-8、缩进两格、末尾换行。"""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def last_registered(task_root: Path, doc: Path) -> str:
    p = task_root / "文档登记.jsonl"
    last = ""
    for rec in read_jsonl(p):
        try:
            same = Path(str(rec.get("document"))).resolve() == Path(str(doc)).resolve()
        except Exception:
            same = str(rec.get("document")) == str(doc)
        if same:
            last = str(rec.get("version") or "")
    return last
