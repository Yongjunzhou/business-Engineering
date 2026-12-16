#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读迹覆盖：把读迹做成分段台账，供 6.7 整篇通读与 7.1 读者视角通读判读。

用法：
    python 58-读迹覆盖.py 台账 --task-root <根> --document <文件>
        [--step 6.7] [--segment 50] [--out <台账.md>]
    python 58-读迹覆盖.py 核对 --task-root <根> --document <文件>
        [--step 6.7] [--segment 50] [--require 1.0] [--report]

口径：
    读迹取 `取证事件.jsonl` 的 read 事件（文件、行段、read_id、步号、指纹）；
    另收各步 D-1-1 研读记录的读据行（文件路径、行号、read_id、指纹），
    只补事件里没有的 read_id。
    文件指纹与现行稿件不符的旧读迹记为失效，不计入覆盖。
    覆盖按行段计：默认每 50 行一段；段内任一行被读到即该段已覆盖。
    6.7 读的是全篇，7.1 读的也是全篇；两处都以读迹覆盖为判据（7.6.7、7.7.1）。
    自报起止不作证据；没有读迹的，写未读，不写读完。

退出码：台账 0；核对达到要求 0，不足 1；用法或读取错误 2。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_ranges, parse_tables, read_text, sha8  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
STEP_RE = re.compile(r"^\d+\.\d+$")


def resolve_doc(text: str, roots: list[Path]) -> Path:
    p = Path(text)
    if p.is_absolute():
        return p.resolve()
    for root in roots:
        cand = (root / p).resolve()
        if cand.is_file():
            return cand
    return (roots[0] / p).resolve()


def norm_file(text: str, roots: list[Path]) -> Path:
    return resolve_doc(text, roots)


def step_dirs(task_root: Path, steps: list[str]) -> list[Path]:
    out = []
    for p in sorted(task_root.iterdir()):
        if not p.is_dir() or not STEP_RE.match(p.name):
            continue
        if steps and p.name not in steps:
            continue
        out.append(p)
    return out


def event_reads(task_root: Path, roots: list[Path], doc: Path,
                steps: list[str]) -> list[dict]:
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "read":
            continue
        if steps and str(rec.get("step")) not in steps:
            continue
        rid = str(rec.get("read_id") or "").strip()
        if not rid:
            continue
        f = norm_file(str(rec.get("file", "")), roots)
        if f != doc:
            continue
        lines = rec.get("lines") or []
        if len(lines) >= 2:
            a, b = int(lines[0]), int(lines[1])
        elif len(lines) == 1:
            a = b = int(lines[0])
        else:
            q = int(rec.get("quote_line") or 0)
            if not q:
                continue
            a = b = q
        out.append({"read_id": str(rec.get("read_id") or ""),
                    "step": str(rec.get("step") or ""),
                    "a": min(a, b), "b": max(a, b),
                    "fp": str(rec.get("fp") or ""),
                    "ts": str(rec.get("ts") or ""),
                    "source": "取证事件"})
    return out


def event_backing(task_root: Path, steps: list[str]) -> dict[str, list[tuple[int, int, str]]]:
    """read_id → [(起, 止, 指纹)]；读据补录按这三样背书，防借别件的 read_id。"""
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return {}
    out: dict[str, list[tuple[int, int, str]]] = {}
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "read":
            continue
        if steps and str(rec.get("step")) not in steps:
            continue
        rid = str(rec.get("read_id") or "").strip()
        if not rid:
            continue
        lines = rec.get("lines") or []
        if len(lines) >= 2:
            a, b = int(lines[0]), int(lines[1])
        elif len(lines) == 1:
            a = b = int(lines[0])
        else:
            q = int(rec.get("quote_line") or 0)
            if not q:
                continue
            a = b = q
        out.setdefault(rid, []).append((min(a, b), max(a, b), str(rec.get("fp") or "")))
    return out


def ledger_reads(task_root: Path, roots: list[Path], doc: Path,
                 steps: list[str], known: set[str],
                 backed: dict[str, list[tuple[int, int, str]]]) -> list[dict]:
    """读据补录：只认取证事件台账里有的 read_id，且须写指纹。"""
    out = []
    for sd in step_dirs(task_root, steps):
        p = next(sd.glob("D-1-1-*.md"), None)
        if not p:
            continue
        text = read_text(p)
        for t in parse_tables(text):
            h = t["header"]
            if not all(any(k in c for c in h) for k in ("文件路径", "行号", "read_id")):
                continue
            idx = {}
            for name in ("文件路径", "行号", "read_id", "指纹"):
                j = next((i for i, c in enumerate(h) if name in c), None)
                if j is not None:
                    idx[name] = j
            for _, row in t["rows"]:
                get = lambda k: row[idx[k]].strip() if idx.get(k) is not None and idx[k] < len(row) else ""
                rid = get("read_id")
                fp = get("指纹")
                if not rid or not fp:
                    continue                    # 手打引句没有 read_id，按未读
                if rid in known:
                    continue                    # 事件已按本文档计入
                f = resolve_doc(get("文件路径"), roots)
                if f != doc:
                    continue
                rs = parse_ranges(get("行号"))
                if not rs:
                    continue
                a, b = rs[0]
                evs = backed.get(rid) or []
                if not any(efp == fp and ea <= a and b <= eb
                           for ea, eb, efp in evs):
                    continue                    # 台账里没有同一行段与同一指纹的读事件
                out.append({"read_id": rid, "step": sd.name,
                            "a": a, "b": b, "fp": fp,
                            "ts": "", "source": "读据"})
    return out


