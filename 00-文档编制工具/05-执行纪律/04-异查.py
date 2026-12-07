#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""异查：是不是模板批量生成。

四样判据：同名角色两两相似度过高、引句多样性过低、起止时间撞车、步特有信息过少。
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    FAIL, WARN, col, ensure_utf8, finding, find_table, load_profile,
    normalize, parse_tables, read_text, role_path, row_get,
)

NAME = "异查"


def _sig_lines(path) -> set[str]:
    out = set()
    for line in read_text(path).splitlines():
        s = line.strip()
        if not s or set(s) <= set("|-: "):
            continue
        s = re.sub(r"\d{4}-\d{2}-\d{2}", "", s)
        s = re.sub(r"\d+\.\d+", "", s)
        s = re.sub(r"\s+", "", s)
        out.add(s)
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _quotes(step_dir, profile) -> list[str]:
    p = role_path(step_dir, profile, "source")
    if not p:
        return []
    t = find_table(
        parse_tables(read_text(p)),
        col(profile, "file"), col(profile, "quote"),
    )
    if not t:
        return []
    out = []
    for _, cells in t["rows"]:
        q = row_get(cells, t["header"], col(profile, "quote")).strip("「」“”\"' ")
        if q and q not in ("无", "—"):
            out.append(normalize(q))
    return out


def run_batch(steps: list[Path], ctx: dict) -> list[dict]:
    profile = ctx.get("profile") or load_profile()
    th = profile.get("thresholds", {})
    sim_line = th.get("similarity", 0.8)
    quote_div = th.get("quote_diversity", 0.5)
    time_coll = th.get("time_collision", 0.3)
    out: list[dict] = []

    for role in profile.get("artifacts", {}):
        sigs = {}
        for s in steps:
            p = role_path(s, profile, role)
            if p:
                sigs[Path(s).name] = _sig_lines(p)
        names = list(sigs)
        pairs = 0
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                r = _jaccard(sigs[names[i]], sigs[names[j]])
                if r >= sim_line:
                    pairs += 1
                    if pairs <= 10:
                        out.append(finding(
                            names[i], NAME, "similar_pair",
                            f"{role} 件 {names[i]} 与 {names[j]} 相似度 {r:.2f}",
                            severity=FAIL,
                        ))
        if pairs > 10:
            out.append(finding(
                "-", NAME, "similar_many",
                f"{role} 件相似对共 {pairs} 对（仅列前 10）",
                severity=FAIL,
            ))

    quotes = []
    for s in steps:
        quotes.extend(_quotes(s, profile))
    if len(quotes) >= 3:
        ratio = len(set(quotes)) / len(quotes)
        if ratio < quote_div:
            out.append(finding(
                "-", NAME, "quote_diversity",
                f"引句多样性 {ratio:.2f}（{len(set(quotes))}/{len(quotes)}）",
                severity=FAIL,
            ))

    times = []
    for s in steps:
        p = role_path(s, profile, "result")
        if not p:
            continue
        m = re.search(r"开始\s*([^\n；;]+)", read_text(p))
        if m:
            times.append(m.group(1).strip())
    if len(times) >= 3:
        top, n = Counter(times).most_common(1)[0]
        if n / len(times) > time_coll:
            out.append(finding(
                "-", NAME, "timestamp_collision",
                f"{n}/{len(times)} 步起止时间相同：{top}",
                severity=FAIL,
            ))

    return out


def run(step_dir, ctx: dict) -> list[dict]:
    profile = ctx.get("profile") or load_profile()
    step = Path(step_dir).name
    th = profile.get("thresholds", {})
    spec_min = th.get("specificity", 3)
    out: list[dict] = []
    for role in ("source", "plan"):
        p = role_path(step_dir, profile, role)
        if not p:
            continue
        text = read_text(p)
        markers = sum([
            step in text,
            bool(re.search(r"\.md\b", text)),
            bool(re.search(r"\b\d{2,4}\b", re.sub(re.escape(step), "", text))),
            bool(re.search(r"[0-9a-f]{8}", text)),
            bool(re.search(r"第[一二三四五六七八九十]+[节章]", text)),
            bool(re.search(r"[一-鿿]{8,}", text)),
        ])
        if markers < spec_min:
            out.append(finding(
                step, NAME, "low_specificity",
                f"{role} 件步特有信息 {markers}/6",
                file=p.name, severity=WARN,
            ))
    return out


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-异查.py <批次根目录> [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    root = Path(sys.argv[1])
    glob = profile["steps"]["discover"]
    steps = sorted({p.parent for p in root.rglob(glob)})
    ctx = {"profile": profile}
    fs = run_batch(steps, ctx) + [x for s in steps for x in run(s, ctx)]
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


if __name__ == "__main__":
    sys.exit(main())
