#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据查询引擎：查询、取引句、读据行、偏差。

命令入口为 01-证据查询.py；本模块由命令分发按命令映射调入。
查询收文档、阶段、步骤、条目四项；缺任一项列缺项清单并停在当前步；在六类台账中检索，
命中记录给文件路径与行段；结果单写结论、证据位置、缺项清单三项，无命中不编造。
取引句、读据行、偏差三子命令对任务根台账检索与渲染，取用 GJ-20 台账结构。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    Ledger, dispatch_main, ensure_utf8, find_task_root, new_run_id, parse_ranges,
    read_text, session_id, sha8,
)
import 台账读写  # noqa: E402  # 取 GJ-20 台账结构

SIX_LEDGERS = (("运行台账", "运行台账"), ("取证事件", "取证事件"), ("审查台账", "审查台账"),
               ("确认事件", "授权事件台账"), ("快照索引", "快照索引"), ("文档登记", "文档登记"))
QUERY_FIELDS = (("文档", "doc"), ("阶段", "stage"), ("步骤", "step"), ("条目", "item"))
SENSITIVE_WORDS = ("受控", "敏感材料")


def _sensitive(text) -> bool:
    s = str(text or "")
    return any(w in s for w in SENSITIVE_WORDS)


def resolve_input(text: str, task_root: Path) -> Path:
    """输入路径：先按任务根，找不到再按仓库根；输出路径不走这里。"""
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    return (Path(__file__).resolve().parents[4] / p).resolve()


def pick(lines: list[str], a: int, b: int, match: str | None) -> tuple[int, str]:
    segment = [(i, lines[i - 1]) for i in range(a, min(b, len(lines)) + 1)]
    if match:
        for i, s in segment:
            if match in s:
                return i, s.strip()
        return -1, ""
    for i, s in segment:
        t = s.strip()
        if t and not t.startswith("|") and not t.startswith("#"):
            return i, t
    for i, s in segment:
        if s.strip():
            return i, s.strip()
    return -1, ""


def _render_sheet(conclusion: str, locations: list[str], missing: list[str]) -> str:
    loc = "；".join(locations) if locations else "无"
    miss = "；".join(missing) if missing else "无"
    return ("\n".join([
        "# 查询结果单",
        "",
        "| 字段 | 内容 |",
        "|---|---|",
        f"| 结论 | {conclusion} |",
        f"| 证据位置 | {loc} |",
        f"| 缺项清单 | {miss} |",
    ]) + "\n")


