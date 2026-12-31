#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检测补位：批三新增的机械检测与候选。

只报机械事实与候选，不作语义结论；语义项仍归独立审查子代理。
本模块由 05-证据核对、08-审查抽检、09-收口维护、03-收工检查 与
04-五查总跑 共用；按需导入 公共底座 与 表格回填 以免循环依赖。
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from 脚本底座 import ROOT, parse_tables, read_jsonl, read_text, sha8, split_cells
from 路径登记 import path_of
import 相似比对

REPO = ROOT
RULES_DIR = REPO / "00-文档编制工具" / "05-实现方案" / "20-判据资料" / "03-规则集"
GUIDE = path_of("excerpts.guide_6_1")

# 指向前文件：00 号指南与 05 号模型按文件名在实现方案外查存在，不写正本路径字面
_DOC_TARGETS = {
    "00": path_of("design.guide").name,
    "05": path_of("design.model").name,
}


def _doc_target_path(nn: str) -> Path | None:
    name = _DOC_TARGETS.get(nn)
    if not name:
        return None
    base = REPO / "00-文档编制工具"
    if not base.is_dir():
        return None
    hits = sorted(base.rglob(name))
    return hits[0] if hits else None


def _design_target_path(nn: str) -> Path | None:
    """概要设计指针：总纲 00 号与各类型分册均按文件号在类型概要设计目录下查存在。"""
    base = path_of("design.types_dir")
    if not base.is_dir():
        return None
    hits = sorted(base.glob(f"{nn}-*概要设计.md"))
    return hits[0] if hits else None
_RULE_NUM_RE = re.compile(r"(?<![0-9\-])(\d{2})\s*号(规则集|规则|步骤|作业指南|概要设计|模型|手册)?")
_PATH_RE = re.compile(r"(?:00-文档编制工具|20-判据资料|10-运行程序|30-回归测试)/[^\s`）)]+")

DEFAULT_FUZZY_THRESHOLD = 0.85
PROCESS_NAMES = ("研读记录", "生成说明", "审查拆分方案", "审查台账", "修改处置表",
                 "执行单回执", "路由卡", "停点卡", "停点议单", "停点动作清单", "形式关回执")


