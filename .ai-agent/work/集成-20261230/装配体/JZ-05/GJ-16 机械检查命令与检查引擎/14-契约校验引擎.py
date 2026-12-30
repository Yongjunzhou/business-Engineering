#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规定契约校验：按 08 号《文档内容规定契约》J-01 至 J-12 检查规定与绑定。

用法：python 11-类型绑定.py 契约 --manual <规定路径> [--manual ...] 或 --all
退出码：0 全过；1 有不符合；2 参数或读件失败。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import 检查报错共用 as _检查报错  # noqa: E402
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import ROOT, ensure_utf8, parse_tables, read_text, sha8  # noqa: E402

BIND_DIR = path_of("binding.dir")
GEN_FILE = Path(path_of("design.manuals_dir")) / "09-通用文档内容规定.md"
BIND_ENGINE = Path(path_of("binding.dir")).parents[1] / "GJ-24 类型绑定生成与校验程序" / "13-类型绑定引擎.py"
H2_EXPECT = ["1 成品形态", "2 内容判据", "3 证据与度量", "4 特例与判例", "5 配套件指针"]
C_HEADER = ["判据号", "名称", "判法", "证据", "处置", "类别"]
F_HEADER = ["行号", "章或块", "必含要素", "放什么", "对应判据号"]
CATS = {"机械项", "判断项", "决策项"}
ID_RE = re.compile(r"^\d{2}-[CG]\d{2}$")
SEC_KEYS = ("框架表", "本类判据", "通用底线", "证据与度量", "特例与判例")


def _heads(lines):
    out = []
    for i, l in enumerate(lines, 1):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", l)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def _section_span(lines, keyword):
    hs = _heads(lines)
    for idx, (i, lv, title) in enumerate(hs):
        if keyword in title:
            end = len(lines)
            for j, lv2, _ in hs[idx + 1:]:
                if lv2 <= lv:
                    end = j - 1
                    break
            return i, end, title
    return None


def _cell_map(header, cells):
    return {str(h).strip(): (cells[i].strip() if i < len(cells) else "")
            for i, h in enumerate(header)}


def _rel(p):
    return p.resolve().relative_to(ROOT.resolve()).as_posix()


def _find_binding_for(manual_rel):
    for p in sorted(BIND_DIR.glob("*.json")):
        try:
            d = json.loads(read_text(p))
        except Exception:
            continue
        if str((d.get("manual") or {}).get("path") or "") == manual_rel:
            return p, d
    return None, None


def _ids_from_tables(tables):
    ids = set()
    for t in tables:
        h = [str(x) for x in (t.get("header") or [])]
        if "判据号" not in h:
            continue
        for _, cells in t.get("rows") or []:
            cid = _cell_map(h, cells).get("判据号", "").strip()
            if cid:
                ids.add(cid)
    return ids


def _criteria_tables(tables):
    return [t for t in tables if len(t.get("header") or []) >= 2
            and "判据号" in [str(x) for x in t.get("header")] and "判法" in [str(x) for x in t.get("header")]]


def _framework_table(tables):
    for t in tables:
        h = [str(x) for x in (t.get("header") or [])]
        if "行号" in h and "对应判据号" in h:
            return t
    return None


def _span(t: dict) -> tuple[int, int]:
    """表格起止行：表头起行到最后一数据行。"""
    st = int(t.get("line") or 1)
    rows = t.get("rows") or []
    en = max(st, int(rows[-1][0])) if rows else st + 1
    return st, en


def _line_of(lines: list[str], needle: str, start: int = 1) -> int:
    for i, l in enumerate(lines, 1):
        if i >= start and needle in l:
            return i
    return max(1, start)


