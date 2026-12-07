#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真查：引句在不在标称行段、指纹对不对、是不是为这一步取的。

09 号读据核对是正本；本查调用它，另加两样：引句全批唯一、引句与步骤有词面承接。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, ROOT, bigrams, col, ensure_utf8, finding, find_table, load_profile,
    normalize, parse_ranges, parse_tables, read_text, resolve_file,
    role_path, row_get, row_has, sha8,
)

NAME = "真查"
FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def read_evidence(step_dir, profile: dict):
    p = role_path(step_dir, profile, "source")
    if not p:
        return [], None
    t = find_table(
        parse_tables(read_text(p)),
        col(profile, "file"), col(profile, "quote"),
    )
    rows = []
    if t:
        for ln, cells in t["rows"]:
            rows.append({
                "line": ln,
                "path": row_get(cells, t["header"], col(profile, "file")),
                "spec": row_get(cells, t["header"], col(profile, "line")),
                "fp": row_get(cells, t["header"], col(profile, "fp")),
                "quote": row_get(cells, t["header"], col(profile, "quote"))
                          .strip("「」“”\"' "),
                "retrieval": (row_get(cells, t["header"], col(profile, "retrieval"))
                              if row_has(t["header"], col(profile, "retrieval")) else ""),
            })
    return rows, p


def step_claim(step_dir, profile: dict) -> str:
    parts = [Path(step_dir).name]
    p = role_path(step_dir, profile, "source")
    if p:
        parts.extend(read_text(p).splitlines()[:5])
    card = Path(step_dir) / "路由卡.md"
    if card.is_file():
        ct = read_text(card)
        for m in re.finditer(r"\|\s*(动作|判据行|产出)\s*\|\s*([^|]+)\|", ct):
            parts.append(m.group(2))
    return " ".join(parts)


def _hit(quote: str, lines: list[str], ranges: list[tuple[int, int]]) -> bool:
    for a, b in ranges:
        seg = "\n".join(lines[a - 1:b])
        if quote in seg or normalize(quote) in normalize(seg):
            return True
    return False


def run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    out: list[dict] = []
    rows, src = read_evidence(step_dir, profile)
    if src is None:
        return [finding(step, NAME, "missing_evidence", "缺 source 件", severity=FAIL)]
    if not rows:
        return [finding(step, NAME, "no_read_rows", "读据表无行",
                        file=src.name, severity=FAIL)]

    claim = step_claim(step_dir, profile)

    for r in rows:
        path_text, quote = r["path"], r["quote"]
        if quote in ("无", "—", "") and r["retrieval"].strip():
            continue

        p = resolve_file(path_text, [Path(step_dir)])
        if not p:
            out.append(finding(step, NAME, "file_not_found",
                               f"文件找不到：{path_text}",
                               file=src.name, line=r["line"], severity=FAIL))
            continue

        ranges = parse_ranges(r["spec"])
        if not ranges:
            out.append(finding(step, NAME, "bad_range",
                               f"行号不可解析：{r['spec']}",
                               file=src.name, line=r["line"], severity=FAIL))
            continue

        if not FP_RE.match(r["fp"]):
            out.append(finding(step, NAME, "bad_fp",
                               f"指纹不合八位：{r['fp'] or '空'}",
                               file=src.name, line=r["line"], severity=FAIL))
        else:
            actual = sha8(p)
            if actual.lower() != r["fp"].lower():
                out.append(finding(step, NAME, "fp_mismatch",
                                   f"指纹不符：记录 {r['fp']}，实际 {actual}",
                                   file=src.name, line=r["line"], severity=FAIL))

        if not _hit(quote, read_text(p).splitlines(), ranges):
            out.append(finding(step, NAME, "quote_not_in_range",
                               f"引句不在标称行段：{quote[:36]}",
                               file=src.name, line=r["line"], severity=FAIL))

        if quote and len(quote) >= 6 and not (bigrams(quote) & bigrams(claim)):
            out.append(finding(step, NAME, "quote_irrelevant",
                               f"引句与步骤无词面承接：{quote[:36]}",
                               file=src.name, line=r["line"], severity=FAIL))

    if ctx.get("run09", True):
        cmd = [sys.executable,
               str(ROOT / "00-文档编制工具" / "03-形式扫描" / "09-读据核对.py"),
               str(src)]
        snap = ctx.get("snapshot_dir")
        if snap:
            cmd += ["--snapshot-dir", str(snap)]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            tail = [x for x in (r.stdout or "").strip().splitlines() if x][-3:]
            out.append(finding(step, NAME, "check09",
                               f"09 号退出 {r.returncode}：{' / '.join(tail)}",
                               file=src.name, severity=FAIL))

    return out


def uniqueness(steps: list[Path], profile: dict | None = None) -> list[dict]:
    """引句全批唯一。同一条款管多步的，须引不同句子或写指针，不得重抄。"""
    profile = profile or load_profile()
    seen: dict[tuple, list[tuple[str, int]]] = {}
    for s in steps:
        rows, _ = read_evidence(s, profile)
        for r in rows:
            q = normalize(r["quote"])
            if not q or q in ("无", "—"):
                continue
            key = (q, normalize(r["spec"]), r["path"].strip())
            seen.setdefault(key, []).append((Path(s).name, r["line"]))

    out: list[dict] = []
    for key, uses in seen.items():
        names = {u[0] for u in uses}
        if len(names) < 2:
            continue
        for st, ln in uses:
            out.append(finding(st, NAME, "evidence_reused",
                               f"同一引句被 {len(names)} 步复用：{key[0][:36]}",
                               line=ln, severity=FAIL))
    return out


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 02-真查.py <步目录> [--snapshot-dir DIR] [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    ctx = {"run09": True, "mode": "legacy", "profile": profile}
    if "--snapshot-dir" in sys.argv:
        i = sys.argv.index("--snapshot-dir")
        ctx["snapshot_dir"] = sys.argv[i + 1]
    fs = run(sys.argv[1], ctx)
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


if __name__ == "__main__":
    sys.exit(main())
