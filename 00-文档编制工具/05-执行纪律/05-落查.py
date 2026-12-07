#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落查：声称的位置打不打得开、指纹对不对、有没有运行台账。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, SEC_RE, SKIP_WORDS, WARN, col, ensure_utf8, finding, find_table,
    find_task_root, load_profile, parse_tables, read_text, resolve_location,
    role_path, row_get, sha8,
)

NAME = "落查"
FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")
CLAUSE_RE = re.compile(r"(^\d{2}\s*号|\d{2}\s*号\s*[§\d]|§|ISO|GB)")


def looks_location(v: str) -> bool:
    return bool(re.search(
        r"(\.md\b|/|\\|D-1-|展示件|入口文件|临时|第[一二三四五六七八九十]+[节章]|第\d+关)",
        v,
    ))


def is_clause_ref(v: str) -> bool:
    return bool(CLAUSE_RE.search(v))


def _parts(v: str) -> list[str]:
    if SEC_RE.match(v):
        return [v]
    return [x.strip() for x in re.split(r"[、，;；]", v) if x.strip()]


def _specs(profile):
    return [
        ("source", col(profile, "claim"), True),
        ("plan", col(profile, "plan_output"), False),
        ("result", col(profile, "result_output"), False),
        ("display", col(profile, "display_target"), False),
    ]


def run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    task_root = ctx.get("task_root") or find_task_root(step_dir)
    out: list[dict] = []
    d_src = role_path(step_dir, profile, "source")

    for role, colname, base_source in _specs(profile):
        p = role_path(step_dir, profile, role)
        if not p:
            continue
        t = find_table(parse_tables(read_text(p)), colname)
        if not t:
            continue
        for ln, cells in t["rows"]:
            raw = row_get(cells, t["header"], colname)
            if not raw or raw in SKIP_WORDS:
                continue
            for v in _parts(raw):
                if v in SKIP_WORDS or is_clause_ref(v) or not looks_location(v):
                    continue
                loc = resolve_location(
                    v, step_dir, task_root,
                    base_file=(d_src if base_source else None),
                )
                if not loc:
                    out.append(finding(
                        step, NAME, "location_not_found",
                        f"落点打不开：{v}", file=p.name, line=ln,
                        severity=FAIL,
                    ))

    d_disp = role_path(step_dir, profile, "display")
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
                    out.append(finding(
                        step, NAME, "bad_fp", f"指纹非八位：{fp}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))
                    continue
                loc = resolve_location(v, step_dir, task_root)
                if not loc:
                    out.append(finding(
                        step, NAME, "fp_target_missing",
                        f"指纹所指落点打不开：{v}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))
                    continue
                actual = sha8(loc["path"])
                if actual.lower() != fp.lower():
                    out.append(finding(
                        step, NAME, "fp_mismatch",
                        f"指纹不符：记录 {fp}，实际 {actual}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))

    if ctx.get("mode") == "strict" and not ctx.get("ledger_exists"):
        out.append(finding(step, NAME, "no_ledger", "无运行台账（门禁会拦）",
                           severity=WARN))

    return out


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 05-落查.py <步目录> [--strict] [--profile 档型]")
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
