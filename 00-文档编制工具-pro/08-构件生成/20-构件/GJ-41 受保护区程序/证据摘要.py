#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据摘要与原件引用（GJ-41）：证据原件写入受保护区、sha256 计算、按事件引用重算与对账。

规则以 05 号 §4.4、§7 与 §9 为准：文件证据指纹 fp_ver=1，文本按 UTF-8 无 BOM、LF、NFC 归一后全文
取 SHA-256 全 64 位小写，二进制按原始字节取；事件只记路径、摘要与 fp_ver；证据区不存第二份事件。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import atomic_write_bytes, fp_v1_bytes, load_json, nfc, sha256_hex  # noqa: E402
import 受保护区 as Q  # noqa: E402

KIND_SUBDIR = {
    "审查回执": (Q.REGION_EVIDENCE, "审查回执"),
    "读据快照": (Q.REGION_EVIDENCE, "读据快照"),
    "检查证据": (Q.REGION_EVIDENCE, "检查证据"),
    "版本快照": (Q.REGION_EVIDENCE, "版本快照"),
    "修复尾行": (Q.REGION_EVIDENCE, "修复尾行"),
    "导入快照": (Q.REGION_EVIDENCE, "导入快照"),
    "导入旧台账复制": (Q.REGION_EVIDENCE, "导入旧台账复制"),
    "发布回执": (Q.REGION_WRITE, "发布回执"),
    "发布快照": (Q.REGION_WRITE, "发布快照"),
}
EVIDENCE_FP_VER = 1


def digest_of_bytes(data: bytes) -> str:
    return fp_v1_bytes(data)


def digest_of_file(path: str | Path) -> str:
    return fp_v1_bytes(Path(path).read_bytes())


def digest_match(data: bytes, registered: str) -> bool:
    """现行摘要与登记摘要相符判定：按 fp_ver=1 复算，兼认批一批二原始字节 sha256 登记。"""
    reg = str(registered or "")
    if not reg:
        return False
    return reg == digest_of_bytes(data) or reg == sha256_hex(data)


def evidence_rel(kind: str, filename: str) -> str:
    region, sub = KIND_SUBDIR[kind]
    base = Q.WRITE_REGION if region == Q.REGION_WRITE else Q.EVIDENCE_REGION
    return "%s/%s/%s" % (base, sub, nfc(str(filename)).replace("\\", "/").lstrip("/"))


def write_evidence(root: str | Path, kind: str, filename: str, *, data: bytes | None = None,
                   source: str | Path | None = None) -> dict:
    """把证据原件写入对应受保护区子目录并返回路径、sha256 与 fp_ver。"""
    root = Path(root)
    if kind not in KIND_SUBDIR:
        raise ValueError("未知证据类型：%s" % kind)
    if data is None:
        if source is None:
            raise ValueError("缺证据内容")
        data = Path(source).read_bytes()
    rel = evidence_rel(kind, filename)
    dest = root / rel
    atomic_write_bytes(dest, data)
    fp = digest_of_bytes(data)
    return {"路径": rel, "sha256": fp, "fp_ver": EVIDENCE_FP_VER, "字节数": len(data)}


def _under_evidence(path: str) -> bool:
    return nfc(str(path or "")).replace("\\", "/").startswith(Q.EVIDENCE_REGION + "/")


def _under_write(path: str) -> bool:
    return nfc(str(path or "")).replace("\\", "/").startswith(Q.WRITE_REGION + "/")


