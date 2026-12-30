#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""授权引擎：授权申请、确认人裁定登记、权限更新与授权事件台账。

子命令：
    申请      登记受理编号、申请人、事项、授权范围与期限；材料不全退 2
    裁定      确认人实名裁定同意或拒绝，写授权事件台账八字段；未实名拦下
    核查      核受控操作是否有有效授权：未授权、过期或越权写入一律拦截
    台账      列授权事件台账并核八字段齐全

命令入口为 02-授权管理.py；新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ROOT, ensure_utf8  # noqa: E402

LEDGER_NAME = "授权事件台账.jsonl"
APPLY_NAME = "授权申请.jsonl"
PERM_NAME = "权限.json"
DISPOSE_NAME = "授权处置记录.jsonl"
FIELDS = ("受理编号", "申请人", "事项", "裁定", "授权范围", "期限", "确认人", "日期")
BAD_CONFIRMERS = ("", "确认人", "待", "无", "AI", "主笔", "模型", "助手", "作者", "自查", "自动")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _today() -> str:
    return date.today().isoformat()


def _p(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _append_jsonl(p: Path, rec: dict) -> None:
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


def _dispose(base: Path, code: str, detail: str) -> None:
    _append_jsonl(base / DISPOSE_NAME, {"event": "dispose", "code": code, "detail": detail, "ts": _now()})


def cmd_apply(args) -> int:
    base = _p(args.ledger_dir)
    req = {"受理编号": str(args.id or "").strip(), "申请人": str(args.applicant or "").strip(),
           "事项": str(args.matter or "").strip(), "授权范围": str(args.scope or "").strip(),
           "期限": str(args.until or "").strip()}
    missing = [k for k, v in req.items() if not v]
    if missing:
        _dispose(base, "apply_incomplete", "申请材料不全：" + "、".join(missing))
        print(json.dumps({"ok": False, "code": "apply_incomplete", "error": "申请材料不全：" + "、".join(missing)}, ensure_ascii=False))
        return 2
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", req["期限"]):
        _dispose(base, "bad_date", f"期限格式不合：{req['期限']}")
        print(json.dumps({"ok": False, "code": "bad_date", "error": "期限须为 YYYY-MM-DD"}, ensure_ascii=False))
        return 2
    rec = {**req, "裁定": "待裁定", "确认人": "", "日期": "", "申请时刻": _now()}
    _append_jsonl(base / APPLY_NAME, rec)
    print(json.dumps({"ok": True, "受理编号": req["受理编号"], "状态": "待裁定"}, ensure_ascii=False))
    return 0


def _is_real_confirmer(name: str) -> bool:
    n = str(name or "").strip()
    if n in BAD_CONFIRMERS:
        return False
    return not any(x and x in n for x in BAD_CONFIRMERS if len(x) > 1)


def cmd_decide(args) -> int:
    base = _p(args.ledger_dir)
    aid = str(args.id or "").strip()
    decision = str(args.decision or "").strip()
    confirmer = str(args.confirmer or "").strip()
    if not aid or not decision:
        print("裁定须 --id 与 --decision")
        return 2
    if decision not in ("同意", "拒绝"):
        print("裁定只写同意或拒绝")
        return 2
    rows = [r for r in _read_jsonl(base / APPLY_NAME) if str(r.get("受理编号")) == aid]
    if not rows:
        print(f"无受理记录：{aid}")
        return 2
    if not _is_real_confirmer(confirmer):
        _dispose(base, "unreal_confirmer", f"未经实名授权：确认人「{confirmer}」不成立")
        print(json.dumps({"ok": False, "code": "unreal_confirmer", "error": "确认人非实名，拒裁定"}, ensure_ascii=False))
        return 1
    app = rows[-1]
    day = str(args.date or "").strip() or _today()
    ledger = {"受理编号": aid, "申请人": app.get("申请人", ""), "事项": app.get("事项", ""),
              "裁定": decision, "授权范围": app.get("授权范围", ""), "期限": app.get("期限", ""),
              "确认人": confirmer, "日期": day}
    _append_jsonl(base / LEDGER_NAME, ledger)
    if decision == "同意":
        perms = []
        pp = base / PERM_NAME
        if pp.is_file():
            try:
                perms = json.loads(pp.read_text(encoding="utf-8"))
            except Exception:
                perms = []
        if not isinstance(perms, list):
            perms = []
        perms.append({"受理编号": aid, "授权范围": ledger["授权范围"], "期限": ledger["期限"], "确认人": confirmer})
        pp.write_text(json.dumps(perms, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "受理编号": aid, "裁定": "同意"}, ensure_ascii=False))
        return 0
    _dispose(base, "refused", f"确认人拒绝：{aid}")
    print(json.dumps({"ok": False, "code": "refused", "error": "确认人拒绝授权", "受理编号": aid}, ensure_ascii=False))
    return 1


