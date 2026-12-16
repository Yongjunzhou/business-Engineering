#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读者回执核对：原始子代理回执、卡点改题与确认人三样都要真。

规则：
1. 至少有 --min-routes 份 读者回执-R*.md，每份有路次与卡点表。
2. 汇总 读者回执.md 必须引用每份原始回执。
3. 任一非“无”卡点，必须在改题清单或保留理由里出现。
4. 确认人不得为空、待确认、主笔、AI。

用法：python 34-读者回执核对.py <步目录> [--task-root <根>] [--min-routes 2] [--report]
退出码：0 全过；1 有失败；2 用法错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, read_text,
)


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--min-routes", type=int, default=2)
    ap.add_argument("--title-source", default="")
    ap.add_argument("--require-confirm-event", action="store_true")
    ap.add_argument("--reader-questions", action="store_true",
                    help="真读者三问回执（7.2）：核会不会去问人、会不会自己猜、敢不敢照着做")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    step = Path(args.step_dir)
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    task_root = Path(args.task_root) if args.task_root else step
    raw = sorted(p for p in step.glob("读者回执-R*.md") if p.name != "读者回执.md")
    aggregate = step / "读者回执.md"
    fails: list[str] = []

    if len(raw) < args.min_routes:
        fails.append(f"原始回执不足：{len(raw)} 份，要求 {args.min_routes} 份")
    if not aggregate.is_file():
        fails.append("缺汇总：读者回执.md")
        agg_text = ""
    else:
        agg_text = read_text(aggregate)

    change_map: dict[str, str] = {}
    d3_step = find_process_doc(step, "D-1-3", step.name)
    if d3_step.is_file():
        ct = next((t for t in parse_tables(read_text(d3_step))
                   if "原题面" in t["header"] and "改后题面" in t["header"]), None)
        if ct is not None:
            for _, cc in ct["rows"]:
                old = get(cc, ct["header"], "原题面")
                new = get(cc, ct["header"], "改后题面")
                if old and new:
                    change_map[new] = old

    titles: list[str] = []
    if args.title_source:
        src = Path(args.title_source)
        if not src.is_absolute():
            for base in (task_root, step, step.parent):
                c = Path(base) / args.title_source
                if c.is_file():
                    src = c
                    break
        if not src.is_file():
            fails.append(f"标题清单打不开：{args.title_source}")
        else:
            tt = parse_tables(read_text(src))
            t_table = next((x for x in tt if "题面" in x["header"]), None)
            if t_table is None:
                fails.append("标题清单缺题面表")
            else:
                titles = [get(c, t_table["header"], "题面") for _, c in t_table["rows"]]

    body_mode = False
    for p in raw:
        t = read_text(p)
        if not re.search(r"路次\s*[:：]\s*R-\d+", t):
            fails.append(f"{p.name} 缺路次")
        if p.name not in agg_text:
            fails.append(f"汇总未引用原始回执：{p.name}")
        tables = parse_tables(t)
        q_table = next((x for x in tables
                        if all(k in x["header"] for k in
                               ("会不会去问人", "会不会自己猜", "敢不敢照着做"))), None)
        if args.reader_questions:
            body_mode = True
            if q_table is None:
                fails.append(f"{p.name} 缺三问表")
                continue
            for _, cells in q_table["rows"]:
                for k in ("会不会去问人", "会不会自己猜", "敢不敢照着做"):
                    if not get(cells, q_table["header"], k):
                        fails.append(f"{p.name} 三问有一问未答：{k}")
            if not re.search(r"读完时刻\s*[:：]\s*\d{1,2}:\d{2}", t):
                fails.append(f"{p.name} 缺读完时刻")
            m_raw = re.search(r"读者原话\s*[:：]\s*(.+)", t)
            if not m_raw or not m_raw.group(1).strip():
                fails.append(f"{p.name} 缺读者原话")
            continue
        card_table = next((x for x in tables if "卡点" in x["header"]), None)
        if card_table is None:
            fails.append(f"{p.name} 缺卡点表")
            continue
        rows = card_table["rows"]
        is_body = ("块" in card_table["header"]
                   and "块题" not in card_table["header"]
                   and "节题" not in card_table["header"])
        if is_body:
            body_mode = True
            if len(rows) < 3:
                fails.append(f"{p.name} 卡点表不足三行")
            for _, cells in rows:
                if not get(cells, card_table["header"], "块"):
                    fails.append(f"{p.name} 卡点行缺块名")
                if not get(cells, card_table["header"], "卡点"):
                    fails.append(f"{p.name} 有行缺卡点")
            continue
        if len(rows) < 3:
            fails.append(f"{p.name} 卡点表不足三行")
        if titles:
            if len(rows) < len(titles):
                fails.append(f"{p.name} 行数不足：{len(rows)} 行对 {len(titles)} 个标题")
            for title in titles:
                old = change_map.get(title, "")
                if title and title not in t and (not old or old not in t):
                    fails.append(f"{p.name} 未覆盖标题：{title}")
        for _, cells in rows:
            card = get(cells, card_table["header"], "卡点")
            if not card:
                fails.append(f"{p.name} 有行缺卡点")
                continue
            if card == "无":
                continue
            block = get(cells, card_table["header"], "块题")
            sec = get(cells, card_table["header"], "节题")
            title = sec if sec and sec not in ("（无节题）", "（块题）", "—") else block
            if not title:
                fails.append(f"{p.name} 卡点行缺题面")
            elif title not in agg_text:
                fails.append(f"卡点未进改题清单或保留理由：{p.name} / {title}")

    agg_tables = parse_tables(agg_text)
    if body_mode:
        sumt = next((x for x in agg_tables
                     if "归类" in x["header"] and "处置" in x["header"]), None)
        if sumt is None:
            fails.append("正文读者缺卡点汇总归类表")
        else:
            for _, cells in sumt["rows"]:
                kind = get(cells, sumt["header"], "归类")
                disp = get(cells, sumt["header"], "处置")
                if kind not in ("甲类", "乙类"):
                    fails.append(f"卡点归类不在甲乙两类：{kind or '空'}")
                if not disp:
                    fails.append("卡点处置为空")
    else:
        change = next((x for x in agg_tables if "原题面" in x["header"] and "改后题面" in x["header"]), None)
        keep = next((x for x in agg_tables if "题面" in x["header"] and "保留理由" in x["header"]), None)
        if any(get(c, card_table["header"], "卡点") not in ("", "无")
               for p in raw
               for card_table in [next((x for x in parse_tables(read_text(p)) if "卡点" in x["header"]), None)]
               if card_table is not None
               for _, c in card_table["rows"]) and change is None and keep is None:
            fails.append("有卡点但缺改题清单/保留理由表")

    rec: dict[str, str] = {}
    for tb in agg_tables:
        hdr = tb.get("header") or []
        if any("项目名称" in h for h in hdr) and any("填写内容" in h for h in hdr):
            for _, cells in tb["rows"]:
                k = get(cells, hdr, "项目名称")
                v = get(cells, hdr, "填写内容")
                if k:
                    rec[k] = v
    if "读者" in rec:
        reader = rec.get("读者", "")
        bad = ("甲", "乙", "丙", "丁", "外部读者", "读者A", "读者B", "匿名", "测试", "甲方", "乙方", "待", "无", "AI", "Claude", "主笔")
        if not reader or any(x in reader for x in bad):
            fails.append(f"实名记录读者为占位名或缺失：{reader or '空'}")
        for k in ("事件类型", "目标", "读完时刻", "nonce", "答复", "回执指纹"):
            v = rec.get(k, "")
            if not v:
                fails.append(f"实名记录缺栏：{k}")
            elif (k in ("读完时刻", "nonce", "回执指纹")
                  and (v.strip() in ("-", "—", "无", "待") or "待" in v or "未填" in v)):
                fails.append(f"实名记录{k}未填实：{v}")

    m = re.search(r"确认人\s*[:：]\s*(.+)", agg_text)
    signer = m.group(1).strip() if m else ""
    if not signer:
        fails.append("汇总缺确认人")
    elif any(x in signer for x in ("待确认", "主笔", " AI", "AI", "Claude")):
        fails.append(f"确认人未签或不合规：{signer}")
    if "确认结论" not in agg_text and not ("## 确认" in agg_text and "结论" in agg_text):
        fails.append("汇总缺确认结论")

    if args.require_confirm_event:
        d3 = find_process_doc(step, "D-1-3", step.name)
        fp = hashlib.sha256(d3.read_bytes()).hexdigest()[:8] if d3.is_file() else ""
        ev = task_root / "确认事件.jsonl"
        hit = None
        if ev.is_file():
            for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if (rec.get("event") == "confirm"
                        and str(rec.get("step")) == step.name
                        and str(rec.get("artifact_fp")) == fp
                        and str(rec.get("confirmer") or "").strip()):
                    hit = rec
                    break
        if hit is None:
            fails.append(f"缺确认事件：{step.name} {fp or '无结果指纹'}")

    if args.report:
        print(f"原始回执 {len(raw)} 份，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
