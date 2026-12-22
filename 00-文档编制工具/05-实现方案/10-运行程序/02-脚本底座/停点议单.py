#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""停点议单：读取、核收口与渲染停点卡（00 号 4.4、7.3，07 号 3.2）。

停点议单 D-4-11 由主笔写完放在步目录，文件名「停点议单.md」。
本模块只读议单、算问题清单、拼停点卡文字，不写台账，不改状态；写盘由调用方负责。
形式规则取自 03-判据参数/12-核查规则/01-形式扫描.json 的「议单形式」块。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from 脚本底座 import parse_tables, row_get

_RULES_FILE = (Path(__file__).resolve().parents[2]
               / "20-判据资料" / "03-判据参数" / "12-核查规则" / "01-形式扫描.json")


def rules() -> dict:
    """读「议单形式」规则块；读不到时返回空表，由调用方按缺规则报错。"""
    try:
        data = json.loads(_RULES_FILE.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    return dict(data.get("议单形式") or {})


def agenda_path(step_dir) -> Path:
    """议单路径：步目录下的固定文件名。"""
    name = str(rules().get("FILE") or "停点议单.md")
    return Path(step_dir) / name


def unclosed_items(agenda: dict) -> list[dict]:
    """尚未闭合的议项：状态不为已闭的行；已闭行只兼容旧批读取。"""
    return [it for it in (agenda.get("items") or []) if str(it.get("状态") or "") != "已闭"]


def _pick_table(tables: list[dict], want: list[str]):
    """按必需栏名找表：栏名全含即算命中。"""
    for t in tables:
        hdr = t.get("header") or []
        if want and all(any(w in h for h in hdr) for w in want):
            return t
    return None


def _blank_row(cells: list[str]) -> bool:
    """全空的占位行。"""
    return not any(str(c).strip() for c in cells)


def _action_kind(text: str, actions: list[str]) -> str:
    """把主笔处置栏首词归入三值之一；认不出返回空串。"""
    s = str(text or "").strip()
    for a in actions:
        if s.startswith(a):
            return a
    return ""


def parse_agenda(path) -> dict:
    """读一份停点议单，返回议项、讨论记录与结构问题清单。

    返回键：exists、path、fp、items、records、no_agenda、errors。
    """
    p = Path(path)
    r = rules()
    file_label = str(r.get("FILE") or "停点议单.md")
    if not p.is_file():
        return {"exists": False, "path": p, "fp": "", "items": [], "records": [],
                "no_agenda": False, "errors": [f"停点议单缺件：{file_label}"]}

    text = p.read_text(encoding="utf-8", errors="replace")
    # 指纹按 LF 归一后求前八位，换行差不算改动。
    norm = text.replace("\r\n", "\n").encode("utf-8")
    fp = hashlib.sha256(norm).hexdigest()[:8]
    tables = parse_tables(text)
    errors: list[str] = []

    want_items = list(r.get("ITEMS_HEADER") or [])
    want_record = list(r.get("RECORD_HEADER") or [])
    types = list(r.get("TYPES") or [])
    states = list(r.get("STATES") or [])
    actions = list(r.get("ACTIONS") or [])
    no_word = str(r.get("NO_AGENDA") or "无待议")
    reason_word = str(r.get("REASON_WORD") or "理由")

    items: list[dict] = []
    records: list[dict] = []
    no_agenda = False
    seen_no: set[str] = set()

    # 一、议项表：八栏齐，逐行校类型与状态。
    t_items = _pick_table(tables, want_items)
    if t_items is None:
        errors.append("议项表缺栏：应含 " + "、".join(want_items))
    else:
        hdr = t_items["header"]
        for ln, cells in t_items["rows"]:
            if _blank_row(cells):
                continue
            kind = row_get(cells, hdr, "议项").strip()
            if no_word in kind:
                # 无待议行：整张表只此一行，且须在议项栏写理由与理由内容。
                no_agenda = True
                tail = kind.split(no_word, 1)[-1].strip(" ：:，,；;")
                if reason_word not in tail:
                    errors.append(f"议项表第 {ln} 行：无待议须写理由")
                else:
                    why = tail.split(reason_word, 1)[-1].strip(" ：:，,；;。.")
                    if not why:
                        errors.append(f"议项表第 {ln} 行：无待议须写理由")
                continue
            no = row_get(cells, hdr, "项号").strip()
            if not no:
                errors.append(f"议项表第 {ln} 行：缺项号")
            elif no in seen_no:
                errors.append(f"议项表第 {ln} 行：项号 {no} 重复")
            seen_no.add(no)
            item = {
                "line": ln,
                "项号": no,
                "议项": kind,
                "类型": row_get(cells, hdr, "类型").strip(),
                "可选做法与代价": row_get(cells, hdr, "可选做法与代价").strip(),
                "主笔倾向与理由": row_get(cells, hdr, "主笔倾向与理由").strip(),
                "要确认人定的哪一处": row_get(cells, hdr, "要确认人定的哪一处").strip(),
                "状态": row_get(cells, hdr, "状态").strip(),
                "关闭凭据": row_get(cells, hdr, "关闭凭据").strip(),
            }
            if item["类型"] not in types:
                errors.append(f"议项表第 {ln} 行：类型「{item['类型']}」不合，取" + "、".join(types))
            if item["状态"] not in states:
                errors.append(f"议项表第 {ln} 行：状态「{item['状态']}」不合，取" + "、".join(states))
            if item["状态"] == "已闭" and not item["关闭凭据"]:
                errors.append(f"议项表第 {ln} 行：已闭须写关闭凭据")
            items.append(item)

    # 二、讨论记录表：六栏齐，逐行校处置三值与写法要求。
    t_record = _pick_table(tables, want_record)
    if t_record is None:
        errors.append("讨论记录表缺栏：应含 " + "、".join(want_record))
    else:
        hdr = t_record["header"]
        for ln, cells in t_record["rows"]:
            if _blank_row(cells):
                continue
            round_no = row_get(cells, hdr, "轮次").strip()
            no = row_get(cells, hdr, "项号").strip()
            answer = row_get(cells, hdr, "确认人原话").strip()
            action = row_get(cells, hdr, "主笔处置").strip()
            change = row_get(cells, hdr, "改动处与指纹").strip()
            ts = row_get(cells, hdr, "时刻").strip()
            kind = _action_kind(action, actions)
            if not round_no or not no:
                errors.append(f"讨论记录表第 {ln} 行：缺轮次或项号")
            if not answer:
                errors.append(f"讨论记录表第 {ln} 行：缺确认人原话")
            if not kind:
                errors.append(f"讨论记录表第 {ln} 行：主笔处置「{action}」不合，取" + "、".join(actions))
            elif kind == "不改":
                tail = action.split("不改", 1)[-1]
                if reason_word not in tail or not tail.split(reason_word, 1)[-1].strip(" ：:，,；;。."):
                    errors.append(f"讨论记录表第 {ln} 行：不改须写理由")
            elif kind == "照改" and not change:
                errors.append(f"讨论记录表第 {ln} 行：照改须写改动处与指纹")
            records.append({"line": ln, "轮次": round_no, "项号": no,
                            "确认人原话": answer, "处置": kind, "主笔处置": action,
                            "改动处与指纹": change, "时刻": ts})

    # 三、两表之间的关系。
    if no_agenda and items:
        errors.append("无待议不得再列议项")
    if not no_agenda and not items:
        errors.append("议项表至少一行；已闭合或全部已定的写无待议并写理由")

    return {"exists": True, "path": p, "fp": fp, "items": items, "records": records,
            "no_agenda": no_agenda, "errors": errors}


def form_problems(agenda: dict) -> list[str]:
    """议单形式检查：缺件、结构、取值与写法问题一并返回。"""
    return list(agenda.get("errors") or [])


def closure_problems(agenda: dict) -> list[str]:
    """停点签署前的议项闭合检查；空表表示可签。"""
    probs = list(agenda.get("errors") or [])
    if probs:
        return probs
    if not agenda.get("exists"):
        return ["停点议单缺件"]
    if agenda.get("no_agenda"):
        return []
    recs = agenda.get("records") or []
    out: list[str] = []
    for it in agenda.get("items") or []:
        no = it["项号"]
        st = it["状态"]
        if st == "已闭":
            if not it.get("关闭凭据"):
                out.append(f"议项 {no} 标已闭但关闭凭据为空")
        elif st == "转裁定":
            # 转裁定的项须在例外停点办结后回填裁定结果，回填写在关闭凭据栏。
            if not it.get("关闭凭据"):
                out.append(f"议项 {no} 转裁定但未见裁定结果回填")
        else:
            mine = [x for x in recs if x["项号"] == no and x["处置"] in ("照改", "不改")]
            if not mine:
                out.append(f"议项 {no} 待议且未处置，不可签")
    return out


def disposition_problems(agenda: dict, reply_round) -> list[str]:
    """回送前的处置检查：本轮答复的议项须在讨论记录表填齐处置。"""
    probs = list(agenda.get("errors") or [])
    if probs:
        return probs
    rr = str(reply_round)
    recs = agenda.get("records") or []
    mine = [x for x in recs if str(x.get("轮次")) == rr]
    out: list[str] = []
    if not mine:
        out.append(f"第 {rr} 轮答复的处置未填：讨论记录表须有轮次为 {rr} 的处置行")
    # 处置为转裁定的项，仍在议项表里的，状态须同步写转裁定；已移出的已闭项以讨论记录表为凭。
    by_no = {it["项号"]: it for it in (agenda.get("items") or [])}
    for x in mine:
        it = by_no.get(x["项号"])
        if it is not None and x["处置"] == "转裁定" and it["状态"] != "转裁定":
            out.append(f"议项 {x['项号']} 处置写转裁定，议项表状态应同步写转裁定")
    return out


def disposition_summary(agenda: dict, reply_round) -> str:
    """本轮处置摘要，供第二轮停点卡卡面列示。"""
    rr = str(reply_round)
    parts = []
    for x in agenda.get("records") or []:
        if str(x.get("轮次")) != rr:
            continue
        action = str(x.get("主笔处置") or x.get("处置") or "").strip()
        parts.append(f"{x.get('项号', '')} {action}")
    return "；".join(parts)


def agenda_brief(agenda: dict, task_root="") -> tuple[str, str]:
    """停点卡「议单指针」与「议项数」两栏的文字。"""
    name = str(rules().get("FILE") or "停点议单.md")
    if not agenda.get("exists"):
        return ("缺件（未找到" + name + "）", "缺件")
    p = Path(str(agenda.get("path") or name))
    if task_root:
        try:
            ptr = p.resolve().relative_to(Path(str(task_root)).resolve()).as_posix()
        except Exception:
            ptr = name
    else:
        ptr = name
    if agenda.get("no_agenda"):
        return (ptr, "0（无待议）")
    n = len(unclosed_items(agenda))
    if n == 0:
        return (ptr, "0（无待议）")
    if agenda.get("errors"):
        return (ptr, f"{n}（有格式缺口 {len(agenda['errors'])} 处）")
    return (ptr, str(n))


def render_stop_card(*, task_root, step_dir, step_id, sid, typ, grade, nonce, now,
                     round_no: int, state_label: str, agenda: dict,
                     disposition_text: str = "") -> str:
    """渲染模型 4.0 的停点卡：卡面写议单指针、议项数、轮次与停点状态，并给两条命令。"""
    ptr, count = agenda_brief(agenda, task_root)
    kind = "acceptance" if typ == "最终验收" else "gate"
    auth = "验收" if typ == "最终验收" else "关口"
    disp_line = f"\n本轮处置：{disposition_text}\n" if disposition_text else ""
    return f"""# 停点卡 {sid}

| 栏目 | 内容 |
|---|---|
| 停点号 | {sid} |
| 位置 | 步 {step_id} |
| 类型 | {typ} |
| 等级 | {grade} |
| 停点判定 | 停 |
| 触发条件 | 本阶段产出齐并过关 |
| 确认角色 | 确认人 |
| 展示内容 | 本阶段产出、证据与停点议单；结果件指纹 |
| 议单指针 | {ptr} |
| 议项数 | {count} |
| 本卡轮次 | 第 {round_no} 轮 |
| 停点状态 | {state_label} |
| 记录落点 | 入口文件、停点议单、确认事件、停点台账 |
| 授权事件 | {auth} |
| nonce | {nonce} |
| 发卡时间 | {now} |
{disp_line}
本卡只展示，不推进。没有进一步意见时，用 确认 登记签署：
```bash
python 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 确认 \\
  --task-root {task_root} --step-dir {step_dir} --confirmer <姓名> \\
  --kind {kind} --stop-id {sid} --nonce {nonce} \\
  --artifact <结果件> --answer <原话>
```

有意见时，用 答复 登记意见，不签；主笔按议单逐条处置后用 发卡 回送：
```bash
python 00-文档编制工具/05-实现方案/10-运行程序/01-工作脚本/01-命令入口/02-批次管理.py 答复 \\
  --task-root {task_root} --step-dir {step_dir} --confirmer <姓名> \\
  --stop-id {sid} --nonce {nonce} --answer <原话>
```
"""
