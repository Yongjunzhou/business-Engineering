#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板核对：内容件在不在，表头与模板登记对不对得上。

它只管形式，不管语义。判据是档型登记的模板表头，不是脚本另立的规则。

用法：
    python 03-模板核对.py <步目录> [--profile doc-authoring]
        [--step 1.1] [--only D-3-1-1,D-3-1-2]
        [--allow-missing] [--report] [--json]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import TOOL_DIR, ensure_utf8, load_profile, parse_tables, read_text  # noqa: E402

PROFILE_DIR = TOOL_DIR / "03-判据参数"
SKIP_PREFIX = ("D-1-",)


def load_templates(profile: dict) -> list[dict]:
    name = profile.get("templates_file", "文档模板.json")
    p = next((x for x in sorted(PROFILE_DIR.rglob(f"*{name}")) if x.is_file()), None)
    if p is None:
        raise FileNotFoundError(f"模板登记不存在：{name}")
    return json.loads(p.read_text(encoding="utf-8"))


def find_file(step: Path, artifact: str) -> Path | None:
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


def check_one(step: Path, item: dict, allow_missing: bool) -> dict:
    artifact = item["artifact"]
    code = item["template"]
    f = find_file(step, artifact)
    if not f:
        if allow_missing or code.startswith("D-4"):
            return {"artifact": artifact, "template": code, "file": "",
                    "verdict": "SKIP", "note": "缺件（条件件或允许缺件）"}
        return {"artifact": artifact, "template": code, "file": "",
                "verdict": "FAIL", "note": "缺件"}
    tables = parse_tables(read_text(f))
    notes = []
    used: set[int] = set()
    for expected in item.get("tables", []):
        exp_headers = expected.get("headers", []) if isinstance(expected, dict) else expected
        exp_rows = expected.get("rows", []) if isinstance(expected, dict) else []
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
            return {"artifact": artifact, "template": code, "file": f.name,
                    "verdict": "FAIL", "note": why or "未找到登记表头"}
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
                return {"artifact": artifact, "template": code, "file": f.name,
                        "verdict": "FAIL", "note": "缺行：" + "／".join(missing)}
        else:
            pick = cands[0]
        used.add(pick[0])
        if len(pick[1]["header"]) > len(exp_headers):
            notes.append(f"多 {len(pick[1]['header']) - len(exp_headers)} 列")
    return {"artifact": artifact, "template": code, "file": f.name,
            "verdict": "PASS", "note": "；".join(sorted(set(notes)))}


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--only", default="")
    ap.add_argument("--step", default="")
    ap.add_argument("--allow-missing", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    step = Path(args.step_dir)
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    try:
        profile = load_profile(args.profile)
        registry = load_templates(profile)
    except Exception as exc:
        print(f"读取档型失败：{exc}")
        return 2

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    rows = []
    for item in registry:
        if only and item["template"] not in only:
            continue
        if args.step and item.get("step") != args.step:
            continue
        rows.append(check_one(step, item, args.allow_missing))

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
