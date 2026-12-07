#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""减面结构的形式核：只判步骤层，不判语义。

用法：
    python scripts/形式核.py --site .ai-agent/work/通用指南v3-优加 [--root .]

判据：
    件齐、表头齐、计数对、指纹对、read_id 在台账、时间线顺、展示三处有指纹。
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

REQUIRED = [
    "入口文件.md",
    "第一关/阅读记录.md",
    "第一关/执行计划.md",
    "第一关/第一关-产出.md",
    "第一关/运行记录.md",
    "第一关/分项展示.md",
    "第一关/展示记录.md",
    "第一关/过程文档审核记录.md",
    "第一关/读者回执.md",
    "第一关/审查拆分单.md",
    "第一关/审查台账.md",
    "第一关/审查回执汇总.md",
    "manifests/00-v3.json",
    "取证事件.jsonl",
]

COUNTS = {"C": 11, "A": 5, "P": 6, "X": 3, "T": 15, "M": 6, "E": 13}


def cn(t: str) -> int:
    return sum(1 for ch in t if "一" <= ch <= "鿿")


def ok(msg: str) -> None:
    print(f"[PASS] {msg}")


def bad(msg: str) -> None:
    print(f"[FAIL] {msg}")


def table_rows(lines: list[str], header_contains: list[str]):
    block = []
    for line in lines:
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block
    for b in []:
        yield b


