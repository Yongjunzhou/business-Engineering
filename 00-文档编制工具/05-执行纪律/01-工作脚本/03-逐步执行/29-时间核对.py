#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""时间核对：D-1 起止、文件 mtime、五查台账三处同源。

用法：
    python 29-时间核对.py --task-root <任务根> --step-dir <步目录> [--now "YYYY-MM-DD HH:MM"] [--all-events]

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import find_process_doc  # noqa: E402

TIME_RE = re.compile(
    r"开始\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}(?::\d{2})?)"
    r".*?结束\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}(?::\d{2})?)"
)


def parse_dt(text: str) -> datetime | None:
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def batch_issued(task_root: Path) -> datetime | None:
    """本批次开机时刻；重跑时只看这一刻以后的事件，不把旧批次的读音算进来。"""
    p = task_root / "批次状态.json"
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    return parse_dt(str(d.get("issued_at", "")))


def rework_steps(task_root: Path) -> set[str]:
    """返工段内的步骤：本批是返工批次时，步骤时间线用该步全量事件，不按 issued_at 截断。"""
    p = task_root / "批次状态.json"
    if not p.is_file():
        return set()
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return set()
    return {str(x) for x in (d.get("rework_range") or [])}


def row_times(text: str) -> list[tuple[str, str]]:
    """D-1-3 表内「起止时间」列的时:分[:秒]对，用于核起止与行时间。"""
    out: list[tuple[str, str]] = []
    header = None
    idx = None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            if "起止时间" in cells:
                header, idx = cells, cells.index("起止时间")
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if idx is None or idx >= len(cells):
            continue
        m = re.search(
            r"(\d{1,2}:\d{2}(?::\d{2})?)\s*[–—\-~－]\s*(\d{1,2}:\d{2}(?::\d{2})?)",
            cells[idx])
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def mtime(p: Path) -> datetime:
    return datetime.fromtimestamp(p.stat().st_mtime)


PROCESS_STEPS = (
    "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8", "1.9",
    "2.1", "2.2", "2.3", "2.4", "2.5", "2.6",
    "3.1", "3.2", "3.3", "3.4", "3.5",
)


def draft_guard(task_root: Path) -> list[str]:
    """草案早于第一至第三关产出，按先斩后奏报；4.4 之前不该有正文草案。"""
    drafts = [
        p for p in task_root.rglob("*草案*.md")
        if "归档" not in p.parts and "_archive" not in p.parts
    ]
    if not drafts:
        return []
    times: list[float] = []
    for name in PROCESS_STEPS:
        d = task_root / name
        if d.is_dir():
            times.extend(p.stat().st_mtime for p in d.rglob("*.md"))
    if not times:
        return []
    latest = max(times)
    out = []
    for p in drafts:
        if p.stat().st_mtime < latest:
            out.append(
                f"草案早于工序产出：{p.name} {mtime(p):%H:%M} < 工序最晚 "
                f"{datetime.fromtimestamp(latest):%H:%M}")
    return out


def ledger_times(task_root: Path, step: str) -> list[datetime]:
    p = task_root / "五查运行台账.jsonl"
    out = []
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        rec_step = str(rec.get("step", ""))
        run_steps = rec.get("steps") if isinstance(rec.get("steps"), dict) else {}
        if (rec_step != step
                and step not in run_steps
                and str(rec.get("step_dir", "")).rstrip("/\\").split("/")[-1] != step):
            continue
        for key in ("ts", "at", "time"):
            if rec.get(key):
                dt = parse_dt(str(rec[key]))
                if dt:
                    out.append(dt)
                    break
    return sorted(out)



