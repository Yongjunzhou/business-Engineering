#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""条目指纹与比对公共件（GJ-36）：条目正文指纹 fp_ver=1、条目解析、变更清单比对与指纹复算。

口径以 05 号 §4.4 与 01 号 §3.2、§3.3 为准：
- 条目正文指纹 fp_ver=1：UTF-8 无 BOM、LF 换行、每行去行尾空白、NFC 归一化、多行用单个 LF 拼接、
  无尾随换行，取 SHA-256 十六进制小写前 8 位。
- 旧指纹 fp_ver=0 取现行 sha8 写法，模板文件字节 CRLF 转 LF 后取前 8 位，仅用于旧值引用与基线导入来源明细。
- 变更清单按条目编号对齐旧版与现行版，分新增、改动与删除三类；编号一经发布不复用，删除成空号不重排。

文件证据指纹 fp_ver=1 复用同目录事件核公共 `file_fp_v1`，本模块不重复实现。
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from 事件核公共 import canonical_bytes, sha256_hex

FP_VER = 1
ITEM_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+$")

__all__ = [
    "FP_VER", "ITEM_ID_RE", "规范化条目正文", "fp_v1_item", "fp_v0_text", "条目编号合法",
    "items_from_text", "items_from_file", "entry_fingerprints", "collection_digest",
    "diff_items", "change_list_fp", "verify_items",
]


def 规范化条目正文(text: str) -> str:
    """条目正文规范化：去 BOM、NFC、LF、每行去行尾空白、单 LF 拼接、无尾随换行。"""
    s = str(text or "").lstrip("\ufeff")
    s = unicodedata.normalize("NFC", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip(" \t") for ln in s.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def fp_v1_item(text: str) -> str:
    """条目正文指纹 fp_ver=1：规范化正文取 UTF-8 字节的 SHA-256 十六进制小写前 8 位。"""
    return sha256_hex(规范化条目正文(text).encode("utf-8"))[:8]


def fp_v0_text(text: str) -> str:
    """旧指纹 fp_ver=0：现行 sha8 写法，CRLF 转 LF 后取 SHA-256 前 8 位，仅作旧值引用。"""
    return sha256_hex(str(text or "").replace("\r\n", "\n").encode("utf-8"))[:8]


def 条目编号合法(cell: str) -> bool:
    return bool(ITEM_ID_RE.match(str(cell or "").strip()))


def items_from_text(text: str) -> dict:
    """从 Markdown 表格抽条目：首列为条目编号的行，其余列拼为条目正文。"""
    out: dict[str, str] = {}
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2 or not 条目编号合法(cells[0]):
            continue
        out[cells[0]] = " | ".join(cells[1:]).strip()
    return out


def items_from_file(path: str | Path) -> dict:
    p = Path(path)
    return items_from_text(p.read_text(encoding="utf-8-sig", errors="replace"))


def entry_fingerprints(items: dict) -> dict:
    """逐条算 fp_ver=1 指纹，键按条目编号排序。"""
    return {"fp_ver": FP_VER,
            "条目": {str(k): fp_v1_item(v) for k, v in sorted(items.items())}}


def collection_digest(items: dict) -> str:
    """条目集合摘要：条目编号到指纹的规范序列化取 SHA-256 全 64 位小写。"""
    return sha256_hex(canonical_bytes(entry_fingerprints(items)))


def diff_items(old_items: dict, new_items: dict) -> dict:
    """按条目编号对齐旧版与现行版，分新增、改动、删除三类，每条记旧指纹与新指纹。"""
    old_fp = {str(k): fp_v1_item(v) for k, v in old_items.items()}
    new_fp = {str(k): fp_v1_item(v) for k, v in new_items.items()}
    新增 = [{"条目编号": k, "新指纹": new_fp[k]} for k in sorted(set(new_fp) - set(old_fp))]
    删除 = [{"条目编号": k, "旧指纹": old_fp[k]} for k in sorted(set(old_fp) - set(new_fp))]
    改动 = [{"条目编号": k, "旧指纹": old_fp[k], "新指纹": new_fp[k]}
          for k in sorted(set(old_fp) & set(new_fp)) if old_fp[k] != new_fp[k]]
    total = len(set(old_fp) | set(new_fp)) or len(new_fp)
    changed = len(新增) + len(改动) + len(删除)
    return {"新增": 新增, "改动": 改动, "删除": 删除, "变更条数": changed, "全量条数": total,
            "变更占比": round(changed / total, 6) if total else 0.0,
            "旧版条数": len(old_fp), "现行版条数": len(new_fp), "指纹规则版本": FP_VER}


def change_list_fp(change_list: dict) -> str:
    """变更清单指纹：变更清单去掉指纹栏与比率栏后按规范序列化取 SHA-256 全 64 位小写。"""
    body = {k: v for k, v in change_list.items() if k not in ("变更清单指纹", "变更占比")}
    return sha256_hex(canonical_bytes(body))


def verify_items(items: dict, recorded: dict) -> list:
    """指纹复算核对：逐条比对现行指纹与登记指纹，返回不一致清单。"""
    bad = []
    for k in sorted(set(items) | set(map(str, recorded))):
        cur = fp_v1_item(items[k]) if k in items else ""
        rec = str(recorded.get(k, "") or "")
        if cur != rec:
            bad.append({"条目编号": k, "登记指纹": rec, "现行指纹": cur})
    return bad
