#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""偷懒监视：自检、检查、停点清单。

用法：
    python 17-偷懒监视.py 自检 --task-root <任务根>
    python 17-偷懒监视.py 检查 --task-root <任务根> [--step-dir <步目录>]
    python 17-偷懒监视.py 停点清单 --task-root <任务根> [--out <清单.md>]

判据：3.4 四类偷懒；P-08 防偷懒；7.3 停点抽检；B-18 停点动作与产出清单。
只读台账与产出，只报不改。红灯退出码 2，黄灯绿灯退出码 0。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

MECH = "机械"
HUMAN = "人做"
RED = "红"
YELLOW = "黄"
COLUMNS = ("文档编号", "文档名称", "文档行数", "变更行数", "变更说明")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def tables(text: str):
    block: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def action_rows(task_root: Path) -> list[dict]:
    paths = sorted(task_root.rglob("停点动作清单.md"))
    if not paths:
        return []
    path = paths[0]
    text = path.read_text(encoding="utf-8", errors="replace")
    for block in tables(text):
        if len(block) < 2:
            continue
        header = cells(block[0])
        if "动作名称" in header and "办理状态" in header:
            out = []
            for line in block[2:]:
                cs = cells(line)
                if len(cs) < len(header):
                    cs += [""] * (len(header) - len(cs))
                out.append(dict(zip(header, cs)))
            return out
    return []


def flag(flags: list[dict], kind: str, severity: str, step: str, evidence: str) -> None:
    flags.append({
        "flag_id": f"F-{len(flags) + 1:04d}",
        "ts": now(),
        "type": kind,
        "severity": severity,
        "step": step,
        "evidence": evidence,
        "status": "未闭合",
    })


def append_jsonl(path: Path, records: list[dict]) -> None:
    prev = ""
    if path.is_file():
        lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        if lines:
            try:
                prev = json.loads(lines[-1]).get("hash", "")
            except Exception:
                prev = ""
    with path.open("a", encoding="utf-8") as fh:
        for rec in records:
            body = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            rec["prev_hash"] = prev
            digest = hashlib.sha256((prev + body).encode("utf-8")).hexdigest()
            rec["hash"] = digest[:16]
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            prev = rec["hash"]


def ledger_rc(task_root: Path) -> int | None:
    path = task_root / "五查运行台账.jsonl"
    if not path.is_file():
        return None
    lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    for line in reversed(lines[-20:]):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        for key in ("rc", "exit", "code", "returncode"):
            if key in rec:
                try:
                    val = int(rec[key])
                except Exception:
                    continue
                if val != 0:
                    return val
    return 0


def md_files(task_root: Path) -> list[Path]:
    skip = {"临时", "_archive", "归档"}
    out = []
    for p in sorted(task_root.rglob("*.md")):
        if any(part in skip for part in p.parts):
            continue
        if p.name.startswith("偷懒监视") or p.name.startswith("停点产出清单"):
            continue
        out.append(p)
    return out


