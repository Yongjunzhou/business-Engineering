#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""敏感材料引擎：敏感材料登记、受控存放、授权访问留痕与公开仓库核对。

子命令：
    登记      登记单写五项字段并按受控位置存放；缺失或位置不可达停在当前步
    访问      按 GJ-28 授权事件台账核有效授权，授权访问留痕；无授权拦下
    核对      在给定公开仓库目录扫材料编号与材料名称，命中即拦截回收
    查看      列登记单与访问记录

命令入口为 02-敏感材料.py；新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ROOT, ensure_utf8  # noqa: E402

REG_FIELDS = ("材料编号", "材料名称", "存放位置", "授权范围", "访问记录")
ACCESS_LEDGER = "访问台账.jsonl"
DISPOSE_LEDGER = "敏感材料处置记录.jsonl"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _p(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _load_reg(path: Path) -> dict:
    if not path.is_file():
        return {"items": []}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"items": []}
    if isinstance(d, list):
        return {"items": d}
    if not isinstance(d.get("items"), list):
        d["items"] = []
    return d


def _save_reg(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append(p: Path, rec: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _read_jsonl(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            d = json.loads(s)
            if isinstance(d, dict):
                out.append(d)
        except Exception:
            continue
    return out


def cmd_register(args) -> int:
    reg = _p(args.registry)
    base = reg.parent
    fields = {"材料编号": str(args.id or "").strip(), "材料名称": str(args.name or "").strip(),
              "存放位置": str(args.location or "").strip(), "授权范围": str(args.scope or "").strip()}
    missing = [k for k, v in fields.items() if not v]
    if missing:
        _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "missing_field",
                                        "detail": "登记字段缺：" + "、".join(missing), "ts": _now()})
        print(json.dumps({"ok": False, "code": "missing_field", "error": "登记字段缺：" + "、".join(missing)}, ensure_ascii=False))
        return 2
    loc = _p(fields["存放位置"])
    if not loc.exists():
        _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "location_unreachable",
                                        "detail": f"存放位置不可达：{loc}", "ts": _now()})
        print(json.dumps({"ok": False, "code": "location_unreachable", "error": f"存放位置不可达：{loc}"}, ensure_ascii=False))
        return 1
    if args.controlled_root:
        root = _p(args.controlled_root).resolve()
        try:
            loc.resolve().relative_to(root)
        except Exception:
            _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "uncontrolled_location",
                                            "detail": f"非受控位置：{loc}", "ts": _now()})
            print(json.dumps({"ok": False, "code": "uncontrolled_location", "error": "存放位置不在受控根内"}, ensure_ascii=False))
            return 1
    d = _load_reg(reg)
    item = {**fields, "访问记录": []}
    d["items"] = [x for x in d["items"] if str(x.get("材料编号")) != item["材料编号"]]
    d["items"].append(item)
    _save_reg(reg, d)
    print(json.dumps({"ok": True, "材料编号": item["材料编号"], "受控存放": True}, ensure_ascii=False))
    return 0