def _dt(s) -> datetime | None:
    text = str(s or "").strip().replace("T", " ")
    text = text[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _json(path: Path) -> dict:
    try:
        return json.loads(read_text(path))
    except Exception:
        return {}


def _tables(path_or_text) -> list[dict]:
    if isinstance(path_or_text, Path):
        text = read_text(path_or_text) if path_or_text.is_file() else ""
    else:
        text = str(path_or_text)
    return parse_tables(text)


def _table_with(tables: list[dict], *names: str):
    for t in tables:
        hdr = "".join(t["header"])
        if all(n in hdr for n in names):
            return t
    return None


def _cell(cells: list[str], header: list[str], name: str) -> str:
    for i, h in enumerate(header):
        if name in h:
            return cells[i].strip() if i < len(cells) else ""
    return ""


def _table_dicts(tbl: dict) -> list[dict]:
    out = []
    for _, cells in tbl["rows"]:
        if not any(str(c).strip() for c in cells):
            continue
        out.append({h: (cells[i].strip() if i < len(cells) else "")
                    for i, h in enumerate(tbl["header"])})
    return out


def _entry_file(root: Path) -> Path | None:
    for cand in (root / "入口文件.md", root / "10-入口" / "00-入口文件.md",
                 root / "10-入口" / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def _events(root: Path) -> list[dict]:
    return read_jsonl(root / "取证事件.jsonl")


def _step_of_event(rec: dict) -> str:
    return str(rec.get("step") or "").strip()


# ---------------------------------------------------------------- 时序核对（4.0）

_MGMT_FILES = ("入口文件.md", "00-入口文件.md")


def _is_mgmt_event(e: dict) -> bool:
    """入口文件属管理件，随批次开关与刷新改写，不计入本步开始与发布时序。"""
    name = str(e.get("file") or e.get("document") or "").replace("\\", "/").rsplit("/", 1)[-1]
    return name in _MGMT_FILES


def timing_problems(root: Path, step: str, now: datetime | None = None,
                    tolerance_seconds: int = 60) -> list[str]:
    """模型 4.0 时序：取引先于写入与发布；开始不早于首条取引；未来时间即红。"""
    root = Path(root)
    step = str(step)
    now = now or datetime.now()
    problems: list[str] = []
    evs = [e for e in _events(root) if _step_of_event(e) == step and e.get("ts")
           and not _is_mgmt_event(e)]
    timed: list[tuple[datetime, dict]] = []
    for e in evs:
        t = _dt(e.get("ts"))
        if t:
            timed.append((t, e))
    if not timed:
        return problems
    tol = timedelta(seconds=tolerance_seconds)
    for t, e in timed:
        if t > now + tol:
            problems.append(f"未来时间：{e.get('event')} {e.get('file') or e.get('document') or ''} "
                            f"{t:%Y-%m-%d %H:%M}，现在 {now:%Y-%m-%d %H:%M}")
    reads = sorted(t for t, e in timed if e.get("event") == "read")
    writes = sorted(((t, e) for t, e in timed if e.get("event") == "write"),
                    key=lambda x: x[0])
    pubs = sorted(((t, e) for t, e in timed if e.get("event") == "publish"),
                  key=lambda x: x[0])
    if (writes or pubs) and not reads:
        problems.append("缺取引：本步有写入或发布，取证日志无读事件")
        return problems
    if reads:
        first_read = reads[0]
        first_any = min(t for t, _ in timed)
        if first_any < first_read:
            early = next(e for t, e in timed if t == first_any)
            problems.append(f"开始早于首条取引：{early.get('event')} {first_any:%H:%M:%S} "
                            f"早于首条读 {first_read:%H:%M:%S}")
        for t, e in writes:
            if t < first_read:
                problems.append(f"取引晚于写入：{e.get('file') or ''} 写于 {t:%H:%M:%S}，"
                                f"首条读 {first_read:%H:%M:%S}")
                break
        for t, e in pubs:
            if t < first_read:
                problems.append(f"取引晚于发布：{e.get('document') or e.get('file') or ''} "
                                f"发布于 {t:%H:%M:%S}，首条读 {first_read:%H:%M:%S}")
                break
        # 发布事件引用的 read_id 要早于发布
        read_by_id = {}
        for t, e in timed:
            if e.get("event") == "read" and e.get("read_id"):
                read_by_id[str(e["read_id"])] = t
        for t, e in pubs:
            basis = e.get("read_basis") or {}
            ids = basis.get("read_ids") if isinstance(basis, dict) else None
            if not ids and e.get("read_id"):
                ids = [e.get("read_id")]
            for rid in ids or []:
                rt = read_by_id.get(str(rid))
                if rt and rt > t:
                    problems.append(f"发布早于所依据读事件：{rid} "
                                    f"{rt:%H:%M:%S} > {t:%H:%M:%S}")
                    break
    return problems


# ---------------------------------------------------------------- 入口登记三处对账

def _entry_rows(entry_text: str) -> list[tuple[str, str]]:
    """取入口文件阶段产出登记表：返回 [(路径, 指纹)]。"""
    out: list[tuple[str, str]] = []
    tables = parse_tables(entry_text)
    tbl = _table_with(tables, "阶段", "文件", "路径", "指纹")
    if tbl is None:
        return out
    for _, cells in tbl["rows"]:
        path = _cell(cells, tbl["header"], "路径")
        fp = _cell(cells, tbl["header"], "指纹")
        if path:
            out.append((path, fp))
    return out


def entry_three_place_problems(root: Path, step: str | None = None) -> list[str]:
    """入口登记、自动取证日志与实际文件的件名、路径与指纹对账。"""
    root = Path(root)
    entry = _entry_file(root)
    if entry is None:
        return []
    rows = _entry_rows(read_text(entry))
    if not rows:
        return []
    problems: list[str] = []
    evs = _events(root)
    for rel, fp in rows:
        rel_norm = rel.replace("\\", "/")
        p = root / rel_norm
        if not p.is_file() and (root / "临时" / rel_norm).is_file():
            p = root / "临时" / rel_norm
        if not p.is_file():
            problems.append(f"入口登记件不在：{rel_norm}")
            continue
        cur = sha8(p)
        if fp and cur != fp:
            problems.append(f"入口登记指纹不符：{rel_norm}（登记 {fp}，现行 {cur}）")
        hit_ev = False
        for e in evs:
            if e.get("event") not in ("write", "publish"):
                continue
            f = str(e.get("file") or e.get("document") or "").replace("\\", "/")
            if (f == rel_norm or f.endswith("/" + rel_norm)
                    or f.endswith(rel_norm.split("/")[-1])):
                if str(e.get("fp") or "") == (fp or cur):
                    hit_ev = True
                    break
        if not hit_ev:
            problems.append(f"入口登记项无同指纹取证写入或发布事件：{rel_norm}")
    return problems


# ---------------------------------------------------------------- 临时目录与展示件清单

def _formal_docs(step_dir: Path) -> list[Path]:
    out = []
    for p in sorted(Path(step_dir).glob("*.md")):
        if p.name.startswith("D-"):
            continue
        if p.name in PROCESS_NAMES or p.name.startswith(("研读记录", "审查拆分方案", "审查台账", "修改处置表")):
            continue
        if "回执" in p.name or "代理报告" in p.name:
            continue
        out.append(p)
    return out


def temp_display_problems(root: Path, step_dir: Path | None = None) -> list[str]:
    """临时目录纳入追踪；展示件清单与实交文档对得上。"""
    root = Path(root)
    problems: list[str] = []
    temp = root / "临时"
    if temp.is_dir():
        files = [p for p in temp.rglob("*") if p.is_file()]
        if files:
            texts = []
            for p in sorted(root.rglob("交付说明.md")) + sorted(root.rglob("入口文件.md")) + sorted(root.rglob("00-入口文件.md")):
                texts.append(read_text(p))
            joined = "\n".join(texts)
            if "临时" not in joined:
                problems.append(f"临时目录未纳入追踪：临时/ 下 {len(files)} 件，入口文件与交付说明未记")
    entry = _entry_file(root)
    if entry is None:
        return problems
    rows = _entry_rows(read_text(entry))
    if not rows:
        return problems
    listed = {rel.replace("\\", "/") for rel, _ in rows}
    for rel, fp in rows:
        rel_norm = rel.replace("\\", "/")
        p = root / rel_norm
        if not p.is_file():
            problems.append(f"展示件清单指向的文件不在：{rel_norm}")
            continue
        if fp and sha8(p) != fp:
            problems.append(f"展示件清单指纹与实交不符：{rel_norm}")
    # 实际正式产出须在展示件清单内
    step_dirs = [step_dir] if step_dir else [p for p in root.iterdir()
                                             if p.is_dir() and re.fullmatch(r"[1-7]", p.name)]
    for sd in step_dirs:
        if not sd or not sd.is_dir():
            continue
        for p in _formal_docs(sd):
            rel = p.relative_to(root).as_posix()
            if rel not in listed and not any(rel.endswith("/" + x) or x.endswith("/" + rel) for x in listed):
                problems.append(f"展示件清单缺实交文档：{rel}")
    return problems


# ---------------------------------------------------------------- 代理改动受审件

def agent_write_problems(root: Path, step_dir: Path) -> list[str]:
    """审查窗口内不得有对受审文件的写入。」"""
    root = Path(root)
    step_dir = Path(step_dir)
    try:
        import 公共底座
        rows = 公共底座.subagent_ledger_rows(root)
    except Exception:
        rows = []
    step = step_dir.name
    windows: list[tuple[datetime, datetime, str]] = []
    starts: dict[tuple[str, str], tuple[datetime, str]] = {}
    for r in rows:
        try:
            ts = str(r.get("ts") or "")
            t = _dt(ts)
        except Exception:
            t = None
        if not t:
            continue
        raw_tr = str(r.get("task_root") or "").strip()
        if raw_tr:
            try:
                if Path(raw_tr).resolve() != root.resolve():
                    continue
            except Exception:
                pass
        key = (str(r.get("route") or ""), str(r.get("round") or ""))
        if r.get("event") == "start":
            starts[key] = (t, str(r.get("review_class") or ""))
        elif r.get("event") in ("done", "finish") and key in starts:
            windows.append((starts[key][0], t, starts[key][1]))
            starts.pop(key, None)
    if not windows:
        return []
    problems: list[str] = []
    evs = [e for e in _events(root) if e.get("event") == "write" and _step_of_event(e) == step]
    for s, d, cls in windows:
        for e in evs:
            wt = _dt(e.get("ts"))
            if not wt or not (s <= wt <= d):
                continue
            f = str(e.get("file") or "").replace("\\", "/")
            if not f:
                continue
            if f.startswith(f"{step}/") or f.startswith(f"{step}\\"):
                sub = f[len(step) + 1:]
            else:
                sub = f
            if sub.startswith(("审查回执/", "执行单回执/", "临时/", "过程末审核/")):
                continue
            if any(x in sub for x in ("审查回执", "审核回执", "执行单回执", "审查台账", "子代理台账")):
                continue
            problems.append(f"审查窗口内受审文件被改动：{sub} {wt:%H:%M:%S}"
                            f"（{cls or '审查'} {s:%H:%M} 至 {d:%H:%M}）")
    return sorted(set(problems))


# ---------------------------------------------------------------- 回执发现入台账

def _receipt_findings(text: str) -> list[tuple[str, str]]:
    out = []
    for t in parse_tables(text):
        hdr = t["header"]
        if not any("档位" in h for h in hdr):
            continue
        i_no = next((i for i, h in enumerate(hdr) if "编号" in h), -1)
        i_tier = next((i for i, h in enumerate(hdr) if "档位" in h), -1)
        if i_no < 0 or i_tier < 0:
            continue
        for _, cells in t["rows"]:
            no = cells[i_no].strip() if i_no < len(cells) else ""
            tier = cells[i_tier].strip() if i_tier < len(cells) else ""
            if no and not set(no) <= set("-: "):
                out.append((no, tier))
    return out


def ledger_findings_problems(root: Path, step_dir: Path) -> list[str]:
    """回执发现入审查台账；必改项入修改处置表或挂账。"""
    root = Path(root)
    step_dir = Path(step_dir)
    recd = step_dir / "审查回执"
    if not recd.is_dir():
        return []
    receipts = sorted({p for pat in ("*-审核回执.md", "*-审查回执.md") for p in recd.glob(pat)})
    if not receipts:
        return []
    step = step_dir.name
    ledger = [r for r in read_jsonl(root / "审查台账.jsonl")
              if str(r.get("event")) == "review" and str(r.get("step")) == step]
    problems: list[str] = []
    gen_text = ""
    for p in sorted(step_dir.glob("生成说明*.md")):
        gen_text += "\n" + read_text(p)
    entry = _entry_file(root)
    entry_text = read_text(entry) if entry else ""
    seen_ledger = set()
    for rp in receipts:
        text = read_text(rp)
        findings = _receipt_findings(text)
        must = [no for no, tier in findings if "必改" in tier]
        row = next((r for r in ledger if str(r.get("receipt") or "").replace("\\", "/").endswith(rp.name)), None)
        if row is None:
            problems.append(f"回执未入审查台账：{rp.name}")
        else:
            seen_ledger.add(id(row))
            if row.get("must_fix") is not None and str(row.get("must_fix")) != str(len(must)):
                problems.append(f"审查台账 must_fix {row.get('must_fix')} 与回执必改 {len(must)} 不符：{rp.name}")
        route = rp.name.split("-")[0]
        for no in must:
            key = f"{route}-{no}"
            if key not in gen_text and key not in entry_text and no not in gen_text:
                problems.append(f"必改发现未入修改处置表或挂账：{key}（{rp.name}）")
    for r in ledger:
        if id(r) in seen_ledger:
            continue
        rc = str(r.get("receipt") or "")
        if rc and not (root / rc).is_file() and not any(Path(rc).name == p.name for p in receipts):
            problems.append(f"审查台账登记回执不在：{Path(rc).name}")
    return problems


# ---------------------------------------------------------------- claim 挂接

def claim_hang_problems(step_dir: Path, root: Path | None = None) -> list[str]:
    """研读记录 claim 挂接表：claim 标记、read_id 与产出位置挂接。"""
    step_dir = Path(step_dir)
    root = Path(root) if root else step_dir.parent
    notes = sorted(step_dir.glob("研读记录*.md"))
    problems: list[str] = []
    if not notes:
        return ["缺研读记录，claim 挂接无法核"]
    text = "\n".join(read_text(p) for p in notes)
    tbl = None
    for t in parse_tables(text):
        if any("claim" in h.lower() for h in t["header"]) and any("read_id" in h.lower() for h in t["header"]):
            tbl = t
            break
    if tbl is None:
        return ["研读记录缺 claim 挂接表（表头须含 claim 与 read_id）"]
    hdr = tbl["header"]
    read_ids = {str(e.get("read_id")) for e in _events(root)
                if e.get("event") == "read" and e.get("read_id")}
    outputs = [p.stem for p in _formal_docs(step_dir)]
    covered: set[str] = set()
    rows = _table_dicts(tbl)
    if not rows:
        problems.append("claim 挂接表没有数据行")
    for i, d in enumerate(rows, 1):
        cid = next((v for k, v in d.items() if "claim" in k.lower()), "")
        rid_cell = next((v for k, v in d.items() if "read_id" in k.lower()), "")
        loc = next((v for k, v in d.items() if ("产出位置" in k or "所在产出" in k)), "")
        seg = next((v for k, v in d.items() if ("行段" in k or "行号" in k)), "")
        if not cid:
            problems.append(f"claim 挂接第 {i} 行缺 claim 编号")
        if not rid_cell:
            problems.append(f"claim {cid or i} 缺 read_id")
        else:
            rids = [x for x in re.split(r"[；;、,，\s]+", rid_cell) if x]
            for rid in rids:
                if read_ids and rid not in read_ids:
                    problems.append(f"claim {cid or i} 的 read_id 不在取证日志：{rid}")
        if not seg:
            problems.append(f"claim {cid or i} 缺行段")
        if not loc:
            problems.append(f"claim {cid or i} 缺所在产出位置")
        else:
            stem = re.split(r"[·•:：/\s]", loc.strip())[0]
            hit = [o for o in outputs if o == stem or o.startswith(stem) or stem.startswith(o)]
            if outputs and not hit:
                problems.append(f"claim {cid or i} 所指产出不在本步：{loc}")
            else:
                covered.update(hit)
    return problems


# ---------------------------------------------------------------- 引文编号与参考文献同步

def _strip_code_lines(lines: list[str]) -> list[str]:
    out, fenced = [], False
    for l in lines:
        if l.strip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append(l)
    return out


def _ref_section_range(lines: list[str]) -> tuple[int, int] | None:
    start = level = None
    for i, l in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if not m:
            continue
        if start is None:
            if "参考文献" in m.group(2):
                start, level = i, len(m.group(1))
        elif len(m.group(1)) <= level:
            return start, i
    if start is None:
        return None
    return start, len(lines)


def citation_sync_problems(doc: Path) -> list[str]:
    """引文编号与篇末参考文献清单同步。全文没有编号引文时跳过。"""
    doc = Path(doc)
    lines = _strip_code_lines(read_text(doc).splitlines())
    rng = _ref_section_range(lines)
    body_lines = lines[:rng[0]] + lines[rng[1]:] if rng else lines
    cited: set[int] = set()
    for l in body_lines:
        for m in re.finditer(r"\[(\d{1,3})\]", l):
            cited.add(int(m.group(1)))
    if not cited:
        return []
    if not rng:
        return ["有编号引文但缺篇末参考文献清单"]
    ref_nums: set[int] = set()
    for l in lines[rng[0] + 1:rng[1]]:
        if not l.strip():
            continue
        m = re.match(r"^\s*(?:[-*]\s*)?(?:\[(\d{1,3})\]|(\d{1,3})\s*[.、)）])", l)
        if m:
            ref_nums.add(int(m.group(1) or m.group(2)))
            continue
        if l.strip().startswith("|"):
            cells = split_cells(l)
            if cells and set(cells[0]) <= set("-: "):
                continue
            m = re.match(r"^\[?(\d{1,3})\]?$", cells[0].strip()) if cells else None
            if m:
                ref_nums.add(int(m.group(1)))
    problems: list[str] = []
    if not ref_nums:
        problems.append("参考文献清单没有编号条目")
        return problems
    for n in sorted(cited - ref_nums):
        problems.append(f"引文编号无参考文献条目：[{n}]")
    for n in sorted(ref_nums - cited):
        problems.append(f"参考文献条目未被正文引用：[{n}]")
    return problems


# ---------------------------------------------------------------- 相邻文件指针

def pointer_path_problems(doc: Path) -> list[str]:
    """相邻文件指针路径存在性：规则集号、00 号指南与仓内路径。"""
    doc = Path(doc)
    text = "\n".join(_strip_code_lines(read_text(doc).splitlines()))
    problems: list[str] = []
    seen: set[str] = set()
    for m in _RULE_NUM_RE.finditer(text):
        nn, suffix = m.group(1), (m.group(2) or "")
        if suffix == "手册":
            continue
        if suffix in ("步骤", "作业指南"):
            if _doc_target_path("00") is None:
                problems.append(f"指南指针无正本：{nn} 号{suffix}")
            continue
        if suffix == "概要设计":
            if _design_target_path(nn) is None:
                problems.append(f"设计件指针无正本：{nn} 号概要设计")
            continue
        if suffix == "模型":
            if _doc_target_path(nn) is None:
                problems.append(f"设计件指针无正本：{nn} 号模型")
            continue
        if nn in ("01", "02", "03", "04", "05"):
            found = list(RULES_DIR.glob(f"{nn}-规则集-*.md")) if RULES_DIR.is_dir() else []
            if not found and f"num:{nn}" not in seen:
                seen.add(f"num:{nn}")
                problems.append(f"规则集指针无正本：{nn} 号规则集")
        elif nn in _DOC_TARGETS:
            if _doc_target_path(nn) is None and f"num:{nn}" not in seen:
                seen.add(f"num:{nn}")
                problems.append(f"文件指针无正本：{nn} 号")
        elif suffix == "规则集" and f"num:{nn}" not in seen:
            seen.add(f"num:{nn}")
            problems.append(f"规则集指针无正本：{nn} 号规则集")
    for m in _PATH_RE.finditer(text):
        raw = m.group(0).rstrip("。，；、）)")
        if raw in seen:
            continue
        p = REPO / raw
        if p.exists() or (Path(raw).suffix == "" and p.with_suffix(".md").exists()):
            continue
        seen.add(raw)
        problems.append(f"路径指针打不开：{raw}")
    return problems


# ---------------------------------------------------------------- 版本号与题名文首

def title_version_problems(doc: Path) -> list[str]:
    """版本号在题名与文首，两处一致。"""
    doc = Path(doc)
    lines = read_text(doc).splitlines()
    problems: list[str] = []
    title = ""
    for l in lines:
        if l.strip():
            title = l.strip()
            break
    if not title.startswith("# "):
        problems.append("题名不是一级标题")
        title = ""
    tv = re.search(r"[（(]\s*(v?\d+(?:\.\d+)?)\s*[）)]", title) if title else None
    if not tv:
        problems.append("题名缺版本号")
    hv = None
    for l in lines[:10]:
        m = re.search(r"\*\*版本号\*\*\s*[：:]\s*(v?\d+(?:\.\d+)?)", l)
        if m:
            hv = m.group(1)
            break
    if not hv:
        problems.append("文首缺版本号")
    if tv and hv:
        a = tv.group(1).lstrip("v")
        b = hv.lstrip("v")
        if a != b:
            problems.append(f"题名版本号 {tv.group(1)} 与文首版本号 {hv} 不一致")
    return problems


# ---------------------------------------------------------------- 件数与关口三处

def count_gate_problems(root: Path) -> list[str]:
    """件数与关口三处以清单为准：产出件、入口文件与清单三处一致。"""
    root = Path(root)
    entry = _entry_file(root)
    if entry is None:
        return ["缺入口文件，件数与关口三处对账无法核"]
    problems: list[str] = []
    state = _json(root / "批次状态.json")
    text = read_text(entry)
    tables = parse_tables(text)
    # 件数三处：入口文件阶段产出表、执行清单步数、入口文件阶段产出登记阶段数
    stage_tbl = _table_with(tables, "阶段", "交付内容", "存放位置")
    n_stage = len(stage_tbl["rows"]) if stage_tbl is not None else 0
    manifest_steps = None
    mp = str(state.get("manifest") or "").strip()
    if mp:
        mp_path = Path(mp)
        if not mp_path.is_absolute():
            mp_path = root / mp_path
        mdata = _json(mp_path) if mp_path.is_file() else {}
        steps = mdata.get("steps")
        if isinstance(steps, list):
            manifest_steps = len(steps)
    reg_rows = _entry_rows(text)
    reg_stages = set()
    reg_tbl = _table_with(tables, "阶段", "文件", "路径", "指纹")
    if reg_tbl is not None:
        for _, cells in reg_tbl["rows"]:
            st = _cell(cells, reg_tbl["header"], "阶段").strip()
            if st:
                reg_stages.add(st)
    counts = {"入口阶段产出表": n_stage}
    if manifest_steps is not None:
        counts["执行清单步数"] = manifest_steps
    if reg_stages:
        counts["阶段产出登记阶段数"] = len(reg_stages)
    if len(set(counts.values())) > 1:
        problems.append("件数三处不一致：" + "，".join(f"{k} {v}" for k, v in counts.items()))
    # 关口三处：入口文件停点清单、批次状态 stop_set、停点清单件
    stop_set = [str(x) for x in (state.get("stop_set") or []) if str(x).strip()]
    stop_tbl = _table_with(tables, "位置", "停点判定")
    n_stop = 0
    if stop_tbl is not None:
        for _, cells in stop_tbl["rows"]:
            judge = _cell(cells, stop_tbl["header"], "停点判定")
            if "停" in judge:
                n_stop += 1
    stop_file = root / "90-停点清单" / "停点清单.json"
    n_file = None
    if stop_file.is_file():
        fd = _json(stop_file)
        if isinstance(fd.get("rows"), list):
            n_file = len(fd["rows"])
    gate_counts = {"入口停点清单": n_stop}
    if stop_set:
        gate_counts["批次状态 stop_set"] = len(stop_set)
    if n_file is not None:
        gate_counts["停点清单件"] = n_file
    if len(set(gate_counts.values())) > 1:
        problems.append("关口三处不一致：" + "，".join(f"{k} {v}" for k, v in gate_counts.items()))
    # 入口登记件均须在
    missing = [rel for rel, _ in reg_rows if not (root / rel.replace("\\", "/")).is_file()]
    if missing:
        problems.append(f"实交文件少 {len(missing)} 件：" + "、".join(missing[:3]))
    return problems


# ---------------------------------------------------------------- 正本提前改动与提交

def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)


def _git_commits(repo: Path, since: datetime | None = None) -> list[dict]:
    args = ["log", "--format=@@%H|%cI|%s", "--name-only"]
    if since:
        args.append(f"--since={since.strftime('%Y-%m-%d %H:%M:%S')}")
    r = _git(repo, *args)
    if r.returncode != 0:
        return []
    out: list[dict] = []
    cur = None
    for line in (r.stdout or "").splitlines():
        if line.startswith("@@"):
            parts = line[2:].split("|", 2)
            cur = {"sha": parts[0], "ts": _dt(parts[1]) if len(parts) > 1 else None,
                   "subject": parts[2] if len(parts) > 2 else "", "files": []}
            out.append(cur)
        elif line.strip() and cur is not None:
            cur["files"].append(line.strip())
    return out


def commit_early_problems(root: Path, repo: Path | None = None) -> list[str]:
    """正本提前改动；确认前提交或推送。"""
    root = Path(root).resolve()
    repo = Path(repo or REPO).resolve()
    state = _json(root / "批次状态.json")
    if not state:
        return []
    batch_start = None
    for key in ("issued_at",):
        batch_start = _dt(state.get(key))
        if batch_start:
            break
    if not batch_start:
        return []
    confirm_ts = None
    for r in read_jsonl(root / "确认事件.jsonl"):
        if r.get("event") == "confirm" and str(r.get("kind")) in ("acceptance", "final"):
            t = _dt(r.get("ts"))
            if t and (confirm_ts is None or t > confirm_ts):
                confirm_ts = t
    targets: set[str] = set()
    for k, v in (state.get("base_versions") or {}).items():
        try:
            targets.add(Path(k).resolve().relative_to(repo).as_posix())
        except Exception:
            pass
    try:
        import 公共底座
        for p in 公共底座.deliverable_targets({**state, "task_root": str(root)}):
            try:
                targets.add(Path(p).resolve().relative_to(repo).as_posix())
            except Exception:
                pass
    except Exception:
        pass
    evs = [e for e in _events(root) if e.get("event") == "write" and e.get("step")]
    first_write = None
    for e in evs:
        t = _dt(e.get("ts"))
        if t and (first_write is None or t < first_write):
            first_write = t
    rel_root = None
    try:
        rel_root = root.relative_to(repo).as_posix()
    except Exception:
        pass
    problems: list[str] = []
    for c in _git_commits(repo, batch_start - timedelta(days=1)):
        ct = c.get("ts")
        if not ct or ct < batch_start:
            continue
        if confirm_ts and ct > confirm_ts:
            continue
        files = c["files"]
        hit_target = [f for f in files if f in targets]
        hit_root = [f for f in files if rel_root and f.startswith(rel_root + "/")]
        if not hit_target and not hit_root:
            continue
        pushed = bool((_git(repo, "branch", "-r", "--contains", c["sha"]).stdout or "").strip())
        tag = "并已推送" if pushed else ""
        for f in hit_target or hit_root[:1]:
            if confirm_ts:
                problems.append(f"确认前提交：{f} commit {c['sha'][:8]} {ct:%Y-%m-%d %H:%M}{tag}")
            if first_write and ct < first_write and hit_target:
                problems.append(f"正本提前改动：{f} commit {c['sha'][:8]} {ct:%Y-%m-%d %H:%M} 早于本步首写 {first_write:%H:%M}")
    return problems


# ---------------------------------------------------------------- 料单逐行回查

def material_recheck_problems(doc: Path) -> list[str]:
    """2-4 料单逐行回查：每一行料单在回查表中被逐行回查。"""
    doc = Path(doc)
    tables = _tables(doc)
    material = _table_with(tables, "原料名称", "材料位置")
    recheck = _table_with(tables, "回查", "料单位置")
    problems: list[str] = []
    if material is None:
        problems.append("缺料单表（表头须含 原料名称、材料位置）")
    if recheck is None:
        problems.append("缺回查表（表头须含 回查 与 料单位置）")
    if problems:
        return problems
    codes = []
    for d in _table_dicts(material):
        code = d.get("项目编号", "") or next((v for k, v in d.items() if "编号" in k), "")
        if code:
            codes.append(code)
    if not codes:
        problems.append("料单没有数据行")
        return problems
    recheck_text = " ".join(" ".join(str(v) for v in d.values()) for d in _table_dicts(recheck))
    for code in codes:
        if code not in recheck_text:
            problems.append(f"料单行未逐行回查：{code}")
    return problems


# ---------------------------------------------------------------- 4-6 读数回填比对

_READING_KEYS = (
    ("散文段数", "paras"), ("汉字数", "total"), ("句数", "sents"),
    ("段长超过 200 汉字", "p_over200"), ("句中位", "s_med"), ("最长句", "s_max"),
    ("破折号‰", "dash_permille"), ("加粗块每千字", "bold_per_k"),
    ("括号对", "pair"), ("嵌套括号", "nest"), ("括号装内容", "inner_punct"),
    ("元话语命中", "meta"), ("内部证据标注", "internal"),
)


def _num(s) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", str(s or ""))
    return float(m.group(0)) if m else None


def reading_backfill_problems(doc: Path, table: Path) -> list[str]:
    """4-6 读数回填自动比对：改后读数与现行复算一致；变了要有根因。"""
    doc, table = Path(doc), Path(table)
    try:
        import 表格回填 as TB
    except Exception as exc:
        return [f"表格回填导入失败：{exc}"]
    mod = TB.scanner()
    after = mod.measure(str(doc))
    if not after:
        return ["正文没有散文段，复算无读数"]
    counts = TB._scan_counts(mod, str(doc))
    actual = {key: after[key] for _, key in _READING_KEYS}
    actual["单字形式"] = counts.get("单字形式", 0)
    actual["单字扫描"] = counts.get("单字扫描", 0)
    actual["对偶形式"] = counts.get("对偶形式", 0)
    actual["列名形式"] = counts.get("列名形式", 0)
    actual["标题形式"] = counts.get("标题形式", 0)
    actual["数字名"] = counts.get("数字名", 0)
    tables = _tables(table)
    tbl = _table_with(tables, "读数项目", "改后读数")
    if tbl is None:
        return ["定稿与逐段处理表缺读数表"]
    problems: list[str] = []
    for d in _table_dicts(tbl):
        item = d.get("读数项目", "")
        if not item or item == "基线":
            continue
        key = None
        for label, k in _READING_KEYS:
            if item == label:
                key = k
                break
        if key is None:
            for cand in ("单字形式", "单字扫描", "对偶形式", "列名形式", "标题形式", "数字名"):
                if cand in item:
                    key = cand
                    break
        if key is None:
            continue
        shown = _num(d.get("改后读数"))
        if shown is None:
            problems.append(f"改后读数不是数：{item}「{d.get('改后读数', '')}」")
            continue
        exp = actual.get(key)
        if exp is None:
            continue
        if abs(shown - float(exp)) > 0.051:
            problems.append(f"改后读数与复算不符：{item} 表 {shown:g} 复算 {float(exp):g}")
        before = _num(d.get("改前读数"))
        judge = str(d.get("判定结果") or "").strip()
        if before is not None and abs(before - shown) > 1e-9 and judge in ("", "—", "-", "通过", "越线"):
            problems.append(f"读数变了未写根因：{item} {before:g}→{shown:g} 判定结果仅「{judge or '空'}」")
    return problems


# ---------------------------------------------------------------- 引句平移定位与重复句候选

def _norm_quote(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def _whole_sentence(quote: str, source_line: str = "") -> bool:
    q = str(quote or "").strip()
    if not q:
        return True
    if q.startswith("|") and q.endswith("|"):
        return True
    if source_line and _norm_quote(q) == _norm_quote(str(source_line).strip()):
        return True
    return bool(re.search(r"[。！？；：]$", q))


def quote_shift_candidate(quote: str, lines: list[str], ranges: list[tuple[int, int]],
                          threshold: float = DEFAULT_FUZZY_THRESHOLD) -> str:
    """引句不在标称行段时给行号平移候选；精确、空白归一、整句与读据核对同口径。

    返回形如「第 12 行（精确）」的说明；没有候选回空串。只报候选，不改变判定。
    """
    q = str(quote or "").strip()
    if not q or not lines:
        return ""
    claimed: set[int] = set()
    for a, b in ranges or []:
        for ln in range(max(1, a), min(len(lines), b) + 1):
            claimed.add(ln)
    nq = _norm_quote(q)
    # 1 单行精确与空白归一
    for ln, text in enumerate(lines, 1):
        if ln in claimed:
            continue
        if q in text and _whole_sentence(q, text):
            return f"第 {ln} 行（精确）"
    for ln, text in enumerate(lines, 1):
        if ln in claimed:
            continue
        if nq and nq in _norm_quote(text) and _whole_sentence(q, text):
            return f"第 {ln} 行（空白归一）"
    # 2 跨行窗口精确与空白归一（2 至 3 行）
    for width in (2, 3):
        for i in range(0, len(lines) - width + 1):
            if any(ln in claimed for ln in range(i + 1, i + width + 1)):
                continue
            seg = "\n".join(lines[i:i + width])
            if q in seg and _whole_sentence(q, ""):
                return f"第 {i + 1}—{i + width} 行（精确）"
            if nq and nq in _norm_quote(seg) and _whole_sentence(q, ""):
                return f"第 {i + 1}—{i + width} 行（空白归一）"
    if len(q) < 4:
        return ""
    # 3 近似定位：单行部分比、跨行整体比
    best = (0.0, 0, 0)
    for ln, text in enumerate(lines, 1):
        score = 相似比对.partial_ratio(nq, _norm_quote(text))
        if score > best[0]:
            best = (score, ln, ln)
    for width in (2, 3):
        for i in range(0, len(lines) - width + 1):
            seg = _norm_quote("\n".join(lines[i:i + width]))
            score = 相似比对.ratio(nq, seg)
            if score > best[0]:
                best = (score, i + 1, i + width)
    if best[0] >= threshold:
        a, b = best[1], best[2]
        where = f"第 {a} 行" if a == b else f"第 {a}—{b} 行"
        return f"{where}（相似度 {best[0]:.2f}）"
    return ""


def duplicate_sentence_candidates(text_or_path, threshold: float = 0.9,
                                  min_han: int = 8) -> list[dict]:
    """重复句候选：散文句两两比对，完全相同或相似度达阈值即报，只报候选不分档。"""
    s = read_text(text_or_path) if isinstance(text_or_path, Path) and text_or_path.is_file() else (
        read_text(text_or_path) if isinstance(text_or_path, str) and Path(text_or_path).is_file()
        else str(text_or_path))
    sents: list[tuple[int, str]] = []
    fenced = False
    for no, line in enumerate(s.splitlines(), 1):
        t = line.strip()
        if t.startswith("```") or t.startswith("~~~"):
            fenced = not fenced
            continue
        if fenced or not t or t.startswith(("#", "|", ">", "---")):
            continue
        for m in re.finditer(r"[^。！？；!?;]+[。！？；!?;]?", t):
            sent = m.group(0).strip()
            han = len(re.findall(r"[\u4e00-\u9fff]", sent))
            if sent and han >= min_han:
                sents.append((no, sent))
    out: list[dict] = []
    for i in range(len(sents)):
        for j in range(i + 1, len(sents)):
            s1, s2 = sents[i][1], sents[j][1]
            if re.sub(r"\s+", "", s1) == re.sub(r"\s+", "", s2):
                out.append({"line": sents[i][0], "other_line": sents[j][0],
                            "sentence": s1, "other": s2, "ratio": 1.0, "kind": "完全相同"})
                continue
            r = 相似比对.ratio(s1, s2)
            if r >= threshold:
                out.append({"line": sents[i][0], "other_line": sents[j][0],
                            "sentence": s1, "other": s2, "ratio": r, "kind": "近似"})
    return out


# ---------------------------------------------------------------- 回执雷同与空转理由模糊比对

def fuzzy_clusters(values: list[str], threshold: float = DEFAULT_FUZZY_THRESHOLD) -> list[tuple[str, int, float]]:
    """按相似度聚簇，返回 [(代表值, 簇内条数, 占比)]，按条数降序。"""
    n = len(values)
    if not n:
        return []
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            a, b = values[i], values[j]
            if a == b or 相似比对.ratio(a, b) >= threshold:
                union(i, j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    out = []
    for idxs in groups.values():
        rep = values[idxs[0]]
        out.append((rep, len(idxs), len(idxs) / n))
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def _normalize_reason(s: str) -> str:
    s = re.sub(r"[「」『』“”\"'‘’]", "", s)
    s = re.sub(r"\d+", "#", s)
    return re.sub(r"\s+", "", s)


def _receipt_rows(text: str) -> list[list[str]]:
    """取回执发现表的数据行（列含 档位）；没有发现表回空。"""
    out = []
    for t in parse_tables(text):
        hdr = t["header"]
        if not any("档位" in h for h in hdr):
            continue
        for _, cells in t["rows"]:
            if any(str(c).strip() for c in cells):
                out.append([str(c).strip() for c in cells])
    return out


def receipt_similarity_candidates(step_dir: Path, threshold: float = DEFAULT_FUZZY_THRESHOLD) -> list[str]:
    """回执雷同候选：同一批审核回执的发现文字两两模糊比对，只报候选。"""
    step_dir = Path(step_dir)
    recd = step_dir / "审查回执"
    if not recd.is_dir():
        return []
    texts: list[tuple[str, str]] = []
    for p in sorted({q for pat in ("*-审核回执.md", "*-审查回执.md") for q in recd.glob(pat)}):
        txt = read_text(p)
        rows = _receipt_rows(txt)
        if rows:
            lines = ["|".join(cells) for cells in rows]
        else:
            lines = [l for l in txt.splitlines()
                     if l.strip() and not re.match(
                         r"^\s*\|?\s*(类别|轮次|路次|结论|agent_id|被审|审查会话|毒样|读迹覆盖)\s*\|", l)]
        texts.append((p.name, _normalize_reason("\n".join(lines))))
    out = []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i][1], texts[j][1]
            if not a or not b:
                continue
            ratio = 相似比对.ratio(a, b)
            if ratio >= threshold:
                out.append(f"回执雷同候选：{texts[i][0]} 与 {texts[j][0]} 相似度 {ratio:.2f}")
    return out
