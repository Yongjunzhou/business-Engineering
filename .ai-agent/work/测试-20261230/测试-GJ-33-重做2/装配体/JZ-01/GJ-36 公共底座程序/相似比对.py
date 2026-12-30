#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""相似比对：优先 rapidfuzz，缺库降级 difflib，只算相似度不分档。

引句平移、重复句、回执雷同与空转理由聚类共用本模块；阈值与判留归各调用处。
"""
from __future__ import annotations

import difflib
from functools import lru_cache

from 依赖守卫 import 依赖缺失


@lru_cache(maxsize=1)
def _fuzz():
    try:
        from rapidfuzz import fuzz
        return fuzz
    except Exception:
        return None


def backend() -> str:
    return "rapidfuzz" if _fuzz() is not None else "difflib"


def ratio(a: str, b: str) -> float:
    """两串整体相似度，0 到 1。"""
    a, b = str(a or ""), str(b or "")
    if a == b:
        return 1.0
    f = _fuzz()
    if f is not None:
        return float(f.ratio(a, b)) / 100.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def partial_ratio(a: str, b: str) -> float:
    """一段是否像另一段中的子串，0 到 1。"""
    a, b = str(a or ""), str(b or "")
    if not a or not b:
        return 0.0
    f = _fuzz()
    if f is not None:
        return float(f.partial_ratio(a, b)) / 100.0
    if len(a) > len(b):
        a, b = b, a
    best = 0.0
    n = len(a)
    for i in range(0, len(b) - n + 1):
        r = difflib.SequenceMatcher(None, a, b[i:i + n]).ratio()
        if r > best:
            best = r
    return best
