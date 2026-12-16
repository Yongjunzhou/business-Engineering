#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审查回执核对：语义审查到底做没做，用回执、读迹与毒样三样核。

它核六件事：
    1. 回执八项齐；本检查器核六项最小核：户头、核对项、发现清单、毒样、读迹、结论。
    2. 每条发现的位置打不开、档位不在四值内、判据空着，记 FAIL。
    3. 毒样三处必须全报出；少一处，这一路审查不算闭合。
    4. 读迹里的 read_id 必须在取证事件台账里找得到；没有台账按未读。
    5. 有审查拆分单时，每路检查项至少三条；加 --require-split 时缺单即失败。
    6. 给 --poison-key 时核出题凭证：seed、候选与干净件指纹、缺陷三处，候选件实算指纹要对上。

用法：
    python 04-回执核对.py <回执文件或步目录> [--task-root <根>]
        [--report] [--json]

退出码：0 全过；1 有 FAIL；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_task_root, parse_tables, read_text  # noqa: E402

REQUIRED_SECTIONS = ("户头", "核对项", "发现清单", "毒样", "读迹", "结论")
DISPOSITIONS = {"退回", "补正", "判留", "转裁定"}
EMPTY_WORDS = {"通过", "未发现", "无问题", "已查", "无", ""}
CHECK_MARKS = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]")


def count_checks(cell: str) -> int:
    """数一路的检查项。先认圈号；没有圈号按分号、顿号切；仍只有一段按一条算。

    不按逗号切：一条检查项里常带逗号，按逗号切会把一条数成两条。
    """
    s = cell.strip()
    if not s:
        return 0
    marks = CHECK_MARKS.findall(s)
    if marks:
        return len(marks)
    parts = [p for p in re.split(r"[；;、]", s) if p.strip()]
    return len(parts) if len(parts) > 1 else 1


def find_file(base: Path, name: str) -> Path:
    """先找原名，再找带编号的同名件。"""
    p = base / name
    if p.is_file():
        return p
    hits = sorted(base.glob(f"*{name}"))
    return hits[0] if hits else p


def find_dir(base: Path, name: str) -> Path:
    p = base / name
    if p.is_dir():
        return p
    hits = sorted(base.glob(f"*{name}"))
    return hits[0] if hits else p


def find_split_sheet(step: Path, task_root: Path) -> Path | None:
    for base in (step, task_root, step.parent):
        p = find_file(base, "审查拆分单.md")
        if p.is_file():
            return p
    return None


def table_by_header(tables, *cols):
    for t in tables:
        if all(c in t["header"] for c in cols):
            return t
    return None


def rows_of(t):
    return [c for _, c in t["rows"]] if t else []


def get(cells, header, name):
    if name not in header:
        return ""
    i = header.index(name)
    return cells[i].strip() if i < len(cells) else ""


def parse_location(text: str):
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", text)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def read_ids_from_ledger(task_root: Path) -> set[str]:
    ids = set()
    p = find_file(task_root, "取证事件.jsonl")
    if not p.is_file():
        return ids
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("read_id"):
            ids.add(str(d["read_id"]))
    return ids


