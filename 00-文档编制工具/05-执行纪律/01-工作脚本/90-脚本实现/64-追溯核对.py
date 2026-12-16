#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""追溯核对：生成与核对条款、步、件、检测器、证据之间的四种边。

用法：
    python 64-追溯核对.py 生成 [--out <json>]
    python 64-追溯核对.py 核对 [--edges <json>] [--report]

四种边：
    引用  条款 → 步      来源：49 步清单的 criteria.clause
    产出  步 → 件        来源：每步 outputs
    核    件 → 检测器    来源：件名类型映射；规则 → 检测器来自规则登记表
    证    检测器 → 样    来源：规则登记表的 samples；无专样的记待补

节点身份：
    条款用条款号加内容锚；步用步号；件用步号加件名；检测器用脚本名；
    样用样名。条款锚取条款文本规范化后的 sha256 前八位，表行取单元格连线。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
TOOL = REPO / "00-文档编制工具" / "05-执行纪律"
GUIDE = REPO / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md"
_M3 = TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单-模型3.0.json"
MANIFEST = _M3 if _M3.is_file() else TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单.json"
OUT = TOOL / "04-步骤清单" / "00-通用指南" / "02-追溯边表.json"
TYPE_REG = TOOL / "03-判据参数" / "06-承重件类型" / "01-承重件类型.json"
RULE_REG = TOOL / "03-判据参数" / "08-规则登记" / "01-规则登记.json"
SAMPLE_DIR = TOOL / "06-试样回归" / "08-规则模型"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[​‌‍﻿]", "", s)
    return re.sub(r"\s+", "", s)


def sha8_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def row_anchor(cells: list[str]) -> str:
    return sha8_text("|".join(norm(c) for c in cells))


def headings(text: str) -> list[tuple[int, str, int]]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            out.append((len(m.group(1)), m.group(2), i))
    return out


def clause_sections(text: str) -> dict[str, str]:
    """条款号 → 该条款正文；取标题到下一个同级或更高级标题之间。"""
    hs = headings(text)
    lines = text.splitlines()
    out: dict[str, str] = {}
    for idx, (level, title, start) in enumerate(hs):
        m = re.match(r"^(\d+(?:\.\d+)+)\s", title)
        if not m:
            continue
        cid = m.group(1)
        end = len(lines)
        for level2, _, start2 in hs[idx + 1:]:
            if level2 <= level:
                end = start2 - 1
                break
        out[cid] = "\n".join(lines[start - 1:end])
    return out


def table_row_anchors(text: str) -> dict[str, str]:
    """表行锚：key 形如 表3-3/6，值取该行单元格连线指纹。"""
    out: dict[str, str] = {}
    for t in parse_tables(text):
        h = t["header"]
        if not h or not any("序号" in x for x in h):
            continue
        for _, cells in t["rows"]:
            if cells:
                out[f"?/{cells[0]}"] = row_anchor(cells)
    return out


def table_anchor(text: str, table_no: str, row: str) -> str:
    # 找「表X-Y」所在表，取序号为 row 的那一行
    for t in parse_tables(text):
        h = t["header"]
        if not any("序号" in x for x in h):
            continue
        for _, cells in t["rows"]:
            if cells and str(cells[0]).strip() == str(row):
                # 仅在表号与行号同时对上时返回；表号由调用方保证
                return row_anchor(cells)
    return ""


def clause_anchor(text: str, cid: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)+)/表([\d-]+)/(\d+)$", cid)
    if m:
        return table_anchor(text, m.group(2), m.group(3))
    sec = clause_sections(text)
    if cid in sec:
        return sha8_text(norm(sec[cid]))
    return ""


