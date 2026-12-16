#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""过程主张引擎：读迹覆盖、过程件核对与主张表锚核。

命令入口为 01-工作脚本/05-现行命令/05-证据核对.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, ensure_utf8, find_process_doc, parse_ranges, parse_tables,
    process_doc_name, publish_stages, read_text, row_get, sha8,
)
from 核查共用 import cells_escaped as _cells  # noqa: E402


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


def _main_读迹覆盖() -> int:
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


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, process_doc_name,
    publish_stages, read_text, sha8,
)

_PUBLISH = publish_stages()
STAGES = {k: (v["stage"], v["name"]) for k, v in _PUBLISH["stages"].items()}
TOL = 120


def stage_of(name: str) -> tuple[int, str]:
    for key, val in STAGES.items():
        if Path(name).name.startswith(key):
            return val
    return 2, "内容"


def ts_of(s: str):
    m = re.search(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::(\d{2}))?", s or "")
    if not m:
        return None
    sec = m.group(3) or "00"
    try:
        return datetime.strptime(f"{m.group(1)} {m.group(2)}:{sec}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def end_of_d3(step_dir: Path, step: str):
    p = find_process_doc(step_dir, "D-1-3", step)
    if not p.is_file():
        return None, "缺 D-1-3"
    text = read_text(p)
    m = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}(?::\d{2})?)", text)
    if not m:
        return None, "D-1-3 没有结束时刻"
    t = m.group(2) if m.group(2).count(":") == 2 else m.group(2) + ":00"
    try:
        return datetime.strptime(f"{m.group(1)} {t}", "%Y-%m-%d %H:%M:%S"), ""
    except ValueError:
        return None, f"D-1-3 结束时刻不可解析：{t}"


def events(task_root: Path, step: str) -> list[dict]:
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return []
    since = ""
    bp = task_root / "批次状态.json"
    if bp.is_file():
        try:
            d = json.loads(bp.read_text(encoding="utf-8"))
            # 返工段内的步骤看全量事件；批次重发只重置新步的时间原点。
            if str(step) not in {str(x) for x in (d.get("rework_range") or [])}:
                since = str(d.get("issued_at") or "")
        except Exception:
            since = ""
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "publish" or str(rec.get("step")) != str(step):
            continue
        if since and str(rec.get("ts") or "")[:16] < since[:16]:
            continue
        out.append(rec)
    return out


_NAME_RE = re.compile(r"^D-1-([1-6])-(.+)-(.+)\.md$")


def check_names(step_dir: Path, step: str) -> list[str]:
    """过程件文件名须是「编号-四至六汉字短名-步号」；纯编号按形状充数。"""
    fs: list[str] = []
    for p in sorted(step_dir.glob("D-1-*.md")):
        m = re.match(r"^D-1-([1-6])-(.+)\.md$", p.name)
        if not m:
            fs.append(f"过程件文件名缺短名：{p.name}；应为 D-1-x-短名-步号.md")
            continue
        code = f"D-1-{m.group(1)}"
        want = process_doc_name(code)
        mid = m.group(2)
        suffix = f"-{step}"
        if not mid.endswith(suffix):
            fs.append(f"过程件步号不符：{p.name}；本步 {step}")
            continue
        short = mid[:-len(suffix)]
        if short != want:
            fs.append(f"过程件短名不符：{p.name}；{code} 应为「{want}」")
    return fs


def check_order(task_root: Path, step_dir: Path, step: str) -> list[str]:
    fs: list[str] = []
    evs = events(task_root, step)
    prev = None
    seen: set[str] = set()
    for e in evs:
        name = str(e.get("out") or e.get("document") or "")
        key = str(Path(name).resolve()) if name else ""
        # 重发即修订，按结构判定：同一产出第二次及以后的发布不再当作首次次序。
        is_rev = bool(e.get("revision")) or (key and key in seen)
        if key:
            seen.add(key)
        if e.get("stage") is not None:
            n, sname = int(e["stage"]), str(e.get("stage_name") or "")
        else:
            n, sname = stage_of(name)
        if is_rev:
            continue
        if prev is not None and n < prev:
            fs.append(f"发布次序：{Path(name).name}（{sname}）在阶段 {prev} 之后回退")
        prev = n if prev is None else max(prev, n)
    end, why = end_of_d3(step_dir, step)
    if why:
        fs.append(why)
        return fs
    latest = {}
    for e in evs:
        name = str(e.get("out") or e.get("document") or "")
        n, sname = ((int(e["stage"]), str(e.get("stage_name") or ""))
                    if e.get("stage") is not None else stage_of(name))
        t = ts_of(str(e.get("ts") or ""))
        if not t:
            continue
        # 内容与结果按首次非修订发布核；审核、记录、展示按最后一次核。
        if n in (2, 3):
            if e.get("revision"):
                continue
            latest.setdefault(n, (name, sname, t))
        else:
            latest[n] = (name, sname, t)
    for n, (name, sname, t) in latest.items():
        if n in (2, 3) and (t - end).total_seconds() > TOL:
            fs.append(f"{sname}发布晚于 D-1-3 结束：{Path(name).name} {t:%H:%M:%S} > {end:%H:%M:%S}")
        if n in (4, 5, 6) and (end - t).total_seconds() > TOL:
            fs.append(f"{sname}发布早于 D-1-3 结束：{Path(name).name} {t:%H:%M:%S} < {end:%H:%M:%S}")
    if any(e.get("revision") for e in evs):
        p = find_process_doc(step_dir, "D-1-3", step)
        if p.is_file() and "修订" not in read_text(p):
            fs.append("有修订发布，但 D-1-3 没有「修订」行")
    return fs


