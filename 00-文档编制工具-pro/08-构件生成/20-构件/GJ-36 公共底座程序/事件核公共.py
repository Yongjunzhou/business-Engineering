#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事件核公共件：规范化序列化、事件哈希、时间与路径归一、指纹 v0 与 v1 与落盘公共函数。

批一接点，归 GJ-36 公共底座程序；被 GJ-37 事件日志、GJ-38 状态投影、GJ-39 命令入口与 GJ-42 旧状态导入器调用。
规则以 05 号 §4.1、§4.3、§4.4 为准：编码 UTF-8 无 BOM、LF、键按 Unicode 码点升序、紧凑无空白、
只允许六种类型、禁浮点、只转义引号反斜杠与控制字符（控制字符 \\u00XX 小写）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path

SCHEMA_VERSION = 1
SER_VER = 1
ENGINE_VERSION = "批一-1.0"
MAX_INT = 2 ** 53 - 1
GENESIS = hashlib.sha256(b"genesis").hexdigest()


class 序列化错误(ValueError):
    """规范化序列化不接受的值或类型。"""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_hex(text.encode("utf-8"))


def genesis_hash() -> str:
    return GENESIS


def _canon_str(s: str) -> str:
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif o < 0x20:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _canon(obj) -> str:
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, int):
        if abs(obj) > MAX_INT:
            raise 序列化错误("整数超出正负 2 的 53 次方减 1")
        return str(obj)
    if isinstance(obj, float):
        raise 序列化错误("禁止浮点数")
    if isinstance(obj, str):
        return _canon_str(obj)
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_canon(x) for x in obj) + "]"
    if isinstance(obj, dict):
        keys = list(obj.keys())
        for k in keys:
            if not isinstance(k, str):
                raise 序列化错误("对象键必须是字符串")
        keys.sort()
        return "{" + ",".join(_canon_str(k) + ":" + _canon(obj[k]) for k in keys) + "}"
    raise 序列化错误("不允许的类型：%s" % type(obj).__name__)


def canonical_text(obj) -> str:
    return _canon(obj)


def canonical_bytes(obj) -> bytes:
    return _canon(obj).encode("utf-8")


def event_hash(event: dict) -> str:
    """事件哈希：覆盖去掉 hash 字段后按该事件 ser_ver 规范化序列化的字节。"""
    body = {k: v for k, v in event.items() if k != "hash"}
    ver = body.get("ser_ver")
    if ver != SER_VER:
        raise 序列化错误("未知 ser_ver：%r" % (ver,))
    return sha256_hex(canonical_bytes(body))


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def posix_rel(path: str | Path, base: str | Path | None = None) -> str:
    p = Path(path)
    if base is not None:
        try:
            p = p.resolve().relative_to(Path(base).resolve())
        except Exception:
            pass
    return nfc(p.as_posix())


_TZ_RE = re.compile(r"^[+-]\d{2}:?\d{2}$")
_LEGACY_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::(\d{2}))?$")


def norm_tz(tz: str) -> str:
    t = str(tz or "+08:00").strip()
    if not _TZ_RE.match(t):
        raise ValueError("时区写法不合规范：%r" % (tz,))
    if len(t) == 5:
        t = t[:3] + ":" + t[3:]
    return t


def legacy_time_to_iso(s: str, tz: str = "+08:00") -> str:
    """旧时刻 `YYYY-MM-DD HH:MM(:SS)` 按来源时区换算为 `YYYY-MM-DDTHH:MM:SS±HH:MM`。"""
    m = _LEGACY_TIME.match(str(s).strip())
    if not m:
        raise ValueError("旧时刻写法不合规范：%r" % (s,))
    date, hm, sec = m.group(1), m.group(2), m.group(3) or "00"
    return "%sT%s:%s%s" % (date, hm, sec, norm_tz(tz))


_OLD_TIME_FIND = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?")


def find_legacy_times(text: str) -> list[str]:
    out = []
    seen = set()
    for m in _OLD_TIME_FIND.finditer(text or ""):
        t = m.group(0)
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def fp_v0_file(path: str | Path) -> str:
    """旧指纹 fp_ver=0：现行 GJ-36 sha8，整文件字节 CRLF 转 LF 后取 SHA-256 前 8 位。"""
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:8]


def _is_text_bytes(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def fp_v1_bytes(data: bytes) -> str:
    """文件证据指纹 fp_ver=1：文本按 UTF-8、LF、NFC 归一后全文取 64 位小写；二进制按原始字节取。"""
    if _is_text_bytes(data):
        text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        text = unicodedata.normalize("NFC", text)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
    return hashlib.sha256(data).hexdigest()


def file_fp_v1(path: str | Path) -> str:
    return fp_v1_bytes(Path(path).read_bytes())


def atomic_write_bytes(path: str | Path, data: bytes) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp-%d" % os.getpid())
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, p)
    _fsync_dir(p.parent)


def atomic_write_text(path: str | Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_json(path: str | Path, obj) -> None:
    atomic_write_bytes(path, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))


def fsync_file(path: str | Path) -> None:
    try:
        with open(path, "rb") as fh:
            os.fsync(fh.fileno())
    except OSError:
        pass


def _fsync_dir(path: Path) -> None:
    if os.name == "nt":
        return
    try:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def load_json(path: str | Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default
