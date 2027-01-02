#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""集成核对引擎：按集成关系层级逐层办理集成四步。

集成节点 JZ-01 至 JZ-07，JZ-01 至 JZ-06 为装配体，JZ-07 为整工具，每层按接收构件与接口约定、集成一版工具、
核对接口与文件落点、登记待发布版本清单四步办理，任一步失败停在当前层。
测试件按 IF-34 接收层装配体做层级验证，经 IF-40 回传层验证回执；回执放行后
才进下一层。

子命令：
    接收        按层核对构件与接口约定齐全，缺件写出清单退 1
    集成        按层把直接下级装成层装配体并写出集成记录
    核对        核对接口、文件落点与层间交接物一致，不通过项数 0 方过
    待发布清单  读层装配体的集成记录与层交接物，只取集成并核对通过的装配体，
                写出本层待发布版本清单（八要素）；带确认或问题登记时按 IF-23 核验
    回执        接收层验证回执，放行退 0，退回或不合退 1
    逐层        按层顺序逐层办理四步到目标层，凭回执推进

异常一律停步拦截并留集成记录与层记录：在层目录 集成记录.json 追加 异常记录，
在 层交接物.json 写不通过项数、不通过明细与异常记录。
命令入口为 02-集成核对.py；命令「集成核对」经 IF-37 由 GJ-04 02-命令映射.json 分发，
六子命令为 接收、集成、核对、待发布清单、回执、逐层。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ROOT, ensure_utf8  # noqa: E402

INTEGRATION_STEPS = ("接收构件与接口约定", "集成一版工具", "核对接口与文件落点", "登记待发布版本清单")

LAYER_ORDER = ("JZ-01", "JZ-02", "JZ-03", "JZ-04", "JZ-05", "JZ-06", "JZ-07")

LAYERS = {
    "JZ-01": {
        "名称": "基础装配体",
        "直接下级": ["GJ-04", "GJ-30", "GJ-36"],
        "对外接口": ["IF-25", "IF-26", "IF-27", "IF-28", "IF-29", "IF-30", "IF-31", "IF-37"],
        "层版本号": "v1.0",
    },
    "JZ-02": {
        "名称": "规则与类型装配体",
        "直接下级": ["GJ-01", "GJ-02", "GJ-03", "GJ-05", "GJ-24"],
        "对外接口": ["IF-05", "IF-07", "IF-20", "IF-21", "IF-38"],
        "层版本号": "v1.0",
    },
    "JZ-03": {
        "名称": "台账与通道装配体",
        "直接下级": ["GJ-20", "GJ-21", "GJ-22"],
        "对外接口": ["IF-08", "IF-09", "IF-11", "IF-14", "IF-15", "IF-16", "IF-17",
                  "IF-18", "IF-23", "IF-24"],
        "层版本号": "v1.0",
    },
    "JZ-04": {
        "名称": "编制执行装配体",
        "直接下级": ["GJ-06", "GJ-07", "GJ-08", "GJ-09", "GJ-10", "GJ-11", "GJ-12",
                  "GJ-13", "GJ-14", "GJ-15"],
        "对外接口": ["IF-01", "IF-02", "IF-03", "IF-04", "IF-06", "IF-09", "IF-10",
                  "IF-14", "IF-16"],
        "层版本号": "v1.0",
    },
    "JZ-05": {
        "名称": "检查审查装配体",
        "直接下级": ["GJ-16", "GJ-17", "GJ-18", "GJ-19"],
        "对外接口": ["IF-04", "IF-05", "IF-06", "IF-07", "IF-08", "IF-10", "IF-11",
                  "IF-12", "IF-13", "IF-37", "IF-38"],
        "层版本号": "v1.0",
    },
    "JZ-06": {
        "名称": "维护保障装配体",
        "直接下级": ["GJ-23", "GJ-25", "GJ-26", "GJ-27", "GJ-28", "GJ-29", "GJ-31",
                  "GJ-32", "GJ-33", "GJ-34", "GJ-35"],
        "对外接口": ["IF-18", "IF-19", "IF-20", "IF-21", "IF-22", "IF-23", "IF-24",
                  "IF-32", "IF-33", "IF-34", "IF-35", "IF-36", "IF-37", "IF-39"],
        "层版本号": "v1.0",
    },
    "JZ-07": {
        "名称": "文档编制工具一版",
        "直接下级": ["JZ-01", "JZ-02", "JZ-03", "JZ-04", "JZ-05", "JZ-06"],
        "对外接口": ["IF-25", "IF-26", "IF-27", "IF-28", "IF-29", "IF-30", "IF-31"],
        "层版本号": "v1.0",
    },
}