def check_audit(step_dir: Path, step: str) -> list[str]:
    p = find_process_doc(step_dir, "D-1-4", step)
    if not p.is_file():
        return ["缺 D-1-4"]
    fs: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if not any("文档名称" in x for x in h):
            continue
        fp_i = next((i for i, x in enumerate(h) if "指纹" in x), None)
        name_i = next(i for i, x in enumerate(h) if "文档名称" in x)
        if fp_i is None:
            fs.append("D-1-4 缺「被审件指纹」列")
            return fs
        for ln, row in t["rows"]:
            if len(row) <= max(fp_i, name_i):
                continue
            raw = re.sub(r"[（(].*?[）)]", "", row[name_i]).strip().strip("`")
            if not raw or "至" in raw:
                continue
            f = step_dir / raw
            if not f.is_file():
                continue
            got = row[fp_i].strip().strip("`")
            if not got:
                fs.append(f"D-1-4 第 {ln} 行审核未绑指纹：{raw}")
            elif got != sha8(f):
                fs.append(f"D-1-4 第 {ln} 行审核过期：{raw} 记 {got}，现行 {sha8(f)}")
    return fs


def check_examples(step_dir: Path, step: str) -> tuple[list[str], list[str]]:
    p = find_process_doc(step_dir, "D-1-1", step)
    if not p.is_file():
        return ["缺 D-1-1"], []
    fs: list[str] = []
    warns: list[str] = []
    good: list[str] = []
    bad: list[str] = []
    quotes: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if any("例别类型" in x for x in h) and any("原文摘句" in x for x in h):
            i_type = next(i for i, x in enumerate(h) if "例别类型" in x)
            i_q = next(i for i, x in enumerate(h) if "原文摘句" in x)
            for _, row in t["rows"]:
                if len(row) <= max(i_type, i_q):
                    continue
                typ, q = row[i_type].strip(), row[i_q].strip()
                if "合例" in typ:
                    good.append(q)
                elif "反例" in typ:
                    bad.append(q)
        if any("原文引句" in x for x in h):
            i_q = next(i for i, x in enumerate(h) if "原文引句" in x)
            for _, row in t["rows"]:
                if i_q < len(row):
                    quotes.append(row[i_q].strip())
    for q in bad:
        if q and q in good:
            fs.append(f"反例与合例同句：{q[:40]}")
        if q and any(q in x or x in q for x in quotes if x):
            warns.append(f"反例只引规则原句，判读里才说毛病：{q[:40]}")
    return fs, warns


def check_bias(task_root: Path, step_dir: Path, step: str) -> list[str]:
    evs = events(task_root, step)
    outs = [str(Path(str(e.get("out") or e.get("document") or "")).resolve())
            for e in evs if e.get("out") or e.get("document")]
    revised = any(e.get("revision") for e in evs) or len(outs) != len(set(outs))
    if not revised:
        return []
    cands = sorted(step_dir.glob("D-3-7-4*.md"))
    if not cands:
        cands = sorted(step_dir.glob("*交付说明*.md"))
    if not cands:
        return []
    p = cands[0]
    lines = p.read_text(encoding="utf-8").splitlines()
    header = None
    idx = None
    vals = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cs = [c.strip() for c in ln.strip().strip("|").split("|")]
        if header is None:
            if "偏差" in cs:
                header, idx = cs, cs.index("偏差")
            else:
                for j, c in enumerate(cs):
                    if "偏差" in c:
                        header, idx = cs, j
                        break
            continue
        if all(set(c) <= set("-: ") for c in cs):
            continue
        if idx is not None and idx < len(cs):
            vals.append(cs[idx])
    if vals and all(v in ("无", "—", "-", "") for v in vals):
        return ["有修订发布，但 D-3-7-4 计划偏差栏全写无"]
    return []


