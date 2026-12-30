#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依据锁：入口页依据登记的指纹与现行件比；变了须有 source_rebind 登记。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from 脚本底座 import ROOT, find_entry_file, parse_tables, read_text, sha8
import 判据摘录

FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")


entry_file = find_entry_file


def read_sources(task_root) -> list[dict]:
    p = entry_file(task_root)
    if not p:
        return []
    for t in parse_tables(read_text(p)):
        header = [h.strip() for h in t["header"]]
        if not any("指纹" in h for h in header):
            continue
        if not any(("路径" in h or "文件" in h) for h in header):
            continue
        out = []
        for _, row in t["rows"]:
            rec = {}
            for i, h in enumerate(header):
                v = row[i].strip().strip("`") if i < len(row) else ""
                if "路径" in h or "文件" in h:
                    rec["path"] = v
                elif "指纹" in h:
                    rec["fp"] = v
                elif "版本" in h:
                    rec["version"] = v
            if rec.get("path") and FP_RE.match(str(rec.get("fp") or "")):
                out.append(rec)
        return out
    return []


def rebinds(task_root) -> set[tuple[str, str]]:
    p = Path(task_root) / "开关台账.jsonl"
    if not p.is_file():
        return set()
    out = set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "source_rebind":
            out.add((str(Path(str(rec.get("path"))).resolve()),
                     str(rec.get("fp") or "")))
    return out


def source_problems(task_root) -> list[str]:
    rows = read_sources(task_root)
    if not rows:
        return []
    done = rebinds(task_root)
    out = []
    for r in rows:
        p = Path(str(r["path"]))
        p = p.resolve() if p.is_absolute() else (ROOT / p).resolve()
        rec = 判据摘录.source_record(r["path"])
        if rec is not None:
            actual = str(rec.get("fp") or "")
        else:
            if not p.is_file():
                continue
            actual = sha8(p)
        if actual.lower() == str(r["fp"]).lower():
            continue
        if (str(p), actual) in done:
            continue
        out.append(f"依据版本变了：{r['path']} 登记 {r['fp']}，现行 {actual}；"
                   "先 批次管理 依据 登记换版")
    return out
