#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""链头检查点与外部锚点（GJ-41）：锚点记录七项、检查点写入、外部锚点、待写锚点推导与三子码比对。

规则以 05 号 §6 为准：锚点存受保护写入区 检查点/ 与代理不可写的外部位置两处；锚点记录必备七项；
校验链只读报告锚点缺失、本地头落后于锚点与链头锚点不符三子码，不写事件、不开立门禁项、不自动改写。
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
from 事件核公共 import atomic_write_json, canonical_bytes, load_json, sha256_hex  # noqa: E402
import 受保护区 as Q  # noqa: E402

ANCHOR_FIELDS = ("任务根编号", "锚点序号", "事件哈希", "规则表版本", "引擎版本", "检查点时刻", "写入方与签名")
SUBCODES = ("锚点缺失", "本地头落后于锚点", "链头锚点不符")


def anchor_filename(seq: int, task_root_id: str) -> str:
    return "锚点-%d-%s.json" % (int(seq), task_root_id)


def _sign(task_root_id: str, seq: int, event_hash: str, rule_version: str, engine_version: str,
          now: str, writer: str) -> str:
    body = {"任务根编号": task_root_id, "锚点序号": int(seq), "事件哈希": event_hash,
            "规则表版本": str(rule_version), "引擎版本": str(engine_version),
            "检查点时刻": str(now), "写入方": str(writer)}
    return sha256_hex(canonical_bytes(body))[:16]


def build_record(task_root_id: str, seq: int, event_hash: str, rule_version: str, engine_version: str,
                 now: str, writer: str) -> dict:
    rec = {
        "任务根编号": str(task_root_id), "锚点序号": int(seq), "事件哈希": str(event_hash),
        "规则表版本": str(rule_version), "引擎版本": str(engine_version), "检查点时刻": str(now),
        "写入方与签名": {"写入方": str(writer),
                    "签名": _sign(task_root_id, seq, event_hash, rule_version, engine_version, now, writer)},
    }
    return rec


def verify_record_shape(rec) -> bool:
    if not isinstance(rec, dict):
        return False
    for k in ANCHOR_FIELDS:
        if k not in rec:
            return False
    ws = rec.get("写入方与签名")
    if not isinstance(ws, dict) or not ws.get("写入方") or not ws.get("签名"):
        return False
    return True


def checkpoint_dir(root: str | Path) -> Path:
    return Path(root) / Q.WRITE_REGION / Q.CHECKPOINT_SUB


def external_dir(root: str | Path) -> Path:
    ext = Q.external_anchor_dir(root)
    return ext if ext is not None else Path(Q.default_external_dir(root))


def write_anchor(root: str | Path, task_root_id: str, seq: int, event_hash: str, rule_version: str,
                 engine_version: str, writer: str, now: str, external: str | Path | None = None) -> dict:
    """同次写入受保护写入区检查点与外部锚点两处；任一处失败抛异常由调用方告警。"""
    root = Path(root)
    rec = build_record(task_root_id, seq, event_hash, rule_version, engine_version, now, writer)
    name = anchor_filename(seq, task_root_id)
    ck_dir = checkpoint_dir(root)
    ck_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(ck_dir / name, rec)
    ext = Path(external) if external else external_dir(root)
    ext.mkdir(parents=True, exist_ok=True)
    atomic_write_json(ext / name, rec)
    return rec


def _read_anchor_dir(d: Path) -> tuple[list[dict], list[str]]:
    out: list[dict] = []
    bad: list[str] = []
    if not d.is_dir():
        return out, bad
    for f in sorted(d.glob("锚点-*.json")):
        rec = load_json(f)
        if verify_record_shape(rec):
            rec = dict(rec)
            rec["_文件"] = f.as_posix()
            out.append(rec)
        else:
            bad.append(f.name)
    return out, bad


def read_anchors(root: str | Path) -> dict:
    root = Path(root)
    internal, bad_i = _read_anchor_dir(checkpoint_dir(root))
    ext = external_dir(root)
    ext_reachable = ext.is_dir()
    external, bad_e = _read_anchor_dir(ext) if ext_reachable else ([], [])
    return {"内部锚点": internal, "外部锚点": external, "外部位置": str(ext),
            "外部可达": ext_reachable, "损坏锚点": bad_i + bad_e}


