#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收口维护引擎：时间核对、收口五问、提交确认、规则对账、追溯核对、守望核对、门禁红牌、收口清理、收尾核对、改版与回归入口。

命令入口为 09-收口维护.py；本模块由命令分发按命令映射调入。
改版按 DF-53 五步（派生件重出、指纹重算、全量回归、登记更新、交接交付物）办理，全量回归经 IF-39 调 GJ-34 回归入口。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, Ledger, atomic_write_text, clause_anchor, dispatch_main,
    ensure_utf8, find_process_doc, find_task_root, load_profile, new_run_id,
    norm_anchor, open_red_cards_list, parse_tables, read_jsonl, read_text,
    run_process, sha8, sha8_text,
)
from 核查共用 import cells_plain as _cells_plain, col_index as _col_index  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 台账读写  # noqa: E402  # 过程记录与台账取 GJ-20 过程记录格式与台账结构

REPO = Path(__file__).resolve().parents[4]


def _main_门禁红牌() -> int:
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


def _gate_step_dir(root: Path, sid: str) -> Path:
    d = root / sid
    if d.is_dir():
        return d
    for p in root.rglob(sid):
        if p.is_dir():
            return p
    return d


def _has_mod_disposition(step_dir: Path) -> bool:
    if (step_dir / "修改处置表.md").is_file():
        return True
    p = step_dir / "生成说明.md"
    if not p.is_file():
        return False
    text = read_text(p)
    if "修改处置表" not in text:
        return False
    tail = text.split("修改处置表", 1)[1]
    return any(ln.lstrip().startswith("|") and "---" not in ln for ln in tail.splitlines())


def _model4_step_review_problem(step_dir: Path, state: dict) -> str:
    """模型 4.0 独立审查核：认本类审查回执与必改项的修改处置记录，不要求每步 reviewer 五查。"""
    want = [str(x) for x in 公共底座.stage_review_classes(state)]
    if not want:
        return ""
    rec_dir = step_dir / "审查回执"
    receipts = (sorted(rec_dir.glob("*-审核回执.md")) if rec_dir.is_dir()
                else sorted(step_dir.rglob("*审核回执.md")))
    by_cls: dict[str, list[dict]] = {}
    for p in receipts:
        try:
            pr = 公共底座.parse_receipt_text(read_text(p))
        except Exception:
            continue
        cls = str(pr.get("class") or "")
        if cls:
            by_cls.setdefault(cls, []).append(pr)
    probs: list[str] = []
    for cls in want:
        got = by_cls.get(cls) or []
        if not got:
            probs.append(f"{step_dir.name} 无{cls}审核回执")
            continue
        need_disp = any(str(pr.get("conclusion") or "") != "合格"
                        or int(pr.get("must_fix") or 0) > 0 for pr in got)
        if need_disp and not _has_mod_disposition(step_dir):
            probs.append(f"{step_dir.name} {cls}回执有必改项或无合格结论，缺修改处置记录")
    return "；".join(probs)


