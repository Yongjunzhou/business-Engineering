#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""集成核对引擎：接收构件与接口约定、集成一版工具、核对接口与文件落点、登记待发布版本清单。

子命令：
    接收        核构件清单与接口约定齐全，缺件列清单退 1
    集成        按构件清单把各构件目录装入目标工具目录并写集成记录
    核对        核接口两端构件在册、接口在构件说明中有载、文件落点齐全，不通过项数 0 方过
    待发布清单  登记待发布版本清单（版本号、构件清单、接口核对结论、文件落点、登记日期、确认人）

命令入口为 02-集成核对.py；新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记。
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


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _p(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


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


def _resolve_components(d: dict, base: Path) -> list[dict]:
    out = []
    for c in d.get("components") or []:
        if not isinstance(c, dict):
            continue
        raw_dir = str(c.get("dir") or c.get("文件落点") or c.get("path") or "").strip()
        p = Path(raw_dir)
        if raw_dir and not p.is_absolute():
            cand = base / p
            p = cand if cand.is_dir() else _p(raw_dir)
        out.append({**c, "_dir": p, "id": str(c.get("id") or c.get("构件编号") or "")})
    return out


def _missing_files(comps: list[dict]) -> list[str]:
    missing: list[str] = []
    for c in comps:
        d: Path = c["_dir"]
        cid = c["id"]
        if not d.is_dir():
            missing.append(f"{cid} 目录不在：{d}")
            continue
        files = c.get("files") or []
        if isinstance(files, list) and files:
            for f in files:
                if not (d / str(f)).is_file():
                    missing.append(f"{cid}/{f}")
        elif not any(d.iterdir()):
            missing.append(f"{cid} 目录为空")
    return missing


def _interfaces_problem(d: dict, base: Path, comps: list[dict]) -> list[str]:
    problems: list[str] = []
    ids = {c["id"] for c in comps}
    ifaces = d.get("interfaces") or []
    if not isinstance(ifaces, list) or not ifaces:
        problems.append("接口约定清单为空或非数组")
        return problems
    for it in ifaces:
        if not isinstance(it, dict):
            problems.append("接口条目不是对象")
            continue
        iid = str(it.get("id") or it.get("接口编号") or "").strip()
        frm = str(it.get("from") or "").strip()
        to = str(it.get("to") or "").strip()
        if not iid or not frm or not to:
            problems.append(f"接口条目缺 id、from 或 to：{it}")
            continue
        for end in (frm, to):
            if end and end not in ids and end.startswith("GJ-"):
                problems.append(f"{iid} 一端构件不在册：{end}")
        contract = str(it.get("contract") or it.get("约定事项") or "").strip()
        if not contract:
            problems.append(f"{iid} 缺约定事项")
    return problems


def cmd_receive(args) -> int:
    d, err = _load_manifest(str(args.manifest or ""))
    if d is None:
        print(json.dumps({"ok": False, "code": "manifest", "error": err}, ensure_ascii=False))
        return 2
    base = _p(args.manifest).parent
    comps = _resolve_components(d, base)
    missing = _missing_files(comps)
    probs = _interfaces_problem(d, base, comps)
    if missing or probs:
        print(json.dumps({"ok": False, "step": INTEGRATION_STEPS[0], "缺件": missing, "接口问题": probs}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "构件数": len(comps), "接口数": len(d.get("interfaces") or [])}, ensure_ascii=False))
    return 0


