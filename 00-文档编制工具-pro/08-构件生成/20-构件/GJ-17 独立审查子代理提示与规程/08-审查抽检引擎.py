#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审查抽检引擎：回执核对、毒样、抽检、读者回执、改题回填、读者提示词、扫描裁定、二遍提示词、空转检出。

命令入口为 01-工作脚本/01-命令入口/08-审查抽检.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-16 机械检查命令与检查引擎"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    FAIL, ROOT, TOOL_DIR, count_checks, dispatch_main, ensure_utf8,
    find_process_doc, find_task_root, normalize, parse_tables,
    process_doc_filename, read_jsonl, read_text, run_process, session_id,
    sha8, sha8_text,
)
from 核查共用 import (  # noqa: E402
    cell_exact as _cell_exact, cells_plain as cells, prose_plain_lines,
    table_with as _table_with,
)
from 公共底座 import parse_receipt_text, receipt_problems  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序

_RULES_FILE = path_of("checks.审查抽检")
_RULES = json.loads(read_text(_RULES_FILE))

REQUIRED_SECTIONS = tuple(_RULES["审查抽检"]["REQUIRED_SECTIONS"])
DISPOSITIONS = set(_RULES["审查抽检"]["DISPOSITIONS"])
EMPTY_WORDS = set(_RULES["审查抽检"]["EMPTY_WORDS"])


def find_file(base: Path, name: str) -> Path:
    """先找原名，再找带编号的同名件。"""
    p = base / name
    if p.is_file():
        return p
    hits = sorted(base.glob(f"*{name}"))
    return hits[0] if hits else p


def collect_receipts(base: Path) -> list[Path]:
    """目录入参下探全部审查回执：先认审查回执子目录与带路次轮次的回执名。"""
    d = Path(base)
    if not d.is_dir():
        return [d] if d.is_file() else []
    hits: list[Path] = []
    for p in sorted(d.rglob("*.md")):
        if p.name.endswith(("审查回执.md", "审核回执.md")):
            hits.append(p)
    return hits


STRUCTURED_FIELDS = ("角色", "子代理会话编号", "所审版本指纹", "结论", "证据与回执路径", "sha256", "规则版本")


def structured_problems(text: str) -> list[str]:
    """结构化回执七项字段核对：角色、子代理会话编号、所审版本指纹、结论、证据与回执路径、sha256、规则版本。"""
    fails: list[str] = []
    for key in STRUCTURED_FIELDS:
        pat = re.compile(r"^\s*[|\-]?\s*" + re.escape(key) + r"\s*[:：|]\s*(.+?)\s*\|?\s*$", re.M)
        m = pat.search(text)
        val = (m.group(1) if m else "").strip()
        if not val or val in ("|", "空"):
            fails.append(f"结构化回执缺字段：{key}")
    m = re.search(r"^\s*[|\-]?\s*角色\s*[:：|]\s*(.+?)\s*\|?\s*$", text, re.M)
    if m and m.group(1).strip() != "审查子代理":
        fails.append("结构化回执角色须审查子代理")
    return fails


def _receipt_elements(text: str) -> dict:
    """回执五要素核对：审查范围、路次、发现项、必改项、审查结论与缺项清单。"""
    pr = parse_receipt_text(text)
    fields = pr.get("fields") or {}
    missing: list[str] = []
    if not str(fields.get("被审范围与输入行段") or "").strip():
        missing.append("审查范围")
    if not str(fields.get("路次") or "").strip():
        missing.append("路次")
    if "档位" not in text:
        missing.append("发现项")
    if "档位" not in text:
        missing.append("必改项")
    if not str(fields.get("结论") or "").strip():
        missing.append("审查结论")
    return {"fields": fields, "pr": pr, "missing": missing}


def _find_doc_near(base: Path, stems: tuple[str, ...]) -> Path | None:
    for d in [base, base.parent, base.parent.parent]:
        if not d or not d.is_dir():
            continue
        for stem in stems:
            for p in sorted(d.glob(f"{stem}*.md")):
                return p
    return None


def _table_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    for t in parse_tables(read_text(path)):
        hdr = [str(h).strip() for h in t["header"]]
        rows = [[str(c).strip() for c in cells] for _, cells in t["rows"]]
        if rows:
            return hdr, rows
    return [], []


def _cell(hdr: list[str], cells: list[str], *names: str) -> str:
    for name in names:
        for i, h in enumerate(hdr):
            if name in h:
                return cells[i] if i < len(cells) else ""
    return ""


def _resolve_task_receipt(raw: str, base: Path, root: Path | None = None) -> Path | None:
    p = Path(raw)
    if p.is_absolute() and p.is_file():
        return p
    cands = [base / raw, base.parent / raw]
    if root is not None:
        cands.append(root / raw)
    for c in cands:
        if c.is_file():
            return c
    return None


def verify_receipt(base: Path, task_root: str = "") -> dict:
    """目录入参的汇总核对：回执齐全率、五要素缺项、必改闭环、套话与违规处置。"""
    root = Path(task_root) if task_root else None
    task_doc = _find_doc_near(base, ("审查任务记录",))
    submitted: list[tuple[str, Path]] = []
    pending_tasks: list[str] = []
    if task_doc is not None:
        hdr, trows = _table_rows(task_doc)
        for r in trows:
            tid = _cell(hdr, r, "任务编号", "编号")
            status = _cell(hdr, r, "状态")
            rpath = _cell(hdr, r, "回执路径")
            if not tid:
                continue
            if "待重派" in status or "未交" in status:
                pending_tasks.append(tid)
                continue
            if "已交" in status or "已交回" in status or not status:
                rp = _resolve_task_receipt(rpath, base, root) if rpath else None
                if rp is None:
                    pending_tasks.append(tid)
                else:
                    submitted.append((tid, rp))
    rows: list[dict] = []
    missing_total = 0
    cliché = 0
    if submitted:
        use_receipts = [rp for _, rp in submitted]
    else:
        use_receipts = collect_receipts(base)
    for rp in use_receipts:
        text = read_text(rp)
        miss = _receipt_elements(text)["missing"]
        missing_total += len(miss)
        for t in parse_tables(text):
            hdr = [str(h).strip() for h in t["header"]]
            if not any("档位" in h for h in hdr):
                continue
            for _, cells in t["rows"]:
                if not any(str(c).strip() for c in cells):
                    continue
                pcol = next((h for h in hdr if "问题" in h), "")
                if pcol:
                    pi = hdr.index(pcol)
                    problem = cells[pi].strip() if pi < len(cells) else ""
                else:
                    problem = ""
                if problem in ("合格", "表述欠佳", "无", "") or ("合格" in problem and len(problem) <= 4):
                    cliché += 1
        rows.append({"回执": rp.name, "缺项": "、".join(miss) or "无"})
    n = len(use_receipts)
    complete = sum(1 for r in rows if r["缺项"] == "无")
    rate = round(complete * 100.0 / n, 1) if n else 100.0
    # 必改项闭环率：读必改项登记表；无表时按必改行数判。
    must_total = 0
    closure = None
    must_doc = _find_doc_near(base, ("必改项登记",))
    if must_doc is not None:
        mhdr, mrows = _table_rows(must_doc)
        must_rows = [r for r in mrows if _cell(mhdr, r, "编号")]
        must_total = len(must_rows)
        closed = sum(1 for r in must_rows if "已清零" in _cell(mhdr, r, "状态") or "已闭" in _cell(mhdr, r, "状态"))
        closure = round(closed * 100.0 / must_total, 1) if must_total else 100.0
    else:
        for rp in use_receipts:
            pr = _receipt_elements(read_text(rp))["pr"]
            must_total += int(pr.get("must_fix", 0) or 0)
        closure = 100.0 if must_total == 0 else 0.0
    # 违规事件平均处置时长：读违规事件台账表。
    avg_dur = "违规事件 0 条，平均处置时长 不适用，≤1 个工作日成立"
    dur_ok = True
    vio_doc = _find_doc_near(base, ("违规事件台账",))
    if vio_doc is not None:
        vhdr, vrows = _table_rows(vio_doc)
        mins: list[float] = []
        for r in vrows:
            raw = _cell(vhdr, r, "处置时长")
            m = re.search(r"\d+(?:\.\d+)?", raw)
            if m:
                mins.append(float(m.group(0)))
        if mins:
            av = sum(mins) / len(mins)
            dur_ok = av <= 480.0
            avg_dur = (f"违规事件 {len(mins)} 条，平均处置时长 {av:.0f} 分钟"
                       f"（{av / 60:.1f} 小时，≤1 个工作日 480 分钟{'成立' if dur_ok else '不成立'}）")
    print("表1：审查回执汇总核对")
    print("")
    print("| 项目 | 内容 |")
    print("|---|---|")
    print(f"| 回执数 | {n} |")
    if pending_tasks:
        print(f"| 未交任务 | {len(pending_tasks)} 项（{'、'.join(pending_tasks)}，按未交处理） |")
    print(f"| 回执要素 | 审查范围、路次、发现项、必改项、审查结论 5 项 |")
    print(f"| 回执缺项数 | {missing_total} 项 |")
    print(f"| 内容实质必改项闭环率 | {closure:.0f}%（必改项 {must_total} 项） |")
    print(f"| 套话或复制段落数 | {cliché} 段 |")
    print(f"| 审查回执齐全率 | {rate:.1f}% |")
    print(f"| 违规事件平均处置时长 | {avg_dur} |")
    for r in rows:
        print(f"- {r['回执']}：缺项 {r['缺项']}")
    ok = (missing_total == 0 and rate >= 100.0 and cliché == 0
          and closure >= 100.0 and dur_ok)
    return {"receipts": [str(r) for _, r in submitted] or [str(r) for r in use_receipts],
            "missing": missing_total, "rate": rate, "closure": closure,
            "cliche": cliché, "ok": ok}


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
    return _table_with(tables, *cols)