def segments(total: int, size: int) -> list[tuple[int, int]]:
    out = []
    a = 1
    while a <= total:
        b = min(a + size - 1, total)
        out.append((a, b))
        a = b + 1
    return out


def build(task_root: Path, doc: Path, steps: list[str], size: int) -> dict:
    roots = [task_root, REPO]
    total = len(read_text(doc).splitlines())
    fp = sha8(doc)
    ev = event_reads(task_root, roots, doc, steps)
    known = {r["read_id"] for r in ev if r["read_id"]}
    backed = event_backing(task_root, steps)
    led = ledger_reads(task_root, roots, doc, steps, known, backed)
    valid, stale = [], []
    for r in ev + led:
        if r.get("fp") and r["fp"] != fp:
            stale.append(r)
        else:
            valid.append(r)

    segs = []
    for i, (a, b) in enumerate(segments(total, size), 1):
        hit = [r for r in valid if not (r["b"] < a or r["a"] > b)]
        covered = set()
        for r in hit:
            covered.update(range(max(a, r["a"]), min(b, r["b"]) + 1))
        segs.append({"no": i, "a": a, "b": b, "covered": len(covered),
                     "reads": hit})
    covered_total = sum(s["covered"] for s in segs)
    return {"doc": doc, "fp": fp, "total": total, "segs": segs,
            "valid": valid, "stale": stale,
            "covered": covered_total,
            "ratio": (covered_total / total) if total else 0.0}


def render(res: dict, steps: list[str], size: int) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    target = "、".join(steps) if steps else "全部步"
    lines = ["# 读迹覆盖台账", "",
             f"稿件 `{res['doc']}`｜指纹 `{res['fp']}`｜{res['total']} 行｜"
             f"分段 {size} 行｜步范围 {target}｜生成 {now}", "",
             f"有效读迹 {len(res['valid'])} 条，失效 {len(res['stale'])} 条；"
             f"覆盖 {res['covered']} / {res['total']} 行（{res['ratio']:.1%}）。", "",
             "## 一 行段台账", "",
             "| 段号 | 起止行 | 覆盖行数 | 覆盖率 | read_id | 步号 |",
             "|---|---|---|---|---|---|"]
    for s in res["segs"]:
        ids = "、".join(dict.fromkeys(r["read_id"] for r in s["reads"] if r["read_id"])) or "—"
        sts = "、".join(dict.fromkeys(r["step"] for r in s["reads"] if r["step"])) or "—"
        lines.append(f"| {s['no']} | {s['a']}-{s['b']} | {s['covered']} | "
                     f"{s['covered'] / max(1, s['b'] - s['a'] + 1):.0%} | {ids} | {sts} |")
    lines += ["", "## 二 读迹明细", "",
              "| read_id | 步号 | 行段 | 来源 | 时刻 |", "|---|---|---|---|---|"]
    for r in sorted(res["valid"], key=lambda x: (x["a"], x["step"])):
        lines.append(f"| {r['read_id'] or '—'} | {r['step'] or '—'} | "
                     f"{r['a']}-{r['b']} | {r['source']} | {r['ts'] or '—'} |")
    if res["stale"]:
        lines += ["", "## 三 失效读迹（稿件指纹已变）", "",
                  "| read_id | 步号 | 行段 | 读时指纹 | 现指纹 |", "|---|---|---|---|---|"]
        for r in sorted(res["stale"], key=lambda x: (x["a"], x["step"])):
            lines.append(f"| {r['read_id'] or '—'} | {r['step'] or '—'} | "
                         f"{r['a']}-{r['b']} | {r['fp']} | {res['fp']} |")
    gaps = [s for s in res["segs"] if s["covered"] == 0]
    lines += ["", "## 四 未读段", ""]
    if gaps:
        for s in gaps:
            lines.append(f"- 第 {s['no']} 段（{s['a']}-{s['b']} 行）")
    else:
        lines.append("- 无")
    lines += ["", "判读：读迹覆盖是通读的判据；自报起止不作证据。"
              "没有读迹的段，按未读写，不写读完。", ""]
    return "\n".join(lines)


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2 or sys.argv[1] not in ("台账", "核对"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--document", required=True)
    ap.add_argument("--step", action="append", default=[])
    ap.add_argument("--segment", type=int, default=50)
    ap.add_argument("--out", default="")
    ap.add_argument("--require", type=float, default=1.0)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    doc = resolve_doc(args.document, [task_root, REPO])
    if not doc.is_file():
        print(f"稿件不存在：{doc}")
        return 2
    size = max(1, args.segment)
    res = build(task_root, doc, args.step, size)
    body = render(res, args.step, size)

    out = Path(args.out) if args.out else (
        task_root / f"读迹台账-{doc.stem}-{'-'.join(args.step) or '全部'}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")

    ok = res["ratio"] >= args.require and res["total"] > 0
    print(f"{'PASS' if ok else 'FAIL'}  {doc.name}：覆盖 {res['covered']}/{res['total']} 行"
          f"（{res['ratio']:.1%}），有效读迹 {len(res['valid'])} 条，"
          f"失效 {len(res['stale'])} 条")
    print(f"台账 {out}")
    if mode == "核对" and not args.report:
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
