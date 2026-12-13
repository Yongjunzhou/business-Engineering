#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判断分类核对：抓判断件报成机械件（红线 7），并按比例抽检机械件分类。

用法：
    python 57-判断分类核对.py 表 --file <md> --class 机械件|判断件|决策件
        [--column 判读理由,理由] [--report]
    python 57-判断分类核对.py 步 --task-root <根> --step-dir <步> [--class <类>]
        [--out <抽检单>] [--report]
    python 57-判断分类核对.py 抽检 --task-root <根> --step-dir <步>
        [--class 机械件] [--percent 0.2] [--min 3] [--max 30] [--out <抽检单>] [--seed <seed>]

口径：
    机械件由工具生成、只核形状；表中出现判断列（判读理由、理由、未动理由、
    判别证据、段落功能、挂靠判据一类自由文本栏），即按判断件计。
    声明为机械件而表中有判断列的，判「判断件报成机械件」，退出码 1。
    处置、处理、判定、结论属处置或枚举栏，不作判断列（按 3.7 只查判读理由）。
    判断件与决策件不核本条；声明为判断件的，只报「无判断列」提示，不判违规。

退出码：0 通过；1 判断件报成机械件；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables  # noqa: E402

REPO = Path(__file__).resolve().parents[4]

JUDGMENT_COLUMNS = (
    "判读理由", "未动理由", "理由", "判别证据", "段落功能", "挂靠判据",
    "判断理由", "判断依据",
)
DENY_COLUMNS = ("处置", "处理", "处理办法", "判定", "结论", "判断类别")
# 数据栏与枚举栏：名字命中也不按判断列；自由文本探针跳过这些栏。
DATA_COLUMNS = ("原句", "引句", "原文", "改动前", "改动后", "实际事项",
                "产出位置", "路径", "文件名", "件名", "材料", "读数", "偏差",
                "未完项", "起止", "时间", "段号", "句序", "序号", "编号",
                "行号", "位置", "类别", "状态", "数量", "字数", "段数", "件数",
                "内容", "项", "依据", "改前", "改后")
SEP = re.compile(r"^:?-{3,}:?$")

SKIP_NAME_PARTS = (
    "路由卡", "停点动作清单", "审查回执", "读者回执", "审查拆分单",
    "语义审查回执", "过程审查回执", "内容审查回执", "修改回执",
)
SKIP_PREFIXES = ("D-1-1", "D-1-2", "D-1-4", "D-1-5", "D-1-6")


def cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    parts = re.split(r"(?<!\\)\|", s)
    return [p.replace("\\|", "|").strip() for p in parts]


def is_sep(line: str) -> bool:
    cs = cells(line)
    return len(cs) >= 2 and all(SEP.match(c) for c in cs)


def lines_outside_fence(text: str):
    fence = False
    in_list = False
    for line in text.splitlines():
        st = line.strip()
        if st.startswith("```") or st.startswith("~~~"):
            fence = not fence
            continue
        if fence:
            continue
        if re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
            in_list = True
            yield line
            continue
        if line.startswith("    ") or line.startswith("\t"):
            if in_list:
                yield line
            continue
        if st:
            in_list = False
        yield line


def split_block(block: list[str]):
    """把一个连续表块按分隔行切成若干表；相邻表无空行也能切开。"""
    i = 0
    while i < len(block):
        if i + 1 < len(block) and is_sep(block[i + 1]):
            header = cells(block[i])
            rows = []
            j = i + 2
            while j < len(block) and not is_sep(block[j]):
                rows.append(cells(block[j]))
                j += 1
            if j < len(block) and is_sep(block[j]):
                if rows:
                    rows.pop()          # 上一行是下一张表的表头
                yield header, rows
                i = j - 1
            else:
                yield header, rows
                i = j
        else:
            i += 1


def tables(text: str):
    block: list[tuple[int, str]] = []
    for ln, line in enumerate(lines_outside_fence(text), 1):
        if line.lstrip().startswith("|"):
            block.append((ln, line))
        else:
            if block:
                yield from split_block([x[1] for x in block])
                block = []
    if block:
        yield from split_block([x[1] for x in block])


