#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落证核对：正文里的例子、引用、读数与删改记录，逐行回源。

用法：
    python 42-落证核对.py <D-1-3.md> --task-root <任务根> [--report]

四张表：
    落证表   块 | 例子 | 正文行 | 框架行
    引用表   编号 | 登记行 | 正文行
    读数表   值 | 出处
    改动记录 改动 | 原句 | 改前件

判据：
    1. 落证表每块一行，例子不空；正文行落在该块标题与下一个二级标题之间；
       框架行打开后含该块题。
    2. 引用表覆盖登记文件里的全部编号；每个编号在正文行找得到。
    3. 读数表每行的值在出处的行内逐字找得到。
    4. 改动记录里出现删去、删除、删掉、清理的，必须有原句与改前件；
       原句在改前件里找得到，在正文里找不到。
    5. 正文行数、汉字数若在结果件里写了，须与实际一致。

退出码：0 全过；1 有失败；2 用法或读取错误。--report 只报告。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, parse_tables, read_text  # noqa: E402

DEL_WORDS = ("删去", "删除", "删掉", "清理")
RID = re.compile(r"R-\d+")


def cells_of(row):
    return row[1] if isinstance(row, tuple) else row


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def table_with(tables, *cols):
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def resolve(text, step, task_root):
    p = Path(text.strip())
    if p.is_absolute():
        return p if p.is_file() else None
    for base in (step, task_root, Path(ROOT)):
        c = (base / p).resolve()
        if c.is_file():
            return c
    return None


def loc(text):
    """解析 path:line 或 path 第 line 行。"""
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", text)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def line_at(path, n):
    lines = read_text(path).splitlines()
    return lines[n - 1] if 1 <= n <= len(lines) else None


