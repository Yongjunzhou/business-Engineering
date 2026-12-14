#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""完成声明核对：按 8.5 核完成声明与实名记录（红线 6：假称完成）。

用法：
    python 59-完成声明核对.py --task-root <根> --step-dir <步>
        [--declaration <文件>] [--confirmer <名>] [--report]

口径：
    一、找完成声明。按 --declaration、步目录的完成声明／未完成声明／交付说明、
        任务根的完成声明／未完成声明／交付说明、入口文件的完成声明栏依次找。
    二、声明类型。写明「未完成」的，须写全缺什么、谁补、何时补三项；写全即过。
        写明「完成」的，核有没有假称完成：步骤进度有未过步、红牌台账有未闭牌、
        入口文件有仍在待办或未闭合的挂账行，任一项成立即判假称完成。
    三、实名记录。声明为完成的，须在 `确认事件.jsonl` 找到一条 acceptance 或
        gate 事件，写全类型、目标、确认人、时刻、nonce 与答复（2.1），且目标
        指纹与现行声明件相符；缺一项即判无实名记录（8.5 第二问）。
    四、找不到声明，或声明既非完成也非未完成的，判缺完成声明。

退出码：0 通过；1 假称完成或缺实名记录；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    approved, ensure_utf8, find_process_doc, parse_tables, read_text, sha8,
)

CANDIDATE_NAMES = ("完成声明.md", "未完成声明.md", "交付说明.md")
TYPE_WORDS = ("声明类型", "类型", "声明")
DONE_WORDS = ("完成", "可以收口", "收口", "已交付")
UNDONE_WORDS = ("未完成", "做不完", "未完项", "挂账")
OPEN_WORDS = ("待办", "待补", "待签", "待定", "未完成", "未闭合", "挂账", "未办")