def evidence_refs_from_events(events: list[dict]) -> tuple[list[dict], list[dict]]:
    """从事件抽证据引用：返回 (区内引用, 区外单路项)。每项含 证据类型、区域、路径、登记摘要、事件编号。"""
    refs: list[dict] = []
    outside: list[dict] = []

    def add(kind: str, region: str, path: str, sha: str, evt_id: str):
        path = nfc(str(path or "")).replace("\\", "/")
        if not path:
            return
        item = {"证据类型": kind, "区域": region, "路径": path, "登记摘要": str(sha or ""),
                "事件编号": evt_id}
        if _under_evidence(path) or _under_write(path):
            refs.append(item)
        else:
            item["说明"] = "证据路径未入受保护区，列单路项不判差异"
            outside.append(item)

    for ev in events:
        et = ev.get("type")
        pl = ev.get("payload") or {}
        eid = str(ev.get("evt_id", ""))
        if et == "审查回执":
            pr = pl.get("回执路径与sha256")
            if isinstance(pr, (list, tuple)) and len(pr) >= 2:
                add("审查回执", Q.REGION_EVIDENCE, pr[0], pr[1], eid)
            elif isinstance(pr, dict):
                add("审查回执", Q.REGION_EVIDENCE, pr.get("路径", ""), pr.get("sha256", ""), eid)
        elif et == "版本快照":
            add("版本快照", Q.REGION_EVIDENCE, pl.get("快照路径", ""), pl.get("sha256", ""), eid)
        elif et == "修复":
            add("修复尾行", Q.REGION_EVIDENCE, pl.get("留存位置", ""), pl.get("被截断尾行摘要", ""), eid)
        elif et == "基线导入":
            for item in pl.get("来源明细") or []:
                if not isinstance(item, dict):
                    continue
                p = str(item.get("导入时快照路径", "") or "")
                sha = str(item.get("导入时快照 sha256") or item.get("导入时快照sha256") or "")
                add("导入快照", Q.REGION_EVIDENCE, p, sha, eid)
                rel = str(item.get("来源文件路径", "") or "")
                if rel.endswith(".jsonl") and "/" not in rel:
                    add("导入旧台账复制", Q.REGION_EVIDENCE,
                        "%s/导入旧台账复制/%s" % (Q.EVIDENCE_REGION, rel), sha, eid)
        elif et == "读据事件":
            p = str(pl.get("证据路径", "") or "")
            if p:
                add("读据快照", Q.REGION_EVIDENCE, p, str(pl.get("证据sha256", "") or ""), eid)
        elif et == "五查登记":
            p = str(pl.get("证据路径", "") or "")
            if p:
                add("检查证据", Q.REGION_EVIDENCE, p, str(pl.get("证据sha256", "") or ""), eid)
    return refs, outside


def recompute_evidence(root: str | Path, events: list[dict]) -> dict:
    """重算代理证据区：逐项核现行 sha256 与事件所记摘要一致。"""
    root = Path(root)
    refs, outside = evidence_refs_from_events(events)
    diffs: list[dict] = []
    checked = 0
    for ref in refs:
        if ref["区域"] != Q.REGION_EVIDENCE:
            continue
        checked += 1
        p = root / ref["路径"]
        if not p.is_file():
            diffs.append({"区域": "代理证据区", "证据类型": ref["证据类型"], "对象路径": ref["路径"],
                          "登记摘要": ref["登记摘要"], "现行摘要": "", "定位": ref["事件编号"],
                          "差异型": "证据缺失"})
            continue
        data = p.read_bytes()
        if not digest_match(data, ref["登记摘要"]):
            diffs.append({"区域": "代理证据区", "证据类型": ref["证据类型"], "对象路径": ref["路径"],
                          "登记摘要": ref["登记摘要"], "现行摘要": digest_of_bytes(data),
                          "定位": ref["事件编号"], "差异型": "摘要不符"})
    # 证据区文件集合中未被任何事件引用者列单路项，不判差异
    referenced = {r["路径"] for r in refs}
    region = root / Q.EVIDENCE_REGION
    orphans = []
    if region.is_dir():
        for f in sorted(region.rglob("*")):
            if f.is_file():
                rel = f.relative_to(root).as_posix()
                if rel not in referenced:
                    orphans.append(rel)
    # 受保护区不得存第二份事件
    copies = []
    for f in sorted((root / Q.PROTECTED_ROOT).rglob("*")) if (root / Q.PROTECTED_ROOT).is_dir() else []:
        if f.is_file() and f.name in ("事件日志.jsonl", Q.PROTECTED_ROOT):
            copies.append(f.relative_to(root).as_posix())
    return {"核对项数": checked, "差异清单": diffs, "未入区单路项": outside, "未引用证据单路项": orphans,
            "事件副本数": len(copies), "事件副本": copies}