def find_table(lines: list[str], header_contains: list[str]):
    for block in table_rows(lines, header_contains):
        if len(block) < 2:
            continue
        header = [c.strip() for c in block[0].strip().strip("|").split("|")]
        if all(h in header for h in header_contains):
            return header, block[2:]
    return None, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=".ai-agent/work/通用指南v3-优加")
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    site = (root / args.site).resolve()
    fails = 0

    # 1 件齐
    for rel in REQUIRED:
        if (site / rel).is_file():
            ok(f"件在：{rel}")
        else:
            bad(f"缺件：{rel}")
            fails += 1

    # 2 读据
    rp = site / "第一关/阅读记录.md"
    if rp.is_file():
        lines = rp.read_text(encoding="utf-8").splitlines()
        header, rows = find_table(lines, ["文件路径", "原文引句"])
        if header is None:
            bad("阅读记录缺读据表头（文件路径／原文引句）")
            fails += 1
        else:
            idx = {h: i for i, h in enumerate(header)}
            ledger = {}
            lp = site / "取证事件.jsonl"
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
                    fails += 1
                    continue
                src = Path(path)
                if not src.is_absolute():
                    src = root / path
                if not src.is_file():
                    bad(f"读据第 {n} 行文件找不到：{path}")
                    fails += 1
                    continue
                actual = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
                if actual != fp:
                    bad(f"读据第 {n} 行指纹不符：记录 {fp} 实际 {actual}")
                    fails += 1
                m = RANGE.search(line_spec or "")
                if not m:
                    bad(f"读据第 {n} 行行号不可解析：{line_spec!r}")
                    fails += 1
                    continue
                a, b = int(m.group(1)), int(m.group(2))
                seg = "\n".join(src.read_text(encoding="utf-8").splitlines()[a - 1:b])
                if quote and quote not in seg and re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", seg):
                    bad(f"读据第 {n} 行引句不在 {a}-{b}")
                    fails += 1
                if rid not in ledger:
                    bad(f"读据第 {n} 行 read_id 不在台账：{rid}")
                    fails += 1
                elif rid in seen:
                    bad(f"读据第 {n} 行 read_id 重复：{rid}")
                    fails += 1
                seen.add(rid)
            if fails == 0:
                ok(f"读据 {len(rows)} 行全过")

    # 3 产出计数
    pp = site / "第一关/第一关-产出.md"
    if pp.is_file():
        s = pp.read_text(encoding="utf-8")
        for prefix, want in COUNTS.items():
            got = len(re.findall(rf"^\| {prefix}-\d+", s, re.M))
            if got == want:
                ok(f"产出 {prefix} 计数 {got}")
            else:
                bad(f"产出 {prefix} 计数 {got}，应为 {want}")
                fails += 1
        sc = len(re.findall(r"^\| \d+ \| [^|]+ \| [^|]+ \| [^|]+ \| [^|]+ \|", s, re.M))
        # 自检表 15 行；用章节定位更稳
        seg = s.split("## 十二 自检表")[-1]
        sc = len(re.findall(r"^\| \d+ \|", seg, re.M))
        if sc == 15:
            ok("自检表 15 行")
        else:
            bad(f"自检表 {sc} 行，应为 15")
            fails += 1

    # 4 清单冻结
    mp = site / "manifests/00-v3.json"
    if mp.is_file():
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("guide", {}).get("fp") == "9039b22c" and len(m.get("steps", [])) == 49:
            ok("清单 49 步、指南指纹 9039b22c")
        else:
            bad("清单步数或指纹不符")
            fails += 1
        first_read = None
        lp = site / "取证事件.jsonl"
        if lp.is_file():
            for line in lp.read_text(encoding="utf-8").splitlines():
                d = json.loads(line)
                if d.get("event") == "read":
                    rid = d.get("read_id", "")
                    if len(rid) >= 15 and rid[8] == "T":
                        first_read = f"{rid[0:4]}-{rid[4:6]}-{rid[6:8]} {rid[9:11]}:{rid[11:13]}:{rid[13:15]}"
                    else:
                        first_read = d.get("ts")
                    break
        confirmed = m.get("confirmed_at", "").replace("T", " ")[:19]
        if first_read and confirmed < first_read:
            ok(f"清单冻结 {confirmed} 早于首条读事件 {first_read}")
        else:
            bad(f"清单冻结不早于首条读事件：冻结 {confirmed}，首读 {first_read}")
            fails += 1

    # 5 运行记录
    rup = site / "第一关/运行记录.md"
    if rup.is_file():
        s = rup.read_text(encoding="utf-8")
        for key in ["## 一 时间线", "## 二 运行台账", "## 三 执行结果", "## 四 计划偏差", "## 五 未完项", "## 六 生成来源", "## 七 工具不相容"]:
            if key in s:
                ok(f"运行记录有 {key[3:]}")
            else:
                bad(f"运行记录缺 {key[3:]}")
                fails += 1
        for col in ["run_id", "退出码", "失败行"]:
            if col in s:
                ok(f"运行台账有 {col}")
            else:
                bad(f"运行台账缺 {col}")
                fails += 1

    # 6 展示记录
    dp = site / "第一关/展示记录.md"
    if dp.is_file():
        s = dp.read_text(encoding="utf-8")
        places = sum(1 for k in ["对话", "入口文件", "工作现场"] if k in s)
        if places == 3:
            ok("展示记录三处齐")
        else:
            bad(f"展示记录三处只 {places} 处")
            fails += 1
        disp = site / "第一关/分项展示.md"
        if disp.is_file():
            h = hashlib.sha256(disp.read_bytes()).hexdigest()[:8]
            if h in s:
                ok(f"展示记录含展示件指纹 {h}")
            else:
                bad(f"展示记录缺展示件指纹 {h}")
                fails += 1

    # 7 审查台账
    tp = site / "第一关/审查台账.md"
    if tp.is_file():
        s = tp.read_text(encoding="utf-8")
        routes = sum(1 for k in ["代理读者", "A 形式与读数", "B 过程与回执", "C1", "C2"] if k in s)
        if routes == 5:
            ok("审查台账五路齐")
        else:
            bad(f"审查台账只 {routes} 路")
            fails += 1

    # 8 展示顶层编号唯一
    disp = site / "第一关/分项展示.md"
    if disp.is_file():
        heads = re.findall(r"^## (.+)$", disp.read_text(encoding="utf-8"), re.M)
        if len(heads) == len(set(heads)):
            ok(f"展示顶层标题唯一：{len(heads)} 条")
        else:
            bad("展示顶层标题有重号")
            fails += 1

    print(f"\n合计：FAIL {fails}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