def cmd_check(args) -> int:
    base = _p(args.ledger_dir)
    action = str(args.action or "").strip()
    now = str(args.now or "").strip() or _today()
    if not action:
        print("核查须 --action")
        return 2
    rows = _read_jsonl(base / LEDGER_NAME)
    ok_row = None
    for r in rows:
        if str(r.get("裁定")) != "同意":
            continue
        scope = str(r.get("授权范围") or "")
        parts = [x.strip() for x in re.split(r"[,，、;；]", scope) if x.strip()]
        if action not in parts and scope != action and "*" not in parts:
            continue
        if not _is_real_confirmer(str(r.get("确认人") or "")):
            continue
        if str(r.get("期限") or "") < now:
            _dispose(base, "expired", f"授权过期：{r.get('受理编号')} 期限 {r.get('期限')}")
            continue
        ok_row = r
        break
    if ok_row:
        print(json.dumps({"ok": True, "受理编号": ok_row.get("受理编号"), "确认人": ok_row.get("确认人")}, ensure_ascii=False))
        return 0
    expired = any(str(r.get("裁定")) == "同意" and str(r.get("期限") or "") < now
                  and action in re.split(r"[,，、;；]", str(r.get("授权范围") or "")) for r in rows)
    code = "expired" if expired else "unauthorized"
    detail = "授权过期，受控操作拦截" if expired else f"未经实名授权或越权写入：{action}"
    _dispose(base, code, detail)
    print(json.dumps({"ok": False, "code": code, "error": detail}, ensure_ascii=False))
    return 1


def cmd_ledger(args) -> int:
    base = _p(args.ledger_dir)
    rows = _read_jsonl(base / LEDGER_NAME)
    bad = []
    for i, r in enumerate(rows, 1):
        miss = [f for f in FIELDS if not str(r.get(f) or "").strip()]
        if miss:
            bad.append({"行": i, "缺": miss})
    if bad:
        print(json.dumps({"ok": False, "缺字段": bad}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "行数": len(rows), "字段": list(FIELDS)}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-授权管理.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("申请")
    p.add_argument("--ledger-dir", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--applicant", required=True)
    p.add_argument("--matter", required=True)
    p.add_argument("--scope", required=True)
    p.add_argument("--until", required=True)
    p = sub.add_parser("裁定")
    p.add_argument("--ledger-dir", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--decision", required=True)
    p.add_argument("--confirmer", required=True)
    p.add_argument("--date", default="")
    p = sub.add_parser("核查")
    p.add_argument("--ledger-dir", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--now", default="")
    p = sub.add_parser("台账")
    p.add_argument("--ledger-dir", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "申请":
        return cmd_apply(args)
    if args.cmd == "裁定":
        return cmd_decide(args)
    if args.cmd == "核查":
        return cmd_check(args)
    return cmd_ledger(args)


if __name__ == "__main__":
    sys.exit(main())
