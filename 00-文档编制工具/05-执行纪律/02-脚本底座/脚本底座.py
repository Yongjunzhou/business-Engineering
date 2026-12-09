#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""05-执行纪律 共用件。

只做四件事：读表、算哈希、解析路径与章节、记运行台账。
判据不在这里；判据在 00 号通用指南与各查脚本。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
ROOT = TOOL_DIR.parents[1]

FAIL = "FAIL"
WARN = "WARN"

SKIP_WORDS = {"", "—", "-", "无", "不适用", "待复算", "对话", "同上", "空"}

CN_NUM = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def sha8(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def read_text(path) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


def split_cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_tables(text: str) -> list[dict]:
    """把 Markdown 表格解析成 header/rows。rows 每行带原始行号。"""
    blocks: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    for ln, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("|"):
            cur.append((ln, line))
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)

    out = []
    for block in blocks:
        if len(block) < 2:
            continue
        header = split_cells(block[0][1])
        rows = []
        for ln, line in block[1:]:
            cells = split_cells(line)
            if all(set(c) <= set("-: ") for c in cells):
                continue
            rows.append((ln, cells))
        out.append({"header": header, "rows": rows, "line": block[0][0]})
    return out


def has_cols(table: dict, *cols: str) -> bool:
    return all(any(c in h for h in table["header"]) for c in cols)


def find_table(tables: list[dict], *cols: str):
    for t in tables:
        if has_cols(t, *cols):
            return t
    return None


def row_get(row: list[str], header: list[str], name: str, default: str = "") -> str:
    for i, h in enumerate(header):
        if name in h:
            return row[i] if i < len(row) else default
    return default


def row_has(header: list[str], name: str) -> bool:
    return any(name in h for h in header)


def artifact(step_dir, n: int):
    step_dir = Path(step_dir)
    for p in sorted(step_dir.glob(f"D-1-{n}-*.md")):
        return p
    for p in sorted(step_dir.glob(f"D-1-{n}.md")):
        return p
    return None


PROFILE_DIR = TOOL_DIR / "03-判据参数"

ALIAS = {
    "doc-authoring": "文档编制",
    "doc-authoring-templates": "文档模板",
    "报告编制手册": "报告编制",
}


def find_profile(key: str):
    """按名在 03-判据参数 的族目录里找档型；带指南号的旧名也认。"""
    m = re.match(r"^\d{2}-", key)
    names = [key] + ([key[m.end():]] if m else [])
    names = [ALIAS.get(n, n) for n in names]
    for name in names:
        for pattern in (name, f"*{name}.json", f"*{name}"):
            hits = sorted(p for p in PROFILE_DIR.rglob(pattern) if p.is_file())
            if hits:
                return hits[0]
    return None


def load_profile(name_or_path: str | None = None) -> dict:
    """按名称或路径载入档型；缺省为文档编制。旧称 doc-authoring 按别名办理。"""
    if not name_or_path:
        path = find_profile("文档编制")
        if path is None:
            raise FileNotFoundError("找不到缺省档型：文档编制")
    else:
        key = ALIAS.get(name_or_path, name_or_path)
        p = Path(key)
        if p.is_file():
            path = p
        else:
            path = find_profile(key)
            if path is None:
                raise FileNotFoundError(f"找不到档型：{name_or_path}")
    return json.loads(path.read_text(encoding="utf-8"))


def col(profile: dict, key: str) -> str:
    return profile.get("columns", {}).get(key, key)


def role_glob(profile: dict, role: str) -> str:
    return profile["artifacts"][role]["glob"]


def role_path(step_dir, profile: dict, role: str):
    for p in sorted(Path(step_dir).glob(role_glob(profile, role))):
        return p
    return None


def role_tables(profile: dict, role: str) -> list[tuple[str, ...]]:
    return [tuple(x) for x in profile["artifacts"].get(role, {}).get("required_tables", [])]


def normalize(s: str) -> str:
    return re.sub(r"\s+", "", s)


