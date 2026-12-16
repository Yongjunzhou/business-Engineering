#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收口维护引擎：时间核对、收口五问、提交确认、规则对账、追溯核对、守望核对、门禁红牌、收口清理、收尾核对。

命令入口为 01-工作脚本/05-现行命令/09-收口维护.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, Ledger, ensure_utf8, find_process_doc, find_task_root,
    load_profile, new_run_id, parse_tables, read_text, sha8,
)


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))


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


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT  # noqa: E402
WORK = ROOT / ".ai-agent" / "work"
REQUIRED = ("任务根", "删除范围", "件数", "留下指针", "确认人", "确认日期", "答复")
RECORD_NAMES = {"入口.md", "交付说明.md", "关末审查回执.md", "概念审查记录.md",
                "文字定稿记录.md", "节号同步清单-草稿.md"}


def sha8(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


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
    import subprocess
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch",
                        str(path.relative_to(ROOT))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0


def link_hits(target: Path, task_root: Path) -> list[str]:
    import subprocess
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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import find_process_doc  # noqa: E402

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
    """本批次开机时刻；重跑时只看这一刻以后的事件，不把旧批次的读音算进来。"""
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

    cutoff 非空时只看本批开始之后的记录，旧批事件不追认。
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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

REQUIRED = ("任务根", "删除范围", "件数", "留下指针", "确认人", "确认日期", "答复")
ORDER = "答复时刻"
BAD = ("待确认", "待答", "未答", "待定")


def col(header, name):
    for i, h in enumerate(header):
        if name in h:
            return i
    return -1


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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, read_text  # noqa: E402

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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
TOOL_DIR = REPO / "00-文档编制工具" / "05-执行纪律"
DEFAULT_REG = (TOOL_DIR / "03-判据参数" / "08-规则登记" / "01-规则登记.json")
DEFAULT_GUIDE = (REPO / "00-文档编制工具" / "02-规则集合"
                 / "04-规则集-防偷懒.md")
DEFAULT_TEMPLATE_REG = (TOOL_DIR / "03-判据参数" / "03-文档编制" / "02-文档模板.json")
DEFAULT_MAIN_GUIDE = (REPO / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md")
STATUS = ("已覆盖", "未覆盖", "停用")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s)   # 去零宽字符
    return re.sub(r"\s+", "", s)


def anchor_of(cells: list[str]) -> str:
    return hashlib.sha256("|".join(norm(c) for c in cells).encode("utf-8")).hexdigest()[:8]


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
            elif not any(TOOL_DIR.rglob(det)):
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
    if table is None:
        fs.append("指南里找不到表6-1")
        return fs, {"rules": len(rules), "rows": 0,
                    "covered": covered, "deferred": deferred}
    rows = {str(cells[0]).strip(): cells for _, cells in table["rows"] if cells}
    reds = {rule_no(r): r for r in rules
            if str(r.get("kind")) == "红线"
            and str((r.get("source") or {}).get("clause") or "").startswith("6/表6-1")}
    for no, cells in rows.items():
        r = reds.get(no)
        if not r:
            fs.append(f"表6-1 第 {no} 行无登记项")
            continue
        name = str(r.get("name") or "").strip()
        if norm(name) != norm(str(cells[1])):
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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

REPO_追溯 = Path(__file__).resolve().parents[4]
TOOL = REPO_追溯 / "00-文档编制工具" / "05-执行纪律"
GUIDE = REPO_追溯 / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md"
_M3 = TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单-模型3.0.json"
MANIFEST = _M3 if _M3.is_file() else TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单.json"
OUT = TOOL / "04-步骤清单" / "00-通用指南" / "02-追溯边表.json"
TYPE_REG = TOOL / "03-判据参数" / "06-承重件类型" / "01-承重件类型.json"
RULE_REG = TOOL / "03-判据参数" / "08-规则登记" / "01-规则登记.json"
SAMPLE_DIR = TOOL / "06-试样回归" / "08-规则模型"


def norm_追溯(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[​‌‍﻿]", "", s)
    return re.sub(r"\s+", "", s)


def sha8_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def row_anchor(cells: list[str]) -> str:
    return sha8_text("|".join(norm_追溯(c) for c in cells))


def headings(text: str) -> list[tuple[int, str, int]]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            out.append((len(m.group(1)), m.group(2), i))
    return out


def clause_sections(text: str) -> dict[str, str]:
    """条款号 → 该条款正文；取标题到下一个同级或更高级标题之间。"""
    hs = headings(text)
    lines = text.splitlines()
    out: dict[str, str] = {}
    for idx, (level, title, start) in enumerate(hs):
        m = re.match(r"^(\d+(?:\.\d+)+)\s", title)
        if not m:
            continue
        cid = m.group(1)
        end = len(lines)
        for level2, _, start2 in hs[idx + 1:]:
            if level2 <= level:
                end = start2 - 1
                break
        out[cid] = "\n".join(lines[start - 1:end])
    return out


def table_row_anchors(text: str) -> dict[str, str]:
    """表行锚：key 形如 表3-3/6，值取该行单元格连线指纹。"""
    out: dict[str, str] = {}
    for t in parse_tables(text):
        h = t["header"]
        if not h or not any("序号" in x for x in h):
            continue
        for _, cells in t["rows"]:
            if cells:
                out[f"?/{cells[0]}"] = row_anchor(cells)
    return out


def table_anchor(text: str, table_no: str, row: str) -> str:
    # 找「表X-Y」所在表，取序号为 row 的那一行
    for t in parse_tables(text):
        h = t["header"]
        if not any("序号" in x for x in h):
            continue
        for _, cells in t["rows"]:
            if cells and str(cells[0]).strip() == str(row):
                # 仅在表号与行号同时对上时返回；表号由调用方保证
                return row_anchor(cells)
    return ""


def clause_anchor(text: str, cid: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)+)/表([\d-]+)/(\d+)$", cid)
    if m:
        return table_anchor(text, m.group(2), m.group(3))
    sec = clause_sections(text)
    if cid in sec:
        return sha8_text(norm_追溯(sec[cid]))
    return ""


def split_outputs(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[；;]", s or "") if x.strip()]


def item_detectors(name: str) -> list[str]:
    if "阅读记录" in name or "读据" in name:
        return ["18-读据核对.py", "06-事实句表核对.py"]
    if "点检表" in name:
        return ["33-承重件核对.py", "72-路径核对.py"]
    if "读者回执" in name or "终读回执" in name:
        return ["34-读者回执核对.py"]
    if "审查回执" in name:
        return ["04-回执核对.py"]
    if "标题清单" in name:
        return ["33-承重件核对.py"]
    return ["01-五查总跑.py"]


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
        if not cids and sid.isdigit() and 1 <= int(sid) <= 7 and str(man.get("model_version") or "") == "3.0":
            cids = [f"7.{sid}"]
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
        for e in (rule.get("enforcement") or []):
            det = str((e or {}).get("detector") or "")
            if det:
                edges.append({"type": "核", "from": f"rule:{rid}",
                              "to": f"detector:{det}",
                              "source": "规则登记表"})

    samples: dict[str, set[str]] = {}
    for rule in rules:
        sm = rule.get("samples") or {}
        for s in list(sm.get("positive") or []) + list(sm.get("negative") or []):
            for e in (rule.get("enforcement") or []):
                det = str((e or {}).get("detector") or "")
                if det:
                    samples.setdefault(det, set()).add(str(s))
    for det in ("33-承重件核对.py", "34-读者回执核对.py", "01-五查总跑.py", "04-回执核对.py"):
        samples.setdefault(det, set()).add("待补")
    for det, ss in sorted(samples.items()):
        for s in sorted(ss):
            edges.append({"type": "证", "from": f"detector:{det}",
                          "to": f"sample:{s}", "source": "规则登记表或待补"})

    return {
        "version": 1,
        "guide": {"path": str(guide.relative_to(REPO_追溯)), "fp": sha8_text(text)},
        "manifest": {"path": str(manifest.relative_to(REPO_追溯))},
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
    rules = load_json(rule_reg).get("rules") or []
    step_ids = {str(s.get("id")) for s in man.get("steps") or []}
    step_outputs = {str(s.get("id")): split_outputs("；".join(s.get("outputs") or []))
                    for s in man.get("steps") or []}
    rule_ids = {str(r.get("id")) for r in rules}
    sample_names = set((load_json(rule_reg).get("samples_manifest") or {}).keys())
    fs: list[str] = []
    warns: list[str] = []
    edges = edges_doc.get("edges") or []

    def endpoint(kind: str, raw: str) -> bool:
        if kind == "clause":
            return clause_anchor(text, raw) != ""
        if kind == "step":
            return raw in step_ids
        if kind == "item":
            sid, _, name = raw.partition("/")
            return sid in step_ids and name in step_outputs.get(sid, [])
        if kind == "detector":
            return any(TOOL.rglob(raw))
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
    has_item_check = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "核"}
    has_rule_check = {str(e.get("from")).split(":", 1)[-1] for e in edges if e.get("type") == "核"}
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
        print(f"边表不存在：{ep}；先跑 64-追溯核对.py 生成")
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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_task_root, sha8  # noqa: E402


def load_events(root: Path) -> list[dict]:
    path = root / "取证事件.jsonl"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and rec.get("event") in ("publish", "restore"):
            out.append(rec)
    return out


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




if __name__ == "__main__":
    sys.exit(main())


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8  # noqa: E402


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
        reg.write_text(json.dumps({
            "commit": head, "task_root": str(root),
            "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"已记录收尾：{head[:8]}")
    print(f"收尾核对通过：{head[:8]}")
    return 0




if __name__ == "__main__":
    sys.exit(main())





def _run_argv(fn, argv: list[str]) -> int:
    old = list(sys.argv)
    sys.argv = [old[0] if old else __file__] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：09-收口维护.py <子命令> [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    table = {
        "时间核对": (_main_时间核对, False),
        "收口五问": (_main_收口五问, False),
        "提交确认": (_main_提交确认, False),
        "规则对账": (_main_规则对账, False),
        "追溯核对": (_main_追溯核对, False),
        "守望核对": (_main_守望核对, False),
        "批次": (_main_门禁红牌, True),
        "红牌": (_main_门禁红牌, True),
        "清理": (_main_收口清理, False),
        "收尾核对": (_main_收尾核对, False),
        "门禁": (_main_门禁红牌, True),
    }
    item = table.get(sub)
    if item is None:
        print(f"未知子命令：{sub}")
        return 2
    fn, need_prefix = item
    return _run_argv(fn, ([sub] + rest) if need_prefix else rest)


if __name__ == "__main__":
    sys.exit(main())