def 批次_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--mode", choices=["strict"], default="strict")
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

    state_p = root / "批次状态.json"
    _pre_state: dict = {}
    if state_p.is_file():
        try:
            _pre_state = json.loads(state_p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            _pre_state = {}
    model4 = str(_pre_state.get("model_version") or "") == "4.0"

    for s in steps:
        sid = str(s)
        w = step_pass(records, sid, {"writer", "auto"})
        r = step_pass(records, sid, {"reviewer"})
        if not w:
            problems.append(("主笔五查", f"{sid} 无主笔五查通过记录"))
        if model4:
            rprob = _model4_step_review_problem(_gate_step_dir(root, sid), _pre_state)
            if rprob:
                problems.append(("独立审查", rprob))
            rows.append((sid, w or "—", "回执" if not rprob else "—"))
        else:
            rows.append((sid, w or "—", r or "—"))
            if not r:
                problems.append(("独立审查", f"{sid} 无独立审查通过记录"))

    if errors:
        problems.append(("运行台账", f"运行台账哈希链断开 {len(errors)} 处"))

    stop_p = root / "停点台账.jsonl"
    if stop_p.is_file():
        serr = Ledger(stop_p).verify()
        if serr:
            problems.append(("停点台账", f"停点台账哈希链断开 {len(serr)} 处"))

    open_cards = open_red_cards_list(root)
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
            _state = json.loads(state_p.read_text(encoding="utf-8"))
            required = bool(_state.get("semantic_review_required"))
            _fr_state = dict(_state)
            if not Path(str(_fr_state.get("task_root") or "")).is_dir():
                _fr_state["task_root"] = str(root)
            if not Path(str(_fr_state.get("manifest") or "")).is_file():
                cand = Path(args.manifest) if args.manifest else None
                if cand and cand.is_file():
                    _fr_state["manifest"] = str(cand.resolve())
            frp = 公共底座.final_review_problem(_fr_state)
            if frp:
                problems.append(("过程末审核", frp))
        except Exception:
            pass
    receipts = sorted(root.rglob("*语义审查回执.md"))
    if required and not receipts:
        problems.append(("语义审查", "要求语义审查，但没有回执"))
    checker = Path(__file__).resolve().parent.parent / "GJ-17 独立审查子代理提示与规程" / "08-审查抽检.py"
    for rp in receipts:
        cmd = [sys.executable, str(checker), "回执核对", str(rp), "--task-root", str(root)]
        pkey = rp.parent / "语义毒样" / "毒样凭证.json"
        if pkey.is_file():
            cmd += ["--poison-key", str(pkey), "--poison-dir", str(pkey.parent),
                    "--require-poison-key"]
        rr = run_process(cmd, timeout=60)
        if rr.returncode != 0:
            problems.append(("语义审查", f"语义审查回执未过：{rp.relative_to(root)}"))

    rule = Path(__file__).resolve().parent / "09-收口维护.py"
    if rule.is_file():
        rr = run_process([sys.executable, str(rule), "规则对账"], timeout=60)
        if rr.returncode != 0:
            fails = [x for x in (rr.stdout or "").splitlines() if "[FAIL]" in x]
            problems.append(("规则模型", "规则模型未闭合：" + ("；".join(fails[:5]) or "见 规则对账 输出")))

    if rule.is_file():
        rr = run_process(
            [sys.executable, str(rule), "追溯核对", "核对"], timeout=120)
        if rr.returncode != 0:
            fails = [x for x in (rr.stdout or "").splitlines() if "[FAIL]" in x]
            problems.append(("追溯锚", "追溯边表未闭合：" + ("；".join(fails[:5]) or "见 追溯核对 输出")))

    dep_problems = 公共底座.dependency_problems(root)
    if dep_problems:
        problems.append(("依赖核对", "依赖过期或断链：" + "；".join(dep_problems[:5])))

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
    return open_red_cards_list(task_root)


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

WORK = ROOT / ".ai-agent" / "work"
REQUIRED = ("任务根", "删除范围", "件数", "留下指针", "确认人", "确认日期", "答复")
RECORD_NAMES = {"入口.md", "交付说明.md", "F1-R1-审核回执.md", "过程末修改处置表.md",
                "关末审查回执.md", "概念审查记录.md",
                "文字定稿记录.md", "节号同步清单-草稿.md"}


def cells(line: str) -> list[str]:
    return _cells_plain(line)


def read_confirm(path: Path) -> dict:
    data = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if len(c) >= 2 and c[0] in REQUIRED:
            data[c[0]] = c[1]
    return data


def expand(task_root: Path, spec: str) -> list[Path]:
    out = []
    for part in spec.replace("；", ";").replace("、", ";").replace("\n", ";").split(";"):
        part = part.strip().strip("`")
        if not part:
            continue
        if any(ch in part for ch in "*?["):
            out.extend(sorted(task_root.glob(part)))
        else:
            out.append(task_root / part)
    seen = []
    for p in out:
        if p not in seen:
            seen.append(p)
    return seen


def is_tracked(path: Path) -> bool:
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch",
                        str(path.relative_to(ROOT))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0


def link_hits(target: Path, task_root: Path) -> list[str]:
    rel = str(target.relative_to(ROOT)).replace("\\", "/")
    r = subprocess.run(["grep", "-rIl", "--exclude-dir=.git", "--exclude-dir=.ai-agent",
                        rel, str(ROOT)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [x for x in r.stdout.splitlines() if x.strip()]


def _main_收口清理() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--confirm", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--archive", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--allow-linked", action="store_true")
    ap.add_argument("--allow-records", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cpath = Path(args.confirm)
    if not cpath.is_file():
        print(f"确认件不存在：{cpath}")
        return 2
    conf = read_confirm(cpath)
    missing = [k for k in REQUIRED if not conf.get(k)]
    if missing:
        print("确认件缺项：" + "、".join(missing))
        return 1

    task_root = Path(conf["任务根"])
    if not task_root.is_absolute():
        task_root = ROOT / task_root
    task_root = task_root.resolve()
    if not task_root.is_dir() or task_root == WORK or WORK not in task_root.parents:
        print(f"任务根不合法：{task_root}；须在 {WORK} 之下")
        return 1

    if "可以收口" not in conf["答复"] and "同意" not in conf["答复"]:
        print(f"答复未写明可以收口：{conf['答复']}")
        return 1

    targets = expand(task_root, conf["删除范围"])
    problems: list[str] = []
    try:
        want = int(conf["件数"])
    except Exception:
        print(f"件数不是整数：{conf['件数']}")
        return 1
    if len(targets) != want:
        problems.append(f"件数不符：确认 {want}，实际 {len(targets)}")

    rows = []
    for t in targets:
        t = t.resolve()
        if WORK not in t.parents:
            problems.append(f"越界：{t}")
            continue
        if not t.exists():
            problems.append(f"不存在：{t.relative_to(ROOT)}")
            continue
        if is_tracked(t):
            problems.append(f"已入库，不许清：{t.relative_to(ROOT)}")
            continue
        if t.name in RECORD_NAMES and not args.allow_records:
            problems.append(f"记录件，需 --allow-records：{t.name}")
            continue
        hits = link_hits(t, task_root)
        if hits and not args.allow_linked:
            problems.append(f"有引用 {len(hits)} 处：{t.relative_to(ROOT)} → " +
                            "；".join(Path(h).name for h in hits[:3]))
            continue
        if t.is_file():
            n, size = 1, t.stat().st_size
        else:
            files = [x for x in t.rglob("*") if x.is_file()]
            n, size = len(files), sum(x.stat().st_size for x in files)
        rows.append({"path": t, "rel": str(t.relative_to(ROOT)).replace("\\", "/"),
                     "files": n, "bytes": size,
                     "fp": sha8(t) if t.is_file() else ""})

    if problems:
        print("拦截：")
        for p in problems:
            print("  - " + p)
        return 1

    if args.dry_run:
        print("盘点（dry-run，不移动）：")
        print("")
        print("| 序号 | 路径 | 件数 | 字节 | 指纹 |")
        print("|---|---|---|---|---|")
        for i, r in enumerate(rows, 1):
            print(f"| {i} | {r['rel']} | {r['files']} | {r['bytes']} | {r['fp'] or '—'} |")
        print("")
        print(f"合计：{len(rows)} 项，{sum(r['files'] for r in rows)} 件，"
              f"{sum(r['bytes'] for r in rows)} 字节。")
        return 0

    if not args.archive:
        print("执行需要 --archive <归档目录>；本脚本只移动、不直接删除。")
        return 1
    archive_root = Path(args.archive)
    if not archive_root.is_absolute():
        archive_root = ROOT / archive_root
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest_root = archive_root / stamp
    dest_root.mkdir(parents=True, exist_ok=True)

    moved = []
    for r in rows:
        dest = dest_root / Path(r["rel"]).relative_to(".ai-agent")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(r["path"]), str(dest))
        moved.append((r, dest))

    manifest = Path(args.manifest) if args.manifest else dest_root / "删除清单.md"
    lines = ["# 收口清理删除清单", "",
             f"任务根：{task_root}",
             f"确认件：{cpath}",
             f"确认人：{conf['确认人']}",
             f"确认日期：{conf['确认日期']}",
             f"执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             f"归档区：{dest_root}", "",
             "| 序号 | 原路径 | 件数 | 字节 | 指纹 | 归档路径 |",
             "|---|---|---|---|---|---|"]
    for i, (r, dest) in enumerate(moved, 1):
        lines.append(f"| {i} | {r['rel']} | {r['files']} | {r['bytes']} | "
                     f"{r['fp'] or '—'} | {dest} |")
    lines += ["", f"合计：{len(moved)} 项。归档区留一轮，确认无碍后再删。", ""]
    manifest.write_text("\n".join(lines), encoding="utf-8")

    if args.json:
        print(json.dumps({"moved": [r["rel"] for r, _ in moved],
                          "archive": str(dest_root), "manifest": str(manifest)},
                         ensure_ascii=False, indent=1))
    else:
        print(f"已移动 {len(moved)} 项到 {dest_root}")
        print(f"删除清单：{manifest}")
    return 0


TIME_RE = re.compile(
    r"开始\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}(?::\d{2})?)"
    r".*?结束\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}(?::\d{2})?)"
)


def parse_dt(text: str) -> datetime | None:
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def batch_issued(task_root: Path) -> datetime | None:
    """本批次开机时刻；重跑时只看这一刻以后的事件，不把历史批次的读音算进来。"""
    p = task_root / "批次状态.json"
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    return parse_dt(str(d.get("issued_at", "")))


def rework_steps(task_root: Path) -> set[str]:
    """返工段内的步骤：本批是返工批次时，步骤时间线用该步全量事件，不按 issued_at 截断。"""
    p = task_root / "批次状态.json"
    if not p.is_file():
        return set()
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return set()
    return {str(x) for x in (d.get("rework_range") or [])}


def row_times(text: str) -> list[tuple[str, str]]:
    """D-1-3 表内「起止时间」列的时:分[:秒]对，用于核起止与行时间。"""
    out: list[tuple[str, str]] = []
    header = None
    idx = None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            if "起止时间" in cells:
                header, idx = cells, cells.index("起止时间")
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if idx is None or idx >= len(cells):
            continue
        m = re.search(
            r"(\d{1,2}:\d{2}(?::\d{2})?)\s*[–—\-~－]\s*(\d{1,2}:\d{2}(?::\d{2})?)",
            cells[idx])
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def mtime(p: Path) -> datetime:
    return datetime.fromtimestamp(p.stat().st_mtime)


PROCESS_STEPS = (
    "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8", "1.9",
    "2.1", "2.2", "2.3", "2.4", "2.5", "2.6",
    "3.1", "3.2", "3.3", "3.4", "3.5",
)


def draft_guard(task_root: Path) -> list[str]:
    """草案早于第一至第三关产出，按先斩后奏报；4.4 之前不该有正文草案。"""
    drafts = [
        p for p in task_root.rglob("*草案*.md")
        if "归档" not in p.parts and "_archive" not in p.parts
    ]
    if not drafts:
        return []
    times: list[float] = []
    for name in PROCESS_STEPS:
        d = task_root / name
        if d.is_dir():
            times.extend(p.stat().st_mtime for p in d.rglob("*.md"))
    if not times:
        return []
    latest = max(times)
    out = []
    for p in drafts:
        if p.stat().st_mtime < latest:
            out.append(
                f"草案早于工序产出：{p.name} {mtime(p):%H:%M} < 工序最晚 "
                f"{datetime.fromtimestamp(latest):%H:%M}")
    return out


def ledger_times(task_root: Path, step: str) -> list[datetime]:
    p = task_root / "五查运行台账.jsonl"
    out = []
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        rec_step = str(rec.get("step", ""))
        run_steps = rec.get("steps") if isinstance(rec.get("steps"), dict) else {}
        if (rec_step != step
                and step not in run_steps
                and str(rec.get("step_dir", "")).rstrip("/\\").split("/")[-1] != step):
            continue
        for key in ("ts", "at", "time"):
            if rec.get(key):
                dt = parse_dt(str(rec[key]))
                if dt:
                    out.append(dt)
                    break
    return sorted(out)



def ledger_field_fails(task_root: Path, cutoff=None) -> list[str]:
    """五查运行台账每条须有 run_id、command 与 exit；卡事件不核。

    cutoff 非空时只看本批开始之后的记录，历史批次事件不追认。
    null 与字符串 None、null 都按缺值算；非卡记录缺 run_id 也报，不静默跳过。
    """
    p = task_root / "五查运行台账.jsonl"
    if not p.is_file():
        return ["缺五查运行台账，运行字段无法核"]
    out: list[str] = []
    n = 0
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "card":
            continue
        if cutoff is not None:
            dt = parse_dt(str(rec.get("ts", "")))
            if dt and dt < cutoff:
                continue
        n += 1
        bad = [k for k in ("run_id", "command", "exit")
               if rec.get(k) is None
               or str(rec.get(k)).strip().lower() in ("", "none", "null")]
        if bad:
            out.append(f"运行台账第 {n} 条缺 {'、'.join(bad)}")
    if n == 0:
        out.append("运行台账没有本批五查运行记录")
    return out


def _main_时间核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--now", default="")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--reader-events", action="store_true")
    ap.add_argument("--require-events", action="store_true")
    ap.add_argument("--tolerance-minutes", type=int, default=10)
    ap.add_argument("--all-events", action="store_true",
                    help="跨批重查：不按本批 issued_at 截断事件")
    ap.add_argument("--require-ledger-fields", action="store_true",
                    help="核五查运行台账每条有 run_id、command 与 exit")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    step = step_dir.name
    now = parse_dt(args.now) if args.now else datetime.now()
    issued = batch_issued(task_root)
    # 返工段内的步骤按全量事件核：批次重发只重置新步的时间原点，不改已做步骤的历程。
    cutoff = None if (args.all_events or step in rework_steps(task_root)) else issued
    if now is None:
        print("--now 解析不了")
        return 2

    # 模型 4.0 时序核对：无 D-1-3 过程件，改核取证事件时序
    try:
        st40 = json.loads((task_root / "批次状态.json").read_text(encoding="utf-8"))
    except Exception:
        st40 = {}
    if (str(st40.get("model_version") or "") == "4.0"
            and not find_process_doc(step_dir, "D-1-3", step).is_file()):
        import 检测补位
        probs = 检测补位.timing_problems(task_root, step, now=now)
        for line in probs:
            print(f"[FAIL] {line}")
        if probs:
            return 1
        print(f"[PASS] 4.0 时序核对通过：{step}")
        return 0

    out: list[str] = []
    result = find_process_doc(step_dir, "D-1-3", step)
    if not result.is_file():
        print(f"缺执行结果记录：{result}")
        return 2
    m = TIME_RE.search(result.read_text(encoding="utf-8", errors="replace"))
    if not m:
        print("D-1-3 找不到起止时间")
        return 2
    start, end = parse_dt(m.group(1)), parse_dt(m.group(2))
    if not start or not end:
        print("D-1-3 起止时间解析不了")
        return 2
    if start >= end:
        out.append(f"起止时间倒置：{start} 至 {end}")
    for label, dt in (("开始", start), ("结束", end)):
        if dt > now + timedelta(seconds=60):
            out.append(f"{label}时间在未来：{dt:%Y-%m-%d %H:%M}，现在 {now:%Y-%m-%d %H:%M}")

    rows = row_times(result.read_text(encoding="utf-8", errors="replace"))
    if rows:
        day = start.strftime("%Y-%m-%d")
        row_starts = [parse_dt(f"{day} {a}") for a, _ in rows]
        row_ends = [parse_dt(f"{day} {b}") for _, b in rows]
        row_starts = [t for t in row_starts if t]
        row_ends = [t for t in row_ends if t]
        if row_starts and start > min(row_starts) + timedelta(minutes=2):
            out.append(
                f"开始晚于首行起：记录 {start:%H:%M}，首行 {min(row_starts):%H:%M}")
        if row_ends and end < max(row_ends) - timedelta(minutes=2):
            out.append(
                f"结束早于末行止：记录 {end:%H:%M}，末行 {max(row_ends):%H:%M}")

    if args.reader_events:
        led = task_root / "子代理台账.jsonl"
        starts, dones = [], []
        if led.is_file():
            for line in led.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if str(rec.get("step", "")) != step:
                    continue
                dt = parse_dt(str(rec.get("ts", "")))
                if not dt or (cutoff and dt < cutoff):
                    continue
                if rec.get("event") == "start":
                    starts.append(dt)
                elif rec.get("event") in ("done", "finish"):
                    dones.append(dt)
        if not starts or not dones:
            out.append("读者试读缺子代理 start/done 事件")
        else:
            first, last = min(starts), max(dones)
            tol = timedelta(minutes=args.tolerance_minutes)
            if abs((start - first).total_seconds()) > tol.total_seconds():
                out.append(f"开始时间与子代理 start 不符：记录 {start:%H:%M}，事件 {first:%H:%M}")
            if abs((end - last).total_seconds()) > tol.total_seconds():
                out.append(f"结束时间与子代理 done 不符：记录 {end:%H:%M}，事件 {last:%H:%M}")
        if out:
            for line in out:
                print(f"[FAIL] {line}")
            return 1
        print(f"[PASS] 读者时间绑子代理事件：{step} {start:%H:%M} 至 {end:%H:%M}")
        return 0

    if not args.pilot:
        files = sorted(step_dir.glob("D-1-*.md")) + sorted(step_dir.glob(f"{step}-产出.md"))
        for p in files:
            if mtime(p) > now + timedelta(seconds=60):
                out.append(f"mtime 在未来：{p.name} {mtime(p):%Y-%m-%d %H:%M}")

        src = next((p for p in files if p.name.startswith("D-1-1")), None)
        res = result
        aud = next((p for p in files if p.name.startswith("D-1-4")), None)
        if src and res and mtime(src) > mtime(res):
            out.append(f"源证 mtime 晚于结果：{src.name} {mtime(src):%H:%M} > {res.name} {mtime(res):%H:%M}")
        if res and aud and mtime(aud) < mtime(res):
            out.append(f"审核件 mtime 早于结果：{aud.name} {mtime(aud):%H:%M} < {res.name} {mtime(res):%H:%M}")

        ledger = ledger_times(task_root, step)
        if ledger:
            last = ledger[-1]
            if start > last + timedelta(minutes=10):
                out.append(f"记录开始晚于台账：开始 {start:%H:%M}，台账最后 {last:%H:%M}")
            if end > last + timedelta(minutes=10):
                out.append(f"记录结束晚于台账：结束 {end:%H:%M}，台账最后 {last:%H:%M}")

    ev_path = task_root / "取证事件.jsonl"
    reads, pubs = [], []
    read_by_id: dict[str, dict] = {}
    basis_pubs: list[dict] = []
    if ev_path.is_file():
        for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if str(rec.get("step", "")) != step:
                continue
            dt = parse_dt(str(rec.get("ts", "")))
            if not dt or (cutoff and dt < cutoff):
                continue
            if rec.get("event") == "read":
                reads.append(dt)
                if rec.get("read_id"):
                    read_by_id[str(rec["read_id"])] = rec
            elif rec.get("event") == "publish":
                pubs.append(dt)
                if rec.get("read_basis"):
                    basis_pubs.append(rec)
    for rec in basis_pubs:
        pub_t = parse_dt(str(rec.get("ts", "")))
        basis = rec.get("read_basis") or {}
        for rid in basis.get("read_ids") or []:
            rr = read_by_id.get(str(rid))
            if not rr:
                out.append(f"内容发布所依据的 read_id 不在台账：{rid}")
                continue
            rt = parse_dt(str(rr.get("ts", "")))
            if pub_t and rt and rt > pub_t:
                out.append(f"内容发布早于所依据的读事件：{rid} "
                           f"{rt:%H:%M:%S} > {pub_t:%H:%M:%S}")
    tol = timedelta(minutes=args.tolerance_minutes)
    if reads and pubs:
        first_read, last_pub = min(reads), max(pubs)
        if abs((start - first_read).total_seconds()) > tol.total_seconds():
            out.append(f"开始时间与首条读事件不符：记录 {start:%H:%M}，事件 {first_read:%H:%M}")
        if abs((end - last_pub).total_seconds()) > tol.total_seconds():
            out.append(f"结束时间与最后发布事件不符：记录 {end:%H:%M}，事件 {last_pub:%H:%M}")
    elif args.require_events:
        out.append("缺本步读/发布事件，时间无法与取证台账对齐")
    else:
        print("[WARN] 缺本步读/发布事件，时间未与台账绑定")

    out.extend(draft_guard(task_root))
    if args.require_ledger_fields:
        out.extend(ledger_field_fails(task_root, cutoff))

    if out:
        for line in out:
            print(f"[FAIL] {line}")
        return 1
    print(f"[PASS] 时间三处同源：{step} {start:%H:%M} 至 {end:%H:%M}")
    return 0





ORDER = "答复时刻"
BAD = ("待确认", "待答", "未答", "待定")


def col(header, name):
    return _col_index(header, name)


def locate(cell, step, root):
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", cell)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", cell)
    if not m:
        return f"证据不可解析：{cell}"
    path_s, line = m.group(1), int(m.group(2))
    cands = [step / path_s, root / path_s]
    for c in cands:
        if c.is_file():
            n = len(read_text(c).splitlines())
            if 1 <= line <= n:
                return ""
            return f"证据行号越界：{path_s}:{line}"
    return f"证据打不开：{path_s}"


def _main_收口五问() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()

    p = Path(args.result)
    if not p.is_file():
        print(f"结果件不存在：{p}")
        return 2
    step = p.parent
    root = Path(args.task_root) if args.task_root else step.parent
    tables = parse_tables(read_text(p))
    fails: list[str] = []

    def _is_five(tb):
        return ("问项" in tb["header"]
                and any(k in tb["header"] for k in ("答案", "答复")))
    five = next((t for t in tables if _is_five(t)), None)
    if five is None:
        alt = step / "交付说明.md"
        if alt.is_file() and alt.resolve() != p.resolve():
            alt_tables = parse_tables(read_text(alt))
            five = next((t for t in alt_tables if _is_five(t)), None)
    if five is None:
        fails.append("缺五问表：表头须含问项、答案、证据")
    else:
        if len(five["rows"]) < 5:
            fails.append(f"五问表不足五行：{len(five['rows'])} 行")
        i_a = col(five["header"], "答案")
        if i_a < 0:
            i_a = col(five["header"], "答复")
        i_e = col(five["header"], "证据")
        if i_e < 0:
            i_e = col(five["header"], "依据")
        for _, cells in five["rows"]:
            ans = cells[i_a].strip() if 0 <= i_a < len(cells) else ""
            ev = cells[i_e].strip() if 0 <= i_e < len(cells) else ""
            if not ans:
                fails.append("五问有一行答案为空")
            elif any(b in ans for b in BAD):
                fails.append(f"五问答案未落实：{ans}")
            if not ev:
                fails.append("五问有一行缺证据")
            else:
                msg = locate(ev, step, root)
                if msg:
                    fails.append(msg)

    confs = sorted(step.glob("收口确认*.md"))
    answers = []
    if not confs:
        fails.append("缺收口确认件")
    for c in confs:
        data = {}
        for line in read_text(c).splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and (cells[0] in REQUIRED or cells[0] == ORDER):
                data[cells[0]] = cells[1]
        miss = [k for k in REQUIRED if not data.get(k)]
        if miss:
            fails.append(f"{c.name} 缺项：" + "、".join(miss))
        answer = data.get("答复", "")
        if answer and "可以收口" not in answer and "同意" not in answer:
            fails.append(f"{c.name} 答复未写明可以收口：{answer}")
        at = data.get(ORDER, "")
        if not at:
            fails.append(f"{c.name} 缺答复时刻")
        else:
            if "补记" in at:
                print(f"[WARN] {c.name} 答复时刻为补记：{at}")
            m = re.search(r"(\d{1,2}):(\d{2})", at)
            if m:
                try:
                    answers.append(datetime.fromisoformat(
                        f"{data.get('确认日期')} {m.group(1)}:{m.group(2)}"))
                except ValueError:
                    pass

    # 删除次序：归档目录时间戳不早于答复时刻
    arch = root.parent / "归档"
    stamps = []
    if arch.is_dir():
        for d in arch.iterdir():
            if d.is_dir() and re.fullmatch(r"\d{8}-\d{6}", d.name):
                try:
                    stamps.append(datetime.strptime(d.name, "%Y%m%d-%H%M%S"))
                except ValueError:
                    pass
    if stamps and answers:
        first = min(stamps)
        for when in answers:
            if when and when > first:
                fails.append(f"删除早于答复：归档 {first:%H:%M:%S} 早于答复 {when:%H:%M:%S}")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"五问 {'有' if five is not None else '无'}，确认件 {len(confs)} 份")
    return 1 if fails else 0