def check_receipt(task_root: Path, step_dir: Path, step: str) -> list[str]:
    """读者回执两处声明：不代读者说「无卡点」；改后版本与题数对现行件。"""
    p = step_dir / "读者回执.md"
    if not p.is_file():
        return []
    fs: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if "卡点类型" in h:
            i = h.index("卡点类型")
            for ln, row in t["rows"]:
                if i < len(row) and "无卡点" in row[i]:
                    fs.append(
                        f"读者回执第 {ln} 行以「无卡点」代读者沉默；未报记未报，未读记未读")
        if "文件版本" in h:
            i = h.index("文件版本")
            for ln, row in t["rows"]:
                if i >= len(row):
                    continue
                m = re.search(
                    r"改后\s*([0-9a-fA-F]{8})\s*[（(]\s*(\d+)\s*题\s*[）)]", row[i])
                if not m:
                    continue
                fp, n = m.group(1).lower(), int(m.group(2))
                hits = [f for f in task_root.rglob("*.md")
                        if f.is_file() and sha8(f) == fp]
                if not hits:
                    fs.append(
                        f"读者回执第 {ln} 行「改后 {fp}」不对应现行件，题数无法核")
                    continue
                counted = False
                for f in hits:
                    tbl = next((x for x in parse_tables(read_text(f))
                                if "题面" in x["header"]), None)
                    if tbl is not None:
                        counted = True
                        if len(tbl["rows"]) != n:
                            fs.append(
                                f"读者回执第 {ln} 行记 {n} 题，{f.name} 实为 {len(tbl['rows'])} 题")
                        break
                if not counted:
                    fs.append(f"读者回执第 {ln} 行所指文件无题面表，题数无法核")
    return fs