def ledger_field_fails(task_root: Path, cutoff=None) -> list[str]:
    """五查运行台账每条须有 run_id、command 与 exit；卡事件不核。

    cutoff 非空时只看本批开始之后的记录，旧批事件不追认。
    null 与字符串 None、null 都按缺值算；非卡记录缺 run_id 也报，不静默跳过。
    """
    p = task_root / "五查运行台账.jsonl"
    if not p.is_file():
        return ["缺五查运行台账，运行字段无法核"]
    out: list[str] = []
    n = 0
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "card":
            continue
        if cutoff is not None:
            dt = parse_dt(str(rec.get("ts", "")))
            if dt and dt < cutoff:
                continue
        n += 1
        bad = [k for k in ("run_id", "command", "exit")
               if rec.get(k) is None
               or str(rec.get(k)).strip().lower() in ("", "none", "null")]
        if bad:
            out.append(f"运行台账第 {n} 条缺 {'、'.join(bad)}")
    if n == 0:
        out.append("运行台账没有本批五查运行记录")
    return out

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--now", default="")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--reader-events", action="store_true")
    ap.add_argument("--require-events", action="store_true")
    ap.add_argument("--tolerance-minutes", type=int, default=10)
    ap.add_argument("--all-events", action="store_true",
                    help="跨批重查：不按本批 issued_at 截断事件")
    ap.add_argument("--require-ledger-fields", action="store_true",
                    help="核五查运行台账每条有 run_id、command 与 exit")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    step = step_dir.name
    now = parse_dt(args.now) if args.now else datetime.now()
    issued = batch_issued(task_root)
    # 返工段内的步骤按全量事件核：批次重发只重置新步的时间原点，不改已做步骤的历程。
    cutoff = None if (args.all_events or step in rework_steps(task_root)) else issued
    if now is None:
        print("--now 解析不了")
        return 2

    out: list[str] = []
    result = find_process_doc(step_dir, "D-1-3", step)
    if not result.is_file():
        print(f"缺执行结果记录：{result}")
        return 2
    m = TIME_RE.search(result.read_text(encoding="utf-8", errors="replace"))
    if not m:
        print("D-1-3 找不到起止时间")
        return 2
    start, end = parse_dt(m.group(1)), parse_dt(m.group(2))
    if not start or not end:
        print("D-1-3 起止时间解析不了")
        return 2
    if start >= end:
        out.append(f"起止时间倒置：{start} 至 {end}")
    for label, dt in (("开始", start), ("结束", end)):
        if dt > now + timedelta(seconds=60):
            out.append(f"{label}时间在未来：{dt:%Y-%m-%d %H:%M}，现在 {now:%Y-%m-%d %H:%M}")

    rows = row_times(result.read_text(encoding="utf-8", errors="replace"))
    if rows:
        day = start.strftime("%Y-%m-%d")
        row_starts = [parse_dt(f"{day} {a}") for a, _ in rows]
        row_ends = [parse_dt(f"{day} {b}") for _, b in rows]
        row_starts = [t for t in row_starts if t]
        row_ends = [t for t in row_ends if t]
        if row_starts and start > min(row_starts) + timedelta(minutes=2):
            out.append(
                f"开始晚于首行起：记录 {start:%H:%M}，首行 {min(row_starts):%H:%M}")
        if row_ends and end < max(row_ends) - timedelta(minutes=2):
            out.append(
                f"结束早于末行止：记录 {end:%H:%M}，末行 {max(row_ends):%H:%M}")

    if args.reader_events:
        led = task_root / "子代理台账.jsonl"
        starts, dones = [], []
        if led.is_file():
            for line in led.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if str(rec.get("step", "")) != step:
                    continue
                dt = parse_dt(str(rec.get("ts", "")))
                if not dt or (cutoff and dt < cutoff):
                    continue
                if rec.get("event") == "start":
                    starts.append(dt)
                elif rec.get("event") in ("done", "finish"):
                    dones.append(dt)
        if not starts or not dones:
            out.append("读者试读缺子代理 start/done 事件")
        else:
            first, last = min(starts), max(dones)
            tol = timedelta(minutes=args.tolerance_minutes)
            if abs((start - first).total_seconds()) > tol.total_seconds():
                out.append(f"开始时间与子代理 start 不符：记录 {start:%H:%M}，事件 {first:%H:%M}")
            if abs((end - last).total_seconds()) > tol.total_seconds():
                out.append(f"结束时间与子代理 done 不符：记录 {end:%H:%M}，事件 {last:%H:%M}")
        if out:
            for line in out:
                print(f"[FAIL] {line}")
            return 1
        print(f"[PASS] 读者时间绑子代理事件：{step} {start:%H:%M} 至 {end:%H:%M}")
        return 0

    if not args.pilot:
        files = sorted(step_dir.glob("D-1-*.md")) + sorted(step_dir.glob(f"{step}-产出.md"))
        for p in files:
            if mtime(p) > now + timedelta(seconds=60):
                out.append(f"mtime 在未来：{p.name} {mtime(p):%Y-%m-%d %H:%M}")

        src = next((p for p in files if p.name.startswith("D-1-1")), None)
        res = result
        aud = next((p for p in files if p.name.startswith("D-1-4")), None)
        if src and res and mtime(src) > mtime(res):
            out.append(f"源证 mtime 晚于结果：{src.name} {mtime(src):%H:%M} > {res.name} {mtime(res):%H:%M}")
        if res and aud and mtime(aud) < mtime(res):
            out.append(f"审核件 mtime 早于结果：{aud.name} {mtime(aud):%H:%M} < {res.name} {mtime(res):%H:%M}")

        ledger = ledger_times(task_root, step)
        if ledger:
            last = ledger[-1]
            if start > last + timedelta(minutes=10):
                out.append(f"记录开始晚于台账：开始 {start:%H:%M}，台账最后 {last:%H:%M}")
            if end > last + timedelta(minutes=10):
                out.append(f"记录结束晚于台账：结束 {end:%H:%M}，台账最后 {last:%H:%M}")

    ev_path = task_root / "取证事件.jsonl"
    reads, pubs = [], []
    read_by_id: dict[str, dict] = {}
    basis_pubs: list[dict] = []
    if ev_path.is_file():
        for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if str(rec.get("step", "")) != step:
                continue
            dt = parse_dt(str(rec.get("ts", "")))
            if not dt or (cutoff and dt < cutoff):
                continue
            if rec.get("event") == "read":
                reads.append(dt)
                if rec.get("read_id"):
                    read_by_id[str(rec["read_id"])] = rec
            elif rec.get("event") == "publish":
                pubs.append(dt)
                if rec.get("read_basis"):
                    basis_pubs.append(rec)
    for rec in basis_pubs:
        pub_t = parse_dt(str(rec.get("ts", "")))
        basis = rec.get("read_basis") or {}
        for rid in basis.get("read_ids") or []:
            rr = read_by_id.get(str(rid))
            if not rr:
                out.append(f"内容发布所依据的 read_id 不在台账：{rid}")
                continue
            rt = parse_dt(str(rr.get("ts", "")))
            if pub_t and rt and rt > pub_t:
                out.append(f"内容发布早于所依据的读事件：{rid} "
                           f"{rt:%H:%M:%S} > {pub_t:%H:%M:%S}")
    tol = timedelta(minutes=args.tolerance_minutes)
    if reads and pubs:
        first_read, last_pub = min(reads), max(pubs)
        if abs((start - first_read).total_seconds()) > tol.total_seconds():
            out.append(f"开始时间与首条读事件不符：记录 {start:%H:%M}，事件 {first_read:%H:%M}")
        if abs((end - last_pub).total_seconds()) > tol.total_seconds():
            out.append(f"结束时间与最后发布事件不符：记录 {end:%H:%M}，事件 {last_pub:%H:%M}")
    elif args.require_events:
        out.append("缺本步读/发布事件，时间无法与取证台账对齐")
    else:
        print("[WARN] 缺本步读/发布事件，时间未与台账绑定")

    out.extend(draft_guard(task_root))
    if args.require_ledger_fields:
        out.extend(ledger_field_fails(task_root, cutoff))

    if out:
        for line in out:
            print(f"[FAIL] {line}")
        return 1
    print(f"[PASS] 时间三处同源：{step} {start:%H:%M} 至 {end:%H:%M}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
