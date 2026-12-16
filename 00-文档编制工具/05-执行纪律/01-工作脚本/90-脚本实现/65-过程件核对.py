#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""过程件核对：文件名形状、发布次序、结果记录结束时间、审核指纹、例证不同句。

用法：
    python 65-过程件核对.py --task-root <根> --step-dir <步> [--report]

五项：
    文件名  过程件文件名须为「编号-短名-步号」；缺短名或短名不符即红。
    次序  发布阶段按 计划→源→内容→结果→审核→记录→展示；非修订不得回退。
          结果之后有修订发布，D-1-3 须有「修订」行。
    结束  内容与结果发布不晚于 D-1-3 结束；审核、记录、展示不早于结束。
    审核  D-1-4 须有「被审件指纹」列；逐行与现行件比，不符即审核过期。
    例证  D-1-1 的反例摘句不得与合例同句；只引规则原句的记 WARN。

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ensure_utf8, find_process_doc, parse_tables, process_doc_name,
    publish_stages, read_text, sha8,
)

_PUBLISH = publish_stages()
STAGES = {k: (v["stage"], v["name"]) for k, v in _PUBLISH["stages"].items()}
TOL = 120


def stage_of(name: str) -> tuple[int, str]:
    for key, val in STAGES.items():
        if Path(name).name.startswith(key):
            return val
    return 2, "内容"


def ts_of(s: str):
    m = re.search(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::(\d{2}))?", s or "")
    if not m:
        return None
    sec = m.group(3) or "00"
    try:
        return datetime.strptime(f"{m.group(1)} {m.group(2)}:{sec}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def end_of_d3(step_dir: Path, step: str):
    p = find_process_doc(step_dir, "D-1-3", step)
    if not p.is_file():
        return None, "缺 D-1-3"
    text = read_text(p)
    m = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}(?::\d{2})?)", text)
    if not m:
        return None, "D-1-3 没有结束时刻"
    t = m.group(2) if m.group(2).count(":") == 2 else m.group(2) + ":00"
    try:
        return datetime.strptime(f"{m.group(1)} {t}", "%Y-%m-%d %H:%M:%S"), ""
    except ValueError:
        return None, f"D-1-3 结束时刻不可解析：{t}"


def events(task_root: Path, step: str) -> list[dict]:
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return []
    since = ""
    bp = task_root / "批次状态.json"
    if bp.is_file():
        try:
            d = json.loads(bp.read_text(encoding="utf-8"))
            # 返工段内的步骤看全量事件；批次重发只重置新步的时间原点。
            if str(step) not in {str(x) for x in (d.get("rework_range") or [])}:
                since = str(d.get("issued_at") or "")
        except Exception:
            since = ""
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "publish" or str(rec.get("step")) != str(step):
            continue
        if since and str(rec.get("ts") or "")[:16] < since[:16]:
            continue
        out.append(rec)
    return out


_NAME_RE = re.compile(r"^D-1-([1-6])-(.+)-(.+)\.md$")


def check_names(step_dir: Path, step: str) -> list[str]:
    """过程件文件名须是「编号-四至六汉字短名-步号」；纯编号按形状充数。"""
    fs: list[str] = []
    for p in sorted(step_dir.glob("D-1-*.md")):
        m = re.match(r"^D-1-([1-6])-(.+)\.md$", p.name)
        if not m:
            fs.append(f"过程件文件名缺短名：{p.name}；应为 D-1-x-短名-步号.md")
            continue
        code = f"D-1-{m.group(1)}"
        want = process_doc_name(code)
        mid = m.group(2)
        suffix = f"-{step}"
        if not mid.endswith(suffix):
            fs.append(f"过程件步号不符：{p.name}；本步 {step}")
            continue
        short = mid[:-len(suffix)]
        if short != want:
            fs.append(f"过程件短名不符：{p.name}；{code} 应为「{want}」")
    return fs


