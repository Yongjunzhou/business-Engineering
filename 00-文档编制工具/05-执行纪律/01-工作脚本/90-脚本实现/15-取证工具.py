#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取证：取引句与发布产出。\n\n用法：\n    python 15-取证工具.py 取引句 --step 1.2 --file <源文件> --lines 573-577 --for "内涵与道理" --task-root <任务根> [--match 关键词]\n    python 15-取证工具.py 发布 --step 1.2 --from <暂存稿> --out <产出路径> --task-root <任务根>\n    python 15-取证工具.py 发布链 --step 1.2 --stage-dir <暂存目录> --task-root <任务根> [--dry-run]
    python 15-取证工具.py 读据行 --task-root <任务根> --read-id r1 [--read-id r2] [--out <文件>]
    python 15-取证工具.py 偏差 --task-root <任务根> --step 1.2 [--json]"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, active_state, atomic_write_text, claim_document, document_conflict,
    ensure_utf8, find_task_root, new_run_id, owner_session, parse_ranges,
    find_process_doc, publish_stages, read_text, session_id, sha8, state_at,
)

REPO = Path(__file__).resolve().parents[4]


def resolve_input(text: str, task_root: Path) -> Path:
    """输入路径：先按任务根，找不到再按仓库根；输出路径不走这里。"""
    p = Path(text)
    if p.is_absolute():
        return p
    cand = (task_root / p).resolve()
    if cand.is_file():
        return cand
    alt = (REPO / p).resolve()
    return alt if alt.is_file() else cand


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令[name]()


# -------------------------------------------------------- -------- 取引句

def pick(lines: list[str], a: int, b: int, match: str | None) -> tuple[int, str]:
    segment = [(i, lines[i - 1]) for i in range(a, min(b, len(lines)) + 1)]
    if match:
        for i, s in segment:
            if match in s:
                return i, s.strip()
        return -1, ""
    for i, s in segment:
        t = s.strip()
        if t and not t.startswith("|") and not t.startswith("#"):
            return i, t
    for i, s in segment:
        if s.strip():
            return i, s.strip()
    return -1, ""


def 取引句_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--for", dest="intent", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--match", default=None)
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    src = resolve_input(args.file, task_root)
    if not src.is_file():
        print(f"文件不存在：{src}")
        return 2

    ranges = parse_ranges(args.lines)
    if not ranges:
        print(f"行号不可解析：{args.lines}")
        return 2
    a, b = ranges[0]

    lines = read_text(src).splitlines()
    if a < 1 or b > len(lines):
        print(f"行段越界：{a}-{b}，文件共 {len(lines)} 行")
        return 2

    ln, quote = pick(lines, a, b, args.match)
    if not quote:
        print("行段内没有可取的句子")
        return 1

    fp = sha8(src)
    read_id = new_run_id()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rel = src.relative_to(task_root) if src.is_relative_to(task_root) else src

    # 取引即定版：把所读版本存进本步读据快照，上游日后改动仍可复核。
    snap_dir = task_root / args.step / "读据快照"
    snap_dir.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    snap = snap_dir / f"{src.stem}-{fp}{src.suffix}"
    if not snap.is_file():
        snap.write_bytes(raw)

    ledger = Ledger(task_root / "取证事件.jsonl")
    ledger.append({
        "event": "read",
        "read_id": read_id,
        "step": args.step,
        "file": str(rel).replace("\\", "/"),
        "lines": [a, b],
        "quote_line": ln,
        "quote": quote,
        "fp": fp,
        "intent": args.intent,
        "ts": now,
    })

    print(f"read_id {read_id}")
    print(f"file    {str(rel).replace(chr(92), '/')}")
    print(f"lines   {a}-{b}（引句在第 {ln} 行）")
    print(f"fp      {fp}")
    print(f"quote   {quote}")
    print("\n可粘贴的读据行（起止时间请当场填）：")
    print(f"| 1 | {str(rel).replace(chr(92), '/')} | {ln} | {fp} "
          f"|  |  | {quote} |")
    return 0


# -------------------------------------------------------- -------- 发布