def bigrams(s: str) -> set[str]:
    s = re.sub(r"[^一-鿿A-Za-z0-9]", "", s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def cn_to_int(s: str):
    if s in CN_NUM:
        return CN_NUM[s]
    if s.startswith("十"):
        return 10 + (CN_NUM.get(s[1:], 0) if len(s) > 1 else 0)
    if "十" in s:
        a, b = s.split("十", 1)
        return CN_NUM.get(a, 1) * 10 + CN_NUM.get(b, 0)
    return None


def parse_ranges(spec: str) -> list[tuple[int, int]]:
    s = spec.split("（")[0].split("(")[0].strip()
    out = []
    for m in re.finditer(r"(\d+)\s*[—\-~－至]\s*(\d+)", s):
        a, b = int(m.group(1)), int(m.group(2))
        if a >= 1 and b >= a:
            out.append((a, b))
    if not out:
        m = re.search(r"\d+", s)
        if m:
            n = int(m.group(0))
            out.append((n, n))
    return out


def normalize_loose(s: str) -> str:
    return re.sub(r"[\s\-—_·《》()（）\[\]【】,，。.、:：;；\"'“”‘’]+", "", s)


def resolve_file(text: str, bases: list[Path]):
    t = text.strip().strip("`").strip()
    t = re.sub(r"（[^）]*）$", "", t).strip()
    if t in SKIP_WORDS:
        return None
    p = Path(t)
    if p.is_absolute() and p.is_file():
        return p
    for b in bases:
        for c in (Path(b) / t, Path(b).parent / t):
            if c.is_file():
                return c
    for c in (ROOT / t, ROOT / "00-文档编制工具" / t, ROOT / ".ai-agent" / t):
        if c.is_file():
            return c
    return None


def find_task_root(step_dir):
    """从步目录向上找任务根：含入口文件、临时目录或运行台账的那一层。"""
    p = Path(step_dir).resolve()
    for anc in [p] + list(p.parents):
        if ((anc / "入口文件.md").is_file()
                or (anc / "临时").is_dir()
                or (anc / "五查运行台账.jsonl").is_file()):
            return anc
    return p.parents[1] if len(p.parents) > 1 else p


def resolve_name(name: str, task_root):
    key = normalize_loose(name)
    if not key:
        return None
    best = None
    best_score = None
    try:
        files = list(Path(task_root).rglob("*.md"))
    except Exception:
        return None
    for p in files:
        stem = normalize_loose(p.stem)
        exact = stem == key
        if not exact and not (key and (key in stem or stem in key)):
            continue
        parts = {x.lower() for x in p.parts}
        penalty = 0
        if "临时" in parts:
            penalty += 2
        if "作废-模板件" in parts:
            penalty += 4
        score = (penalty, 0 if exact else 1, len(p.name))
        if best_score is None or score < best_score:
            best, best_score = p, score
    return best


HEAD_RE = re.compile(r"^(#{1,6})\s*([一二三四五六七八九十]+)\s*[、.．\s]")


def find_section_range(path, n: int):
    lines = read_text(path).splitlines()
    for i, line in enumerate(lines):
        m = HEAD_RE.match(line.strip())
        if m and cn_to_int(m.group(2)) == n:
            level = len(m.group(1))
            j = i + 1
            while j < len(lines):
                m2 = re.match(r"^(#{1,6})\s", lines[j])
                if m2 and len(m2.group(1)) <= level:
                    break
                j += 1
            return i + 1, j
    return None


ART_RE = re.compile(r"(D-1-[1-6])")
SEC_RE = re.compile(
    r"^(.*?)第\s*([一二三四五六七八九十]+)"
    r"(?:\s*[、,，]\s*([一二三四五六七八九十]+))?\s*(节|章)"
)


def resolve_location(text: str, step_dir, task_root, base_file=None):
    """把落点声明解析成文件与行段。解析不了返回 None。"""
    t = text.strip().strip("`").strip()
    if t in SKIP_WORDS:
        return None

    p = resolve_file(t, [Path(step_dir)])
    if p:
        return {"path": p, "start": None, "end": None, "raw": t}

    m = ART_RE.search(t)
    if m:
        p = artifact(step_dir, int(m.group(1)[-1]))
        if p:
            return {"path": p, "start": None, "end": None, "raw": t}

    m = SEC_RE.match(t)
    if m:
        name = m.group(1).strip(" ，。、,;；")
        nums = []
        for g in (m.group(2), m.group(3)):
            if g:
                n = cn_to_int(g)
                if n:
                    nums.append(n)
        if name:
            p = resolve_name(name, task_root)
        else:
            p = Path(base_file) if base_file and Path(base_file).is_file() else None
        if p:
            rng = find_section_range(p, nums[0]) if nums else None
            return {
                "path": p,
                "start": rng[0] if rng else None,
                "end": rng[1] if rng else None,
                "raw": t,
            }

    p = resolve_name(t, task_root)
    if p:
        return {"path": p, "start": None, "end": None, "raw": t}
    return None


def parse_start_end(text: str):
    m1 = re.search(r"开始\s*(\d{4}-\d{2}-\d{2})?\s*(\d{1,2}:\d{2})", text)
    m2 = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})?\s*(\d{1,2}:\d{2})", text)
    if not m1 or not m2:
        return None, None
    return (m1.group(1), m1.group(2)), (m2.group(1), m2.group(2))


