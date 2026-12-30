#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对接口清单与各构件实际调用点（GJ-36 TC-GJ-36-02 用；含 importlib 动态载入 路径登记 的本地别名）。

用法：python 核对接口清单.py <清单md路径> [构件根父目录]
默认构件根父目录 = 00-文档编制工具-pro/08-构件生成/20-构件

核对两件事：
1. 第 3 节公共底座门面接口 68 条：每条接口名在候选构件文件中的 `公共底座.<符号>` 与 `from 公共底座 import ...` 调用点，与清单登记逐项比对。
2. 第 4 节十六个模块对外接口 83 行：每行（模块, 符号）在候选构件文件中的 `from <模块> import <符号>` 或 `<模块>.<符号>` 调用点，与清单登记比对；并列出实际导入但清单未登记的符号。
"""
from __future__ import annotations

import ast
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
MODULES = ["脚本底座", "路径登记", "命令分发", "语法解析", "核查共用", "相似比对", "停点议单", "判据摘录",
           "批次共用", "来源锁", "检测补位", "模板骨架", "段授权模型", "表格回填", "规则集视图", "依赖守卫"]


def split_row(line: str) -> list[str]:
    """拆 Markdown 表格行，反引号内的竖线不作分隔。"""
    s = line.strip()
    assert s.startswith("|")
    cells, buf, in_code = [], [], False
    for ch in s[1:]:
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        cells.append(tail)
    return cells


def parse_list(md: Path):
    lines = md.read_text(encoding="utf-8").splitlines()
    sec = None
    facade, module_rows, capability_rows = [], [], []
    for no, line in enumerate(lines, 1):
        if line.startswith("## "):
            sec = line.strip()
            continue
        if not line.startswith("|") or line.startswith("|---") or "接口名与输入" in line or "序号 | 能力类" in line:
            continue
        cells = split_row(line)
        if sec == "## 2 十七类公共基础能力总表":
            capability_rows.append((no, cells))
        elif sec == "## 3 公共底座门面接口逐项登记":
            m = re.match(r"^`([^`(]+)", cells[0])
            sym = m.group(1).strip() if m else cells[0]
            facade.append({"line": no, "symbol": sym, "module": cells[1], "out": cells[2],
                           "fail": cells[3], "sites_raw": cells[4], "version": cells[5]})
        elif sec == "## 4 十六个模块对外接口登记":
            if cells[0].startswith("（内部能力"):
                module_rows.append({"line": no, "internal": True, "module": cells[1].strip("` "), "cells": cells})
                continue
            m = re.match(r"^`([^`(]+)", cells[0])
            sym = m.group(1).strip() if m else cells[0]
            mod = cells[1].strip("` ").removesuffix(".py")
            module_rows.append({"line": no, "internal": False, "symbol": sym, "module": mod,
                                "sites_raw": cells[4], "version": cells[5] if len(cells) > 5 else "",
                                "cells": cells})
    return capability_rows, facade, module_rows


def parse_sites(raw: str):
    """返回 (站点集合, 是否带等字截断)。"""
    raw = raw.strip()
    partial = raw.endswith("等")
    parts = [p.strip() for p in raw.replace("等", "").split("；") if p.strip()]
    return set(parts), partial


def scan(base: Path):
    """AST 扫描候选构件：返回门面调用点、模块导入调用点。"""
    facade_sites = defaultdict(set)      # symbol -> set(GJ-xx/file.py)
    module_sites = defaultdict(set)      # (module, symbol) -> set(path)
    module_imported = defaultdict(set)   # module -> set(symbol)
    module_aliases = defaultdict(dict)   # file -> {alias: module}
    for comp in sorted(os.listdir(base)):
        if not comp.startswith("GJ-") or comp.startswith("GJ-36"):
            continue
        gid = comp.split()[0]
        cdir = base / comp
        for dirpath, dirnames, filenames in os.walk(cdir):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "样例", "样例-重做")]
            for fn in filenames:
                if not fn.endswith(".py"):
                    continue
                p = Path(dirpath) / fn
                rel = gid + "/" + p.relative_to(cdir).as_posix()
                try:
                    src_text = p.read_text(encoding="utf-8", errors="replace")
                    tree = ast.parse(src_text)
                except SyntaxError:
                    continue
                # 动态载入：importlib.util.spec_from_file_location(..., "<模块>.py") 经函数返回，
                # 再经元组赋值把 <var>.<接口> 绑到本地名；本地名在代码中的 Load 计入该模块接口调用点。
                dyn_funcs: dict[str, str] = {}
                for fn in ast.walk(tree):
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        has_spec = any(isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                                       and sub.func.attr == "spec_from_file_location" for sub in ast.walk(fn))
                        if not has_spec:
                            continue
                        strs = [a.value for a in ast.walk(fn)
                                if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                        for mod in MODULES:
                            if any(v.endswith(mod + ".py") for v in strs):
                                dyn_funcs[fn.name] = mod
                dyn_vars: dict[str, str] = {}
                local_alias: dict[str, tuple[str, str]] = {}
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                        continue
                    tgt = node.targets[0]
                    val = node.value
                    if isinstance(tgt, ast.Name) and isinstance(val, ast.Call) and isinstance(val.func, ast.Name) and val.func.id in dyn_funcs:
                        dyn_vars[tgt.id] = dyn_funcs[val.func.id]
                    if (isinstance(tgt, (ast.Tuple, ast.List)) and isinstance(val, (ast.Tuple, ast.List))
                            and len(tgt.elts) == len(val.elts)):
                        for te, ve in zip(tgt.elts, val.elts):
                            if (isinstance(te, ast.Name) and isinstance(ve, ast.Attribute)
                                    and isinstance(ve.value, ast.Name) and ve.value.id in dyn_vars):
                                local_alias[te.id] = (dyn_vars[ve.value.id], ve.attr)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Name) and node.id in local_alias and isinstance(node.ctx, ast.Load):
                        mod, attr = local_alias[node.id]
                        module_sites[(mod, attr)].add(rel)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for a in node.names:
                            if a.name == "公共底座":
                                module_aliases[rel][a.asname or "公共底座"] = "公共底座"
                            if a.name in MODULES:
                                module_aliases[rel][a.asname or a.name] = a.name
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        if node.module == "公共底座":
                            for a in node.names:
                                facade_sites[a.name].add(rel)
                        elif node.module in MODULES:
                            for a in node.names:
                                module_sites[(node.module, a.name)].add(rel)
                                module_imported[node.module].add(a.name)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                        mod = module_aliases[rel].get(node.value.id)
                        if mod == "公共底座":
                            facade_sites[node.attr].add(rel)
                        elif mod:
                            module_sites[(mod, node.attr)].add(rel)
    return facade_sites, module_sites, module_imported, module_aliases


def scan_internal(g36: Path) -> dict:
    """扫描 GJ-36 目录内各模块对十六模块接口的导入/属性引用（供核对清单里登记的 GJ-36/ 站点是否属实）。"""
    sites = defaultdict(set)
    mods = set(MODULES)
    for p in sorted(g36.glob("*.py")):
        rel = "GJ-36/" + p.name
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in mods:
                        aliases[a.asname or a.name] = a.name
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in mods:
                for a in node.names:
                    sites[(node.module, a.name)].add(rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                mod = aliases.get(node.value.id)
                if mod:
                    sites[(mod, node.attr)].add(rel)
    return sites


def main():
    md = Path(sys.argv[1])
    base = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_BASE
    caps, facade, module_rows = parse_list(md)
    facade_sites, module_sites, module_imported, _ = scan(base)
    internal_sites = scan_internal(base / "GJ-36 公共底座程序")

    problems = []
    notes = []

    # 第 3 节
    listed_syms = {r["symbol"] for r in facade}
    actual_syms = {s for s in facade_sites if s}
    for s in sorted(listed_syms - actual_syms):
        problems.append(f"门面清单登记 {s}，但各构件实际无调用")
    for s in sorted(actual_syms - listed_syms):
        problems.append(f"各构件实际调用 公共底座.{s}，但门面清单未登记")
    for r in facade:
        sym = r["symbol"]
        listed, partial = parse_sites(r["sites_raw"])
        actual = facade_sites.get(sym, set())
        missing = sorted(actual - listed)
        extra = sorted(listed - actual)
        if extra:
            problems.append(f"门面 {sym} 清单登记站点无此调用：{extra}")
        if partial:
            notes.append(f"门面 {sym} 清单带等字截断（登记 {len(listed)} 处，实际 {len(actual)} 处，未列 {len(missing)} 处）")
        elif missing:
            problems.append(f"门面 {sym} 清单漏登调用点 {len(missing)} 处：{missing}")

    # 第 4 节
    listed_pairs = set()
    for r in module_rows:
        if r["internal"]:
            continue
        mod, sym = r["module"], r["symbol"]
        listed_pairs.add((mod, sym))
        listed, partial = parse_sites(r["sites_raw"])
        actual = module_sites.get((mod, sym), set())
        internal = internal_sites.get((mod, sym), set())
        extra = sorted(listed - actual - internal)
        missing = sorted(actual - listed)
        if extra:
            problems.append(f"模块 {mod}.{sym} 清单登记站点无此调用：{extra}")
        if partial:
            notes.append(f"模块 {mod}.{sym} 清单带等字截断（登记 {len(listed)} 处，实际 {len(actual)} 处，未列 {len(missing)} 处）")
        elif missing:
            problems.append(f"模块 {mod}.{sym} 清单漏登调用点 {len(missing)} 处：{missing}")
    for (mod, sym), sites in sorted(module_sites.items()):
        if (mod, sym) not in listed_pairs:
            problems.append(f"各构件实际导入 {mod}.{sym}（{len(sites)} 处：{sorted(sites)[:4]}），清单第 4 节未登记")

    print(f"清单：{md}")
    print(f"第 2 节能力类 {len(caps)} 行；第 3 节门面接口 {len(facade)} 条；第 4 节模块接口行 "
          f"{len(module_rows)} 行（内部能力 {sum(1 for r in module_rows if r['internal'])} 行，登记接口 "
          f"{sum(1 for r in module_rows if not r['internal'])} 条）")
    print(f"实际扫描：门面符号 {len(actual_syms)} 个；模块实际导入符号 "
          f"{sum(len(v) for v in module_imported.values())} 个（{len(module_imported)} 个模块）")
    print(f"问题数：{len(problems)}")
    for p in problems[:200]:
        print("  - " + p)
    if len(problems) > 200:
        print(f"  ... 其余 {len(problems) - 200} 条略")
    print(f"截断备注数：{len(notes)}")
    for n in notes[:40]:
        print("  * " + n)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