def cmd_access(args) -> int:
    reg = _p(args.registry)
    base = reg.parent
    d = _load_reg(reg)
    item = next((x for x in d["items"] if str(x.get("材料编号")) == str(args.id or "").strip()), None)
    if item is None:
        print(f"登记单无此材料：{args.id}")
        return 2
    requester = str(args.requester or "").strip()
    ledger_dir = _p(args.auth_ledger_dir) if args.auth_ledger_dir else None
    ok = False
    auth_ref = ""
    if requester and ledger_dir is not None and str(args.auth_id or "").strip():
        rows = _read_jsonl(ledger_dir / "授权事件台账.jsonl")
        for r in rows:
            if str(r.get("受理编号")) != str(args.auth_id).strip():
                continue
            if str(r.get("裁定")) != "同意":
                continue
            if not str(r.get("确认人") or "").strip():
                continue
            if str(r.get("期限") or "") < str(args.now or date.today().isoformat()):
                continue
            scopes = [x.strip() for x in str(r.get("授权范围") or "").replace("，", ",").split(",") if x.strip()]
            if item["材料编号"] not in scopes and item["材料名称"] not in scopes and "*" not in scopes:
                continue
            ok = True
            auth_ref = str(r.get("受理编号"))
            break
    if not ok:
        _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "unauthorized_access",
                                        "detail": f"无有效授权访问：{requester} 取 {item['材料编号']}", "ts": _now()})
        print(json.dumps({"ok": False, "code": "unauthorized_access", "error": "无有效授权，拒访问"}, ensure_ascii=False))
        return 1
    rec = {"访问人": requester, "时刻": _now(), "授权引证": auth_ref}
    item.setdefault("访问记录", []).append(rec)
    _save_reg(reg, d)
    _append(base / ACCESS_LEDGER, {"event": "access", "材料编号": item["材料编号"], **rec})
    print(json.dumps({"ok": True, "材料编号": item["材料编号"], "授权引证": auth_ref}, ensure_ascii=False))
    return 0


def cmd_check(args) -> int:
    reg = _p(args.registry)
    base = reg.parent
    repo = _p(args.repo)
    if not reg.is_file():
        print(f"登记单不存在：{reg}")
        return 2
    if not repo.is_dir():
        print(f"仓库目录不在：{repo}")
        return 2
    d = _load_reg(reg)
    items = d.get("items") or []
    if not items:
        _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "empty_registry",
                                        "detail": "敏感材料登记单为空，公开仓库核对不可判", "ts": _now()})
        print(json.dumps({"ok": False, "code": "empty_registry", "error": "登记单为空，拒判无残留"}, ensure_ascii=False))
        return 1
    hits: list[str] = []
    for p in sorted(repo.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts or ".git" in p.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            text = ""
        for it in items:
            for token in (str(it.get("材料编号") or ""), str(it.get("材料名称") or "")):
                if token and (token in p.name or token in text):
                    hits.append(f"{p.relative_to(repo).as_posix()} 命中 {token}")
    if hits:
        _append(base / DISPOSE_LEDGER, {"event": "dispose", "code": "public_repo_hit",
                                        "detail": "；".join(hits[:20]), "ts": _now()})
        print(json.dumps({"ok": False, "code": "public_repo_hit", "命中": hits}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "残留": 0, "检查条数": len(items)}, ensure_ascii=False))
    return 0


def cmd_show(args) -> int:
    reg = _p(args.registry)
    if not reg.is_file():
        print(f"登记单不存在：{reg}")
        return 2
    d = _load_reg(reg)
    items = d.get("items") or []
    bad = [it.get("材料编号") for it in items
           if [f for f in REG_FIELDS if f not in it or it.get(f) in ("", None)]]
    print(json.dumps({"条数": len(items), "缺字段": bad, "材料": [it.get("材料编号") for it in items]}, ensure_ascii=False))
    return 0 if not bad else 1


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-敏感材料.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("登记")
    p.add_argument("--registry", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--location", required=True)
    p.add_argument("--scope", required=True)
    p.add_argument("--controlled-root", default="")
    p = sub.add_parser("访问")
    p.add_argument("--registry", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--requester", required=True)
    p.add_argument("--auth-ledger-dir", default="")
    p.add_argument("--auth-id", default="")
    p.add_argument("--now", default="")
    p = sub.add_parser("核对")
    p.add_argument("--registry", required=True)
    p.add_argument("--repo", required=True)
    p = sub.add_parser("查看")
    p.add_argument("--registry", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "登记":
        return cmd_register(args)
    if args.cmd == "访问":
        return cmd_access(args)
    if args.cmd == "核对":
        return cmd_check(args)
    return cmd_show(args)


if __name__ == "__main__":
    sys.exit(main())