def check_order(task_root: Path, step_dir: Path, step: str) -> list[str]:
    fs: list[str] = []
    evs = events(task_root, step)
    prev = None
    seen: set[str] = set()
    for e in evs:
        name = str(e.get("out") or e.get("document") or "")
        key = str(Path(name).resolve()) if name else ""
        # 重发即修订，按结构判定：同一产出第二次及以后的发布不再当作首次次序。
        is_rev = bool(e.get("revision")) or (key and key in seen)
        if key:
            seen.add(key)
        if e.get("stage") is not None:
            n, sname = int(e["stage"]), str(e.get("stage_name") or "")
        else:
            n, sname = stage_of(name)
        if is_rev:
            continue
        if prev is not None and n < prev:
            fs.append(f"发布次序：{Path(name).name}（{sname}）在阶段 {prev} 之后回退")
        prev = n if prev is None else max(prev, n)
    end, why = end_of_d3(step_dir, step)
    if why:
        fs.append(why)
        return fs
    latest = {}
    for e in evs:
        name = str(e.get("out") or e.get("document") or "")
        n, sname = ((int(e["stage"]), str(e.get("stage_name") or ""))
                    if e.get("stage") is not None else stage_of(name))
        t = ts_of(str(e.get("ts") or ""))
        if not t:
            continue
        # 内容与结果按首次非修订发布核；审核、记录、展示按最后一次核。
        if n in (2, 3):
            if e.get("revision"):
                continue
            latest.setdefault(n, (name, sname, t))
        else:
            latest[n] = (name, sname, t)
    for n, (name, sname, t) in latest.items():
        if n in (2, 3) and (t - end).total_seconds() > TOL:
            fs.append(f"{sname}发布晚于 D-1-3 结束：{Path(name).name} {t:%H:%M:%S} > {end:%H:%M:%S}")
        if n in (4, 5, 6) and (end - t).total_seconds() > TOL:
            fs.append(f"{sname}发布早于 D-1-3 结束：{Path(name).name} {t:%H:%M:%S} < {end:%H:%M:%S}")
    if any(e.get("revision") for e in evs):
        p = find_process_doc(step_dir, "D-1-3", step)
        if p.is_file() and "修订" not in read_text(p):
            fs.append("有修订发布，但 D-1-3 没有「修订」行")
    return fs


def check_audit(step_dir: Path, step: str) -> list[str]:
    p = find_process_doc(step_dir, "D-1-4", step)
    if not p.is_file():
        return ["缺 D-1-4"]
    fs: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if not any("文档名称" in x for x in h):
            continue
        fp_i = next((i for i, x in enumerate(h) if "指纹" in x), None)
        name_i = next(i for i, x in enumerate(h) if "文档名称" in x)
        if fp_i is None:
            fs.append("D-1-4 缺「被审件指纹」列")
            return fs
        for ln, row in t["rows"]:
            if len(row) <= max(fp_i, name_i):
                continue
            raw = re.sub(r"[（(].*?[）)]", "", row[name_i]).strip().strip("`")
            if not raw or "至" in raw:
                continue
            f = step_dir / raw
            if not f.is_file():
                continue
            got = row[fp_i].strip().strip("`")
            if not got:
                fs.append(f"D-1-4 第 {ln} 行审核未绑指纹：{raw}")
            elif got != sha8(f):
                fs.append(f"D-1-4 第 {ln} 行审核过期：{raw} 记 {got}，现行 {sha8(f)}")
    return fs


def check_examples(step_dir: Path, step: str) -> tuple[list[str], list[str]]:
    p = find_process_doc(step_dir, "D-1-1", step)
    if not p.is_file():
        return ["缺 D-1-1"], []
    fs: list[str] = []
    warns: list[str] = []
    good: list[str] = []
    bad: list[str] = []
    quotes: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if any("例别类型" in x for x in h) and any("原文摘句" in x for x in h):
            i_type = next(i for i, x in enumerate(h) if "例别类型" in x)
            i_q = next(i for i, x in enumerate(h) if "原文摘句" in x)
            for _, row in t["rows"]:
                if len(row) <= max(i_type, i_q):
                    continue
                typ, q = row[i_type].strip(), row[i_q].strip()
                if "合例" in typ:
                    good.append(q)
                elif "反例" in typ:
                    bad.append(q)
        if any("原文引句" in x for x in h):
            i_q = next(i for i, x in enumerate(h) if "原文引句" in x)
            for _, row in t["rows"]:
                if i_q < len(row):
                    quotes.append(row[i_q].strip())
    for q in bad:
        if q and q in good:
            fs.append(f"反例与合例同句：{q[:40]}")
        if q and any(q in x or x in q for x in quotes if x):
            warns.append(f"反例只引规则原句，判读里才说毛病：{q[:40]}")
    return fs, warns


