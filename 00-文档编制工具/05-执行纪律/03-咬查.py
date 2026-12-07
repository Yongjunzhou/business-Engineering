#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""咬查：三证互相指不指得认。

源证、迹证、果证落在同一组落点与同一条时间线上。只认角色，不认 D-1-x。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, SKIP_WORDS, col, ensure_utf8, finding, find_table,
    find_task_root, load_profile, mtime_dt, parse_start_end, parse_tables,
    read_text, resolve_location, role_path, row_get, sha8, to_datetime,
)

NAME = "咬查"
FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def _locations(step_dir, profile, role: str) -> list[tuple[int, str]]:
    colname = {
        "source": col(profile, "claim"),
        "plan": col(profile, "plan_output"),
        "result": col(profile, "result_output"),
        "display": col(profile, "display_target"),
    }.get(role)
    if not colname:
        return []
    p = role_path(step_dir, profile, role)
    if not p:
        return []
    t = find_table(parse_tables(read_text(p)), colname)
    if not t:
        return []
    out = []
    for ln, cells in t["rows"]:
        v = row_get(cells, t["header"], colname)
        if v and v not in SKIP_WORDS:
            out.append((ln, v))
    return out


def _keys(step_dir, vals, task_root, base_file=None) -> dict[str, str]:
    out = {}
    for _, v in vals:
        loc = resolve_location(v, step_dir, task_root, base_file=base_file)
        if loc:
            out[str(loc["path"].resolve())] = v
    return out


def run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    task_root = ctx.get("task_root") or find_task_root(step_dir)
    out: list[dict] = []

    d_src = role_path(step_dir, profile, "source")
    d_plan = role_path(step_dir, profile, "plan")
    d_res = role_path(step_dir, profile, "result")
    d_aud = role_path(step_dir, profile, "audit")
    d_disp = role_path(step_dir, profile, "display")
    d_rec = role_path(step_dir, profile, "record")

    k_src = _keys(step_dir, _locations(step_dir, profile, "source"),
                  task_root, base_file=d_src)
    k_plan = _keys(step_dir, _locations(step_dir, profile, "plan"), task_root)
    k_res = _keys(step_dir, _locations(step_dir, profile, "result"), task_root)

    if k_plan and k_res:
        for key, raw in k_plan.items():
            if key not in k_res:
                out.append(finding(step, NAME, "plan_result_mismatch",
                                   f"计划产出未在结果记录出现：{raw}",
                                   file=d_plan.name if d_plan else None,
                                   severity=FAIL))
    if k_src and k_res and not (set(k_src) & set(k_res)):
        out.append(finding(step, NAME, "evidence_output_mismatch",
                           "源证落实落点与结果产出落点无交集",
                           file=d_src.name if d_src else None, severity=FAIL))

    timing = profile.get("timing", {})
    min_seconds = timing.get("min_step_seconds", 60)
    tolerance = timing.get("mtime_tolerance_minutes", 10) * 60

    if ctx.get("mode") == "strict" and d_src and d_res:
        t_src, t_res = mtime_dt(d_src), mtime_dt(d_res)
        if (t_res - t_src).total_seconds() < min_seconds:
            out.append(finding(step, NAME, "too_fast",
                               f"源证到迹证只隔 {(t_res - t_src).total_seconds():.0f} 秒",
                               file=d_res.name, severity=FAIL))
        artifacts = {str(p.resolve()) for p in
                     (d_src, d_plan, d_res, d_aud, d_disp, d_rec) if p}
        for key in set(k_plan) | set(k_res):
            if key in artifacts:
                continue
            tp = mtime_dt(key)
            if not (t_src <= tp <= t_res):
                out.append(finding(step, NAME, "mtime_order",
                                   f"产出时间不在源证与迹证之间：{Path(key).name}",
                                   file=d_res.name, severity=FAIL))
        for p in (d_aud, d_disp, d_rec):
            if p and mtime_dt(p) < t_res:
                out.append(finding(step, NAME, "mtime_order",
                                   f"{p.name} 早于结果记录",
                                   file=p.name, severity=FAIL))

    if d_res:
        text_res = read_text(d_res)
        start, end = parse_start_end(text_res)
        t_res = mtime_dt(d_res)
        ds = to_datetime(start[0], start[1], fallback=t_res) if start else None
        de = to_datetime(end[0], end[1], fallback=t_res) if end else None
        if ds and de:
            if ds >= de:
                out.append(finding(step, NAME, "time_reversed",
                                   f"起止时间倒置：{start} 至 {end}",
                                   file=d_res.name, severity=FAIL))
            if ctx.get("mode") == "strict" and abs((ds - t_res).total_seconds()) > tolerance:
                out.append(finding(step, NAME, "time_mtime_gap",
                                   f"记录开始 {start[1]} 与文件时间 {t_res:%H:%M} 相差超过 {tolerance // 60} 分钟",
                                   file=d_res.name, severity=FAIL))
        elif ctx.get("mode") == "strict":
            out.append(finding(step, NAME, "no_timestamp",
                               "结果记录缺起止时间", file=d_res.name, severity=FAIL))

    if d_disp:
        target_col = col(profile, "display_target")
        fp_col = col(profile, "display_fp")
        t = find_table(parse_tables(read_text(d_disp)), target_col, fp_col)
        if t:
            for ln, cells in t["rows"]:
                v = row_get(cells, t["header"], target_col)
                fp = row_get(cells, t["header"], fp_col).strip()
                if fp in ("不适用", ""):
                    continue
                if not FP_RE.match(fp):
                    out.append(finding(step, NAME, "bad_fp",
                                       f"指纹非八位：{fp}",
                                       file=d_disp.name, line=ln, severity=FAIL))
                    continue
                loc = resolve_location(v, step_dir, task_root)
                if not loc:
                    out.append(finding(step, NAME, "fp_target_missing",
                                       f"指纹所指落点打不开：{v}",
                                       file=d_disp.name, line=ln, severity=FAIL))
                    continue
                actual = sha8(loc["path"])
                if actual.lower() != fp.lower():
                    out.append(finding(step, NAME, "fp_mismatch",
                                       f"指纹不符：记录 {fp}，实际 {actual}",
                                       file=d_disp.name, line=ln, severity=FAIL))

    if d_rec:
        id_col = col(profile, "record_step")
        t = find_table(parse_tables(read_text(d_rec)), id_col)
        if t and t["rows"]:
            sid = row_get(t["rows"][0][1], t["header"], id_col).strip()
            if sid and sid != step:
                out.append(finding(step, NAME, "step_id_mismatch",
                                   f"记录步号 {sid} 与目录 {step} 不符",
                                   file=d_rec.name, severity=FAIL))

    return out


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 03-咬查.py <步目录> [--strict] [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    ctx = {"mode": "strict" if "--strict" in sys.argv else "legacy",
           "profile": profile}
    fs = run(sys.argv[1], ctx)
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


if __name__ == "__main__":
    sys.exit(main())