def check_manual(path: Path) -> list[str]:
    errs: list[str] = []
    if not path.is_file():
        return [f"{path}:1-1 规定不存在"]
    text = read_text(path)
    lines = text.splitlines()
    rel = _rel(path)

    def loc(line: int, msg: str, end: int | None = None) -> str:
        en = line if end is None else max(line, end)
        return f"{rel}:{line}-{en} {msg}"

    tables = parse_tables(text)
    is_general = path.name.startswith("09-")
    general_ids = set()
    if GEN_FILE.is_file() and GEN_FILE.resolve() != path.resolve():
        general_ids = _ids_from_tables(parse_tables(read_text(GEN_FILE)))

    # J-01 一级节题与顺序
    h2_pairs = [(ln, title.strip()) for ln, lv, title in _heads(lines) if lv == 2]
    h2 = [t for _, t in h2_pairs]
    if h2 != H2_EXPECT:
        ln = h2_pairs[0][0] if h2_pairs else 1
        errs.append(loc(ln, f"J-01 一级节题或顺序不合：{h2}", h2_pairs[-1][0] if h2_pairs else ln))

    # J-02 卷首四项
    first_h2 = next((i for i, l in enumerate(lines, 1) if l.startswith("## ")), len(lines) + 1)
    top = lines[:first_h2 - 1]
    top_text = "\n".join(top)
    for tag in ("用途", "适用", "正本", "版本"):
        if f"**{tag}**" not in top_text:
            errs.append(loc(1, f"J-02 卷首缺 {tag}", max(1, first_h2 - 1)))

    # J-03 框架表列头与行号
    ft = _framework_table(tables)
    if ft is None:
        errs.append(loc(1, "J-03 未找到框架表", max(1, len(lines))))
        frows = []
        fhead = []
    else:
        ts, te = _span(ft)
        fhead = [str(x) for x in ft["header"]]
        if fhead != F_HEADER:
            errs.append(loc(ts, f"J-03 框架表列头不合：{fhead}", te))
        frows = ft.get("rows") or []
        rnos = [(ln, _cell_map(fhead, c).get("行号", "")) for ln, c in frows]
        expect = [f"F-{i:02d}" for i in range(1, len(frows) + 1)]
        if not frows or [x[1] for x in rnos] != expect:
            errs.append(loc(ts, f"J-03 框架表行号不合：{[x[1] for x in rnos]}", te))

    # J-04 框架表判据号可解
    if frows:
        ids = _ids_from_tables(tables) | general_ids
        for ln, cells in frows:
            m = _cell_map(fhead, cells)
            refs = re.findall(r"\d{2}-[CG]\d{2}", m.get("对应判据号", ""))
            if not refs:
                errs.append(loc(ln, f"J-04 框架表 {m.get('行号', '')} 无对应判据号"))
            for r in refs:
                if r not in ids:
                    errs.append(loc(ln, f"J-04 框架表判据号不可解：{r}"))

    # J-05 判据表列头、判据号格式与唯一；J-06 四项与类别
    cts = _criteria_tables(tables)
    if not cts:
        errs.append(loc(1, "J-05 未找到判据表", max(1, len(lines))))
    seen_ids = set()
    for t in cts:
        ts, te = _span(t)
        h = [str(x) for x in t["header"]]
        if h != C_HEADER:
            errs.append(loc(ts, f"J-05 判据表列头不合：{h}", te))
        for ln, cells in t.get("rows") or []:
            m = _cell_map(h, cells)
            cid = m.get("判据号", "").strip()
            if not ID_RE.match(cid):
                errs.append(loc(ln, f"J-05 判据号格式不合：{cid}"))
            if cid in seen_ids:
                errs.append(loc(ln, f"J-05 判据号重复：{cid}"))
            seen_ids.add(cid)
            for k in ("名称", "判法", "证据", "处置"):
                if not m.get(k, "").strip():
                    errs.append(loc(ln, f"J-06 {cid} 缺 {k}"))
            if m.get("类别", "").strip() not in CATS:
                errs.append(loc(ln, f"J-06 {cid} 类别不合：{m.get('类别', '')}"))

    # J-07 并入声明与 G 段
    bpath, bdata = _find_binding_for(rel)
    ver_line = _line_of(lines, "**起止与版本**")
    if is_general:
        if "本规定是通用底线的正本" not in text:
            errs.append(loc(ver_line, "J-07 09 号缺通用底线正本句"))
    else:
        ln7 = _line_of(lines, "并入本规定")
        m = re.search(r"通用文档内容规定\s*(G\d{2})\s*至\s*(G\d{2})\s*并入本规定", text)
        if not m:
            errs.append(loc(ver_line, "J-07 缺并入声明句", max(1, len(lines))))
        else:
            if general_ids:
                gsuffix = {i.split("-", 1)[-1] for i in general_ids}
                for gid in (m.group(1), m.group(2)):
                    if gid not in gsuffix:
                        errs.append(loc(ln7, f"J-07 并入号段不在 09 号 G 条内：{gid}"))
            if bdata is None:
                errs.append(loc(ln7, "J-07 找不到对应绑定 JSON"))
            elif not any(r.get("kind") == "通用底线" and "09-通用文档内容规定" in str(r.get("path") or "")
                         for r in (bdata.get("required_reading") or [])):
                errs.append(loc(ln7, "J-07 绑定未收通用底线 G 段"))

    # J-08 指针路径与节锚
    sec5 = _section_span(lines, "配套件指针")
    if not sec5:
        errs.append(loc(ver_line, "J-08 未找到第 5 节配套件指针"))
    else:
        s5, e5 = sec5[0], sec5[1]
        seg = "\n".join(lines[s5 - 1:e5])
        paths = [p for p in re.findall(r"`([^`]+)`", seg) if p.startswith("00-文档编制工具/")]
        if not paths:
            errs.append(loc(s5, "J-08 第 5 节无文件指针", e5))
        for p in paths:
            if not (ROOT / p).exists():
                pl = _line_of(lines, p, s5)
                errs.append(loc(pl, f"J-08 指针路径不存在：{p}"))

    # J-09 类型概要设计引用
    if bdata is not None:
        bs = bdata.get("binding_source") or {}
        bp = ROOT / str(bs.get("path") or "")
        if not str(bs.get("path") or "").strip() or not bp.is_file():
            errs.append(loc(ver_line, "J-09 缺类型概要设计"))
        else:
            btxt = read_text(bp)
            if re.search(r"本规定第[一二三四五六七八九十0-9]+[章节]", btxt) or re.search(r"本手册第[一二三四五六七八九十0-9]+[章节]", btxt):
                errs.append(loc(ver_line, "J-09 类型概要设计含本规定第几章或第几节式引用"))

    # J-10 版本、指纹、行数一致
    if bdata is None:
        errs.append(loc(ver_line, "J-10 找不到对应绑定 JSON"))
    else:
        man = bdata.get("manual") or {}
        if str(man.get("fp") or "") != sha8(path) or int(man.get("lines") or 0) != len(lines):
            errs.append(loc(ver_line, "J-10 绑定与规定指纹或行数不符，须重生成绑定"))
        bs = bdata.get("binding_source") or {}
        if bs.get("path"):
            bp = ROOT / str(bs["path"])
            if bp.is_file():
                blines = len(read_text(bp).splitlines())
                if str(bs.get("fp") or "") != sha8(bp) or int(bs.get("lines") or 0) != blines:
                    errs.append(loc(ver_line, "J-10 类型概要设计指纹或行数不符"))
        # J-11 required_reading 覆盖：按摘录路径归属与 kind 匹配
        sec5b = _section_span(lines, "配套件指针")
        l11 = sec5b[0] if sec5b else ver_line
        e11 = sec5b[1] if sec5b else ver_line
        exc_prefix = rel_path("excerpts.dir") + "/" + Path(rel).stem + "/"
        anchors = [str(r.get("section_anchor") or "") for r in (bdata.get("required_reading") or [])
                   if (str(r.get("path") or "") == rel
                       or str(r.get("path") or "").startswith(exc_prefix))
                   and str(r.get("kind") or "") in ("", "类型判据", "通用底线")]
        for key in SEC_KEYS:
            if not any(key in a for a in anchors):
                errs.append(loc(l11, f"J-11 required_reading 未覆盖：{key}", e11))
        # J-12 校验回执（以绑定校验通过代）
        eng = BIND_ENGINE
        spec = importlib.util.spec_from_file_location("_bind13_engine", eng)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        berrs = mod.validate_binding(bpath)
        if berrs:
            errs.append(loc(ver_line, "J-12 绑定校验未过：" + "；".join(berrs[:3])))
    return errs

