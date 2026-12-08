#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""减面结构的形式核（引擎版）：只判步骤层，不判语义。

用法：
    python 02-形式核对.py --site <工作现场> --profile 03-判据参数/<档型>.json [--root .]

档型声明：件齐、读据表头、产出计数、清单指纹、运行记录段、展示三处、审查台账路数。
引擎只做通用判法；件名、表头、计数、路数由档型给。
任一 FAIL 退出码 1；全 PASS 退出码 0。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HEX8 = re.compile(r"^[0-9a-f]{8}$")
RANGE = re.compile(r"(\d+)\s*[—\-~－]\s*(\d+)")


def table_blocks(lines: list[str]):
    block = []
    for line in lines:
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def find_table(lines: list[str], header_contains: list[str]):
    for block in table_blocks(lines):
        if len(block) < 2:
            continue
        header = [c.strip() for c in block[0].strip().strip("|").split("|")]
        if all(h in header for h in header_contains):
            return header, block[2:]
    return None, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    site = (root / args.site).resolve()
    prof = json.loads((root / args.profile).read_text(encoding="utf-8"))
    fails = 0
    oks = 0

    def ok(msg: str) -> None:
        nonlocal oks
        oks += 1
        print(f"[PASS] {msg}")

    def bad(msg: str) -> None:
        nonlocal fails
        fails += 1
        print(f"[FAIL] {msg}")

    # 0 档型完整度：缺组的档型不得静默放行
    for group, keys in (
        ("读据", ("read_file", "read_header")),
        ("产出", ("output_file",)),
        ("运行", ("run_file", "run_sections")),
        ("展示", ("display_file", "display_record")),
        ("台账", ("ledger_file",)),
    ):
        if not all(prof.get(k) for k in keys):
            bad(f"档型缺{group}组：{'／'.join(keys)}")

    # 1 件齐
    for rel in prof.get("required_files", []):
        if (site / rel).is_file():
            ok(f"件在：{rel}")
        else:
            bad(f"缺件：{rel}")

    # 2 读据
    rp = site / prof["read_file"] if prof.get("read_file") else None
    if rp and rp.is_file():
        lines = rp.read_text(encoding="utf-8").splitlines()
        header, rows = find_table(lines, prof.get("read_header", ["文件路径", "原文引句"]))
        if header is None:
            bad("读据表头缺列")
        else:
            idx = {h: i for i, h in enumerate(header)}
            ledger = {}
            lp = site / prof.get("ledger_events", "取证事件.jsonl")
            if lp.is_file():
                for line in lp.read_text(encoding="utf-8").splitlines():
                    d = json.loads(line)
                    if d.get("event") == "read":
                        ledger[d["read_id"]] = d
            seen = set()
            for n, row in enumerate(rows, 1):
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                get = lambda k: cells[idx[k]] if k in idx and idx[k] < len(cells) else ""
                path, line_spec, fp = get("文件路径"), get("读到行号"), get("指纹前八位")
                rid, quote = get("read_id"), get("原文引句")
                if not HEX8.match(fp or ""):
                    bad(f"读据第 {n} 行指纹不合八位：{fp!r}")
                    continue
                src = Path(path)
                if not src.is_absolute():
                    src = root / path
                if not src.is_file():
                    bad(f"读据第 {n} 行文件找不到：{path}")
                    continue
                actual = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
                if actual != fp:
                    bad(f"读据第 {n} 行指纹不符：记录 {fp} 实际 {actual}")
                m = RANGE.search(line_spec or "")
                if not m:
                    bad(f"读据第 {n} 行行号不可解析：{line_spec!r}")
                    continue
                a, b = int(m.group(1)), int(m.group(2))
                seg = "\n".join(src.read_text(encoding="utf-8").splitlines()[a - 1:b])
                if quote and quote not in seg and re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", seg):
                    bad(f"读据第 {n} 行引句不在 {a}-{b}")
                if rid not in ledger:
                    bad(f"读据第 {n} 行 read_id 不在台账：{rid}")
                elif rid in seen:
                    bad(f"读据第 {n} 行 read_id 重复：{rid}")
                seen.add(rid)
            ok(f"读据 {len(rows)} 行已核")

    # 3 产出计数
    op = site / prof["output_file"] if prof.get("output_file") else None
    if op and op.is_file():
        s = op.read_text(encoding="utf-8")
        for prefix, want in prof.get("count_prefixes", {}).items():
            got = len(re.findall(rf"^\| {prefix}-\d+", s, re.M))
            if got == want:
                ok(f"产出 {prefix} 计数 {got}")
            else:
                bad(f"产出 {prefix} 计数 {got}，应为 {want}")
        sec = prof.get("self_check_section")
        want = prof.get("self_check_count")
        if sec and want:
            seg = s.split(sec)[-1]
            got = len(re.findall(r"^\| \d+ \|", seg, re.M))
            if got == want:
                ok(f"自检表 {got} 行")
            else:
                bad(f"自检表 {got} 行，应为 {want}")

    # 4 清单冻结
    mp = site / prof["manifest"] if prof.get("manifest") else None
    if mp and mp.is_file():
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("guide", {}).get("fp") == prof.get("manifest_fp") and len(m.get("steps", [])) == prof.get("manifest_steps"):
            ok(f"清单 {len(m.get('steps', []))} 步、指纹 {m.get('guide', {}).get('fp')}")
        else:
            bad("清单步数或指纹不符")
        first_read = None
        lp = site / prof.get("ledger_events", "取证事件.jsonl")
        if lp.is_file():
            for line in lp.read_text(encoding="utf-8").splitlines():
                d = json.loads(line)
                if d.get("event") == "read":
                    rid = d.get("read_id", "")
                    first_read = (f"{rid[0:4]}-{rid[4:6]}-{rid[6:8]} {rid[9:11]}:{rid[11:13]}:{rid[13:15]}"
                                  if len(rid) >= 15 and rid[8] == "T" else d.get("ts"))
                    break
        confirmed = m.get("confirmed_at", "").replace("T", " ")[:19]
        if first_read and confirmed < first_read:
            ok(f"清单冻结 {confirmed} 早于首条读事件 {first_read}")
        else:
            bad(f"清单冻结不早于首条读事件：{confirmed} / {first_read}")

    # 5 运行记录
    rp2 = site / prof["run_file"] if prof.get("run_file") else None
    if rp2 and rp2.is_file():
        s = rp2.read_text(encoding="utf-8")
        for key in prof.get("run_sections", []):
            if key in s:
                ok(f"运行记录有 {key[3:]}")
            else:
                bad(f"运行记录缺 {key[3:]}")
        for col in prof.get("run_columns", []):
            if col in s:
                ok(f"运行台账有 {col}")
            else:
                bad(f"运行台账缺 {col}")

    # 6 展示记录与三处
    dp = site / prof["display_record"] if prof.get("display_record") else None
    if dp and dp.is_file():
        s = dp.read_text(encoding="utf-8")
        places = sum(1 for k in prof.get("display_places", []) if k in s)
        if places == len(prof.get("display_places", [])):
            ok("展示记录落点齐")
        else:
            bad(f"展示记录只 {places} 处落点")
        disp = site / prof["display_file"]
        if disp.is_file():
            h = hashlib.sha256(disp.read_bytes()).hexdigest()[:8]
            if h in s:
                ok(f"展示记录含展示件指纹 {h}")
            else:
                bad(f"展示记录缺展示件指纹 {h}")

    # 7 审查台账
    tp = site / prof["ledger_file"] if prof.get("ledger_file") else None
    if tp and tp.is_file():
        s = tp.read_text(encoding="utf-8")
        routes = sum(1 for k in prof.get("ledger_routes", []) if k in s)
        if routes == len(prof.get("ledger_routes", [])):
            ok("审查台账路数齐")
        else:
            bad(f"审查台账只 {routes} 路")

    # 8 展示顶层标题唯一
    disp = site / prof["display_file"] if prof.get("display_file") else None
    if disp and disp.is_file():
        heads = re.findall(r"^## (.+)$", disp.read_text(encoding="utf-8"), re.M)
        if len(heads) == len(set(heads)):
            ok(f"展示顶层标题唯一：{len(heads)} 条")
        else:
            bad("展示顶层标题有重号")

    # 9 表行计数（档型声明）
    for spec in prof.get("header_rows", []):
        fp = site / spec["file"]
        if not fp.is_file():
            bad(f"表行计数缺件：{spec['file']}")
            continue
        lines = fp.read_text(encoding="utf-8").splitlines()
        header, rows = find_table(lines, spec["header"])
        if header is None:
            bad(f"表头缺列：{spec['file']}")
        elif len(rows) != spec["rows"]:
            bad(f"表行 {spec['file']} 实际 {len(rows)}，应为 {spec['rows']}")
        else:
            ok(f"表行 {spec['file']} {len(rows)} 行")

    print(f"\n合计：PASS {oks}，FAIL {fails}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