def _sha256_file(p: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


RECORD_FILE = "集成记录.json"
HANDOFF_FILE = "层交接物.json"
RECEIPT_FILE = "层验证回执.json"
LIST_FILE = "待发布版本清单.json"
RECORD_NAMES = {
    RECORD_FILE, HANDOFF_FILE, RECEIPT_FILE, LIST_FILE,
    "待发布版本清单.md", "接收核对单.json", "核对记录.json",
}
LIST_ELEMENTS = ("版本号", "层节点编号", "层版本", "构件清单", "接口核对结论",
                 "文件落点", "登记日期", "确认人")
RECEIPT_FIELDS = ("层节点编号", "层版本", "结论", "不通过项数", "不通过明细")
RECEIPT_EXTRA_FIELDS = ("构件逐件指纹", "层间接口指纹")
EXCEPTION_KEY = "异常记录"
DEFAULT_DST_DIR = "装配体"
RECEIPT_STEP = "交测与回执"
CONFIRM_FIELDS = ("确认人实名", "时刻", "确认标识", "答复", "结果件指纹")
PROBLEM_FIELDS = ("受理编号", "处置原因", "处置结果")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _p(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _resolve_dst(raw_manifest: str, dst_raw: str) -> Path | None:
    """层目录的上级目录：给 --dst 用 --dst，未给取构件清单同目录下「装配体」。"""
    if str(dst_raw or "").strip():
        return _p(dst_raw)
    raw_manifest = str(raw_manifest or "").strip()
    if raw_manifest:
        return _p(raw_manifest).parent / DEFAULT_DST_DIR
    return None


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _valid_record(rec) -> bool:
    return (isinstance(rec, dict) and isinstance(rec.get("构件落点"), list)
            and bool(rec.get("构件落点")))


def _record_exception(dst: Path, layer: str, step: str, code: str, reason: str,
                      detail: dict, handoff_fields: dict | None = None) -> tuple[str, str]:
    """异常一律停步拦截并留集成记录与层记录。

    在 dst/layer 的 集成记录.json 追加 异常记录 一条（无记录文件时建只含异常记录的记录），
    在 层交接物.json 写不通过项数、不通过明细与异常记录。返回两文件路径。
    """
    layer_name = str(layer or "").strip() or "未知层"
    layer_dir = dst / layer_name
    lv = _layer_version(layer) if layer in LAYERS else ""
    detail = detail if isinstance(detail, dict) else {"说明": detail}
    detail_list: list[str] = []
    for key in ("不通过明细", "缺件", "接口问题", "缺项清单"):
        val = detail.get(key)
        if isinstance(val, list):
            detail_list.extend(str(x) for x in val if str(x).strip())
    if not detail_list:
        detail_list = [str(reason)]
    entry = {
        "时刻": _now(),
        "步骤": step,
        "错误码": code,
        "层节点编号": layer,
        "层版本": lv,
        "停步层": layer,
        "原因": str(reason),
        "明细": detail,
    }
    try:
        layer_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return "", ""
    rec_path = layer_dir / RECORD_FILE
    rec = _read_json(rec_path)
    rec.setdefault("层节点编号", layer)
    rec.setdefault("层版本", lv)
    hist = rec.get(EXCEPTION_KEY)
    rec[EXCEPTION_KEY] = (hist if isinstance(hist, list) else []) + [entry]
    rec_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    handoff_path = layer_dir / HANDOFF_FILE
    handoff = _read_json(handoff_path)
    handoff.setdefault("层节点编号", layer)
    handoff.setdefault("层版本", lv)
    handoff.setdefault("交接物摘要", str(rec.get("交接物摘要") or ""))
    if isinstance(handoff_fields, dict):
        handoff.update(handoff_fields)
    handoff.setdefault("层间交接物一致", False)
    handoff["不通过项数"] = len(detail_list)
    handoff["不通过明细"] = detail_list
    h_hist = handoff.get(EXCEPTION_KEY)
    handoff[EXCEPTION_KEY] = (h_hist if isinstance(h_hist, list) else []) + [entry]
    handoff["时刻"] = _now()
    handoff_path.write_text(json.dumps(handoff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(rec_path), str(handoff_path)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest(raw: str) -> tuple[dict | None, str]:
    if not raw:
        return None, "缺 --manifest"
    p = _p(raw)
    if not p.is_file():
        return None, f"构件清单不存在：{p}"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"构件清单不是合法 JSON：{exc}"
    if not isinstance(d, dict) or not isinstance(d.get("components"), list):
        return None, "构件清单缺 components"
    return d, ""


def _resolve_components(d: dict, base: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in d.get("components") or []:
        if not isinstance(c, dict):
            continue
        raw_dir = str(c.get("dir") or c.get("文件落点") or c.get("path") or "").strip()
        p = Path(raw_dir)
        if raw_dir and not p.is_absolute():
            cand = base / p
            p = cand if cand.is_dir() else _p(raw_dir)
        cid = str(c.get("id") or c.get("构件编号") or "").strip()
        out[cid] = {**c, "_dir": p, "id": cid}
    return out


def _layer_members(layer: str) -> list[str]:
    return list(LAYERS[layer]["直接下级"])


def _layer_version(layer: str) -> str:
    return str(LAYERS[layer]["层版本号"])


def _digest_roots(roots: list[Path]) -> tuple[str, int]:
    """按根目录排序逐文件取 SHA-256 十六进制全值，拼「相对路径 空格 指纹」后取摘要。"""
    rows: list[tuple[str, Path]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if p.is_file() and p.name not in RECORD_NAMES:
                rel = f"{root.name}/{p.relative_to(root).as_posix()}"
                rows.append((rel, p))
    rows.sort(key=lambda x: x[0])
    h = hashlib.sha256()
    lines = [f"{rel} {_sha256(p)}" for rel, p in rows]
    h.update("\n".join(lines).encode("utf-8"))
    return h.hexdigest(), len(rows)


def _component_dir_digest(root: Path) -> str:
    """构件目录摘要：排除 __pycache__ 与层记录文件，按相对路径排序逐文件拼接后取 SHA-256。"""
    rows: list[tuple[str, Path]] = []
    for p in root.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.name not in RECORD_NAMES:
            rel = f"{root.name}/{p.relative_to(root).as_posix()}"
            rows.append((rel, p))
    rows.sort(key=lambda x: x[0])
    h = hashlib.sha256()
    h.update("\n".join(f"{rel} {_sha256(p)}" for rel, p in rows).encode("utf-8"))
    return h.hexdigest()


def _component_fps(layer_dir: Path, placed: list) -> dict:
    """本层构件逐件指纹：每件按件目录重算摘要。"""
    out = {}
    for item in placed or []:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("落点") or "").rstrip("/")
        cid = str(item.get("构件编号") or "").strip()
        if not rel or not cid:
            continue
        root = layer_dir / rel
        if root.is_dir():
            out[cid] = _component_dir_digest(root)
    return out


def _interface_fp(layer: str) -> str:
    """层间接口指纹：对对外接口编号排序后的规范串取摘要。"""
    ids = sorted(str(x) for x in (LAYERS.get(layer, {}).get("对外接口") or []))
    h = hashlib.sha256()
    h.update("\n".join(ids).encode("utf-8"))
    return h.hexdigest()


def _layer_fps(dst: Path, layer: str) -> dict:
    """按层目录集成记录复算本层构件逐件指纹与层间接口指纹。"""
    rec = _read_json(dst / layer / RECORD_FILE)
    placed = rec.get("构件落点") if isinstance(rec, dict) else None
    comps = _component_fps(dst / layer, placed if isinstance(placed, list) else [])
    return {"构件逐件指纹": comps, "层间接口指纹": _interface_fp(layer)}


def 清单构件指纹(comps: dict, members: list) -> dict:
    """按构件清单的构件目录算本层构件逐件指纹。"""
    out = {}
    for mid in members:
        c = comps.get(mid)
        if c and c["_dir"].is_dir():
            out[mid] = _component_dir_digest(c["_dir"])
    return out


def 受影响层(manifest: str, dst_raw: str, target: str = "JZ-07") -> dict:
    """按层内构件逐件指纹与层间接口指纹判受影响层与未触层沿用清单。"""
    d, err = _load_manifest(manifest)
    if d is None:
        return {"ok": False, "error": err}
    if target not in LAYER_ORDER:
        return {"ok": False, "error": f"未知集成节点：{target}"}
    dst = _p(dst_raw) if str(dst_raw or "").strip() else ROOT / DEFAULT_DST_DIR
    comps = _resolve_components(d, _p(manifest).parent)
    plan = LAYER_ORDER[: LAYER_ORDER.index(target) + 1]
    受影响: list = []
    沿用: list = []
    无登记: list = []
    for layer in plan:
        rec = _read_json(dst / layer / RECORD_FILE)
        if not isinstance(rec, dict) or not isinstance(rec.get("构件逐件指纹"), dict):
            无登记.append(layer)
            受影响.append(layer)
            continue
        cur = 清单构件指纹(comps, _layer_members(layer))
        changed = [cid for cid in cur if rec["构件逐件指纹"].get(cid) != cur[cid]]
        changed += [cid for cid in rec["构件逐件指纹"] if cid not in cur]
        if str(rec.get("层间接口指纹", "")) != _interface_fp(layer):
            changed.append("层间接口")
        if changed:
            受影响.append(layer)
        else:
            沿用.append(layer)
    return {"ok": True, "受影响层": 受影响, "沿用层": 沿用, "无登记层": 无登记}


def _missing_component_files(c: dict) -> list[str]:
    cid = c["id"]
    d: Path = c["_dir"]
    if not d.is_dir():
        return [f"{cid} 目录不在：{d}"]
    files = c.get("files") or []
    if isinstance(files, list) and files:
        return [f"{cid}/{f}" for f in files if not (d / str(f)).is_file()]
    if not any(d.iterdir()):
        return [f"{cid} 目录为空"]
    return []


def _interfaces_problem(d: dict, comps: dict[str, dict], layer: str) -> list[str]:
    problems: list[str] = []
    ids = set(comps)
    ifaces = d.get("interfaces") or []
    if not isinstance(ifaces, list) or not ifaces:
        return ["接口约定清单为空或非数组"]
    seen: set[str] = set()
    for it in ifaces:
        if not isinstance(it, dict):
            problems.append(f"层 {layer}：接口条目不是对象")
            continue
        iid = str(it.get("id") or it.get("接口编号") or "").strip()
        frm = str(it.get("from") or "").strip()
        to = str(it.get("to") or "").strip()
        if not iid or not frm or not to:
            problems.append(f"层 {layer}：接口条目缺 id、from 或 to：{it}")
            continue
        seen.add(iid)
        for end in (frm, to):
            if end and end not in ids and end.startswith("GJ-"):
                problems.append(f"层 {layer}：{iid} 一端构件不在册：{end}")
        contract = str(it.get("contract") or it.get("约定事项") or "").strip()
        if not contract:
            problems.append(f"层 {layer}：{iid} 缺约定事项")
    for need in LAYERS[layer]["对外接口"]:
        if need not in seen:
            problems.append(f"层 {layer}：对外接口在清单无载：{need}")
    return problems


def _layer_dir_problems(dst: Path, layer: str, comps: dict[str, dict] | None = None) -> list[str]:
    """按层核对直接下级齐全。构件层查构件目录，根节点查六层装配体。"""
    dst = _p(str(dst))
    probs: list[str] = []
    if layer == "JZ-07":
        for sub in _layer_members(layer):
            p = dst / sub
            if not p.is_dir():
                probs.append(f"层 {layer}：下层装配体不在：{sub}")
            elif not any(x.is_file() for x in p.rglob("*")):
                probs.append(f"层 {layer}：下层装配体为空：{sub}")
        return probs
    if comps is None:
        return probs
    for mid in _layer_members(layer):
        c = comps.get(mid)
        if c is None:
            probs.append(f"层 {layer}：清单缺构件：{mid}")
        else:
            probs.extend(f"层 {layer}：{one}" for one in _missing_component_files(c))
    return probs


def _fail(code: str, error: str, layer: str = "") -> tuple[bool, dict, int]:
    out = {"ok": False, "code": code, "error": error}
    if layer:
        out["层节点编号"] = layer
    return False, out, 2


def do_receive(raw_manifest: str, layer: str, dst: str = "") -> tuple[bool, dict, int]:
    dstp = _resolve_dst(raw_manifest, dst)
    if layer not in LAYERS:
        out = {"ok": False, "code": "layer", "error": f"未知集成节点：{layer}",
               "层节点编号": layer, "停步层": layer}
        if dstp is not None:
            rp, hp = _record_exception(dstp, layer, INTEGRATION_STEPS[0], "layer",
                                       f"未知集成节点：{layer}", {"error": f"未知集成节点：{layer}"})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    d, err = _load_manifest(raw_manifest)
    if d is None:
        out = {"ok": False, "code": "manifest", "error": err, "层节点编号": layer, "停步层": layer}
        if dstp is not None:
            rp, hp = _record_exception(dstp, layer, INTEGRATION_STEPS[0], "manifest", err, {"error": err})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    base = _p(raw_manifest).parent
    comps = _resolve_components(d, base)
    missing: list[str] = []
    if layer == "JZ-07":
        if dst:
            missing += _layer_dir_problems(_p(dst), layer)
    else:
        for mid in _layer_members(layer):
            c = comps.get(mid)
            if c is None:
                missing.append(f"清单缺构件：{mid}")
            else:
                missing.extend(_missing_component_files(c))
    probs = _interfaces_problem(d, comps, layer)
    if missing or probs:
        detail = {"缺件": missing, "接口问题": probs, "不通过明细": missing + probs}
        out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
               "步骤": INTEGRATION_STEPS[0], "停步层": layer,
               "缺件": missing, "接口问题": probs}
        if dstp is not None:
            rp, hp = _record_exception(dstp, layer, INTEGRATION_STEPS[0], "receive",
                                       "接收构件与接口约定不通过：缺件或接口约定问题", detail)
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 1
    out = {"ok": True, "层节点编号": layer, "层版本": _layer_version(layer),
           "步骤": INTEGRATION_STEPS[0], "构件数": len(_layer_members(layer)),
           "接口数": len(d.get("interfaces") or [])}
    return True, out, 0


def do_assemble(raw_manifest: str, layer: str, dst_raw: str) -> tuple[bool, dict, int]:
    dst = _p(dst_raw) if str(dst_raw or "").strip() else None
    if layer not in LAYERS:
        out = {"ok": False, "code": "layer", "error": f"未知集成节点：{layer}",
               "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[0], "layer",
                                       f"未知集成节点：{layer}", {"error": f"未知集成节点：{layer}"})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    d, err = _load_manifest(raw_manifest)
    if d is None:
        out = {"ok": False, "code": "manifest", "error": err, "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[1], "manifest", err, {"error": err})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    base = _p(raw_manifest).parent
    comps = _resolve_components(d, base)
    members = _layer_members(layer)
    if layer == "JZ-07":
        missing = _layer_dir_problems(dst, layer)
        if missing:
            out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
                   "步骤": INTEGRATION_STEPS[0], "停步层": layer, "缺件": missing}
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[0], "assemble",
                                       "集成一版工具不通过：下层装配体缺失", {"缺件": missing, "不通过明细": missing})
            out["集成记录"], out["层记录"] = rp, hp
            return False, out, 1
        layer_dir = dst / layer
        placed: list[dict] = []
        try:
            layer_dir.mkdir(parents=True, exist_ok=True)
            for sub in members:
                src = dst / sub
                target = layer_dir / sub
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(src, target, ignore=shutil.ignore_patterns("__pycache__"))
                n = sum(1 for p in target.rglob("*") if p.is_file())
                placed.append({"构件编号": sub, "落点": f"{sub}/", "文件数": n})
        except Exception as exc:
            out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
                   "步骤": INTEGRATION_STEPS[1], "停步层": layer, "error": f"集成失败：{exc}"}
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[1], "assemble",
                                       "集成一版工具失败：复制失败", {"error": f"集成失败：{exc}"})
            out["集成记录"], out["层记录"] = rp, hp
            return False, out, 1
        digest, nfiles = _digest_roots([layer_dir / sub for sub in members])
    else:
        missing = []
        for mid in members:
            c = comps.get(mid)
            if c is None:
                missing.append(f"清单缺构件：{mid}")
            else:
                missing.extend(_missing_component_files(c))
        if missing:
            out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
                   "步骤": INTEGRATION_STEPS[0], "停步层": layer, "缺件": missing}
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[0], "assemble",
                                       "集成一版工具不通过：构件缺失", {"缺件": missing, "不通过明细": missing})
            out["集成记录"], out["层记录"] = rp, hp
            return False, out, 1
        layer_dir = dst / layer
        placed = []
        try:
            layer_dir.mkdir(parents=True, exist_ok=True)
            for mid in members:
                src = comps[mid]["_dir"]
                target = layer_dir / src.name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(src, target, ignore=shutil.ignore_patterns("__pycache__"))
                n = sum(1 for p in target.rglob("*") if p.is_file())
                placed.append({"构件编号": mid, "落点": f"{src.name}/", "文件数": n})
        except Exception as exc:
            out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
                   "步骤": INTEGRATION_STEPS[1], "停步层": layer, "error": f"集成失败：{exc}"}
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[1], "assemble",
                                       "集成一版工具失败：复制失败", {"error": f"集成失败：{exc}"})
            out["集成记录"], out["层记录"] = rp, hp
            return False, out, 1
        digest, nfiles = _digest_roots([layer_dir / item["落点"].rstrip("/") for item in placed])
    rec_path = layer_dir / RECORD_FILE
    old = _read_json(rec_path)
    old_hist = old.get(EXCEPTION_KEY) if isinstance(old.get(EXCEPTION_KEY), list) else []
    comp_fps = _component_fps(layer_dir, placed)
    iface_fp = _interface_fp(layer)
    rec = {
        "层节点编号": layer,
        "层版本": _layer_version(layer),
        "步骤": list(INTEGRATION_STEPS),
        "时刻": _now(),
        "构件数": len(placed),
        "构件落点": placed,
        "文件数": nfiles,
        "交接物摘要": digest,
        "构件逐件指纹": comp_fps,
        "层间接口指纹": iface_fp,
    }
    if old_hist:
        rec[EXCEPTION_KEY] = old_hist
    rec_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out = {"ok": True, "层节点编号": layer, "层版本": _layer_version(layer),
           "步骤": INTEGRATION_STEPS[1], "构件数": len(placed), "落点": str(layer_dir),
           "交接物摘要": digest, "构件逐件指纹": comp_fps, "层间接口指纹": iface_fp}
    return True, out, 0


