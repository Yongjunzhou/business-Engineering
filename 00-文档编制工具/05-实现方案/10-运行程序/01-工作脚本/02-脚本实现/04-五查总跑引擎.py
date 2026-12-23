#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五查总跑引擎：总跑、齐查、真查、咬查、异查、落查与生成说明核对。

命令入口为 01-工作脚本/01-命令入口/04-五查总跑.py；
本模块由命令分发按 01-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    FAIL, ROOT, SEC_RE, SKIP_WORDS, TOOL_DIR, WARN, Ledger, bigrams, col,
    dispatch_main, ensure_utf8, finding, find_table, find_task_root, load_profile, mtime_dt,
    new_run_id, normalize, parse_ranges, parse_start_end, parse_tables,
    read_jsonl, read_text, resolve_file, resolve_location, role_path,
    role_tables, row_get, row_has, run_process, sha8, to_datetime,
)
import 模型30  # noqa: E402
import 规则集视图  # noqa: E402

_RULES_FILE = Path(__file__).resolve().parents[3] / "20-判据资料" / "01-判据参数" / "12-核查规则" / "04-五查总跑.json"
_RULES = json.loads(read_text(_RULES_FILE))







SKIP_DISCOVER = set(_RULES["五查总跑"]["SKIP_DISCOVER"])
_VIEW_RULES = _RULES["五查总跑"].get("规则集视图") or {}
CARD_VIEW_SECTION = str(_VIEW_RULES.get("CARD_SECTION") or "本步执行单提示词（原文）")
VIEW_RECEIPT_DIR = str(_VIEW_RULES.get("MAIN_RECEIPT_DIR") or "执行单回执")


def discover(root: Path, profile: dict) -> list[Path]:
    out = set()
    for p in root.rglob(profile["steps"]["discover"]):
        if any(part in SKIP_DISCOVER for part in p.parts):
            continue
        out.add(p.parent)
    return sorted(out)


def run_one(step_dir: Path, ctx: dict) -> tuple[list[dict], str]:
    out: list[dict] = []
    for fn in (齐查_run, 真查_run, 咬查_run, 异查_run, 落查_run):
        out.extend(fn(step_dir, ctx))
    return out, Path(step_dir).name


def discover_model20(root: Path) -> list[Path]:
    """模型 2.0 的步目录：含路由卡.md 或 引文定位.md 的数字步目录。"""
    out = set()
    for name in ("路由卡.md", "引文定位.md"):
        for p in root.rglob(name):
            if any(part in SKIP_DISCOVER for part in p.parts):
                continue
            if re.fullmatch(r"\d+(?:\.\d+)+", p.parent.name) or p.parent == root:
                out.add(p.parent)
    return sorted(out)


def discover_model30(root: Path) -> list[Path]:
    """模型 3.0 的步目录：含路由卡.md 或 引文定位.md 的一级步目录 1 至 7 与类型步骤 T-xx。"""
    out = set()
    for name in ("路由卡.md", "引文定位.md"):
        for p in root.rglob(name):
            if any(part in SKIP_DISCOVER for part in p.parts):
                continue
            if re.fullmatch(r"(?:[1-7]|T-\d{2})", p.parent.name):
                out.add(p.parent)
    return sorted(out)


MODEL20_PLACEHOLDER_RE = re.compile(
    r"(待生成|待填|待复算|TBD|TODO|占位|试跑正文|此处省略|此处略|样例文本|示例文本)")
MODEL20_SELF_PASS_RE = re.compile(
    r"(?:五查|自查|自检|自评|检查|审核|审查|核对)(?:结果|结论)?\s*[：:]?\s*"
    r"(?:全部)?(?:通过|合格|无误|无缺陷)\s*[。！!]?\s*$"
    r"|(?:本步|本稿|本件|本文)(?:产出)?\s*(?:已)?(?:通过|合格|无误)\s*[。！!]?\s*$")
MODEL20_EVIDENCE_RE = re.compile(
    r"(read_id|指纹|确认人|确认事件|取证事件|回执|审查会话|nonce|37-|第\s*\d+\s*轮)")
MODEL20_MIN_CJK = _RULES["五查总跑"]["MODEL20_MIN_CJK"]
MODEL20_MIN_CHARS = _RULES["五查总跑"]["MODEL20_MIN_CHARS"]


def _model20_body_lines(text: str) -> list[str]:
    """去掉代码块、标题、表格分隔行，留正文行。"""
    out: list[str] = []
    in_code = False
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s or s.startswith("#"):
            continue
        if re.fullmatch(r"\|?[\s\-:|]+\|?", s):
            continue
        s = re.sub(r"^[>\-*+\d.、\s]+", "", s)
        if s:
            out.append(s)
    return out


def _model20_substantive(text: str) -> tuple[bool, str]:
    """正文有实质产出：不是占位短文，不自说通过而无外部证据。"""
    body = "\n".join(_model20_body_lines(text))
    cjk = len(re.findall(r"[一-鿿]", body))
    alnum = len(re.findall(r"[A-Za-z0-9]", body))
    if cjk < MODEL20_MIN_CJK or cjk + alnum < MODEL20_MIN_CHARS:
        return False, f"正文实质产出不足（汉字 {cjk}、字母数字 {alnum}）；占位短文不作数"
    m = MODEL20_PLACEHOLDER_RE.search(body)
    if m:
        return False, f"正文含占位或试跑文字：{m.group(1)}"
    for ln in body.splitlines():
        if MODEL20_SELF_PASS_RE.search(ln) and not MODEL20_EVIDENCE_RE.search(ln):
            return False, f"正文自说通过而无外部证据：{ln.strip()[:40]}"
    return True, ""


def _model20_find(task_root: Path, step_dir: Path, names: tuple[str, ...]) -> Path | None:
    for base in (step_dir, task_root / step_dir.name, task_root):
        for n in names:
            p = base / n
            if p.is_file():
                return p
    return None


def _model20_cite_rows(cite: Path) -> tuple[int, str]:
    """引文定位表：须有文件路径、原文引句与 read_id 列且至少一行。"""
    text = read_text(cite)
    tables = parse_tables(text)
    for t in tables:
        hdr = t["header"]
        if not (any("文件路径" in h for h in hdr) and any("原文引句" in h for h in hdr)):
            continue
        if not any("read_id" in h for h in hdr):
            return 0, "引文定位缺 read_id 列"
        rows = [c for _, c in t["rows"] if any(x.strip() for x in c)]
        if not rows:
            continue
        for ln, cells in t["rows"]:
            if not any(x.strip() for x in cells):
                continue
            joined = " ".join(cells)
            m = MODEL20_PLACEHOLDER_RE.search(joined)
            if m:
                return 0, f"引文定位第 {ln} 行含占位文字：{m.group(1)}"
            if not row_get(cells, hdr, "read_id").strip():
                return 0, f"引文定位第 {ln} 行缺 read_id"
        return len(rows), ""
    return 0, "缺引文定位表（表头须含文件路径、原文引句、read_id）"


def _model20_gap_check(gap: Path) -> str:
    """缺口登记：有表则逐行写编号、位置、缺什么与待谁补；无缺口须写明。"""
    text = read_text(gap)
    if not text.strip():
        return "缺口登记为空"
    for t in parse_tables(text):
        hdr = t["header"]
        if not (any("编号" in h for h in hdr) and any("位置" in h for h in hdr)
                and any("缺什么" in h or "缺口" in h for h in hdr)):
            continue
        rows = [(ln, cells) for ln, cells in t["rows"] if any(x.strip() for x in cells)]
        if not rows:
            continue
        for ln, cells in rows:
            joined = " ".join(cells)
            m = MODEL20_PLACEHOLDER_RE.search(joined)
            if m:
                return f"缺口登记第 {ln} 行含占位文字：{m.group(1)}"
            gid = row_get(cells, hdr, "编号").strip()
            miss = ""
            for h in hdr:
                if "缺什么" in h or "缺口" in h:
                    miss = row_get(cells, hdr, h).strip()
                    break
            who = ""
            for h in hdr:
                if "待谁" in h or "待补" in h:
                    who = row_get(cells, hdr, h).strip()
                    break
            if not gid or not miss or not who:
                return f"缺口登记第 {ln} 行缺编号、缺什么或待谁补"
        return ""
    if re.search(r"(无缺口|暂无缺口|没有缺口)", text):
        return ""
    return "缺缺口登记表（须写编号、位置、缺什么、待谁补）或写明无缺口"


