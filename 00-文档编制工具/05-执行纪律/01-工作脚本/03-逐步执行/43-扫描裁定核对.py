#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描裁定核对：扫描单与第二遍回执、裁定表、账目、抽句逐项对。

用法：
    python 43-扫描裁定核对.py <D-1-3.md> --task-root <任务根> [--report]

判据：
    1. 扫描单每行的类别是「无」或六类之一；不许写「按裁定改写」一类自造类别。
    2. 第二遍回执报过的句子，扫描单处置只许「改写」或「判留」；写「保留」即失败。
       判留的理由要写口径，不能写「无六类毛病」这类干净话。
    3. 结果件要有裁定表：原句、代理类别、裁定、依据；报过的句子逐条在表里。
    4. 结果件写的判留条数、改写条数，要与扫描单行数相等。
    5. 抽十句要正好十处，每处落在正文的散文行，不许落在标题、表格、引文块。

退出码：0 全过；1 有失败；2 用法或读取错误。--report 只报告。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, normalize, parse_tables, read_text, sha8  # noqa: E402

CLASSES = {"无", "把关系压成动作", "自造流程词", "物当施动者",
           "计数动词压缩", "单字名词与动词", "量词与指代"}
TOOL_WORDS = ("工具", "代码", "脚本", "卡", "表", "台账", "done",
              "回执", "闸门", "五查", "核对", "登记")
CARD_PATH = ROOT / "00-文档编制工具" / "05-执行纪律" / "90-设计" / "扫描判据卡.md"
# 口径一只许配物当施动者；其余类别只许口径二或改写
BASIS_BY_CLASS = {"物当施动者": ("口径一", "口径二")}
DEFAULT_BASES = ("口径二",)
DISPOSALS = {"改写", "判留", "保留"}
CLEAN_REASON = "无六类毛病"
CRITERION_WORDS = ("工具", "代码", "脚本", "术语", "定义", "判据", "口径", "执行")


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