def do_verify(raw_manifest: str, layer: str, dst_raw: str) -> tuple[bool, dict, int]:
    dst = _p(dst_raw) if str(dst_raw or "").strip() else _resolve_dst(raw_manifest, "")
    if layer not in LAYERS:
        out = {"ok": False, "code": "layer", "error": f"未知集成节点：{layer}",
               "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[2], "layer",
                                       f"未知集成节点：{layer}", {"error": f"未知集成节点：{layer}"})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    d, err = _load_manifest(raw_manifest)
    if d is None:
        out = {"ok": False, "code": "manifest", "error": err, "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[2], "manifest", err, {"error": err})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    if dst is None:
        dst = ROOT / DEFAULT_DST_DIR
    base = _p(raw_manifest).parent
    comps = _resolve_components(d, base)
    probs: list[str] = []
    layer_dir = dst / layer
    rec: dict | None = None
    rec_path = layer_dir / RECORD_FILE
    if not layer_dir.is_dir():
        probs.append(f"层 {layer}：层装配体目录不在：{layer_dir}")
    elif not rec_path.is_file():
        probs.append(f"层 {layer}：集成记录不在：{rec_path}")
    else:
        cand = None
        try:
            cand = json.loads(rec_path.read_text(encoding="utf-8"))
        except Exception as exc:
            probs.append(f"层 {layer}：集成记录不是合法 JSON：{exc}")
        if isinstance(cand, dict) and _valid_record(cand):
            rec = cand
        elif cand is not None and not probs:
            probs.append(f"层 {layer}：集成记录不在：{rec_path}（无构件落点）")
    if rec is not None:
        if rec.get("层节点编号") != layer:
            probs.append(f"层 {layer}：集成记录层节点编号不符：{rec.get('层节点编号')}")
        if rec.get("层版本") != _layer_version(layer):
            probs.append(f"层 {layer}：集成记录层版本不符：{rec.get('层版本')}")
    same = False
    digest = ""
    placed = rec.get("构件落点") if isinstance(rec, dict) else None
    if isinstance(placed, list) and placed:
        for item in placed:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("落点") or "").rstrip("/")
            if rel and not (layer_dir / rel).is_dir():
                probs.append(f"层 {layer}：构件落点不在：{item.get('构件编号')} {rel}/")
        roots = [layer_dir / str(item.get("落点") or "").rstrip("/") for item in placed
                 if isinstance(item, dict) and str(item.get("落点") or "").strip()]
        roots = [p for p in roots if p.is_dir()]
        if roots:
            digest, _ = _digest_roots(roots)
        recorded = str((rec or {}).get("交接物摘要") or "")
        if not recorded:
            probs.append(f"层 {layer}：集成记录缺交接物摘要")
        elif digest == recorded:
            same = True
        else:
            probs.append(f"层 {layer}：层间交接物不一致：重算 {digest[:16]}，记录 {recorded[:16]}")
    elif rec is not None:
        probs.append(f"层 {layer}：集成记录缺构件落点")
    iprobs = _interfaces_problem(d, comps, layer)
    probs.extend(iprobs)
    cur_fps = _layer_fps(dst, layer) if layer_dir.is_dir() else {"构件逐件指纹": {}, "层间接口指纹": _interface_fp(layer)}
    if isinstance(rec, dict) and isinstance(rec.get("构件逐件指纹"), dict) and layer_dir.is_dir():
        if rec.get("构件逐件指纹") != cur_fps["构件逐件指纹"]:
            probs.append(f"层 {layer}：本层构件逐件指纹与集成记录不符")
    ok = not probs
    handoff_path = layer_dir / HANDOFF_FILE
    rp = hp = ""
    if ok:
        handoff = {
            "层节点编号": layer,
            "层版本": _layer_version(layer),
            "交接物摘要": digest,
            "构件逐件指纹": cur_fps["构件逐件指纹"],
            "层间接口指纹": cur_fps["层间接口指纹"],
            "层间交接物一致": same,
            "接口核对不通过项数": len(iprobs),
            "不通过项数": 0,
            "不通过明细": [],
            "时刻": _now(),
        }
        layer_dir.mkdir(parents=True, exist_ok=True)
        handoff_path.write_text(json.dumps(handoff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        detail = {"不通过明细": probs, "层间交接物一致": same, "接口核对不通过项数": len(iprobs)}
        rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[2], "verify",
                                   "核对接口与文件落点不通过", detail,
                                   handoff_fields={"交接物摘要": digest, "层间交接物一致": same,
                                                   "接口核对不通过项数": len(iprobs)})
    out = {"ok": ok, "层节点编号": layer, "层版本": _layer_version(layer),
           "步骤": INTEGRATION_STEPS[2], "不通过项数": len(probs),
           "不通过明细": probs, "层间交接物一致": same}
    if not ok:
        out["停步层"] = layer
        if rp:
            out["集成记录"], out["层记录"] = rp, hp
    return ok, out, 0 if ok else 1


def _validate_confirm(confirmer: str, confirm_record: str, answer: str,
                      confirm_id: str, result_fp: str) -> tuple[dict | None, list[str]]:
    """IF-23 确认登记：给确认记录文件或确认字段时核五项字段并返回登记值。"""
    problems: list[str] = []
    cli_given = any(str(x or "").strip() for x in (answer, confirm_id, result_fp))
    if not str(confirm_record or "").strip() and not cli_given:
        return None, problems
    vals = {"确认人实名": str(confirmer or "").strip(), "时刻": _now(), "确认标识": "",
            "答复": "", "结果件指纹": ""}
    if str(confirm_record or "").strip():
        p = _p(confirm_record)
        if not p.is_file():
            problems.append(f"确认记录不在：{p}")
            return None, problems
        try:
            cr = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"确认记录不是合法 JSON：{exc}")
            return None, problems
        if not isinstance(cr, dict):
            problems.append("确认记录不是对象")
            return None, problems
        name = str(cr.get("确认人实名") or cr.get("确认人姓名") or "").strip()
        vals = {
            "确认人实名": name,
            "时刻": str(cr.get("时刻") or "").strip(),
            "确认标识": str(cr.get("确认标识") or "").strip(),
            "答复": str(cr.get("答复") or cr.get("答复登记") or "").strip(),
            "结果件指纹": str(cr.get("结果件指纹") or "").strip(),
        }
        if str(confirmer or "").strip() and str(confirmer).strip() != name:
            problems.append(f"确认人不一致：参数 {str(confirmer).strip()} 与确认记录 {name or '空'}")
    else:
        vals["确认标识"] = str(confirm_id or "").strip()
        vals["答复"] = str(answer or "").strip()
        vals["结果件指纹"] = str(result_fp or "").strip()
    missing = [k for k in CONFIRM_FIELDS if not vals.get(k)]
    if missing:
        problems.append("确认记录缺项：" + "、".join(missing))
    return vals, problems