def judgment_columns(header: list[str], rows: list[list[str]]) -> list[dict]:
    """找出有非空值的判断列；返回列名、非空行数与样例。

    两路认法：名字命中判读理由一族；名字没命中、内容是自由文本的，
    按 3.7「一类自由文本栏」认。数据栏与枚举栏不认。
    """
    out = []
    for i, name in enumerate(header):
        n = name.strip()
        if not n or n in DENY_COLUMNS:
            continue
        vals = [r[i].strip() for r in rows if i < len(r) and r[i].strip()]
        vals = [v for v in vals if v not in ("—", "-", "无", "/")]
        if not vals:
            continue
        by_name = any(n == j or n.endswith(j) or j in n for j in JUDGMENT_COLUMNS)
        data = any(k in n for k in DATA_COLUMNS)
        if by_name and not data:
            out.append({"column": n, "rows": len(vals), "sample": vals[0][:50]})
            continue
        if by_name or data or len(vals) < 5:
            continue
        prose = [v for v in vals if len(v) >= 8]
        if len(prose) / len(vals) >= 0.5:
            out.append({"column": n, "rows": len(vals),
                        "sample": vals[0][:50], "free_text": True})
    return out


def find_false_mechanical(path: Path, declared: str) -> tuple[bool, list[str], list[dict]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    findings: list[str] = []
    seen: list[dict] = []
    for idx, (header, rows) in enumerate(tables(text), 1):
        if not header or not rows:
            continue
        cols = judgment_columns(header, rows)
        if not cols:
            continue
        seen.extend(cols)
        detail = "；".join(
            f"「{c['column']}」{c['rows']} 行非空，例「{c['sample']}」" for c in cols)
        findings.append(f"第 {idx} 张表含判断列：{detail}")
    if declared == "机械件" and findings:
        return True, findings, seen
    return False, findings, seen


def class_from_card(step_dir: Path) -> str:
    card = step_dir / "路由卡.md"
    if not card.is_file():
        return ""
    text = card.read_text(encoding="utf-8", errors="replace")
    for table in parse_tables(text):
        for _, row in table["rows"]:
            if row and row[0].strip() in ("判断类别", "判断类"):
                return row[1].strip() if len(row) > 1 else ""
    m = re.search(r"判断类别[：:]\s*(\S+)", text)
    return m.group(1).strip() if m else ""


def class_from_state(task_root: Path, step: str) -> str:
    p = task_root / "批次状态.json"
    if not p.is_file():
        return ""
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return ""
    if str(d.get("judgment_class_step") or "") != str(step):
        return ""
    return str(d.get("judgment_class") or "")


def output_files(step_dir: Path) -> list[Path]:
    out = []
    for p in sorted(step_dir.glob("*.md")):
        if any(k in p.name for k in SKIP_NAME_PARTS):
            continue
        if any(p.name.startswith(k) for k in SKIP_PREFIXES):
            continue
        out.append(p)
    return out


def 表_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--class", dest="declared", required=True,
                    choices=["机械件", "判断件", "决策件"])
    ap.add_argument("--column", default="", help="追加判断列名，逗号分隔")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    global JUDGMENT_COLUMNS
    if args.column:
        JUDGMENT_COLUMNS = tuple(
            [x.strip() for x in args.column.split(",") if x.strip()]) + JUDGMENT_COLUMNS

    p = Path(args.file)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    bad, findings, cols = find_false_mechanical(p, args.declared)
    if args.declared != "机械件":
        print(f"N/A  {p.name}：声明{args.declared}，不核红线 7")
        return 0
    if bad:
        print(f"FAIL  {p.name}：声明机械件，实为判断件；判断件报成机械件（红线 7）")
        for x in findings:
            print(f"  - {x}")
        return 0 if args.report else 1
    print(f"PASS  {p.name}：声明机械件，表中无判断列")
    return 0


