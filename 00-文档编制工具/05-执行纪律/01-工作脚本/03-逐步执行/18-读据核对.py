#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读据核对：核对研读记录里的原文引句、标称行号与文件指纹。

用法：
    python 00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/18-读据核对.py <含读据表的md文件> [--report]

判据：
    1. 每行有文件路径、可解析的行号、原文引句。
    2. 引句在标称行段内逐字命中；空白与换行不计，标点照原字。
    3. 指纹前八位与文件 sha256 前八位一致。
    4. 路径为「对话」「—」的行按非文件行跳过，并在报告中标出。

退出码：有任一不过为 1；全部通过为 0。--report 只报告，退出码 0。
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import find_task_root  # noqa: E402
HANDBOOK = ROOT / "00-文档编制工具" / "00-指南手册"
RANGE_RE = re.compile(r"(\d+)\s*[—\-~－]\s*(\d+)")
HEX8_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def cells(line):
    s = line.strip().strip("|")
    parts = s.replace("\\|", "\x00").split("|")
    return [c.replace("\x00", "|").strip() for c in parts]


def table_blocks(lines):
    block = []
    for line in lines:
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def find_read_tables(lines):
    found = []
    for block in table_blocks(lines):
        if len(block) < 2:
            continue
        header = cells(block[0])
        if "文件路径" in header and "原文引句" in header:
            found.append((header, block[2:]))
    return found


def resolve(path_text, md_dir, snapshot_dir, fp):
    p = Path(path_text)
    snaps = [snapshot_dir / p.name]
    if fp:
        snaps.append(snapshot_dir / ("%s-%s%s" % (p.stem, fp, p.suffix)))
    for snap in snaps:
        if snap.is_file() and fp:
            snap_fp = hashlib.sha256(snap.read_bytes()).hexdigest()[:8]
            if snap_fp.lower() == fp.lower():
                return snap, True
    candidates = [p] if p.is_absolute() else [
        ROOT / p,
        md_dir / p,
        md_dir.parent / p,
        ROOT / "00-文档编制工具" / p,
    ]
    for c in candidates:
        if c.is_file():
            return c, False
    return None, False


def normalize(text):
    return re.sub(r"\s+", "", text)


def whole_sentence(quote, source_line=""):
    q = quote.strip()
    if not q:
        return True
    if q.startswith("|") and q.endswith("|"):
        return True
    if source_line and normalize(q) == normalize(source_line.strip()):
        return True
    return bool(re.search(r"[。！？；：]$", q))


