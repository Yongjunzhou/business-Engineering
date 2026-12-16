#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收口五问核对：7.4 的五问须逐行有实答，确认件七项齐。

核三件：
1. 五问表五行，答案不得为空、不得写待确认、待答、未答。
2. 每行证据能解析为「路径:行号」，文件可从步目录或任务根打开。
3. 步目录至少一份「收口确认*.md」，七项齐，答复写明可以收口或同意。

用法：python 54-收口五问核对.py <D-1-3 文件> [--task-root <根>]
退出码：0 过；1 失败；2 用法错误。
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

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


def main() -> int:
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
