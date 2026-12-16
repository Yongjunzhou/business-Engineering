#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""二遍提示词：从判据卡与拆分单生成第二遍只读代理的完整提示词。

用法：
    python 44-二遍提示词.py --card <判据卡> --split <拆分单> --route R-S1 \
        --receipt <回执路径> --body <正文> --lines 1-133 --out <提示词路径>

要点：
    提示词头三行固定为 拆分单、路次、回执，供子代理闸核。
    卡文原样嵌入，两遍共用同一张卡；不给第一遍结果。
    生成件带卡指纹，回执与结果件可回查用的是哪一版卡。
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--card", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--receipt", required=True)
    ap.add_argument("--body", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    card = Path(a.card)
    if not card.is_file():
        print(f"判据卡不存在：{card}")
        return 2
    text = read_text(card)
    fp = hashlib.sha256(card.read_bytes()).hexdigest()[:8]

    body = a.body.replace("\\", "/")
    lines = [
        f"拆分单: {a.split}",
        f"路次: {a.route}",
        f"回执: {a.receipt}",
        "",
        f"只读 `{body}` 的第 {a.lines} 行。不要读任何其他文件，不要读扫描单。",
        "",
        "按下面这张判据卡逐句找毛病，卡外的说法不算毛病。",
        "",
        text.strip(),
        "",
        f"判据卡指纹：{fp}",
        "",
        "把结果写进上面的回执路径，格式：",
        "",
        f"# 第二遍扫描回执 {a.route}",
        f"路次：{a.route}",
        "",
        "| 句子在正文里的行号 | 原句 | 类别 | 理由 |",
        "|---|---|---|---|",
        "（只列卡内条目，每处一句理由）",
        "",
        "共 N 处。",
    ]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已生成 {out}")
    print(f"判据卡指纹 {fp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