def run_ids_from_ledger(task_root: Path) -> set[str]:
    ids = set()
    for name in ("五查运行台账.jsonl", "取证事件.jsonl"):
        p = find_file(task_root, name)
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("run_id"):
                ids.add(str(d["run_id"]))
    return ids


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--require-split", action="store_true")
    ap.add_argument("--poison-key", default="")
    ap.add_argument("--poison-dir", default="")
    ap.add_argument("--require-poison-key", action="store_true")
    ap.add_argument("--require-evidence", action="store_true")
    ap.add_argument("--require-independent", action="store_true")
    ap.add_argument("--allowed-agent-ids", default="")
    args = ap.parse_args()

    target = Path(args.target)
    if target.is_dir():
        receipt = find_file(target, "语义审查回执.md")
        if not receipt.is_file():
            receipt = find_file(target, "审查回执.md")
    else:
        receipt = target
    if not receipt.is_file():
        print(f"回执不存在：{receipt}")
        return 1
    step = receipt.parent
    task_root = Path(args.task_root) if args.task_root else find_task_root(step)
    text = read_text(receipt)
    tables = parse_tables(text)

    # 模型 3.0：D-5-3 回执，十栏目加核对项、发现清单两张表。
    if "毒样报出情况" in text or "审查会话号与父会话号" in text:
        from 模型30 import parse_receipt_text, receipt_problems  # noqa: E402
        pr = parse_receipt_text(text)
        fails: list[str] = list(receipt_problems(pr))
        fields = pr.get("fields") or {}
        for k in ("类别", "轮次", "路次", "被审范围与输入行段", "被审件指纹",
                  "agent_id", "审查会话号与父会话号", "结论", "毒样报出情况", "读迹覆盖"):
            if not str(fields.get(k) or "").strip():
                msg = f"缺栏目：{k}"
                if msg not in fails:
                    fails.append(msg)
        # 发现清单：档位只许必改或建议，五字段须齐。
        for t in tables:
            hdr = [str(h).strip() for h in t["header"]]
            tier_col = next((h for h in hdr if "档位" in h), "")
            if not tier_col:
                continue
            for r in rows_of(t):
                if not any(str(c).strip() for c in r):
                    continue
                tier = get(r, hdr, tier_col)
                if "必改" not in tier and "建议" not in tier:
                    fails.append(f"发现档位不在必改、建议内：{tier or '空'}")
                for col in ("编号", "位置", "问题", "处置建议"):
                    if col not in hdr or not get(r, hdr, col):
                        fails.append(f"发现缺字段：{col}")
        # 执行单/拆分：沿用拆分单核。
        if args.require_split and find_split_sheet(step, task_root) is None:
            fails.append("要求拆分但缺审查拆分单")
        if args.json:
            print(json.dumps({"receipt": str(receipt), "fails": fails},
                             ensure_ascii=False, indent=1))
        else:
            print("表1：审查回执核对（模型 3.0）")
            print("")
            print("| 项目 | 内容 |")
            print("|---|---|")
            print(f"| 回执 | {receipt} |")
            print(f"| 结论 | {pr.get('conclusion') or '空'} |")
            print(f"| 发现 | {pr.get('findings_total', 0)} 条 |")
            print("")
            if fails:
                print("失败项：")
                for f in fails:
                    print(f"- {f}")
            else:
                print("全部通过。")
        if args.report:
            return 0
        return 1 if fails else 0

    fails = []
    for sec in REQUIRED_SECTIONS:
        if sec not in text:
            fails.append(f"缺段落：{sec}")

    head = table_by_header(tables, "项目", "内容")
    head_rows = rows_of(head)
    hh = head["header"] if head else []
    for key in ("代理标识", "run_id", "审查起止", "审查件数"):
        if not any(get(r, hh, "项目") == key and get(r, hh, "内容") for r in head_rows):
            fails.append(f"户头缺：{key}")
    if args.require_independent:
        agent = next((get(r, hh, "内容") for r in head_rows
                      if get(r, hh, "项目") == "代理标识"), "")
        allowed = [x.strip() for x in args.allowed_agent_ids.split(",") if x.strip()]
        if allowed:
            if not any(x in agent for x in allowed):
                fails.append(f"要求独立复核，代理标识不在允许清单：{agent or '空'}")
        elif any(x in agent for x in ("主笔", "自查", "AI", "Claude")):
            fails.append(f"要求独立复核，代理标识仍是自审：{agent or '空'}")

    run_id = ""
    for r in head_rows:
        if get(r, hh, "项目") == "run_id":
            run_id = get(r, hh, "内容")
    ledger_runs = run_ids_from_ledger(task_root)
    if run_id and ledger_runs and run_id not in ledger_runs:
        fails.append(f"run_id 不在台账：{run_id}")
    if run_id and not ledger_runs:
        fails.append("没有运行台账，run_id 无法核")

    check = table_by_header(tables, "件名", "层次", "项目") or table_by_header(tables, "件名", "层", "项")
    if check is None:
        fails.append("缺核对项表")
    else:
        item_col = "项目" if "项目" in check["header"] else "项"
        for r in rows_of(check):
            if not get(r, check["header"], "件名") or not get(r, check["header"], item_col):
                fails.append("核对项有空行")
            for c in r:
                if c.strip() in EMPTY_WORDS:
                    fails.append(f"核对项只写「{c.strip()}」，按未审")
                    break
            if args.require_evidence:
                ev = get(r, check["header"], "证据位置")
                if not ev:
                    fails.append("核对项缺证据位置")
                    continue
                path_s, line = parse_location(ev)
                if not path_s or not line:
                    fails.append(f"证据位置不可解析：{ev}")
                    continue
                f = (step / path_s) if not Path(path_s).is_absolute() else Path(path_s)
                if not f.is_file() and not Path(path_s).is_absolute():
                    alt = task_root / path_s
                    if alt.is_file():
                        f = alt
                if not f.is_file():
                    fails.append(f"证据位置打不开：{path_s}")
                elif line < 1 or line > len(read_text(f).splitlines()):
                    fails.append(f"证据位置行号越界：{path_s}:{line}")

    found = table_by_header(tables, "序号", "位置", "判据")
    if found is None:
        fails.append("缺发现清单")
    else:
        for r in rows_of(found):
            loc = get(r, found["header"], "位置")
            path_s, line = parse_location(loc)
            if not path_s or not line:
                fails.append(f"发现位置不可解析：{loc or '空'}")
                continue
            f = (step / path_s) if not Path(path_s).is_absolute() else Path(path_s)
            if not f.is_file() and not Path(path_s).is_absolute():
                alt = task_root / path_s
                if alt.is_file():
                    f = alt
            if not f.is_file():
                fails.append(f"发现位置打不开：{path_s}")
            else:
                n = len(read_text(f).splitlines())
                if line < 1 or line > n:
                    fails.append(f"发现行号越界：{path_s}:{line}")
            if not get(r, found["header"], "判据"):
                fails.append("发现缺判据")
            if get(r, found["header"], "档位") not in DISPOSITIONS:
                fails.append(f"发现档位不在四值内：{get(r, found['header'], '档位') or '空'}")

    poison = table_by_header(tables, "缺陷", "报出")
    if poison is None:
        fails.append("缺毒样表")
    else:
        prows = rows_of(poison)
        if len(prows) != 3:
            fails.append(f"毒样应三处，实为 {len(prows)} 处")
        for r in prows:
            if get(r, poison["header"], "报出") != "是":
                fails.append(f"毒样第 {get(r, poison['header'], '缺陷')} 处未报出")

    rd = table_by_header(tables, "read_id")
    if rd is None:
        fails.append("缺读迹表")
    else:
        ledger = read_ids_from_ledger(task_root)
        for r in rows_of(rd):
            rid = get(r, rd["header"], "read_id")
            if not rid:
                fails.append("读迹有空行")
            elif ledger and rid not in ledger:
                fails.append(f"read_id 不在台账：{rid}")
        if not ledger:
            fails.append("没有取证事件台账，读迹无法核")

    for name in ("毒样副本.md",):
        if not (find_file(find_dir(step, "语义毒样"), name).is_file()
                or find_file(find_dir(task_root, "语义毒样"), name).is_file()):
            fails.append(f"缺语义毒样：语义毒样/{name}")

    poison_status = "未核"
    if args.poison_key:
        pk = Path(args.poison_key)
        if not pk.is_file():
            fails.append(f"毒样凭证不存在：{pk}")
            poison_status = "缺"
        else:
            try:
                d = json.loads(read_text(pk))
            except json.JSONDecodeError:
                fails.append(f"毒样凭证不是 JSON：{pk}")
                d = {}
            if not d:
                poison_status = "缺"
            elif d.get("kind") == "语义":
                pdir = Path(args.poison_dir) if args.poison_dir else find_dir(task_root, "语义毒样")
                pkg = pdir / str(d.get("package", ""))
                if not pkg.is_file():
                    fails.append(f"语义毒样包不存在：{pkg}")
                else:
                    fp = hashlib.sha256(pkg.read_bytes()).hexdigest()[:8]
                    if fp != d.get("package_fp"):
                        fails.append(f"语义毒样包指纹不符：{fp} 对 {d.get('package_fp')}")
                if len(d.get("defects", [])) != 3:
                    fails.append("语义毒样缺陷不是三处")
                key_defects = []
                for i, dft in enumerate(d.get("defects") or [], 1):
                    typ = str(dft.get("type", "")).strip() if isinstance(dft, dict) else ""
                    if typ not in ("引句与断言对不上", "定义与用法相抵", "跨件口径不一"):
                        fails.append(f"语义毒样第 {i} 处类型不合：{typ or '空'}")
                    if not isinstance(dft, dict) or not str(dft.get("commit") or "").strip():
                        fails.append(f"语义毒样第 {i} 处缺承诺哈希")
                    if isinstance(dft, dict) and ("original" in dft or "line" in dft):
                        fails.append(f"语义毒样第 {i} 处凭证含原句或行号")
                    key_defects.append(typ)
                issuer = str(d.get("issuer") or "").strip()
                reviewer = next((get(r, hh, "内容") for r in head_rows
                                 if get(r, hh, "项目") == "代理标识"), "")
                if not issuer:
                    fails.append("毒样凭证缺出题会话 issuer")
                elif re.fullmatch(r"[0-9a-fA-F-]{8,}", reviewer or "") and reviewer == issuer:
                    fails.append("出题者与会话审查者为同一会话")
                if poison is not None:
                    receipt_defects = [get(r, poison["header"], "缺陷")
                                       for r in rows_of(poison)]
                    for kd in key_defects:
                        if kd and not any(kd in rd or rd in kd for rd in receipt_defects):
                            fails.append(f"毒样回执未对应凭证缺陷：{kd}")
                poison_status = "缺" if any(
                    "毒样凭证" in f or "毒样包" in f or "毒样回执" in f for f in fails
                ) else "齐"
            else:
                for k in ("seed", "candidate_fp", "negative_fp"):
                    if not d.get(k):
                        fails.append(f"毒样凭证缺 {k}")
                if len(d.get("defects", [])) != 3:
                    fails.append("毒样凭证缺陷不是三处")
                pdir = Path(args.poison_dir) if args.poison_dir else find_dir(task_root, "语义毒样")
                pos = pdir / str(d.get("positive", ""))
                if not pos.is_file():
                    fails.append(f"毒样候选件不存在：{pos}")
                else:
                    fp = hashlib.sha256(pos.read_bytes()).hexdigest()[:8]
                    if fp != d.get("candidate_fp"):
                        fails.append(f"候选件指纹不符：{fp} 对 {d.get('candidate_fp')}")
                key_defects = []
                for i, dft in enumerate(d.get("defects") or [], 1):
                    if isinstance(dft, dict):
                        text = str(dft.get("text") or dft.get("name") or "").strip()
                    else:
                        text = str(dft).strip()
                    if not text:
                        fails.append(f"毒样凭证第 {i} 处缺名称")
                    else:
                        key_defects.append(text)
                if poison is not None:
                    receipt_defects = [get(r, poison["header"], "缺陷")
                                       for r in rows_of(poison)]
                    for kd in key_defects:
                        if not any(kd in rd or rd in kd for rd in receipt_defects):
                            fails.append(f"毒样回执未对应凭证缺陷：{kd}")
                poison_status = "缺" if any(
                    "毒样凭证" in f or "候选件" in f or "毒样回执" in f for f in fails
                ) else "齐"
    elif args.require_poison_key:
        fails.append("要求毒样凭证但没给 --poison-key")
        poison_status = "缺"

    split_status = "未拆分"
    split = find_split_sheet(step, task_root)
    if split is None:
        if args.require_split:
            fails.append("要求拆分但缺审查拆分单")
            split_status = "缺"
    else:
        st = parse_tables(read_text(split))
        sh = table_by_header(st, "路次", "检查项") or table_by_header(st, "路", "检查项")
        if sh is None:
            fails.append("拆分单缺路次与检查项表")
            split_status = "缺"
        else:
            srows = rows_of(sh)
            if not srows:
                fails.append("拆分单没有路")
            for r in srows:
                route = get(r, sh["header"], "路次") or get(r, sh["header"], "路")
                n = count_checks(get(r, sh["header"], "检查项"))
                if n < 3:
                    fails.append(f"拆分单 {route or '未署名'} 检查项不足三条（{n}）")
            if "未分配件" not in read_text(split):
                fails.append("拆分单缺覆盖核对行（未分配件）")
            split_status = "缺" if any(f.startswith("拆分单") for f in fails) else "齐"

    if args.json:
        print(json.dumps({"receipt": str(receipt), "fails": fails},
                         ensure_ascii=False, indent=1))
    else:
        print("表1：审查回执核对")
        print("")
        print("| 项目 | 内容 |")
        print("|---|---|")
        print(f"| 回执 | {receipt} |")
        print(f"| 段落 | {'齐' if not any(f.startswith('缺段落') for f in fails) else '缺'} |")
        print(f"| 发现 | {'可核' if not any('发现' in f for f in fails) else '有问题'} |")
        print(f"| 毒样 | {'全报出' if not any('毒样' in f for f in fails) else '有漏报'} |")
        print(f"| 毒样凭证 | {poison_status} |")
        print(f"| 拆分 | {split_status} |")
        print(f"| 读迹 | {'可核' if not any('read_id' in f or '读迹' in f for f in fails) else '有问题'} |")
        print("")
        if fails:
            print("失败项：")
            for f in fails:
                print(f"- {f}")
        else:
            print("全部通过。")

    if args.report:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
