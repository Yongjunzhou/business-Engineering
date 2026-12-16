#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板核对：内容件在不在，表头与模板登记对不对得上。

它只管形式，不管语义。判据是档型登记的模板表头，不是脚本另立的规则。

用法：
    python 03-模板核对.py <步目录> [--profile doc-authoring]
        [--step 1] [--only D-5-6]
        [--allow-missing] [--report] [--json]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, ensure_utf8, find_process_doc, find_task_root, load_profile,
    parse_tables, read_text,
)

PROFILE_DIR = TOOL_DIR / "03-判据参数"
SKIP_PREFIX = ("D-1-",)


def load_templates(profile: dict) -> list[dict]:
    name = profile.get("templates_file", "文档模板.json")
    p = next((x for x in sorted(PROFILE_DIR.rglob(f"*{name}")) if x.is_file()), None)
    if p is None:
        raise FileNotFoundError(f"模板登记不存在：{name}")
    return json.loads(p.read_text(encoding="utf-8"))


def find_file(step: Path, artifact: str, template: str = "") -> Path | None:
    if template.startswith("D-1-"):
        hits = sorted(step.glob(f"{template}-*.md"))
        if hits:
            return hits[0]
    cands = [p for p in step.glob("*.md")
             if not p.name.startswith(SKIP_PREFIX) and p.name != "路由卡.md"]
    exact = [p for p in cands if p.stem == artifact]
    if exact:
        return sorted(exact)[0]
    partial = [p for p in cands if artifact in p.stem]
    if partial:
        return sorted(partial, key=lambda p: len(p.stem))[0]
    return None


def header_seq(actual: list[str], expected: list[str]) -> tuple[bool, str]:
    if actual == expected:
        return True, ""
    n = len(expected)
    for i in range(len(actual) - n + 1):
        if actual[i:i + n] == expected:
            extra = len(actual) - n
            return True, f"多 {extra} 列" if extra else ""
    missing = [c for c in expected if c not in actual]
    if missing:
        return False, "缺列：" + "／".join(missing)
    return False, "列序不符"


def declaration_headers(registry: list[dict]) -> list[list[str]]:
    item = next((x for x in registry if x.get("template") == "D-0-1"), None)
    if not item:
        return []
    return [list(t.get("headers") or []) for t in item.get("tables", [])]


def has_declaration(tables: list[dict], headers: list[list[str]]) -> bool:
    if not headers:
        return True
    for t in tables:
        h = t.get("header") or []
        if h in headers:
            return True
    return False


def check_one(step: Path, item: dict, allow_missing: bool,
              mode: str = "strict",
              decl_headers: list[list[str]] | None = None) -> dict:
    artifact = item["artifact"]
    code = item["template"]

    def res(file: str, verdict: str, note: str) -> dict:
        if verdict == "FAIL" and mode == "legacy" and code.startswith("D-1-"):
            verdict, note = "SKIP", note + "（旧表头，legacy 放行）"
        return {"artifact": artifact, "template": code, "file": file,
                "verdict": verdict, "note": note}

    f = find_file(step, artifact, code)
    if not f:
        if allow_missing or code.startswith("D-4") or item.get("optional"):
            return res("", "SKIP", "缺件（条件件或允许缺件）")
        return res("", "FAIL", "缺件")
    raw = read_text(f)
    tables = parse_tables(raw)
    decl = item.get("declaration")
    if decl == "工具渲染":
        if not any(k in raw for k in ("D-0-1", "工具渲染", "转换单元声明")):
            return res(f.name, "FAIL", "缺工具渲染说明")
    elif decl == "D-0-1":
        if not has_declaration(tables, decl_headers or []):
            return res(f.name, "FAIL", "缺 D-0-1 转换单元声明节")
    notes = []
    used: set[int] = set()
    sections = item.get("sections") or []
    if sections:
        headings = [ln.strip() for ln in raw.splitlines() if ln.lstrip().startswith("#")]
        for sec in sections:
            sname = str(sec.get("name") or "").strip()
            if sname and not any(sname in h for h in headings):
                return res(f.name, "FAIL", f"缺节：{sname}")
            sub = dict(item)
            sub["tables"] = sec.get("tables", [])
            for expected in sub.get("tables", []):
                exp_headers = expected.get("headers", []) if isinstance(expected, dict) else expected
                exp_rows = expected.get("rows", []) if isinstance(expected, dict) else []
                optional = bool(expected.get("optional")) if isinstance(expected, dict) else False
                cands = []
                why = ""
                for i, tt in enumerate(tables):
                    ok, w = header_seq(tt["header"], exp_headers)
                    if ok:
                        cands.append((i, tt))
                    elif not why:
                        why = w
                if not cands:
                    if optional:
                        continue
                    return res(f.name, "FAIL", f"节 {sname}：" + (why or "未找到登记表头"))
                if exp_rows:
                    pick = None
                    for i, tt in cands:
                        actual_rows = [str(c[0]).strip() for _, c in tt["rows"] if c]
                        if all(r in actual_rows for r in exp_rows):
                            pick = (i, tt)
                            break
                    if pick is None:
                        i, tt = cands[0]
                        actual_rows = [str(c[0]).strip() for _, c in tt["rows"] if c]
                        missing = [r for r in exp_rows if r not in actual_rows]
                        return res(f.name, "FAIL", f"节 {sname} 缺行：" + "／".join(missing))
        return res(f.name, "PASS", "分节齐")
    for expected in item.get("tables", []):
        exp_headers = expected.get("headers", []) if isinstance(expected, dict) else expected
        exp_rows = expected.get("rows", []) if isinstance(expected, dict) else []
        optional = bool(expected.get("optional")) if isinstance(expected, dict) else False
        cands = []
        why = ""
        for i, t in enumerate(tables):
            if i in used:
                continue
            ok, w = header_seq(t["header"], exp_headers)
            if ok:
                cands.append((i, t))
            elif not why:
                why = w
        if not cands:
            if optional:
                continue
            return res(f.name, "FAIL", why or "未找到登记表头")
        if exp_rows:
            pick = None
            for i, t in cands:
                actual_rows = [str(c[0]).strip() for _, c in t["rows"] if c]
                if all(r in actual_rows for r in exp_rows):
                    pick = (i, t)
                    break
            if pick is None:
                i, t = cands[0]
                actual_rows = [str(c[0]).strip() for _, c in t["rows"] if c]
                missing = [r for r in exp_rows if r not in actual_rows]
                return res(f.name, "FAIL", "缺行：" + "／".join(missing))
        else:
            pick = cands[0]
        used.add(pick[0])
        if len(pick[1]["header"]) > len(exp_headers):
            notes.append(f"多 {len(pick[1]['header']) - len(exp_headers)} 列")
    return res(f.name, "PASS", "；".join(sorted(set(notes))))


