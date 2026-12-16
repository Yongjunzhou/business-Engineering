#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门禁与红牌：批次通行与整批作废。\n\n用法：\n    python 10-门禁红牌.py 批次 --task-root <任务根> --batch <批次> [--manifest 步清单.json] [--mode strict|legacy]\n    python 10-门禁红牌.py 红牌 issue|list|close|gate --task-root <根> ...
    close 须 --id、--confirmer 与 --answer；无实名记录的闭牌不登记。"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import uuid
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, Ledger, ensure_utf8, find_task_root, load_profile,
    new_run_id,
)


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令[name]()


# -------------------------------------------------------- -------- 批次

def manifest_steps(root: Path, manifest: str, profile: dict) -> list[str]:
    if manifest:
        data = json.loads(Path(manifest).read_text(encoding="utf-8"))
        return [str(x.get("id")) if isinstance(x, dict) else str(x)
                for x in data.get("steps", [])]

    cfg = profile.get("manifest", {})
    table = root / cfg.get("file", "执行总表.md")
    if table.is_file():
        steps = []
        pattern = cfg.get("step_regex", r"\|\s*第\d+关\s*\|\s*([0-9]+\.[0-9]+)\s*\|")
        for line in table.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(pattern, line)
            if m:
                steps.append(m.group(1))
        if steps:
            return sorted(set(steps), key=lambda s: [int(x) for x in s.split(".")])

    skip = {"临时", "清单", "10-入口", "90-停点清单",
            "50-监视机制改进", "00-开工"}
    paths = [p for p in root.rglob(profile["steps"]["discover"])
             if not (set(p.relative_to(root).parts) & skip)]
    return sorted({
        p.parent.name for p in paths
    }, key=lambda s: [int(x) for x in s.split(".")] if re.match(r"^\d+\.\d+$", s) else [999])


def step_pass(records: list[dict], step: str, roles: set[str]) -> str | None:
    for r in reversed(records):
        if r.get("role") not in roles:
            continue
        info = (r.get("steps") or {}).get(step)
        if info and info.get("pass"):
            return r.get("run_id")
    return None


def open_deviations(root: Path) -> list[dict]:
    p = root / "偏差登记.jsonl"
    if not p.is_file():
        return []
    opens = {}
    closed = set()
    for rec in Ledger(p).load():
        if rec.get("event") == "open":
            opens[str(rec.get("id"))] = rec
        elif rec.get("event") == "close":
            closed.add(str(rec.get("id")))
    return [r for i, r in opens.items() if i not in closed]


def deviation_problems(devs: list[dict]) -> list[tuple[str, str]]:
    out = []
    today = date.today()
    for d in devs:
        if not (d.get("confirmer") and d.get("expires") and d.get("close_when")):
            out.append(("偏差", f"偏差 {d.get('id')} 缺确认人、到期或关闭判据"))
            continue
        try:
            exp = date.fromisoformat(str(d.get("expires")))
        except ValueError:
            out.append(("偏差", f"偏差 {d.get('id')} 到期日写法不合：{d.get('expires')}"))
            continue
        if exp < today:
            out.append(("偏差", f"偏差 {d.get('id')} 已过期未闭（到期 {d.get('expires')}）"))
    return out


def waived(problem: tuple[str, str], devs: list[dict]) -> dict | None:
    rule, text = problem
    for d in devs:
        if str(d.get("rule")) != rule:
            continue
        scope = str(d.get("scope") or "")
        if scope in ("全部", "全批", "batch") or (scope and scope in text):
            return d
    return None