REQUIRED_提交确认 = ("问句", "确认人", "确认日期", "确认时刻", "答复", "提交号")
AFFIRM = ("继续", "可以", "同意", "好", "ok", "okay", "批准")


def _main_提交确认() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()

    p = Path(args.result)
    if not p.is_file():
        print(f"结果件不存在：{p}")
        return 2
    step = p.parent
    root = Path(args.task_root) if args.task_root else step.parent
    conf = step / "提交确认.md"
    fails: list[str] = []

    if not conf.is_file():
        print("[FAIL] 缺提交确认.md")
        return 1
    data = {}
    for line in read_text(conf).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and (cells[0] in REQUIRED_提交确认 or cells[0] == "补记说明"):
            data[cells[0]] = cells[1]
    miss = [k for k in REQUIRED_提交确认 if not data.get(k)]
    if miss:
        fails.append("提交确认缺项：" + "、".join(miss))

    answer = data.get("答复", "")
    if answer and not any(a in answer.lower() for a in AFFIRM):
        fails.append(f"答复未写明肯定：{answer}")

    sha = data.get("提交号", "").strip().strip("`")
    if sha and not re.fullmatch(r"[0-9a-fA-F]{7,40}", sha):
        fails.append(f"提交号不合法：{sha}")
    elif sha:
        r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{sha}^{{commit}}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fails.append(f"提交号在仓里找不到：{sha}")
        else:
            ct = subprocess.run(["git", "-C", str(ROOT), "show", "-s", "--format=%ci", sha],
                                capture_output=True, text=True, encoding="utf-8").stdout.strip()
            try:
                cdt = datetime.fromisoformat(ct.rsplit(" ", 1)[0])
            except Exception:
                cdt = None
            try:
                adt = datetime.fromisoformat(f"{data.get('确认日期')} {data.get('确认时刻')}")
            except Exception:
                adt = None
            if cdt and adt and adt > cdt:
                fails.append(f"确认时刻晚于提交：{adt} > {cdt}")
        if sha not in read_text(p):
            fails.append(f"结果件未记提交号：{sha}")

    fp = hashlib.sha256(p.read_bytes()).hexdigest()[:8]
    ev = root / "确认事件.jsonl"
    hit = False
    if ev.is_file():
        for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if (d.get("event") == "confirm" and str(d.get("step")) == step.name
                    and str(d.get("artifact_fp")) == fp):
                hit = True
                break
    if not hit:
        fails.append(f"缺绑定本步的确认事件：{step.name} {fp}")

    note = data.get("补记说明", "")
    if note:
        print(f"[WARN] 补记：{note}")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"确认件 {conf.name}，提交 {sha or '空'}，事件 {'有' if hit else '无'}")
    return 1 if fails else 0