def section_range(body_lines, block):
    start = None
    for i, s in enumerate(body_lines, 1):
        if s.startswith("## ") and block in s:
            start = i
            break
    if start is None:
        return None
    end = len(body_lines)
    for i in range(start + 1, len(body_lines) + 1):
        if body_lines[i - 1].startswith("## "):
            end = i - 1
            break
    return start, end


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    d3 = Path(a.d3)
    if not d3.is_file():
        print(f"结果件不存在：{d3}")
        return 2
    step = d3.parent
    task_root = Path(a.task_root)
    text = read_text(d3)
    tables = parse_tables(text)
    fails: list[str] = []

    # ---------------- 落证表
    land = table_with(tables, "块", "正文行")
    body_path = None
    if land is None:
        fails.append("缺落证表：块 | 例子 | 正文行 | 框架行")
    else:
        rows = land["rows"]
        if len(rows) < 3:
            fails.append(f"落证表不足三块：{len(rows)} 行")
        for _, cells in rows:
            block = get(cells, land["header"], "块")
            frame_block = get(cells, land["header"], "框架块") or block
            example = get(cells, land["header"], "例子")
            body_spec = get(cells, land["header"], "正文行")
            frame_spec = get(cells, land["header"], "框架行")
            if not block:
                fails.append("落证表有行缺块名")
                continue
            if not example or example in ("无", "—"):
                fails.append(f"{block} 缺例子")
            bp, bl = loc(body_spec)
            if not bp or not bl:
                fails.append(f"{block} 正文行不可解析：{body_spec or '空'}")
                continue
            bfile = resolve(bp, step, task_root)
            if bfile is None:
                fails.append(f"{block} 正文打不开：{bp}")
                continue
            body_path = body_path or bfile
            line = line_at(bfile, bl)
            if not line or not line.strip():
                fails.append(f"{block} 正文行越界或为空：{bp}:{bl}")
                continue
            rng = section_range(read_text(bfile).splitlines(), block)
            if rng is None:
                fails.append(f"{block} 在正文里找不到块题")
            elif not (rng[0] <= bl <= rng[1]):
                fails.append(f"{block} 正文行 {bl} 不在块段 {rng[0]}-{rng[1]}")
            fp, fl = loc(frame_spec)
            if not fp or not fl:
                fails.append(f"{block} 框架行不可解析：{frame_spec or '空'}")
                continue
            ffile = resolve(fp, step, task_root)
            if ffile is None:
                fails.append(f"{block} 框架件打不开：{fp}")
                continue
            fline = line_at(ffile, fl)
            if not fline or frame_block not in fline:
                fails.append(f"{block} 框架行 {fp}:{fl} 里没有 {frame_block}")

    # ---------------- 引用表
    cite = table_with(tables, "编号", "正文行")
    if cite is None:
        fails.append("缺引用表：编号 | 登记行 | 正文行")
    else:
        registry: set[str] = set()
        for _, cells in cite["rows"]:
            spec = get(cells, cite["header"], "登记行")
            fp, fl = loc(spec)
            if not fp or not fl:
                continue
            ffile = resolve(fp, step, task_root)
            if ffile is None:
                fails.append(f"登记件打不开：{fp}")
                continue
            for t in parse_tables(read_text(ffile)):
                if "编号" in t["header"]:
                    for _, rc in t["rows"]:
                        v = get(rc, t["header"], "编号")
                        if RID.fullmatch(v.strip()):
                            registry.add(v.strip())
        listed = set()
        for _, cells in cite["rows"]:
            rid = get(cells, cite["header"], "编号").strip()
            listed.add(rid)
            bp, bl = loc(get(cells, cite["header"], "正文行"))
            if not bp or not bl:
                fails.append(f"引用 {rid or '空'} 正文行不可解析")
                continue
            bfile = resolve(bp, step, task_root)
            if bfile is None:
                fails.append(f"引用 {rid} 正文打不开：{bp}")
                continue
            line = line_at(bfile, bl)
            if not line or rid not in line:
                fails.append(f"引用 {rid} 不在正文行 {bp}:{bl}")
        missing = sorted(registry - listed)
        if missing:
            fails.append("引用表漏登记：" + "、".join(missing))
        extra = sorted(listed - registry)
        if extra:
            fails.append("引用表多出登记外的编号：" + "、".join(extra))

    # ---------------- 读数表
    read = table_with(tables, "值", "出处")
    if read is None:
        fails.append("缺读数表：值 | 出处")
    else:
        for _, cells in read["rows"]:
            value = get(cells, read["header"], "值").strip()
            spec = get(cells, read["header"], "出处")
            if not value:
                fails.append("读数表有行缺值")
                continue
            fp, fl = loc(spec)
            if not fp or not fl:
                fails.append(f"读数 {value} 出处不可解析：{spec or '空'}")
                continue
            ffile = resolve(fp, step, task_root)
            if ffile is None:
                fails.append(f"读数 {value} 出处打不开：{fp}")
                continue
            line = line_at(ffile, fl) or ""
            norm = lambda s: re.sub(r"\s+", "", s)
            if norm(value) not in norm(line):
                fails.append(f"读数 {value} 不在出处行 {fp}:{fl}")

    # ---------------- 删改记录
    pre_spec = ""
    for t in tables:
        h = t["header"]
        if "改前件" in h:
            for _, cells in t["rows"]:
                if not pre_spec:
                    pre_spec = get(cells, h, "改前件")
        if "改动" not in h and "类别" not in h:
            continue
        for _, cells in t["rows"]:
            joined = " ".join(cells)
            if not any(w in joined for w in DEL_WORDS):
                continue
            old = get(cells, h, "原句")
            spec = get(cells, h, "改前件")
            if not old or not spec:
                fails.append(f"删改记录缺原句或改前件：{joined[:30]}")
                continue
            pre = resolve(spec, step, task_root)
            if pre is None:
                fails.append(f"改前件打不开：{spec}")
                continue
            if old not in read_text(pre):
                fails.append(f"原句不在改前件里：{old[:30]}")
            if body_path and old in read_text(body_path):
                fails.append(f"原句仍在正文里：{old[:30]}")

    if any(w in text for w in DEL_WORDS) and not pre_spec:
        fails.append("出现删改字样但没有改前件，删改不可复核")
    if pre_spec and body_path:
        pre = resolve(pre_spec, step, task_root)
        for m in re.finditer(r"删(?:去|除|掉)(?:一处)?\s*[“「]([^”」]+)[”」]", text):
            old = m.group(1).strip()
            if pre is None:
                continue
            if old in read_text(body_path):
                fails.append(f"删改原句仍在正文里：{old}")
            if old not in read_text(pre):
                fails.append(f"删改原句不在改前件里：{old}")

    # ---------------- 行数与汉字数
    if body_path is not None:
        body_text = read_text(body_path)
        n_lines = len(body_text.splitlines())
        n_cjk = len(re.findall(r"[一-鿿]", body_text))
        for m in re.finditer(r"(\d+)\s*行", text):
            n = int(m.group(1))
            if n != n_lines and n > 10:
                fails.append(f"行数不符：写 {n}，实际 {n_lines}")
        for m in re.finditer(r"(\d+)\s*汉字", text):
            n = int(m.group(1))
            if n != n_cjk:
                fails.append(f"汉字数不符：写 {n}，实际 {n_cjk}")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"合计 {len(fails)} 条")
    if a.report:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
