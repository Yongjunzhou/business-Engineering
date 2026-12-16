#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则对账：条款锚、双向完备与三条不变量。

用法：
    python 60-规则对账.py [--registry <json>] [--guide <md>] [--today YYYY-MM-DD] [--report]

口径：
    一、规则有主。标识唯一；责任人非空；状态取已覆盖、未覆盖、停用三值。
        已覆盖须有检测器与正负样各一条；未覆盖须有挂账四项。
    二、声明射程不超检测射程。已覆盖规则的 claim.scope 须是检测射程的并集。
        未覆盖规则的挂账 uncovered 须是 claim.scope 的子集。
    三、挂账有触发与到期。触发、责任人、到期、关闭判据四项齐；到期早于今日即逾期。
    另核双向完备：表6-1 每行有登记项，每个红线登记项有表行；名称与条款锚相符。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
TOOL_DIR = REPO / "00-文档编制工具" / "05-执行纪律"
DEFAULT_REG = (TOOL_DIR / "03-判据参数" / "08-规则登记" / "01-规则登记.json")
DEFAULT_GUIDE = (REPO / "00-文档编制工具" / "02-规则集合"
                 / "04-规则集-防偷懒.md")
DEFAULT_TEMPLATE_REG = (TOOL_DIR / "03-判据参数" / "03-文档编制" / "02-文档模板.json")
DEFAULT_MAIN_GUIDE = (REPO / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md")
STATUS = ("已覆盖", "未覆盖", "停用")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s)   # 去零宽字符
    return re.sub(r"\s+", "", s)


def anchor_of(cells: list[str]) -> str:
    return hashlib.sha256("|".join(norm(c) for c in cells).encode("utf-8")).hexdigest()[:8]


def red_table(text: str):
    for t in parse_tables(text):
        h = t["header"]
        if all(any(c in x for x in h) for c in ("序号", "红线", "判定", "总类")):
            return t
    return None


def rule_no(rule: dict) -> str:
    clause = str((rule.get("source") or {}).get("clause") or "")
    m = re.search(r"/(\d+)$", clause)
    if m:
        return m.group(1)
    return str(rule.get("id") or "").split("-")[-1]


def enforcements(rule: dict) -> list[dict]:
    e = rule.get("enforcement")
    if isinstance(e, dict):
        return [e]
    return list(e or [])


def check(reg: dict, guide_text: str, today: date) -> tuple[list[str], dict]:
    rules = list(reg.get("rules") or [])
    manifest = reg.get("samples_manifest") or {}
    fs: list[str] = []
    seen: set[str] = set()
    clauses: dict[str, str] = {}
    covered = deferred = 0

    for r in rules:
        rid = str(r.get("id") or "").strip()
        if not rid:
            fs.append("规则缺 id")
            continue
        if rid in seen:
            fs.append(f"{rid} 标识重复")
        seen.add(rid)
        name = str(r.get("name") or "").strip()
        if not str(r.get("owner") or "").strip():
            fs.append(f"{rid} 缺责任人")
        clause = str((r.get("source") or {}).get("clause") or "").strip()
        if clause:
            if clause in clauses:
                fs.append(f"{rid} 条款与 {clauses[clause]} 重复：{clause}")
            else:
                clauses[clause] = rid
        status = str(r.get("status") or "").strip()
        if status not in STATUS:
            fs.append(f"{rid} 状态「{status}」不在 {'、'.join(STATUS)} 之内")
            continue
        claim = set((r.get("claim") or {}).get("scope") or [])
        ens = enforcements(r)
        have: set[str] = set()
        for e in ens:
            det = str(e.get("detector") or "").strip()
            if not det:
                fs.append(f"{rid} 检测器缺脚本名")
            elif not any(TOOL_DIR.rglob(det)):
                fs.append(f"{rid} 检测器脚本不存在：{det}")
            if not (e.get("scope") or []):
                fs.append(f"{rid} 检测器「{det}」缺射程")
            else:
                have.update(e.get("scope") or [])
        samples = r.get("samples")
        if not isinstance(samples, dict):
            fs.append(f"{rid} samples 不是对象")
            samples = {}
        pos = samples.get("positive")
        neg = samples.get("negative")
        if pos is not None and not isinstance(pos, list):
            fs.append(f"{rid} 正样不是列表")
        if neg is not None and not isinstance(neg, list):
            fs.append(f"{rid} 负样不是列表")
        pos = pos if isinstance(pos, list) else []
        neg = neg if isinstance(neg, list) else []
        if status == "已覆盖":
            covered += 1
            if not ens:
                fs.append(f"{rid} 已覆盖但缺检测器")
            if not pos:
                fs.append(f"{rid} 已覆盖但缺正样")
            if not neg:
                fs.append(f"{rid} 已覆盖但缺负样")
            over = claim - have
            if over:
                fs.append(f"{rid} 声明射程超出检测射程：{'、'.join(sorted(over))}")
            for s in pos + neg:
                if str(s) not in manifest:
                    fs.append(f"{rid} 样名未登记：{s}")
        elif status == "未覆盖":
            deferred += 1
            d = r.get("deferral") or {}
            for k, label in (("trigger", "触发"), ("owner", "责任人"),
                             ("due", "到期"), ("close_when", "关闭判据")):
                if not str(d.get(k) or "").strip():
                    fs.append(f"{rid} 挂账缺{label}")
            due = str(d.get("due") or "").strip()
            if due:
                try:
                    if date.fromisoformat(due) < today:
                        fs.append(f"{rid} 挂账逾期：{due}")
                except ValueError:
                    fs.append(f"{rid} 挂账到期不是日期：{due}")
            uncovered = set(d.get("uncovered") or [])
            if uncovered - claim:
                fs.append(f"{rid} 挂账 uncovered 不在声明射程内："
                          f"{'、'.join(sorted(uncovered - claim))}")
            miss = (claim - have) - uncovered
            if miss:
                fs.append(f"{rid} 声明射程未被检测也未登记缺口："
                          f"{'、'.join(sorted(miss))}")
        # 停用不核覆盖

    table = red_table(guide_text)
    if table is None:
        fs.append("指南里找不到表6-1")
        return fs, {"rules": len(rules), "rows": 0,
                    "covered": covered, "deferred": deferred}
    rows = {str(cells[0]).strip(): cells for _, cells in table["rows"] if cells}
    reds = {rule_no(r): r for r in rules
            if str(r.get("kind")) == "红线"
            and str((r.get("source") or {}).get("clause") or "").startswith("6/表6-1")}
    for no, cells in rows.items():
        r = reds.get(no)
        if not r:
            fs.append(f"表6-1 第 {no} 行无登记项")
            continue
        name = str(r.get("name") or "").strip()
        if norm(name) != norm(str(cells[1])):
            fs.append(f"{r.get('id')} 名称与表行不符：登记「{name}」，表「{cells[1]}」")
        want = anchor_of(cells)
        got = str((r.get("source") or {}).get("anchor") or "").strip()
        if got != want:
            fs.append(f"{r.get('id')} 条款锚失效：登记 {got or '空'}，现行 {want}")
    for no, r in reds.items():
        if no not in rows:
            fs.append(f"{r.get('id')} 有登记无表行")
    return fs, {"rules": len(rules), "rows": len(rows),
                "covered": covered, "deferred": deferred}


