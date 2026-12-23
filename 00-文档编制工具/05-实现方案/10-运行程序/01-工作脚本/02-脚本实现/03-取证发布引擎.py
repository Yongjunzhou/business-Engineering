#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取证：取引句与发布产出。

用法：
    python 03-取证发布.py 取引句 --step 1.2 --file <源文件> --lines 573-577 --for "内涵与道理" --task-root <任务根> [--match 关键词]
    python 03-取证发布.py 发布 --step 1.2 --from <暂存稿> --out <产出路径> --task-root <任务根>
    python 03-取证发布.py 发布链 --step 1.2 --stage-dir <暂存目录> --task-root <任务根> [--dry-run]
    python 03-取证发布.py 读据行 --task-root <任务根> --read-id r1 [--read-id r2] [--out <文件>]
    python 03-取证发布.py 偏差 --task-root <任务根> --step 1.2 [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, ensure_utf8, find_process_doc, find_task_root, new_run_id,
    parse_ranges, publish_stages, read_json_file, read_text, run_process, sha8, session_id,
)
from 依赖守卫 import 依赖缺失  # noqa: E402


REPO = Path(__file__).resolve().parents[5]
BROKER = Path(__file__).resolve().parents[1] / "01-命令入口" / "10-发布代理.py"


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
    try:
        return 子命令[name]()
    except 依赖缺失 as exc:
        print(str(exc), file=sys.stderr)
        return 2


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


def _take_quote(task_root: Path, step: str, file_arg: str, lines_arg: str,
                intent: str, match: str | None = None) -> tuple[int, dict]:
    """取一条引句并记读事件；返回退出码与记录。"""
    src = resolve_input(file_arg, task_root)
    if not src.is_file():
        print(f"文件不存在：{src}")
        return 2, {}
    ranges = parse_ranges(lines_arg)
    if not ranges:
        print(f"行号不可解析：{lines_arg}")
        return 2, {}
    a, b = ranges[0]
    lines = read_text(src).splitlines()
    if a < 1 or b > len(lines):
        print(f"行段越界：{a}-{b}，文件共 {len(lines)} 行")
        return 2, {}
    ln, quote = pick(lines, a, b, match)
    if not quote:
        print("行段内没有可取的句子")
        return 1, {}
    fp = sha8(src)
    read_id = new_run_id()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rel = src.relative_to(task_root) if src.is_relative_to(task_root) else src
    snap_dir = task_root / "读据快照"
    snap_dir.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    snap = snap_dir / f"{src.stem}-{fp}{src.suffix}"
    if not snap.is_file():
        snap.write_bytes(raw)
    sid = session_id()
    Ledger(task_root / "取证事件.jsonl").append({
        "event": "read",
        "read_id": read_id,
        "会话号": sid,
        "session": sid,
        "step": step,
        "file": str(rel).replace("\\", "/"),
        "lines": [a, b],
        "quote_line": ln,
        "quote": quote,
        "fp": fp,
        "intent": intent,
        "ts": now,
    })
    rel_s = str(rel).replace("\\", "/")
    return 0, {"read_id": read_id, "file": rel_s, "lines": [a, b], "ln": ln,
                "fp": fp, "quote": quote, "intent": intent}