def check_row(row, header, md_dir, snapshot_dir, step_name="", events=None, require_read_id=False):
    idx = {name: i for i, name in enumerate(header)}
    get = lambda name: row[idx[name]].strip() if name in idx and idx[name] < len(row) else ""

    path_text = get("文件路径")
    spec = ""
    for name in header:
        if "行号" in name:
            spec = get(name)
            break
    rawq = get("原文引句").strip()
    quote = rawq
    for a, b in (("「", "」"), ("“", "”"), ('"', '"'), ("'", "'")):
        if len(rawq) >= 2 and rawq.startswith(a) and rawq.endswith(b):
            quote = rawq[1:-1].strip()
            break
    if "检索记录" in idx:
        retrieval = get("检索记录")
    elif "read_id" in idx:
        retrieval = get("read_id")
    else:
        retrieval = ""
    fp = get("指纹前八位") or get("指纹")

    if quote in ("无", "—", "") and retrieval.strip():
        if require_read_id and retrieval not in (events or {}):
            return "FAIL", "read_id 不在取证台账：%s" % retrieval
        return "PASS", "缺件断言，按检索记录核"

    if not path_text or path_text in ("—", "-", "对话", "对话提示词"):
        return "SKIP", "非文件行，跳过"

    path, is_snap = resolve(path_text, md_dir, snapshot_dir, fp)
    if path is None:
        return "FAIL", "文件找不到：%s" % path_text
    src = "快照" if is_snap else "现行件"

    ranges = []
    head = spec.split("（")[0].split("(")[0]
    for m in RANGE_RE.finditer(head):
        start, end = int(m.group(1)), int(m.group(2))
        if start < 1 or end < start:
            return "FAIL", "行号不可解析：%s" % spec
        ranges.append((start, end))
    if not ranges:
        m = re.fullmatch(r"\s*(\d+)\s*", head)
        if m:
            n = int(m.group(1))
            ranges.append((n, n))
    if not ranges:
        return "FAIL", "行号不可解析（须写一个行号或起止行，不能只写章名）：%s" % spec

    raw = path.read_bytes()
    data = raw.decode("utf-8", errors="replace")
    if fp and HEX8_RE.match(fp):
        actual = hashlib.sha256(raw).hexdigest()[:8]
        if actual.lower() != fp.lower():
            return "FAIL", "指纹不符：记录 %s，实际 %s" % (fp, actual)
    else:
        return "FAIL", "指纹缺失或不合八位十六进制：%s" % (fp or "空")

    if require_read_id:
        if not retrieval:
            return "FAIL", "缺检索记录 read_id"
        ev = (events or {}).get(retrieval)
        if not ev:
            return "FAIL", "read_id 不在取证台账：%s" % retrieval
        if str(ev.get("step", "")) != step_name:
            return "FAIL", "read_id 属于步 %s，不是 %s" % (ev.get("step", ""), step_name)
        if not str(ev.get("intent", "")).strip():
            return "FAIL", "读迹无用途，不作读据：%s" % retrieval
        if str(ev.get("fp", "")).lower() != fp.lower():
            return "FAIL", "read_id 指纹不符：台账 %s，读据 %s" % (ev.get("fp", ""), fp)
        ev_quote = str(ev.get("quote", ""))
        if quote and quote not in ev_quote and normalize(quote) not in normalize(ev_quote):
            return "FAIL", "read_id 引句不符：%s" % retrieval
        elines = ev.get("lines") or []
        if len(elines) == 2 and not any(a <= elines[1] and b >= elines[0] for a, b in ranges):
            return "FAIL", "read_id 行段不覆盖读据：%s" % retrieval

    if not quote:
        return "FAIL", "原文引句为空"

    lines = data.splitlines()
    for start, end in ranges:
        seg = lines[start - 1:end]
        for ln in seg:
            if quote in ln:
                if not whole_sentence(quote, ln):
                    return "FAIL", "引句非整句：%s" % quote[:40]
                return "PASS", "命中 %d—%d（%s）" % (start, end, src)
        segment = "\n".join(seg)
        if quote in segment:
            if not whole_sentence(quote, ""):
                return "FAIL", "引句非整句：%s" % quote[:40]
            return "PASS", "命中 %d—%d（%s）" % (start, end, src)
    for start, end in ranges:
        seg = lines[start - 1:end]
        for ln in seg:
            if normalize(quote) in normalize(ln):
                if not whole_sentence(quote, ln):
                    return "FAIL", "引句非整句：%s" % quote[:40]
                return "PASS", "命中 %d—%d（%s，空白已归一）" % (start, end, src)
        segment = normalize("\n".join(seg))
        if normalize(quote) in segment:
            if not whole_sentence(quote, ""):
                return "FAIL", "引句非整句：%s" % quote[:40]
            return "PASS", "命中 %d—%d（%s，空白已归一）" % (start, end, src)
    return "FAIL", "引句不在标称行段内：%s" % quote[:40]


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("md_file")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--snapshot-dir", default="")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--require-read-id", action="store_true")
    args = ap.parse_args()

    md = Path(args.md_file)
    if not md.is_file():
        print("文件不存在：%s" % md)
        return 2
    snapshot_dir = Path(args.snapshot_dir) if args.snapshot_dir else md.parent / "读据快照"
    task_root = Path(args.task_root).resolve() if args.task_root else find_task_root(md.parent)
    events = {}
    if args.require_read_id:
        if not task_root:
            print("找不到任务根，无法核 read_id")
            return 2
        ledger = task_root / "取证事件.jsonl"
        if not ledger.is_file():
            print("缺取证事件台账：%s" % ledger)
            return 2
        for line in ledger.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") == "read" and rec.get("read_id"):
                events[str(rec["read_id"])] = rec

    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
    tables = find_read_tables(lines)
    if not tables:
        print("未找到读据表（表头须含「文件路径」与「原文引句」）")
        return 1

    failed = 0
    total = 0
    for t, (header, rows) in enumerate(tables, start=1):
        print("—— 表 %d ——" % t)
        for i, line in enumerate(rows, start=1):
            row = cells(line)
            if all(set(c) <= set("-: ") for c in row):
                continue
            total += 1
            status, detail = check_row(row, header, md.parent, snapshot_dir,
                                       md.parent.name, events, args.require_read_id)
            if status == "FAIL":
                failed += 1
            print("[%s] 第 %d 行：%s" % (status, i, detail))

    print("\n合计：%d 表，%d 行，失败 %d 行。" % (len(tables), total, failed))
    if args.report:
        return 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