def to_datetime(date_s, time_s, fallback: datetime | None = None):
    if not time_s:
        return None
    if date_s:
        d = date_s
    elif fallback is not None:
        d = fallback.strftime("%Y-%m-%d")
    else:
        return None
    try:
        return datetime.strptime(f"{d} {int(time_s.split(':')[0]):02d}:{time_s.split(':')[1]}", "%Y-%m-%d %H:%M")
    except Exception:
        return None


def mtime_dt(path) -> datetime:
    return datetime.fromtimestamp(Path(path).stat().st_mtime)


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]


def finding(step: str, check: str, rule: str, detail: str,
            file: str | None = None, line: int | None = None,
            severity: str = FAIL) -> dict:
    return {
        "step": step, "check": check, "rule": rule, "detail": detail,
        "file": file, "line": line, "severity": severity,
    }


class Ledger:
    """只追加、带哈希链的运行台账。"""

    def __init__(self, path):
        self.path = Path(path)

    def load(self) -> list[dict]:
        if not self.path.is_file():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                out.append({"hash": "BAD-JSON", "prev": "?", "raw": line[:80]})
        return out

    def verify(self) -> list[tuple[int, str]]:
        errors = []
        prev = "genesis"
        for i, rec in enumerate(self.load(), 1):
            body = {k: v for k, v in rec.items() if k != "hash"}
            calc = hashlib.sha256(
                json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()[:16]
            if rec.get("hash") != calc:
                errors.append((i, "hash"))
            if rec.get("prev") != prev:
                errors.append((i, "prev"))
            prev = rec.get("hash", "")
        return errors

    def append(self, rec: dict) -> dict:
        rec = dict(rec)
        rows = self.load()
        rec["prev"] = rows[-1].get("hash", "") if rows else "genesis"
        rec.setdefault("run_id", new_run_id())
        body = json.dumps(rec, ensure_ascii=False, sort_keys=True)
        rec["hash"] = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        return rec


# ---------------------------------------------------------------- 表与章节的共用解析

def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(set(c) <= set("-: ") for c in cells)


@dataclass
class Table:
    header: list[str]
    rows: list[tuple[int, list[str]]] = field(default_factory=list)
    start: int = 0
    end: int = 0

    @property
    def header_text(self) -> str:
        return "｜".join(self.header)


def tables(lines: list[str]) -> list[Table]:
    """按连续竖线行切表；行号从 1 起。"""
    out: list[Table] = []
    block: list[tuple[int, str]] = []
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("|"):
            block.append((n, line))
        elif block:
            _append(out, block)
            block = []
    if block:
        _append(out, block)
    return out


def _append(out: list[Table], block: list[tuple[int, str]]) -> None:
    if len(block) < 2:
        return
    header = split_cells(block[0][1])
    rows = []
    for n, line in block[1:]:
        cells = split_cells(line)
        if _is_separator(cells):
            continue
        rows.append((n, cells))
    out.append(Table(header=header, rows=rows,
                     start=block[0][0], end=block[-1][0]))


def heading_level(line: str) -> int:
    m = re.match(r"^(#{1,6})\s", line)
    return len(m.group(1)) if m else 0


def find_heading(lines: list[str], prefix: str) -> int | None:
    """按行首前缀找标题，返回 0 起的下标。"""
    prefix = prefix.strip()
    for i, line in enumerate(lines):
        if line.strip().startswith(prefix):
            return i
    return None


def section_range(lines: list[str], prefix: str) -> tuple[int, int] | None:
    """返回章节的行下标区间 [start, end)，start 为标题行。"""
    i = find_heading(lines, prefix)
    if i is None:
        return None
    level = heading_level(lines[i])
    j = i + 1
    while j < len(lines):
        lv = heading_level(lines[j])
        if lv and lv <= level:
            break
        j += 1
    return i, j


def tables_in(lines: list[str], prefix: str) -> list[Table]:
    rng = section_range(lines, prefix)
    if rng is None:
        return []
    a, b = rng
    return [t for t in tables(lines) if a < t.start - 1 < b]


# ---------------------------------------------------------------- 步骤进度与清单选择

def progress_path(task_root):
    return Path(task_root) / "步骤进度.json"


def read_progress(task_root) -> dict:
    p = progress_path(task_root)
    if not p.is_file():
        return {"steps": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {"steps": {}}
    if not isinstance(d.get("steps"), dict):
        d["steps"] = {}
    return d


def write_progress(task_root, data: dict) -> None:
    p = progress_path(task_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def set_progress(task_root, step_id: str, status: str, **extra) -> dict:
    d = read_progress(task_root)
    rec = d["steps"].get(str(step_id)) or {}
    rec["status"] = status
    rec["at"] = datetime.now().isoformat(timespec="seconds")
    for k, v in extra.items():
        if v is not None:
            rec[k] = v
    d["steps"][str(step_id)] = rec
    write_progress(task_root, d)
    return d


def first_unpassed(steps: list[dict], progress: dict) -> dict | None:
    done = {str(k): str(v.get("status", ""))
            for k, v in (progress.get("steps") or {}).items()}
    for s in steps:
        if done.get(str(s.get("id"))) != "passed":
            return s
    return None


def manifest_path_for(guide: Path, tool_dir: Path | None = None, mode: str = "base") -> Path:
    base = (tool_dir or TOOL_DIR) / "04-步骤清单"
    d = base / guide.stem
    if mode == "extend" or (d / "02-合成绑定表.json").is_file():
        return d / "03-执行清单.json"
    composed = d / "03-执行清单.json"
    if composed.is_file():
        return composed
    source = d / "01-来源清单.json"
    if source.is_file():
        return source
    composed = base / f"{guide.stem}-执行清单.json"
    if composed.is_file():
        return composed
    return base / f"{guide.stem}.json"


def step_by_id(manifest: dict, step_id: str) -> dict | None:
    for s in manifest.get("steps", []):
        if str(s.get("id")) == str(step_id):
            return s
    return None


# ---------------------------------------------------------------- 拆分单与子代理提示词

SPLIT_SINGLE_FEATURES = (
    "读入行段超过一件文档的一个章节",
    "审查范围超过一类任务",
    "产出上限超过一件",
    "两路必读同一份大文件而只按文档拆",
    "提示写不出精确行段",
)
CHECK_MARKS = tuple("①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳")


def count_checks(cell: str) -> int:
    s = (cell or "").strip()
    if not s:
        return 0
    marks = [c for c in s if c in CHECK_MARKS]
    if marks:
        return len(marks)
    parts = [p for p in re.split(r"[；;、]", s) if p.strip()]
    return len(parts) if len(parts) > 1 else 1


def parse_split_sheet(path) -> dict:
    p = Path(path)
    out = {"path": str(p), "routes": [], "coverage": False,
           "single": {"signer": ""}, "errors": []}
    if not p.is_file():
        out["errors"].append(f"拆分单不存在：{p}")
        return out
    text = read_text(p)
    t = None
    for cand in parse_tables(text):
        if any("路次" in h for h in cand["header"]) and any("检查项" in h for h in cand["header"]):
            t = cand
            break
    if t is None:
        out["errors"].append("拆分单缺路次与检查项表")
        return out
    header = t["header"]
    for _, cells in t["rows"]:
        route = row_get(cells, header, "路次").strip()
        if not route:
            continue
        checks = row_get(cells, header, "检查项").strip()
        out["routes"].append({
            "route": route,
            "ranges": row_get(cells, header, "读入行段").strip(),
            "scope": row_get(cells, header, "审查范围").strip(),
            "output": row_get(cells, header, "产出上限").strip(),
            "checks": checks,
            "check_count": count_checks(checks),
        })
    out["coverage"] = bool(re.search(r"未分配件\s*[:：]\s*无", text))
    if not out["coverage"]:
        out["errors"].append("拆分单缺「未分配件：无」")
    if "单路理由" in text:
        tail = text[text.index("单路理由"):]
        m = re.search(r"确认人签字\s*[:：]\s*(.+)", tail)
        out["single"]["signer"] = m.group(1).strip() if m else ""
        for feat in SPLIT_SINGLE_FEATURES:
            ok = any(feat in line and "不成立" in line for line in tail.splitlines())
            out["single"][feat] = ok
    return out


def split_sheet_ok(sheet: dict, policy: str) -> list[str]:
    errors = list(sheet.get("errors") or [])
    routes = sheet.get("routes") or []
    if not routes:
        errors.append("拆分单没有路")
        return errors
    for r in routes:
        if r["check_count"] < 3:
            errors.append(f"路 {r['route']} 检查项不足三条（{r['check_count']}）")
        if not r["ranges"]:
            errors.append(f"路 {r['route']} 缺读入行段")
    if policy == "不涉及":
        errors.append("本步 split=不涉及，不许起子代理")
    if policy == "必拆" and len(routes) < 2:
        errors.append("本步 split=必拆，单路不受理")
    if len(routes) == 1 and policy != "必拆":
        if not sheet["single"].get("signer"):
            errors.append("单路缺确认人签字")
        for feat in SPLIT_SINGLE_FEATURES:
            if not sheet["single"].get(feat):
                errors.append(f"单路理由缺或未写不成立：{feat}")
    return errors


def parse_prompt_header(text: str) -> dict:
    out = {}
    for line in (text or "").splitlines()[:15]:
        for key in ("拆分单", "路次", "回执"):
            m = re.match(rf"^\s*{key}\s*[:：]\s*(.+?)\s*$", line)
            if m and key not in out:
                out[key] = m.group(1).strip().strip("`")
    return out


def range_targets(cell: str) -> list[tuple[str, int, int]]:
    out = []
    for part in re.split(r"[；;]", cell or ""):
        s = part.strip()
        if not s:
            continue
        m = re.match(r"^(.+?)\s*[:：]\s*(\d+)(?:\s*[-—~－]\s*(\d+))?$", s)
        if not m:
            m = re.match(r"^(.+?)\s+(\d+)(?:\s*[-—~－]\s*(\d+))?$", s)
        if m:
            a = int(m.group(2))
            b = int(m.group(3) or a)
            out.append((m.group(1).strip(), a, b))
    return out


def validate_ranges(sheet: dict, bases: list[Path]) -> list[str]:
    errors = []
    for r in sheet.get("routes") or []:
        targets = range_targets(r.get("ranges", ""))
        if not targets:
            errors.append(f"路 {r['route']} 读入行段解析不出")
            continue
        for raw, a, b in targets:
            p = Path(raw)
            cand = None
            if p.is_absolute() and p.is_file():
                cand = p
            else:
                for base in bases:
                    c = Path(base) / raw
                    if c.is_file():
                        cand = c
                        break
                if cand is None:
                    c = ROOT / raw
                    if c.is_file():
                        cand = c
            if cand is None:
                errors.append(f"路 {r['route']} 读入文件打不开：{raw}")
                continue
            n = len(read_text(cand).splitlines())
            if a < 1 or b > n:
                errors.append(f"路 {r['route']} 行段越界：{raw}:{a}-{b}，文件 {n} 行")
    return errors


# ---------------------------------------------------------------- 非文档工作豁免

EXEMPT_FILE = "闸门豁免.json"


def _expired(exp) -> bool:
    s = str(exp or "").strip()
    if not s:
        return False
    try:
        if len(s) == 10:
            return date.today() > date.fromisoformat(s)
        return datetime.now() > datetime.fromisoformat(s)
    except Exception:
        return True


def _match(x, target: Path, base: Path, under: bool = False) -> bool:
    if not x:
        return False
    q = Path(str(x))
    q = q if q.is_absolute() else base / q
    try:
        q = q.resolve()
    except Exception:
        return False
    if under:
        try:
            target.relative_to(q)
            return True
        except ValueError:
            return False
    return target == q


def read_exemption(root=None) -> dict:
    p = Path(root or ROOT) / EXEMPT_FILE
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    if not str(d.get("confirmer", "")).strip() or not str(d.get("reason", "")).strip():
        return {}
    if _expired(d.get("expires")):
        return {}
    return d


AFFIRMATIVE = ("同意", "好", "ok", "okay", "继续", "可以", "行", "批准", "准", "是的", "yes")
NEGATIVE = ("不同意", "不好", "不行", "不可以", "不准", "不批准", "拒绝", "不用", "不要", "否", "no")


def approved(answer) -> bool:
    s = str(answer or "").strip().lower()
    if not s:
        return False
    if any(n.lower() in s for n in NEGATIVE):
        return False
    return any(a.lower() in s for a in AFFIRMATIVE)


def exempted(target, root=None) -> bool:
    d = read_exemption(root)
    if not d:
        return False
    base = Path(root or ROOT)
    t = Path(target).resolve()
    for x in d.get("paths") or []:
        if _match(x, t, base):
            return True
    for x in d.get("dirs") or []:
        if _match(x, t, base, under=True):
            return True
    for g in d.get("grants") or []:
        if not approved(g.get("answer")):
            continue
        if _expired(g.get("expires")):
            continue
        if _match(g.get("target"), t, base):
            return True
        for x in g.get("paths") or []:
            if _match(x, t, base):
                return True
        for x in g.get("dirs") or []:
            if _match(x, t, base, under=True):
                return True
    return False