DEFAULT_REG = path_of("rules.redline")
DEFAULT_GUIDE = Path(path_of("rules.rule_set_dir")) / "05-规则集-检测与组织.md"
DEFAULT_TEMPLATE_REG = path_of("templates.registry")
DEFAULT_MAIN_GUIDE = path_of("excerpts.guide_appendix_d")
STATUS = ("已覆盖", "未覆盖", "停用")


def anchor_of(cells: list[str]) -> str:
    return sha8_text("|".join(norm_anchor(c) for c in cells))


def red_table(text: str):
    for t in parse_tables(text):
        h = t["header"]
        if all(any(c in x for x in h) for c in ("序号", "红线", "判定", "总类")):
            return t
    return None


def rule_no(rule: dict) -> str:
    clause = str((rule.get("source") or {}).get("clause") or "")
    m = re.search(r"/(\d+)$", clause)
    if m:
        return m.group(1)
    return str(rule.get("id") or "").split("-")[-1]


def enforcements(rule: dict) -> list[dict]:
    e = rule.get("enforcement")
    if isinstance(e, dict):
        return [e]
    return list(e or [])


def check_规则对账(reg: dict, guide_text: str, today: date) -> tuple[list[str], dict]:
    rules = list(reg.get("rules") or [])
    manifest = reg.get("samples_manifest") or {}
    fs: list[str] = []
    seen: set[str] = set()
    clauses: dict[str, str] = {}
    covered = deferred = 0

    for r in rules:
        rid = str(r.get("id") or "").strip()
        if not rid:
            fs.append("规则缺 id")
            continue
        if rid in seen:
            fs.append(f"{rid} 标识重复")
        seen.add(rid)
        name = str(r.get("name") or "").strip()
        if not str(r.get("owner") or "").strip():
            fs.append(f"{rid} 缺责任人")
        clause = str((r.get("source") or {}).get("clause") or "").strip()
        if clause:
            if clause in clauses:
                fs.append(f"{rid} 条款与 {clauses[clause]} 重复：{clause}")
            else:
                clauses[clause] = rid
        status = str(r.get("status") or "").strip()
        if status not in STATUS:
            fs.append(f"{rid} 状态「{status}」不在 {'、'.join(STATUS)} 之内")
            continue
        claim = set((r.get("claim") or {}).get("scope") or [])
        ens = enforcements(r)
        have: set[str] = set()
        for e in ens:
            det = str(e.get("detector") or "").strip()
            if not det:
                fs.append(f"{rid} 检测器缺脚本名")
            elif not any(TOOL_DIR.rglob(det.split(":", 1)[0])):
                fs.append(f"{rid} 检测器脚本不存在：{det}")
            if not (e.get("scope") or []):
                fs.append(f"{rid} 检测器「{det}」缺射程")
            else:
                have.update(e.get("scope") or [])
        samples = r.get("samples")
        if not isinstance(samples, dict):
            fs.append(f"{rid} samples 不是对象")
            samples = {}
        pos = samples.get("positive")
        neg = samples.get("negative")
        if pos is not None and not isinstance(pos, list):
            fs.append(f"{rid} 正样不是列表")
        if neg is not None and not isinstance(neg, list):
            fs.append(f"{rid} 负样不是列表")
        pos = pos if isinstance(pos, list) else []
        neg = neg if isinstance(neg, list) else []
        if status == "已覆盖":
            covered += 1
            if not ens:
                fs.append(f"{rid} 已覆盖但缺检测器")
            if not pos:
                fs.append(f"{rid} 已覆盖但缺正样")
            if not neg:
                fs.append(f"{rid} 已覆盖但缺负样")
            over = claim - have
            if over:
                fs.append(f"{rid} 声明射程超出检测射程：{'、'.join(sorted(over))}")
            for s in pos + neg:
                if str(s) not in manifest:
                    fs.append(f"{rid} 样名未登记：{s}")
        elif status == "未覆盖":
            deferred += 1
            d = r.get("deferral") or {}
            for k, label in (("trigger", "触发"), ("owner", "责任人"),
                             ("due", "到期"), ("close_when", "关闭判据")):
                if not str(d.get(k) or "").strip():
                    fs.append(f"{rid} 挂账缺{label}")
            due = str(d.get("due") or "").strip()
            if due:
                try:
                    if date.fromisoformat(due) < today:
                        fs.append(f"{rid} 挂账逾期：{due}")
                except ValueError:
                    fs.append(f"{rid} 挂账到期不是日期：{due}")
            uncovered = set(d.get("uncovered") or [])
            if uncovered - claim:
                fs.append(f"{rid} 挂账 uncovered 不在声明射程内："
                          f"{'、'.join(sorted(uncovered - claim))}")
            miss = (claim - have) - uncovered
            if miss:
                fs.append(f"{rid} 声明射程未被检测也未登记缺口："
                          f"{'、'.join(sorted(miss))}")
        # 停用不核覆盖

    table = red_table(guide_text)
    tclause = str((reg.get("table") or {}).get("clause") or "6/表6-1").strip()
    if table is None:
        fs.append(f"指南里找不到红线表（{tclause}）")
        return fs, {"rules": len(rules), "rows": 0,
                    "covered": covered, "deferred": deferred}
    rows = {str(cells[0]).strip(): cells for _, cells in table["rows"] if cells}
    reds = {rule_no(r): r for r in rules
            if str(r.get("kind")) == "红线"
            and str((r.get("source") or {}).get("clause") or "").startswith(tclause)}
    for no, cells in rows.items():
        r = reds.get(no)
        if not r:
            fs.append(f"红线表第 {no} 行无登记项")
            continue
        name = str(r.get("name") or "").strip()
        if norm_anchor(name) != norm_anchor(str(cells[1])):
            fs.append(f"{r.get('id')} 名称与表行不符：登记「{name}」，表「{cells[1]}」")
        want = anchor_of(cells)
        got = str((r.get("source") or {}).get("anchor") or "").strip()
        if got != want:
            fs.append(f"{r.get('id')} 条款锚失效：登记 {got or '空'}，现行 {want}")
    for no, r in reds.items():
        if no not in rows:
            fs.append(f"{r.get('id')} 有登记无表行")
    return fs, {"rules": len(rules), "rows": len(rows),
                "covered": covered, "deferred": deferred}