def _取引句_all(task_root: Path, step: str) -> int:
    st = read_json_file(task_root / "批次状态.json")
    mp = Path(str(st.get("manifest") or ""))
    if not mp.is_file():
        mp = task_root / "清单" / "执行清单.json"
    if not mp.is_file():
        print("取引句批读找不到执行清单：批次状态未记 manifest，任务根也无 清单/执行清单.json")
        return 2
    try:
        manifest = json.loads(read_text(mp))
    except Exception as exc:
        print(f"执行清单读不了：{exc}")
        return 2
    steps = [s for s in (manifest.get("steps") or []) if str(s.get("id")) == str(step)]
    if not steps:
        print(f"执行清单里没有步 {step}")
        return 2
    reqs = [r for r in (steps[0].get("required_reading") or []) if isinstance(r, dict)]
    if not reqs:
        print(f"步 {step} 没有必读依据")
        return 2
    print(f"批读必读依据：步 {step}，共 {len(reqs)} 条")
    fails = 0
    for i, r in enumerate(reqs, 1):
        path = str(r.get("path") or "").strip()
        a, b = r.get("start"), r.get("end")
        intent = str(r.get("purpose") or r.get("kind") or "必读")
        if not path or not a or not b:
            print(f"[{i}/{len(reqs)}] 跳过：必读项缺路径或行段")
            fails += 1
            continue
        print(f"\n[{i}/{len(reqs)}] {path} 行 {a}-{b} — {intent}")
        rc, rec = _take_quote(task_root, step, path, f"{a}-{b}", intent, None)
        if rc:
            print(f"  FAIL 取引句退出 {rc}")
            fails += 1
            continue
        print(f"  read_id {rec['read_id']}")
        print(f"  file    {rec['file']}")
        print(f"  lines   {rec['lines'][0]}-{rec['lines'][1]}（引句在第 {rec['ln']} 行）")
        print(f"  fp      {rec['fp']}")
        print(f"  quote   {rec['quote']}")
    print(f"\n批读完成：共 {len(reqs)} 条，成功 {len(reqs) - fails}，失败 {fails}")
    return 0 if fails == 0 else 1


def 取引句_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--file", default="")
    ap.add_argument("--lines", default="")
    ap.add_argument("--for", dest="intent", default="")
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--match", default=None)
    ap.add_argument("--all-required", action="store_true",
                    help="按执行清单本步 required_reading 批量取引句")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if args.all_required:
        return _取引句_all(task_root, args.step)
    if not (args.file and args.lines and args.intent):
        print("取引句须 --file、--lines 与 --for；批读用 --all-required（按执行清单本步必读）")
        return 2
    rc, rec = _take_quote(task_root, args.step, args.file, args.lines, args.intent, args.match)
    if rc:
        return rc
    print(f"read_id {rec['read_id']}")
    print(f"file    {rec['file']}")
    print(f"lines   {rec['lines'][0]}-{rec['lines'][1]}（引句在第 {rec['ln']} 行）")
    print(f"fp      {rec['fp']}")
    print(f"quote   {rec['quote']}")
    print("\n可粘贴的读据行（起止时间请当场填）：")
    print(f"| 1 | {rec['file']} | {rec['ln']} | {rec['fp']} "
          f"|  |  | {rec['quote']} |")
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

    if not BROKER.is_file():
        print(f"发布 broker 不存在：{BROKER}；正本只由 broker 写，拒发布。")
        return 2

    payload = {
        "step": args.step,
        "from": args.src,
        "out": args.out,
        "task_root": str(task_root),
        "revision": args.revision,
        "reason": args.reason.strip(),
    }
    st = read_json_file(task_root / "批次状态.json")
    for key in ("nonce", "token_expires"):
        if st.get(key):
            payload[key] = st[key]
    return _broker(payload)

INFRA = ("路由卡", "停点动作清单", "审查拆分单", "修订说明")
INFRA_RECEIPT = ("审查回执", "冷读回执", "对抗回执", "代理回执", "回执-R", "回执R")


def _broker(payload: dict) -> int:
    if not BROKER.is_file():
        print(f"发布 broker 不存在：{BROKER}；正本只由 broker 写，拒发布。")
        return 2
    r = run_process(
        [sys.executable, str(BROKER), "正本"],
        input_text=json.dumps(payload, ensure_ascii=False), timeout=120,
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
            sd = read_json_file(st)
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
    ap.add_argument("--format", choices=["读据", "研读记录"], default="读据")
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
        if args.format == "研读记录":
            rows.append(f"|  | {rec.get('file', '')} | {span} |  |  | {rid} |")
        else:
            rows.append(f"| {rec.get('file', '')} | {span} | {rec.get('fp', '')} | {rid} | {quote} |")
    if missing:
        print("读据行：read_id 不在台账：" + "、".join(missing))
        return 1
    if args.format == "研读记录":
        text = ("| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
                "|---|---|---|---|---|---|\n" + "\n".join(rows))
    else:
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
