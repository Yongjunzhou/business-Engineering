#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据摘录运行期接口：读判据摘录索引（路径登记表 excerpts.index），把来源路径与行段映到摘录。

摘录与索引由构建期命令 `清单接入 生成判据摘录` 从设计正本重出；运行期只查索引
与读摘录文件，不打开设计正本。每份摘录记来源路径、来源指纹、来源行段与摘录正文。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 路径登记 import path_of, rel_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
TOOL_DIR = ROOT / "00-文档编制工具" / "05-实现方案"
EXCERPT_DIR = path_of("excerpts.dir")
INDEX_FILE = path_of("excerpts.index")
CATALOG_FILE = path_of("excerpts.catalog")
INTERNAL_PREFIX = "00-文档编制工具/05-实现方案/"
NEW_COMPONENT_PREFIX = "00-文档编制工具-pro/08-构件生成/20-构件/"
EXCERPTED_PREFIXES = (
    "00-文档编制工具/02-系统需求/",
    "00-文档编制工具/04-概要设计/",
    NEW_COMPONENT_PREFIX + "GJ-01 作业指南文本/",
    NEW_COMPONENT_PREFIX + "GJ-02 文档内容规定文本/",
)


def _sha8(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _norm_rel(raw) -> str:
    """路径参数化成相对仓库根的 posix 路径；越出仓库的原样返回。"""
    s = str(raw or "").replace("\\", "/").strip()
    if not s:
        return ""
    p = Path(s)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(ROOT.resolve()).as_posix()
        except Exception:
            return s
    return s.lstrip("./")


def load_index() -> dict:
    if not INDEX_FILE.is_file():
        return {}
    try:
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def source_record(path) -> dict | None:
    """查路径对应的摘录来源记录（含来源指纹、行数与摘录块）；不在索引返回 None。"""
    rel = _norm_rel(path)
    if not rel:
        return None
    rec = (load_index().get("sources") or {}).get(rel)
    return rec if isinstance(rec, dict) else None


def frozen_fp(path) -> str:
    rec = source_record(path)
    return str((rec or {}).get("fp") or "") if rec else ""


def default_guide_rel() -> str:
    """默认指南来源路径固定为 00 号作业指南，不靠索引首条 00- 取名。"""
    return rel_path("design.guide")


def manual_catalog_records() -> list[dict]:
    """摘录目录下的冻结手册目录记录；构建期按设计正本目录文件清单重出。"""
    if not CATALOG_FILE.is_file():
        return []
    try:
        data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("manuals") if isinstance(data, dict) else data
    return [x for x in (items or []) if isinstance(x, dict)]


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


def _is_internal(rel: str) -> bool:
    if rel.startswith(EXCERPTED_PREFIXES):
        return False
    return rel.startswith((INTERNAL_PREFIX, NEW_COMPONENT_PREFIX, "20-判据资料/"))


def resolve_entry(entry: dict, index: dict | None = None) -> dict:
    """把一条指设计正本的必读条目改指摘录文件；05-实现方案 内条目原样返回。"""
    rel = _norm_rel(entry.get("path"))
    if _is_internal(rel):
        return dict(entry)
    try:
        start = int(entry.get("start"))
        end = int(entry.get("end"))
    except (TypeError, ValueError):
        raise ValueError(f"必读条目缺行段：{rel}")
    if end < start:
        raise ValueError(f"必读条目行段倒置：{rel} {start}-{end}")
    block = lookup_block(rel, start, end, index)
    if not block:
        raise ValueError(
            f"判据摘录缺失：{rel} {start}-{end}；先跑 清单接入 生成判据摘录")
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
    """校验摘录与来源正本及索引一致；返回问题清单。构建期 --check 用。"""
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