def template_registry_check(reg_path: Path, guide_path: Path) -> list[str]:
    """模板登记与 00 号附录 D 同源校验：登记代码须在正本，登记表头须在正本出现。"""
    fs: list[str] = []
    if not reg_path.is_file() or not guide_path.is_file():
        return ["模板登记或 00 号指南不存在"]
    try:
        reg = json.loads(read_text(reg_path))
    except Exception as exc:
        return [f"模板登记读不了：{exc}"]
    guide = read_text(guide_path)
    codes = list(re.finditer(r"模板编号\s+(D-[\d-]+)", guide))
    for item in reg:
        code = str((item or {}).get("template") or "").strip()
        if not code:
            continue
        hit = next((m for m in codes if m.group(1) == code), None)
        if hit is None:
            fs.append(f"{code} 不在 00 号附录 D")
            continue
        nxt = next((m for m in codes if m.start() > hit.start()), None)
        seg = guide[hit.start(): nxt.start() if nxt else len(guide)]
        head_sets = [tuple(x["header"]) for x in parse_tables(seg)]
        for tbl in item.get("tables") or []:
            headers = tuple(tbl.get("headers") or [])
            if headers and not any(all(h in sh for h in headers) for sh in head_sets):
                fs.append(f"{code} 表头与正本不符：{'|'.join(headers)}")
    return fs