def 步_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--class", dest="declared", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    step_dir = Path(args.step_dir).resolve()
    cls = (args.declared.strip() or class_from_card(step_dir)
           or class_from_state(task_root, step_dir.name))
    if cls in ("", "未标", "待标", "—", "-"):
        files = output_files(step_dir)
        judged = []
        for p in files:
            _, findings, _ = find_false_mechanical(p, "机械件")
            if findings:
                judged.append(p.name)
        if judged:
            print(f"FAIL  本步未标判断类别，且 {', '.join(judged)} 有判断列；"
                  "先按 6.2 补标判断件、机械件或决策件（红线 7）")
            return 0 if args.report else 1
        print("N/A  本步未标判断类别，表中无判断列；按机械件放行")
        return 0
    if cls != "机械件":
        print(f"PASS  步 {step_dir.name}：声明{cls}，不核红线 7")
        return 0

    files = output_files(step_dir)
    if not files:
        print(f"PASS  步 {step_dir.name}：无可核表")
        return 0
    fails = 0
    for p in files:
        bad, findings, _ = find_false_mechanical(p, cls)
        if bad:
            fails += 1
            print(f"FAIL  {p.name}：判断件报成机械件（红线 7）")
            for x in findings:
                print(f"  - {x}")
    if args.out:
        write_sheet(Path(args.out), step_dir, files, cls, seed="")
    print(f"{'FAIL' if fails else 'PASS'}  步 {step_dir.name}：{len(files)} 件，"
          f"{fails} 件判断件报成机械件")
    return 0 if (args.report or not fails) else 1


def collect_tables(files: list[Path]) -> list[dict]:
    pool = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        for idx, (header, rows) in enumerate(tables(text), 1):
            if not header or not rows:
                continue
            pool.append({"file": str(p).replace("\\", "/"), "table": idx,
                         "header": "；".join(header), "rows": len(rows),
                         "cols": judgment_columns(header, rows)})
    return pool


def write_sheet(out: Path, step_dir: Path, files: list[Path], cls: str,
                seed: str, picked: list[dict] | None = None,
                pool: list[dict] | None = None) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 判断分类抽检单", "",
             f"步 {step_dir.name}｜声明 {cls}｜抽取时刻 {now}"]
    if seed:
        lines += [f"随机种子 `{seed}`；候选表 {len(pool or [])} 张，抽 {len(picked or [])} 张。", ""]
        lines += ["## 一 抽中表", "",
                  "| 序 | 件 | 表 | 表头 | 行数 | 判断列 | 抽检判定 | 签字 |",
                  "|---|---|---|---|---|---|---|---|"]
        for i, t in enumerate(picked or [], 1):
            cols = "、".join(c["column"] for c in t["cols"]) or "无"
            lines.append(f"| {i} | {Path(t['file']).name} | {t['table']} | "
                         f"{t['header'][:40]} | {t['rows']} | {cols} |  |  |")
    else:
        lines += ["", "## 一 待核件", "",
                  "| 序 | 件 | 表 | 表头 | 行数 | 判断列 | 抽检判定 | 签字 |",
                  "|---|---|---|---|---|---|---|---|"]
        for i, t in enumerate(pool or [], 1):
            cols = "、".join(c["column"] for c in t["cols"]) or "无"
            lines.append(f"| {i} | {Path(t['file']).name} | {t['table']} | "
                         f"{t['header'][:40]} | {t['rows']} | {cols} |  |  |")
    lines += ["", "抽表由脚本定，判定与签字由确认人给。判断列非空即按判断件计，"
              "发现判断件报成机械件的，按红线 7 开牌。", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")


def 抽检_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--class", dest="declared", default="机械件")
    ap.add_argument("--percent", type=float, default=0.20)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", default="")
    args = ap.parse_args()

    step_dir = Path(args.step_dir).resolve()
    if args.declared != "机械件":
        print(f"N/A  声明{args.declared}；抽检分类只对机械件")
        return 0
    pool = collect_tables(output_files(step_dir))
    if not pool:
        print("没有可抽的表")
        return 2
    n = max(args.min, math.ceil(len(pool) * args.percent))
    n = min(n, args.max, len(pool))
    seed = args.seed or secrets.token_hex(8)
    picked = random.Random(seed).sample(pool, n)
    out = Path(args.out)
    write_sheet(out, step_dir, output_files(step_dir), args.declared,
                seed=seed, picked=picked, pool=pool)
    print(f"候选 {len(pool)} 张，抽 {n} 张，种子 {seed}")
    print(f"抽检单 {out}")
    return 0


子命令 = {"表": 表_main, "步": 步_main, "抽检": 抽检_main}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 2
    name = sys.argv.pop(1)
    return 子命令[name]()


if __name__ == "__main__":
    sys.exit(main())
