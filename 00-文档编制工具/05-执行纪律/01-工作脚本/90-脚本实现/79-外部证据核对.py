#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部证据与模板复制核对：查自证空洞、跨步模板复制与外部记录来源。

用法：
    python 79-外部证据与模板核对.py --task-root <任务根> [--step-dir <步目录>] [--require-external]

退出码：0 通过；1 有发现；2 用法或读取错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text, ROOT  # noqa: E402

SKIP_DIRS = {"快照", "读据快照", "临时", ".git", "__pycache__"}
SELF_WORDS = ("主笔", "AI", "Claude", "模型", "助手", "作者", "自查")
HOLLOW_RE = re.compile(
    r"(结论|结果|判定|处置)?\s*[：:]\s*(通过|同意|已读|无缺陷)\s*$"
    r"|(?:五查|自查|自检|自评|检查|审核|审查|核对)(?:结果|结论)?\s*[：:]?\s*"
    r"(?:全部)?(?:通过|合格|无误|无缺陷)\s*[。！!]?\s*$"
    r"|(?:本步|本稿|本件|本文)(?:产出)?\s*(?:已)?(?:通过|合格|无误)\s*[。！!]?\s*$")
EVIDENCE_RE = re.compile(r"(read_id|nonce|会话|指纹|测验人|真任务|确认人|37-|确认事件|取证事件|回执|第\s*\d+\s*轮)")


def norm_line(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^[#>*\-\s]+", "", s)
    s = s.strip("|").strip()
    s = re.sub(r"\s+", "", s)
    return s


def md_files(root: Path) -> list[Path]:
    out = []
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*.md")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        out.append(p)
    return out


def step_of(root: Path, p: Path) -> str:
    try:
        rel = p.relative_to(root)
    except Exception:
        return ""
    if len(rel.parts) >= 2 and re.fullmatch(r"\d+(?:\.\d+)+", rel.parts[0]):
        return rel.parts[0]
    return ""


def check_template_copy(root: Path) -> list[str]:
    by_line: dict[str, set[str]] = {}
    for p in md_files(root):
        st = step_of(root, p)
        if not st:
            continue
        for line in read_text(p).splitlines():
            n = norm_line(line)
            if len(n) < 20 or not re.search(r"[一-鿿]", n):
                continue
            if "D-1-" in n or n.startswith("表") or "转换单元声明" in n:
                continue
            by_line.setdefault(n, set()).add(st)
    hits = []
    for n, steps in by_line.items():
        if len(steps) >= 2:
            hits.append(f"跨步模板复制：{sorted(steps)} 重复同一句：{n[:60]}")
    return hits[:8]


def check_hollow(dir_roots) -> list[str]:
    if isinstance(dir_roots, (str, Path)):
        dir_roots = [dir_roots]
    out = []
    for dir_root in dir_roots:
        for p in md_files(Path(dir_root)):
            for ln, line in enumerate(read_text(p).splitlines(), 1):
                if HOLLOW_RE.search(line.strip()) and not EVIDENCE_RE.search(line):
                    out.append(f"自证空洞：{p.name}:{ln} 只有结论没有外部证据：{line.strip()[:60]}")
                    if len(out) >= 8:
                        return out
    return out


def check_external(root: Path, step_dir: Path | None) -> list[str]:
    out = []
    ev = root / "确认事件.jsonl"
    if ev.is_file():
        for ln, line in enumerate(read_text(ev).splitlines(), 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                out.append(f"确认事件第 {ln} 行不是 JSON")
                continue
            if rec.get("event") != "confirm":
                continue
            conf = str(rec.get("confirmer") or "").strip()
            if not conf or conf in ("确认人", "待", "无") or any(x in conf for x in SELF_WORDS):
                out.append(f"自填确认：第 {ln} 行确认人不是实名确认人：{conf or '空'}")
            for k in ("answer", "nonce", "artifact_fp"):
                if not str(rec.get(k) or "").strip():
                    out.append(f"确认事件第 {ln} 行缺 {k}")
    search = [step_dir] if step_dir and step_dir.is_dir() else [root]
    for base in search:
        for p in sorted(base.rglob("*.md")):
            if any(x in p.parts for x in SKIP_DIRS):
                continue
            name = p.name
            txt = read_text(p)
            if name.startswith("D-1-1") or name.startswith("D-1-2") or name.startswith("D-1-4"):
                out.append(f"model 2.0 仍交自填过程件：{p.name}")
            if ("审查回执" in name) or ("语义审查回执" in name):
                if re.search(r"(主笔|Claude|自查)", txt) and not re.search(r"(代理标识|审查代理)", txt):
                    out.append(f"审查回执来源不清或自审：{p.name}")
            if "使用测验" in name:
                for bad in ("见定稿指纹", "见主张表指纹"):
                    if bad in txt:
                        out.append(f"使用测验占位指纹：{p.name} 含 {bad}")
        for p in sorted(base.glob("D-1-4*.md")):
            if "审核人员" in read_text(p) and "主笔" in read_text(p):
                out.append(f"审核记录由主笔自署：{p.name}")
    return out[:12]


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--require-external", action="store_true")
    ap.add_argument("--hollow-root", action="store_true",
                    help="自证空洞连任务根一起扫（模型 2.0 五查用）")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if not root.is_dir():
        print(f"任务根不存在：{root}")
        return 2
    step_dir = Path(args.step_dir).resolve() if args.step_dir else None
    fails: list[str] = []
    fails += check_template_copy(root)
    hollow_roots = [step_dir] if step_dir else [root]
    if args.hollow_root and step_dir and step_dir != root:
        hollow_roots = [step_dir, root]
    fails += check_hollow(hollow_roots)
    if args.require_external:
        fails += check_external(root, step_dir)
    for x in fails:
        print("FAIL " + x)
    print(f"79-外部证据与模板核对：发现 {len(fails)} 项")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