def _main_查询() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--doc", default="")
    ap.add_argument("--stage", default="")
    ap.add_argument("--step", default="")
    ap.add_argument("--item", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    missing_fields = [label for label, key in QUERY_FIELDS if not str(getattr(a, key) or "").strip()]
    if missing_fields:
        print("查询缺项：" + "、".join(missing_fields) + "；停在当前步骤")
        return 2
    root = Path(a.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    if any(_sensitive(x) for x in (a.doc, a.stage, a.step, a.item)):
        print("涉及受控或敏感材料，查询拦截；停在当前步骤")
        return 2

    hits: list[dict] = []
    missing_ledgers: list[str] = []
    for label, cls in SIX_LEDGERS:
        files = [f for f in 台账读写.files_of(cls) if (root / f).is_file()]
        if not files:
            missing_ledgers.append(label)
            continue
        errs = 台账读写.verify(root, cls)
        if errs:
            detail = "；".join(f"{f}:{ln}:{kind}" for f, ln, kind in errs[:5])
            print(json.dumps({"ok": False, "code": "ledger_chain_broken",
                              "error": f"台账链断裂：{detail}"}, ensure_ascii=False))
            return 2
        for rec in 台账读写.index_records(root, cls, document=a.doc, stage=a.stage,
                                          step=a.step, item=a.item):
            if _sensitive(rec.get("_file", "")) or _sensitive(rec.get("document", "")):
                print("命中记录涉及受控或敏感材料，查询拦截；停在当前步骤")
                return 2
            hits.append(rec)

    conclusion = f"查到 {len(hits)} 条" if hits else "无记录，不编造"
    locations = [台账读写.locate(r) for r in hits]
    missing: list[str] = []
    if missing_ledgers:
        missing.append("缺台账：" + "、".join(missing_ledgers))
    if not hits:
        missing.append("六类台账无匹配记录")
    sheet = _render_sheet(conclusion, locations, missing)
    if a.out:
        Path(a.out).write_text(sheet, encoding="utf-8")
        print(f"结果单已写：{a.out}（{len(hits)} 条）")
    else:
        sys.stdout.write(sheet)
    if not hits:
        if not any((root / f).is_file() for _, cls in SIX_LEDGERS for f in 台账读写.files_of(cls)):
            print("六类台账一件不在，查询停步", file=sys.stderr)
            return 2
        return 1
    return 0


def _take_quote(task_root: Path, step: str, file_arg: str, lines_arg: str,
                intent: str, match: str | None = None) -> tuple[int, dict]:
    """取一条引句并记读事件；返回退出码与记录。"""
    if _sensitive(file_arg):
        print("涉及受控或敏感材料，取引句拦截；停在当前步骤")
        return 2, {}
    src = resolve_input(file_arg, task_root)
    if not src.is_file():
        print(f"文件不存在：{src}")
        return 2, {}
    ranges = parse_ranges(lines_arg)
    if not ranges:
        print(f"行号不可解析：{lines_arg}")
        return 2, {}
    a, b = ranges[0]
    lines = read_text(src).splitlines()
    if a < 1 or b > len(lines):
        print(f"行段越界：{a}-{b}，文件共 {len(lines)} 行")
        return 2, {}
    ln, quote = pick(lines, a, b, match)
    if not quote:
        print("行段内没有可取的句子")
        return 1, {}
    fp = sha8(src)
    read_id = new_run_id()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rel = src.relative_to(task_root) if src.is_relative_to(task_root) else src
    snap_dir = task_root / "读据快照"
    snap_dir.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    snap = snap_dir / f"{src.stem}-{fp}{src.suffix}"
    if not snap.is_file():
        snap.write_bytes(raw)
    sid = session_id()
    Ledger(task_root / "取证事件.jsonl").append({
        "event": "read",
        "read_id": read_id,
        "会话号": sid,
        "session": sid,
        "step": step,
        "file": str(rel).replace("\\", "/"),
        "lines": [a, b],
        "quote_line": ln,
        "quote": quote,
        "fp": fp,
        "intent": intent,
        "ts": now,
    })
    rel_s = str(rel).replace("\\", "/")
    return 0, {"read_id": read_id, "file": rel_s, "lines": [a, b], "ln": ln,
               "fp": fp, "quote": quote, "intent": intent}


def _main_取引句() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--for", dest="intent", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--match", default=None)
    args = ap.parse_args()
    task_root = Path(args.task_root).resolve()
    rc, rec = _take_quote(task_root, args.step, args.file, args.lines, args.intent, args.match)
    if rc:
        return rc
    print(f"read_id {rec['read_id']}")
    print(f"file    {rec['file']}")
    print(f"lines   {rec['lines'][0]}-{rec['lines'][1]}（引句在第 {rec['ln']} 行）")
    print(f"fp      {rec['fp']}")
    print(f"quote   {rec['quote']}")
    print("\n可粘贴的读据行（起止时间请当场填）：")
    print(f"| 1 | {rec['file']} | {rec['ln']} | {rec['fp']} "
          f"|  |  | {rec['quote']} |")
    return 0


def _main_读据行() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--read-id", action="append", default=[])
    ap.add_argument("--out", default="")
    ap.add_argument("--format", choices=["读据", "研读记录"], default="读据")
    args = ap.parse_args()
    if not args.read_id:
        print("读据行须给至少一个 --read-id")
        return 2
    root = find_task_root(args.task_root)
    recs = {}
    for rec in Ledger(Path(root) / "取证事件.jsonl").load():
        if rec.get("event") == "read" and rec.get("read_id"):
            recs[str(rec["read_id"])] = rec
    rows, missing = [], []
    for rid in args.read_id:
        rec = recs.get(rid)
        if not rec:
            missing.append(rid)
            continue
        rng = rec.get("lines") or []
        span = f"{rng[0]}-{rng[1]}" if len(rng) == 2 else ""
        quote = str(rec.get("quote") or "").replace("|", "\\|")
        if args.format == "研读记录":
            rows.append(f"|  | {rec.get('file', '')} | {span} |  |  | {rid} |")
        else:
            rows.append(f"| {rec.get('file', '')} | {span} | {rec.get('fp', '')} | {rid} | {quote} |")
    if missing:
        print("读据行：read_id 不在台账：" + "、".join(missing))
        return 1
    if args.format == "研读记录":
        text = ("| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
                "|---|---|---|---|---|---|\n" + "\n".join(rows))
    else:
        text = ("| 文件路径 | 读到行号 | 指纹 | read_id | 原文引句 |\n"
                "|---|---|---|---|---|\n" + "\n".join(rows))
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"读据行已渲染：{args.out}（{len(rows)} 行）")
    else:
        print(text)
    return 0


def _main_偏差() -> int:
    """偏差栏由台账与事件渲染：有过五查不过、重发或阶段倒置，就不能写「无」。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = find_task_root(args.task_root)
    facts = []
    for rec in Ledger(Path(root) / "五查运行台账.jsonl").load():
        st = (rec.get("steps") or {}).get(args.step) or {}
        if rec.get("exit") or st.get("fail"):
            facts.append(f"五查 {rec.get('role', '')} {rec.get('ts', '')} 未过，"
                         f"{st.get('fail', 0)} 处 FAIL")
    pubs = [r for r in Ledger(Path(root) / "取证事件.jsonl").load()
            if r.get("event") == "publish" and str(r.get("step")) == args.step]
    revised = [r for r in pubs if r.get("revision")]
    if revised:
        facts.append(f"重发 {len(revised)} 次")
    stages = [int(r["stage"]) for r in pubs if r.get("stage") is not None]
    if any(b < a for a, b in zip(stages, stages[1:])):
        facts.append("发布阶段回退过")
    if args.json:
        print(json.dumps({"step": args.step, "facts": facts}, ensure_ascii=False, indent=2))
    elif facts:
        for f in facts:
            print(f"偏差：{f}")
    else:
        print("偏差：无")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "查询": _main_查询,
        "取引句": _main_取引句,
        "读据行": _main_读据行,
        "偏差": _main_偏差,
    }
    return dispatch_main("用法：01-证据查询.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