def 批次_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    args = ap.parse_args()

    profile = load_profile(args.profile)

    root = Path(args.task_root).resolve()
    if not root.is_dir():
        root = find_task_root(root)

    steps = manifest_steps(root, args.manifest, profile)
    if not steps:
        print("找不到步清单")
        return 2

    records = Ledger(root / "五查运行台账.jsonl").load()
    errors = Ledger(root / "五查运行台账.jsonl").verify()
    problems: list[str] = []
    rows = []

    for s in steps:
        sid = s.get("id") if isinstance(s, dict) else s
        w = step_pass(records, sid, {"writer", "auto"})
        r = step_pass(records, sid, {"reviewer"})
        rows.append((sid, w or "—", r or "—"))
        if not w:
            problems.append(("主笔五查", f"{sid} 无主笔五查通过记录"))
        if not r:
            problems.append(("独立审查", f"{sid} 无独立审查通过记录"))

    if errors:
        problems.append(("运行台账", f"运行台账哈希链断开 {len(errors)} 处"))

    stop_p = root / "停点台账.jsonl"
    if stop_p.is_file():
        serr = Ledger(stop_p).verify()
        if serr:
            problems.append(("停点台账", f"停点台账哈希链断开 {len(serr)} 处"))

    red = Ledger(root / "红牌台账.jsonl")
    issued = {x["card_id"]: x for x in red.load() if x.get("event") == "issue"}
    closed = {x["card_id"] for x in red.load() if x.get("event") == "close"}
    open_cards = [x for cid, x in issued.items() if cid not in closed]
    if open_cards:
        problems.append(("红牌", f"有未闭合红牌 {len(open_cards)} 张"))

    samples = root / "抽检单" / "抽检名单.md"
    ledger = root / "人工抽检台账.md"
    if args.mode == "strict":
        if not samples.is_file():
            problems.append(("抽检", "未出抽检名单"))
        elif not ledger.is_file():
            problems.append(("抽检", "抽检名单在，人工抽检台账不在"))
        else:
            text = ledger.read_text(encoding="utf-8", errors="replace")
            if "不过" in text:
                problems.append(("抽检", "人工抽检有「不过」"))

    state_p = root / "批次状态.json"
    required = False
    if state_p.is_file():
        try:
            required = bool(json.loads(state_p.read_text(encoding="utf-8"))
                            .get("semantic_review_required"))
        except Exception:
            pass
    receipts = sorted(root.rglob("*语义审查回执.md"))
    if required and not receipts:
        problems.append(("语义审查", "要求语义审查，但没有回执"))
    checker = TOOL_DIR / "01-工作脚本" / "05-现行命令" / "08-审查抽检.py"
    for rp in receipts:
        rr = subprocess.run(
            [sys.executable, str(checker), "回执核对", str(rp), "--task-root", str(root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        if rr.returncode != 0:
            problems.append(("语义审查", f"语义审查回执未过：{rp.relative_to(root)}"))

    rule = TOOL_DIR / "01-工作脚本" / "05-现行命令" / "09-收口维护.py"
    if rule.is_file():
        rr = subprocess.run(
            [sys.executable, str(rule), "规则对账"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        if rr.returncode != 0:
            fails = [x for x in (rr.stdout or "").splitlines() if "[FAIL]" in x]
            problems.append(("规则模型", "规则模型未闭合：" + ("；".join(fails[:5]) or "见 60 号输出")))

    trace = TOOL_DIR / "01-工作脚本" / "05-现行命令" / "09-收口维护.py"
    if trace.is_file():
        rr = subprocess.run(
            [sys.executable, str(trace), "追溯核对", "核对"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        if rr.returncode != 0:
            fails = [x for x in (rr.stdout or "").splitlines() if "[FAIL]" in x]
            problems.append(("追溯锚", "追溯边表未闭合：" + ("；".join(fails[:5]) or "见 64 号输出")))

    devs = open_deviations(root)
    kept = []
    for prob in problems:
        hit = waived(prob, devs)
        if hit:
            print(f"  按偏差 {hit.get('id')} 放行：{prob[1]}")
        else:
            kept.append(prob)
    kept.extend(deviation_problems(devs))
    problems = kept
    if problems:
        print("门禁未通过：")
        for _, p in problems:
            print("  - " + p)
        return 1

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    body = [
        f"# 批次通行证",
        "",
        f"批次 {args.batch}｜步数 {len(steps)}｜通过时间 {now}｜模式 {args.mode}",
        "",
        "| 步 | 主笔 run | 审查 run |",
        "|---|---|---|",
    ]
    body += [f"| {s} | {w} | {r} |" for s, w, r in rows]
    (root / "通行证.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"门禁通过，通行证 {root / '通行证.md'}")
    return 0


# -------------------------------------------------------- -------- 红牌

def ledger(task_root: Path) -> Ledger:
    return Ledger(task_root / "红牌台账.jsonl")


def open_cards(task_root: Path) -> list[dict]:
    rows = ledger(task_root).load()
    issued = {r["card_id"]: r for r in rows if r.get("event") == "issue"}
    closed = {r["card_id"] for r in rows if r.get("event") == "close"}
    return [r for cid, r in issued.items() if cid not in closed]


def 红牌_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["issue", "list", "close", "gate"])
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", default="")
    ap.add_argument("--trigger", default="")
    ap.add_argument("--evidence", default="")
    ap.add_argument("--scope", default="")
    ap.add_argument("--root-cause", dest="root_cause", default="")
    ap.add_argument("--upgrade", default="")
    ap.add_argument("--id", dest="card_id", default="")
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--answer", default="")
    ap.add_argument("--nonce", default="")
    args = ap.parse_args()

    root = Path(args.task_root).resolve()
    led = ledger(root)

    if args.action == "issue":
        card_id = new_run_id()
        led.append({
            "event": "issue",
            "card_id": card_id,
            "batch": args.batch,
            "trigger": args.trigger,
            "evidence": args.evidence,
            "scope": args.scope,
            "root_cause": args.root_cause,
            "upgrade": args.upgrade,
            "ts": datetime.now().isoformat(timespec="seconds"),
        })
        print(f"已开红牌 {card_id}；批次 {args.batch} 整批作废")
        return 0

    if args.action == "list":
        cards = open_cards(root)
        if not cards:
            print("无未闭合红牌")
            return 0
        for c in cards:
            print(f"{c['card_id']}  {c.get('trigger')}  {c.get('batch')}  "
                  f"{c.get('evidence')}")
        return 0

    if args.action == "close":
        if not args.card_id:
            print("缺 --id")
            return 2
        if not (args.confirmer.strip() and args.answer.strip()):
            print("闭牌须 --confirmer 与 --answer；无实名记录的闭牌不登记")
            return 2
        led.append({
            "event": "close",
            "card_id": args.card_id,
            "confirmer": args.confirmer.strip(),
            "answer": args.answer.strip(),
            "nonce": args.nonce.strip() or uuid.uuid4().hex[:8],
            "ts": datetime.now().isoformat(timespec="seconds"),
        })
        print(f"已闭合 {args.card_id}；确认人 {args.confirmer.strip()}；"
              "重跑须换代理并先过毒样")
        return 0

    # gate
    cards = open_cards(root)
    if cards:
        print(f"有未闭合红牌 {len(cards)} 张，拒绝通行：")
        for c in cards:
            print(f"  {c['card_id']} {c.get('trigger')} {c.get('evidence')}")
        return 1
    print("无未闭合红牌")
    return 0

子命令 = {
    "批次": 批次_main,
    "红牌": 红牌_main,
}


if __name__ == "__main__":
    sys.exit(main())
# F3 写入保护与台账：2026-12-14 定稿