def prose_lines(path: Path) -> list[int]:
    out: list[int] = []
    in_code = False
    for no, raw in enumerate(read_text(path).splitlines(), 1):
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if not line or line.startswith(("#", "|", ">", "---")):
            continue
        if re.search(r"[一-鿿]", line):
            out.append(no)
    return out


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
    text = read_text(d3)
    fails: list[str] = []
    if CARD_PATH.is_file():
        card_fp = sha8(CARD_PATH)
        if "判据卡" not in text or card_fp not in text:
            fails.append(f"结果件未记判据卡指纹：{card_fp}")
    for sec in ("扫描范围", "抽检记录"):
        if f"## {sec}" not in text:
            fails.append(f"结果件缺{sec}段")

    scan = step / "扫描单.md"
    if not scan.is_file():
        print(f"缺扫描单：{scan}")
        return 1
    st = table_with(parse_tables(read_text(scan)), "句序", "原句", "类别")
    if st is None:
        print("扫描单缺表头：句序 | 原句 | 类别 | 处置 | 理由")
        return 1

    # 第二遍回执报过的句子
    flagged: dict[str, str] = {}
    for p in sorted(step.glob("第二遍回执-*.md")):
        for t in parse_tables(read_text(p)):
            if "原句" in t["header"] and "类别" in t["header"]:
                for _, cells in t["rows"]:
                    s = get(cells, t["header"], "原句")
                    c = get(cells, t["header"], "类别")
                    if s:
                        flagged[normalize(s)] = c

    # 1 与 2；处置列写「保留」「判留」或改后的句子
    n_rew, n_keep = 0, 0
    for _, cells in st["rows"]:
        cls = get(cells, st["header"], "类别")
        disp = get(cells, st["header"], "处置")
        why = get(cells, st["header"], "理由")
        s = get(cells, st["header"], "原句")
        if cls not in CLASSES:
            fails.append(f"类别不合六类：{cls or '空'}")
        if not disp:
            fails.append(f"处置为空：{s[:26]}")
            continue
        if disp in ("保留", "判留"):
            if disp == "判留":
                n_keep += 1
        else:
            # 处置列写的是改后的句子
            n_rew += 1
        key = normalize(s)
        if key in flagged:
            if disp == "保留":
                fails.append(f"代理报过却记成保留：{s[:26]}")
            elif disp == "判留":
                if CLEAN_REASON in why:
                    fails.append(f"判留只写干净话：{s[:26]}")
                elif not any(w in why for w in CRITERION_WORDS):
                    fails.append(f"判留未写口径：{s[:26]}")

    # 3 裁定表
    body_path = step.parent / "4.4" / "正文.md"
    terms: set[str] = set()
    if body_path.is_file():
        for t in parse_tables(read_text(body_path)):
            if "术语" in t["header"] and "本文定义" in t["header"]:
                for _, cells in t["rows"]:
                    v = get(cells, t["header"], "术语")
                    if v:
                        terms.add(v)
    adj = table_with(parse_tables(text), "原句", "裁定")
    if adj is None:
        fails.append("结果件缺裁定表：原句 | 代理类别 | 裁定 | 依据")
    else:
        have = {normalize(get(c, adj["header"], "原句")) for _, c in adj["rows"]}
        for key, cls in flagged.items():
            if key not in have:
                fails.append(f"裁定表缺代理报过的句子：{key[:26]}")
        body_text = read_text(body_path) if body_path.is_file() else ""
        body_norm = normalize(body_text)
        for _, cells in adj["rows"]:
            rule = get(cells, adj["header"], "裁定")
            basis = get(cells, adj["header"], "依据")
            s = get(cells, adj["header"], "原句")
            new = get(cells, adj["header"], "改后")
            cls_name = get(cells, adj["header"], "代理类别")
            if rule not in ("改", "留", "改写", "判留", "不成立"):
                fails.append(f"裁定不合五值：{rule or '空'}")
            if not basis:
                fails.append("裁定表有行缺依据")
                continue
            if rule == "不成立":
                if not any(w in basis for w in ("卡外", "例外")):
                    fails.append(f"不成立须写卡外或例外：{s[:26]}")
                continue
            if rule in ("改", "改写"):
                if (body_path.is_file() and len(normalize(s)) >= 8
                        and normalize(s) in body_norm
                        and normalize(s) not in normalize(new)):
                    fails.append(f"改后原文仍在正文，未全改：{s[:26]}")
                if "改后" in adj["header"] and not new:
                    fails.append(f"改行缺改后：{s[:26]}")
            repl = get(cells, adj["header"], "替换")
            if repl and "→" in repl and body_path.is_file():
                old_f, new_f = [x.strip() for x in repl.split("→", 1)]
                if old_f:
                    if new_f.startswith(old_f) and len(new_f) > len(old_f):
                        pat = re.escape(old_f) + r"(?!" + re.escape(new_f[len(old_f):]) + ")"
                    else:
                        pat = re.escape(old_f)
                    if re.search(pat, body_text):
                        fails.append(f"替换串仍残留：{old_f}")
            if rule in ("留", "判留") and body_path.is_file() and len(normalize(s)) >= 8 and normalize(s) not in body_norm:
                fails.append(f"留的句子不在正文：{s[:26]}")
            if rule in ("留", "判留"):
                if "口径三" in basis:
                    fails.append(f"口径三却判留：{s[:26]}")
                allowed = BASIS_BY_CLASS.get(cls_name, DEFAULT_BASES)
                if "口径一" in basis and "口径一" not in allowed:
                    fails.append(f"口径一配错类别：{cls_name or '空'} / {s[:26]}")
                if "口径一" in basis and not any(w in s for w in TOOL_WORDS):
                    fails.append(f"口径一与条目不符，句里没有工具或代码：{s[:26]}")
                if "口径二" in basis and not any(t in s for t in terms):
                    fails.append(f"口径二与条目不符，句里没有术语表里的词：{s[:26]}")

    # 3b 行段覆盖
    sheet = step / "审查拆分单.md"
    if sheet.is_file() and body_path.is_file():
        cov: dict[int, int] = {}
        for t in parse_tables(read_text(sheet)):
            if "路次" in t["header"] and "读入行段" in t["header"]:
                for _, cells in t["rows"]:
                    spec = get(cells, t["header"], "读入行段")
                    m = re.search(r":(\d+)-(\d+)", spec)
                    if m:
                        lo, hi = int(m.group(1)), int(m.group(2))
                        for n in range(lo, hi + 1):
                            cov[n] = cov.get(n, 0) + 1
        prose = prose_lines(body_path)
        miss = [n for n in prose if n not in cov]
        dup = [n for n in prose if cov.get(n, 0) > 1]
        if miss:
            fails.append(f"行段未盖满，漏 {len(miss)} 行，首行 {miss[0]}")
        if dup:
            fails.append(f"行段重复覆盖 {len(dup)} 行，首行 {dup[0]}")

    # 4 账目
    m_keep = re.search(r"判留\s*(\d+)\s*条", text)
    m_rew = re.search(r"改写\s*(\d+)\s*条", text)
    if not m_keep:
        fails.append("结果件缺判留条数")
    elif int(m_keep.group(1)) != n_keep:
        fails.append(f"判留条数不符：写 {m_keep.group(1)}，扫描单 {n_keep}")
    if not m_rew:
        fails.append("结果件缺改写条数")
    elif int(m_rew.group(1)) != n_rew:
        fails.append(f"改写条数不符：写 {m_rew.group(1)}，扫描单 {n_rew}")

    # 5 抽十句；从确认人抽十句段里取，避开抽检记录里的抽句
    head = text.split("## 确认人抽十句", 1)
    scope = head[1] if len(head) == 2 else text
    m = re.search(r"正文第\s*([0-9、，,；;\s]+)\s*行", scope)
    if not m:
        fails.append("结果件缺抽句位置")
    else:
        nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if len(nums) != 10:
            fails.append(f"抽句不足十处：{len(nums)}")
        body = None
        for cand in (step.parent / "4.4" / "正文.md", step / "正文.md"):
            if cand.is_file():
                body = cand
                break
        if body is None:
            fails.append("找不到正文，抽句无法核")
        else:
            lines = read_text(body).splitlines()
            for n in nums:
                if not 1 <= n <= len(lines):
                    fails.append(f"抽句行越界：{n}")
                    continue
                s = lines[n - 1].strip()
                if (not s or s.startswith("#") or s.startswith("|")
                        or s.startswith(">") or s.startswith("---")
                        or s.startswith("```")):
                    fails.append(f"抽句落在非散文行：第 {n} 行")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"合计 {len(fails)} 条")
    if a.report:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