def split_outputs(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[；;]", s or "") if x.strip()]


def item_detectors(name: str) -> list[str]:
    if "阅读记录" in name or "读据" in name:
        return ["18-读据核对.py", "06-事实句表核对.py"]
    if "点检表" in name:
        return ["33-承重件核对.py", "72-路径核对.py"]
    if "读者回执" in name or "终读回执" in name:
        return ["34-读者回执核对.py"]
    if "审查回执" in name:
        return ["04-回执核对.py"]
    if "标题清单" in name:
        return ["33-承重件核对.py"]
    return ["01-五查总跑.py"]


def load_json(p: Path) -> dict:
    return json.loads(read_text(p))


def generate(guide: Path, manifest: Path, rule_reg: Path) -> dict:
    text = read_text(guide)
    man = load_json(manifest)
    rules = load_json(rule_reg).get("rules") or []
    edges: list[dict] = []
    clauses: dict[str, str] = {}

    for step in man.get("steps") or []:
        sid = str(step.get("id"))
        crit = str((step.get("criteria") or {}).get("clause") or "")
        cids = re.findall(r"\d+(?:\.\d+)+", crit)
        if not cids and sid.isdigit() and 1 <= int(sid) <= 7 and str(man.get("model_version") or "") == "3.0":
            cids = [f"7.{sid}"]
        for cid in cids:
            a = clause_anchor(text, cid)
            clauses[cid] = a
            edges.append({"type": "引用", "from": f"clause:{cid}",
                          "to": f"step:{sid}", "anchor": a,
                          "source": "清单 criteria"})
        for out in split_outputs("；".join(step.get("outputs") or [])):
            item = f"item:{sid}/{out}"
            edges.append({"type": "产出", "from": f"step:{sid}",
                          "to": item, "source": "清单 outputs"})
            for det in item_detectors(out):
                edges.append({"type": "核", "from": item,
                              "to": f"detector:{det}", "source": "件名类型映射"})

    for rule in rules:
        rid = str(rule.get("id"))
        for e in (rule.get("enforcement") or []):
            det = str((e or {}).get("detector") or "")
            if det:
                edges.append({"type": "核", "from": f"rule:{rid}",
                              "to": f"detector:{det}",
                              "source": "规则登记表"})

    samples: dict[str, set[str]] = {}
    for rule in rules:
        sm = rule.get("samples") or {}
        for s in list(sm.get("positive") or []) + list(sm.get("negative") or []):
            for e in (rule.get("enforcement") or []):
                det = str((e or {}).get("detector") or "")
                if det:
                    samples.setdefault(det, set()).add(str(s))
    for det in ("33-承重件核对.py", "34-读者回执核对.py", "01-五查总跑.py", "04-回执核对.py"):
        samples.setdefault(det, set()).add("待补")
    for det, ss in sorted(samples.items()):
        for s in sorted(ss):
            edges.append({"type": "证", "from": f"detector:{det}",
                          "to": f"sample:{s}", "source": "规则登记表或待补"})

    return {
        "version": 1,
        "guide": {"path": str(guide.relative_to(REPO)), "fp": sha8_text(text)},
        "manifest": {"path": str(manifest.relative_to(REPO))},
        "counts": {
            "引用": sum(1 for e in edges if e["type"] == "引用"),
            "产出": sum(1 for e in edges if e["type"] == "产出"),
            "核": sum(1 for e in edges if e["type"] == "核"),
            "证": sum(1 for e in edges if e["type"] == "证"),
        },
        "clauses": clauses,
        "edges": edges,
    }


def check(edges_doc: dict, guide: Path, manifest: Path, rule_reg: Path) -> tuple[list[str], list[str]]:
    text = read_text(guide)
    man = load_json(manifest)
    rules = load_json(rule_reg).get("rules") or []
    step_ids = {str(s.get("id")) for s in man.get("steps") or []}
    step_outputs = {str(s.get("id")): split_outputs("；".join(s.get("outputs") or []))
                    for s in man.get("steps") or []}
    rule_ids = {str(r.get("id")) for r in rules}
    sample_names = set((load_json(rule_reg).get("samples_manifest") or {}).keys())
    fs: list[str] = []
    warns: list[str] = []
    edges = edges_doc.get("edges") or []

    def endpoint(kind: str, raw: str) -> bool:
        if kind == "clause":
            return clause_anchor(text, raw) != ""
        if kind == "step":
            return raw in step_ids
        if kind == "item":
            sid, _, name = raw.partition("/")
            return sid in step_ids and name in step_outputs.get(sid, [])
        if kind == "detector":
            return any(TOOL.rglob(raw))
        if kind == "rule":
            return raw in rule_ids
        if kind == "sample":
            return raw == "待补" or raw in sample_names or (SAMPLE_DIR / raw).exists()
        return False

    for i, e in enumerate(edges, 1):
        typ = str(e.get("type") or "")
        if typ not in ("引用", "产出", "核", "证"):
            fs.append(f"第 {i} 条边型不认识：{typ}")
            continue
        for side in ("from", "to"):
            raw = str(e.get(side) or "")
            if ":" not in raw:
                fs.append(f"第 {i} 条端点缺类型前缀：{raw}")
                continue
            kind, val = raw.split(":", 1)
            if not endpoint(kind, val):
                fs.append(f"第 {i} 条端点解析不到：{raw}")
        if typ == "引用":
            cid = str(e.get("from") or "").split(":", 1)[-1]
            want = clause_anchor(text, cid)
            got = str(e.get("anchor") or "")
            if got != want:
                fs.append(f"第 {i} 条条款锚不符：{cid} 记 {got or '空'}，现行 {want}")
        if typ == "证" and str(e.get("to") or "").endswith(":待补"):
            warns.append(f"检测器缺专样：{str(e.get('from') or '').split(':', 1)[-1]}")

    has_ref = {str(e.get("to")).split(":", 1)[-1] for e in edges if e.get("type") == "引用"}
    has_out = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "产出"}
    has_item_check = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "核"}
    has_rule_check = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "核"}
    has_sample = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "证"}

    for sid in sorted(step_ids):
        if sid not in has_ref:
            fs.append(f"步 {sid} 没有引用边")
        if sid not in has_out:
            fs.append(f"步 {sid} 没有产出边")
    for e in edges:
        if e.get("type") == "产出":
            item = str(e.get("to")).split(":", 1)[-1]
            if item not in has_item_check:
                fs.append(f"件没有检测器：{item}")
    for r in rules:
        if str(r.get("kind")) == "红线" and str(r.get("id")) not in has_rule_check:
            fs.append(f"红线规则没有检测器边：{r.get('id')}")
    for e in edges:
        if e.get("type") == "核":
            det = str(e.get("to")).split(":", 1)[-1]
            if det not in has_sample:
                fs.append(f"检测器没有证边：{det}")
    return fs, warns


