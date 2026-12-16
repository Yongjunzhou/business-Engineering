#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读者提示词：只从标题清单生成标准提示词，供子代理读者使用。

用法：python 36-读者提示词.py --task-root <根> --title-source <3.4 D-1-3> \
        --route R-1 --out <提示词路径>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--title-source", default="")
    ap.add_argument("--route", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kind", choices=["titles", "body"], default="titles",
                    help="titles 走标题清单（3.5）；body 走全篇正文三问（7.2 真读者）")
    ap.add_argument("--source", default="", help="kind=body 时的正文路径")
    args = ap.parse_args()

    root = Path(args.task_root)
    body_text = ""
    if args.kind == "body":
        if not args.source:
            print("kind=body 须 --source 正文")
            return 2
        src = Path(args.source)
        if not src.is_absolute():
            src = root / args.source
        if not src.is_file():
            print(f"正文打不开：{src}")
            return 2
        body_text = read_text(src)
        titles = []
    else:
        if not args.title_source:
            print("kind=titles 须 --title-source 标题清单")
            return 2
        src = Path(args.title_source)
        if not src.is_absolute():
            src = root / args.title_source
        if not src.is_file():
            print(f"标题清单打不开：{src}")
            return 2
        table = next((t for t in parse_tables(read_text(src)) if "题面" in t["header"]), None)
        if table is None:
            print("标题清单缺题面表")
            return 2
        titles = []
        for _, cells in table["rows"]:
            i = table["header"].index("题面")
            if i < len(cells) and cells[i].strip():
                titles.append(cells[i].strip())

    if args.kind == "body":
        import hashlib
        fp = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
        lines = [
            f"读者提示词 {args.route}",
            "",
            "你未参与这份文档的编写。请把下面这份正文从头到尾读一遍，不查背景材料，不猜作者意图。",
            "读的时候只留意三处：哪一处你会去请教别人，哪一处你会自己猜，哪一处你不敢照着做。",
            "读完只回答三问，各写一处，写清句子原文；不评论文采，不改判据。",
            "",
            "| 项目 | 内容 |",
            "|---|---|",
            f"| 文档 | {args.source.replace(chr(92), '/')} |",
            f"| 指纹 | {fp} |",
            f"| 行数 | {len(body_text.splitlines())} |",
            "",
            "输出：",
            "一、会去请教别人：哪一处，为什么。",
            "二、会自己猜：哪一处，你猜了什么。",
            "三、不敢照着做：哪一处，担心什么。",
            "",
        ]
    else:
        lines = [
            f"读者提示词 {args.route}",
            "",
            "你未参与这份文档的编写。只读下列标题，不读正文，不猜作者结论。",
            "请逐块用一句话说“这一部分讲什么”；逐节标出补字、猜词、回看、说不出口；",
            "卡住的题只给题面改法，不改判据。",
        "",
        "| 序号 | 标题 |",
        "|---|---|",
    ]
    for i, title in enumerate(titles, 1):
        lines.append(f"| {i} | {title} |")
    if args.kind != "body":
        lines += [
            "",
            "输出：块题 | 节题 | 我读到这一部分讲什么 | 卡点 | 建议题面。",
            "最后写：会去请教别人、会自己猜、不敢照着做，各一处。",
            "",
        ]
    body = "\n".join(lines)
    text = "<<<读者提示词开始>>>\n" + body + "<<<读者提示词结束>>>\n"
    out = Path(args.out)
    if not out.is_absolute():
        out = root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"已生成 {out}，标题 {len(titles)} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