def recompute_write_region(root: str | Path, events: list[dict]) -> dict:
    """重算受保护写入区：确认人映射、签发记录、发布回执与发布快照。检查点交校验链报告。"""
    root = Path(root)
    diffs: list[dict] = []
    checked = 0
    # 确认人映射
    confirmer_ev = {}
    for ev in events:
        pl = ev.get("payload") or {}
        if ev.get("type") == "开工":
            cid = str(pl.get("确认人编号", "") or "")
            if cid:
                confirmer_ev[cid] = str(pl.get("确认人凭据摘要", "") or "")
        elif ev.get("type") == "确认人变更":
            nid = str(pl.get("新确认人编号", "") or "")
            cred = pl.get("新确认人凭据种类与摘要")
            if nid:
                confirmer_ev[nid] = str(cred.get("凭据摘要", "") if isinstance(cred, dict) else (cred or ""))
    for cid, cred in confirmer_ev.items():
        checked += 1
        rel = "%s/%s/%s.json" % (Q.WRITE_REGION, Q.CONFIRMER_SUB, cid)
        p = root / rel
        rec = load_json(p) if p.is_file() else None
        if not isinstance(rec, dict):
            diffs.append({"区域": "受保护写入区", "证据类型": "确认人映射", "对象路径": rel,
                          "登记摘要": cred, "现行摘要": "", "定位": cid, "差异型": "证据缺失"})
        elif str(rec.get("凭据摘要", "")) != cred:
            diffs.append({"区域": "受保护写入区", "证据类型": "确认人映射", "对象路径": rel,
                          "登记摘要": cred, "现行摘要": str(rec.get("凭据摘要", "")),
                          "定位": cid, "差异型": "摘要不符"})
    # 签发记录与确认卡签发事件
    for ev in events:
        if ev.get("type") != "确认卡签发":
            continue
        pl = ev.get("payload") or {}
        cid = str(pl.get("命令编号", "") or "")
        if not cid:
            continue
        checked += 1
        rel = "%s/%s/%s.json" % (Q.WRITE_REGION, Q.ISSUE_RECORD_SUB, cid)
        p = root / rel
        rec = load_json(p) if p.is_file() else None
        if not isinstance(rec, dict):
            diffs.append({"区域": "受保护写入区", "证据类型": "签发记录", "对象路径": rel,
                          "登记摘要": str(pl.get("nonce 摘要", "")), "现行摘要": "",
                          "定位": str(ev.get("evt_id", "")), "差异型": "证据缺失"})
            continue
        if str(rec.get("nonce 摘要", "")) != str(pl.get("nonce 摘要", "")) or \
                str(rec.get("确认人编号", "")) != str(pl.get("确认人编号", "")) or \
                int(rec.get("期望序号", 0) or 0) != int(pl.get("期望序号", 0) or 0):
            diffs.append({"区域": "受保护写入区", "证据类型": "签发记录", "对象路径": rel,
                          "登记摘要": str(pl.get("nonce 摘要", "")),
                          "现行摘要": str(rec.get("nonce 摘要", "")),
                          "定位": str(ev.get("evt_id", "")), "差异型": "摘要不符"})
    # 发布回执与发布快照
    for ev in events:
        if ev.get("type") != "发布":
            continue
        pl = ev.get("payload") or {}
        ver = str(pl.get("版本号", "") or "")
        fp_obj = pl.get("文件路径与指纹") or {}
        reg_fp = str(fp_obj.get("指纹", "") if isinstance(fp_obj, dict) else "")
        src_path = str(fp_obj.get("路径", "") if isinstance(fp_obj, dict) else "")
        # 发布回执
        checked += 1
        receipt_rel = "%s/%s/发布回执-%s.json" % (Q.WRITE_REGION, Q.RELEASE_RECEIPT_SUB, ver)
        rp = root / receipt_rel
        rec = load_json(rp) if rp.is_file() else None
        if not isinstance(rec, dict):
            diffs.append({"区域": "受保护写入区", "证据类型": "发布回执", "对象路径": receipt_rel,
                          "登记摘要": reg_fp, "现行摘要": "", "定位": str(ev.get("evt_id", "")),
                          "差异型": "证据缺失"})
        elif str(rec.get("指纹", "")) != reg_fp or (src_path and str(rec.get("文件路径", "")) != src_path):
            diffs.append({"区域": "受保护写入区", "证据类型": "发布回执", "对象路径": receipt_rel,
                          "登记摘要": reg_fp, "现行摘要": str(rec.get("指纹", "")),
                          "定位": str(ev.get("evt_id", "")), "差异型": "摘要不符"})
        # 发布快照：按版本号与源后缀定位，文件指纹等于发布事件所记指纹
        checked += 1
        suffix = Path(src_path).suffix if src_path else ".bin"
        snap_rel = "%s/%s/发布快照-%s%s" % (Q.WRITE_REGION, Q.RELEASE_SNAPSHOT_SUB, ver, suffix)
        sp = root / snap_rel
        if not sp.is_file():
            diffs.append({"区域": "受保护写入区", "证据类型": "发布快照", "对象路径": snap_rel,
                          "登记摘要": reg_fp, "现行摘要": "", "定位": str(ev.get("evt_id", "")),
                          "差异型": "证据缺失"})
        else:
            data = sp.read_bytes()
            if not digest_match(data, reg_fp):
                diffs.append({"区域": "受保护写入区", "证据类型": "发布快照", "对象路径": snap_rel,
                              "登记摘要": reg_fp, "现行摘要": digest_of_bytes(data),
                              "定位": str(ev.get("evt_id", "")), "差异型": "摘要不符"})
    # 检查点只列集合，异常由校验链报告
    ck_dir = root / Q.WRITE_REGION / Q.CHECKPOINT_SUB
    ck = sorted(f.name for f in ck_dir.glob("*.json")) if ck_dir.is_dir() else []
    return {"核对项数": checked, "差异清单": diffs, "检查点文件数": len(ck), "检查点文件": ck}