def _validate_problems(problem_record: str) -> tuple[list[dict] | None, list[str]]:
    """IF-23 问题登记：核受理编号、处置原因与处置结果三项。"""
    problems: list[str] = []
    if not str(problem_record or "").strip():
        return None, problems
    p = _p(problem_record)
    if not p.is_file():
        problems.append(f"问题登记不在：{p}")
        return None, problems
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        problems.append(f"问题登记不是合法 JSON：{exc}")
        return None, problems
    rows = data if isinstance(data, list) else [data]
    out: list[dict] = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            problems.append(f"问题登记第 {i} 条不是对象")
            continue
        miss = [k for k in PROBLEM_FIELDS if not str(row.get(k) or "").strip()]
        if miss:
            problems.append(f"问题登记第 {i} 条缺项：" + "、".join(miss))
            continue
        out.append({
            "受理编号": str(row.get("受理编号")).strip(),
            "受理时刻": str(row.get("受理时刻") or "").strip(),
            "来源": str(row.get("来源") or "").strip(),
            "现象": str(row.get("现象") or "").strip(),
            "影响": str(row.get("影响") or "").strip(),
            "状态": str(row.get("状态") or "").strip(),
            "处置原因": str(row.get("处置原因")).strip(),
            "处置结果": str(row.get("处置结果")).strip(),
            "登记时刻": _now(),
        })
    return out, problems