def latest_anchor(root: str | Path) -> dict | None:
    info = read_anchors(root)
    all_a = info["内部锚点"] + info["外部锚点"]
    if not all_a:
        return None
    return sorted(all_a, key=lambda r: int(r.get("锚点序号", 0) or 0))[-1]


def anchor_interval() -> int:
    data = load_json(_HERE / "参数缺省.json", {}) or {}
    v = (data.get("param.anchor_interval") or {}).get("缺省值")
    return int(v) if isinstance(v, int) and v > 0 else 50


def derive_pending(root: str | Path, head_seq: int) -> dict:
    """待写锚点由投影按最新锚点序号与头序号之差推导，不另存文件。"""
    latest = latest_anchor(root)
    latest_seq = int(latest.get("锚点序号", 0) or 0) if latest else 0
    diff = max(0, int(head_seq) - latest_seq)
    n = anchor_interval()
    return {"最新锚点序号": latest_seq, "头序号": int(head_seq),
            "待写锚点": int(head_seq) > latest_seq, "差值": diff,
            "初始锚点待写": latest is None, "锚点间隔": n, "间隔已达": diff >= n}


def check_anchors(root: str | Path, events: list[dict], head_seq: int, head_hash: str = "") -> dict:
    """校验链锚点比对：只读报告三子码，不写事件、不开立门禁项。"""
    info = read_anchors(root)
    internal = info["内部锚点"]
    external = info["外部锚点"]
    sub: list[str] = []
    diag: list[str] = []

    def add(code: str, msg: str):
        if code not in sub:
            sub.append(code)
        diag.append(msg)

    if not internal:
        add("锚点缺失", "受保护写入区无锚点记录")
    if not info["外部可达"]:
        add("锚点缺失", "外部锚点位置不可达：%s" % info["外部位置"])
    elif not external and internal:
        add("锚点缺失", "外部锚点目录无锚点文件：%s" % info["外部位置"])
    if info.get("损坏锚点"):
        add("锚点缺失", "锚点文件损坏：%s" % "、".join(info["损坏锚点"]))
    ev_hash = {}
    for ev in events:
        ev_hash[int(ev.get("seq", 0) or 0)] = str(ev.get("hash", ""))
    # 内部与外部同序号锚点哈希互核
    int_by_seq = {int(r.get("锚点序号", 0) or 0): r for r in internal}
    ext_by_seq = {int(r.get("锚点序号", 0) or 0): r for r in external}
    for seq in sorted(set(int_by_seq) | set(ext_by_seq)):
        ri = int_by_seq.get(seq)
        re = ext_by_seq.get(seq)
        if ri is not None and re is not None and str(ri.get("事件哈希")) != str(re.get("事件哈希")):
            add("链头锚点不符", "序号 %d 锚点内外哈希不一致" % seq)
    anchors = list(internal) + [r for r in external if int(r.get("锚点序号", 0) or 0) not in int_by_seq]
    max_seq = 0
    for rec in anchors:
        seq = int(rec.get("锚点序号", 0) or 0)
        max_seq = max(max_seq, seq)
        if seq > int(head_seq):
            continue
        if seq not in ev_hash or ev_hash[seq] != str(rec.get("事件哈希", "")):
            add("链头锚点不符", "序号 %d 本地事件哈希与锚点哈希不符" % seq)
    if max_seq > int(head_seq):
        add("本地头落后于锚点", "本地头序号 %d 小于最新锚点序号 %d" % (int(head_seq), max_seq))
    ordered = [c for c in SUBCODES if c in sub]
    return {
        "结论": "通过" if not ordered else "发现异常",
        "子码": ordered,
        "诊断": diag,
        "锚点数": len(anchors),
        "内部锚点数": len(internal),
        "外部锚点数": len(external),
        "外部位置": info["外部位置"],
        "外部可达": info["外部可达"],
        "最新锚点序号": max_seq,
        "头序号": int(head_seq),
    }
