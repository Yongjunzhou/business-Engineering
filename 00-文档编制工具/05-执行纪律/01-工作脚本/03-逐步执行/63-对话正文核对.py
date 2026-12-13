#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对话正文核对：正文只在对话里、不在文件里的，判 FAIL。

用法：
    python 63-对话正文核对.py --transcript <会话.jsonl> --task-root <根>
        --step-dir <步> [--max-chars 500] [--report]

口径：
    取会话记录里助手消息的 text 块，不取工具调用与工具结果。
    取本步非 D-1 与非基础设施的 md 产出，按空行切段，只取 80 汉字以上的段。
    段原文在助手 text 里逐字命中，累计超过 max-chars，或命中三段以上，判
    「正文只在对话里」。正文短于 80 字一段的，本器不判。默认 500 字，
    一段 500 字以上的正文也判。
    没有会话记录路径的，按 N/A 放行并注明：文件层判不了对话。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

INFRA = ("路由卡", "停点动作清单", "审查拆分单", "审查回执", "读者回执",
         "语义审查回执", "过程审查回执", "内容审查回执", "修订说明")
MIN_PARA = 80


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def assistant_text(path: Path) -> str:
    out: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("type") != "assistant":
            continue
        msg = rec.get("message") or {}
        content = msg.get("content")
        if isinstance(content, str):
            out.append(content)
        elif isinstance(content, list):
            for b in content:
                if isinstance(b, dict) and b.get("type") == "text":
                    out.append(str(b.get("text") or ""))
    return "\n".join(out)


def body_paragraphs(step_dir: Path) -> list[tuple[str, str]]:
    out = []
    for p in sorted(step_dir.glob("*.md")):
        if p.name.startswith("D-1-") or any(k in p.name for k in INFRA):
            continue
        for para in re.split(r"\n\s*\n", read_text(p)):
            t = para.strip()
            if len(norm(t)) >= MIN_PARA:
                out.append((p.name, t))
    return out


def check(transcript: Path, step_dir: Path, max_chars: int) -> list[str]:
    chat = norm(assistant_text(transcript))
    if not chat:
        return []
    hits = []
    for name, para in body_paragraphs(step_dir):
        if norm(para) in chat:
            hits.append((name, len(norm(para))))
    total = sum(n for _, n in hits)
    if total >= max_chars or len(hits) >= 3:
        files = "、".join(dict.fromkeys(n for n, _ in hits))
        return [f"正文出现在对话里：{files}，命中 {len(hits)} 段共 {total} 字"]
    return []


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript", default="")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--max-chars", type=int, default=500)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    step_dir = Path(args.step_dir).resolve()
    if not step_dir.is_dir():
        print(f"步目录不存在：{step_dir}")
        return 2
    tp = Path(args.transcript) if args.transcript else None
    if not tp or not tp.is_file():
        print("N/A  没有会话记录路径；正文是否只在对话里，文件层判不了")
        return 0
    fs = check(tp, step_dir, args.max_chars)
    print(f"对话正文核对：{step_dir.name}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  正文落在文件里"
          + ("，有发现" if fs else "，齐"))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
