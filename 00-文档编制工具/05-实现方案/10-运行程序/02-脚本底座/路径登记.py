#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径登记：按逻辑名从 00-路径登记表.json 取路径。

脚本不写路径字面；改路径或改名只改登记表一处，逻辑名不随目录与文件名变。
表在参数目录根，path 一律仓库根相对。TABLE_FILE 是全脚本唯一的参数目录字面，
批三改外层名时随本文件一并改。
"""

from __future__ import annotations

import json
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[2]
ROOT = TOOL_DIR.parents[1]
TABLE_FILE = TOOL_DIR / "20-判据资料" / "01-参数与登记" / "00-路径登记表.json"
_TABLE: dict | None = None


def load_table() -> dict:
    """读整张路径登记表；读不到或缺 paths 即报错，不静默回退。"""
    global _TABLE
    if _TABLE is None:
        try:
            data = json.loads(TABLE_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            raise FileNotFoundError(f"路径登记表读不了：{TABLE_FILE}（{exc}）") from exc
        paths = data.get("paths") if isinstance(data, dict) else None
        if not isinstance(paths, dict):
            raise ValueError(f"路径登记表缺 paths：{TABLE_FILE}")
        _TABLE = paths
    return _TABLE


def entry(name: str) -> dict:
    table = load_table()
    if name not in table:
        raise KeyError(f"路径登记表无此逻辑名：{name}")
    item = table[name]
    if not isinstance(item, dict) or not str(item.get("path") or "").strip():
        raise ValueError(f"路径登记表条目不完整：{name}")
    return item


def rel_path(name: str) -> str:
    """仓库根相对路径，正斜杠。"""
    return str(entry(name)["path"]).replace("\\", "/")


def path_of(name: str) -> Path:
    """逻辑名对应的绝对路径。"""
    return ROOT / rel_path(name)


def tool_rel(name: str) -> str:
    """05-实现方案 相对路径，正斜杠；目录在工具外时退回仓库根相对。"""
    try:
        return path_of(name).relative_to(TOOL_DIR).as_posix()
    except ValueError:
        return rel_path(name)