def check_bias(task_root: Path, step_dir: Path, step: str) -> list[str]:
    evs = events(task_root, step)
    outs = [str(Path(str(e.get("out") or e.get("document") or "")).resolve())
            for e in evs if e.get("out") or e.get("document")]
    revised = any(e.get("revision") for e in evs) or len(outs) != len(set(outs))
    if not revised:
        return []
    cands = sorted(step_dir.glob("D-3-7-4*.md"))
    if not cands:
        cands = sorted(step_dir.glob("*交付说明*.md"))
    if not cands:
        return []
    p = cands[0]
    lines = p.read_text(encoding="utf-8").splitlines()
    header = None
    idx = None
    vals = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cs = [c.strip() for c in ln.strip().strip("|").split("|")]
        if header is None:
            if "偏差" in cs:
                header, idx = cs, cs.index("偏差")
            else:
                for j, c in enumerate(cs):
                    if "偏差" in c:
                        header, idx = cs, j
                        break
            continue
        if all(set(c) <= set("-: ") for c in cs):
            continue
        if idx is not None and idx < len(cs):
            vals.append(cs[idx])
    if vals and all(v in ("无", "—", "-", "") for v in vals):
        return ["有修订发布，但 D-3-7-4 计划偏差栏全写无"]
    return []


def check_receipt(task_root: Path, step_dir: Path, step: str) -> list[str]:
    """读者回执两处声明：不代读者说「无卡点」；改后版本与题数对现行件。"""
    p = step_dir / "读者回执.md"
    if not p.is_file():
        return []
    fs: list[str] = []
    for t in parse_tables(read_text(p)):
        h = t["header"]
        if "卡点类型" in h:
            i = h.index("卡点类型")
            for ln, row in t["rows"]:
                if i < len(row) and "无卡点" in row[i]:
                    fs.append(
                        f"读者回执第 {ln} 行以「无卡点」代读者沉默；未报记未报，未读记未读")
        if "文件版本" in h:
            i = h.index("文件版本")
            for ln, row in t["rows"]:
                if i >= len(row):
                    continue
                m = re.search(
                    r"改后\s*([0-9a-fA-F]{8})\s*[（(]\s*(\d+)\s*题\s*[）)]", row[i])
                if not m:
                    continue
                fp, n = m.group(1).lower(), int(m.group(2))
                hits = [f for f in task_root.rglob("*.md")
                        if f.is_file() and sha8(f) == fp]
                if not hits:
                    fs.append(
                        f"读者回执第 {ln} 行「改后 {fp}」不对应现行件，题数无法核")
                    continue
                counted = False
                for f in hits:
                    tbl = next((x for x in parse_tables(read_text(f))
                                if "题面" in x["header"]), None)
                    if tbl is not None:
                        counted = True
                        if len(tbl["rows"]) != n:
                            fs.append(
                                f"读者回执第 {ln} 行记 {n} 题，{f.name} 实为 {len(tbl['rows'])} 题")
                        break
                if not counted:
                    fs.append(f"读者回执第 {ln} 行所指文件无题面表，题数无法核")
    return fs