def do_version_list(raw_manifest: str, layer: str, version: str, out_raw: str,
                    confirmer: str = "", dst_raw: str = "", confirm_record: str = "",
                    answer: str = "", confirm_id: str = "", result_fp: str = "",
                    problem_record: str = "") -> tuple[bool, dict, int]:
    dst = _resolve_dst(raw_manifest, dst_raw)
    if layer not in LAYERS:
        out = {"ok": False, "code": "layer", "error": f"未知集成节点：{layer}",
               "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[3], "layer",
                                       f"未知集成节点：{layer}", {"error": f"未知集成节点：{layer}"})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    if not str(version or "").strip():
        out = {"ok": False, "code": "version", "error": "待发布清单须 --version", "层节点编号": layer}
        return False, out, 2
    d, err = _load_manifest(raw_manifest)
    if d is None:
        out = {"ok": False, "code": "manifest", "error": err, "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[3], "manifest", err, {"error": err})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    base = _p(raw_manifest).parent
    comps = _resolve_components(d, base)
    problems: list[str] = []
    if layer != "JZ-07":
        for mid in _layer_members(layer):
            c = comps.get(mid)
            if c is None:
                problems.append(f"清单缺构件：{mid}")
            else:
                problems.extend(_missing_component_files(c))
    problems.extend(_interfaces_problem(d, comps, layer))
    layer_dir = dst / layer
    rec: dict | None = None
    rec_path = layer_dir / RECORD_FILE
    if not rec_path.is_file():
        problems.append(f"层 {layer}：集成记录不在：{rec_path}")
    else:
        cand = None
        try:
            cand = json.loads(rec_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"层 {layer}：集成记录读不了：{exc}")
        if isinstance(cand, dict) and _valid_record(cand):
            rec = cand
        elif cand is not None and not any("集成记录读不了" in x for x in problems):
            problems.append(f"层 {layer}：集成记录不在：{rec_path}（无构件落点）")
    items: list[dict] = []
    digest = ""
    if rec is not None:
        if rec.get("层节点编号") != layer:
            problems.append(f"层 {layer}：集成记录层节点编号不符：{rec.get('层节点编号')}")
        if rec.get("层版本") != _layer_version(layer):
            problems.append(f"层 {layer}：集成记录层版本不符：{rec.get('层版本')}")
        roots: list[Path] = []
        for it in rec.get("构件落点") or []:
            if not isinstance(it, dict):
                continue
            rel = str(it.get("落点") or "").rstrip("/")
            p = layer_dir / rel
            if not rel or not p.is_dir():
                problems.append(f"层 {layer}：构件落点不在：{it.get('构件编号')} {rel}/")
                continue
            roots.append(p)
            desc = p / "00-构件说明.md"
            fp = _sha256(desc)[:16] if desc.is_file() else ""
            items.append({"构件编号": str(it.get("构件编号") or ""), "文件落点": f"{rel}/",
                          "文件数": it.get("文件数", 0), "说明指纹": fp})
        recomputed, _ = _digest_roots(roots)
        recorded = str(rec.get("交接物摘要") or "")
        if not recorded:
            problems.append(f"层 {layer}：集成记录缺交接物摘要")
        elif recomputed != recorded:
            problems.append(f"层 {layer}：层间交接物不一致：重算 {recomputed[:16]}，记录 {recorded[:16]}")
        else:
            digest = recorded
        hp = layer_dir / HANDOFF_FILE
        if not hp.is_file():
            problems.append(f"层 {layer}：层交接物不在（装配体未核对）：{hp}")
        else:
            ho = None
            try:
                ho = json.loads(hp.read_text(encoding="utf-8"))
            except Exception as exc:
                problems.append(f"层 {layer}：层交接物不是合法 JSON：{exc}")
            if isinstance(ho, dict):
                if ho.get("层间交接物一致") is not True:
                    problems.append(f"层 {layer}：装配体核对未通过：层间交接物一致不为 true")
                try:
                    n_if = int(ho.get("接口核对不通过项数", 1))
                except Exception:
                    n_if = 1
                if n_if != 0:
                    problems.append(f"层 {layer}：装配体核对未通过：接口核对不通过项数 {n_if}")
    conf_vals, conf_probs = _validate_confirm(confirmer, confirm_record, answer, confirm_id, result_fp)
    problems.extend(conf_probs)
    prob_rows, prob_probs = _validate_problems(problem_record)
    problems.extend(prob_probs)
    confirmer_display = (conf_vals or {}).get("确认人实名") or str(confirmer or "").strip()
    rec_out = {
        "版本号": str(version).strip(),
        "层节点编号": layer,
        "层版本": _layer_version(layer),
        "构件清单": items,
        "接口核对结论": "通过；不通过项数 0" if not problems else f"不通过；不通过项数 {len(problems)}",
        "接口核对不通过项数": len(problems),
        "不通过明细": problems,
        "文件落点": f"{layer}/",
        "交接物摘要": digest,
        "登记日期": date.today().isoformat(),
        "确认人": confirmer_display,
        "时刻": _now(),
    }
    if conf_vals is not None:
        rec_out["确认登记"] = conf_vals
    if prob_rows is not None:
        rec_out["问题处置记录"] = prob_rows
    outp = _p(out_raw)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(rec_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 待发布版本清单", "", "| 栏位 | 内容 |", "|---|---|"]
    for key in LIST_ELEMENTS:
        val = rec_out.get(key, "")
        if isinstance(val, list):
            val = f"{len(val)} 项"
        lines.append(f"| {key} | {val} |")
    outp.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok = not problems
    if ok and conf_vals is not None:
        (outp.parent / "确认登记.json").write_text(
            json.dumps({**conf_vals, "登记时刻": _now()}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if ok and prob_rows is not None:
        (outp.parent / "问题处置记录.json").write_text(
            json.dumps(prob_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rp = hp = ""
    if not ok and dst is not None:
        rp, hp = _record_exception(dst, layer, INTEGRATION_STEPS[3], "version_list",
                                   "登记待发布版本清单不通过", {"不通过明细": problems})
    out = {"ok": ok, "层节点编号": layer, "层版本": _layer_version(layer),
           "步骤": INTEGRATION_STEPS[3], "清单": str(outp), "不通过项数": len(problems),
           "不通过明细": problems}
    if conf_vals is not None:
        out["确认登记"] = conf_vals
    if prob_rows is not None:
        out["问题处置记录"] = prob_rows
    if not ok:
        out["停步层"] = layer
        if rp:
            out["集成记录"], out["层记录"] = rp, hp
    return ok, out, 0 if ok else 1


def do_receipt(layer: str, receipt_raw: str, layer_version: str = "", dst_raw: str = "") -> tuple[bool, dict, int]:
    dst = _p(dst_raw) if str(dst_raw or "").strip() else None
    if layer not in LAYERS:
        out = {"ok": False, "code": "layer", "error": f"未知集成节点：{layer}",
               "层节点编号": layer, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, RECEIPT_STEP, "layer",
                                       f"未知集成节点：{layer}", {"error": f"未知集成节点：{layer}"})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 2
    if not receipt_raw:
        return False, {"ok": False, "code": "receipt", "error": "缺 --receipt", "层节点编号": layer}, 2
    p = _p(receipt_raw)
    if not p.is_file():
        detail = [f"层验证回执不在：{p}"]
        out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
               "结论": "退回", "不通过项数": 1, "不通过明细": detail,
               "放行": False, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, RECEIPT_STEP, "receipt", "层验证回执不在",
                                       {"不通过明细": detail})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 1
    err = ""
    rec = None
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        err = str(exc)
    if not isinstance(rec, dict):
        detail = [f"层验证回执不是合法 JSON：{err}"]
        out = {"ok": False, "层节点编号": layer, "层版本": _layer_version(layer),
               "结论": "退回", "不通过项数": 1, "不通过明细": detail,
               "放行": False, "停步层": layer}
        if dst is not None:
            rp, hp = _record_exception(dst, layer, RECEIPT_STEP, "receipt", "层验证回执不是合法 JSON",
                                       {"不通过明细": detail})
            out["集成记录"], out["层记录"] = rp, hp
        return False, out, 1
    missing = [k for k in RECEIPT_FIELDS if k not in rec]
    detail: list[str] = []
    if missing:
        detail.append("层验证回执缺字段：" + "、".join(missing))
    if str(rec.get("层节点编号") or "") != layer:
        detail.append(f"层验证回执层节点编号不符：{rec.get('层节点编号')} 应为 {layer}")
    expected = _layer_version(layer)
    if layer_version and str(layer_version).strip() and str(layer_version).strip() != expected:
        detail.append(f"层版本不符：给出 {layer_version} 应为 {expected}")
    if str(rec.get("层版本") or "") != expected:
        detail.append(f"层验证回执层版本不符：{rec.get('层版本')} 应为 {expected}")
    verdict = str(rec.get("结论") or "").strip()
    if verdict not in ("放行", "退回"):
        detail.append(f"层验证回执结论不合：{verdict}")
    try:
        nbad = int(rec.get("不通过项数", 1))
    except Exception:
        nbad = 1
        detail.append("层验证回执不通过项数不是整数")
    rec_comp = rec.get("构件逐件指纹")
    rec_if = rec.get("层间接口指纹")
    if isinstance(rec_comp, dict) and dst is not None:
        cur = _layer_fps(dst, layer)
        if cur.get("构件逐件指纹") and rec_comp != cur["构件逐件指纹"]:
            detail.append("层验证回执构件逐件指纹与现行本层构件不符")
        if rec_if and cur.get("层间接口指纹") and str(rec_if) != cur["层间接口指纹"]:
            detail.append("层验证回执层间接口指纹与现行不符")
    pass_layer = verdict == "放行" and nbad == 0 and not detail
    if not pass_layer and not detail:
        detail.extend(str(x) for x in (rec.get("不通过明细") or ["层验证退回"]))
    if dst is not None:
        layer_dir = dst / layer
        layer_dir.mkdir(parents=True, exist_ok=True)
        target = layer_dir / RECEIPT_FILE
        if pass_layer or not detail:
            shutil.copyfile(p, target)
        else:
            rec2 = {**rec, "结论": verdict or "退回", "接收不通过明细": detail}
            target.write_text(json.dumps(rec2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out = {"ok": pass_layer, "层节点编号": layer, "层版本": expected,
           "结论": "放行" if pass_layer else "退回",
           "不通过项数": 0 if pass_layer else max(1, nbad), "不通过明细": detail,
           "放行": pass_layer, "沿用": bool(rec.get("沿用来源")),
           "沿用来源": rec.get("沿用来源", "")}
    if not pass_layer:
        out["停步层"] = layer
        if dst is not None:
            rp, hp = _record_exception(dst, layer, RECEIPT_STEP, "receipt", "层验证回执未放行",
                                       {"不通过明细": detail, "结论": verdict or "退回"})
            out["集成记录"], out["层记录"] = rp, hp
    return pass_layer, out, 0 if pass_layer else 1


def _receipt_pass(dst: Path, layer: str) -> bool:
    p = dst / layer / RECEIPT_FILE
    if not p.is_file():
        return False
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return False
    try:
        n = int(r.get("不通过项数", 1))
    except Exception:
        return False
    return (r.get("层节点编号") == layer and r.get("层版本") == _layer_version(layer)
            and r.get("结论") == "放行" and n == 0)


def do_layerwise(raw_manifest: str, dst_raw: str, target: str, version: str = "",
                 confirmer: str = "") -> tuple[bool, dict, int]:
    if target not in LAYER_ORDER:
        return _fail("layer", f"未知集成节点：{target}")
    d, err = _load_manifest(raw_manifest)
    if d is None:
        return _fail("manifest", err)
    dst = _p(dst_raw)
    dst.mkdir(parents=True, exist_ok=True)
    plan = LAYER_ORDER[: LAYER_ORDER.index(target) + 1]
    comps_cur = _resolve_components(d, _p(raw_manifest).parent)
    done: list[str] = []
    reused: list[str] = []
    for idx, layer in enumerate(plan):
        if idx > 0:
            prev = plan[idx - 1]
            if not _receipt_pass(dst, prev):
                detail = {"不通过明细": [f"层 {prev}：待层验证回执"], "原因": "待层验证回执"}
                _record_exception(dst, prev, "逐层", "receipt", "待层验证回执", detail)
                return False, {"ok": False, "层节点编号": prev, "停步层": prev,
                               "原因": "待层验证回执", "已完成层": done}, 1
        if _receipt_pass(dst, layer):
            rec_old = _read_json(dst / layer / RECORD_FILE)
            affected = True
            if isinstance(rec_old, dict) and isinstance(rec_old.get("构件逐件指纹"), dict):
                cur = 清单构件指纹(comps_cur, _layer_members(layer))
                affected = (cur != rec_old.get("构件逐件指纹")
                            or str(rec_old.get("层间接口指纹", "")) != _interface_fp(layer))
            if not affected:
                try:
                    rp = dst / layer / RECEIPT_FILE
                    rfp = _sha256_file(rp) if rp.is_file() else ""
                    rno = str((rec_old or {}).get("回执编号", "") or "") or ("%s-%s" % (layer, _layer_version(layer)))
                    rec_new = dict(rec_old or {})
                    rec_new["沿用来源"] = "未触层沿用原回执"
                    rec_new["原回执编号"] = rno
                    rec_new["原回执指纹"] = rfp
                    (dst / layer / RECORD_FILE).write_text(
                        json.dumps(rec_new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except Exception:
                    pass
                reused.append(layer)
                done.append(layer)
                continue
            try:
                (dst / layer / RECEIPT_FILE).unlink()
            except OSError:
                pass
        ok, out, _ = do_receive(raw_manifest, layer, str(dst))
        if not ok:
            return False, {**out, "已完成层": done}, 1
        ok, out, _ = do_assemble(raw_manifest, layer, str(dst))
        if not ok:
            return False, {**out, "已完成层": done}, 1
        ok, out, _ = do_verify(raw_manifest, layer, str(dst))
        if not ok:
            return False, {**out, "已完成层": done}, 1
        out_path = dst / layer / LIST_FILE
        ver = str(version or "").strip() or _layer_version(layer)
        ok, out, _ = do_version_list(raw_manifest, layer, ver, str(out_path), confirmer, str(dst))
        if not ok:
            return False, {**out, "已完成层": done}, 1
        done.append(layer)
    waiting = "" if _receipt_pass(dst, target) else target
    return True, {"ok": True, "已完成层": done, "待回执层": waiting, "沿用层": reused}, 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-集成核对.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("接收")
    p.add_argument("--manifest", required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--dst", default="")
    p = sub.add_parser("集成")
    p.add_argument("--manifest", required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--dst", required=True)
    p = sub.add_parser("核对")
    p.add_argument("--manifest", required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--dst", required=True)
    p = sub.add_parser("待发布清单")
    p.add_argument("--manifest", required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--confirmer", default="")
    p.add_argument("--dst", default="")
    p.add_argument("--confirm-record", default="")
    p.add_argument("--answer", default="")
    p.add_argument("--confirm-id", default="")
    p.add_argument("--result-fp", default="")
    p.add_argument("--problem-record", default="")
    p = sub.add_parser("回执")
    p.add_argument("--layer", required=True)
    p.add_argument("--receipt", required=True)
    p.add_argument("--layer-version", default="")
    p.add_argument("--dst", default="")
    p = sub.add_parser("逐层")
    p.add_argument("--manifest", required=True)
    p.add_argument("--dst", required=True)
    p.add_argument("--to", required=True)
    p.add_argument("--version", default="")
    p.add_argument("--confirmer", default="")
    args = ap.parse_args(argv)
    if args.cmd == "接收":
        _, out, code = do_receive(args.manifest, args.layer, args.dst)
    elif args.cmd == "集成":
        _, out, code = do_assemble(args.manifest, args.layer, args.dst)
    elif args.cmd == "核对":
        _, out, code = do_verify(args.manifest, args.layer, args.dst)
    elif args.cmd == "待发布清单":
        _, out, code = do_version_list(args.manifest, args.layer, args.version, args.out,
                                       args.confirmer, args.dst, args.confirm_record,
                                       args.answer, args.confirm_id, args.result_fp,
                                       args.problem_record)
    elif args.cmd == "回执":
        _, out, code = do_receipt(args.layer, args.receipt, args.layer_version, args.dst)
    else:
        _, out, code = do_layerwise(args.manifest, args.dst, args.to, args.version, args.confirmer)
    print(json.dumps(out, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