def 发布_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--revision", action="store_true",
                    help="同阶段重发；须配 --reason。回退到更早阶段请走 发布链")
    ap.add_argument("--reason", default="")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()

    broker = Path(__file__).resolve().parents[2] / "08-发布代理" / "04-发布代理.py"
    if not broker.is_file():
        print(f"发布 broker 不存在：{broker}；正本只由 broker 写，拒发布。")
        return 2

    payload = {
        "step": args.step,
        "from": args.src,
        "out": args.out,
        "task_root": str(task_root),
        "revision": args.revision,
        "reason": args.reason.strip(),
    }
    state_file = task_root / "批次状态.json"
    if state_file.is_file():
        try:
            st = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            st = {}
        for key in ("nonce", "token_expires"):
            if st.get(key):
                payload[key] = st[key]
    r = subprocess.run(
        [sys.executable, str(broker), "正本"],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.stdout:
        sys.stdout.write(r.stdout)
    if r.stderr:
        sys.stderr.write(r.stderr)
    return r.returncode

INFRA = ("路由卡", "停点动作清单", "审查拆分单", "修订说明")
INFRA_RECEIPT = ("审查回执", "冷读回执", "对抗回执", "代理回执", "回执-R", "回执R")


def _broker(payload: dict) -> int:
    broker = Path(__file__).resolve().parents[2] / "08-发布代理" / "04-发布代理.py"
    if not broker.is_file():
        print(f"发布 broker 不存在：{broker}；正本只由 broker 写，拒发布。")
        return 2
    r = subprocess.run(
        [sys.executable, str(broker), "正本"], input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.stdout:
        sys.stdout.write(r.stdout)
    if r.stderr:
        sys.stderr.write(r.stderr)
    return r.returncode


def 发布链_main() -> int:
    """按阶段配置整链发布：缺件不发，旧件移 old-，回退走 chain。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--stage-dir", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--reason", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    task_root = Path(args.task_root).resolve()
    stage_dir = Path(args.stage_dir).resolve()
    if not stage_dir.is_dir():
        print(f"暂存目录不存在：{stage_dir}")
        return 2
    pub = publish_stages()
    order = pub.get("order") or []
    files: list[tuple[str, Path]] = []
    for key in order:
        if key.startswith("D-1-"):
            f = find_process_doc(stage_dir, key, args.step)
            if f is None or not f.is_file():
                print(f"发布链不发半套：缺 {f.name}")
                return 2
            files.append((key, f))
        else:
            for f in sorted(stage_dir.glob("*.md")):
                if f.name.startswith("D-1-"):
                    continue
                if any(k in f.name for k in INFRA):
                    continue
                if "回执" in f.name and any(k in f.name for k in INFRA_RECEIPT):
                    continue
                files.append((key, f))
    if not files:
        print("暂存目录没有可发布件")
        return 2
    if args.dry_run:
        for key, f in files:
            print(f"{key}\t{f.name}")
        return 0
    d3 = next((f for k, f in files if k == "D-1-3"), None)
    if d3:
        m = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}(?::\d{2})?)", read_text(d3))
        if m:
            t = m.group(2) if m.group(2).count(":") == 2 else m.group(2) + ":00"
            try:
                end = datetime.strptime(f"{m.group(1)} {t}", "%Y-%m-%d %H:%M:%S")
                if datetime.now() < end:
                    print("暂存 D-1-3 结束时间晚于当前；结果记录须做完再发布")
                    return 2
            except ValueError:
                pass
    prior = False
    ev = task_root / "取证事件.jsonl"
    if ev.is_file():
        for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") == "publish" and str(rec.get("step")) == str(args.step):
                prior = True
                break
    step_dir = stage_dir.parent
    for key, f in files:
        target = step_dir / f.name
        existed = target.exists()
        if existed:
            backup = stage_dir / ("old-" + f.name)
            if backup.exists():
                backup.unlink()
            target.rename(backup)
        payload = {
            "step": args.step, "from": str(f), "out": str(target),
            "task_root": str(task_root), "revision": prior or existed,
            "chain": True, "reason": args.reason.strip() or "发布链整链发布",
        }
        st = task_root / "批次状态.json"
        if st.is_file():
            try:
                sd = json.loads(st.read_text(encoding="utf-8"))
            except Exception:
                sd = {}
            for k in ("nonce", "token_expires"):
                if sd.get(k):
                    payload[k] = sd[k]
        rc = _broker(payload)
        if rc != 0:
            print(f"发布链在 {f.name} 停了；下游未发")
            return rc
    print(f"发布链完成：{len(files)} 件")
    return 0


def 读据行_main() -> int:
    """按 read_id 渲染读据行：作者只交 read_id，不抄文件、行号、指纹与引句。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--read-id", action="append", default=[])
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if not args.read_id:
        print("读据行须给至少一个 --read-id")
        return 2
    root = find_task_root(args.task_root)
    recs = {}
    for rec in Ledger(root / "取证事件.jsonl").load():
        if rec.get("event") == "read" and rec.get("read_id"):
            recs[str(rec["read_id"])] = rec
    rows, missing = [], []
    for rid in args.read_id:
        rec = recs.get(rid)
        if not rec:
            missing.append(rid)
            continue
        rng = rec.get("lines") or []
        span = f"{rng[0]}-{rng[1]}" if len(rng) == 2 else ""
        quote = str(rec.get("quote") or "").replace("|", "\\|")
        rows.append(f"| {rec.get('file', '')} | {span} | {rec.get('fp', '')} | {rid} | {quote} |")
    if missing:
        print("读据行：read_id 不在台账：" + "、".join(missing))
        return 1
    text = ("| 文件路径 | 读到行号 | 指纹 | read_id | 原文引句 |\n"
            "|---|---|---|---|---|\n" + "\n".join(rows))
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"读据行已渲染：{args.out}（{len(rows)} 行）")
    else:
        print(text)
    return 0


def 偏差_main() -> int:
    """偏差栏由台账与事件渲染：有过五查不过、重发或阶段倒置，就不能写「无」。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = find_task_root(args.task_root)

    facts = []
    for rec in Ledger(root / "五查运行台账.jsonl").load():
        st = (rec.get("steps") or {}).get(args.step) or {}
        if rec.get("exit") or st.get("fail"):
            facts.append(f"五查 {rec.get('role', '')} {rec.get('ts', '')} 未过，"
                         f"{st.get('fail', 0)} 处 FAIL")
    pubs = [r for r in Ledger(root / "取证事件.jsonl").load()
            if r.get("event") == "publish" and str(r.get("step")) == args.step]
    revised = [r for r in pubs if r.get("revision")]
    if revised:
        facts.append(f"重发 {len(revised)} 次")
    stages = [int(r["stage"]) for r in pubs if r.get("stage") is not None]
    if any(b < a for a, b in zip(stages, stages[1:])):
        facts.append("发布阶段回退过")

    if args.json:
        print(json.dumps({"step": args.step, "facts": facts}, ensure_ascii=False, indent=2))
    elif facts:
        for f in facts:
            print(f"偏差：{f}")
    else:
        print("偏差：无")
    return 0


子命令 = {
    "取引句": 取引句_main,
    "发布": 发布_main,
    "发布链": 发布链_main,
    "读据行": 读据行_main,
    "偏差": 偏差_main,
}


if __name__ == "__main__":
    sys.exit(main())