def _main_规则对账() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(DEFAULT_REG))
    ap.add_argument("--guide", default=str(DEFAULT_GUIDE))
    ap.add_argument("--template-reg", default=str(DEFAULT_TEMPLATE_REG))
    ap.add_argument("--main-guide", default=str(DEFAULT_MAIN_GUIDE))
    ap.add_argument("--today", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    rp = Path(args.registry)
    gp = Path(args.guide)
    for p, label in ((rp, "登记表"), (gp, "指南")):
        if not p.is_file():
            print(f"{label}不存在：{p}")
            return 2
    try:
        reg = json.loads(read_text(rp))
    except Exception as exc:
        print(f"登记表读不了：{exc}")
        return 2
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
    except ValueError:
        print(f"日期不可解析：{args.today}")
        return 2

    fs, stats = check_规则对账(reg, read_text(gp), today)
    fs += template_registry_check(Path(args.template_reg), Path(args.main_guide))
    print(f"规则对账：规则 {stats['rules']}，表行 {stats['rows']}，"
          f"已覆盖 {stats['covered']}，未覆盖 {stats['deferred']}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  规则模型"
          + ("，有发现" if fs else "，闭合"))
    return 0 if (args.report or not fs) else 1





GUIDE = path_of("excerpts.guide_6_1_6_7")
_M3 = path_of("steplist.general")
MANIFEST = _M3
OUT = path_of("steplist.trace")
TYPE_REG = path_of("types.registry")
RULE_REG = path_of("rules.redline")
SAMPLE_DIR = TOOL_DIR / "30-回归测试" / "03-回归脚本" / "04-规则模型"


def split_outputs(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[；;]", s or "") if x.strip()]


def item_detectors(name: str) -> list[str]:
    if "阅读记录" in name or "读据" in name:
        return ["05-证据核对引擎.py:读据核对", "05-证据核对引擎.py:事实句核对"]
    if "点检表" in name:
        return ["11-承重核对引擎.py:承重件核对", "05-证据核对引擎.py:路径核对"]
    if "读者回执" in name or "终读回执" in name:
        return ["08-审查抽检引擎.py:读者回执"]
    if "审查回执" in name:
        return ["08-审查抽检引擎.py:回执核对"]
    if "标题清单" in name:
        return ["11-承重核对引擎.py:承重件核对"]
    return ["04-五查总跑引擎.py:总跑"]


def load_json(p: Path) -> dict:
    return json.loads(read_text(p))


def generate(guide: Path, manifest: Path, rule_reg: Path) -> dict:
    text = read_text(guide)
    man = load_json(manifest)
    rules = load_json(rule_reg).get("rules") or []
    edges: list[dict] = []
    clauses: dict[str, str] = {}

    for step in man.get("steps") or []:
        sid = str(step.get("id"))
        crit = str((step.get("criteria") or {}).get("clause") or "")
        cids = re.findall(r"\d+(?:\.\d+)+", crit)
        if not cids and sid.isdigit() and 1 <= int(sid) <= 7 and str(man.get("model_version") or "") == "4.0":
            cids = [f"6.{sid}"]
        for cid in cids:
            a = clause_anchor(text, cid)
            clauses[cid] = a
            edges.append({"type": "引用", "from": f"clause:{cid}",
                          "to": f"step:{sid}", "anchor": a,
                          "source": "清单 criteria"})
        for out in split_outputs("；".join(step.get("outputs") or [])):
            item = f"item:{sid}/{out}"
            edges.append({"type": "产出", "from": f"step:{sid}",
                          "to": item, "source": "清单 outputs"})
            for det in item_detectors(out):
                edges.append({"type": "核", "from": item,
                              "to": f"detector:{det}", "source": "件名类型映射"})

    for rule in rules:
        rid = str(rule.get("id"))
        for e in enforcements(rule):
            det = str((e or {}).get("detector") or "")
            if det:
                edges.append({"type": "核", "from": f"rule:{rid}",
                              "to": f"detector:{det}",
                              "source": "规则登记表"})

    samples: dict[str, set[str]] = {}
    for rule in rules:
        sm = rule.get("samples") or {}
        for s in list(sm.get("positive") or []) + list(sm.get("negative") or []):
            for e in enforcements(rule):
                det = str((e or {}).get("detector") or "")
                if det:
                    samples.setdefault(det, set()).add(str(s))
    for det in ("11-承重核对引擎.py:承重件核对", "08-审查抽检引擎.py:读者回执", "04-五查总跑引擎.py:总跑", "08-审查抽检引擎.py:回执核对"):
        samples.setdefault(det, set()).add("待补")
    for det, ss in sorted(samples.items()):
        for s in sorted(ss):
            edges.append({"type": "证", "from": f"detector:{det}",
                          "to": f"sample:{s}", "source": "规则登记表或待补"})

    return {
        "version": 1,
        "guide": {"path": guide.relative_to(REPO).as_posix(), "fp": sha8(guide)},
        "manifest": {"path": manifest.relative_to(REPO).as_posix()},
        "counts": {
            "引用": sum(1 for e in edges if e["type"] == "引用"),
            "产出": sum(1 for e in edges if e["type"] == "产出"),
            "核": sum(1 for e in edges if e["type"] == "核"),
            "证": sum(1 for e in edges if e["type"] == "证"),
        },
        "clauses": clauses,
        "edges": edges,
    }


def check_追溯核对(edges_doc: dict, guide: Path, manifest: Path, rule_reg: Path) -> tuple[list[str], list[str]]:
    text = read_text(guide)
    man = load_json(manifest)
    reg_doc = load_json(rule_reg)
    rules = reg_doc.get("rules") or []
    step_ids = {str(s.get("id")) for s in man.get("steps") or []}
    step_outputs = {str(s.get("id")): split_outputs("；".join(s.get("outputs") or []))
                    for s in man.get("steps") or []}
    rule_ids = {str(r.get("id")) for r in rules}
    sample_names = set((reg_doc.get("samples_manifest") or {}).keys())
    fs: list[str] = []
    warns: list[str] = []
    edges = edges_doc.get("edges") or []
    g_fp = str((edges_doc.get("guide") or {}).get("fp") or "")
    if g_fp != sha8(guide):
        fs.append(f"边表指南指纹不符：记 {g_fp or '空'}，现行 {sha8(guide)}")

    def endpoint(kind: str, raw: str) -> bool:
        if kind == "clause":
            return clause_anchor(text, raw) != ""
        if kind == "step":
            return raw in step_ids
        if kind == "item":
            sid, _, name = raw.partition("/")
            return sid in step_ids and name in step_outputs.get(sid, [])
        if kind == "detector":
            return any(TOOL_DIR.rglob(raw.split(":", 1)[0]))
        if kind == "rule":
            return raw in rule_ids
        if kind == "sample":
            return raw == "待补" or raw in sample_names or (SAMPLE_DIR / raw).exists()
        return False

    for i, e in enumerate(edges, 1):
        typ = str(e.get("type") or "")
        if typ not in ("引用", "产出", "核", "证"):
            fs.append(f"第 {i} 条边型不认识：{typ}")
            continue
        for side in ("from", "to"):
            raw = str(e.get(side) or "")
            if ":" not in raw:
                fs.append(f"第 {i} 条端点缺类型前缀：{raw}")
                continue
            kind, val = raw.split(":", 1)
            if not endpoint(kind, val):
                fs.append(f"第 {i} 条端点解析不到：{raw}")
        if typ == "引用":
            cid = str(e.get("from") or "").split(":", 1)[-1]
            want = clause_anchor(text, cid)
            got = str(e.get("anchor") or "")
            if got != want:
                fs.append(f"第 {i} 条条款锚不符：{cid} 记 {got or '空'}，现行 {want}")
        if typ == "证" and str(e.get("to") or "").endswith(":待补"):
            warns.append(f"检测器缺专样：{str(e.get('from') or '').split(':', 1)[-1]}")

    has_ref = {str(e.get("to")).split(":", 1)[-1] for e in edges if e.get("type") == "引用"}
    has_out = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "产出"}
    has_item_check = {str(e.get("from")).split(":", 1)[-1] for e in edges
                      if e.get("type") == "核" and str(e.get("from")).startswith("item:")}
    has_rule_check = {str(e.get("from")).split(":", 1)[-1] for e in edges
                      if e.get("type") == "核" and str(e.get("from")).startswith("rule:")}
    has_sample = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "证"}

    for sid in sorted(step_ids):
        if sid not in has_ref:
            fs.append(f"步 {sid} 没有引用边")
        if sid not in has_out:
            fs.append(f"步 {sid} 没有产出边")
    for e in edges:
        if e.get("type") == "产出":
            item = str(e.get("to")).split(":", 1)[-1]
            if item not in has_item_check:
                fs.append(f"件没有检测器：{item}")
    for r in rules:
        if str(r.get("kind")) == "红线" and str(r.get("id")) not in has_rule_check:
            fs.append(f"红线规则没有检测器边：{r.get('id')}")
    for e in edges:
        if e.get("type") == "核":
            det = str(e.get("to")).split(":", 1)[-1]
            if det not in has_sample:
                fs.append(f"检测器没有证边：{det}")
    return fs, warns


