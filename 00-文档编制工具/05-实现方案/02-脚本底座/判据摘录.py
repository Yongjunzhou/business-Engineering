#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据摘录：运行期必读依据从设计正本冻结为 03-判据参数/15-判据摘录/。

每份摘录记来源路径、来源指纹、来源行段与摘录正文；索引.json 记各来源的
来源指纹与各摘录正文在摘录文件内的行段。构建期由 `清单接入 生成判据摘录`
从正本重出；运行期必读依据的 path/start/end 指摘录文件，不指 00-指南手册 正本。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
ROOT = TOOL_DIR.parents[1]
EXCERPT_DIR = TOOL_DIR / "03-判据参数" / "15-判据摘录"
INDEX_FILE = EXCERPT_DIR / "索引.json"
GUIDE_PREFIX = "00-文档编制工具/00-指南手册/"

GUIDE_00_REL = GUIDE_PREFIX + "00-文档编制作业指南.md"
GUIDE_07_REL = GUIDE_PREFIX + "07-作业指南概要设计.md"
GUIDE_00_SECTIONS = ("6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7",
                     "7.1", "7.2", "7.3", "7.7")
GUIDE_07_SECTIONS = ("3.2",)
GUIDE_TYPE_MANUALS = (
    "09-通用文档内容规定.md",
    "10-报告编制手册规定.md",
    "11-通用研究报告规定.md",
    "12-产品数据规范规定.md",
    "13-产品数据范例规定.md",
    "14-方法与概念解析规定.md",
    "15-问题与方案报告规定.md",
    "16-指南及其skill规定.md",
    "50-书稿编制手册规定.md",
    "51-通用书稿章节规定.md",
    "52-架构师各章节规定.md",
)
TYPE_SECTION_KEYWORDS = ("框架表", "本类判据", "通用底线", "证据与度量", "特例与判例")


def _sha8(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return str(path)


def _heading_lines(lines: list[str]) -> list[tuple[int, int, str]]:
    """标题行（行号, 级别, 题文），跳过代码围栏内的行。"""
    out: list[tuple[int, int, str]] = []
    in_fence = False
    for i, line in enumerate(lines, 1):
        s = line.lstrip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def _span_end(lines: list[str], heads: list[tuple[int, int, str]],
              i: int, level: int) -> int:
    end = len(lines)
    for ln, lv, _ in heads:
        if ln > i and lv <= level:
            end = ln - 1
            break
    while end > i and not lines[end - 1].strip():
        end -= 1
    return end


def _clause_heading_range(lines: list[str], num: str):
    """按节号取行段：标题起，到同级或更高级标题前一行为止，不裁尾空行。"""
    pat = re.compile(rf"^(#{{1,6}})\s*§?{re.escape(num)}(?:\s|、|$)")
    for i, line in enumerate(lines, 1):
        m = pat.match(line)
        if not m:
            continue
        level = len(m.group(1))
        end = len(lines)
        for j in range(i + 1, len(lines) + 1):
            m2 = re.match(r"^(#{1,6})\s", lines[j - 1])
            if m2 and len(m2.group(1)) <= level:
                end = j - 1
                break
        return i, end
    return None


def _heading_span_by_keyword(lines: list[str], keyword: str):
    heads = _heading_lines(lines)
    for i, level, title in heads:
        if keyword in title:
            return {"anchor": title.strip(), "start": i,
                    "end": _span_end(lines, heads, i, level)}
    return None


def _block_name(heading: str, fallback: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)*)\s+", heading.strip())
    return m.group(1) if m else fallback


def _build_block_id(source_stem: str, name: str) -> str:
    return f"{source_stem}/{name}"