def resolve_mode(arg: str, step: Path) -> str:
    """auto：批次状态 clause_check 为 warn 或档型 pilot，旧表头放行。"""
    if arg != "auto":
        return arg
    root = find_task_root(step)
    if root:
        p = root / "批次状态.json"
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                d = {}
            v = str(d.get("clause_check") or "").strip()
            if v == "warn":
                return "legacy"
            if v in ("strict", "off"):
                return "strict"
            prof = str(d.get("profile") or "")
            if prof:
                try:
                    if load_profile(prof).get("pilot"):
                        return "legacy"
                except Exception:
                    pass
    # 旧表形状识别：试跑件仍用六项表头，按 legacy 放行；新件用十一项表头，严核。
    d1 = find_process_doc(step, "D-1-1", step.name)
    if d1 and d1.is_file():
        for t in parse_tables(read_text(d1)):
            if "六项名称" in t["header"] or "是否齐备" in t["header"]:
                return "legacy"
    return "strict"


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--only", default="")
    ap.add_argument("--step", default="")
    ap.add_argument("--allow-missing", action="store_true")
    ap.add_argument("--mode", choices=["auto", "strict", "legacy"], default="auto")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    step = Path(args.step_dir)
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    mode = resolve_mode(args.mode, step)
    try:
        profile = load_profile(args.profile)
        registry = load_templates(profile)
    except Exception as exc:
        print(f"读取档型失败：{exc}")
        return 2

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    decl_headers = declaration_headers(registry)
    rows = []
    for item in registry:
        if item.get("declaration_only"):
            continue
        if only and item["template"] not in only:
            continue
        if args.step and item.get("step") != args.step:
            continue
        rows.append(check_one(step, item, args.allow_missing, mode,
                              decl_headers))

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print("表1：模板核对")
        print("")
        print("| 序号 | 件名 | 模板号 | 文件 | 判定 | 说明 |")
        print("|---|---|---|---|---|---|")
        for i, r in enumerate(rows, 1):
            print(f"| {i} | {r['artifact']} | {r['template']} | "
                  f"{r['file'] or '—'} | {r['verdict']} | {r['note'] or '—'} |")
        p = sum(1 for r in rows if r["verdict"] == "PASS")
        f = sum(1 for r in rows if r["verdict"] == "FAIL")
        s = sum(1 for r in rows if r["verdict"] == "SKIP")
        print("")
        print(f"合计：{len(rows)} 件，PASS {p}，FAIL {f}，SKIP {s}")

    fails = sum(1 for r in rows if r["verdict"] == "FAIL")
    if args.report:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