def _main_追溯核对() -> int:
    ensure_utf8()
    if len(sys.argv) < 2 or sys.argv[1] not in ("生成", "核对"):
        print(__doc__)
        return 2
    mode = sys.argv.pop(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", default=str(GUIDE))
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--rule-reg", default=str(RULE_REG))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--edges", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    guide = Path(args.guide)
    manifest = Path(args.manifest)
    rule_reg = Path(args.rule_reg)
    for p, label in ((guide, "指南"), (manifest, "清单"), (rule_reg, "规则登记表")):
        if not p.is_file():
            print(f"{label}不存在：{p}")
            return 2

    if mode == "生成":
        doc = generate(guide, manifest, rule_reg)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        c = doc["counts"]
        print(f"边表已生成：引用 {c['引用']}，产出 {c['产出']}，核 {c['核']}，证 {c['证']}")
        print(f"落点 {out}")
        return 0

    ep = Path(args.edges) if args.edges else Path(args.out)
    if not ep.is_file():
        print(f"边表不存在：{ep}；先跑 收口维护 追溯核对 生成")
        return 2
    doc = load_json(ep)
    fs, warns = check_追溯核对(doc, guide, manifest, rule_reg)
    print(f"追溯核对：边 {len(doc.get('edges') or [])} 条")
    for w in warns:
        print(f"[WARN] {w}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  追溯边表"
          + ("，有发现" if fs else "，闭合")
          + (f"；待补 {len(warns)}" if warns else ""))
    return 0 if (args.report or not fs) else 1





def load_events(root: Path) -> list[dict]:
    return [rec for rec in read_jsonl(root / "取证事件.jsonl")
            if rec.get("event") in ("publish", "restore")]


def resolve(target: str, root: Path) -> Path:
    p = Path(target)
    if p.is_absolute():
        return p
    here = Path.cwd() / p
    if here.exists():
        return here
    return root / p


def _main_守望核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--doc", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = find_task_root(args.task_root)
    events = load_events(root)
    if not events:
        print(f"取证事件里没有发布记录：{root / '取证事件.jsonl'}")
        return 2

    latest: dict[Path, dict] = {}
    for rec in events:
        target = str(rec.get("out") or "").strip()
        if not target:
            continue
        latest[resolve(target, root)] = rec

    targets = [resolve(d, root) for d in args.doc] if args.doc else list(latest)
    findings = []
    for path in targets:
        rec = latest.get(path) or {}
        recorded = str(rec.get("fp") or "")
        if not path.is_file():
            findings.append({"path": str(path), "kind": "missing",
                             "recorded": recorded, "current": ""})
            continue
        current = sha8(path)
        if recorded and current != recorded:
            findings.append({"path": str(path), "kind": "changed",
                             "recorded": recorded, "current": current})

    if args.json:
        print(json.dumps({"root": str(root), "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        if not findings:
            print(f"守望通过：{len(targets)} 件与最近发布事件一致")
        for f in findings:
            if f["kind"] == "missing":
                print(f"[缺件] {f['path']}：发布记录 {f['recorded']}，文件不在")
            else:
                print(f"[未登记] {f['path']}：发布记录 {f['recorded']}，现行 {f['current']}")
    return 1 if findings else 0





def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)


def _main_收尾核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--memory", default="")
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    repo = Path(args.repo).resolve()
    problems = []
    st = git(repo, "status", "--porcelain")
    if st.returncode != 0:
        problems.append(f"git 状态读不了：{st.stderr.strip()}")
    elif st.stdout.strip():
        problems.append("工作区不干净：" + st.stdout.strip().splitlines()[0])
    head_p = git(repo, "rev-parse", "HEAD")
    head = head_p.stdout.strip() if head_p.returncode == 0 else ""
    if not head:
        problems.append("读不到 HEAD")
    reg = root / "收尾登记.json"
    old = {}
    if reg.is_file():
        try:
            old = json.loads(reg.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        if head and str(old.get("commit") or "") != head:
            problems.append(f"收尾登记 {old.get('commit', '空')} 与 HEAD {head} 不一致")
    elif not args.record:
        problems.append("缺收尾登记.json；加 --record 生成")
    if args.memory:
        mp = Path(args.memory)
        if not mp.is_file():
            problems.append(f"记忆文件不在：{mp}")
        else:
            text = mp.read_text(encoding="utf-8", errors="replace")
            if "未提交" in text:
                problems.append("记忆仍写「未提交」")
            if head and head[:8] not in text:
                problems.append(f"记忆里没有 HEAD 前八位 {head[:8]}")
    if problems:
        print("收尾核对未过：")
        for p in problems:
            print("  - " + p)
        return 1
    if args.record:
        atomic_write_text(reg, json.dumps({
            "commit": head, "task_root": str(root),
            "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False, indent=2) + "\n")
        print(f"已记录收尾：{head[:8]}")
    print(f"收尾核对通过：{head[:8]}")
    return 0








def _main_件数核对() -> int:
    """件数与关口三处对账：入口登记、交付回执与停点清单（03-25）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    root = Path(a.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    import 检测补位
    probs = 检测补位.count_gate_problems(root)
    if not probs:
        print(f"[PASS] 件数与关口三处一致：{root.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _main_正本核对() -> int:
    """正本提前改动与确认前提交推送核对（03-29）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--repo", default=str(REPO))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    root = Path(a.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    import 检测补位
    probs = 检测补位.commit_early_problems(root, Path(a.repo))
    if not probs:
        print(f"[PASS] 正本未提前改动，确认前无提交推送：{root.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1




# ---------------------------------------------------------------- 规则改版维护五步（DF-53、DF-54、IF-39）

def _改版_规则清单(raw: str) -> list[str]:
    return [x.strip() for x in str(raw or "").split(",") if x.strip()]


def _改版_清单接入引擎() -> Path:
    return Path(__file__).resolve().parent.parent / "GJ-25 部署升级流程与环境登记" / "01-清单接入引擎.py"


def _改版_回归入口(args) -> Path:
    custom = str(getattr(args, "regression_script", "") or "").strip()
    if custom:
        p = Path(custom)
        return p if p.is_absolute() else ROOT / p
    return Path(__file__).resolve().parent.parent / "GJ-34 回归与试跑测试程序" / "00-回归测试.py"


def step_rederive(args, out_dir: Path) -> tuple[bool, str]:
    """第 1 步 派生件重出：调 GJ-25 清单接入引擎重出判据摘录等派生件。"""
    eng = _改版_清单接入引擎()
    if not eng.is_file():
        return False, f"派生件重出入口不在：{eng}"
    r = run_process([sys.executable, str(eng), "生成判据摘录"], timeout=300)
    if r.returncode != 0:
        tail = [x for x in (r.stdout or r.stderr or "").splitlines() if x.strip()][-3:]
        return False, "派生件重出失败：" + ("；".join(tail) or f"退出 {r.returncode}")
    return True, "派生件已重出"


def _file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def step_fingerprints(args, out_dir: Path) -> tuple[bool, object]:
    """第 2 步 指纹重算：逐件重算派生件指纹；已有指纹登记或规则改写的比对不符即列明细停步。"""
    raw_dir = str(getattr(args, "derive_dir", "") or "").strip()
    d = Path(raw_dir) if raw_dir else Path(path_of("excerpts.dir"))
    if not d.is_absolute():
        d = ROOT / d
    if not d.is_dir():
        return False, f"派生件目录不在：{d}"
    files = sorted(p for p in d.rglob("*") if p.is_file())
    if not files:
        return False, "派生件目录为空，指纹重算齐全率 0"
    out = {}
    for p in files:
        out[p.relative_to(d).as_posix()] = _file_sha256(p)
    rules = _改版_规则清单(getattr(args, "rules", "") or "")
    rule_fps = {}
    for r in rules:
        rp = Path(r) if Path(r).is_absolute() else ROOT / r
        if rp.is_file():
            rule_fps[rp.name] = _file_sha256(rp)
    fp_path = out_dir / "派生件指纹.json"
    missing: list[str] = []
    mismatch: list[str] = []
    if fp_path.is_file():
        try:
            ex = json.loads(fp_path.read_text(encoding="utf-8"))
        except Exception:
            ex = {}
        exf = ex.get("指纹") or {}
        for k in sorted(exf):
            if k not in out:
                missing.append(f"派生件缺 {k}")
            elif str(exf[k]) != out[k]:
                mismatch.append(f"派生件 {k} 指纹不符：登记 {str(exf[k])[:8]} 现算 {out[k][:8]}")
        for k in sorted(out):
            if k not in exf:
                mismatch.append(f"派生件新增未登记 {k}")
        exr = ex.get("规则指纹") or {}
        for k in sorted(exr):
            if k not in rule_fps:
                missing.append(f"规则清单缺 {k}")
            elif str(exr[k]) != rule_fps[k]:
                mismatch.append(f"规则 {k} 指纹不符：登记 {str(exr[k])[:8]} 现算 {rule_fps[k][:8]}")
    if missing or mismatch:
        return False, {"缺项清单": missing, "不一致明细": mismatch,
                       "处置": "变异样例按未通过处理；停在 2 指纹重算，列出缺项或不一致明细"}
    fp_path.write_text(
        json.dumps({"目录": str(d), "件数": len(out), "指纹": out, "规则指纹": rule_fps},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True, f"重算 {len(out)} 件"

def step_regression(batch: str, rules: list[str], args) -> tuple[bool, dict]:
    """第 3 步 全量回归：经 IF-39 调 GJ-34 回归入口，取项数、明细与日志路径。"""
    entry = _改版_回归入口(args)
    if not entry.is_file():
        return False, {"错误": f"回归入口不在：{entry}"}
    out_dir = Path(str(getattr(args, "out", "") or getattr(args, "task_root", "") or ROOT))
    log_path = out_dir / "回归日志.txt"
    cmd = [sys.executable, str(entry), "全量回归", "--batch", batch,
           "--rules", ",".join(rules), "--json", "--log", str(log_path)]
    r = run_process(cmd, timeout=1800)
    data = None
    for line in reversed((r.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
                break
            except Exception:
                continue
    if not isinstance(data, dict):
        return False, {"错误": "回归入口未交 JSON 结果", "退出码": r.returncode,
                       "输出尾部": (r.stdout or r.stderr or "")[-200:]}
    data.setdefault("日志路径", str(log_path))
    ok = (r.returncode == 0 and int(data.get("不通过项数") or 0) == 0)
    if not ok:
        data.setdefault("不通过明细", [])
    return ok, data


def step_register(batch: str, out_dir: Path) -> tuple[bool, str]:
    """第 4 步 登记更新：把改版批次登记写入任务根台账。"""
    p = out_dir / "改版批次记录.json"
    if not p.is_file():
        return False, "缺改版批次记录"
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec["登记"] = {"批次号": batch, "已更新": True}
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True, "改版批次已登记"


def step_handoff(batch: str, out_dir: Path, record: dict) -> tuple[bool, str]:
    """第 5 步 交接交付物：写交接清单，列规则清单、步骤结果、指纹与回归结果。"""
    fps = out_dir / "派生件指纹.json"
    fp_data = json.loads(fps.read_text(encoding="utf-8")) if fps.is_file() else {}
    lines = ["# 规则改版交接清单", "",
             f"- 批次号：{batch}",
             f"- 规则清单：{'、'.join(record.get('规则清单') or [])}",
             f"- 派生件件数：{fp_data.get('件数', 0)}",
             f"- 批次状态：{record.get('状态', '')}", "",
             "| 步骤 | 方式 | 状态 | 明细 |", "|---|---|---|---|"]
    for st in record.get("步骤") or []:
        lines.append(f"| {st.get('步骤')} | {st.get('方式', '自动')} | {st.get('状态')} | {st.get('明细')} |")
    (out_dir / "交接交付物清单.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, "交接交付物清单已出"


def run_revision(args) -> int:
    ensure_utf8()
    batch = str(getattr(args, "batch", "") or "").strip()
    rules = _改版_规则清单(getattr(args, "rules", "") or "")
    if not batch or not rules:
        print("改版须 --batch 与 --rules")
        return 2
    for r in rules:
        rp = Path(r) if Path(r).is_absolute() else ROOT / r
        if not rp.is_file():
            print(f"规则文件不存在：{r}")
            return 2
    raw_out = str(getattr(args, "out", "") or "").strip()
    if raw_out:
        out_dir = Path(raw_out) if Path(raw_out).is_absolute() else ROOT / raw_out
    else:
        base = Path(str(getattr(args, "task_root", "") or "") or ROOT)
        out_dir = base / "改版批次" / batch
    out_dir.mkdir(parents=True, exist_ok=True)
    record = {"批次号": batch, "规则清单": rules, "步骤": [], "状态": "进行中",
              "步骤方式说明": "逐步标方式：自动为引擎程序执行，手工为人工拼接；手工拼接步骤数按方式为手工的条目计"}
    def save():
        (out_dir / "改版批次记录.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    save()
    steps = [
        ("1 派生件重出", lambda: step_rederive(args, out_dir)),
        ("2 指纹重算", lambda: step_fingerprints(args, out_dir)),
        ("3 全量回归", lambda: step_regression(batch, rules, args)),
        ("4 登记更新", lambda: step_register(batch, out_dir)),
        ("5 交接交付物", lambda: step_handoff(batch, out_dir, record)),
    ]
    ledger_path = out_dir / "运行台账.jsonl"

    def log_step(name: str, ok: bool, detail_s: str) -> None:
        try:
            Ledger(ledger_path).append({
                "event": "revision_step", "批次号": batch, "步骤": name, "方式": "自动",
                "状态": "通过" if ok else "未通过", "明细": detail_s[:400],
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
        except Exception:
            pass

    for name, fn in steps:
        ok, detail = fn()
        if isinstance(detail, dict):
            detail_s = json.dumps(detail, ensure_ascii=False)
        else:
            detail_s = str(detail)
        record["步骤"].append({"步骤": name, "方式": "自动", "状态": "通过" if ok else "未通过", "明细": detail_s})
        log_step(name, ok, detail_s)
        if not ok:
            record["状态"] = "停在 " + name
            save()
            print(json.dumps({"ok": False, "step": name, "detail": detail}, ensure_ascii=False))
            return 1
        save()
    record["状态"] = "完成"
    save()
    print(json.dumps({"ok": True, "batch": batch, "steps": 5}, ensure_ascii=False))
    return 0


def _main_改版() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="09-收口维护.py 改版")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--rules", required=True)
    ap.add_argument("--task-root", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--derive-dir", default="")
    ap.add_argument("--regression-script", default="")
    return run_revision(ap.parse_args())


def _main_回归() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="09-收口维护.py 回归")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--rules", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--regression-script", default="")
    args = ap.parse_args()
    rules = _改版_规则清单(args.rules)
    if not rules:
        print("回归须 --rules")
        return 2
    ok, detail = step_regression(args.batch, rules, args)
    print(json.dumps(detail, ensure_ascii=False))
    return 0 if ok else 1


def _route_command(script: Path, drop_first: str = "", extra_prefix: str = "") -> int:
    """路由外壳：只转调目标构件命令入口，不重写实现。"""
    if not script.is_file():
        print(f"路由目标入口不在：{script}")
        return 2
    args = list(sys.argv[1:])
    if drop_first and args and args[0] == drop_first:
        args = args[1:]
    if extra_prefix:
        args = [extra_prefix] + args
    r = run_process([sys.executable, str(script), *args], timeout=600)
    out = (r.stdout or "")
    if out:
        print(out.rstrip())
    err = (r.stderr or "").strip()
    if err:
        print(err, file=sys.stderr)
    return int(r.returncode)


def _main_收口批次() -> int:
    """收口维护 批次：路由外壳，实际调用 GJ-08 开工与批次管理程序 02-批次管理.py。"""
    return _route_command(_SIB / "GJ-08 开工与批次管理程序" / "02-批次管理.py", drop_first="批次")


def _main_收口提交() -> int:
    """收口维护 提交：路由外壳，实际调用 GJ-21 发布打包与推送核对程序 17-提交文档引擎.py。"""
    return _route_command(_SIB / "GJ-21 发布打包与推送核对程序" / "17-提交文档引擎.py", extra_prefix="提交")


def _main_收口证据查询() -> int:
    """收口维护 证据查询：路由外壳，实际调用 GJ-22 证据查询命令与结果单模板 02-证据查询引擎.py。"""
    return _route_command(_SIB / "GJ-22 证据查询命令与结果单模板" / "02-证据查询引擎.py")


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "时间核对": _main_时间核对,
        "收口五问": _main_收口五问,
        "提交确认": _main_提交确认,
        "规则对账": _main_规则对账,
        "追溯核对": _main_追溯核对,
        "守望核对": _main_守望核对,
        "批次": _main_收口批次,
        "提交": _main_收口提交,
        "证据查询": _main_收口证据查询,
        "红牌": (_main_门禁红牌, "prefix"),
        "清理": _main_收口清理,
        "收尾核对": _main_收尾核对,
        "门禁": (_main_门禁红牌, "prefix"),
        "件数核对": _main_件数核对,
        "正本核对": _main_正本核对,
        "改版": _main_改版,
        "回归": _main_回归,
    }
    return dispatch_main("用法：09-收口维护.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