DECL_HEADERS = (
    ["文档标识", "转换类型", "单元数", "单元表指针"],
    ["项目编号", "单元号", "转换类型", "输入", "转换规则或判据",
     "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
    ["文档标识", "转换类型", "单元数", "单元表指针", "项目编号", "单元号",
     "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据",
     "责任与状态", "组合与理由"],
)


def check_declaration(step_dir: Path, step: str) -> list[str]:
    """每份过程件带 D-0-1 转换单元声明节：作者件有声明表，工具件有渲染说明。"""
    fs: list[str] = []
    for code in ("D-1-1", "D-1-2", "D-1-4"):
        p = find_process_doc(step_dir, code, step)
        if not p.is_file():
            continue
        tables = parse_tables(read_text(p))
        decls = [t for t in tables if t["header"] in DECL_HEADERS]
        if not decls:
            fs.append(f"{code} 缺 D-0-1 转换单元声明节")
            continue
        unit_ids: set[str] = set()
        filled = 0
        for t in decls:
            h = t["header"]
            for ln, row in t["rows"]:
                if not any(c.strip() for c in row):
                    fs.append(f"{code} 的 D-0-1 声明表第 {ln} 行空白")
                    continue
                filled += 1
                if h in (DECL_HEADERS[1], DECL_HEADERS[2]):
                    iu = h.index("单元号")
                    io = h.index("输出元素与定位")
                    uid = row[iu].strip() if iu < len(row) else ""
                    out = row[io].strip() if io < len(row) else ""
                    if not uid or not out:
                        fs.append(f"{code} 第 {ln} 行 D-0-1 声明行缺单元号或输出元素定位")
                    elif uid in unit_ids:
                        fs.append(f"{code} 第 {ln} 行单元号重复：{uid}")
                    else:
                        unit_ids.add(uid)
                    if h == DECL_HEADERS[2]:
                        it = h.index("转换类型")
                        typ = row[it].strip() if it < len(row) else ""
                        if "混合型" in typ:
                            fs.append(f"{code} 第 {ln} 行合写行只用于单类型单单元，不得写混合型")
                elif h == DECL_HEADERS[0]:
                    it = h.index("转换类型")
                    typ = row[it].strip() if it < len(row) else ""
                    if not typ:
                        fs.append(f"{code} 第 {ln} 行文档级声明缺转换类型")
                    elif "混合型" in typ:
                        ic = h.index("单元数")
                        ip = h.index("单元表指针")
                        if ic >= len(row) or not row[ic].strip():
                            fs.append(f"{code} 第 {ln} 行文档级混合型声明缺单元数")
                        if ip >= len(row) or not row[ip].strip():
                            fs.append(f"{code} 第 {ln} 行文档级混合型声明缺单元表指针")
        if not filled:
            fs.append(f"{code} 的 D-0-1 声明表无单元行")
    for code in ("D-1-3", "D-1-5", "D-1-6"):
        p = find_process_doc(step_dir, code, step)
        if p.is_file():
            raw = read_text(p)
            if not any(k in raw for k in ("D-0-1", "工具渲染", "转换单元声明")):
                fs.append(f"{code} 缺工具渲染声明说明")
    return fs


def check_evidence(task_root: Path, step_dir: Path, step: str) -> list[str]:
    p = step_dir / "自检与展示.md"
    if not p.is_file():
        return []
    repo = Path(__file__).resolve().parents[4]
    lines = p.read_text(encoding="utf-8").splitlines()
    header = None
    idx = None
    fs = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cs = [c.strip() for c in ln.strip().strip("|").split("|")]
        if header is None:
            if "证据位置" in cs:
                header, idx = cs, cs.index("证据位置")
            continue
        if all(set(c) <= set("-: ") for c in cs):
            continue
        if idx is None or idx >= len(cs) or len(cs) != len(header):
            continue
        cell = cs[idx]
        tokens = re.findall(r"[^\s，、；|]+\.(?:md|jsonl|json|py|txt)", cell)
        residual = cell
        for t in tokens:
            residual = residual.replace(t, "")
        residual = re.sub(r"§[一二三四五六七八九十\d]+", "", residual)
        residual = re.sub(r"[至的的行节第条款run\d.\-\s，、；;,]+", "", residual)
        residual = re.sub(r"[A-Za-z_][A-Za-z0-9_]*", "", residual)
        opens = bool(tokens)
        for t in tokens:
            if not any((base / t).exists() for base in (step_dir, task_root, repo)):
                opens = False
        if not opens or residual:
            fs.append(f"证据位置不是可打开路径：{cell}")
    return fs


def _main_过程件核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    step = step_dir.name
    fs: list[str] = []
    warns: list[str] = []
    fs += check_names(step_dir, step)
    fs += check_order(task_root, step_dir, step)
    fs += check_bias(task_root, step_dir, step)
    fs += check_evidence(task_root, step_dir, step)
    fs += check_audit(step_dir, step)
    fs += check_declaration(step_dir, step)
    fs += check_receipt(task_root, step_dir, step)
    e_fs, e_ws = check_examples(step_dir, step)
    fs += e_fs
    warns += e_ws
    print(f"过程件核对：{step}")
    for w in warns:
        print(f"[WARN] {w}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  过程件次序、审核与例证"
          + ("，有发现" if fs else "，齐"))
    return 0 if (args.report or not fs) else 1


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, parse_tables, read_text, row_get  # noqa: E402
from 核查共用 import cells_escaped as _cells  # noqa: E402

NORM_VERSION = "n1"

_FW = {chr(0xFF01 + i): chr(0x21 + i) for i in range(94)}
_PUNC = {
    "。": ".", "、": ",", "，": ",", "；": ";", "：": ":", "！": "!", "？": "?",
    "（": "(", "）": ")", "【": "[", "】": "]", "“": '"', "”": '"',
    "‘": "'", "’": "'", "《": "<", "》": ">", "—": "-", "…": "...", "·": ".",
    "　": "",
}
_EMPH = re.compile(r"(?:\*\*|__|~~|`|\*|_)")
_HEADING = re.compile(r"^#")
_CAPTION = re.compile(r"^[表图]\s*\d+")
_SEP_ROW = re.compile(r"^\|[\s\-:|]+\|?$")
_ANCHOR = re.compile(r"^([0-9a-f]{10})#(\d+)(?:@(.+))?$")
_QUOTE = re.compile(r"^>\s?")
_BULLET = re.compile(r"^[-*+]\s+")
_ORDERED = re.compile(r"^\d+[.)]\s+")

TYPES = ("事实", "判断", "规定", "引文", "过渡")
KINDS = ("原料", "网上", "对话", "确认")
_ENTRY = re.compile(r"^(原料|网上|对话|确认)\s*[:：]\s*(.+)$")
_LOC = re.compile(r"^(.+?)\s*[:：]\s*L?(\d+)(?:\s*[-—~～]\s*L?(\d+))?\s*$")
_URL = re.compile(r"https?://\S+")
_USED_AT = re.compile(r"取用\s*[:：]?\s*\d{4}-\d{2}-\d{2}")
_SNAP = re.compile(r"快照\s*[:：]?\s*([^\s；;]+)")
_TURN = re.compile(r"第\s*\d+\s*轮")
_REC_TURN = re.compile(r"^(.+?)[，,]\s*第\s*\d+\s*轮")


def normalize(text: str) -> str:
    t = re.sub(r"\s+", "", text or "")
    t = "".join(_FW.get(c, c) for c in t)
    t = "".join(_PUNC.get(c, c) for c in t)
    t = _EMPH.sub("", t)
    return t.lower()


def short_hash(norm_text: str) -> str:
    return hashlib.sha256(norm_text.encode("utf-8")).hexdigest()[:10]


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?])", text)
    return [p.strip() for p in parts if p.strip()]


