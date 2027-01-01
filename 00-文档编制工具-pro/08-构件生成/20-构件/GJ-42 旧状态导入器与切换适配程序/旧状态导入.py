#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""旧状态导入器与切换适配程序（GJ-42）批一导入部分：读旧任务根状态文件与台账，产出基线导入事件。

规则以 05 号 §9 为准：来源明细逐项记来源文件路径、sha256、旧指纹值、旧指纹 fp_ver=0、来源时区、
导入时快照路径与 sha256 与旧时刻栏；记「导入、不可验证」；旧台账 16 位链哈希不作指纹登记，原件留证；
导入部分失败按源文件指纹幂等重试。切换适配（按任务根切换、退回旧核）留批五。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import (  # noqa: E402
    atomic_write_bytes, canonical_bytes, fp_v0_file, find_legacy_times, legacy_time_to_iso,
    posix_rel, sha256_hex, sha256_text,
)
from 事件日志 import read_valid, task_root_id_of, verify_chain, 停下报错  # noqa: E402

SNAP_DIR_REL = "受保护区/代理证据区/导入快照"
LEDGER_COPY_DIR_REL = "受保护区/代理证据区/导入旧台账复制"
STATE_FILES = ("批次状态.json", "工作项状态.json", "步骤进度.json", "入口文件.md", "开工记录.json",
               "指南执行.json")
LEDGER_FILES = ("审查台账.jsonl", "子代理台账.jsonl", "五查运行台账.jsonl", "取证事件.jsonl", "快照索引.jsonl",
                "文档登记.jsonl", "提交历史.jsonl", "发布回执.jsonl", "确认事件.jsonl", "停点台账.jsonl",
                "红牌台账.jsonl", "提示词事件.jsonl", "依赖登记.jsonl", "开关台账.jsonl")
OTHER_DIRS = ("90-停点清单", "读据快照")


def collect_sources(root: str | Path) -> list[str]:
    root = Path(root)
    out: list[str] = []
    for name in STATE_FILES + LEDGER_FILES:
        p = root / name
        if p.is_file():
            out.append(name)
    for d in OTHER_DIRS:
        dp = root / d
        if dp.is_dir():
            for f in sorted(dp.rglob("*")):
                if f.is_file():
                    out.append(posix_rel(f, root))
    return sorted(set(out))


def import_source_fingerprint(root: str | Path) -> str:
    """源文件指纹：按路径排序拼接 路径 + 空字节 + sha256，取 sha256，作导入幂等键。"""
    root = Path(root)
    parts = []
    for rel in collect_sources(root):
        p = root / rel
        parts.append(rel + "\0" + sha256_hex(p.read_bytes()))
    return sha256_text("\n".join(parts)) if parts else ""


def _read_text_safe(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def import_root(root: str | Path, *, tz: str = "+08:00", task_root_id: str = "", actor: dict | None = None,
                command_id: str = "", idem_key: str = "", now: str = "", payload_extra: dict | None = None) -> dict:
    root = Path(root)
    # 已有损坏事件日志的任务根不适用导入命令
    try:
        events, _tail = read_valid(root)
    except 停下报错 as exc:
        raise 停下报错("导入源不可读", "事件日志损坏：%s" % (exc.说明 or exc.原因码))
    for ev in events:
        if ev.get("type") in ("基线导入", "开工"):
            raise 停下报错("导入源不可读", "已有基线导入或开工事件")
    vc = verify_chain(root, anchor_check=False)
    if vc.get("哈希链") == "不通过":
        raise 停下报错("导入源不可读", "事件日志链路复核不通过")
    sources = collect_sources(root)
    if not sources:
        raise 停下报错("导入源不可读", "任务根无状态文件与台账")
    details = []
    snap_pairs = []
    for rel in sources:
        src = root / rel
        data = src.read_bytes()
        sha = sha256_hex(data)
        snap_rel = "%s/%s" % (SNAP_DIR_REL, rel)
        dest = root / snap_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(dest, data)
        if rel.endswith(".jsonl") and "/" not in rel:
            copy_rel = "%s/%s" % (LEDGER_COPY_DIR_REL, rel)
            cdest = root / copy_rel
            cdest.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(cdest, data)
        text = _read_text_safe(src)
        old_times = []
        seen = set()
        for t in find_legacy_times(text):
            try:
                iso = legacy_time_to_iso(t, tz)
            except ValueError:
                iso = t
            if iso not in seen:
                seen.add(iso)
                old_times.append(iso)
        details.append({
            "来源文件路径": rel,
            "sha256": sha,
            "旧指纹值": fp_v0_file(src),
            "旧指纹 fp_ver": 0,
            "来源时区": tz,
            "导入时快照路径": snap_rel,
            "导入时快照 sha256": sha,
            "旧时刻栏": sorted(old_times),
        })
        snap_pairs.append([rel, sha])
    digest = sha256_hex(canonical_bytes(sorted(snap_pairs)))
    trid = task_root_id or task_root_id_of(events) or ("TR-" + sha256_text(str(root.resolve()))[:8])
    payload = {
        "任务根编号": trid,
        "来源明细": details,
        "适配注记": "导入、不可验证",
        "导入时快照摘要": digest,
        "来源时区": tz,
    }
    if payload_extra:
        payload.update(payload_extra)
    return {"payload": payload, "来源文件数": len(details), "导入时快照摘要": digest}
