#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行号核对：概念不一致与同词同义表引的行，逐行回正文或正本核。

用法：
    python 47-行号核对.py <D-1-3.md> --task-root <任务根> [--body 4.4/正文.md] [--report]

两种表各按表头认：
    不一致表 编号 | 概念 | 分组 | 位置 | 依据 | 依据引文 | 依据出处
        概念须在位置行里；依据引文须在依据出处行里。
    同词表   词 | 本篇用法 | 前序用法 | 再次用法
        三栏里写 文件:行 或「第 N 行」的，该行须含这个词；
        写「仅一次」而正文出现不止一次的，判失败。

用途：5.3 与 5.5 的落行闸。引错行、依据假引、写「仅一次」而实际多次，都在这里露出来。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, ensure_utf8, find_process_doc, parse_tables, read_text,
)

REF = re.compile(r"([^\s：:，；、|「」]+)\s*[:：]\s*(\d+)")
LINE = re.compile(r"第\s*(\d+)\s*行")
ALIAS = {
    "合同": ROOT / "00-文档编制工具" / "05-执行纪律" / "90-设计文档" / "06-步骤运行器.md",
    "改造方案": ROOT / "00-文档编制工具" / "05-执行纪律" / "90-设计" / "工作项模型改造方案.md",
}


def resolve(path_text: str, root: Path) -> Path | None:
    p = Path(path_text)
    if p.is_absolute():
        return p if p.is_file() else None
    for base in (root, ROOT):
        c = (base / path_text).resolve()
        if c.is_file():
            return c
    if path_text in ALIAS and ALIAS[path_text].is_file():
        return ALIAS[path_text]
    if path_text == "1.7":
        c = find_process_doc(root / "1.7", "D-1-3", "1.7")
        if c.is_file():
            return c
    return None


def line_of(path: Path, n: int) -> str:
    lines = read_text(path).splitlines()
    return lines[n - 1] if 1 <= n <= len(lines) else ""


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="4.4/正文.md")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2
    root = Path(args.task_root)
    body_path = resolve(args.body, root)
    if body_path is None:
        print(f"正文打不开：{args.body}")
        return 2
    body = read_text(body_path)
    fails: list[str] = []
    checked = 0

    for t in parse_tables(read_text(d3)):
        h = t["header"]
        if all(c in h for c in ("编号", "概念", "位置", "依据引文", "依据出处")):
            ci, li = h.index("概念"), h.index("位置")
            qi, si = h.index("依据引文"), h.index("依据出处")
            for _, cells in t["rows"]:
                if max(ci, li, qi, si) >= len(cells):
                    continue
                concept, loc = cells[ci].strip(), cells[li].strip()
                quote, src = cells[qi].strip(), cells[si].strip()
                checked += 1
                lp, ln = None, 0
                m = REF.search(loc)
                if m:
                    lp, ln = resolve(m.group(1), root), int(m.group(2))
                if lp is None or not ln:
                    fails.append(f"不一致表位置不可解析：{loc}")
                else:
                    line = line_of(lp, ln)
                    if not line:
                        fails.append(f"不一致表行号越界：{loc}")
                    elif concept not in line:
                        fails.append(f"不一致表该行没有「{concept}」：{loc}")
                qp, qn = None, 0
                m = REF.search(src)
                if m:
                    qp, qn = resolve(m.group(1), root), int(m.group(2))
                if qp is None or not qn:
                    fails.append(f"依据出处不可解析：{src}")
                elif not quote:
                    fails.append(f"依据引文为空：{src}")
                elif quote not in line_of(qp, qn):
                    fails.append(f"依据引文不在出处行：{src}")
        elif all(c in h for c in ("词", "本篇用法", "前序用法", "再次用法")):
            wi = h.index("词")
            cols = [h.index(c) for c in ("本篇用法", "前序用法", "再次用法")]
            for _, cells in t["rows"]:
                if wi >= len(cells):
                    continue
                word = cells[wi].strip()
                checked += 1
                for ci in cols:
                    if ci >= len(cells):
                        continue
                    cell = cells[ci].strip()
                    if not cell:
                        fails.append(f"「{word}」有一栏为空")
                        continue
                    if "仅一次" in cell and body.count(word) > 1:
                        fails.append(f"「{word}」写仅一次，正文出现 {body.count(word)} 次")
                    for m in REF.finditer(cell):
                        p, n = resolve(m.group(1), root), int(m.group(2))
                        if p is None:
                            fails.append(f"「{word}」引件打不开：{m.group(0)}")
                        elif word not in line_of(p, n):
                            fails.append(f"「{word}」不在 {m.group(0)}")
                    for m in LINE.finditer(cell):
                        n = int(m.group(1))
                        if n > 0 and word not in line_of(body_path, n):
                            fails.append(f"「{word}」不在第 {n} 行")

    print(f"核对 {checked} 行，失败 {len(fails)} 条")
    for f in fails:
        print(f"[FAIL] {f}")
    return 0 if args.report or not fails else 1


if __name__ == "__main__":
    sys.exit(main())