def cmd_assemble(args) -> int:
    d, err = _load_manifest(str(args.manifest or ""))
    if d is None:
        print(json.dumps({"ok": False, "code": "manifest", "error": err}, ensure_ascii=False))
        return 2
    base = _p(args.manifest).parent
    comps = _resolve_components(d, base)
    missing = _missing_files(comps)
    if missing:
        print(json.dumps({"ok": False, "step": INTEGRATION_STEPS[0], "缺件": missing}, ensure_ascii=False))
        return 1
    dst = _p(args.dst)
    dst.mkdir(parents=True, exist_ok=True)
    placed = []
    try:
        for c in comps:
            target = dst / c["id"]
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(c["_dir"], target, ignore=shutil.ignore_patterns("__pycache__"))
            n = sum(1 for p in target.rglob("*") if p.is_file())
            placed.append({"构件编号": c["id"], "落点": f"{c['id']}/", "文件数": n})
    except Exception as exc:
        print(json.dumps({"ok": False, "step": INTEGRATION_STEPS[1], "error": f"集成失败：{exc}"}, ensure_ascii=False))
        return 1
    rec = {"时刻": _now(), "构件数": len(placed), "构件落点": placed, "步骤": list(INTEGRATION_STEPS)}
    (dst / "集成记录.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "构件数": len(placed), "dst": str(dst)}, ensure_ascii=False))
    return 0


def cmd_verify(args) -> int:
    d, err = _load_manifest(str(args.manifest or ""))
    if d is None:
        print(json.dumps({"ok": False, "code": "manifest", "error": err}, ensure_ascii=False))
        return 2
    base = _p(args.manifest).parent
    comps = _resolve_components(d, base)
    missing = _missing_files(comps)
    probs = _interfaces_problem(d, base, comps)
    call_sites: list[str] = []
    for it in d.get("interfaces") or []:
        if not isinstance(it, dict):
            continue
        iid = str(it.get("id") or it.get("接口编号") or "").strip()
        for c in comps:
            desc = c["_dir"] / "00-构件说明.md"
            if not desc.is_file():
                continue
            txt = desc.read_text(encoding="utf-8", errors="ignore")
            if iid and iid in txt:
                call_sites.append(f"{iid}@{c['id']}")
    unlinked = []
    for it in d.get("interfaces") or []:
        if not isinstance(it, dict):
            continue
        iid = str(it.get("id") or it.get("接口编号") or "").strip()
        if iid and not any(s.startswith(iid + "@") for s in call_sites):
            unlinked.append(iid)
    if unlinked:
        probs.append("接口在构件说明无载：" + "、".join(unlinked))
    failed = missing + probs
    if failed:
        print(json.dumps({"ok": False, "step": INTEGRATION_STEPS[2], "不通过项数": len(failed),
                          "不通过明细": failed}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "不通过项数": 0, "接口调用点": sorted(call_sites)}, ensure_ascii=False))
    return 0


def cmd_version_list(args) -> int:
    d, err = _load_manifest(str(args.manifest or ""))
    if d is None:
        print(json.dumps({"ok": False, "code": "manifest", "error": err}, ensure_ascii=False))
        return 2
    base = _p(args.manifest).parent
    comps = _resolve_components(d, base)
    missing = _missing_files(comps) + _interfaces_problem(d, base, comps)
    version = str(args.version or "").strip()
    if not version:
        print("待发布清单须 --version")
        return 2
    outp = _p(args.out)
    items = []
    for c in comps:
        desc = c["_dir"] / "00-构件说明.md"
        fp = _sha256(desc)[:16] if desc.is_file() else ""
        items.append({"构件编号": c["id"], "文件落点": f"{c['id']}/", "说明指纹": fp})
    rec = {
        "版本号": version,
        "构件清单": items,
        "接口核对结论": "通过；不通过项数 0" if not missing else f"不通过；不通过项数 {len(missing)}",
        "接口核对不通过项数": len(missing),
        "登记日期": date.today().isoformat(),
        "确认人": str(getattr(args, "confirmer", "") or "").strip(),
        "时刻": _now(),
    }
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 待发布版本清单", "", "| 栏位 | 内容 |", "|---|---|",
             f"| 版本号 | {rec['版本号']} |",
             f"| 构件数 | {len(items)} |",
             f"| 接口核对结论 | {rec['接口核对结论']} |",
             f"| 登记日期 | {rec['登记日期']} |",
             f"| 确认人 | {rec['确认人']} |"]
    outp.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok = not missing
    print(json.dumps({"ok": ok, "清单": str(outp), "不通过项数": len(missing)}, ensure_ascii=False))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-集成核对.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("接收")
    p.add_argument("--manifest", required=True)
    p = sub.add_parser("集成")
    p.add_argument("--manifest", required=True)
    p.add_argument("--dst", required=True)
    p = sub.add_parser("核对")
    p.add_argument("--manifest", required=True)
    p = sub.add_parser("待发布清单")
    p.add_argument("--manifest", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--confirmer", default="")
    args = ap.parse_args(argv)
    if args.cmd == "接收":
        return cmd_receive(args)
    if args.cmd == "集成":
        return cmd_assemble(args)
    if args.cmd == "核对":
        return cmd_verify(args)
    return cmd_version_list(args)


if __name__ == "__main__":
    sys.exit(main())
