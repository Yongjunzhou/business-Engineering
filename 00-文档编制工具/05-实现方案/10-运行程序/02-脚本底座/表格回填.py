#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表格回填：主笔机械清单写回 D-5-8、D-5-9 与 D-5-11 节内表。

只写机械列与候选行；已有行的语义列按匹配保留。清单表首行写稿指纹；稿改重出，
指纹不符由 结构核对 覆盖核对 --file 拒。所有清单表按模板登记的表头找，不按表序猜。
"""
from __future__ import annotations

import difflib
import importlib.util
import json
import re
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 脚本底座 import TOOL_DIR, parse_tables, read_text, sha8  # noqa: E402
from 核查共用 import han_count, prose_paragraphs  # noqa: E402

REPO = TOOL_DIR.parents[1]
_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
       "八": 8, "九": 9, "十": 10}


@lru_cache(maxsize=1)
def scanner():
    """按需载入 07-形式扫描引擎，复用它的候选扫描与量尺。"""
    p = Path(__file__).resolve().parents[1] / "01-工作脚本" / "02-脚本实现" / "07-形式扫描引擎.py"
    spec = importlib.util.spec_from_file_location("ruler_fill", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@lru_cache(maxsize=1)
def _review_module():
    p = Path(__file__).resolve().parent / "模型30.py"
    spec = importlib.util.spec_from_file_location("模型30_fill", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- 表格定位与写回

def _split(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_sep(line: str) -> bool:
    cells = _split(line)
    return bool(cells) and all(c and set(c) <= set("-: ") for c in cells)


def _c(v) -> str:
    return str(v if v is not None else "").replace("\n", " ").replace("|", "｜").strip()


def _row(cells) -> str:
    return "| " + " | ".join(_c(x) for x in cells) + " |"


def _table_row(line: str) -> bool:
    return line.strip().startswith("|")


def _section_range(lines: list[str], name: str):
    start = level = None
    for i, l in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if not m:
            continue
        if start is None:
            if name in m.group(2):
                start, level = i, len(m.group(1))
        elif len(m.group(1)) <= level:
            return start, i
    if start is None:
        return None
    return start, len(lines)


def find_table(lines: list[str], header_has, section: str | None = None):
    lo, hi = 0, len(lines)
    if section:
        r = _section_range(lines, section)
        if r is None:
            return None
        lo, hi = r
    i = lo
    while i < hi:
        if _table_row(lines[i]) and i + 1 < hi and _is_sep(lines[i + 1]):
            header = _split(lines[i])
            j = i + 2
            while j < hi and _table_row(lines[j]):
                j += 1
            if all(any(h in hc for hc in header) for h in header_has):
                rows = [(k, _split(lines[k])) for k in range(i + 2, j)]
                return {"header": header, "header_idx": i, "sep_idx": i + 1,
                        "rows": rows, "end": j}
            i = j
        else:
            i += 1
    return None


def table_dicts(tbl: dict) -> list[dict]:
    hdr = tbl["header"]
    out = []
    for ln, cells in tbl["rows"]:
        if not any(str(c).strip() for c in cells):
            continue
        d = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(hdr)}
        d["_line"] = ln
        out.append(d)
    return out


def _replace_rows(lines: list[str], tbl: dict, rows: list[list]) -> None:
    new = [_row(r) for r in rows]
    lines[tbl["header_idx"] + 2:tbl["end"]] = new


def _write_lines(path: Path, lines: list[str]) -> None:
    raw = path.read_bytes()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    text = nl.join(lines)
    if raw.endswith(b"\n") or raw.endswith(b"\r\n"):
        text += nl
    path.write_bytes(text.encode("utf-8"))


def _row_by_header(tbl: dict, values: dict) -> list[str]:
    return [str(values.get(h, "")) for h in tbl["header"]]


def _is_fp_dict(d: dict) -> bool:
    vals = [str(v).strip() for k, v in d.items() if k != "_line"]
    no = str(d.get("项目编号") or "").strip()
    if no.endswith("-00"):
        return True
    if "稿指纹" in vals:
        return True
    for k in ("核对对象", "段落位置", "量具命中"):
        if str(d.get(k) or "").strip() == "稿指纹":
            return True
    return False


# ---------------------------------------------------------------- 位置与框架行号

def heading_map(lines: list[str]) -> dict[int, str]:
    """行号（1 起）→ 最近的上一个标题文字。"""
    cur = ""
    out: dict[int, str] = {}
    for i, l in enumerate(lines, 1):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if m:
            cur = m.group(2).strip()
        out[i] = cur
    return out


def _default_framework(table_path: Path) -> Path | None:
    root = table_path.parent.parent
    p = root / "3" / "框架与标题.md"
    return p if p.is_file() else None


def load_framework_map(path) -> dict:
    if not path:
        return {}
    p = Path(path)
    if not p.is_file():
        return {}
    lines = read_text(p).splitlines()
    tbl = find_table(lines, ["行号", "章或块"])
    if tbl is None:
        return {}
    out = {}
    for d in table_dicts(tbl):
        fno = str(d.get("行号") or "").strip()
        if not fno:
            continue
        out[fno] = {"block": str(d.get("章或块") or "").strip(),
                    "ben": str(d.get("本篇章题") or "").strip()}
    return out


def _cn_int(s: str) -> int | None:
    s = str(s or "").strip()
    if s.isdigit():
        return int(s)
    if s in _CN:
        return _CN[s]
    if len(s) == 2 and s[0] == "十":
        return 10 + _CN.get(s[1], 0)
    if len(s) == 2 and s[1] == "十":
        return _CN.get(s[0], 0) * 10
    if len(s) == 3 and s[1] == "十":
        return _CN.get(s[0], 0) * 10 + _CN.get(s[2], 0)
    return None


def framework_scope(fmap: dict, heading: str) -> str:
    """按框架条目的本篇章题或章或块，给标题找一个框架行号；找不到回空串。"""
    if not fmap or not heading:
        return ""
    h = heading.strip()
    ms = re.match(r"^(\d+)\.(\d+)", h)
    if ms:
        ch, sec = int(ms.group(1)), int(ms.group(2))
        for fno, info in fmap.items():
            mb = re.search(r"第\s*([一二三四五六七八九十]+)\s*章\s*第\s*([一二三四五六七八九十\d]+)\s*节", info["ben"])
            if mb and _cn_int(mb.group(1)) == ch and _cn_int(mb.group(2)) == sec:
                return fno
        for fno, info in fmap.items():
            if re.search(r"第\s*[一二三四五六七八九十]+\s*章\s*第", info["ben"]):
                continue
            mb = re.match(r"^第\s*([一二三四五六七八九十]+)\s*章", info["ben"])
            if mb and _cn_int(mb.group(1)) == ch:
                return fno
    mc = re.match(r"^第\s*([一二三四五六七八九十]+)\s*章", h)
    if mc:
        ch = _cn_int(mc.group(1))
        for fno, info in fmap.items():
            if re.search(r"第\s*[一二三四五六七八九十]+\s*章\s*第", info["ben"]):
                continue
            mb = re.match(r"^第\s*([一二三四五六七八九十]+)\s*章", info["ben"])
            if mb and _cn_int(mb.group(1)) == ch:
                return fno
    if re.match(r"^附录", h):
        for fno, info in fmap.items():
            if "附录" in info["ben"] or "附录" in info["block"]:
                return fno
    for fno, info in fmap.items():
        for key in (info["ben"], info["block"]):
            if key and (key in h or h in key):
                return fno
    if any(k in h for k in ("摘要", "目录", "范围声明", "题名")):
        for fno, info in fmap.items():
            if "前置件" in info["block"] or "前置件" in info["ben"]:
                return fno
    return ""


def _ctx_match(a: str, b: str) -> bool:
    a = re.sub(r"\s+", "", str(a or ""))
    b = re.sub(r"\s+", "", str(b or ""))
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    chunks = [a[i:i + 4] for i in range(0, max(0, len(a) - 3))]
    return any(c and c in b for c in chunks)


def _renumber(prefix: str, n: int) -> str:
    return f"{prefix}-{n:02d}" if n < 100 else f"{prefix}-{n:03d}"


# ---------------------------------------------------------------- D-5-8 框架表预填

def _manual_framework_rows(manual_path: Path) -> list[list[str]]:
    lines = read_text(manual_path).splitlines()
    lo, hi = 0, len(lines)
    for i, l in enumerate(lines):
        if re.match(r"^#{1,6}\s+", l) and "1.2" in l and "框架表" in l:
            lo = i
            level = len(l.split()[0])
            hi = len(lines)
            for j in range(i + 1, len(lines)):
                m = re.match(r"^(#{1,6})\s+", lines[j])
                if m and len(m.group(1)) <= level:
                    hi = j
                    break
            break
    tbl = find_table(lines[lo:hi], ["行号", "章或块", "必含要素", "对应判据号"])
    if tbl is None:
        return []
    out = []
    for d in table_dicts(tbl):
        fno = str(d.get("行号") or "").strip()
        if not fno:
            continue
        out.append([fno, d.get("章或块", ""), d.get("必含要素", ""),
                    "", "", d.get("对应判据号", ""), ""])
    return out


def prefill_d5_8_framework(text: str, manual_path) -> str:
    """把类型规定 1.2 框架表的行号、章或块、必含要素、对应判据号预填进 D-5-8 框架条目。"""
    if not manual_path:
        return text
    p = Path(str(manual_path))
    if not p.is_absolute():
        p = REPO / p
    if not p.is_file():
        return text
    rows = _manual_framework_rows(p)
    if not rows:
        return text
    lines = text.splitlines()
    tbl = find_table(lines, ["行号", "章或块", "必含要素", "状态"], section="框架条目")
    if tbl is None:
        return text
    new = [_row(_row_by_header(tbl, {
        "行号": r[0], "章或块": r[1], "必含要素": r[2],
        "本篇章题": "", "本篇放什么": "", "对应判据号": r[5], "状态": "",
    })) for r in rows]
    lines[tbl["header_idx"] + 2:tbl["end"]] = new
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def _manual_from_state(state: dict | None):
    if not isinstance(state, dict):
        return None
    tb = state.get("type_binding")
    if isinstance(tb, dict):
        for k in ("manual_path", "manual"):
            if tb.get(k):
                return tb.get(k)
    for k in ("manual_path", "manual"):
        if state.get(k):
            return state.get(k)
    return None


# ---------------------------------------------------------------- 单字与量词指代清单

def _merge_rows(old_rows: list[dict], candidates: list[dict], prefix: str, fp: str,
                doc: Path, framework: dict, key_fn, copy_fn, build_fn) -> tuple[list[list], int]:
    """candidates 依次匹配旧行；匹配上的旧行语义列保留，编号重排。"""
    used = [False] * len(old_rows)
    matched = 0
    data = []
    for cand in candidates:
        best, best_score = -1, 0
        for i, old in enumerate(old_rows):
            if used[i]:
                continue
            s = key_fn(cand, old)
            if s > best_score:
                best, best_score = i, s
        keep = old_rows[best] if best >= 0 else {}
        if best >= 0:
            used[best] = True
            matched += 1
        data.append(build_fn(cand, keep))
    for i, old in enumerate(old_rows):
        if not used[i]:
            data.append(build_fn(None, old))
    return data, matched


def write_back_单字(doc_path, table_path, framework_path=None) -> dict:
    doc, table = Path(doc_path), Path(table_path)
    if not doc.is_file():
        raise FileNotFoundError(f"正文不存在：{doc}")
    if not table.is_file():
        raise FileNotFoundError(f"表不存在：{table}")
    mod = scanner()
    hits = mod.scan_单字词性(str(doc))
    if hits is None:
        raise RuntimeError("单字词性需要 jieba：先运行 python3 -m pip install -r 00-文档编制工具/05-实现方案/requirements.txt")
    text = read_text(doc)
    hmap = heading_map(text.splitlines())
    fmap = load_framework_map(framework_path or _default_framework(table))
    cands = []
    for ln, word, flag, ctx in hits:
        cands.append({"word": word, "ctx": ctx, "line": ln, "heading": hmap.get(ln, ""),
                      "kind": "单字", "tag": f"{word} [{flag}]"})
    for ln, kind, word, ctx in mod.candidates_量词指代(text):
        cands.append({"word": f"{kind}：{word}", "ctx": ctx, "line": ln,
                      "heading": hmap.get(ln, ""), "kind": kind, "tag": f"{kind}：{word}"})
    lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl = find_table(lines, ["项目编号", "候选字词", "处置办法"], section="单字与量词指代清单")
    if tbl is None:
        raise ValueError("定稿与逐段处理表缺单字与量词指代清单（表头须有 项目编号、候选字词、处置办法）")
    old_rows = [d for d in table_dicts(tbl) if not _is_fp_dict(d)]
    fp = sha8(doc)

    def key_fn(cand, old):
        oc = str(old.get("候选字词") or "").strip()
        if oc == "稿指纹":
            return 0
        if str(old.get("原句文字") or "").strip() == "复算":
            return 0
        score = 0
        if cand["kind"] == "单字":
            if oc == cand["word"] or oc.startswith(cand["word"] + " ") or oc == cand["tag"]:
                score += 2
            elif cand["word"] in oc and len(oc) <= 4:
                score += 1
        else:
            if oc != cand["word"]:
                return 0
            score += 2
        if _ctx_match(cand["ctx"], str(old.get("原句文字") or "")):
            score += 5
        return score

    def build(cand, old):
        if cand is None:
            return {
                "行号": str(old.get("行号") or ""), "候选字词": old.get("候选字词", ""),
                "原句文字": old.get("原句文字", ""), "词素判定": old.get("词素判定", ""),
                "处置办法": old.get("处置办法", ""), "改后文字": old.get("改后文字", ""),
                "判留理由": old.get("判留理由", ""),
            }
        fno = framework_scope(fmap, cand["heading"]) or str(old.get("行号") or "")
        return {
            "行号": fno, "候选字词": cand["word"], "原句文字": cand["ctx"],
            "词素判定": old.get("词素判定", ""), "处置办法": old.get("处置办法", ""),
            "改后文字": old.get("改后文字", ""), "判留理由": old.get("判留理由", ""),
        }

    data, matched = _merge_rows(old_rows, cands, "DZ", fp, doc, fmap, key_fn, None, build)
    rows = [_row_by_header(tbl, {"项目编号": "DZ-00", "行号": "全篇", "候选字词": "稿指纹",
                                  "原句文字": "复算", "词素判定": f"稿指纹：{fp}",
                                  "处置办法": "—", "改后文字": "—", "判留理由": "—"})]
    for i, d in enumerate(data, 1):
        vals = {"项目编号": _renumber("DZ", i), **d}
        rows.append(_row_by_header(tbl, vals))
    _replace_rows(lines, tbl, rows)
    _write_lines(table, lines)
    return {"candidates": len(cands), "matched": matched, "fp": fp, "rows": len(data)}


# ---------------------------------------------------------------- 数字与喻体清单

def write_back_数字喻体(doc_path, table_path, framework_path=None) -> dict:
    doc, table = Path(doc_path), Path(table_path)
    if not doc.is_file():
        raise FileNotFoundError(f"正文不存在：{doc}")
    if not table.is_file():
        raise FileNotFoundError(f"表不存在：{table}")
    mod = scanner()
    text = read_text(doc)
    hmap = heading_map(text.splitlines())
    fmap = load_framework_map(framework_path or _default_framework(table))
    cands = []
    for ln, cand, ctx in mod.candidates_数字名(doc):
        cands.append({"word": f"数字名：{cand}", "ctx": ctx, "line": ln,
                      "heading": hmap.get(ln, ""), "kind": "数字"})
    for ln, word, ctx in mod.candidates_喻体(text):
        cands.append({"word": f"喻体：{word}", "ctx": ctx, "line": ln,
                      "heading": hmap.get(ln, ""), "kind": "喻体"})
    for ln, kind, word, ctx in mod.candidates_量词指代(text):
        if kind != "量词":
            continue
        cands.append({"word": f"量词：{word}", "ctx": ctx, "line": ln,
                      "heading": hmap.get(ln, ""), "kind": "量词"})
    lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl = find_table(lines, ["项目编号", "核对对象", "原文摘句"], section="数字与喻体清单")
    if tbl is None:
        raise ValueError("定稿与逐段处理表缺数字与喻体清单（表头须有 项目编号、核对对象、原文摘句）")
    old_rows = [d for d in table_dicts(tbl) if not _is_fp_dict(d)]
    fp = sha8(doc)

    def key_fn(cand, old):
        oc = str(old.get("核对对象") or "").strip()
        score = 0
        if oc == cand["word"]:
            score += 2
        elif cand["kind"] == "数字" and oc.startswith("数字名") and cand["word"].split("：", 1)[1] in oc:
            score += 1
        elif cand["kind"] == "喻体" and oc.startswith("喻体") and cand["word"].split("：", 1)[1] in oc:
            score += 1
        elif cand["kind"] == "量词" and oc.startswith("量词") and cand["word"].split("：", 1)[1] in oc:
            score += 1
        else:
            return 0
        if _ctx_match(cand["ctx"], str(old.get("原文摘句") or "")):
            score += 5
        return score

    def build(cand, old):
        if cand is None:
            return {"行号": str(old.get("行号") or ""), "核对对象": old.get("核对对象", ""),
                    "所在位置": old.get("所在位置", ""), "原文摘句": old.get("原文摘句", ""),
                    "问题说明": old.get("问题说明", ""), "处置办法": old.get("处置办法", "")}
        fno = framework_scope(fmap, cand["heading"]) or str(old.get("行号") or "")
        return {"行号": fno, "核对对象": cand["word"],
                "所在位置": cand["heading"], "原文摘句": cand["ctx"],
                "问题说明": old.get("问题说明", ""), "处置办法": old.get("处置办法", "")}

    data, matched = _merge_rows(old_rows, cands, "SM", fp, doc, fmap, key_fn, None, build)
    rows = [_row_by_header(tbl, {"项目编号": "SM-00", "行号": "全篇", "核对对象": "稿指纹",
                                  "所在位置": "复算", "原文摘句": f"稿指纹：{fp}",
                                  "问题说明": "—", "处置办法": "—"})]
    for i, d in enumerate(data, 1):
        rows.append(_row_by_header(tbl, {"项目编号": _renumber("SM", i), **d}))
    _replace_rows(lines, tbl, rows)
    _write_lines(table, lines)
    return {"candidates": len(cands), "matched": matched, "fp": fp, "rows": len(data)}


# ---------------------------------------------------------------- 逐段处理表

def _draft_paragraphs(draft_path) -> list[str]:
    if not draft_path:
        return []
    p = Path(draft_path)
    if not p.is_file():
        return []
    lines = read_text(p).splitlines()
    lo = None
    level = 2
    for i, l in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if m and "正文初稿" in m.group(2):
            lo, level = i + 1, len(m.group(1))
            break
    if lo is not None:
        end = len(lines)
        for j in range(lo, len(lines)):
            m = re.match(r"^(#{1,6})\s+", lines[j])
            if m and len(m.group(1)) <= level:
                end = j
                break
        body = "\n".join(lines[lo:end])
        return [s for _, s in prose_paragraphs(body)]
    return [s for _, s in prose_paragraphs(read_text(p))]


def _diff_pairs(final_paras: list[str], draft_paras: list[str]):
    """返回 (same_flags, before_texts)。按段序对齐，改动的段给改动前文候选。"""
    n = len(final_paras)
    same = [False] * n
    before: list[str | None] = [None] * n
    if not draft_paras:
        return same, before
    a = [re.sub(r"\s+", "", x) for x in draft_paras]
    b = [re.sub(r"\s+", "", x) for x in final_paras]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(j2 - j1):
                same[j1 + k] = True
        elif tag == "replace":
            avail = list(range(i1, i2))
            used: set[int] = set()
            for j in range(j1, j2):
                best, bs = None, 0.0
                for i in avail:
                    if i in used:
                        continue
                    r = difflib.SequenceMatcher(None, draft_paras[i], final_paras[j]).ratio()
                    if r > bs:
                        best, bs = i, r
                if best is not None and bs >= 0.45:
                    used.add(best)
                    before[j] = draft_paras[best]
                elif best is not None and bs > 0:
                    before[j] = draft_paras[best]
                    used.add(best)
    return same, before


def write_back_逐段(doc_path, table_path, draft_path=None, framework_path=None) -> dict:
    doc, table = Path(doc_path), Path(table_path)
    if not doc.is_file():
        raise FileNotFoundError(f"正文不存在：{doc}")
    if not table.is_file():
        raise FileNotFoundError(f"表不存在：{table}")
    text = read_text(doc)
    lines_doc = text.splitlines()
    paras = prose_paragraphs(text)
    hmap = heading_map(lines_doc)
    fmap = load_framework_map(framework_path or _default_framework(table))
    draft_paras = _draft_paragraphs(draft_path)
    same, before = _diff_pairs([s for _, s in paras], draft_paras)
    lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl = find_table(lines, ["项目编号", "段落位置", "改动情况"], section="逐段处理表")
    if tbl is None:
        raise ValueError("定稿与逐段处理表缺逐段处理表（表头须有 项目编号、段落位置、改动情况）")
    old_rows = [d for d in table_dicts(tbl) if not _is_fp_dict(d)]
    old_by_pos = {str(d.get("段落位置") or "").strip(): d for d in old_rows}
    fp = sha8(doc)
    data = []
    per_head: dict[str, int] = {}
    for idx, (ln, s) in enumerate(paras):
        head = hmap.get(ln, "")
        per_head[head] = per_head.get(head, 0) + 1
        pos = f"{head} 第 {per_head[head]} 段" if head else f"第 {per_head[head]} 段"
        old = old_by_pos.get(pos, {})
        changed = not same[idx]
        old_after = str(old.get("改动后文") or "").strip()
        if old and (not changed or old_after in ("", "—") or old_after == s):
            keep = old
        else:
            keep = {"行号": old.get("行号", "")} if old else {}
        fno = framework_scope(fmap, head) or str(keep.get("行号") or "")
        data.append({
            "行号": fno, "段落位置": pos,
            "段落功能": keep.get("段落功能", ""), "功能句子": keep.get("功能句子", ""),
            "改动情况": keep.get("改动情况", ""), "挂靠判据": keep.get("挂靠判据", ""),
            "改动前文": (before[idx] or "") if changed and before[idx] else (old.get("改动前文", "") if old and same[idx] else "—"),
            "改动后文": s if changed else "—",
            "内容影响": keep.get("内容影响", ""), "未动理由": keep.get("未动理由", ""),
            "核对结果": keep.get("核对结果", ""),
        })
    rows = [_row_by_header(tbl, {
        "项目编号": "ZD-00", "行号": "全篇", "段落位置": "稿指纹", "段落功能": "复算",
        "功能句子": f"稿指纹：{fp}", "改动情况": "一致", "挂靠判据": "—",
        "改动前文": "—", "改动后文": "—", "内容影响": "—", "未动理由": "—",
        "核对结果": "与现行稿一致"})]
    for i, d in enumerate(data, 1):
        rows.append(_row_by_header(tbl, {"项目编号": _renumber("ZD", i), **d}))
    _replace_rows(lines, tbl, rows)
    _write_lines(table, lines)
    return {"paragraphs": len(paras), "fp": fp, "draft": len(draft_paras),
            "changed": sum(1 for x in same if not x)}


# ---------------------------------------------------------------- 读数与判留表

def _heading_at(fmap: dict, hmap: dict, line_no: int) -> str:
    return hmap.get(int(line_no), "")


def _列名_hits(mod, path) -> list[tuple[int, str, str]]:
    out = []
    for r in mod.scan_列名(str(path)):
        if r.get("exempt"):
            continue
        flags = []
        if r["chars"] > mod.MAX_CHARS:
            flags.append("超八")
        elif r["chars"] < mod.MIN_CHARS:
            flags.append("不足四")
        if r["paren"]:
            flags.append("括注")
        if r["digit"]:
            flags.append("数字")
        if r["pronouns"]:
            flags.append("代词")
        if r["question"]:
            flags.append("问句")
        for f in flags:
            out.append((int(r["line"]), f"{r['name']}（{f}）", f))
    return out


def _标题_hits(mod, path) -> list[tuple[int, str, str]]:
    _mode, _counts, _tabs, rows, _total = mod.scan_file(str(path))
    out = []
    for key in mod.HARD:
        for row in (rows or {}).get(key, []):
            if isinstance(row, dict):
                out.append((int(row.get("line") or 0), key, str(row.get("title") or "")))
    return out


def _scan_counts(mod, path) -> dict:
    p = str(path)
    lines = read_text(p).splitlines()
    return {
        "单字形式": len(mod.scan_单字形式(p) or []),
        "单字扫描": len(mod.candidates_单字扫描(p) or []),
        "对偶形式": len(mod.scan_对偶(p) or []),
        "列名形式": len(_列名_hits(mod, p)),
        "标题形式": len(_标题_hits(mod, p)),
        "数字名": len(mod.candidates_数字名(Path(p))),
        "_unused": len(lines) * 0,
    }


def _measure_on_text(mod, text: str) -> dict | None:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8",
                                     delete=False) as fh:
        fh.write(text)
        tmp = Path(fh.name)
    try:
        return mod.measure(tmp)
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def _draft_full_text(draft_path) -> str | None:
    if not draft_path:
        return None
    p = Path(draft_path)
    if not p.is_file():
        return None
    lines = read_text(p).splitlines()
    for i, l in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if m and "正文初稿" in m.group(2):
            end = len(lines)
            for j in range(i + 1, len(lines)):
                m2 = re.match(r"^(#{1,6})\s+", lines[j])
                if m2 and len(m2.group(1)) <= len(m.group(1)):
                    end = j
                    break
            return "\n".join(lines[i + 1:end])
    return read_text(p)


def collect_量具_hits(doc_path) -> list[tuple[str, int, str]]:
    """量具命中清单：返回 [(量具名, 行号, 标签)]，供判留表与覆盖核对共用。"""
    mod = scanner()
    p = str(doc_path)
    hits: list[tuple[str, int, str]] = []
    for ln, rule, sent, frag in (mod.scan_对偶(p) or []):
        hits.append((f"对偶形式：{rule}", ln, ""))
    for ln, ch, fix, ctx in (mod.scan_单字形式(p) or []):
        hits.append((f"单字形式：{fix}", ln, ""))
    for ln, ch, ctx in (mod.candidates_单字扫描(p) or []):
        hits.append((f"单字扫描：{ch}", ln, ""))
    for ln, label, flag in _列名_hits(mod, p):
        hits.append((f"列名形式：{label}", ln, ""))
    for ln, key, title in _标题_hits(mod, p):
        hits.append((f"标题形式：{key}", ln, title))
    return hits


def count_量具命中(doc_path) -> int:
    return len(collect_量具_hits(doc_path))


def write_back_读数判留(doc_path, table_path, draft_path=None, framework_path=None) -> dict:
    doc, table = Path(doc_path), Path(table_path)
    if not doc.is_file():
        raise FileNotFoundError(f"正文不存在：{doc}")
    if not table.is_file():
        raise FileNotFoundError(f"表不存在：{table}")
    mod = scanner()
    doc_text = read_text(doc)
    hmap = heading_map(doc_text.splitlines())
    fmap = load_framework_map(framework_path or _default_framework(table))
    after = mod.measure(str(doc))
    if not after:
        raise ValueError("正文没有散文段，量尺无读数")
    draft_text = _draft_full_text(draft_path)
    before = _measure_on_text(mod, draft_text) if draft_text is not None else None
    ca = _scan_counts(mod, doc)
    cb = _scan_counts(mod, Path(draft_path)) if (draft_path and Path(draft_path).is_file()
                                                  and before is not None) else None
    if cb is None and draft_text is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8",
                                         delete=False) as fh:
            fh.write(draft_text)
            tmp = Path(fh.name)
        try:
            cb = _scan_counts(mod, tmp)
        finally:
            try:
                tmp.unlink()
            except Exception:
                pass
    fp = sha8(doc)
    L_MED, L_BOLD, L_DASH, L_PARA = mod.L_SENT_MED, mod.L_BOLD, mod.L_DASH, mod.L_PARA_HARD

    def v(d, key, fmt=str):
        if not d:
            return "—"
        return fmt(d[key])

    def read_row(label, key, limit, ok_fn=None, before_key=None, label_extra=None):
        a = after[key]
        b = before[key] if before else None
        a_s = f"{a:.1f}" if isinstance(a, float) else str(a)
        b_s = ("—" if b is None else (f"{b:.1f}" if isinstance(b, float) else str(b)))
        if ok_fn is None:
            judge = "—"
        else:
            judge = "通过" if ok_fn(a) else ("越线" if not ok_fn(a) else "通过")
        return {"读数项目": label, "改前读数": b_s, "改后读数": a_s,
                "范本单元读数": "无范本", "上限目标": limit, "判定结果": judge}

    reading_items = [
        read_row("散文段数", "paras", "—"),
        read_row("汉字数", "total", "—"),
        read_row("句数", "sents", "—"),
        read_row("段长超过 200 汉字", "p_over200", "0", lambda x: x == 0),
        read_row("句中位", "s_med", f"≤{L_MED}", lambda x: x <= L_MED),
        read_row("最长句", "s_max", "—"),
        read_row("破折号‰", "dash_permille", f"≤{L_DASH:.1f}", lambda x: x <= L_DASH),
        read_row("加粗块每千字", "bold_per_k", f"≤{L_BOLD:.1f}", lambda x: x <= L_BOLD),
        read_row("括号对", "pair", "—"),
        read_row("嵌套括号", "nest", "0", lambda x: x == 0),
        read_row("括号装内容", "inner_punct", "0", lambda x: x == 0),
        read_row("元话语命中", "meta", "0", lambda x: x == 0),
        read_row("内部证据标注", "internal", "0", lambda x: x == 0),
    ]
    for label, key, limit in (
            ("单字名词与动词（单字形式）", "单字形式", "0（候选逐处判留）"),
            ("单字扫描候选", "单字扫描", "—"),
            ("对偶形式命中", "对偶形式", "不设零线"),
            ("列名形式硬违规", "列名形式", "0（模板既定字段名照卡不改）"),
            ("标题形式命中", "标题形式", "0"),
            ("数字名候选", "数字名", "—")):
        a = ca.get(key, 0)
        b = cb.get(key) if cb else None
        reading_items.append({"读数项目": label, "改前读数": "—" if b is None else str(b),
                              "改后读数": str(a), "范本单元读数": "无范本",
                              "上限目标": limit, "判定结果": "—"})

    lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl1 = find_table(lines, ["项目编号", "读数项目", "改前读数"], section="读数与判留表")
    tbl2 = find_table(lines, ["项目编号", "量具命中", "判留理由"], section="读数与判留表")
    if tbl1 is None or tbl2 is None:
        raise ValueError("定稿与逐段处理表缺读数与判留表（两表：读数表与判留表）")
    old1 = {str(d.get("读数项目") or "").strip(): d for d in table_dicts(tbl1)
            if not _is_fp_dict(d)}
    rows1 = [_row_by_header(tbl1, {
        "项目编号": "JD-00", "行号": "全篇", "读数项目": "基线", "改前读数": f"稿指纹：{fp}",
        "改后读数": "无范本", "范本单元读数": "无范本",
        "上限目标": "01 号规则集第 8 章上限", "判定结果": "基线"})]
    for i, it in enumerate(reading_items, 1):
        old = old1.get(it["读数项目"], {})
        if old.get("判定结果") and old.get("判定结果") not in ("—", "通过", "越线"):
            it["判定结果"] = old.get("判定结果")
        rows1.append(_row_by_header(tbl1, {"项目编号": _renumber("JD", i), "行号": "全篇", **it}))
    _replace_rows(lines, tbl1, rows1)

    tbl2 = find_table(lines, ["项目编号", "量具命中", "判留理由"], section="读数与判留表")
    old2 = [d for d in table_dicts(tbl2) if not _is_fp_dict(d)]
    old2_by = {}
    for d in old2:
        old2_by.setdefault((str(d.get("量具命中") or "").strip(),
                            str(d.get("命中位置") or "").strip()), d)
    hits = collect_量具_hits(doc)
    rows2 = [_row_by_header(tbl2, {
        "项目编号": "JL-00", "行号": "全篇", "量具命中": "稿指纹",
        "命中位置": "复算正文定稿的 sha256 前八位",
        "判留理由": f"稿指纹：{fp}，与现行稿一致"})]
    for i, (label, ln, title) in enumerate(hits, 1):
        pos = hmap.get(ln, "") or title
        old = old2_by.get((label, pos), {})
        fno = framework_scope(fmap, pos)
        rows2.append(_row_by_header(tbl2, {
            "项目编号": _renumber("JL", i), "行号": fno, "量具命中": label,
            "命中位置": pos, "判留理由": old.get("判留理由", "")}))
    _replace_rows(lines, tbl2, rows2)
    _write_lines(table, lines)
    return {"fp": fp, "readings": len(reading_items), "hits": len(hits)}


# ---------------------------------------------------------------- 扫描单

_SENT_SPLIT = re.compile(r"[^。！？]*[。！？]|[^。！？]+$")


def write_back_扫描单(doc_path, table_path) -> dict:
    doc, table = Path(doc_path), Path(table_path)
    if not doc.is_file():
        raise FileNotFoundError(f"正文不存在：{doc}")
    if not table.is_file():
        raise FileNotFoundError(f"表不存在：{table}")
    text = read_text(doc)
    lines_doc = text.splitlines()
    hmap = heading_map(lines_doc)
    sents = []
    for ln, s in prose_paragraphs(text):
        for piece in _SENT_SPLIT.findall(s):
            piece = piece.strip()
            if piece and han_count(piece) > 0:
                sents.append((ln, piece))
    lines = table.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl = find_table(lines, ["项目编号", "句序编号", "原句文字"], section="扫描单")
    if tbl is None:
        raise ValueError("正文与工作记录缺扫描单（表头须有 项目编号、句序编号、原句文字）")
    old_rows = [d for d in table_dicts(tbl) if not _is_fp_dict(d)]
    old_by = {}
    for d in old_rows:
        old_by.setdefault((str(d.get("句序编号") or "").strip(),
                           str(d.get("原句文字") or "").strip()), d)
    rows = []
    for i, (ln, piece) in enumerate(sents, 1):
        sno = f"S-{i:03d}"
        old = old_by.get((sno, piece), {})
        rows.append(_row_by_header(tbl, {
            "项目编号": f"SM-{i:03d}", "行号": old.get("行号", ""),
            "句序编号": sno, "原句文字": piece,
            "改后文字": old.get("改后文字", ""),
            "扫描类别": old.get("扫描类别", "未判") or "未判",
            "处置理由": old.get("处置理由", "")}))
    _replace_rows(lines, tbl, rows)
    _write_lines(table, lines)
    return {"sentences": len(sents), "rows": len(rows)}


# ---------------------------------------------------------------- 修改处置表

_REWORK_HEAD = ["编号", "来源路次", "问题", "处置", "证据位置"]


def write_back_修改处置(task_root, step_dir, table_path=None) -> dict:
    root, sd = Path(task_root), Path(step_dir)
    st_path = root / "批次状态.json"
    if not st_path.is_file():
        raise FileNotFoundError(f"批次状态不存在：{st_path}")
    state = json.loads(st_path.read_text(encoding="utf-8"))
    state = {**state, "task_root": str(root), "step_dir": str(sd)}
    manifest = state.get("manifest")
    if isinstance(manifest, str) and Path(manifest).is_file():
        try:
            manifest = json.loads(Path(manifest).read_text(encoding="utf-8"))
        except Exception:
            manifest = None
    mod = _review_module()
    items = mod.cap_rework_items(state, manifest if isinstance(manifest, dict) else None)
    target = Path(table_path) if table_path else sd / "生成说明.md"
    if not target.is_file():
        raise FileNotFoundError(f"生成说明不存在：{target}")
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    tbl = find_table(lines, ["编号", "来源路次", "问题", "处置", "证据位置"])
    if tbl is None:
        lines += ["", "## 修改处置表", "",
                  "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |",
                  "|---|---|---|---|---|"]
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        lines = target.read_text(encoding="utf-8").splitlines()
        tbl = find_table(lines, ["编号", "来源路次", "问题", "处置", "证据位置"])
    if tbl is None:
        raise ValueError("生成说明缺修改处置表（表头须有 编号、来源路次、问题、处置、证据位置）")
    old_rows = table_dicts(tbl)
    old_by = {str(d.get("编号") or "").strip().upper(): d for d in old_rows}
    rows = []
    used = set()
    for it in items:
        key = str(it.get("key") or "").strip()
        old = old_by.get(key.upper(), {})
        used.add(key.upper())
        loc = str(it.get("location") or "").strip()
        prob = str(it.get("problem") or "").strip()
        problem = f"{loc}：{prob}" if loc and loc not in prob else prob
        rows.append(_row_by_header(tbl, {
            "编号": key, "来源路次": str(it.get("route") or ""),
            "问题": problem, "处置": old.get("处置", ""),
            "证据位置": old.get("证据位置", "")}))
    for old in old_rows:
        no = str(old.get("编号") or "").strip().upper()
        if no and no not in used:
            rows.append(_row_by_header(tbl, {h: old.get(h, "") for h in tbl["header"]}))
    _replace_rows(lines, tbl, rows)
    _write_lines(target, lines)
    return {"items": len(items), "rows": len(rows), "path": str(target)}
