#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""时间回填：从读/发布事件或子代理 start/done 算起止，默认只报建议。

用法：python 38-时间回填.py --task-root <根> --step-dir <步目录>
        [--reader-events] [--apply]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_process_doc  # noqa: E402

TIME_RE = re.compile(r"开始\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}).*?结束\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})")
DT_FMTS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M")


def parse_dt(s):
    for fmt in DT_FMTS:
        try:
            return datetime.strptime(str(s).strip(), fmt)
        except ValueError:
            continue
    return None


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--reader-events", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    step = step_dir.name
    d3 = find_process_doc(step_dir, "D-1-3", step)
    if not d3.is_file():
        print(f"缺结果件：{d3}")
        return 2

    starts, ends = [], []
    if args.reader_events:
        p = root / "子代理台账.jsonl"
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if str(rec.get("step")) != step:
                    continue
                dt = parse_dt(rec.get("ts"))
                if not dt:
                    continue
                if rec.get("event") == "start":
                    starts.append(dt)
                elif rec.get("event") in ("done", "finish"):
                    ends.append(dt)
    else:
        p = root / "取证事件.jsonl"
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if str(rec.get("step")) != step:
                    continue
                dt = parse_dt(rec.get("ts"))
                if not dt:
                    continue
                if rec.get("event") == "read":
                    starts.append(dt)
                elif rec.get("event") == "publish":
                    ends.append(dt)
    if not starts or not ends:
        print(f"[FAIL] {step} 缺事件：start {len(starts)}，end {len(ends)}")
        return 1
    first, last = min(starts), max(ends)
    if first >= last:
        first = last - timedelta(minutes=1)
    start_s = first.strftime("%Y-%m-%d %H:%M")
    end_s = last.strftime("%Y-%m-%d %H:%M")
    print(f"{step} 建议起止：{start_s} 至 {end_s}")
    if not args.apply:
        return 0
    text = d3.read_text(encoding="utf-8", errors="replace")
    if not TIME_RE.search(text):
        print("D-1-3 找不到起止")
        return 1
    text = TIME_RE.sub(f"开始 {start_s}；结束 {end_s}", text, count=1)
    d3.write_text(text, encoding="utf-8")
    print(f"已回填 {d3.name}，指纹 {hashlib.sha256(d3.read_bytes()).hexdigest()[:8]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