def import_post_reconcile(root: str | Path, events: list[dict]) -> dict:
    """导入后对账：基线导入事件来源明细逐项与导入快照、旧台账复制现行 sha256 比对。"""
    root = Path(root)
    base = None
    for ev in events:
        if ev.get("type") == "基线导入":
            base = ev
            break
    if base is None:
        return {"核对项数": 0, "差异条数": 0, "差异清单": [], "说明": "无基线导入事件"}
    pl = base.get("payload") or {}
    diffs = []
    n = 0
    for item in pl.get("来源明细") or []:
        if not isinstance(item, dict):
            continue
        n += 1
        snap = str(item.get("导入时快照路径", "") or "")
        sha = str(item.get("导入时快照 sha256") or item.get("导入时快照sha256") or "")
        sp = root / snap
        if not sp.is_file() or not digest_match(sp.read_bytes(), sha):
            diffs.append({"区域": "代理证据区", "证据类型": "导入快照", "对象路径": snap,
                          "登记摘要": sha, "现行摘要": digest_of_bytes(sp.read_bytes()) if sp.is_file() else "",
                          "定位": str(base.get("evt_id", "")), "差异型": "证据缺失或摘要不符"})
        rel = str(item.get("来源文件路径", "") or "")
        if rel.endswith(".jsonl") and "/" not in rel:
            n += 1
            crel = "%s/导入旧台账复制/%s" % (Q.EVIDENCE_REGION, rel)
            cp = root / crel
            if not cp.is_file() or not digest_match(cp.read_bytes(), sha):
                diffs.append({"区域": "代理证据区", "证据类型": "导入旧台账复制", "对象路径": crel,
                              "登记摘要": sha,
                              "现行摘要": digest_of_bytes(cp.read_bytes()) if cp.is_file() else "",
                              "定位": str(base.get("evt_id", "")), "差异型": "证据缺失或摘要不符"})
    return {"核对项数": n, "差异条数": len(diffs), "差异清单": diffs,
            "对账摘要": str(pl.get("导入时快照摘要", "") or "")}
