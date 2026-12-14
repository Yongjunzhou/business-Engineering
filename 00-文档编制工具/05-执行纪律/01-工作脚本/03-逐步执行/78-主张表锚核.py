#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主张表锚核：切句切分句、归一、算短哈希，出空表骨架，核锚覆盖。

用法：
    python 78-主张表锚核.py 骨架 --body <正文.md> --out <主张表.md>
    python 78-主张表锚核.py 核对 --body <正文.md> --table <主张表.md>
    python 78-主张表锚核.py 差异 --base-body <旧正文> --base-table <旧表> --body <新正文> --table <新表> [--out <差异单>]

判据：04 号第 3 节、第 5 节。

    切分：标题、空行、表题、代码块跳过；表格每个数据行算一句，单元格算分句；
          普通行按 。！？ 切句，再按 ；，： 切分句。
    归一：去空白，全角字母数字转半角，全角与中文标点归一到半角，去强调标记，
          ASCII 转小写。版本号 NORM_VERSION 随规则变，变了等于全量复核。
    锚：归一文本 sha256 前 10 位，带同文序次 #n，@ 后是显示用句号与分句区间。
        锚由本脚本生成，作者只读；核对只认 # 前的哈希与序次，@ 后过时只告警。
    骨架：散文句出整句一行与各分句一行候选；表格行只出每格候选；编号 C-001 起排，
          为候选工作号；首次发布按保留行从 C-001 起连续重编（04 号第 3 节）。
          主张栏预填原文。
    核对：R1 每分句至少被一行覆盖；R2 每行锚在正文存在；R3 编号非空且唯一；
          R4 显示段与现位置不符，告警不拦；R5 类型属五类且归类理由已填；
          R6 来源定位可解析；R7 事实有可用来源、判断有推理与反证三格、
          规定有授权、引文有可引来源。
    差异：改版后出差异单。保留、变化、消失、新行、新分句、下游连带六项；
          变化的旧行作草稿；有待办退出 1，无待办退出 0。

    来源栏写法：种类名后接冒号，多条用分号隔开；网上条内用逗号。
        原料：<路径>:<起>-<止>
        网上：<网址>，取用 <日期>，快照 <路径>
        对话：<记录>，第<N>轮
        确认：<记录>，第<N>轮

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, parse_tables, read_text, row_get  # noqa: E402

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


def _cells(row: str) -> list[str]:
    s = row.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    parts = s.replace("\\|", "\x00").split("|")
    return [c.replace("\x00", "|").strip() for c in parts]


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


def main(argv: list[str] | None = None) -> int:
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


if __name__ == "__main__":
    sys.exit(main())