def _resolve(raw: str) -> Path:
    p = Path(str(raw or "").strip())
    return p if p.is_absolute() else (ROOT / p)


def _main_impl(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "契约":
        args = args[1:]
    ap = argparse.ArgumentParser(prog="11-类型绑定.py 契约")
    ap.add_argument("--manual", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ns = ap.parse_args(args)
    paths: list[Path] = []
    for m in ns.manual:
        p = _resolve(m)
        if p not in paths:
            paths.append(p)
    if ns.all:
        for jp in sorted(BIND_DIR.glob("*.json")):
            try:
                d = json.loads(read_text(jp))
                mp = ROOT / str((d.get("manual") or {}).get("path") or "")
            except Exception:
                continue
            if mp.is_file() and mp not in paths:
                paths.append(mp)
    if not paths:
        print("契约校验须 --manual <规定路径> 或 --all")
        return 2
    bad = 0
    for p in paths:
        errs = check_manual(p)
        if errs:
            bad += 1
            print(f"[不合] {p.name}")
            for e in errs:
                print("  - " + e)
        else:
            print(f"[通过] {p.name}（J-01 至 J-12）")
    return 0 if bad == 0 else 1


def main(argv: list[str] | None = None) -> int:
    return _检查报错.guard("类型绑定", lambda: _main_impl(argv), argv)

if __name__ == "__main__":
    sys.exit(main())
