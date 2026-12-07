#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""齐查：该有的件在不在、表头齐不齐、必填格空不空、件数对不对。

档型给出角色表：source、plan、result、audit、display、record。
本查只认角色，不认 D-1-x。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, WARN, col, ensure_utf8, finding, find_table, load_profile,
    parse_tables, read_text, role_path, role_tables, row_get,
)

NAME = "齐查"
PLACEHOLDERS = {"待补", "待填", "待复算", "TBD", "TODO", "未填", "空"}
ROLES = ("source", "plan", "result", "audit", "display", "record")
CARD_FIELDS = ("步号", "动作", "输入", "产出", "判据行", "禁止读项", "批次")


def run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    out: list[dict] = []

    for role in ROLES:
        p = role_path(step_dir, profile, role)
        if not p:
            out.append(finding(step, NAME, "missing_artifact",
                               f"缺 {role}（{profile['artifacts'][role]['glob']}）",
                               severity=FAIL))
            continue
        text = read_text(p)
        if not text.strip():
            out.append(finding(step, NAME, "empty_file", f"{role} 为空",
                               file=p.name, severity=FAIL))
            continue
        tables = parse_tables(text)
        for cols in role_tables(profile, role):
            if not find_table(tables, *cols):
                out.append(finding(step, NAME, "missing_table",
                                   f"{role} 缺表头：{'／'.join(cols)}",
                                   file=p.name, severity=FAIL))
        for t in tables:
            for ln, cells in t["rows"]:
                for c in cells:
                    if c.strip() in PLACEHOLDERS:
                        out.append(finding(step, NAME, "placeholder",
                                           f"占位符「{c.strip()}」",
                                           file=p.name, line=ln, severity=FAIL))

    card = Path(step_dir) / "路由卡.md"
    if not card.is_file():
        out.append(finding(step, NAME, "missing_card", "缺路由卡",
                           severity=FAIL if ctx.get("mode") == "strict" else WARN))
    else:
        ct = read_text(card)
        for key in CARD_FIELDS:
            if key not in ct:
                out.append(finding(step, NAME, "card_field",
                                   f"路由卡缺栏：{key}", file=card.name, severity=FAIL))
        m = re.search(r"\|\s*动作\s*\|\s*([^|]+)\|", ct)
        if m and re.search(r"[并及、+＋]|同时", m.group(1)):
            out.append(finding(step, NAME, "not_atomic",
                               f"动作栏含并列：{m.group(1).strip()}",
                               file=card.name, severity=FAIL))

    p_audit = role_path(step_dir, profile, "audit")
    if p_audit:
        text = read_text(p_audit)
        m = re.search(re.escape(col(profile, "audit_count")) + r"\s*[:：]?\s*(\d+)", text)
        t = find_table(parse_tables(text), col(profile, "audit_doc"))
        if m and t:
            rows = [
                r for r in t["rows"]
                if "本记录" not in row_get(r[1], t["header"], col(profile, "audit_doc"))
            ]
            if int(m.group(1)) != len(rows):
                out.append(finding(
                    step, NAME, "count_mismatch",
                    f"被审件数 {m.group(1)} 与行数 {len(rows)} 不符",
                    file=p_audit.name, line=t["line"], severity=FAIL,
                ))

    return out


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 01-齐查.py <步目录> [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    fs = run(sys.argv[1], {"mode": "legacy", "profile": profile})
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


if __name__ == "__main__":
    sys.exit(main())