def _write_excerpt_file(block: dict, source_rel: str, fp: str,
                        body: list[str], today: str) -> tuple[str, int, int]:
    header = [
        f"# 判据摘录：{block['title']}",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 摘录编号 | {block['id']} |",
        f"| 来源路径 | {source_rel} |",
        f"| 来源指纹 | {fp} |",
        f"| 来源行段 | {block['start']}-{block['end']} |",
        f"| 摘录日期 | {today} |",
        "",
        "## 摘录正文",
        "",
    ]
    body_start = len(header) + 1
    body_end = body_start + len(body) - 1
    content = "\n".join(header + body) + "\n"
    out_path = EXCERPT_DIR / block["id"].split("/", 1)[0] / (block["id"].split("/", 1)[1] + ".md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(content.encode("utf-8"))
    return _rel(out_path), body_start, body_end


def _source_blocks() -> list[dict]:
    """返回来来源、行段、题名与摘录编号的清单（不写盘）。"""
    items: list[dict] = []

    def add(source_rel: str, start: int, end: int, title: str, name: str):
        stem = Path(source_rel).stem
        items.append({
            "source": source_rel, "start": start, "end": end,
            "title": title, "name": name,
            "id": _build_block_id(stem, name),
        })

    # 00 号：六至七章判据与附录 D 模板整段
    p00 = ROOT / GUIDE_00_REL
    lines00 = _read_lines(p00)
    for sec in GUIDE_00_SECTIONS:
        rng = _clause_heading_range(lines00, sec)
        if not rng:
            raise ValueError(f"条款锚缺失：{GUIDE_00_REL} §{sec}")
        add(GUIDE_00_REL, rng[0], rng[1], lines00[rng[0] - 1].lstrip("# ").strip(), sec)
    rng = _clause_heading_range(lines00, "附录 D")
    if not rng:
        raise ValueError(f"条款锚缺失：{GUIDE_00_REL} 附录 D")
    add(GUIDE_00_REL, rng[0], rng[1], lines00[rng[0] - 1].lstrip("# ").strip(), "附录D")

    # 07 号：3.2 状态与守卫
    p07 = ROOT / GUIDE_07_REL
    if not p07.is_file():
        raise ValueError(f"07 号概要设计不存在：{GUIDE_07_REL}")
    lines07 = _read_lines(p07)
    for sec in GUIDE_07_SECTIONS:
        rng = _clause_heading_range(lines07, sec)
        if not rng or "状态与守卫" not in lines07[rng[0] - 1]:
            raise ValueError(f"条款锚缺失或标题不符：{GUIDE_07_REL} §{sec}")
        add(GUIDE_07_REL, rng[0], rng[1], lines07[rng[0] - 1].lstrip("# ").strip(), sec)

    # 十一本类型规定：五段判据
    for name in GUIDE_TYPE_MANUALS:
        rel = GUIDE_PREFIX + name
        p = ROOT / rel
        if not p.is_file():
            raise ValueError(f"类型规定不存在：{rel}")
        lines = _read_lines(p)
        for kw in TYPE_SECTION_KEYWORDS:
            sec = _heading_span_by_keyword(lines, kw)
            if not sec:
                raise ValueError(f"类型判据段缺失：{rel} 关键词「{kw}」")
            title = lines[sec["start"] - 1].lstrip("# ").strip()
            add(rel, sec["start"], sec["end"], title,
                _block_name(sec["anchor"], kw))
    return items


def build_excerpts() -> dict:
    """从正本重出全部判据摘录与索引；返回册数与来源数。"""
    items = _source_blocks()
    today = datetime.now().strftime("%Y-%m-%d")
    cache: dict[str, dict] = {}
    written: set[Path] = set()
    sources: dict[str, dict] = {}
    for item in items:
        src_rel = item["source"]
        if src_rel not in cache:
            p = ROOT / src_rel
            lines = _read_lines(p)
            fp = _sha8(p)
            cache[src_rel] = {"lines": lines, "fp": fp, "n": len(lines)}
            sources[src_rel] = {"fp": fp, "lines": len(lines), "blocks": []}
        src = cache[src_rel]
        body = src["lines"][item["start"] - 1:item["end"]]
        path, b_start, b_end = _write_excerpt_file(item, src_rel, src["fp"], body, today)
        written.add(ROOT / path)
        sources[src_rel]["blocks"].append({
            "id": item["id"], "title": item["title"],
            "start": item["start"], "end": item["end"],
            "path": path, "body_start": b_start, "body_end": b_end,
        })
    if EXCERPT_DIR.is_dir():
        for old in sorted(EXCERPT_DIR.rglob("*.md")):
            if old not in written:
                old.unlink()
    data = {
        "schema": 1,
        "note": ("运行期必读依据的冻结判据摘录；每份摘录记来源路径、来源指纹、"
                 "来源行段与摘录正文。构建期由 清单接入 生成判据摘录 重出，"
                 "来源正本改动须重出；运行期只读本目录。"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "sources": sources,
    }
    EXCERPT_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return {"blocks": len(items), "sources": len(sources)}


def load_index() -> dict:
    if not INDEX_FILE.is_file():
        return {}
    try:
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _norm_rel(path: str) -> str:
    return str(path or "").replace("\\", "/")


def lookup_block(source_rel: str, start: int, end: int,
                 index: dict | None = None) -> dict | None:
    """按来源路径与来源行段找摘录块；行段须落在一个块内。"""
    idx = index if index is not None else load_index()
    src = (idx.get("sources") or {}).get(_norm_rel(source_rel))
    if not src:
        return None
    hits: list[tuple[int, dict]] = []
    for b in src.get("blocks") or []:
        if int(b.get("start", 0)) <= start and end <= int(b.get("end", 0)):
            hits.append((int(b["end"]) - int(b["start"]), b))
    if not hits:
        return None
    hits.sort(key=lambda x: x[0])
    return hits[0][1]


def is_guide_path(path: str) -> bool:
    return _norm_rel(path).startswith(GUIDE_PREFIX)


def resolve_entry(entry: dict, index: dict | None = None) -> dict:
    """把一条指 00-指南手册 的必读条目改指摘录文件；其余原样返回。"""
    path = _norm_rel(entry.get("path"))
    if not is_guide_path(path):
        return dict(entry)
    try:
        start = int(entry.get("start"))
        end = int(entry.get("end"))
    except (TypeError, ValueError):
        raise ValueError(f"必读条目缺行段：{path}")
    if end < start:
        raise ValueError(f"必读条目行段倒置：{path} {start}-{end}")
    block = lookup_block(path, start, end, index)
    if not block:
        raise ValueError(
            f"判据摘录缺失：{path} {start}-{end}；先跑 清单接入 生成判据摘录")
    out = dict(entry)
    out["path"] = block["path"]
    out["start"] = int(block["body_start"]) + (start - int(block["start"]))
    out["end"] = int(block["body_start"]) + (end - int(block["start"]))
    return out


def resolve_entries(entries: list[dict], index: dict | None = None) -> list[dict]:
    idx = index if index is not None else load_index()
    out: list[dict] = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        out.append(resolve_entry(e, idx))
    return out


def verify_excerpts() -> list[str]:
    """校验摘录与来源正本及索引一致；返回问题清单。"""
    problems: list[str] = []
    idx = load_index()
    sources = idx.get("sources") or {}
    if not sources:
        return ["判据摘录索引不存在或为空：先跑 清单接入 生成判据摘录"]
    for src_rel, src in sources.items():
        p = ROOT / src_rel
        if not p.is_file():
            problems.append(f"来源正本不存在：{src_rel}")
            continue
        if _sha8(p) != str(src.get("fp") or ""):
            problems.append(f"来源指纹不符：{src_rel} 记 {src.get('fp')}，现行 {_sha8(p)}；重跑 生成判据摘录")
            continue
        lines = _read_lines(p)
        if len(lines) != int(src.get("lines") or 0):
            problems.append(f"来源行数不符：{src_rel}")
            continue
        for b in src.get("blocks") or []:
            fp = ROOT / str(b.get("path") or "")
            if not fp.is_file():
                problems.append(f"摘录文件不存在：{b.get('path')}")
                continue
            text_lines = _read_lines(fp)
            bs, be = int(b.get("body_start") or 0), int(b.get("body_end") or 0)
            if bs < 1 or be < bs or be > len(text_lines):
                problems.append(f"摘录正文行段越界：{b.get('path')} {bs}-{be}")
                continue
            want = lines[int(b["start"]) - 1:int(b["end"])]
            got = text_lines[bs - 1:be]
            if got != want:
                problems.append(f"摘录正文与来源不符：{b.get('path')}；重跑 生成判据摘录")
    return problems