def _model20_ledger_reads(task_root: Path) -> dict[str, dict]:
    p = task_root / "取证事件.jsonl"
    reads: dict[str, dict] = {}
    for rec in read_jsonl(p):
        if rec.get("event") == "read" and rec.get("read_id"):
            reads[str(rec["read_id"])] = rec
    return reads


def _model20_check(step_dir: Path, task_root: Path, state: dict) -> list[dict]:
    """模型 2.0 的五查：硬查正文实质产出、引文定位与缺口登记、外部证据、模板复制与自证空洞。"""
    out: list[dict] = []
    step = step_dir.name
    # 齐查：计划产出逐件存在、非空且有实质内容
    raw_outs = [str(x) for x in (state.get("allowed_outputs") or []) if str(x).strip()]
    outs: list[Path] = []
    if not raw_outs:
        out.append(finding(step, 齐查_NAME, "missing_output",
                           "批次未登记本步正文产出；先由 批次管理 开工 发卡", severity=FAIL))
    for raw in raw_outs:
        p = Path(raw)
        if not p.is_absolute():
            p = task_root / p
        if not p.is_file():
            out.append(finding(step, 齐查_NAME, "missing_output",
                               f"缺本步正文产出：{raw}；先写产出再收工", severity=FAIL))
            continue
        if p.stat().st_size == 0:
            out.append(finding(step, 齐查_NAME, "empty_output",
                               f"本步正文产出为空：{raw}", severity=FAIL))
            continue
        ok, why = _model20_substantive(read_text(p))
        if not ok:
            out.append(finding(step, 齐查_NAME, "insubstantial_output",
                               f"{why}：{p.name}", severity=FAIL))
        outs.append(p)
    # 真查：引文定位必齐并过 18 号读据核对
    cite = _model20_find(task_root, step_dir, ("引文定位.md",))
    cite_rows = 0
    if cite is None:
        out.append(finding(step, 真查_NAME, "missing_cite",
                           "缺引文定位.md；先取引句并写引文定位", severity=FAIL))
    else:
        cite_rows, why = _model20_cite_rows(cite)
        if why:
            out.append(finding(step, 真查_NAME, "cite_rows", why,
                               file=cite.name, severity=FAIL))
        r = run_process(
            [sys.executable, str(TOOL_DIR / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
             "读据核对", str(cite), "--task-root", str(task_root), "--require-read-id"],
            timeout=60)
        if r.returncode != 0:
            tail = "；".join(x for x in (r.stdout or r.stderr or "").splitlines() if x.strip())[-160:]
            out.append(finding(step, 真查_NAME, "cite_check",
                               "引文定位未过 证据核对 读据核对" + (f"：{tail}" if tail else ""),
                               file=cite.name, severity=FAIL))
    # 真查续：缺口登记必齐
    gap = _model20_find(task_root, step_dir, ("缺口登记.md",))
    if gap is None:
        out.append(finding(step, 真查_NAME, "missing_gap",
                           "缺缺口登记.md；未读、未证、未决事项逐项登记", severity=FAIL))
    else:
        why = _model20_gap_check(gap)
        if why:
            out.append(finding(step, 真查_NAME, "gap_registry", why,
                               file=gap.name, severity=FAIL))
    # 异查：自动取证日志有读事件，且 79 号外部证据/模板复制/自证空洞真跑
    reads = _model20_ledger_reads(task_root)
    if not reads:
        out.append(finding(step, 异查_NAME, "missing_read_events",
                           "取证事件.jsonl 无读事件；外部证据来源不可核", severity=FAIL))
    chk79 = TOOL_DIR / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
    if not chk79.is_file():
        out.append(finding(step, 异查_NAME, "missing_check79",
                           "缺 05-证据核对.py；模板复制与自证空洞未真跑", severity=FAIL))
    else:
        r = run_process(
            [sys.executable, str(chk79), "外部证据核对", "--task-root", str(task_root),
             "--step-dir", str(step_dir), "--require-external", "--hollow-root"],
            timeout=60)
        if r.returncode != 0:
            tail = "；".join(x for x in (r.stdout or r.stderr or "").splitlines() if x.strip())[-200:]
            out.append(finding(step, 异查_NAME, "external_or_template",
                               "外部证据、模板复制或自证空洞核对未过" + (f"：{tail}" if tail else ""),
                               severity=FAIL))
    # 落查：路由卡或停点卡可打开
    if not (step_dir / "路由卡.md").is_file() and not (step_dir / "停点卡.md").is_file():
        out.append(finding(step, 落查_NAME, "missing_card",
                           "缺路由卡或停点卡", severity=FAIL))
    return out


def run_model20(steps: list[Path], task_root: Path, state: dict) -> int:
    by_step = {}
    for sd in steps:
        fs = _model20_check(sd, task_root, state)
        fails = sum(1 for f in fs if f["severity"] == FAIL)
        warns = sum(1 for f in fs if f["severity"] == WARN)
        by_step[sd.name] = {"pass": fails == 0, "fail": fails, "warn": warns, "findings": fs}
    total_fail = sum(v["fail"] for v in by_step.values())
    print("== 五查总跑（模型 2.0）==")
    for step in sorted(by_step):
        v = by_step[step]
        print(f"步 {step}  {'通过' if v['pass'] else '未过'}  FAIL {v['fail']} / WARN {v['warn']}")
        for f in v["findings"]:
            print(f"  [{f['severity']}] {f['check']} {f['rule']}：{f['detail']}")
    print(f"批次合计：{len(by_step)} 步，FAIL {total_fail}")
    return 1 if total_fail else 0


# 反偷懒：看产出有没有实际做，不只看文件在不在。
_THIN_MIN_ROWS = {
    "名实检查表": 2, "数字与喻体清单": 2, "全库引用清单": 2, "表达边界表": 2,
    "功能句表": 2, "逐段处理表": 3, "未动段清单": 1, "单字与量词指代清单": 1,
    "断点清单": 1, "冷读记录": 1, "对抗复核记录": 1, "读数表": 3, "判留表": 2,
    "概念清单": 6, "权威定义汇编": 4, "不一致清单": 2, "术语分级表": 4,
    "同词同义表": 3, "概念一致性清单": 2, "交付说明": 1, "提交记录": 1,
}


def _md_data_rows(path: Path) -> list[list[str]]:
    """取 Markdown 表的数据行；跳过表头、分隔行与空行。"""
    rows: list[list[str]] = []
    lines = read_text(path).splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("|") and i + 1 < len(lines) and re.match(
                r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            header = [x.strip() for x in s.strip("|").split("|")]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
                if any(cells) and not all(x in ("", "-", "—", "无") for x in cells):
                    rows.append(cells)
                i += 1
            continue
        i += 1
    return rows


def _model30_anti_laziness(step_dir: Path) -> list[dict]:
    """模型 3.0/4.0 反偷懒硬检查：扫描空转、模板理由、未派发代理、骨架产出。

    4.0 的产出节表写在七件产出文档的节内，检查同时读独立文件与节内表。
    """
    out: list[dict] = []
    step = step_dir.name
    scan = step_dir / "扫描单.md"
    if scan.is_file():
        rows = []
        for line in read_text(scan).splitlines():
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(cells) >= 6 and cells[0].isdigit():
                rows.append(cells)
        if len(rows) >= 10:
            changed = [r for r in rows if r[3] not in ("保留", "")]
            if not changed:
                out.append(finding(step, 咬查_NAME, "scan_no_change",
                                   f"扫描单 {len(rows)} 行全部保留、零改动；按空转退回",
                                   file=scan.name, severity=FAIL))
            reasons = [re.sub(r"「[^」]*」", "", r[5]) for r in rows]
            base = Counter(r.strip() for r in reasons)
            if base and base.most_common(1)[0][1] * 2 > len(rows):
                out.append(finding(step, 咬查_NAME, "scan_template_reason",
                                   f"扫描单处置理由重复过五成（最高 {base.most_common(1)[0][1]}/{len(rows)}）；按空转退回",
                                   file=scan.name, severity=FAIL))
            if len(rows) >= 20 and len(base) <= 8:
                out.append(finding(step, 咬查_NAME, "scan_template_reason",
                                   f"扫描单 {len(rows)} 行只有 {len(base)} 种理由，属模板批量生成；按空转退回",
                                   file=scan.name, severity=FAIL))
            cats = {r[4] for r in rows}
            if len(cats) == 1 and next(iter(cats)) in ("六类均无", "无", ""):
                out.append(finding(step, 咬查_NAME, "scan_no_category",
                                   "扫描单类别全为空或全『六类均无』，未见逐句六类判读",
                                   file=scan.name, severity=FAIL))
    for p in sorted(step_dir.rglob("*.md")):
        if "临时" in p.parts:
            continue
        txt = read_text(p)
        m = re.search(r"未派发|未报|待派代理|挂账", txt)
        if m and ("代理报告" in p.name or "未派发" in txt):
            out.append(finding(step, 咬查_NAME, "agent_not_dispatched",
                               f"{p.name} 记有未派发/未报/挂账：{m.group(0)}；漏做不得当作完成",
                               file=p.name, severity=FAIL))
        stem = p.stem
        if stem in _THIN_MIN_ROWS:
            rows = _md_data_rows(p)
            if len(rows) < _THIN_MIN_ROWS[stem]:
                out.append(finding(step, 齐查_NAME, "thin_output",
                                   f"{p.name} 数据行 {len(rows)} 行，少于实做下限 {_THIN_MIN_ROWS[stem]} 行；骨架产出不作数",
                                   file=p.name, severity=FAIL))
        out.extend(_section_table_checks(step, p))
    return out


# 七件产出文档节内表：按 D-5-6 至 D-5-12 节名与表头识别，沿用 _THIN_MIN_ROWS 下限。
_SECTION_ALIAS = {
    "读数表": ("读数与判留表", lambda hdr: any("读数项目" in h for h in hdr)),
    "判留表": ("读数与判留表", lambda hdr: any("量具命中" in h for h in hdr)),
    "术语分级表": ("术语分级与同词同义", lambda hdr: any("审查结果" in h for h in hdr)),
    "同词同义表": ("术语分级与同词同义", lambda hdr: any("当前用法" in h for h in hdr)),
    "权威定义汇编": ("权威定义与判据汇编", lambda hdr: True),
    "概念一致性清单": ("概念一致性清单", lambda hdr: True),
}
_SECTION_SCAN_REASONS = re.compile(r"「[^」]*」")


def _iter_section_tables(text: str):
    """逐个产出（最近标题, 表头, 数据行）；跳过围栏代码块。"""
    lines = text.splitlines()
    cur = ""
    i = 0
    fenced = False
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            fenced = not fenced
            i += 1
            continue
        if fenced:
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", s)
        if m:
            cur = m.group(2).strip()
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            header = [x.strip() for x in s.strip("|").split("|")]
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                cells = [x.strip() for x in lines[j].strip().strip("|").split("|")]
                if any(cells) and not all(x in ("", "-", "—", "无") for x in cells):
                    rows.append(cells)
                j += 1
            yield cur, header, rows
            i = j
            continue
        i += 1


def _section_key(section: str, header: list[str]) -> str | None:
    for key in _THIN_MIN_ROWS:
        if key in section:
            return key
    for key, (sec_name, pred) in _SECTION_ALIAS.items():
        if sec_name in section and pred(header):
            return key
    return None


def _fuzzy_cfg() -> tuple[float, str]:
    cfg = _RULES["五查总跑"].get("模糊比对") or {}
    return float(cfg.get("相似阈值") or 0.85), str(cfg.get("模式") or "WARN")


def _section_table_checks(step: str, p: Path) -> list[dict]:
    out: list[dict] = []
    if p.name == "扫描单.md":
        return out
    for section, header, rows in _iter_section_tables(read_text(p)):
        if "扫描单" in section:
            out.extend(_scan_section_checks(step, p, header, rows))
            continue
        key = _section_key(section, header)
        if key and len(rows) < _THIN_MIN_ROWS[key]:
            out.append(finding(step, 齐查_NAME, "thin_output",
                               f"{p.name} 节「{section}」数据行 {len(rows)} 行，少于实做下限 {_THIN_MIN_ROWS[key]} 行；骨架产出不作数",
                               file=p.name, severity=FAIL))
    return out


def _scan_section_checks(step: str, p: Path, header: list[str], rows: list[list[str]]) -> list[dict]:
    """4.0 扫描单节内表：模板理由、空类别与模糊雷同候选。"""
    out: list[dict] = []
    if len(rows) < 10:
        return out

    def col_of(*names):
        for i, h in enumerate(header):
            if any(n in h for n in names):
                return i
        return -1

    i_reason = col_of("处置理由", "理由")
    i_cat = col_of("扫描类别", "类别")
    i_after = col_of("改后文字")
    i_before = col_of("原句文字", "原句")
    reasons = []
    for r in rows:
        val = r[i_reason].strip() if 0 <= i_reason < len(r) else ""
        reasons.append(_SECTION_SCAN_REASONS.sub("", val).strip())
    base = Counter(x for x in reasons if x)
    if base and base.most_common(1)[0][1] * 2 > len(rows):
        out.append(finding(step, 咬查_NAME, "scan_template_reason",
                           f"{p.name} 扫描单节处置理由重复过五成（最高 {base.most_common(1)[0][1]}/{len(rows)}）；按空转退回",
                           file=p.name, severity=FAIL))
    if len(rows) >= 20 and len(base) <= 8:
        out.append(finding(step, 咬查_NAME, "scan_template_reason",
                           f"{p.name} 扫描单节 {len(rows)} 行只有 {len(base)} 种理由，属模板批量生成；按空转退回",
                           file=p.name, severity=FAIL))
    if 0 <= i_cat < len(header):
        cats = {r[i_cat].strip() if i_cat < len(r) else "" for r in rows}
        if len(cats) == 1 and next(iter(cats)) in ("六类均无", "无", ""):
            out.append(finding(step, 咬查_NAME, "scan_no_category",
                               f"{p.name} 扫描单节类别全为空或全『六类均无』，未见逐句六类判读",
                               file=p.name, severity=FAIL))
    # 模糊比对：只报 WARN 候选，规则写明阈值后再转 FAIL
    threshold, mode = _fuzzy_cfg()
    vals = [x for x in reasons if x]
    if len(vals) >= 10:
        try:
            import 检测补位
            clusters = 检测补位.fuzzy_clusters(vals, threshold)
        except Exception:
            clusters = []
        if clusters and clusters[0][1] * 2 > len(vals):
            detail = (f"{p.name} 扫描单节处置理由模糊雷同候选：最高簇 {clusters[0][1]}/{len(vals)}，"
                      f"阈值 {threshold}，代表「{clusters[0][0][:30]}」")
            out.append(finding(step, 咬查_NAME, "scan_template_reason_fuzzy", detail,
                               file=p.name, severity=WARN if mode != "FAIL" else FAIL))
    return out


def _model30_check(step_dir: Path, task_root: Path, state: dict) -> list[dict]:
    """模型 3.0 的五查：正式产出实质、研读记录与读迹闸、生成说明、审查预告栏与卡。"""
    out: list[dict] = []
    step = step_dir.name
    gate_state = {**state, "current_step": step, "step_dir": str(step_dir)}
    outs = 模型30.formal_outputs(step_dir)
    if not outs:
        out.append(finding(step, 齐查_NAME, "missing_output",
                           "缺本步正式产出（研读记录与生成说明等过程件之外的产出文档）",
                           severity=FAIL))
    else:
        for p in outs:
            if p.stat().st_size == 0:
                out.append(finding(step, 齐查_NAME, "empty_output",
                                   f"本步正式产出为空：{p.name}", file=p.name, severity=FAIL))
                continue
            ok, why = _model20_substantive(read_text(p))
            if not ok:
                out.append(finding(step, 齐查_NAME, "insubstantial_output",
                                   f"{why}：{p.name}", file=p.name, severity=FAIL))
    if not 模型30.find_research_notes(step_dir):
        out.append(finding(step, 真查_NAME, "missing_research",
                           "缺研读记录（研读记录*.md；模板 D-5-1）", severity=FAIL))
    res = 模型30.check_read_gate(gate_state)
    if res.get("note_problem"):
        out.append(finding(step, 真查_NAME, "research_note", res["note_problem"],
                           severity=FAIL))
    for m in res.get("missing") or []:
        detail = (f"必读依据未过：{m.get('kind', '依据')} {m.get('path', '')} "
                  f"行 {m.get('start', '')}-{m.get('end', '')}：{m.get('reason', '')}")
        if m.get("gaps"):
            detail += "，缺行段 " + "、".join(f"{a}-{b}" for a, b in m["gaps"])
        if m.get("read_ids"):
            detail += "，已有 read_id " + "、".join(m["read_ids"])
        out.append(finding(step, 真查_NAME, "read_trace", detail, severity=FAIL))
    gen = step_dir / "生成说明.md"
    if not gen.is_file():
        out.append(finding(step, 真查_NAME, "missing_generation_note",
                           "缺生成说明.md（模板 D-5-2）", severity=FAIL))
    else:
        r = run_process(
            [sys.executable, str(TOOL_DIR / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"),
             "生成说明核对", str(gen)],
            timeout=60)
        if r.returncode != 0:
            tail = "；".join(x for x in (r.stdout or r.stderr or "").splitlines() if x.strip())[-200:]
            out.append(finding(step, 真查_NAME, "generation_note",
                               "生成说明未过 五查总跑 生成说明核对" + (f"：{tail}" if tail else ""),
                               file="生成说明.md", severity=FAIL))
    if not any(str(e.get("step")) == str(step) and str(e.get("read_id") or "").strip()
               for e in 模型30.read_events(task_root)):
        if not (res.get("ok") and res.get("read_ids")):
            out.append(finding(step, 异查_NAME, "missing_read_events",
                               "取证事件.jsonl 本步无读事件；读迹与 read_id 不可核",
                               severity=FAIL))
    card = step_dir / "路由卡.md"
    if not card.is_file():
        out.append(finding(step, 落查_NAME, "missing_card", "缺路由卡", severity=FAIL))
    else:
        cprob = 模型30.review_card_problem(state, read_text(card))
        if cprob:
            out.append(finding(step, 齐查_NAME, "missing_review_notice",
                               cprob + "（5.8）", file=card.name, severity=FAIL))
    if state.get("rule_views"):
        sv = state.get("step_views") or []
        if isinstance(sv, dict):
            sv = sv.get(str(step)) or sv.get(step) or []
        view_ids = [x.get("view_id") if isinstance(x, dict) else str(x) for x in sv]
        view_ids = [x for x in view_ids if x]
        if view_ids and card.is_file():
            card_text = read_text(card)
            if CARD_VIEW_SECTION not in card_text:
                out.append(finding(step, 齐查_NAME, "missing_prompt_section",
                                   "路由卡缺「本步执行单提示词（原文）」区", file=card.name,
                                   severity=FAIL))
            for vid in view_ids:
                rid = str(vid)[:2]
                ok_b, msg_b = 规则集视图.verify_block(rid, vid, card_text)
                if not ok_b:
                    out.append(finding(step, 真查_NAME, "prompt_block_mismatch", msg_b,
                                       file=card.name, severity=FAIL))
        for vid in view_ids:
            rid = str(vid)[:2]
            rp = step_dir / VIEW_RECEIPT_DIR / f"{vid}-回执.md"
            if not rp.is_file():
                out.append(finding(step, 齐查_NAME, "missing_exec_receipt",
                                   f"缺主笔执行单回执：{vid}", file=rp.name, severity=FAIL))
                continue
            probs = 规则集视图.check_receipt(rid, vid, rp)
            for x in probs:
                out.append(finding(step, 真查_NAME, "exec_receipt", x,
                                   file=rp.name, severity=FAIL))
    out.extend(_model30_anti_laziness(step_dir))
    return out


def run_model30(steps: list[Path], task_root: Path, state: dict,
                ledger: bool = True) -> int:
    by_step = {}
    for sd in steps:
        fs = _model30_check(sd, task_root, state)
        fails = sum(1 for f in fs if f["severity"] == FAIL)
        warns = sum(1 for f in fs if f["severity"] == WARN)
        by_step[sd.name] = {"pass": fails == 0, "fail": fails, "warn": warns, "findings": fs}
    total_fail = sum(v["fail"] for v in by_step.values())
    total_warn = sum(v["warn"] for v in by_step.values())
    print("== 五查总跑（模型 3.0）==")
    for step in sorted(by_step):
        v = by_step[step]
        print(f"步 {step}  {'通过' if v['pass'] else '未过'}  FAIL {v['fail']} / WARN {v['warn']}")
        for f in v["findings"]:
            print(f"  [{f['severity']}] {f['check']} {f['rule']}：{f['detail']}")
    print(f"批次合计：{len(by_step)} 步，FAIL {total_fail}，WARN {total_warn}")
    if ledger:
        try:
            Ledger(task_root / "五查运行台账.jsonl").append({
                "event": "run",
                "run_id": new_run_id(),
                "command": " ".join(sys.argv),
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "role": "writer",
                "mode": "strict",
                "profile": str(state.get("profile") or "doc-authoring"),
                "batch": str(state.get("batch") or ""),
                "root": str(task_root),
                "exit": 0 if total_fail == 0 else 1,
                "summary": {"steps": len(by_step), "fail": total_fail, "warn": total_warn},
                "steps": {
                    k: {"pass": v["pass"], "fail": v["fail"], "warn": v["warn"]}
                    for k, v in by_step.items()
                },
            })
        except Exception:
            pass
    return 1 if total_fail else 0


def _main_五查总跑() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ensure_utf8()

    if len(sys.argv) > 1 and sys.argv[1] in CHECKS:
        name = sys.argv.pop(1)
        return CHECKS[name]()

    ap = argparse.ArgumentParser()
    ap.add_argument("step_dir", nargs="?")
    ap.add_argument("--root")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="legacy")
    ap.add_argument("--role", default="writer")
    ap.add_argument("--batch", default="")
    ap.add_argument("--agent", default="")
    ap.add_argument("--snapshot-dir", default="")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--no-ledger", action="store_true")
    ap.add_argument("--no-09", action="store_true")
    args = ap.parse_args()

    profile = load_profile(args.profile)

    if args.root:
        root = Path(args.root).resolve()
        steps = discover(root, profile)
        task_root = find_task_root(root)
    elif args.step_dir:
        steps = [Path(args.step_dir).resolve()]
        task_root = find_task_root(steps[0])
    else:
        ap.print_help()
        return 2

    state_path = task_root / "批次状态.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8", errors="replace")) if state_path.is_file() else {}
    except Exception:
        state = {}
    if str(state.get("model_version") or "") in ("3.0", "4.0"):
        if args.root and not steps:
            steps = discover_model30(root)
        if not steps:
            print("未找到模型 3.0 步目录（需含路由卡.md 或 引文定位.md 的 1 至 7 步目录）")
            return 2
        return run_model30(steps, task_root, state, ledger=not args.no_ledger)
    if str(state.get("model_version") or "") == "2.0":
        if args.root and not steps:
            steps = discover_model20(root)
        if not steps:
            print("未找到模型 2.0 步目录（需含路由卡.md 或 引文定位.md）")
            return 2
        return run_model20(steps, task_root, state)

    if not steps:
        print("未找到步目录（需含 D-1-1-*.md）")
        return 2

    ledger_path = task_root / "五查运行台账.jsonl"
    ctx = {
        "mode": args.mode,
        "task_root": task_root,
        "ledger_exists": ledger_path.is_file(),
        "snapshot_dir": Path(args.snapshot_dir) if args.snapshot_dir else None,
        "run09": not args.no_09,
        "profile": profile,
    }

    by_step: dict[str, dict] = {}
    for s in steps:
        fs, step = run_one(s, ctx)
        fails = sum(1 for f in fs if f["severity"] == FAIL)
        warns = sum(1 for f in fs if f["severity"] == WARN)
        by_step[step] = {
            "pass": fails == 0,
            "fail": fails,
            "warn": warns,
            "risk": fails * 10 + warns,
            "findings": fs,
        }

    batch_fs = 异查_run_batch(steps, ctx)
    reused = uniqueness(steps, profile)
    for f in batch_fs + reused:
        target = f.get("step")
        if target in by_step:
            by_step[target]["findings"].append(f)
            by_step[target]["fail"] += 1 if f["severity"] == FAIL else 0
            by_step[target]["warn"] += 1 if f["severity"] == WARN else 0
            by_step[target]["risk"] = by_step[target]["fail"] * 10 + by_step[target]["warn"]
        else:
            by_step.setdefault("批次", {"pass": True, "fail": 0, "warn": 0,
                                        "risk": 0, "findings": []})
            by_step["批次"]["findings"].append(f)
            by_step["批次"]["fail"] += 1 if f["severity"] == FAIL else 0
            by_step["批次"]["warn"] += 1 if f["severity"] == WARN else 0
            by_step["批次"]["risk"] = by_step["批次"]["fail"] * 10 + by_step["批次"]["warn"]

    total_fail = sum(v["fail"] for v in by_step.values())
    total_warn = sum(v["warn"] for v in by_step.values())
    failed_steps = sum(1 for k, v in by_step.items() if k != "批次" and not v["pass"])
    run_id = new_run_id()

    report = {
        "run_id": run_id,
        "ts": datetime.now().isoformat(timespec="seconds"),
        "mode": args.mode,
        "profile": profile.get("name", args.profile),
        "batch": args.batch,
        "role": args.role,
        "agent": args.agent,
        "root": str(task_root),
        "step_dirs": {Path(s).name: str(s) for s in steps},
        "summary": {
            "steps": len([k for k in by_step if k != "批次"]),
            "failed_steps": failed_steps,
            "fail": total_fail,
            "warn": total_warn,
            "pass": total_fail == 0,
        },
        "steps": by_step,
    }

    print("== 五查总跑 ==")
    print(f"批次 {args.batch or '—'}｜模式 {args.mode}｜角色 {args.role}｜run {run_id}")
    for step in sorted(by_step):
        v = by_step[step]
        mark = "通过" if v["pass"] else "未过"
        label = "批次级" if step == "批次" else f"步 {step}"
        print(f"\n{label}  {mark}  FAIL {v['fail']} / WARN {v['warn']}")
        for f in v["findings"]:
            loc = f.get("file") or ""
            if f.get("line"):
                loc += f":{f['line']}"
            print(f"  [{f['severity']}] {f['check']} {f['rule']}：{f['detail']}"
                  + (f"  ({loc})" if loc else ""))

    print("\n批次合计："
          f"{report['summary']['steps']} 步，"
          f"FAIL {total_fail}，WARN {total_warn}，"
          f"未过 {failed_steps} 步")

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"报告写入 {out}")

    if not args.no_ledger:
        Ledger(ledger_path).append({
            "run_id": run_id,
            "command": " ".join(sys.argv),
            "ts": report["ts"],
            "role": args.role,
            "agent": args.agent,
            "mode": args.mode,
            "profile": profile.get("name", args.profile),
            "batch": args.batch,
            "root": str(task_root),
            "exit": 0 if total_fail == 0 else 1,
            "summary": report["summary"],
            "steps": {
                k: {"pass": v["pass"], "fail": v["fail"], "warn": v["warn"]}
                for k, v in by_step.items()
            },
        })
        print(f"台账 {ledger_path}")

    return 0 if total_fail == 0 else 1