def split_clauses(sentence: str) -> list[str]:
    parts = re.split(r"(?<=[；;，,：:])", sentence)
    return [p.strip() for p in parts if p.strip()]


def segment(text: str) -> list[dict]:
    lines = text.splitlines()
    out: list[dict] = []
    i, n = 0, len(lines)
    in_code = False
    while i < n:
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            i += 1
            continue
        if _HEADING.match(s):
            i += 1
            continue
        if s.startswith("|"):
            block = []
            while i < n and lines[i].strip().startswith("|"):
                block.append(lines[i].strip())
                i += 1
            start = 2 if len(block) >= 2 and _SEP_ROW.match(block[1]) else 0
            for row in block[start:]:
                clauses = [c for c in _cells(row) if c]
                if clauses:
                    out.append({"kind": "table", "clauses": clauses})
            continue
        if _CAPTION.match(s):
            i += 1
            continue
        t = _QUOTE.sub("", s)
        t = _BULLET.sub("", t)
        t = _ORDERED.sub("", t)
        for sent in split_sentences(t):
            clauses = split_clauses(sent)
            if clauses:
                out.append({"kind": "text", "clauses": clauses})
        i += 1
    for si, sent in enumerate(out, 1):
        sent["sid"] = si
    return out


def all_spans(sentences: list[dict]) -> list[dict]:
    """按句序、起点、终点升序枚举分句区间，给每个区间算锚与同文序次。"""
    spans: list[dict] = []
    for sent in sentences:
        clauses = sent["clauses"]
        k = len(clauses)
        joiner = "｜" if sent.get("kind") == "table" else ""
        for i in range(k):
            for j in range(i, k):
                raw = joiner.join(clauses[i:j + 1])
                norm = normalize(raw)
                spans.append({
                    "sid": sent["sid"], "i": i, "j": j,
                    "raw": raw, "norm": norm, "hash": short_hash(norm),
                })
    seen: dict[str, int] = {}
    for sp in spans:
        seen[sp["hash"]] = seen.get(sp["hash"], 0) + 1
        sp["occ"] = seen[sp["hash"]]
        sp["key"] = f"{sp['hash']}#{sp['occ']}"
    return spans


def display(sp: dict) -> str:
    if sp["i"] == sp["j"]:
        return f"S{sp['sid']:03d}.{sp['i'] + 1}"
    return f"S{sp['sid']:03d}.{sp['i'] + 1}-{sp['j'] + 1}"