def main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2 or sys.argv[1] not in ("生成", "核对"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", default=str(GUIDE))
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--rule-reg", default=str(RULE_REG))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--edges", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    guide = Path(args.guide)
    manifest = Path(args.manifest)
    rule_reg = Path(args.rule_reg)
    for p, label in ((guide, "指南"), (manifest, "清单"), (rule_reg, "规则登记表")):
        if not p.is_file():
            print(f"{label}不存在：{p}")
            return 2

    if mode == "生成":
        doc = generate(guide, manifest, rule_reg)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        c = doc["counts"]
        print(f"边表已生成：引用 {c['引用']}，产出 {c['产出']}，核 {c['核']}，证 {c['证']}")
        print(f"落点 {out}")
        return 0

    ep = Path(args.edges) if args.edges else Path(args.out)
    if not ep.is_file():
        print(f"边表不存在：{ep}；先跑 64-追溯核对.py 生成")
        return 2
    doc = load_json(ep)
    fs, warns = check(doc, guide, manifest, rule_reg)
    print(f"追溯核对：边 {len(doc.get('edges') or [])} 条")
    for w in warns:
        print(f"[WARN] {w}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  追溯边表"
          + ("，有发现" if fs else "，闭合")
          + (f"；待补 {len(warns)}" if warns else ""))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
