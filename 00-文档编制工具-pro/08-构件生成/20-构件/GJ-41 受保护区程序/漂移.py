#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漂移检测（GJ-41）：受管文件重算、代理证据区与受保护写入区重算，汇总为对账差异清单。

规则以 05 号 §7、§8 与 04 号表2-2 为准：对账命令只读，重算受管文件与证据区并返回差异清单，不写事件；
漂移经登记漂移命令追加漂移事件并开立阻断项与待裁定项。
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
from 事件核公共 import fp_v1_bytes, nfc  # noqa: E402
import 证据摘要 as Z  # noqa: E402

FP_VER = 1


def managed_registry(events: list[dict]) -> list[dict]:
    """从事件重建受管文件登记表：每个路径取最新登记的指纹与版本。"""
    by_id: dict[str, dict] = {}
    by_path: dict[str, dict] = {}

    def put(row: dict):
        key = row.get("路径") or ("产出编号:" + str(row.get("产出编号", "")))
        by_path[key] = row
        if row.get("产出编号"):
            by_id[str(row["产出编号"])] = row

    for ev in events:
        pl = ev.get("payload") or {}
        et = ev.get("type")
        if et == "登记产出":
            row = {"产出编号": str(pl.get("产出编号", "") or ""), "路径": nfc(str(pl.get("路径", "") or "")),
                   "内容指纹": str(pl.get("内容指纹", "") or ""),
                   "指纹规则版本": pl.get("指纹规则版本", FP_VER),
                   "版本号": pl.get("版本号"), "事件编号": str(ev.get("evt_id", ""))}
            put(row)
        elif et == "覆盖登记":
            oid = str(pl.get("产出编号", "") or "")
            prev = by_id.get(oid)
            path = nfc(str(pl.get("路径", "") or (prev or {}).get("路径", "")))
            row = {"产出编号": oid, "路径": path,
                   "内容指纹": str(pl.get("新内容指纹", "") or ""),
                   "指纹规则版本": pl.get("指纹规则版本", FP_VER),
                   "版本号": pl.get("新版本号") or pl.get("版本号"),
                   "事件编号": str(ev.get("evt_id", ""))}
            if prev:
                by_id[oid] = row
            put(row)
        elif et == "发布":
            fp_obj = pl.get("文件路径与指纹") or {}
            if isinstance(fp_obj, dict) and fp_obj.get("路径"):
                path = nfc(str(fp_obj.get("路径", "")))
                prev = by_path.get(path) or {}
                row = {"产出编号": str(prev.get("产出编号", "") or ""), "路径": path,
                       "内容指纹": str(fp_obj.get("指纹", "") or ""),
                       "指纹规则版本": pl.get("指纹规则版本", FP_VER),
                       "版本号": pl.get("版本号"), "事件编号": str(ev.get("evt_id", ""))}
                put(row)
    return [by_path[k] for k in sorted(by_path)]


def _resolve(root: Path, path: str) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    return root / path


def recompute_managed(root: str | Path, events: list[dict]) -> dict:
    """重算受管文件：现行指纹与事件登记指纹逐项比对。"""
    root = Path(root)
    diffs: list[dict] = []
    registry = managed_registry(events)
    checked = 0
    for row in registry:
        path = row.get("路径", "")
        if not path:
            continue
        checked += 1
        p = _resolve(root, path)
        if not p.is_file():
            diffs.append({"区域": "受管文件", "证据类型": "登记产出", "对象路径": path,
                          "登记摘要": row.get("内容指纹", ""), "现行摘要": "",
                          "定位": row.get("事件编号", ""), "差异型": "文件缺失"})
            continue
        data = p.read_bytes()
        if not Z.digest_match(data, row.get("内容指纹", "")):
            diffs.append({"区域": "受管文件", "证据类型": "登记产出", "对象路径": path,
                          "登记摘要": row.get("内容指纹", ""), "现行摘要": fp_v1_bytes(data),
                          "定位": row.get("事件编号", ""), "差异型": "摘要不符"})
    return {"核对项数": checked, "差异清单": diffs}


def reconcile_all(root: str | Path, events: list[dict]) -> dict:
    """对账三项重算：受管文件、代理证据区、受保护写入区，汇总差异清单。"""
    root = Path(root)
    managed = recompute_managed(root, events)
    evidence = Z.recompute_evidence(root, events)
    write_region = Z.recompute_write_region(root, events)
    diffs = list(managed["差异清单"]) + list(evidence["差异清单"]) + list(write_region["差异清单"])
    return {
        "受管文件": {"核对项数": managed["核对项数"], "差异条数": len(managed["差异清单"])},
        "代理证据区": {"核对项数": evidence["核对项数"], "差异条数": len(evidence["差异清单"]),
                  "未入区单路项": evidence["未入区单路项"],
                  "未引用证据单路项": evidence["未引用证据单路项"],
                  "事件副本数": evidence["事件副本数"]},
        "受保护写入区": {"核对项数": write_region["核对项数"], "差异条数": len(write_region["差异清单"]),
                    "检查点文件数": write_region["检查点文件数"]},
        "差异清单": diffs,
        "差异条数": len(diffs),
    }