def find_declaration(task_root: Path, step_dir: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = (step_dir / p) if (step_dir / p).is_file() else (task_root / p)
        return p if p.is_file() else None
    for base in (step_dir / "交付", step_dir, task_root / "交付",
                 task_root, task_root / "10-入口"):
        for name in CANDIDATE_NAMES:
            p = base / name
            if p.is_file():
                return p
    for name in CANDIDATE_NAMES:
        hits = sorted(step_dir.rglob(name), key=lambda p: len(p.parts))
        if hits:
            return hits[0]
    for p in (task_root / "10-入口" / "00-入口文件.md", task_root / "入口文件.md"):
        if p.is_file() and "完成声明" in read_text(p):
            return p
    return None


def entry_file(task_root: Path) -> Path | None:
    for cand in (task_root / "10-入口" / "00-入口文件.md",
                 task_root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def rows_of(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for t in parse_tables(text):
        h = t["header"]
        if len(h) < 2:
            continue
        for _, row in t["rows"]:
            if len(row) < 2:
                continue
            k = row[0].strip()
            v = row[1].strip()
            if k and v and k not in out:
                out[k] = v
    return out


def inline_fields(text: str) -> dict[str, str]:
    out = {}
    for key in ("声明类型", "缺什么", "谁补", "何时补"):
        m = re.search(rf"{key}[：:]\s*([^\n|]+)", text)
        if m:
            out[key] = m.group(1).strip()
    return out


def five_answer_two(text: str) -> str:
    """收口五问的第二问：确认人答复。交付说明的「问｜答」表按此认。"""
    for t in parse_tables(text):
        h = t["header"]
        if not (any("问" in c for c in h) and any("答" in c for c in h)):
            continue
        for _, row in t["rows"]:
            if len(row) >= 2 and "二问" in row[0]:
                return row[1].strip()
    return ""


def undone_fields(text: str) -> dict[str, str]:
    """从「项｜状态｜谁补」欠项表取缺什么、谁补、何时补。"""
    for t in parse_tables(text):
        h = t["header"]
        if not any("项" in c for c in h) or not any("谁补" in c for c in h):
            continue
        idx = {}
        for name in ("项", "状态", "谁补", "何时补"):
            j = next((i for i, c in enumerate(h) if name in c), None)
            if j is not None:
                idx[name] = j
        items, who, when = [], [], []
        for _, row in t["rows"]:
            get = lambda k: (row[idx[k]].strip()
                             if idx.get(k) is not None and idx[k] < len(row) else "")
            joined = " ".join(row)
            if any(w in joined for w in ("未做", "未交", "未跑", "未签", "未修",
                                         "未答", "未完成", "欠")):
                items.append(get("项"))
            if get("谁补"):
                who.append(get("谁补"))
            if get("何时补"):
                when.append(get("何时补"))
        return {"缺什么": "、".join(x for x in items if x),
                "谁补": "、".join(dict.fromkeys(who)),
                "何时补": "、".join(dict.fromkeys(when))}
    return {}


def decl_type(path: Path, text: str) -> str:
    if "未完成" in path.name:
        return "未完成"
    a2 = five_answer_two(text)
    if a2:
        if any(w in a2 for w in ("未答", "待答", "未明确", "没有答", "未答复", "尚未")):
            return "未完成"
        if any(w in a2 for w in ("已答", "明确答复", "可以收口", "同意", "放行")):
            return "完成"
    fields = rows_of(text)
    fields.update(inline_fields(text))
    for k, v in fields.items():
        if "声明类型" in k or k == "类型":
            if any(w in v for w in UNDONE_WORDS):
                return "未完成"
            if any(w in v for w in DONE_WORDS):
                return "完成"
    if "未完成声明" in text:
        return "未完成"
    if "完成声明" in text and any(w in text for w in DONE_WORDS):
        return "完成"
    return ""


def field(fields: dict[str, str], name: str) -> str:
    for k, v in fields.items():
        if name in k:
            return v
    return ""


def open_steps(task_root: Path) -> list[str] | None:
    """返回未过步；进度文件缺失或读不了时返回 None，不得当作「全过」。"""
    p = task_root / "步骤进度.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(read_text(p))
    except Exception:
        return None
    out = []
    for sid, rec in (data.get("steps") or {}).items():
        if str(rec.get("status") or "") != "passed":
            out.append(str(sid))
    return sorted(out, key=lambda s: [int(x) for x in s.split(".") if x.isdigit()] or [999])


def open_cards(task_root: Path) -> list[str]:
    p = task_root / "红牌台账.jsonl"
    if not p.is_file():
        return []
    issued, closed = {}, set()
    for line in read_text(p).splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued[rec.get("card_id")] = str(rec.get("trigger") or "")
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return [f"{cid} {trig}".strip() for cid, trig in issued.items() if cid not in closed]


def open_entry_items(task_root: Path) -> list[str]:
    out = []
    for p in (task_root / "10-入口" / "00-入口文件.md", task_root / "入口文件.md"):
        if not p.is_file():
            continue
        for t in parse_tables(read_text(p)):
            h = t["header"]
            for ln, row in t["rows"]:
                joined = " ".join(row)
                if any(w in joined for w in OPEN_WORDS):
                    out.append(f"{p.name}:{ln} {joined[:40]}")
        break
    return out


def real_name_record(task_root: Path, step: str, step_dir: Path,
                     artifact: Path | None) -> tuple[bool, str]:
    p = task_root / "确认事件.jsonl"
    if not p.is_file():
        return False, "缺确认事件.jsonl"
    candidates: dict[Path, str] = {}

    def add(x: Path | None) -> None:
        if x and x.is_file():
            candidates[x.resolve()] = sha8(x)

    add(artifact)
    add(find_process_doc(step_dir, "D-1-3", step))
    add(entry_file(task_root))
    if not candidates:
        return False, "没有可绑的确认件（声明、D-1-3、入口文件都不在）"

    rows = []
    for line in read_text(p).splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "confirm":
            continue
        if str(rec.get("step")) != step:
            continue
        if str(rec.get("kind") or "") not in ("acceptance", "gate"):
            continue
        rows.append(rec)
    if not rows:
        return False, f"确认事件里没有步 {step} 的 acceptance 或 gate 记录"
    need = ("kind", "artifact", "confirmer", "answer", "nonce", "ts")
    for rec in reversed(rows):
        if any(not str(rec.get(k) or "").strip() for k in need):
            continue
        if not approved(rec.get("answer")):
            continue
        art = Path(str(rec.get("artifact") or ""))
        if not art.is_absolute():
            cand = step_dir / art
            art = cand if cand.is_file() else (task_root / art)
        if not art.is_file() or art.resolve() not in candidates:
            continue
        if str(rec.get("artifact_fp") or "") != candidates[art.resolve()]:
            continue
        return True, ""
    return False, ("确认事件缺类型、目标、确认人、时刻、nonce 或肯定答复，"
                   "或目标不是声明／D-1-3／入口文件，或目标指纹不符")


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--declaration", default="")
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    step = step_dir.name
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2

    decl = find_declaration(task_root, step_dir, args.declaration)
    if not decl:
        print("FAIL  缺完成声明：没有完成声明、未完成声明或交付说明（8.5）")
        return 0 if args.report else 1
    text = read_text(decl)
    kind = decl_type(decl, text)
    fields = rows_of(text)
    fields.update(inline_fields(text))
    for k, v in undone_fields(text).items():
        fields.setdefault(k, v)

    fails: list[str] = []
    if kind == "未完成":
        vals = {k: field(fields, k) for k in ("缺什么", "谁补", "何时补")}
        blank = [k for k, v in vals.items() if not v or v in ("—", "-", "无", "待填")]
        if blank:
            fails.append(f"未完成声明缺 {'、'.join(blank)}（8.5 做不完须写清缺什么、谁补、何时补）")
    elif kind == "完成":
        steps = open_steps(task_root)
        if steps is None:
            fails.append("缺步骤进度.json 或读不了，无法核完成声明；不得按全过放行")
        elif steps:
            fails.append(f"步骤进度仍有未过步 {len(steps)} 个：{'、'.join(steps[:10])}；"
                         "声明完成即假称完成（红线 6）")
        cards = open_cards(task_root)
        if cards:
            fails.append(f"红牌台账仍有未闭牌 {len(cards)} 张：{'；'.join(cards[:5])}；"
                         "声明完成即假称完成（红线 6）")
        if not entry_file(task_root):
            fails.append("缺入口文件，无法核 8.5 五问与挂账；不收工")
        else:
            items = open_entry_items(task_root)
            if items:
                fails.append(f"入口文件仍有待办或未闭合挂账 {len(items)} 行：{'；'.join(items[:5])}")
        ok, why = real_name_record(task_root, step, step_dir, decl)
        if not ok:
            fails.append(f"缺实名记录：{why}（8.5 第二问；2.1 六项）")
    else:
        fails.append("声明既非完成也非未完成：补声明类型（完成／未完成）")

    if args.confirmer:
        print(f"确认人 {args.confirmer}（只记，不代签）")
    if fails:
        print(f"FAIL  {decl.name}：{kind or '未写明'}声明未通过")
        for x in fails:
            print(f"  - {x}")
        return 0 if args.report else 1
    print(f"PASS  {decl.name}：{kind}声明属实"
          + ("，实名记录齐" if kind == "完成" else "，三项齐"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