DECL_HEADERS = (
    ["文档标识", "转换类型", "单元数", "单元表指针"],
    ["项目编号", "单元号", "转换类型", "输入", "转换规则或判据",
     "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
    ["文档标识", "转换类型", "单元数", "单元表指针", "项目编号", "单元号",
     "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据",
     "责任与状态", "组合与理由"],
)


def check_declaration(step_dir: Path, step: str) -> list[str]:
    """每份过程件带 D-0-1 转换单元声明节：作者件有声明表，工具件有渲染说明。"""
    fs: list[str] = []
    for code in ("D-1-1", "D-1-2", "D-1-4"):
        p = find_process_doc(step_dir, code, step)
        if not p.is_file():
            continue
        tables = parse_tables(read_text(p))
        decls = [t for t in tables if t["header"] in DECL_HEADERS]
        if not decls:
            fs.append(f"{code} 缺 D-0-1 转换单元声明节")
            continue
        unit_ids: set[str] = set()
        filled = 0
        for t in decls:
            h = t["header"]
            for ln, row in t["rows"]:
                if not any(c.strip() for c in row):
                    fs.append(f"{code} 的 D-0-1 声明表第 {ln} 行空白")
                    continue
                filled += 1
                if h in (DECL_HEADERS[1], DECL_HEADERS[2]):
                    iu = h.index("单元号")
                    io = h.index("输出元素与定位")
                    uid = row[iu].strip() if iu < len(row) else ""
                    out = row[io].strip() if io < len(row) else ""
                    if not uid or not out:
                        fs.append(f"{code} 第 {ln} 行 D-0-1 声明行缺单元号或输出元素定位")
                    elif uid in unit_ids:
                        fs.append(f"{code} 第 {ln} 行单元号重复：{uid}")
                    else:
                        unit_ids.add(uid)
                    if h == DECL_HEADERS[2]:
                        it = h.index("转换类型")
                        typ = row[it].strip() if it < len(row) else ""
                        if "混合型" in typ:
                            fs.append(f"{code} 第 {ln} 行合写行只用于单类型单单元，不得写混合型")
                elif h == DECL_HEADERS[0]:
                    it = h.index("转换类型")
                    typ = row[it].strip() if it < len(row) else ""
                    if not typ:
                        fs.append(f"{code} 第 {ln} 行文档级声明缺转换类型")
                    elif "混合型" in typ:
                        ic = h.index("单元数")
                        ip = h.index("单元表指针")
                        if ic >= len(row) or not row[ic].strip():
                            fs.append(f"{code} 第 {ln} 行文档级混合型声明缺单元数")
                        if ip >= len(row) or not row[ip].strip():
                            fs.append(f"{code} 第 {ln} 行文档级混合型声明缺单元表指针")
        if not filled:
            fs.append(f"{code} 的 D-0-1 声明表无单元行")
    for code in ("D-1-3", "D-1-5", "D-1-6"):
        p = find_process_doc(step_dir, code, step)
        if p.is_file():
            raw = read_text(p)
            if not any(k in raw for k in ("D-0-1", "工具渲染", "转换单元声明")):
                fs.append(f"{code} 缺工具渲染声明说明")
    return fs


def check_evidence(task_root: Path, step_dir: Path, step: str) -> list[str]:
    p = step_dir / "自检与展示.md"
    if not p.is_file():
        return []
    repo = Path(__file__).resolve().parents[4]
    lines = p.read_text(encoding="utf-8").splitlines()
    header = None
    idx = None
    fs = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cs = [c.strip() for c in ln.strip().strip("|").split("|")]
        if header is None:
            if "证据位置" in cs:
                header, idx = cs, cs.index("证据位置")
            continue
        if all(set(c) <= set("-: ") for c in cs):
            continue
        if idx is None or idx >= len(cs) or len(cs) != len(header):
            continue
        cell = cs[idx]
        tokens = re.findall(r"[^\s，、；|]+\.(?:md|jsonl|json|py|txt)", cell)
        residual = cell
        for t in tokens:
            residual = residual.replace(t, "")
        residual = re.sub(r"§[一二三四五六七八九十\d]+", "", residual)
        residual = re.sub(r"[至的的行节第条款run\d.\-\s，、；;,]+", "", residual)
        residual = re.sub(r"[A-Za-z_][A-Za-z0-9_]*", "", residual)
        opens = bool(tokens)
        for t in tokens:
            if not any((base / t).exists() for base in (step_dir, task_root, repo)):
                opens = False
        if not opens or residual:
            fs.append(f"证据位置不是可打开路径：{cell}")
    return fs


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    step = step_dir.name
    fs: list[str] = []
    warns: list[str] = []
    fs += check_names(step_dir, step)
    fs += check_order(task_root, step_dir, step)
    fs += check_bias(task_root, step_dir, step)
    fs += check_evidence(task_root, step_dir, step)
    fs += check_audit(step_dir, step)
    fs += check_declaration(step_dir, step)
    fs += check_receipt(task_root, step_dir, step)
    e_fs, e_ws = check_examples(step_dir, step)
    fs += e_fs
    warns += e_ws
    print(f"过程件核对：{step}")
    for w in warns:
        print(f"[WARN] {w}")
    for x in fs:
        print(f"[FAIL] {x}")
    print(f"{'FAIL' if fs else 'PASS'}  过程件次序、审核与例证"
          + ("，有发现" if fs else "，齐"))
    return 0 if (args.report or not fs) else 1


if __name__ == "__main__":
    sys.exit(main())