# -------------------------------------------------------- -------- 齐查

齐查_NAME = "齐查"
PLACEHOLDERS = set(_RULES["五查总跑"]["PLACEHOLDERS"])
ROLES = tuple(_RULES["五查总跑"]["ROLES"])
CARD_FIELDS = tuple(_RULES["五查总跑"]["CARD_FIELDS"])
GENERATED_ROLES = tuple(_RULES["五查总跑"]["GENERATED_ROLES"])
LEGACY_TABLE_HEADERS = {tuple(a): tuple(b) for a, b in _RULES["五查总跑"]["LEGACY_TABLE_HEADERS"]}


def publish_events(task_root: Path | None) -> list[dict]:
    """读取证事件，取发布事件；留痕件来源核只认这些事件。"""
    if not task_root:
        return []
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "publish":
            out.append(rec)
    return out


def 齐查_run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    out: list[dict] = []

    for role in (profile.get("artifacts") or {}):
        p = role_path(step_dir, profile, role)
        if not p:
            out.append(finding(step, 齐查_NAME, "missing_artifact",
                               f"缺 {role}（{profile['artifacts'][role]['glob']}）",
                               severity=FAIL))
            continue
        text = read_text(p)
        if not text.strip():
            out.append(finding(step, 齐查_NAME, "empty_file", f"{role} 为空",
                               file=p.name, severity=FAIL))
            continue
        tables = parse_tables(text)
        for t in tables:
            hlen = len(t["header"])
            for ln, cells in t["rows"]:
                if len(cells) != hlen:
                    out.append(finding(step, 齐查_NAME, "table_shape",
                                       f"表行列数不符：{len(cells)} 列对表头 {hlen} 列",
                                       file=p.name, line=ln, severity=FAIL))
        for cols in role_tables(profile, role):
            if find_table(tables, *cols):
                continue
            # 旧表兼容：试跑件仍用旧表头；新表头由 03 号模板核对严核。
            legacy = LEGACY_TABLE_HEADERS.get(tuple(cols))
            if legacy and find_table(tables, *legacy):
                continue
            out.append(finding(step, 齐查_NAME, "missing_table",
                               f"{role} 缺表头：{'／'.join(cols)}",
                               file=p.name, severity=FAIL))
        for t in tables:
            for ln, cells in t["rows"]:
                for c in cells:
                    if c.strip() in PLACEHOLDERS:
                        out.append(finding(step, 齐查_NAME, "placeholder",
                                           f"占位符「{c.strip()}」",
                                           file=p.name, line=ln, severity=FAIL))

    task_root = ctx.get("task_root") or find_task_root(Path(step_dir))
    if ctx.get("mode") == "strict" and task_root and (task_root / "批次状态.json").is_file():
        events = publish_events(task_root)
        for role in GENERATED_ROLES:
            p = role_path(step_dir, profile, role)
            if not p:
                continue
            fp = sha8(p)
            hit = any(
                str(Path(str(e.get("out") or "")).resolve()) == str(Path(p).resolve())
                and str(e.get("fp") or "") == fp
                for e in events
            )
            if not hit:
                out.append(finding(
                    step, 齐查_NAME, "not_generated",
                    f"{role} 不是发布工具生成件（缺发布事件或指纹不符）",
                    file=p.name, severity=FAIL,
                ))

    card = Path(step_dir) / "路由卡.md"
    if not card.is_file():
        out.append(finding(step, 齐查_NAME, "missing_card", "缺路由卡",
                           severity=FAIL if ctx.get("mode") == "strict" else WARN))
    else:
        ct = read_text(card)
        for key in CARD_FIELDS:
            if key not in ct:
                out.append(finding(step, 齐查_NAME, "card_field",
                                   f"路由卡缺栏：{key}", file=card.name, severity=FAIL))
        if "必读规则" not in ct:
            out.append(finding(step, 齐查_NAME, "card_field",
                               "路由卡缺栏：必读规则（旧卡可补）",
                               file=card.name, severity=WARN))
        m = (re.search(r"\|\s*本步主动作\s*\|\s*([^|]+)\|", ct)
             or re.search(r"\|\s*动作\s*\|\s*([^|]+)\|", ct))
        if m:
            act = m.group(1).replace("并列", "")
            if re.search(r"[并及、+＋]|同时", act):
                out.append(finding(step, 齐查_NAME, "not_atomic",
                                   f"动作栏含并列：{m.group(1).strip()}",
                                   file=card.name, severity=FAIL))

    p_audit = role_path(step_dir, profile, "audit")
    if p_audit:
        text = read_text(p_audit)
        m = re.search(re.escape(col(profile, "audit_count")) + r"\s*[:：]?\s*(\d+)", text)
        t = find_table(parse_tables(text), col(profile, "audit_doc"))
        if m and t:
            rows = [
                r for r in t["rows"]
                if "本记录" not in row_get(r[1], t["header"], col(profile, "audit_doc"))
            ]
            if int(m.group(1)) != len(rows):
                out.append(finding(
                    step, 齐查_NAME, "count_mismatch",
                    f"被审件数 {m.group(1)} 与行数 {len(rows)} 不符",
                    file=p_audit.name, line=t["line"], severity=FAIL,
                ))

    p_result = role_path(step_dir, profile, "result")
    task_root = ctx.get("task_root") or find_task_root(Path(step_dir))
    for key, command_file, subcommand in _RULES["五查总跑"]["PROFILE_CHECKS"]:
        if not profile.get(key) or not p_result:
            continue
        r = run_process(
            [sys.executable, str(TOOL_DIR / "10-运行程序" / "01-工作脚本" / "01-命令入口" / command_file),
             subcommand, str(p_result), "--task-root", str(task_root)],
            timeout=60,
        )
        if r.returncode != 0:
            detail = "；".join(x for x in (r.stdout or "").splitlines() if x.strip())[-200:]
            out.append(finding(step, 齐查_NAME, key, detail or f"{command_file} {subcommand} 未过",
                               file=p_result.name, severity=FAIL))

    return out


