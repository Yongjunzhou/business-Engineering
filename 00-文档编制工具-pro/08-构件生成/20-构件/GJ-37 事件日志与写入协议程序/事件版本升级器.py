#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事件版本升级器占位（GJ-37）：序列化版本注册表与按事件自身 ser_ver 复算的入口。

批二只登记 ser_ver=1 恒等升级器；未知 ser_ver 停下报错并给原因码「未知 ser_ver」。
新序列化版本出现时在此登记升级函数，不改历史事件的原始序列化值。
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import SER_VER, canonical_bytes, event_hash, sha256_hex  # noqa: E402


def _identity_hash(event: dict) -> str:
    return event_hash(event)


SERIALIZATION_VERSIONS = {
    SER_VER: {
        "名称": "ser_ver=1",
        "说明": "批一与批二现行序列化规则版本，恒等升级器",
        "hash": _identity_hash,
    },
}


def supported_versions() -> list[int]:
    return sorted(SERIALIZATION_VERSIONS)


def event_hash_by_version(event: dict) -> str:
    """按事件自身 ser_ver 复算哈希；未登记版本抛 KeyError 由调用方转停下报错。"""
    ver = event.get("ser_ver")
    entry = SERIALIZATION_VERSIONS.get(ver)
    if entry is None:
        raise KeyError(ver)
    return entry["hash"](event)


def upgrade_event(event: dict, target_ver: int = SER_VER) -> dict:
    """占位升级入口：同版本返回原事件副本；跨版本未登记时抛 KeyError。"""
    ver = event.get("ser_ver")
    if ver == target_ver and ver in SERIALIZATION_VERSIONS:
        return dict(event)
    raise KeyError((ver, target_ver))


def canonical_line_ok(raw: bytes, event: dict) -> bool:
    return canonical_bytes(event) == raw


__all__ = ["SERIALIZATION_VERSIONS", "supported_versions", "event_hash_by_version",
           "upgrade_event", "canonical_line_ok", "sha256_hex"]