def check(task_root: Path, step_dir: Path | None) -> int:
    flags: list[dict] = []
    rows = action_rows(task_root)
    if not rows:
        flag(flags, "跳步", RED, "停点", "停点动作清单缺失或没有动作表")
    for row in rows:
        status = (row.get("办理状态") or "").strip()
        category = (row.get("执行类别") or "").strip()
        name = (row.get("动作名称") or "").strip()
        evidence = (row.get("证据位置") or "").strip()
        if status == "未办":
            kind = "跳步" if category == MECH else "浅做"
            sev = RED if category == MECH else YELLOW
            flag(flags, kind, sev, name, f"未办：{name}")
        elif status == "已办" and evidence in ("", "无"):
            flag(flags, "表演做", RED, name, f"已办但无证据：{name}")
        elif status == "不适用" and not evidence:
            flag(flags, "浅做", YELLOW, name, f"不适用但未写理由：{name}")

    rc = ledger_rc(task_root)
    if rc is None:
        flag(flags, "跳步", RED, "台账", "五查运行台账缺失")
    elif rc != 0:
        flag(flags, "假做", YELLOW, "台账", f"五查台账最近失败，退出码 {rc}")

    if step_dir and step_dir.is_dir():
        docs = [p for p in step_dir.rglob("*.md")]
        if not docs:
            flag(flags, "跳步", RED, step_dir.name, "步目录没有 Markdown 产出")
        for p in docs:
            if p.stat().st_size == 0:
                flag(flags, "表演做", RED, p.name, "产出为空文件")

    append_jsonl(task_root / "偷懒监视.jsonl", flags)
    red = sum(1 for x in flags if x["severity"] == RED)
    yellow = sum(1 for x in flags if x["severity"] == YELLOW)
    lines = ["# 偷懒监视", "", f"> 时间：{now()}｜红 {red}｜黄 {yellow}｜绿 {max(0, len(flags) - red - yellow)}", ""]
    lines += ["| 旗标 | 类型 | 等级 | 步骤 | 证据 | 状态 |", "|---|---|---|---|---|---|"]
    for x in flags:
        lines.append(f"| {x['flag_id']} | {x['type']} | {x['severity']} | {x['step']} | {x['evidence']} | {x['status']} |")
    (task_root / "偷懒监视.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"偷懒监视：红 {red}，黄 {yellow}，共 {len(flags)} 条")
    return 2 if red else 0


def line_hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def snapshot_path(task_root: Path) -> Path:
    return task_root / "停点快照.json"


def doc_no(p: Path, root: Path) -> str:
    rel = p.relative_to(root)
    parent = rel.parts[0] if len(rel.parts) > 1 else ""
    m = re.match(r"^(\d+)", p.stem)
    prefix = m.group(1) if m else ""
    if parent and prefix:
        pm = re.match(r"^(\d+)", parent)
        return f"{pm.group(1) if pm else parent}-{prefix}"
    return prefix or p.stem


def stop_list(task_root: Path, out: Path) -> int:
    old = {}
    sp = snapshot_path(task_root)
    if sp.is_file():
        try:
            old = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    rows = []
    total_unchanged = 0
    for p in md_files(task_root):
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        hs = [line_hash(x) for x in lines]
        rel = p.relative_to(task_root).as_posix()
        prev = old.get(rel)
        if prev and prev.get("hashes") == hs:
            total_unchanged += 1
            continue
        if prev:
            sm = difflib.SequenceMatcher(None, prev.get("hashes", []), hs, autojunk=False)
            changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
            note = "改动"
        else:
            changed = len(lines)
            note = "新建"
        rows.append((doc_no(p, task_root), p.stem, len(lines), changed, note))
    rows.sort()
    body = ["# 停点产出清单", "", f"> 时间：{now()}｜产出 {len(rows)} 份｜未动 {total_unchanged} 份", "",
            "| 文档编号 | 文档名称 | 文档行数 | 变更行数 | 变更说明 |", "|---|---|---|---|---|"]
    for r in rows:
        body.append("| " + " | ".join(str(x) for x in r) + " |")
    out.write_text("\n".join(body) + "\n", encoding="utf-8")
    snap = {}
    for p in md_files(task_root):
        rel = p.relative_to(task_root).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        snap[rel] = {"lines": len(text.splitlines()), "hashes": [line_hash(x) for x in text.splitlines()]}
    sp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    print(f"停点清单：产出 {len(rows)} 份，未动 {total_unchanged} 份，写到 {out}")
    return 0


def self_test(task_root: Path) -> int:
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    probe = task_root / ".监视自检.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        print(f"任务根不可写：{exc}")
        return 2
    print("偷懒监视自检通过")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("自检")
    p1.add_argument("--task-root", required=True)
    p2 = sub.add_parser("检查")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--step-dir", default="")
    p3 = sub.add_parser("停点清单")
    p3.add_argument("--task-root", required=True)
    p3.add_argument("--out", default="")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if args.cmd == "自检":
        return self_test(root)
    if args.cmd == "检查":
        step = Path(args.step_dir).resolve() if args.step_dir else None
        return check(root, step)
    out = Path(args.out).resolve() if args.out else root / "停点产出清单.md"
    return stop_list(root, out)


if __name__ == "__main__":
    sys.exit(main())