def body_fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def cmd_skeleton(args) -> int:
    body = Path(args.body)
    if not body.is_file():
        print(f"正文不存在：{body}", file=sys.stderr)
        return 2
    text = read_text(body)
    sents = segment(text)
    spans = all_spans(sents)
    by_pos = {(sp["sid"], sp["i"], sp["j"]): sp for sp in spans}
    cand: list[dict] = []
    for sent in sents:
        k = len(sent["clauses"])
        if sent.get("kind") == "table":
            pos = [(i, i) for i in range(k)]
        else:
            pos = [(0, k - 1)] + [(i, i) for i in range(k)]
        used = set()
        for ij in pos:
            if ij in used:
                continue
            used.add(ij)
            cand.append(by_pos[(sent["sid"], ij[0], ij[1])])
    lines = [
        "# 主张表",
        "",
        f"- 正文：{body.name}",
        f"- 正文指纹：{body_fingerprint(text)}",
        f"- 归一版本：{NORM_VERSION}",
        "- 锚：脚本生成，只读；语义栏由作者填。",
        "- 生成：78-主张表锚核.py 骨架",
        "",
        "| 编号 | 锚 | 主张 | 类型 | 归类理由 | 来源 | 推理 | 检索范围 | 检索词 | 结果 | 强度 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n, sp in enumerate(cand, 1):
        rid = f"C-{n:03d}"
        anchor = f"{sp['key']}@{display(sp)}"
        text_cell = sp["raw"].replace("|", "\\|").replace("\n", " ").strip()
        lines.append(f"| {rid} | {anchor} | {text_cell} |  |  |  |  |  |  |  |  |")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    clauses = sum(len(s["clauses"]) for s in sents)
    print(f"骨架已写：{out}；句 {len(sents)}，分句 {clauses}，候选行 {len(cand)}")
    return 0


def resolve_file(raw: str, body_dir: Path) -> Path | None:
    p = Path(raw)
    cands = [p] if p.is_absolute() else [
        body_dir / raw, body_dir / "源材料" / raw, ROOT / raw,
    ]
    for c in cands:
        if c.is_file():
            return c
    return None


def parse_source(cell: str, body_dir: Path) -> list[dict]:
    """把来源栏拆成条目；每项 kind/loc/ok/note。"""
    out: list[dict] = []
    for part in re.split(r"[；;]", cell or ""):
        s = part.strip()
        if not s:
            continue
        m = _ENTRY.match(s)
        if not m:
            out.append({"kind": "", "loc": s, "ok": False,
                        "note": "缺种类名，应以 原料/网上/对话/确认 开头"})
            continue
        kind, rest = m.group(1), m.group(2).strip()
        ok, note = True, ""
        if kind == "原料":
            lm = _LOC.match(rest)
            if not lm:
                ok, note = False, "原料定位要写 路径:L起-L止"
            else:
                f = resolve_file(lm.group(1).strip().strip("《》"), body_dir)
                if f is None:
                    ok, note = False, "原料文件找不到"
                else:
                    a = int(lm.group(2))
                    b = int(lm.group(3) or lm.group(2))
                    n = len(read_text(f).splitlines())
                    if a < 1 or b < a or b > n:
                        ok, note = False, f"行段越界或倒置，文件 {n} 行"
        elif kind == "网上":
            if not _URL.search(rest):
                ok, note = False, "网上来源缺网址"
            elif not _USED_AT.search(rest):
                ok, note = False, "网上来源缺取用日期"
            else:
                sm = _SNAP.search(rest)
                if not sm:
                    ok, note = False, "网上来源缺快照路径"
                elif resolve_file(sm.group(1), body_dir) is None:
                    ok, note = False, "快照文件找不到"
        elif kind in ("对话", "确认"):
            m = _REC_TURN.match(rest)
            if not m or not m.group(1).strip():
                ok, note = False, f"{kind}来源缺记录名或轮次，应写 记录，第N轮"
        out.append({"kind": kind, "loc": s, "ok": ok, "note": note})
    return out


def cmd_check(args) -> int:
    body = Path(args.body)
    table_path = Path(args.table)
    for p in (body, table_path):
        if not p.is_file():
            print(f"文件不存在：{p}", file=sys.stderr)
            return 2
    body_dir = body.resolve().parent
    text = read_text(body)
    sents = segment(text)
    spans = all_spans(sents)
    by_key = {sp["key"]: sp for sp in spans}
    tables = parse_tables(read_text(table_path))
    table = None
    for t in tables:
        hdr = t.get("header") or []
        if any("编号" in h for h in hdr) and any("锚" in h for h in hdr):
            table = t
            break
    if table is None:
        print("主张表里找不到含「编号」「锚」两列的表格", file=sys.stderr)
        return 2
    header = table["header"]
    findings: list[str] = []
    covered: set[tuple[int, int]] = set()
    seen_ids: dict[str, int] = {}
    n_rows = 0
    for ln, cells in table["rows"]:
        n_rows += 1
        rid = row_get(cells, header, "编号").strip()
        anchor = row_get(cells, header, "锚").strip()
        if not rid:
            findings.append(f"[R3] 第 {ln} 行编号为空")
        elif rid in seen_ids:
            findings.append(f"[R3] {rid} 编号重复，另见第 {seen_ids[rid]} 行")
        else:
            seen_ids[rid] = ln
        tag = rid or f"第 {ln} 行"
        m = _ANCHOR.match(anchor)
        if not m:
            findings.append(f"[R2] {tag} 锚格式不合：{anchor or '空'}")
        else:
            key = f"{m.group(1)}#{m.group(2)}"
            sp = by_key.get(key)
            if sp is None:
                findings.append(f"[R2] {tag} 锚 {key} 在正文找不到")
            else:
                for k in range(sp["i"], sp["j"] + 1):
                    covered.add((sp["sid"], k))
                shown = m.group(3)
                if shown and shown != display(sp):
                    findings.append(f"[R4] {tag} 显示段 {shown} 已过时，现为 {display(sp)}")
        typ = row_get(cells, header, "类型").strip()
        why = row_get(cells, header, "归类理由").strip()
        src = row_get(cells, header, "来源").strip()
        inf = row_get(cells, header, "推理").strip()
        rng = row_get(cells, header, "检索范围").strip()
        terms = row_get(cells, header, "检索词").strip()
        result = row_get(cells, header, "结果").strip()
        if typ not in TYPES:
            findings.append(f"[R5] {tag} 类型未填或不在五类：{typ or '空'}")
            continue
        if not why:
            findings.append(f"[R5] {tag} 归类理由为空")
        entries = parse_source(src, body_dir) if src else []
        for e in entries:
            if not e["ok"]:
                findings.append(f"[R6] {tag} 来源定位不合：{e['note']}：{e['loc']}")
        kinds = {e["kind"] for e in entries if e["ok"]}
        if typ == "事实":
            if not (kinds & {"原料", "网上", "对话"}):
                findings.append(f"[R7] {tag} 事实类无可用来源")
            if "确认" in kinds:
                findings.append(f"[R7] {tag} 事实类不能以确认为来源")
        elif typ == "判断":
            if not inf:
                findings.append(f"[R7] {tag} 判断行缺推理")
            for name, val in (("检索范围", rng), ("检索词", terms), ("结果", result)):
                if not val:
                    findings.append(f"[R7] {tag} 判断行反证三格缺「{name}」")
        elif typ == "规定":
            if not (kinds & {"对话", "确认"}):
                findings.append(f"[R7] {tag} 规定行无授权来源，须对话原文或用户确认")
        elif typ == "引文":
            if not (kinds & {"原料", "网上", "对话"}):
                findings.append(f"[R7] {tag} 引文行无定位到可引来源")
    for sent in sents:
        for i, clause in enumerate(sent["clauses"]):
            if (sent["sid"], i) not in covered:
                snippet = clause[:30]
                findings.append(f"[R1] S{sent['sid']:03d}.{i + 1} 无行覆盖：{snippet}")
    if findings:
        print(f"核对未过：共 {len(findings)} 条发现，表 {n_rows} 行，句 {len(sents)}")
        for f in findings:
            print(f)
        return 1
    print(f"核对通过：表 {n_rows} 行，句 {len(sents)}，分句全被覆盖")
    return 0


_ROWREF = re.compile(r"C-\d{3}")


def _load_table_rows(table_path: Path):
    tables = parse_tables(read_text(table_path))
    table = None
    for t in tables:
        hdr = t.get("header") or []
        if any("编号" in h for h in hdr) and any("锚" in h for h in hdr):
            table = t
            break
    if table is None:
        return None
    header = table["header"]
    rows = []
    for ln, cells in table["rows"]:
        rid = row_get(cells, header, "编号").strip()
        anchor = row_get(cells, header, "锚").strip()
        m = _ANCHOR.match(anchor)
        key = f"{m.group(1)}#{m.group(2)}" if m else ""
        refs = set()
        for col in ("推理", "检索范围", "检索词", "结果", "来源", "归类理由"):
            refs.update(_ROWREF.findall(row_get(cells, header, col)))
        refs.discard(rid)
        rows.append({"id": rid, "key": key, "anchor": anchor, "refs": refs,
                     "ln": ln, "claim": row_get(cells, header, "主张").strip()})
    return rows


def _candidate_spans(sents: list[dict]) -> list[dict]:
    spans = all_spans(sents)
    by_pos = {(sp["sid"], sp["i"], sp["j"]): sp for sp in spans}
    cand: list[dict] = []
    for sent in sents:
        k = len(sent["clauses"])
        if sent.get("kind") == "table":
            pos = [(i, i) for i in range(k)]
        else:
            pos = [(0, k - 1)] + [(i, i) for i in range(k)]
        seen = set()
        for ij in pos:
            if ij in seen:
                continue
            seen.add(ij)
            cand.append(by_pos[(sent["sid"], ij[0], ij[1])])
    return cand


def cmd_diff(args) -> int:
    for p in (args.base_body, args.base_table, args.body, args.table):
        if not Path(p).is_file():
            print(f"文件不存在：{p}", file=sys.stderr)
            return 2
    btext = read_text(args.base_body)
    ntext = read_text(args.body)
    bsents = segment(btext)
    nsents = segment(ntext)
    bspans = all_spans(bsents)
    nspans = all_spans(nsents)
    bmap = {sp["key"]: sp for sp in bspans}
    nmap = {sp["key"]: sp for sp in nspans}
    brows = _load_table_rows(Path(args.base_table))
    nrows = _load_table_rows(Path(args.table))
    if brows is None or nrows is None:
        print("主张表里找不到含「编号」「锚」两列的表格", file=sys.stderr)
        return 2
    base_by_key = {r["key"]: r for r in brows if r["key"]}
    new_by_key = {r["key"]: r for r in nrows if r["key"]}
    kept = [r for r in nrows if r["key"] in base_by_key and r["key"] in nmap]
    added = [r for r in nrows if r["key"] and r["key"] not in base_by_key]
    stale = [r for r in brows
             if r["key"] and not (r["key"] in new_by_key and r["key"] in nmap)]
    cands = _candidate_spans(nsents)
    used = set()
    changed: list[tuple[dict, dict, float]] = []
    gone: list[dict] = []
    for r in stale:
        old = bmap.get(r["key"])
        old_norm = old["norm"] if old else normalize(r["claim"])
        best, best_ratio = None, 0.0
        for sp in cands:
            if sp["key"] in used or sp["key"] in base_by_key or sp["key"] in new_by_key:
                continue
            ratio = difflib.SequenceMatcher(None, old_norm, sp["norm"]).ratio()
            if ratio > best_ratio:
                best, best_ratio = sp, ratio
        if best is not None and best_ratio >= 0.6:
            used.add(best["key"])
            changed.append((r, best, best_ratio))
        else:
            gone.append(r)
    covered: set[tuple[int, int]] = set()
    for r in nrows:
        sp = nmap.get(r["key"])
        if sp is not None:
            for k in range(sp["i"], sp["j"] + 1):
                covered.add((sp["sid"], k))
    for _, sp, _ in changed:
        for k in range(sp["i"], sp["j"] + 1):
            covered.add((sp["sid"], k))
    new_clauses = []
    for sent in nsents:
        for i, clause in enumerate(sent["clauses"]):
            if (sent["sid"], i) not in covered:
                new_clauses.append((sent["sid"], i + 1, clause))
    affected = {r["id"] for r, _, _ in changed} | {r["id"] for r in gone}
    links = []
    for r in nrows:
        hit = sorted(r["refs"] & affected)
        if hit:
            links.append((r["id"], hit))
    lines = ["# 差异单", ""]
    lines.append(f"保留 {len(kept)} 行；变化 {len(changed)} 行；消失 {len(gone)} 行；"
                 f"新行 {len(added)} 行；新分句 {len(new_clauses)} 条；下游连带 {len(links)} 行。")
    if changed:
        lines += ["", "## 变化：旧行作草稿，确认复用或重填"]
        for old, sp, ratio in changed:
            lines.append(f"- {old['id']} 旧锚 {old['key']} → 新锚 {sp['key']}@{display(sp)}，"
                         f"相似度 {ratio:.2f}")
            lines.append(f"  - 旧：{old['claim']}")
            lines.append(f"  - 新：{sp['raw']}")
    if gone:
        lines += ["", "## 消失：锚落空，销行留档"]
        for r in gone:
            lines.append(f"- {r['id']} 锚 {r['key']}：{r['claim']}")
    if new_clauses:
        lines += ["", "## 新分句：无行覆盖，建新行"]
        for sid, ci, clause in new_clauses:
            lines.append(f"- S{sid:03d}.{ci}：{clause[:50]}")
    if added:
        lines += ["", "## 新行：表里新出现的锚"]
        for r in added:
            lines.append(f"- {r['id']} 锚 {r['key']}：{r['claim']}")
    if links:
        lines += ["", "## 下游连带：被引行有变，复核引用行"]
        for rid, hit in links:
            lines.append(f"- {rid} 引用了 {'、'.join(hit)}")
    report = "\n".join(lines) + "\n"
    if getattr(args, "out", ""):
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"差异单已写：{args.out}")
    else:
        print(report)
    work = bool(changed or gone or new_clauses or added or links)
    return 1 if work else 0