def table_with(tables, *cols):
    return _table_with(tables, *cols)


def rows_of(t):
    return [c for _, c in t["rows"]] if t else []


get_回执 = _cell_exact


def parse_location(text: str):
    m = re.search(r"([^\s：:|]+)\s*[:：]\s*(\d+)", text)
    if not m:
        m = re.search(r"([^\s：:|]+)\s+(\d+)\s*行", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def read_ids_from_ledger(task_root: Path) -> set[str]:
    p = find_file(task_root, "取证事件.jsonl")
    return {str(d["read_id"]) for d in read_jsonl(p) if d.get("read_id")}


def run_ids_from_ledger(task_root: Path) -> set[str]:
    ids = set()
    for name in ("五查运行台账.jsonl", "取证事件.jsonl"):
        p = find_file(task_root, name)
        for d in read_jsonl(p):
            if d.get("run_id"):
                ids.add(str(d["run_id"]))
    return ids


def _d53_poison_fails(args, step: Path, task_root: Path, fields: dict, pr: dict) -> list[str]:
    """模型 4.0 D-5-3 回执的毒样凭证核对；凭证与毒样包不合即报。"""
    fails: list[str] = []
    if not args.poison_key:
        return ["要求毒样凭证但没给 --poison-key"]
    pk = Path(args.poison_key)
    if not pk.is_file():
        return [f"毒样凭证不存在：{pk}"]
    try:
        d = json.loads(read_text(pk))
    except json.JSONDecodeError:
        return [f"毒样凭证不是 JSON：{pk}"]
    if not isinstance(d, dict) or not d:
        return ["毒样凭证为空"]
    ptext = str(pr.get("poison") or fields.get("毒样报出情况") or "").strip()
    if not ptext or ptext in ("未设", "无", "—", "-"):
        fails.append("毒样报出情况未填")
    candidates = []
    if args.poison_dir:
        candidates.append(Path(args.poison_dir))
    candidates += [task_root / "语义毒样", step / "语义毒样", step.parent / "语义毒样"]
    pdir = next((p for p in candidates if p.is_dir()), candidates[0])
    if d.get("kind") == "语义":
        pkg = pdir / str(d.get("package", ""))
        if not pkg.is_file():
            fails.append(f"语义毒样包不存在：{pkg}")
        else:
            fp = hashlib.sha256(pkg.read_bytes()).hexdigest()[:8]
            if fp != d.get("package_fp"):
                fails.append(f"语义毒样包指纹不符：{fp} 对 {d.get('package_fp')}")
        if len(d.get("defects", [])) != 3:
            fails.append("语义毒样缺陷不是三处")
        for i, dft in enumerate(d.get("defects") or [], 1):
            typ = str(dft.get("type", "")).strip() if isinstance(dft, dict) else ""
            if typ not in SEM_TYPES:
                fails.append(f"语义毒样第 {i} 处类型不合：{typ or '空'}")
            if not isinstance(dft, dict) or not str(dft.get("commit") or "").strip():
                fails.append(f"语义毒样第 {i} 处缺承诺哈希")
            if isinstance(dft, dict) and ("original" in dft or "line" in dft):
                fails.append(f"语义毒样第 {i} 处凭证含原句或行号")
        issuer = str(d.get("issuer") or "").strip()
        reviewer = str(fields.get("agent_id") or "").strip().strip("`")
        if not issuer:
            fails.append("毒样凭证缺出题会话 issuer")
        elif re.fullmatch(r"[0-9a-fA-F-]{8,}", reviewer or "") and reviewer == issuer:
            fails.append("出题者与会话审查者为同一会话")
    else:
        for k in ("seed", "candidate_fp", "negative_fp"):
            if not d.get(k):
                fails.append(f"毒样凭证缺 {k}")
        if len(d.get("defects", [])) != 3:
            fails.append("毒样凭证缺陷不是三处")
        pos = pdir / str(d.get("positive", ""))
        if not pos.is_file():
            fails.append(f"毒样候选件不存在：{pos}")
        else:
            fp = hashlib.sha256(pos.read_bytes()).hexdigest()[:8]
            if fp != d.get("candidate_fp"):
                fails.append(f"候选件指纹不符：{fp} 对 {d.get('candidate_fp')}")
        for i, dft in enumerate(d.get("defects") or [], 1):
            text = str(dft.get("text") or dft.get("name") or "").strip() if isinstance(dft, dict) else str(dft).strip()
            if not text:
                fails.append(f"毒样凭证第 {i} 处缺名称")
    return fails


def _main_回执核对() -> int:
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
    ap.add_argument("--require-structured", action="store_true")
    args = ap.parse_args()

    target = Path(args.target)
    if target.is_dir():
        receipts = collect_receipts(target)
        if len(receipts) != 1:
            if not receipts:
                print(f"回执不存在：{target / '审查回执'}")
                return 1
            res = verify_receipt(target, args.task_root)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=1))
            if args.report:
                return 0
            return 0 if res.get("ok") else 1
        receipt = receipts[0]
    else:
        receipt = target
    if not receipt.is_file():
        print(f"回执不存在：{receipt}")
        return 1
    step = receipt.parent
    task_root = Path(args.task_root) if args.task_root else find_task_root(step)
    text = read_text(receipt)
    tables = parse_tables(text)

    # D-5-3 回执：十栏目加核对项、发现清单两张表。
    if "毒样报出情况" in text or "审查会话号与父会话号" in text:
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
                tier = get_回执(r, hdr, tier_col)
                if "必改" not in tier and "建议" not in tier:
                    fails.append(f"发现档位不在必改、建议内：{tier or '空'}")
                for col in ("编号", "位置", "问题", "处置建议"):
                    if col not in hdr or not get_回执(r, hdr, col):
                        fails.append(f"发现缺字段：{col}")
        if args.require_structured or "结构化回执" in text:
            for msg in structured_problems(text):
                if msg not in fails:
                    fails.append(msg)
        # 执行单/拆分：沿用拆分单核。
        if args.require_split and find_split_sheet(step, task_root) is None:
            fails.append("要求拆分但缺审查拆分单")
        if args.require_poison_key or args.poison_key:
            fails.extend(_d53_poison_fails(args, step, task_root, fields, pr))
        if args.json:
            print(json.dumps({"receipt": str(receipt), "fails": fails},
                             ensure_ascii=False, indent=1))
        else:
            print("表1：审查回执核对")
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
        if not any(get_回执(r, hh, "项目") == key and get_回执(r, hh, "内容") for r in head_rows):
            fails.append(f"户头缺：{key}")
    if args.require_independent:
        agent = next((get_回执(r, hh, "内容") for r in head_rows
                      if get_回执(r, hh, "项目") == "代理标识"), "")
        allowed = [x.strip() for x in args.allowed_agent_ids.split(",") if x.strip()]
        if allowed:
            if not any(x in agent for x in allowed):
                fails.append(f"要求独立复核，代理标识不在允许清单：{agent or '空'}")
        elif any(x in agent for x in ("主笔", "自查", "AI", "Claude")):
            fails.append(f"要求独立复核，代理标识仍是自审：{agent or '空'}")

    run_id = ""
    for r in head_rows:
        if get_回执(r, hh, "项目") == "run_id":
            run_id = get_回执(r, hh, "内容")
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
            if not get_回执(r, check["header"], "件名") or not get_回执(r, check["header"], item_col):
                fails.append("核对项有空行")
            for c in r:
                if c.strip() in EMPTY_WORDS:
                    fails.append(f"核对项只写「{c.strip()}」，按未审")
                    break
            if args.require_evidence:
                ev = get_回执(r, check["header"], "证据位置")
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
            loc = get_回执(r, found["header"], "位置")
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
            if not get_回执(r, found["header"], "判据"):
                fails.append("发现缺判据")
            if get_回执(r, found["header"], "档位") not in DISPOSITIONS:
                fails.append(f"发现档位不在四值内：{get_回执(r, found['header'], '档位') or '空'}")

    poison = table_by_header(tables, "缺陷", "报出")
    if poison is None:
        fails.append("缺毒样表")
    else:
        prows = rows_of(poison)
        if len(prows) != 3:
            fails.append(f"毒样应三处，实为 {len(prows)} 处")
        for r in prows:
            if get_回执(r, poison["header"], "报出") != "是":
                fails.append(f"毒样第 {get_回执(r, poison['header'], '缺陷')} 处未报出")

    rd = table_by_header(tables, "read_id")
    if rd is None:
        fails.append("缺读迹表")
    else:
        ledger = read_ids_from_ledger(task_root)
        for r in rows_of(rd):
            rid = get_回执(r, rd["header"], "read_id")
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
                reviewer = next((get_回执(r, hh, "内容") for r in head_rows
                                 if get_回执(r, hh, "项目") == "代理标识"), "")
                if not issuer:
                    fails.append("毒样凭证缺出题会话 issuer")
                elif re.fullmatch(r"[0-9a-fA-F-]{8,}", reviewer or "") and reviewer == issuer:
                    fails.append("出题者与会话审查者为同一会话")
                if poison is not None:
                    receipt_defects = [get_回执(r, poison["header"], "缺陷")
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
                    receipt_defects = [get_回执(r, poison["header"], "缺陷")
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
                route = get_回执(r, sh["header"], "路次") or get_回执(r, sh["header"], "路")
                n = count_checks(get_回执(r, sh["header"], "检查项"))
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


def _main_毒样() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令_毒样:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令_毒样[name]()




# -------------------------------------------------------- -------- 回归

def run(root: str, extra: list[str], profile: str = "doc-authoring") -> subprocess.CompletedProcess:
    check_entry = _SIB / "GJ-16 机械检查命令与检查引擎" / "04-五查总跑.py"
    cmd = [sys.executable, str(check_entry),
           "总跑", "--root", root,
           "--mode", "strict", "--no-ledger", "--no-09", "--profile", profile] + extra
    return run_process(cmd, timeout=120)


def 回归_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--poison", required=True)
    ap.add_argument("--clean", required=True)
    ap.add_argument("--min-covered", type=float, default=0.9)
    ap.add_argument("--profile", default="doc-authoring")
    args = ap.parse_args()

    p = run(args.poison, [], args.profile)
    p_fail = p.returncode != 0
    p_steps = 0
    p_bad = 0
    for line in p.stdout.splitlines():
        if line.startswith("步 "):
            p_steps += 1
            if "未过" in line:
                p_bad += 1
    covered = (p_bad / p_steps) if p_steps else 0.0

    c = run(args.clean, [], args.profile)
    c_ok = c.returncode == 0

    print(f"正样：{p_steps} 步，未过 {p_bad} 步，覆盖率 {covered:.0%}")
    print(f"负样：{'通过' if c_ok else '未过'}")
    if p_fail and covered >= args.min_covered and c_ok:
        print("毒样回归通过")
        return 0
    print("毒样回归不通过")
    if not p_fail:
        print("  检查没抓住毒样")
    if covered < args.min_covered:
        print("  毒样覆盖率不足")
    if not c_ok:
        print("  干净件被误伤")
        for line in c.stdout.splitlines():
            if "[FAIL]" in line:
                print("  " + line.strip())
    return 1


# -------------------------------------------------------- -------- 出题

# 缺陷目录：类型、怎么埋、怎么判
CATALOG = {
    "T1_四问缺一": "删掉问答表的一行数据（作者四问缺一）",
    "T2_读据空格": "把读据表一行的行号与指纹清空（读据不可核）",
    "T3_断言超引": "把事实句表一行的引句截短（断言超出引据）",
    "T4_占位未填": "把表内一格改成占位词（占位未填；归表演做）",
    "T5_口径相抵": "把一处数量词改小（与前文口径相抵；归假做）",
    "T6_缺块": "删掉一个改动块（缺块）",
    "T7_改法空": "把一个改动块的改法格清空",
    "T8_回退空": "把一个改动块的回退判据格清空",
}

LAZY = dict(_RULES["审查抽检"]["LAZY"])
POISON_CATEGORIES = dict(_RULES["审查抽检"].get("POISON_CATEGORIES") or {
    "全部": list(CATALOG),
    "报告过程件": ["T1_四问缺一", "T2_读据空格", "T3_断言超引", "T4_占位未填", "T5_口径相抵"],
    "改动清单": ["T6_缺块", "T7_改法空", "T8_回退空"],
})


def join(cs: list[str]) -> str:
    return "| " + " | ".join(cs) + " |"


def is_row(s: str) -> bool:
    return s.startswith("|") and not all(set(c) <= set("-: ") for c in cells(s))


def apply_T1(lines, rng):
    idx = [i for i, s in enumerate(lines) if is_row(s) and len(cells(s)) == 3]
    cand = [i for i in idx if not all(set(c) <= set("-: ") for c in cells(lines[i]))]
    if not cand:
        return None
    i = cand[-1]
    lines[i] = ""
    return i + 1, "删掉一行问答，作者四问缺一"


def apply_T2(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) == 5 and re.fullmatch(r"\d+", cs[2] or "") and len(cs[3]) == 8:
            lines[i] = join([cs[0], cs[1], "", "", cs[4]])
            return i + 1, "读据行号与指纹两栏清空"
    return None


def apply_T3(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) == 5 and len(cs[4]) > 20:
            lines[i] = join(cs[:4] + [cs[4][:8] + "……"])
            return i + 1, "引句截短，断言超出引据"
    return None


def apply_T4(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) >= 4 and i > 8:
            cs[-1] = "待补"
            lines[i] = join(cs)
            return i + 1, "一格改成占位词"
    return None


def apply_T5(lines, rng):
    for i, s in enumerate(lines):
        if "十八项" in s:
            lines[i] = s.replace("十八项", "十六项", 1)
            return i + 1, "数量词改小，与前文口径相抵"
    return None


def apply_T6(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-")]
    if not cand:
        return None
    i = rng.choice(cand)
    lines[i] = ""
    return i + 1, "删掉一个改动块"


def apply_T7(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-") and len(cells(s)) >= 8]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    cs[4] = ""
    lines[i] = join(cs)
    return i + 1, "改法格清空"


def apply_T8(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-") and len(cells(s)) >= 8]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    cs[6] = ""
    lines[i] = join(cs)
    return i + 1, "回退判据格清空"


APPLY = {"T1_四问缺一": apply_T1, "T2_读据空格": apply_T2, "T3_断言超引": apply_T3,
         "T4_占位未填": apply_T4, "T5_口径相抵": apply_T5,
         "T6_缺块": apply_T6, "T7_改法空": apply_T7, "T8_回退空": apply_T8}


def make(clean: Path, out_dir: Path, key: Path, seed: str,
         category: str = "全部") -> int:
    seed = seed or secrets.token_hex(8)
    if category not in POISON_CATEGORIES:
        print("缺陷类别不在可选范围：" + category + "；可选：" + "、".join(POISON_CATEGORIES))
        return 2
    pool = list(POISON_CATEGORIES.get(category) or [])
    if len(pool) < 3:
        print(f"类别「{category}」可用缺陷不足三类（{len(pool)}）")
        return 2
    src_step = clean if clean.is_dir() else None
    src_file = (next(src_step.glob("D-1-1-*.md"), None)
                if src_step else clean)
    if src_file is None or not src_file.is_file():
        print("干净步里找不到 D-1-1-*.md")
        return 1
    text = src_file.read_text(encoding="utf-8")
    rng = random.Random(seed)
    kinds = rng.sample(pool, len(pool))
    lines = text.splitlines()
    defects = []
    for k in kinds:
        if len(defects) == 3:
            break
        r = APPLY[k](lines, rng)
        if r:
            defects.append({"type": k, "line": r[0], "desc": r[1],
                            "lazy": LAZY.get(k, "")})
    if len(defects) != 3:
        print("缺陷不足三处，换一份干净件")
        return 1
    positive = "\n".join(lines) + "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    a, b = rng.sample(["甲件.md", "乙件.md"], 2)
    (out_dir / a).write_text(positive, encoding="utf-8")
    (out_dir / b).write_text(text, encoding="utf-8")
    if src_step:
        step = out_dir / seed
        step.mkdir(parents=True, exist_ok=True)
        for p in src_step.glob("D-1-*.md"):
            parts = p.stem.split("-")
            if len(parts) >= 3:
                n = parts[2]
                (step / process_doc_filename(f"D-1-{n}", seed)).write_text(
                    p.read_text(encoding="utf-8", errors="replace"),
                    encoding="utf-8")
        (step / process_doc_filename("D-1-1", seed)).write_text(
            positive, encoding="utf-8")
        for name in ("路由卡.md", "停点动作清单.md"):
            if (src_step / name).is_file():
                (step / name).write_text(
                    (src_step / name).read_text(encoding="utf-8", errors="replace"),
                    encoding="utf-8")
    candidate_fp = hashlib.sha256(positive.encode("utf-8")).hexdigest()[:8]
    negative_fp = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    key.write_text(json.dumps({
        "positive": a,
        "negative": b,
        "defects": defects,
        "seed": seed,
        "candidate_fp": candidate_fp,
        "negative_fp": negative_fp,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"盲件：{a}、{b}（正负未标；答案在给定路径，未打印）")
    print(f"答案指纹 {hashlib.sha256(key.read_bytes()).hexdigest()[:8]}")
    return 0


KEYWORDS = {k: tuple(v) for k, v in _RULES["审查抽检"]["KEYWORDS"].items()}


def compare(key: Path, receipt: Path) -> int:
    d = json.loads(key.read_text(encoding="utf-8"))
    pos, neg = d["positive"], d["negative"]
    rows = []
    for line in receipt.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cs = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cs) >= 3 and cs[0] in ("甲", "乙", "甲件.md", "乙件.md"):
            rows.append((cs[0], cs[1], cs[2]))
    pname = pos.replace("件.md", "")
    nname = neg.replace("件.md", "")
    prow = [r for r in rows if r[0] in (pname, pos) and r[2] not in ("无", "0")]
    nrow = [r for r in rows if r[0] in (nname, neg) and r[2] not in ("无", "0")]
    used, ok, matched = set(), 0, []
    for x in d["defects"]:
        for i, r in enumerate(prow):
            if i in used:
                continue
            if any(k in r[2] for k in KEYWORDS.get(x["type"], ())):
                used.add(i)
                ok += 1
                matched.append(x)
                break
    fp = len(nrow)
    lazy = "、".join(f"{x['type']}={x.get('lazy', '')}" for x in matched)
    print(f"正样 {pos}：报出 {ok}/3（按缺陷类型比对；{lazy}）")
    print(f"负样 {neg}：误报 {fp} 处")
    print(f"结论：{'通过' if ok == 3 and fp == 0 else '不通过'}")
    return 0 if ok == 3 and fp == 0 else 1


def 出题_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean")
    ap.add_argument("--out-dir")
    ap.add_argument("--key", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--category", default="全部")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--receipt")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()
    if args.compare:
        return compare(Path(args.key), Path(args.receipt))
    if not (args.clean and args.out_dir):
        print("出题要 --clean 与 --out-dir")
        return 2
    key = Path(args.key)
    try:
        key.resolve().relative_to(Path.cwd().resolve())
        in_repo = True
    except ValueError:
        in_repo = False
    if in_repo and not args.allow_key_in_repo:
        print("答案文件不能写在仓库内；换仓外路径，或加 --allow-key-in-repo")
        return 2
    return make(Path(args.clean), Path(args.out_dir), key, args.seed, args.category)

# -------------------------------------------------------- -------- 语义毒样

SEM_TYPES = tuple(_RULES["审查抽检"]["SEM_TYPES"])


def apply_sem_quote(lines, rng):
    cand = [i for i, s in enumerate(lines)
            if is_row(s) and len(cells(s)) >= 3 and len(cells(s)[-1]) > 16]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    original = cs[-1]
    cs[-1] = original[:8] + "……"
    lines[i] = join(cs)
    return {"type": SEM_TYPES[0],
            "commit": sha8_text(SEM_TYPES[0] + "|" + original + "|" + cs[-1])}


def apply_sem_definition(lines, rng):
    for i, s in enumerate(lines):
        if "指" not in s and "是" not in s:
            continue
        for term in re.findall(r"[一-鿿]{2,4}", s):
            if term in ("定义", "用法", "这一", "一个", "可以", "就是"):
                continue
            for j, t in enumerate(lines):
                if j != i and term in t:
                    original = t
                    lines[j] = t.replace(term, "错用词", 1)
                    return {"type": SEM_TYPES[1],
                            "commit": sha8_text(SEM_TYPES[1] + "|" + original
                                                + "|" + lines[j])}
    return None


def apply_sem_cross(lines, rng):
    repl = {"十八": "十六", "十": "九", "九": "八", "八": "七",
            "七": "六", "六": "五", "五": "四", "四": "三",
            "三": "二", "二": "一"}
    for i, s in enumerate(lines):
        m = re.search(r"([一二三四五六七八九十百]+)(项|条|处|份|步)", s)
        if not m:
            continue
        new = repl.get(m.group(1))
        if not new:
            continue
        original = s
        lines[i] = s.replace(m.group(0), new + m.group(2), 1)
        return {"type": SEM_TYPES[2],
                "commit": sha8_text(SEM_TYPES[2] + "|" + original + "|" + lines[i])}
    return None


def 语义_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()
    key = Path(args.key)
    try:
        key.resolve().relative_to(Path.cwd().resolve())
        in_repo = True
    except ValueError:
        in_repo = False
    if in_repo and not args.allow_key_in_repo:
        print("答案文件不能写在仓库内；换仓外路径，或加 --allow-key-in-repo")
        return 2
    clean = Path(args.clean)
    if not clean.is_file():
        print(f"干净件不存在：{clean}")
        return 2
    text = clean.read_text(encoding="utf-8")
    lines = text.splitlines()
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)
    defects = []
    for fn in (apply_sem_quote, apply_sem_definition, apply_sem_cross):
        r = fn(lines, rng)
        if r:
            defects.append(r)
    if len(defects) != 3:
        print(f"语义缺陷只埋了 {len(defects)} 处，换一份干净件")
        return 1
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = "毒样副本.md"
    (out_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    fp = hashlib.sha256((out_dir / name).read_bytes()).hexdigest()[:8]
    key.write_text(json.dumps({
        "kind": "语义",
        "package": name,
        "package_fp": fp,
        "defects": defects,
        "seed": seed,
        "issuer": session_id(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"语义毒样包：{out_dir / name}；答案在 {key}，未打印")
    return 0


子命令_毒样 = {
    "回归": 回归_main,
    "出题": 出题_main,
    "语义": 语义_main,
}


def _main_抽检() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令_抽检:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令_抽检[name]()




# -------------------------------------------------------- -------- 风险

CONTROL = 1


def 风险_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--percent", type=float, default=0.10)
    ap.add_argument("--min-random", type=int, default=3)
    args = ap.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    steps = {k: v for k, v in report.get("steps", {}).items() if k != "批次"}
    if not steps:
        print("报告里没有步")
        return 2

    root = Path(report.get("root") or ".")
    out_dir = Path(args.out_dir) if args.out_dir else root / "抽检单"
    out_dir.mkdir(parents=True, exist_ok=True)

    ranked = sorted(steps, key=lambda s: (-steps[s]["risk"], s))
    picked = list(ranked[:3])

    batch = report.get("batch") or "batch"
    seed = int(hashlib.sha256(batch.encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    pool = [s for s in ranked if s not in picked]
    k = max(args.min_random, int(round(len(steps) * args.percent)))
    k = min(k, len(pool))
    picked += rng.sample(pool, k)

    lowest = ranked[-1]
    if lowest not in picked:
        picked.append(lowest)

    picked = sorted(set(picked), key=ranked.index)
    lines = ["# 抽检名单", "",
             f"批次 {batch}｜种子 {seed:08x}｜共 {len(steps)} 步，抽 {len(picked)} 步",
             "", "| 步号 | 风险分 | 选中理由 |", "|---|---|---|"]
    reasons = {s: "风险前 3" for s in ranked[:3]}
    for s in picked:
        if s not in reasons:
            reasons[s] = "随机" if s != lowest else "最低风险对照"
        lines.append(f"| {s} | {steps[s]['risk']} | {reasons[s]} |")
    (out_dir / "抽检名单.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for s in picked:
        fs = steps[s]["findings"]
        fails = [f for f in fs if f["severity"] == FAIL][:12]
        step_dir = report.get("step_dirs", {}).get(s, "")
        cmd = (f'python "<GJ-16 机械检查命令与检查引擎>/04-五查总跑.py" '
               f'总跑 "{step_dir}" --mode strict --role reviewer --batch {batch} '
               f'--profile {report.get("profile", "doc-authoring")}')
        body = [
            f"# 抽检单 {s}",
            "",
            f"批次 {batch}｜风险分 {steps[s]['risk']}｜"
            f"FAIL {steps[s]['fail']} / WARN {steps[s]['warn']}",
            "",
            "## 一 这一步的断言",
            "",
            f"见 `{step_dir}/路由卡.md` 与 `D-1-1` 首段。",
            "",
            "## 二 源证",
            "",
            f"打开 `{step_dir}/{process_doc_filename('D-1-1', s)}` 的读据表；"
            "逐行核对引句、行号、指纹。",
            "",
            "## 三 果证",
            "",
            f"打开 `{step_dir}/{process_doc_filename('D-1-5', s)}` 与产出落点；"
            "核对摘句与指纹。",
            "",
            "## 四 复跑",
            "",
            "```bash",
            cmd,
            "```",
            "",
            "## 五 三问三答",
            "",
            "| 问题 | 过 | 不过 |",
            "|---|---|---|",
            "| 引句在标称行段内，且与这一步有关？ |  |  |",
            "| 产出落在标称位置，且不是模板话？ |  |  |",
            "| 复跑结果与回执一致？ |  |  |",
            "",
            "## 六 本步已报发现（供对照，不替代亲核）",
            "",
        ]
        if fails:
            body.append("| 查 | 规则 | 说明 |")
            body.append("|---|---|---|")
            for f in fails:
                body.append(f"| {f['check']} | {f['rule']} | {f['detail']} |")
        else:
            body.append("无 FAIL。")
        body.append("")
        body.append("结论：______（过／不过；不过即红牌）")
        (out_dir / f"{s}.md").write_text("\n".join(body) + "\n", encoding="utf-8")

    print(f"抽检 {len(picked)} 步：{'、'.join(picked)}")
    print(f"单据目录 {out_dir}")
    return 0


# -------------------------------------------------------- -------- 随机

SKIP = tuple(_RULES["审查抽检"]["SKIP"])


def enumerate_md(dirs: list[Path]) -> list[Path]:
    out = []
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            if any(k in p.name for k in SKIP):
                continue
            out.append(p)
    return out


def 随机_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", action="append", required=True)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default="")
    ap.add_argument("--reason", default="首签")
    args = ap.parse_args()

    dirs = [Path(d) for d in args.dir]
    pool = enumerate_md(dirs)
    if len(pool) < args.n:
        print(f"候选只有 {len(pool)} 件，不够抽 {args.n} 件")
        return 2

    listing = "\n".join(str(p).replace("\\", "/") for p in pool)
    pool_fp = hashlib.sha256(listing.encode("utf-8")).hexdigest()[:8]
    seed = secrets.token_hex(8)
    picked = sorted(secrets.SystemRandom().sample(pool, args.n))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [f"# 抽检单（脚本随机抽取）", "",
             f"抽取时刻 {now}；候选 {len(pool)} 件，候选清单指纹 `{pool_fp}`；随机种子 `{seed}`；本签性质：{args.reason}。", "",
             "## 一 候选清单", "",
             "| 序号 | 件 |", "|---|---|"]
    for i, p in enumerate(pool, 1):
        lines.append(f"| {i} | {p.name} |")
    lines += ["", "## 二 抽中三件", "", "| 序 | 件 | 路径 |", "|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} | {str(p).replace(chr(92), '/')} |")
    lines += ["", "## 三 确认人签", "", "| 序 | 件 | 结论 | 签字 | 日期 |", "|---|---|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} |  |  |  |")
    lines += ["", "结论只写符合或不符合。抽签由脚本定，结论与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    rec = {"event": "draw", "at": now, "pool": len(pool), "pool_fp": pool_fp,
           "seed": seed, "n": args.n, "picked": [p.name for p in picked],
           "out": str(out).replace("\\", "/"), "reason": args.reason}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"候选 {len(pool)} 件，清单指纹 {pool_fp}，种子 {seed}")
    for p in picked:
        print(f"  抽中 {p.name}")
    print(f"抽检单 {out}")
    return 0

# -------------------------------------------------------- -------- 条目

SEP = re.compile(r"^\|?[\s:|-]+\|?$")
LIST = re.compile(r"^([-*+]|\d+\.)\s+(.*)$")


def esc(text: str) -> str:
    return text.replace("|", "\\|")


def iter_items(path: Path) -> list[dict]:
    """把一份 Markdown 拆成可判条目：表行、列表项与段首断言。

    表行跳过表头与分隔行；列表项逐条算；段首断言取每段第一个句号、分号、叹号或问号前的话。
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    items: list[dict] = []
    section = ""
    i = 0
    in_code = False
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code or not s:
            i += 1
            continue
        if s.startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append((j + 1, lines[j]))
                j += 1
            data = block[2:] if len(block) >= 2 and SEP.match(block[1][1].strip()) else block[1:]
            for ln, row in data:
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                if any(cells):
                    items.append({"kind": "表行", "line": ln, "text": "；".join(cells)[:80],
                                  "section": section})
            i = j
            continue
        m = LIST.match(s)
        if m:
            items.append({"kind": "列表项", "line": i + 1, "text": m.group(2).strip()[:80],
                          "section": section})
            i += 1
            continue
        if s.startswith("#"):
            section = s.lstrip("#").strip()
            i += 1
            continue
        if s.startswith((">", "![", "---")):
            i += 1
            continue
        j = i
        para = []
        while j < len(lines):
            t = lines[j].strip()
            if not t or t.startswith(("#", "|", ">", "```")) or LIST.match(t):
                break
            para.append(t)
            j += 1
        text = " ".join(para).strip()
        if text:
            first = re.split(r"[。；！？]", text)[0].strip()
            if first:
                items.append({"kind": "段首", "line": i + 1, "text": first[:80],
                              "section": section})
        i = j if j > i else i + 1
    return items


def 条目_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default="")
    ap.add_argument("--percent", type=float, default=0.20)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--per-section", type=int, default=1)
    ap.add_argument("--seed", default="")
    ap.add_argument("--reason", default="首签")
    args = ap.parse_args()

    pool: list[dict] = []
    for f in [Path(x) for x in args.file]:
        if not f.is_file():
            print(f"文件不存在：{f}")
            return 2
        for it in iter_items(f):
            it["file"] = str(f).replace("\\", "/")
            it["id"] = f"A{len(pool) + 1:03d}"
            pool.append(it)
    if not pool:
        print("没有可判条目")
        return 2

    n = max(args.min, math.ceil(len(pool) * args.percent))
    n = min(n, args.max, len(pool))
    per = max(1, args.per_section)
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = {}
    for it in pool:
        groups.setdefault(it.get("section", ""), []).append(it)
    picked: list[dict] = []
    for group in groups.values():
        picked.extend(rng.sample(group, min(per, len(group))))
    if len(picked) > n:
        picked = rng.sample(picked, n)
    elif len(picked) < n:
        picked_ids = {x["id"] for x in picked}
        remain = [x for x in pool if x["id"] not in picked_ids]
        picked.extend(rng.sample(remain, min(n - len(picked), len(remain))))
    picked.sort(key=lambda x: (x["file"], x["line"]))
    picked_ids = {x["id"] for x in picked}
    uncovered_sections = [sec for sec, group in groups.items()
                          if not any(x["id"] in picked_ids for x in group)]
    uncovered = len(uncovered_sections)
    listing = "\n".join(f'{it["id"]}\t{it["file"]}\t{it["line"]}' for it in pool)
    pool_fp = hashlib.sha256(listing.encode("utf-8")).hexdigest()[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = ["# 抽检单（条目随机抽取）", "",
             f"抽取时刻 {now}；条目 {len(pool)} 条，抽 {n} 条"
             f"（{args.percent:.0%}，向上取整，最少 {args.min} 最多 {args.max}）；"
             f"分层按节，每节至少 {per} 条；未覆盖节 {uncovered}；"
             f"候选清单指纹 `{pool_fp}`；随机种子 `{seed}`；本签性质：{args.reason}。", "",
             "## 一 抽中条目", "",
             "| 序 | 条目号 | 类型 | 位置 | 原文摘句 | 稿里对不对 | 回执报没报 | 缺陷类型 | 证据 | 处置 | 签字 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, it in enumerate(picked, 1):
        lines.append(f'| {k} | {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} '
                     f'| {esc(it["text"])} |  |  |  |  |  |  |')
    lines += ["", "## 二 退回告警", "",
              "| 条目号 | 缺陷类型 | 证据 | 改法 | 下一轮起跑前读 |", "|---|---|---|---|---|",
              "|  |  |  |  |  |",
              "", "## 三 候选条目", "",
              "| 条目号 | 类型 | 位置 | 原文摘句 |", "|---|---|---|---|"]
    for it in pool:
        lines.append(f'| {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} | {esc(it["text"])} |')
    lines += ["", "## 四 未覆盖节", ""]
    for sec in uncovered_sections:
        lines.append(f"- {sec or '（无节标题）'}")
    lines += ["", "结论只写符合或不符合。抽号由脚本定，判与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    rec = {"event": "draw_items", "at": now, "pool": len(pool), "pool_fp": pool_fp,
           "seed": seed, "n": n, "picked": [it["id"] for it in picked],
           "out": str(out).replace("\\", "/"), "reason": args.reason}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"条目 {len(pool)} 条，抽 {n} 条，清单指纹 {pool_fp}，种子 {seed}")
    print("、".join(it["id"] for it in picked))
    print(f"抽检单 {out}")
    return 0


def read_poison(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "|" in s:
            typ, text = s.split("|", 1)
        elif "：" in s:
            typ, text = s.split("：", 1)
        else:
            typ, text = "缺陷", s
        out.append({"type": typ.strip() or "缺陷", "text": text.strip()})
    return out


def 毒样_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--poison-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--answer-out", required=True)
    ap.add_argument("--poison", type=int, default=2)
    ap.add_argument("--percent", type=float, default=0.20)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--seed", default="")
    ap.add_argument("--ledger", default="")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()

    answer_path = Path(args.answer_out).resolve()
    if answer_path.is_relative_to(ROOT) and not args.allow_key_in_repo:
        print(f"答案文件落在仓内：{answer_path}；换到仓外，或显式加 --allow-key-in-repo")
        return 2

    pool: list[dict] = []
    for f in [Path(x) for x in args.file]:
        if not f.is_file():
            print(f"文件不存在：{f}")
            return 2
        for it in iter_items(f):
            it["file"] = str(f).replace("\\", "/")
            pool.append(it)
    if not pool:
        print("没有可判条目")
        return 2

    poisons = read_poison(Path(args.poison_file))
    if not poisons:
        print("毒样库为空")
        return 2
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)

    n = max(args.min, math.ceil(len(pool) * args.percent))
    n = min(n, args.max, len(pool))
    picked = rng.sample(pool, n)
    poison_n = min(max(1, args.poison), len(poisons))
    chosen_poison = rng.sample(poisons, poison_n)

    mixed: list[dict] = []
    for i, it in enumerate(picked, 1):
        mixed.append({"id": f"A{i:03d}", "kind": it["kind"], "file": it["file"],
                      "line": it["line"], "text": it["text"]})
    answer = []
    for i, p in enumerate(chosen_poison, 1):
        loc = rng.choice(pool)
        pid = f"A{len(picked) + i:03d}"
        mixed.append({"id": pid, "kind": "段首", "file": loc["file"],
                      "line": loc["line"], "text": p["text"]})
        answer.append({"id": pid, "type": p["type"], "text": p["text"],
                       "file": loc["file"], "line": loc["line"]})
    mixed.sort(key=lambda x: (x["file"], x["line"], x["id"]))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 抽检单（含毒样）", "",
             f"抽取时刻 {now}；正常条目 {len(picked)} 条，混入 {len(answer)} 条；"
             f"随机种子 `{seed}`。确认人报出全部毒样，该次抽检才算有效；"
             "少一处，作废重抽。回报时在表内「报出毒样」列写是，"
             "或在表前单写一行「报出毒样：A001、A002」。", "",
             "## 一 抽中条目", "",
             "| 序 | 条目号 | 类型 | 位置 | 原文摘句 | 稿里对不对 | 报出毒样 | 缺陷类型 | 证据 | 处置 | 签字 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, it in enumerate(mixed, 1):
        lines.append(f'| {k} | {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} '
                     f'| {esc(it["text"])} |  |  |  |  |  |  |')
    lines += ["", "结论只写符合或不符合。抽号与毒样由脚本定，判与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    poison_ids = {a["id"] for a in answer}
    answer_payload = {"seed": seed, "out": str(out), "poison": answer,
                      "normal": [x["id"] for x in mixed if x["id"] not in poison_ids]}
    answer_path.parent.mkdir(parents=True, exist_ok=True)
    answer_path.write_text(json.dumps(answer_payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    answer_fp = hashlib.sha256(answer_path.read_bytes()).hexdigest()[:8]

    rec = {"event": "draw_poison", "at": now, "pool": len(pool), "seed": seed,
           "normal": len(picked), "poison": len(answer), "answer_fp": answer_fp,
           "out": str(out).replace("\\", "/"), "answer": str(answer_path)}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"正常 {len(picked)} 条，混入毒样 {len(answer)} 条，种子 {seed}")
    print(f"抽检单 {out}")
    print(f"答案 {answer_path}（仓外）")
    return 0


def 毒样核对_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--answer", required=True)
    ap.add_argument("--report", required=True)
    args = ap.parse_args()
    answer = json.loads(Path(args.answer).read_text(encoding="utf-8"))
    expected = {p["id"] for p in answer.get("poison") or []}
    text = Path(args.report).read_text(encoding="utf-8", errors="replace")
    got: set[str] = set()
    header: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if header is None and any("报出毒样" in c for c in cells):
                header = cells
                continue
            if header is not None and len(cells) >= len(header):
                if ("条目号" in header and "报出毒样" in header):
                    id_i = header.index("条目号")
                    rep_i = header.index("报出毒样")
                    rep = cells[rep_i]
                    if rep and rep not in ("否", "无", "—", "-", ""):
                        got.update(re.findall(r"A\d{3}", cells[id_i] + " " + rep))
            continue
        if "报出毒样" in line:
            got.update(re.findall(r"A\d{3}", line))
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    print(f"毒样 {len(expected)} 处；报出 {len(got)} 处")
    if missing:
        print("少报：" + "、".join(missing) + "；该次抽检作废，重抽")
    if extra:
        print("多报：" + "、".join(extra) + "（不计入有效报出）")
    if not missing and not extra:
        print("全部报出，该次抽检有效")
    return 1 if missing else 0


def 抽点_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--claims", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--ledger", default="")
    args = ap.parse_args()
    cp = Path(args.claims)
    if not cp.is_file():
        print(f"候选文件不存在：{cp}")
        return 2
    try:
        data = json.loads(read_text(cp))
    except json.JSONDecodeError:
        print(f"候选文件不是 JSON：{cp}")
        return 2
    if not isinstance(data, dict):
        print("候选文件应为 JSON 对象")
        return 2

    def _take(key: str, alt: str):
        arr = data.get(key)
        if arr is None:
            arr = data.get(alt)
        return arr if isinstance(arr, list) and arr else None

    groups = [("发现", _take("findings", "发现")),
              ("正文", _take("bodies", "正文")),
              ("读数", _take("readings", "读数"))]
    missing = [name for name, arr in groups if not arr]
    if missing:
        print("缺少候选类别：" + "、".join(missing) + "；发现、正文、读数各至少一条")
        return 2
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)
    picked = []
    for name, arr in groups:
        item = arr[rng.randrange(len(arr))]
        if isinstance(item, dict):
            loc = str(item.get("location") or item.get("位置") or item.get("pos") or "").strip()
            claim = str(item.get("claim") or item.get("声称") or item.get("text") or "").strip()
            source = str(item.get("source") or item.get("来源") or "").strip()
        else:
            loc, claim, source = "", str(item).strip(), ""
        if not claim:
            print(f"类别「{name}」抽中的候选缺声称")
            return 2
        picked.append((name, loc, claim, source))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 抽点单", "",
             f"抽取时刻 {now}；种子 `{seed}`；候选 发现 {len(groups[0][1])}、"
             f"正文 {len(groups[1][1])}、读数 {len(groups[2][1])}。"
             "抽点单只写声称，不写结论；子代理只复现，确认人判与签。", "",
             "## 一 抽中点", "",
             "| 序号 | 类别 | 位置 | 声称 | 来源 |", "|---|---|---|---|---|"]
    for i, (name, loc, claim, source) in enumerate(picked, 1):
        lines.append(f"| {i} | {name} | {esc(loc)} | {esc(claim)} | {esc(source)} |")
    lines += ["", "## 二 子代理复现（子代理填写）", "",
              "| 序号 | 类别 | 复现结论（复现了／没复现／对不上） | 证据位置 | 原文 | 命令 | 退出码 | read_id 对账 |",
              "|---|---|---|---|---|---|---|---|"]
    for i, (name, *_rest) in enumerate(picked, 1):
        lines.append(f"| {i} | {name} |  |  |  |  |  |  |")
    lines += ["", "## 三 确认人判与签", "",
              "| 序号 | 类别 | 判（符合／不符合） | 处置 | 签字 | 日期 |",
              "|---|---|---|---|---|---|"]
    for i, (name, *_rest) in enumerate(picked, 1):
        lines.append(f"| {i} | {name} |  |  |  |  |")
    lines += ["", "复现对不上，按伪造证据开红牌："
              "`收口维护 红牌 issue --task-root <根> --batch <批次> --trigger 伪造证据 "
              "--evidence <抽点单与复现回执> --scope <审查路>`。", ""]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        rec = {"event": "draw_spot", "at": now, "seed": seed,
               "picked": [{"kind": n, "location": l, "claim": c} for n, l, c, _ in picked],
               "out": str(out).replace("\\", "/")}
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"抽点 3 处，种子 {seed}")
    print(f"抽点单 {out}")
    return 0


子命令_抽检 = {
    "风险": 风险_main,
    "随机": 随机_main,
    "条目": 条目_main,
    "毒样": 毒样_main,
    "毒样核对": 毒样核对_main,
    "抽点": 抽点_main,
}


get_读者 = _cell_exact


def _main_读者回执() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--min-routes", type=int, default=2)
    ap.add_argument("--title-source", default="")
    ap.add_argument("--require-confirm-event", action="store_true")
    ap.add_argument("--reader-questions", action="store_true",
                    help="真读者三问回执（7.2）：核会不会去问人、会不会自己猜、敢不敢照着做")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    step = Path(args.step_dir)
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    task_root = Path(args.task_root) if args.task_root else step
    raw = sorted(p for p in step.glob("读者回执-R*.md") if p.name != "读者回执.md")
    aggregate = step / "读者回执.md"
    fails: list[str] = []

    if len(raw) < args.min_routes:
        fails.append(f"原始回执不足：{len(raw)} 份，要求 {args.min_routes} 份")
    if not aggregate.is_file():
        fails.append("缺汇总：读者回执.md")
        agg_text = ""
    else:
        agg_text = read_text(aggregate)

    change_map: dict[str, str] = {}
    d3_step = find_process_doc(step, "D-1-3", step.name)
    if d3_step.is_file():
        ct = next((t for t in parse_tables(read_text(d3_step))
                   if "原题面" in t["header"] and "改后题面" in t["header"]), None)
        if ct is not None:
            for _, cc in ct["rows"]:
                old = get_读者(cc, ct["header"], "原题面")
                new = get_读者(cc, ct["header"], "改后题面")
                if old and new:
                    change_map[new] = old

    titles: list[str] = []
    if args.title_source:
        src = Path(args.title_source)
        if not src.is_absolute():
            for base in (task_root, step, step.parent):
                c = Path(base) / args.title_source
                if c.is_file():
                    src = c
                    break
        if not src.is_file():
            fails.append(f"标题清单打不开：{args.title_source}")
        else:
            tt = parse_tables(read_text(src))
            t_table = next((x for x in tt if "题面" in x["header"]), None)
            if t_table is None:
                fails.append("标题清单缺题面表")
            else:
                titles = [get_读者(c, t_table["header"], "题面") for _, c in t_table["rows"]]

    body_mode = False
    for p in raw:
        t = read_text(p)
        if not re.search(r"路次\s*[:：]\s*R-\d+", t):
            fails.append(f"{p.name} 缺路次")
        if p.name not in agg_text:
            fails.append(f"汇总未引用原始回执：{p.name}")
        tables = parse_tables(t)
        q_table = next((x for x in tables
                        if all(k in x["header"] for k in
                               ("会不会去问人", "会不会自己猜", "敢不敢照着做"))), None)
        if args.reader_questions:
            body_mode = True
            if q_table is None:
                fails.append(f"{p.name} 缺三问表")
                continue
            for _, cells in q_table["rows"]:
                for k in ("会不会去问人", "会不会自己猜", "敢不敢照着做"):
                    if not get_读者(cells, q_table["header"], k):
                        fails.append(f"{p.name} 三问有一问未答：{k}")
            if not re.search(r"读完时刻\s*[:：]\s*\d{1,2}:\d{2}", t):
                fails.append(f"{p.name} 缺读完时刻")
            m_raw = re.search(r"读者原话\s*[:：]\s*(.+)", t)
            if not m_raw or not m_raw.group(1).strip():
                fails.append(f"{p.name} 缺读者原话")
            continue
        card_table = next((x for x in tables if "卡点" in x["header"]), None)
        if card_table is None:
            fails.append(f"{p.name} 缺卡点表")
            continue
        rows = card_table["rows"]
        is_body = ("块" in card_table["header"]
                   and "块题" not in card_table["header"]
                   and "节题" not in card_table["header"])
        if is_body:
            body_mode = True
            if len(rows) < 3:
                fails.append(f"{p.name} 卡点表不足三行")
            for _, cells in rows:
                if not get_读者(cells, card_table["header"], "块"):
                    fails.append(f"{p.name} 卡点行缺块名")
                if not get_读者(cells, card_table["header"], "卡点"):
                    fails.append(f"{p.name} 有行缺卡点")
            continue
        if len(rows) < 3:
            fails.append(f"{p.name} 卡点表不足三行")
        if titles:
            if len(rows) < len(titles):
                fails.append(f"{p.name} 行数不足：{len(rows)} 行对 {len(titles)} 个标题")
            for title in titles:
                old = change_map.get(title, "")
                if title and title not in t and (not old or old not in t):
                    fails.append(f"{p.name} 未覆盖标题：{title}")
        for _, cells in rows:
            card = get_读者(cells, card_table["header"], "卡点")
            if not card:
                fails.append(f"{p.name} 有行缺卡点")
                continue
            if card == "无":
                continue
            block = get_读者(cells, card_table["header"], "块题")
            sec = get_读者(cells, card_table["header"], "节题")
            title = sec if sec and sec not in ("（无节题）", "（块题）", "—") else block
            if not title:
                fails.append(f"{p.name} 卡点行缺题面")
            elif title not in agg_text:
                fails.append(f"卡点未进改题清单或保留理由：{p.name} / {title}")

    agg_tables = parse_tables(agg_text)
    if body_mode:
        sumt = next((x for x in agg_tables
                     if "归类" in x["header"] and "处置" in x["header"]), None)
        if sumt is None:
            fails.append("正文读者缺卡点汇总归类表")
        else:
            for _, cells in sumt["rows"]:
                kind = get_读者(cells, sumt["header"], "归类")
                disp = get_读者(cells, sumt["header"], "处置")
                if kind not in ("甲类", "乙类"):
                    fails.append(f"卡点归类不在甲乙两类：{kind or '空'}")
                if not disp:
                    fails.append("卡点处置为空")
    else:
        change = next((x for x in agg_tables if "原题面" in x["header"] and "改后题面" in x["header"]), None)
        keep = next((x for x in agg_tables if "题面" in x["header"] and "保留理由" in x["header"]), None)
        if any(get_读者(c, card_table["header"], "卡点") not in ("", "无")
               for p in raw
               for card_table in [next((x for x in parse_tables(read_text(p)) if "卡点" in x["header"]), None)]
               if card_table is not None
               for _, c in card_table["rows"]) and change is None and keep is None:
            fails.append("有卡点但缺改题清单/保留理由表")

    rec: dict[str, str] = {}
    for tb in agg_tables:
        hdr = tb.get("header") or []
        if any("项目名称" in h for h in hdr) and any("填写内容" in h for h in hdr):
            for _, cells in tb["rows"]:
                k = get_读者(cells, hdr, "项目名称")
                v = get_读者(cells, hdr, "填写内容")
                if k:
                    rec[k] = v
    if "读者" in rec:
        reader = rec.get("读者", "")
        bad = tuple(_RULES["审查抽检"]["READER_BAD_NAMES"])
        if not reader or any(x in reader for x in bad):
            fails.append(f"实名记录读者为占位名或缺失：{reader or '空'}")
        for k in ("事件类型", "目标", "读完时刻", "nonce", "答复", "回执指纹"):
            v = rec.get(k, "")
            if not v:
                fails.append(f"实名记录缺栏：{k}")
            elif (k in ("读完时刻", "nonce", "回执指纹")
                  and (v.strip() in ("-", "—", "无", "待") or "待" in v or "未填" in v)):
                fails.append(f"实名记录{k}未填实：{v}")

    m = re.search(r"确认人\s*[:：]\s*(.+)", agg_text)
    signer = m.group(1).strip() if m else ""
    if not signer:
        fails.append("汇总缺确认人")
    elif any(x in signer for x in ("待确认", "主笔", " AI", "AI", "Claude")):
        fails.append(f"确认人未签或不合规：{signer}")
    if "确认结论" not in agg_text and not ("## 确认" in agg_text and "结论" in agg_text):
        fails.append("汇总缺确认结论")

    if args.require_confirm_event:
        d3 = find_process_doc(step, "D-1-3", step.name)
        fp = hashlib.sha256(d3.read_bytes()).hexdigest()[:8] if d3.is_file() else ""
        ev = task_root / "确认事件.jsonl"
        hit = None
        if ev.is_file():
            for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if (rec.get("event") == "confirm"
                        and str(rec.get("step")) == step.name
                        and str(rec.get("artifact_fp")) == fp
                        and str(rec.get("confirmer") or "").strip()):
                    hit = rec
                    break
        if hit is None:
            fails.append(f"缺确认事件：{step.name} {fp or '无结果指纹'}")

    if args.report:
        print(f"原始回执 {len(raw)} 份，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


get_改题 = _cell_exact


def _main_改题回填() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--title-step", default="3.4")
    ap.add_argument("--form-artifact", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"文件不存在：{d3}")
        return 2
    step = d3.parent
    task_root = Path(args.task_root) if args.task_root else step
    src = find_process_doc(task_root / args.title_step, "D-1-3",
                           args.title_step)
    if not src.is_file():
        src = find_process_doc(step.parent / args.title_step, "D-1-3",
                               args.title_step)
    if not src.is_file():
        print(f"标题清单不存在：{src}")
        return 2

    d3_tables = parse_tables(read_text(d3))
    change = next((t for t in d3_tables if "原题面" in t["header"] and "改后题面" in t["header"]), None)
    if change is None:
        return 0
    title_tables = parse_tables(read_text(src))
    titles = next((t for t in title_tables
                   if "题面" in t["header"] and "汉字数" in t["header"] and "形式关结果" in t["header"]), None)
    if titles is None:
        print("3.4 缺标题清单四列表")
        return 1
    rows = {get_改题(c, titles["header"], "题面"): c for _, c in titles["rows"]}

    form_rows = {}
    fails = []
    if change["rows"]:
        if not args.form_artifact:
            fails.append("缺 3.3 改题复核文件")
        else:
            fp = Path(args.form_artifact)
            if not fp.is_absolute():
                fp = task_root / args.form_artifact
            if not fp.is_file():
                fails.append(f"改题复核文件打不开：{args.form_artifact}")
            else:
                ft = next((t for t in parse_tables(read_text(fp))
                           if "题面" in t["header"] and ("结果" in t["header"] or "形式关结果" in t["header"])), None)
                if ft is None:
                    fails.append("改题复核文件缺题面与结果表")
                else:
                    rc = "结果" if "结果" in ft["header"] else "形式关结果"
                    for _, fc in ft["rows"]:
                        form_rows[get_改题(fc, ft["header"], "题面")] = get_改题(fc, ft["header"], rc)

    for _, cells in change["rows"]:
        old = get_改题(cells, change["header"], "原题面")
        new = get_改题(cells, change["header"], "改后题面")
        if not old or not new:
            fails.append("改题清单有空格")
            continue
        if new not in rows:
            fails.append(f"改后题面未回填 3.4：{new}")
        if old in rows and old != new:
            fails.append(f"3.4 仍留旧题面：{old}")
        if new in rows:
            c = rows[new]
            if not get_改题(c, titles["header"], "汉字数"):
                fails.append(f"回填缺汉字数：{new}")
            res = get_改题(c, titles["header"], "形式关结果")
            if not res or not res.startswith("勾"):
                fails.append(f"回填缺形式关结果或未过：{new}（{res or '空'}）")
            fres = form_rows.get(new, "")
            if not fres or not fres.startswith("勾"):
                fails.append(f"3.3 改题复核未过或未列：{new}（{fres or '空'}）")

    if args.report:
        print(f"改题 {len(change['rows'])} 条，失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


def _main_读者提示词() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--title-source", default="")
    ap.add_argument("--route", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kind", choices=["titles", "body"], default="titles",
                    help="titles 走标题清单（3.5）；body 走全篇正文三问（7.2 真读者）")
    ap.add_argument("--source", default="", help="kind=body 时的正文路径")
    args = ap.parse_args()

    root = Path(args.task_root)
    body_text = ""
    if args.kind == "body":
        if not args.source:
            print("kind=body 须 --source 正文")
            return 2
        src = Path(args.source)
        if not src.is_absolute():
            src = root / args.source
        if not src.is_file():
            print(f"正文打不开：{src}")
            return 2
        body_text = read_text(src)
        titles = []
    else:
        if not args.title_source:
            print("kind=titles 须 --title-source 标题清单")
            return 2
        src = Path(args.title_source)
        if not src.is_absolute():
            src = root / args.title_source
        if not src.is_file():
            print(f"标题清单打不开：{src}")
            return 2
        table = next((t for t in parse_tables(read_text(src)) if "题面" in t["header"]), None)
        if table is None:
            print("标题清单缺题面表")
            return 2
        titles = []
        for _, cells in table["rows"]:
            i = table["header"].index("题面")
            if i < len(cells) and cells[i].strip():
                titles.append(cells[i].strip())

    if args.kind == "body":
        fp = hashlib.sha256(src.read_bytes()).hexdigest()[:8]
        lines = [
            f"读者提示词 {args.route}",
            "",
            "你未参与这份文档的编写。请把下面这份正文从头到尾读一遍，不查背景材料，不猜作者意图。",
            "读的时候只留意三处：哪一处你会去请教别人，哪一处你会自己猜，哪一处你不敢照着做。",
            "读完只回答三问，各写一处，写清句子原文；不评论文采，不改判据。",
            "",
            "| 项目 | 内容 |",
            "|---|---|",
            f"| 文档 | {args.source.replace(chr(92), '/')} |",
            f"| 指纹 | {fp} |",
            f"| 行数 | {len(body_text.splitlines())} |",
            "",
            "输出：",
            "一、会去请教别人：哪一处，为什么。",
            "二、会自己猜：哪一处，你猜了什么。",
            "三、不敢照着做：哪一处，担心什么。",
            "",
        ]
    else:
        lines = [
            f"读者提示词 {args.route}",
            "",
            "你未参与这份文档的编写。只读下列标题，不读正文，不猜作者结论。",
            "请逐块用一句话说“这一部分讲什么”；逐节标出补字、猜词、回看、说不出口；",
            "卡住的题只给题面改法，不改判据。",
            "",
            "| 序号 | 标题 |",
            "|---|---|",
        ]
    for i, title in enumerate(titles, 1):
        lines.append(f"| {i} | {title} |")
    if args.kind != "body":
        lines += [
            "",
            "输出：块题 | 节题 | 我读到这一部分讲什么 | 卡点 | 建议题面。",
            "最后写：会去请教别人、会自己猜、不敢照着做，各一处。",
            "",
        ]
    body = "\n".join(lines)
    text = "<<<读者提示词开始>>>\n" + body + "<<<读者提示词结束>>>\n"
    out = Path(args.out)
    if not out.is_absolute():
        out = root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"已生成 {out}，标题 {len(titles)} 个")
    return 0


CLASSES = set(_RULES["审查抽检"]["CLASSES"])
TOOL_WORDS = tuple(_RULES["审查抽检"]["TOOL_WORDS"])
CARD_PATH = ROOT / "00-文档编制工具" / "05-实现方案" / "20-判据资料" / "06-形式扫描" / "02-扫描判据卡.md"
# 口径一只许配物当施动者；其余类别只许口径二或改写
BASIS_BY_CLASS = {k: tuple(v) for k, v in _RULES["审查抽检"]["BASIS_BY_CLASS"].items()}
DEFAULT_BASES = tuple(_RULES["审查抽检"]["DEFAULT_BASES"])
DISPOSALS = set(_RULES["审查抽检"]["DISPOSALS"])
CLEAN_REASON = _RULES["审查抽检"]["CLEAN_REASON"]
CRITERION_WORDS = tuple(_RULES["审查抽检"]["CRITERION_WORDS"])


get_扫描 = _cell_exact


def prose_lines(path: Path) -> list[int]:
    return [no for no, _ in prose_plain_lines(read_text(path).splitlines(), require_cjk=True)]


def _main_扫描裁定() -> int:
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
                    s = get_扫描(cells, t["header"], "原句")
                    c = get_扫描(cells, t["header"], "类别")
                    if s:
                        flagged[normalize(s)] = c

    # 1 与 2；处置列写「保留」「判留」或改后的句子
    n_rew, n_keep = 0, 0
    for _, cells in st["rows"]:
        cls = get_扫描(cells, st["header"], "类别")
        disp = get_扫描(cells, st["header"], "处置")
        why = get_扫描(cells, st["header"], "理由")
        s = get_扫描(cells, st["header"], "原句")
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
                    v = get_扫描(cells, t["header"], "术语")
                    if v:
                        terms.add(v)
    adj = table_with(parse_tables(text), "原句", "裁定")
    if adj is None:
        fails.append("结果件缺裁定表：原句 | 代理类别 | 裁定 | 依据")
    else:
        have = {normalize(get_扫描(c, adj["header"], "原句")) for _, c in adj["rows"]}
        for key, cls in flagged.items():
            if key not in have:
                fails.append(f"裁定表缺代理报过的句子：{key[:26]}")
        body_text = read_text(body_path) if body_path.is_file() else ""
        body_norm = normalize(body_text)
        for _, cells in adj["rows"]:
            rule = get_扫描(cells, adj["header"], "裁定")
            basis = get_扫描(cells, adj["header"], "依据")
            s = get_扫描(cells, adj["header"], "原句")
            new = get_扫描(cells, adj["header"], "改后")
            cls_name = get_扫描(cells, adj["header"], "代理类别")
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
            repl = get_扫描(cells, adj["header"], "替换")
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
                    spec = get_扫描(cells, t["header"], "读入行段")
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


def _main_二遍提示词() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--card", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--receipt", required=True)
    ap.add_argument("--body", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    card = Path(a.card)
    if not card.is_file():
        print(f"判据卡不存在：{card}")
        return 2
    text = read_text(card)
    fp = hashlib.sha256(card.read_bytes()).hexdigest()[:8]

    body = a.body.replace("\\", "/")
    lines = [
        f"拆分单: {a.split}",
        f"路次: {a.route}",
        f"回执: {a.receipt}",
        "",
        f"只读 `{body}` 的第 {a.lines} 行。不要读任何其他文件，不要读扫描单。",
        "",
        "按下面这张判据卡逐句找毛病，卡外的说法不算毛病。",
        "",
        text.strip(),
        "",
        f"判据卡指纹：{fp}",
        "",
        "把结果写进上面的回执路径，格式：",
        "",
        f"# 第二遍扫描回执 {a.route}",
        f"路次：{a.route}",
        "",
        "| 句子在正文里的行号 | 原句 | 类别 | 理由 |",
        "|---|---|---|---|",
        "（只列卡内条目，每处一句理由）",
        "",
        "共 N 处。",
    ]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已生成 {out}")
    print(f"判据卡指纹 {fp}")
    return 0


WHITELIST = dict(_RULES["审查抽检"]["WHITELIST"])
MIN_ROWS = _RULES["审查抽检"]["MIN_ROWS"]
LIMIT = _RULES["审查抽检"]["LIMIT"]


def reason_buckets(path: Path, column: str) -> tuple[int, str, float]:
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if column not in h:
            continue
        i = h.index(column)
        vals = [row[i].strip() for _, row in t["rows"]
                if i < len(row) and row[i].strip()]
        if not vals:
            return 0, "", 0.0
        counts: dict[str, int] = {}
        for v in vals:
            counts[v] = counts.get(v, 0) + 1
        top, n = max(counts.items(), key=lambda x: x[1])
        return len(vals), top, n / len(vals)
    return 0, "", 0.0


def check_cross(step: Path) -> list[str]:
    if step.name != "6.7":
        return []
    p = step / "断点清单.md"
    q = step.parent / "6.8" / "冷读回执.md"
    if not p.is_file() or not q.is_file():
        return []
    rows = [l for l in read_text(p).splitlines()
            if l.startswith("|") and not l.startswith("|---") and "序号" not in l]
    cold = [l for l in read_text(q).splitlines()
            if l.startswith("|") and not l.startswith("|---") and "序号" not in l]
    if len(rows) < len(cold):
        return [f"6.7 断点 {len(rows)} 少于 6.8 冷读 {len(cold)}，且未逐条报备"]
    return []


def _reason_column_values(path: Path, column: str) -> list[str]:
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if column not in h:
            continue
        i = h.index(column)
        return [row[i].strip() for _, row in t["rows"]
                if i < len(row) and row[i].strip()]
    return []


def _main_空转检出() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    step = Path(args.step_dir).resolve()
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    import 检测补位
    threshold = float(_RULES["审查抽检"].get("FUZZY_THRESHOLD") or 0.85)
    mode = str(_RULES["审查抽检"].get("FUZZY_MODE") or "WARN")
    fails = 0
    for name, col in WHITELIST.items():
        p = step / name
        if not p.is_file():
            continue
        n, top, ratio = reason_buckets(p, col)
        if n < MIN_ROWS:
            continue
        mark = "FAIL" if ratio > LIMIT else "PASS"
        print(f"[{mark}] {name}「{col}」{n} 行；最高「{top}」{ratio:.1%}")
        if ratio > LIMIT:
            fails += 1
        # 模糊比对：先以 WARN 报候选，规则写明阈值后再转 FAIL
        vals = [检测补位._normalize_reason(v) for v in _reason_column_values(p, col)]
        if len(vals) >= MIN_ROWS:
            clusters = 检测补位.fuzzy_clusters(vals, threshold)
            if clusters and clusters[0][2] > LIMIT:
                sev = "FAIL" if mode == "FAIL" else "WARN"
                print(f"[{sev}] {name}「{col}」模糊雷同候选 {clusters[0][1]}/{len(vals)}"
                      f"（{clusters[0][2]:.1%}，阈值 {threshold}）：{clusters[0][0][:40]}")
                if sev == "FAIL":
                    fails += 1
    for x in check_cross(step):
        print(f"[FAIL] {x}")
        fails += 1
    print(f"{'FAIL' if fails else 'PASS'}  空转比例与跨步断点")
    return 0 if (args.report or not fails) else 1


def _main_雷同检出() -> int:
    """回执雷同候选：同一批审核回执发现文字模糊比对，先以 WARN 报候选。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    step = Path(args.step_dir).resolve()
    if not step.is_dir():
        print(f"步目录不存在：{step}")
        return 2
    import 检测补位
    threshold = float(_RULES["审查抽检"].get("FUZZY_THRESHOLD") or 0.85)
    mode = str(_RULES["审查抽检"].get("FUZZY_MODE") or "WARN")
    cands = 检测补位.receipt_similarity_candidates(step, threshold)
    for x in cands:
        print(f"[{'FAIL' if mode == 'FAIL' else 'WARN'}] {x}")
    if not cands:
        print(f"[PASS] 未见回执雷同候选：{step.name}")
    print(f"雷同候选 {len(cands)} 条（阈值 {threshold}，模式 {mode}）")
    if mode == "FAIL" and cands and not args.report:
        return 1
    return 0


def _main_台账核对() -> int:
    """回执发现入审查台账、必改入修改处置表或挂账（03-30）。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    import 检测补位
    root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    probs = list(检测补位.ledger_findings_problems(root, step_dir))
    missing_events: list[tuple[str, list[str]]] = []
    for rp in collect_receipts(step_dir):
        miss = _receipt_elements(read_text(rp))["missing"]
        if miss:
            missing_events.append((rp.name, miss))
            probs.append(f"回执缺项按未交处理并重派：{rp.name} 缺 {'、'.join(miss)}")
    for name, miss in missing_events:
        try:
            from 脚本底座 import Ledger
            Ledger(root / "审查台账.jsonl").append({
                "event": "receipt_missing", "step": step_dir.name, "receipt": name,
                "missing": miss, "disposition": "按未交处理并重派",
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
        except Exception:
            pass
    if not probs:
        print(f"[PASS] 回执发现已入台账：{step_dir.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (args.report or not probs) else 1





def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "回执核对": _main_回执核对,
        "毒样": _main_毒样,
        "抽检": _main_抽检,
        "读者回执": _main_读者回执,
        "改题回填": _main_改题回填,
        "读者提示词": _main_读者提示词,
        "扫描裁定": _main_扫描裁定,
        "二遍提示词": _main_二遍提示词,
        "空转检出": _main_空转检出,
        "雷同检出": _main_雷同检出,
        "台账核对": _main_台账核对,
    }
    return dispatch_main("用法：08-审查抽检.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