def 齐查_main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 齐查 <步目录> [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    mode = (sys.argv[sys.argv.index("--mode") + 1]
            if "--mode" in sys.argv else "legacy")
    fs = 齐查_run(sys.argv[1], {
        "mode": mode,
        "profile": profile,
        "task_root": find_task_root(Path(sys.argv[1])),
    })
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


# -------------------------------------------------------- -------- 真查

真查_NAME = "真查"
真查_FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def snapshot_for(path: Path, fp: str, step_dir) -> Path | None:
    """按记录指纹找回冻结快照：阶段依据版本冻结时，指纹核认快照。"""
    if not fp or not path:
        return None
    dirs = [Path(step_dir) / "读据快照", Path(step_dir).parent / "读据快照"]
    for d in dirs:
        if not d.is_dir():
            continue
        cands = [d / path.name]
        cands += list(d.glob(f"{path.stem}-{fp}{path.suffix}"))
        cands += list(d.glob(f"*-{fp}{path.suffix}"))
        for c in cands:
            if c.is_file() and sha8(c).lower() == fp.lower():
                return c
    return None


def read_evidence(step_dir, profile: dict):
    p = role_path(step_dir, profile, "source")
    if not p:
        return [], None
    t = find_table(
        parse_tables(read_text(p)),
        col(profile, "file"), col(profile, "quote"),
    )
    rows = []
    if t:
        for ln, cells in t["rows"]:
            rows.append({
                "line": ln,
                "path": row_get(cells, t["header"], col(profile, "file")),
                "spec": row_get(cells, t["header"], col(profile, "line")),
                "fp": row_get(cells, t["header"], col(profile, "fp")),
                "quote": row_get(cells, t["header"], col(profile, "quote"))
                          .strip("「」“”\"' "),
                "retrieval": (row_get(cells, t["header"], col(profile, "retrieval"))
                              if row_has(t["header"], col(profile, "retrieval")) else ""),
            })
    return rows, p


def step_claim(step_dir, profile: dict) -> str:
    parts = [Path(step_dir).name]
    p = role_path(step_dir, profile, "source")
    if p:
        parts.extend(read_text(p).splitlines()[:5])
    card = Path(step_dir) / "路由卡.md"
    if card.is_file():
        ct = read_text(card)
        for m in re.finditer(r"\|\s*(动作|判据行|产出)\s*\|\s*([^|]+)\|", ct):
            parts.append(m.group(2))
    return " ".join(parts)


def _hit(quote: str, lines: list[str], ranges: list[tuple[int, int]]) -> bool:
    for a, b in ranges:
        seg = "\n".join(lines[a - 1:b])
        if quote in seg or normalize(quote) in normalize(seg):
            return True
    return False


def 真查_run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    out: list[dict] = []
    rows, src = read_evidence(step_dir, profile)
    if src is None:
        return [finding(step, 真查_NAME, "missing_evidence", "缺 source 件", severity=FAIL)]
    if not rows:
        return [finding(step, 真查_NAME, "no_read_rows", "读据表无行",
                        file=src.name, severity=FAIL)]

    claim = step_claim(step_dir, profile)

    for r in rows:
        path_text, quote = r["path"], r["quote"]
        if quote in ("无", "—", "") and r["retrieval"].strip():
            continue

        p = resolve_file(path_text, [Path(step_dir)])
        if not p:
            out.append(finding(step, 真查_NAME, "file_not_found",
                               f"文件找不到：{path_text}",
                               file=src.name, line=r["line"], severity=FAIL))
            continue

        ranges = parse_ranges(r["spec"])
        if not ranges:
            out.append(finding(step, 真查_NAME, "bad_range",
                               f"行号不可解析：{r['spec']}",
                               file=src.name, line=r["line"], severity=FAIL))
            continue

        snap = snapshot_for(p, r["fp"], step_dir)
        if not 真查_FP_RE.match(r["fp"]):
            out.append(finding(step, 真查_NAME, "bad_fp",
                               f"指纹不合八位：{r['fp'] or '空'}",
                               file=src.name, line=r["line"], severity=FAIL))
        else:
            actual = sha8(p)
            if actual.lower() != r["fp"].lower() and not snap:
                out.append(finding(step, 真查_NAME, "fp_mismatch",
                                   f"指纹不符：记录 {r['fp']}，实际 {actual}",
                                   file=src.name, line=r["line"], severity=FAIL))

        src_lines = read_text(snap or p).splitlines()
        if not _hit(quote, src_lines, ranges):
            import 检测补位
            cand = 检测补位.quote_shift_candidate(quote, src_lines, ranges)
            tail = f"；平移候选：{cand}" if cand else ""
            out.append(finding(step, 真查_NAME, "quote_not_in_range",
                               f"引句不在标称行段：{quote[:36]}{tail}",
                               file=src.name, line=r["line"], severity=FAIL))

        if quote and len(quote) >= 6 and not (bigrams(quote) & bigrams(claim)):
            # 词面重合只是提示，不作判据：主笔可以反向凑词，凑词不等于引句贴题。
            out.append(finding(step, 真查_NAME, "quote_irrelevant",
                               f"引句与步骤无词面承接，供人核：{quote[:36]}",
                               file=src.name, line=r["line"], severity=WARN))

    if ctx.get("run09", True):
        cmd = [sys.executable,
               str(ROOT / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"),
               "读据核对", str(src)]
        snap = ctx.get("snapshot_dir")
        if snap:
            cmd += ["--snapshot-dir", str(snap)]
        if (ctx.get("profile") or {}).get("read_id_required"):
            cmd += ["--task-root", str(ctx.get("task_root") or ""), "--require-read-id"]
        r = run_process(cmd, timeout=120)
        if r.returncode != 0:
            tail = [x for x in (r.stdout or "").strip().splitlines() if x][-3:]
            out.append(finding(step, 真查_NAME, "check09",
                               f"证据核对 读据核对 退出 {r.returncode}：{' / '.join(tail)}",
                               file=src.name, severity=FAIL))

    return out


def uniqueness(steps: list[Path], profile: dict | None = None) -> list[dict]:
    """引句全批唯一。同一条款管多步的，须引不同句子或写指针，不得重抄。"""
    profile = profile or load_profile()
    seen: dict[tuple, list[tuple[str, int]]] = {}
    for s in steps:
        rows, _ = read_evidence(s, profile)
        for r in rows:
            q = normalize(r["quote"])
            if not q or q in ("无", "—"):
                continue
            key = (q, normalize(r["spec"]), r["path"].strip())
            seen.setdefault(key, []).append((Path(s).name, r["line"]))

    out: list[dict] = []
    for key, uses in seen.items():
        names = {u[0] for u in uses}
        if len(names) < 2:
            continue
        for st, ln in uses:
            out.append(finding(st, 真查_NAME, "evidence_reused",
                               f"同一引句被 {len(names)} 步复用，供人核：{key[0][:36]}",
                               line=ln, severity=WARN))
    return out


def 真查_main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 真查 <步目录> [--snapshot-dir DIR] [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    ctx = {"run09": True, "mode": "legacy", "profile": profile}
    if "--snapshot-dir" in sys.argv:
        i = sys.argv.index("--snapshot-dir")
        ctx["snapshot_dir"] = sys.argv[i + 1]
    fs = 真查_run(sys.argv[1], ctx)
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


# -------------------------------------------------------- -------- 咬查

咬查_NAME = "咬查"
咬查_FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")


def _locations(step_dir, profile, role: str) -> list[tuple[int, str]]:
    colname = {
        "source": col(profile, "claim"),
        "plan": col(profile, "plan_output"),
        "result": col(profile, "result_output"),
        "display": col(profile, "display_target"),
    }.get(role)
    if not colname:
        return []
    p = role_path(step_dir, profile, role)
    if not p:
        return []
    t = find_table(parse_tables(read_text(p)), colname)
    if not t:
        return []
    out = []
    for ln, cells in t["rows"]:
        v = row_get(cells, t["header"], colname)
        if v and v not in SKIP_WORDS:
            out.append((ln, v))
    return out


def _keys(step_dir, vals, task_root, base_file=None) -> dict[str, str]:
    out = {}
    for _, v in vals:
        loc = resolve_location(v, step_dir, task_root, base_file=base_file)
        if loc:
            out[str(loc["path"].resolve())] = v
    return out


def 咬查_run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    task_root = ctx.get("task_root") or find_task_root(step_dir)
    out: list[dict] = []

    d_src = role_path(step_dir, profile, "source")
    d_plan = role_path(step_dir, profile, "plan")
    d_res = role_path(step_dir, profile, "result")
    d_aud = role_path(step_dir, profile, "audit")
    d_disp = role_path(step_dir, profile, "display")
    d_rec = role_path(step_dir, profile, "record")

    k_src = _keys(step_dir, _locations(step_dir, profile, "source"),
                  task_root, base_file=d_src)
    k_plan = _keys(step_dir, _locations(step_dir, profile, "plan"), task_root)
    k_res = _keys(step_dir, _locations(step_dir, profile, "result"), task_root)

    if k_plan and k_res:
        for key, raw in k_plan.items():
            if key not in k_res:
                out.append(finding(step, 咬查_NAME, "plan_result_mismatch",
                                   f"计划产出未在结果记录出现：{raw}",
                                   file=d_plan.name if d_plan else None,
                                   severity=FAIL))
    if k_src and k_res and not (set(k_src) & set(k_res)):
        out.append(finding(step, 咬查_NAME, "evidence_output_mismatch",
                           "源证落实落点与结果产出落点无交集",
                           file=d_src.name if d_src else None, severity=FAIL))
    if d_plan and d_res and mtime_dt(d_plan) > mtime_dt(d_res):
        out.append(finding(step, 咬查_NAME, "plan_after_result",
                           "计划件晚于结果件，按事后补",
                           file=d_plan.name, severity=FAIL))

    timing = profile.get("timing", {})
    min_seconds = timing.get("min_step_seconds", 60)
    tolerance = timing.get("mtime_tolerance_minutes", 10) * 60

    if ctx.get("mode") == "strict" and not (ctx.get("profile") or {}).get("pilot") and d_src and d_res:
        t_src, t_res = mtime_dt(d_src), mtime_dt(d_res)
        if (t_res - t_src).total_seconds() < min_seconds:
            out.append(finding(step, 咬查_NAME, "too_fast",
                               f"源证到迹证只隔 {(t_res - t_src).total_seconds():.0f} 秒",
                               file=d_res.name, severity=FAIL))
        artifacts = {str(p.resolve()) for p in
                     (d_src, d_plan, d_res, d_aud, d_disp, d_rec) if p}
        for key in set(k_plan) | set(k_res):
            if key in artifacts:
                continue
            # 读者回执与审查回执是人的/代理的回执，不是生产件；回执时刻不按源到果的次序判。
            if "读者回执" in Path(key).name or "审查回执" in Path(key).name:
                continue
            tp = mtime_dt(key)
            if not (t_src - timedelta(seconds=2) <= tp <= t_res + timedelta(seconds=2)):
                out.append(finding(step, 咬查_NAME, "mtime_order",
                                   f"产出时间不在源证与迹证之间：{Path(key).name}",
                                   file=d_res.name, severity=FAIL))
        for p in (d_aud, d_disp, d_rec):
            if p and mtime_dt(p) < t_res - timedelta(seconds=2):
                out.append(finding(step, 咬查_NAME, "mtime_order",
                                   f"{p.name} 早于结果记录",
                                   file=p.name, severity=FAIL))

    if d_res:
        text_res = read_text(d_res)
        start, end = parse_start_end(text_res)
        t_res = mtime_dt(d_res)
        ds = to_datetime(start[0], start[1], fallback=t_res) if start else None
        de = to_datetime(end[0], end[1], fallback=t_res) if end else None
        if ds and de:
            if ds >= de:
                out.append(finding(step, 咬查_NAME, "time_reversed",
                                   f"起止时间倒置：{start} 至 {end}",
                                   file=d_res.name, severity=FAIL))
            if (ctx.get("mode") == "strict" and not profile.get("pilot")
                    and "修订" not in text_res
                    and abs((ds - t_res).total_seconds()) > tolerance):
                out.append(finding(step, 咬查_NAME, "time_mtime_gap",
                                   f"记录开始 {start[1]} 与文件时间 {t_res:%H:%M} 相差超过 {tolerance // 60} 分钟",
                                   file=d_res.name, severity=FAIL))
        elif ctx.get("mode") == "strict" and not profile.get("pilot"):
            out.append(finding(step, 咬查_NAME, "no_timestamp",
                               "结果记录缺起止时间", file=d_res.name, severity=FAIL))

    if d_disp:
        target_col = col(profile, "display_target")
        fp_col = col(profile, "display_fp")
        t = find_table(parse_tables(read_text(d_disp)), target_col, fp_col)
        if t:
            for ln, cells in t["rows"]:
                v = row_get(cells, t["header"], target_col)
                fp = row_get(cells, t["header"], fp_col).strip()
                if fp in ("不适用", ""):
                    continue
                if not 咬查_FP_RE.match(fp):
                    out.append(finding(step, 咬查_NAME, "bad_fp",
                                       f"指纹非八位：{fp}",
                                       file=d_disp.name, line=ln, severity=FAIL))
                    continue
                loc = resolve_location(v, step_dir, task_root)
                if not loc:
                    out.append(finding(step, 咬查_NAME, "fp_target_missing",
                                       f"指纹所指落点打不开：{v}",
                                       file=d_disp.name, line=ln, severity=FAIL))
                    continue
                actual = sha8(loc["path"])
                if actual.lower() != fp.lower() and not snapshot_for(
                        loc["path"], fp, step_dir):
                    out.append(finding(step, 咬查_NAME, "fp_mismatch",
                                       f"指纹不符：记录 {fp}，实际 {actual}",
                                       file=d_disp.name, line=ln, severity=FAIL))

    if d_rec:
        id_col = col(profile, "record_step")
        t = find_table(parse_tables(read_text(d_rec)), id_col)
        if t and t["rows"]:
            sid = row_get(t["rows"][0][1], t["header"], id_col).strip()
            if sid and sid != step:
                out.append(finding(step, 咬查_NAME, "step_id_mismatch",
                                   f"记录步号 {sid} 与目录 {step} 不符",
                                   file=d_rec.name, severity=FAIL))

    return out


def 咬查_main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 咬查 <步目录> [--strict] [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    ctx = {"mode": "strict" if "--strict" in sys.argv else "legacy",
           "profile": profile}
    fs = 咬查_run(sys.argv[1], ctx)
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


# -------------------------------------------------------- -------- 落查

落查_NAME = "落查"
落查_FP_RE = re.compile(r"^[0-9a-fA-F]{8}$")
CLAUSE_RE = re.compile(r"(^\d{2}\s*号|\d{2}\s*号\s*[§\d]|§|ISO|GB)")


def looks_location(v: str) -> bool:
    return bool(re.search(
        r"(\.md\b|/|\\|D-1-|展示件|入口文件|临时|第[一二三四五六七八九十]+[节章]|第\d+关)",
        v,
    ))


def is_clause_ref(v: str) -> bool:
    return bool(CLAUSE_RE.search(v))


def _parts(v: str) -> list[str]:
    if SEC_RE.match(v):
        return [v]
    return [x.strip() for x in re.split(r"[、，;；]", v) if x.strip()]


def _specs(profile):
    return [
        ("source", col(profile, "claim"), True),
        ("plan", col(profile, "plan_output"), False),
        ("result", col(profile, "result_output"), False),
        ("display", col(profile, "display_target"), False),
    ]


def 落查_run(step_dir, ctx: dict) -> list[dict]:
    step = Path(step_dir).name
    profile = ctx.get("profile") or load_profile()
    task_root = ctx.get("task_root") or find_task_root(step_dir)
    out: list[dict] = []
    d_src = role_path(step_dir, profile, "source")

    for role, colname, base_source in _specs(profile):
        p = role_path(step_dir, profile, role)
        if not p:
            continue
        t = find_table(parse_tables(read_text(p)), colname)
        if not t:
            continue
        for ln, cells in t["rows"]:
            raw = row_get(cells, t["header"], colname)
            if not raw or raw in SKIP_WORDS:
                continue
            for v in _parts(raw):
                if v in SKIP_WORDS or is_clause_ref(v) or not looks_location(v):
                    continue
                loc = resolve_location(
                    v, step_dir, task_root,
                    base_file=(d_src if base_source else None),
                )
                if not loc:
                    out.append(finding(
                        step, 落查_NAME, "location_not_found",
                        f"落点打不开：{v}", file=p.name, line=ln,
                        severity=FAIL,
                    ))

    d_disp = role_path(step_dir, profile, "display")
    if d_disp:
        target_col = col(profile, "display_target")
        fp_col = col(profile, "display_fp")
        t = find_table(parse_tables(read_text(d_disp)), target_col, fp_col)
        if t:
            for ln, cells in t["rows"]:
                v = row_get(cells, t["header"], target_col)
                fp = row_get(cells, t["header"], fp_col).strip()
                if fp in ("不适用", ""):
                    continue
                if not 落查_FP_RE.match(fp):
                    out.append(finding(
                        step, 落查_NAME, "bad_fp", f"指纹非八位：{fp}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))
                    continue
                loc = resolve_location(v, step_dir, task_root)
                if not loc:
                    out.append(finding(
                        step, 落查_NAME, "fp_target_missing",
                        f"指纹所指落点打不开：{v}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))
                    continue
                actual = sha8(loc["path"])
                if actual.lower() != fp.lower() and not snapshot_for(
                        loc["path"], fp, step_dir):
                    out.append(finding(
                        step, 落查_NAME, "fp_mismatch",
                        f"指纹不符：记录 {fp}，实际 {actual}",
                        file=d_disp.name, line=ln, severity=FAIL,
                    ))

    if ctx.get("mode") == "strict" and not ctx.get("ledger_exists"):
        out.append(finding(step, 落查_NAME, "no_ledger", "无运行台账（门禁会拦）",
                           severity=WARN))

    return out


def 落查_main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 落查 <步目录> [--strict] [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    ctx = {"mode": "strict" if "--strict" in sys.argv else "legacy",
           "profile": profile}
    fs = 落查_run(sys.argv[1], ctx)
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0


# -------------------------------------------------------- -------- 异查

异查_NAME = "异查"


def _sig_lines(path) -> set[str]:
    out = set()
    for line in read_text(path).splitlines():
        s = line.strip()
        if not s or set(s) <= set("|-: "):
            continue
        s = re.sub(r"\d{4}-\d{2}-\d{2}", "", s)
        s = re.sub(r"\d+\.\d+", "", s)
        s = re.sub(r"\s+", "", s)
        out.add(s)
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _quotes(step_dir, profile) -> list[str]:
    p = role_path(step_dir, profile, "source")
    if not p:
        return []
    t = find_table(
        parse_tables(read_text(p)),
        col(profile, "file"), col(profile, "quote"),
    )
    if not t:
        return []
    out = []
    for _, cells in t["rows"]:
        q = row_get(cells, t["header"], col(profile, "quote")).strip("「」“”\"' ")
        if q and q not in ("无", "—"):
            out.append(normalize(q))
    return out


def 异查_run_batch(steps: list[Path], ctx: dict) -> list[dict]:
    profile = ctx.get("profile") or load_profile()
    th = profile.get("thresholds", {})
    sim_line = th.get("similarity", 0.8)
    quote_div = th.get("quote_diversity", 0.5)
    time_coll = th.get("time_collision", 0.3)
    out: list[dict] = []

    for role in profile.get("artifacts", {}):
        sigs = {}
        for s in steps:
            p = role_path(s, profile, role)
            if p:
                sigs[Path(s).name] = _sig_lines(p)
        names = list(sigs)
        pairs = 0
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                r = _jaccard(sigs[names[i]], sigs[names[j]])
                if r >= sim_line:
                    pairs += 1
                    if pairs <= 10:
                        out.append(finding(
                            names[i], 异查_NAME, "similar_pair",
                            f"{role} 件 {names[i]} 与 {names[j]} 相似度 {r:.2f}",
                            severity=FAIL,
                        ))
        if pairs > 10:
            out.append(finding(
                "-", 异查_NAME, "similar_many",
                f"{role} 件相似对共 {pairs} 对（仅列前 10）",
                severity=FAIL,
            ))

    quotes = []
    for s in steps:
        quotes.extend(_quotes(s, profile))
    if len(quotes) >= 3:
        ratio = len(set(quotes)) / len(quotes)
        if ratio < quote_div:
            out.append(finding(
                "-", 异查_NAME, "quote_diversity",
                f"引句多样性 {ratio:.2f}（{len(set(quotes))}/{len(quotes)}）",
                severity=FAIL,
            ))

    times = []
    for s in steps:
        p = role_path(s, profile, "result")
        if not p:
            continue
        m = re.search(r"开始\s*([^\n；;]+)", read_text(p))
        if m:
            times.append(m.group(1).strip())
    if len(times) >= 3:
        top, n = Counter(times).most_common(1)[0]
        if n / len(times) > time_coll:
            out.append(finding(
                "-", 异查_NAME, "timestamp_collision",
                f"{n}/{len(times)} 步起止时间相同：{top}",
                severity=FAIL,
            ))

    return out


def 异查_run(step_dir, ctx: dict) -> list[dict]:
    profile = ctx.get("profile") or load_profile()
    step = Path(step_dir).name
    th = profile.get("thresholds", {})
    spec_min = th.get("specificity", 3)
    out: list[dict] = []
    for role in ("source", "plan"):
        p = role_path(step_dir, profile, role)
        if not p:
            continue
        text = read_text(p)
        markers = sum([
            step in text,
            bool(re.search(r"\.md\b", text)),
            bool(re.search(r"\b\d{2,4}\b", re.sub(re.escape(step), "", text))),
            bool(re.search(r"[0-9a-f]{8}", text)),
            bool(re.search(r"第[一二三四五六七八九十]+[节章]", text)),
            bool(re.search(r"[一-鿿]{8,}", text)),
        ])
        if markers < spec_min:
            out.append(finding(
                step, 异查_NAME, "low_specificity",
                f"{role} 件步特有信息 {markers}/6",
                file=p.name, severity=WARN,
            ))
    return out


def 异查_main() -> int:
    ensure_utf8()
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 异查 <批次根目录> [--profile 档型]")
        return 2
    profile = load_profile(sys.argv[sys.argv.index("--profile") + 1]
                           if "--profile" in sys.argv else None)
    root = Path(sys.argv[1])
    glob = profile["steps"]["discover"]
    steps = sorted({p.parent for p in root.rglob(glob)})
    ctx = {"profile": profile}
    fs = 异查_run_batch(steps, ctx) + [x for s in steps for x in 异查_run(s, ctx)]
    for f in fs:
        print(f"[{f['severity']}] {f['rule']}：{f['detail']}")
    print(f"合计 {len(fs)} 条")
    return 1 if any(f["severity"] == FAIL for f in fs) else 0

CHECKS = {
    "齐查": 齐查_main, "真查": 真查_main, "咬查": 咬查_main,
    "异查": 异查_main, "落查": 落查_main,
}


PLACEHOLDER = re.compile(r"(待填|待补|TBD|TODO|占位)")


def _main_生成说明核对() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) < 2:
        print("用法：python 04-五查总跑.py 生成说明核对 <步目录或生成说明.md>")
        return 2
    target = Path(sys.argv[1])
    if target.is_dir():
        cands = [target / "生成说明.md"] + list(target.rglob("生成说明.md"))
        path = next((p for p in cands if p.is_file()), None)
    else:
        path = target if target.is_file() else None
    if path is None:
        print("FAIL 缺生成说明.md")
        return 1
    text = read_text(path)
    tables = parse_tables(text)
    good = None
    for t in tables:
        hdr = t["header"]
        if all(any(k in h for h in hdr) for k in ("产出位置", "依据来源", "落实方式")):
            good = t
            break
    fails = []
    if good is None:
        fails.append("缺生成说明表（表头须含 产出位置、依据来源、落实方式）")
    else:
        hdr = good["header"]
        rows = [c for _, c in good["rows"] if any(x.strip() for x in c)]
        if not rows:
            fails.append("生成说明表没有行")
        for ln, cells in good["rows"]:
            if not any(x.strip() for x in cells):
                continue
            joined = " ".join(cells)
            if PLACEHOLDER.search(joined):
                fails.append(f"第 {ln} 行含占位文字")
            pos = cells[0].strip() if cells else ""
            source = " ".join(cells[1:4])
            if not pos:
                fails.append(f"第 {ln} 行缺产出位置")
            if not source.strip():
                fails.append(f"第 {ln} 行缺依据来源或落实方式")
            elif not re.search(r"(\d|§|模板|范例|条款)", source):
                fails.append(f"第 {ln} 行依据来源无可核指向")
    for f in fails:
        print("FAIL " + f)
    if fails:
        return 1
    print("PASS 生成说明核对通过")
    return 0





def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "总跑": _main_五查总跑,
        "齐查": (_main_五查总跑, "prefix"),
        "真查": (_main_五查总跑, "prefix"),
        "咬查": (_main_五查总跑, "prefix"),
        "异查": (_main_五查总跑, "prefix"),
        "落查": (_main_五查总跑, "prefix"),
        "生成说明核对": _main_生成说明核对,
    }
    return dispatch_main("用法：04-五查总跑.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