def _main_主张表锚核(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(description="主张表锚核")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("骨架", help="生成主张表骨架")
    p1.add_argument("--body", required=True)
    p1.add_argument("--out", required=True)
    p2 = sub.add_parser("核对", help="核锚覆盖与存在")
    p2.add_argument("--body", required=True)
    p2.add_argument("--table", required=True)
    p3 = sub.add_parser("差异", help="改版后出差异单")
    p3.add_argument("--base-body", required=True)
    p3.add_argument("--base-table", required=True)
    p3.add_argument("--body", required=True)
    p3.add_argument("--table", required=True)
    p3.add_argument("--out", default="")
    args = ap.parse_args(argv)
    if args.cmd == "骨架":
        return cmd_skeleton(args)
    if args.cmd == "差异":
        return cmd_diff(args)
    return cmd_check(args)




def _run_argv(fn, argv: list[str]) -> int:
    old = list(sys.argv)
    sys.argv = [old[0] if old else __file__] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：05-证据核对.py <子命令> [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    table = {
        "读迹覆盖": _main_读迹覆盖,
        "过程件核对": _main_过程件核对,
        "主张表锚核": _main_主张表锚核,
    }
    fn = table.get(sub)
    if fn is None:
        print(f"未知子命令：{sub}")
        return 2
    if sub in {'主张表锚核'}:
        return fn(list(rest))
    return _run_argv(fn, rest)


if __name__ == "__main__":
    sys.exit(main())