def template_registry_check(reg_path: Path, guide_path: Path) -> list[str]:
    """模板登记与 00 号附录 D 同源校验：登记代码须在正本，登记表头须在正本出现。"""
    fs: list[str] = []
    if not reg_path.is_file() or not guide_path.is_file():
        return ["模板登记或 00 号指南不存在"]
    try:
        reg = json.loads(read_text(reg_path))
    except Exception as exc:
        return [f"模板登记读不了：{exc}"]
    guide = read_text(guide_path)
    codes = list(re.finditer(r"模板编号\s+(D-[\d-]+)", guide))
    for item in reg:
        code = str((item or {}).get("template") or "").strip()
        if not code:
            continue
        hit = next((m for m in codes if m.group(1) == code), None)
        if hit is None:
            fs.append(f"{code} 不在 00 号附录 D")
            continue
        nxt = next((m for m in codes if m.start() > hit.start()), None)
        seg = guide[hit.start(): nxt.start() if nxt else len(guide)]
        head_sets = [tuple(x["header"]) for x in parse_tables(seg)]
        for tbl in item.get("tables") or []:
            headers = tuple(tbl.get("headers") or [])
            if headers and not any(all(h in sh for h in headers) for sh in head_sets):
                fs.append(f"{code} 表头与正本不符：{'|'.join(headers)}")
    return fs


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(DEFAULT_REG))
    ap.add_argument("--guide", default=str(DEFAULT_GUIDE))
    ap.add_argument("--template-reg", default=str(DEFAULT_TEMPLATE_REG))
    ap.add_argument("--main-guide", default=str(DEFAULT_MAIN_GUIDE))
    ap.add_argument("--today", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    rp = Path(args.registry)
    gp = Path(args.guide)
    for p, label in ((rp, "登记表"), (gp, "指南")):
        if not p.is_file():
            print(f"{label}不存在：{p}")
            return 2
    try:
        reg = json.loads(read_text(rp))
    except Exception as exc:
        print(f"登记表读不了：{exc}")
        return 2
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
    except ValueError:
        print(f"日期不可解析：{args.today}")
        return 2

    fs, stats = check(reg, read_text(gp), today)
    fs += template_registry_check(Path(args.template_reg), Path(args.main_guide))
    print(f"规则对账：规则 {stats['rules']}，表行 {stats['rows']}，"
          f"已覆盖 {stats['covered']}，未覆盖 {stats['deferred']}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  规则模型"
          + ("，有发现" if fs else "，闭合"))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
