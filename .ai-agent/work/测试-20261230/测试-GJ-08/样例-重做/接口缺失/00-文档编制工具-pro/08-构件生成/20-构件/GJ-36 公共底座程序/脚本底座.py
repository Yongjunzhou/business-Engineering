#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""05-实现方案 共用件。

只做四件事：读表、算哈希、解析路径与章节、记运行台账。
判据不在这里；判据在 00 号作业指南与各查脚本。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 语法解析  # noqa: E402
from 依赖守卫 import 依赖缺失, decode_bytes  # noqa: E402
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
TOOL_DIR = ROOT / "00-文档编制工具" / "05-实现方案"

FAIL = "FAIL"
WARN = "WARN"


def publish_stages() -> dict:
    """发布阶段表：只认路径登记表 publish.order 这一份，缺文件才用内置后备。"""
    fallback = {
        "stages": {
            "D-1-2": {"stage": 0, "name": "计划"},
            "D-1-1": {"stage": 1, "name": "源"},
            "content": {"stage": 2, "name": "内容"},
            "D-1-3": {"stage": 3, "name": "结果"},
            "D-1-4": {"stage": 4, "name": "审核"},
            "D-1-6": {"stage": 5, "name": "记录"},
            "D-1-5": {"stage": 6, "name": "展示"},
        },
        "order": ["D-1-2", "D-1-1", "content", "D-1-3", "D-1-4", "D-1-6", "D-1-5"],
        "order_text": "计划 0、源 1、内容 2、结果 3、审核 4、记录 5、展示 6",
    }
    p = path_of("publish.order")
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("stages") and d.get("order"):
                return d
        except Exception:
            pass
    return fallback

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


def run_argv(fn, argv: list[str], default_argv0: str = "") -> int:
    """临时把 sys.argv 换成给定参数，调零参函数后复原。"""
    old = list(sys.argv)
    sys.argv = [old[0] if old else default_argv0] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def dispatch_main(usage: str, table: dict, argv: list[str] | None = None,
                  default_argv0: str = "") -> int:
    """按子命令表分派。表值可为函数（余参换 sys.argv 传入），或 (函数, 模式)。

    模式：rest 余参换 sys.argv 传入；prefix 余参前加子命令名再换 sys.argv 传入；
    direct 余参作列表直传函数，不改 sys.argv。
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(usage)
        return 2
    sub, rest = args[0], args[1:]
    item = table.get(sub)
    if item is None:
        print(f"未知子命令：{sub}")
        return 2
    if isinstance(item, tuple):
        fn, mode = item
    else:
        fn, mode = item, "rest"
    try:
        if mode == "direct":
            return fn(list(rest))
        if mode == "prefix":
            return run_argv(fn, [sub] + rest, default_argv0)
        return run_argv(fn, rest, default_argv0)
    except 依赖缺失 as exc:
        print(str(exc), file=sys.stderr)
        return 2


def d3_check_main(check, *, missing: str = "文件不存在：{}") -> int:
    """d3 三参核对子命令共用骨架：参数 d3、--task-root、--report。

    结果件不存在打印 missing 并回 2；check(args, path, text) 返回 (fails, report_line)
    或直接返回整数退出码。report_line 只在 --report 时打印；有不符回 1，否则 0。
    """
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    p = Path(args.d3)
    if not p.is_file():
        print(missing.format(p))
        return 2
    text = read_text(p)
    res = check(args, p, text)
    if isinstance(res, int):
        return res
    fails, report_line = res
    if args.report and report_line:
        print(report_line)
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0


def file_scan_cli(argv, doc, *, scan, render, none_msg: str = "",
                  footer=None, filter_flags: bool = False, after=None) -> int:
    """文件扫描子命令共用骨架：取文件表、逐件扫描渲染、汇总退出码。

    filter_flags 时滤掉 -- 开关；无文件打印 doc 回 2。scan(path) 回 None 时按 none_msg 打印后跳过；
    render(path, result) 打印该件并回计数；footer(total) 与 after(total) 按需打印；零计数回 0，否则 1。
    """
    files = [a for a in argv if not a.startswith("--")] if filter_flags else list(argv)
    if not files:
        print(doc)
        return 2
    total = 0
    for path in files:
        result = scan(path)
        if result is None:
            if none_msg:
                print(none_msg % path)
            continue
        total += render(path, result)
    if footer is not None:
        footer(total)
    if after is not None:
        after(total)
    return 0 if total == 0 else 1



# ---------------------------------------------------------------- 条款锚与区段锚

def norm_anchor(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s)
    return re.sub(r"\s+", "", s)


def sha8_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def _headings(text: str):
    return 语法解析.headings(text)


def clause_sections(text: str) -> dict:
    hs = _headings(text)
    lines = text.splitlines()
    out = {}
    for idx, (level, title, start) in enumerate(hs):
        m = re.match(r"^(\d+(?:\.\d+)+)\s", title)
        if not m:
            continue
        cid = m.group(1)
        end = len(lines)
        for level2, _, start2 in hs[idx + 1:]:
            if level2 <= level:
                end = start2 - 1
                break
        out[cid] = "\n".join(lines[start - 1:end])
    return out


def _row_anchor(cells) -> str:
    return sha8_text("|".join(norm_anchor(c) for c in cells))


def clause_anchor(text: str, cid: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)*)/表([\d-]+)/(\d+)$", cid or "")
    if m:
        for t in parse_tables(text):
            if not any("序号" in x for x in t["header"]):
                continue
            for _, cells in t["rows"]:
                if cells and str(cells[0]).strip() == m.group(3):
                    return _row_anchor(cells)
        return ""
    sec = clause_sections(text).get(cid)
    return sha8_text(norm_anchor(sec)) if sec is not None else ""


def step_table_anchor(text: str) -> str:
    need = (("步号", "步骤编号"), ("步骤名称", "名称"), ("动作",), ("输入",),
            ("产出",), ("判据",), ("证据落点",), ("角色",),
            ("停点与授权", "停点"), ("禁读项",))
    for t in parse_tables(text):
        h = t["header"]
        if not all(any(any(n in x for x in h) for n in grp) for grp in need):
            continue
        rows = ["|".join(norm_anchor(c) for c in h)]
        rows += ["|".join(norm_anchor(c) for c in cells) for _, cells in t["rows"]]
        return sha8_text("\n".join(rows))
    return ""

def archived_step_table_anchor() -> str:
    """步骤表锚常量：给现行清单的步骤表锚留查。"""
    return "d659b275"


def sha8(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


EXECUTION_DISCIPLINE_DIR = TOOL_DIR
EXECUTION_HASH_DIRS = (
    "10-运行程序/01-工作脚本", "10-运行程序/02-脚本底座",
    tool_rel("params.root"), tool_rel("steplist.dir"),
    "10-运行程序/03-钩子脚本",
)
EXECUTION_HASH_MANIFEST = "10-运行程序/02-脚本底座/执行冻结集.json"


def execution_hash_files(model_version: str | None = None) -> list[Path]:
    """按模型版本取实现方案冻结集的文件列表；清单不在或版本非 4.0 时返回空列表。"""
    mv = str(model_version or "4.0").strip() or "4.0"
    manifest = EXECUTION_DISCIPLINE_DIR / EXECUTION_HASH_MANIFEST
    dirs: list[str] = []
    excludes: list[str] = []
    if mv != "4.0":
        return []
    if manifest.is_file():
        try:
            raw = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        sets = raw.get("sets") if isinstance(raw, dict) else None
        chosen = (sets or {}).get("4.0") if isinstance(sets, dict) else None
        if isinstance(chosen, dict):
            dirs = list(chosen.get("dirs") or [])
            excludes = list(raw.get("exclude") or []) + list(chosen.get("exclude") or [])
    out: list[Path] = []
    for sub in dirs:
        base = EXECUTION_DISCIPLINE_DIR / sub
        if not base.is_dir():
            continue
        for fp in base.rglob("*"):
            if not fp.is_file() or "__pycache__" in fp.parts:
                continue
            if fp.suffix not in (".py", ".json"):
                continue
            rel = fp.relative_to(EXECUTION_DISCIPLINE_DIR).as_posix()
            if any(rel == ex or rel.startswith(ex) for ex in excludes):
                continue
            out.append(fp)
    out.sort(key=lambda p: p.relative_to(EXECUTION_DISCIPLINE_DIR).as_posix())
    return out


def execution_discipline_hash(model_version: str | None = None) -> str:
    """实现方案文件冻结哈希，按模型版本分集；脚本、底座、参数、清单与钩子同源。"""
    h = hashlib.sha256()
    for fp in execution_hash_files(model_version):
        rel = fp.relative_to(EXECUTION_DISCIPLINE_DIR).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(fp.read_bytes().replace(b"\r\n", b"\n"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def read_text(path) -> str:
    text = decode_bytes(Path(path).read_bytes())
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_jsonl(path) -> list[dict]:
    """逐行读 JSONL，跳过空行与坏行；文件不在给空表。"""
    p = Path(path)
    if not p.is_file():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def read_json_file(path) -> dict:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def run_process(args, *, input_text: str | None = None, timeout: float = 60,
                cwd=None, env=None) -> subprocess.CompletedProcess:
    """跑子命令并收输出；超时或起不来按失败（退出码 2）回，不抛栈。"""
    cmd = [str(x) for x in args]
    try:
        return subprocess.run(
            cmd, input=input_text, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            cwd=cwd, env=env,
        )
    except Exception as exc:
        return subprocess.CompletedProcess(cmd, 2, "", f"命令运行失败：{exc}")


def find_entry_file(task_root) -> Path | None:
    root = Path(str(task_root or ""))
    for cand in (root / "10-入口" / "00-入口文件.md", root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


RULE_REGISTRY_PATH = path_of("rules.step_registry")


def load_rule_registry() -> dict:
    if not RULE_REGISTRY_PATH.is_file():
        return {}
    try:
        d = json.loads(read_text(RULE_REGISTRY_PATH))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def required_rules(step: str) -> list[dict]:
    """本步产出要守的规则集：步骤条目 + 步号首段的前缀规则，按文件合并条款。"""
    d = load_rule_registry()
    if not d:
        return []
    rules = d.get("output_rules") or {}
    if rules:
        steps_map = rules.get("steps") or {}
        items = list(steps_map.get(step) or [])
        items += list((rules.get("prefix") or {}).get(str(step).split(".")[0]) or [])
    else:
        steps_map = d.get("steps") or {}
        items = list(steps_map.get(step) or [])
        items += list((d.get("prefix_rules") or {}).get(str(step).split(".")[0]) or [])
    merged: dict[str, str] = {}
    for r in items:
        f = str(r.get("file") or "").strip()
        c = str(r.get("clauses") or "").strip()
        if not f:
            continue
        if f in merged:
            if c and c not in merged[f]:
                merged[f] = (merged[f] + "、" + c) if merged[f] else c
        else:
            merged[f] = c
    return [{"file": f, "clauses": c} for f, c in merged.items()]


def required_review_rules(level: str) -> list[dict]:
    d = load_rule_registry()
    item = (d.get("review_rules") or {}).get(level) or {}
    return [{"file": str(r.get("file") or ""), "clauses": str(r.get("clauses") or "")}
            for r in (item.get("clauses") or [])
            if str(r.get("file") or "").strip()]


def entry_type(task_root) -> str:
    p = find_entry_file(task_root)
    if not p:
        return ""
    m = re.search(r"类型[：:]\s*([^；;。\n]+)", read_text(p))
    return m.group(1).strip() if m else ""


def example_for(task_root) -> str:
    typ = entry_type(task_root)
    if not typ:
        return ""
    d = load_rule_registry()
    examples = d.get("examples") or {}
    by_type = examples.get("by_type") or {}
    if typ in by_type:
        return str(by_type[typ])
    hits = [k for k in by_type if k and k in typ]
    if hits:
        return str(by_type[max(hits, key=len)])
    style = examples.get("style") or []
    return str(style[0].get("file") or "") if style else ""


def _five_checks_entry() -> Path:
    """五查总跑命令入口：先按命令映射取，缺登记时按同批构件目录定位 GJ-16。"""
    try:
        mapping = read_json_file(path_of("mapping.commands"))
        rel = str(((mapping.get("commands") or {}).get("五查总跑") or {}).get("file") or "").strip()
        if rel:
            p = ROOT / rel
            if p.is_file():
                return p
    except Exception:
        pass
    return Path(__file__).resolve().parents[1] / "GJ-16 机械检查命令与检查引擎" / "04-五查总跑.py"


def run_checks(step_dir: str, mode: str = "strict",
               ledger: bool = False, role: str = "writer",
               batch: str = "", profile: str = "doc-authoring",
               timeout: float = 60) -> subprocess.CompletedProcess:
    """运行五查总跑子进程（GJ-16 现行引擎）；钩子与提示词模型共用。"""
    cmd = [
        sys.executable,
        str(_five_checks_entry()),
        "总跑", step_dir, "--mode", mode, "--role", role, "--profile", profile,
    ]
    if not ledger:
        cmd.append("--no-ledger")
    if batch:
        cmd += ["--batch", batch]
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except Exception as exc:  # 超时或异常按失败即拦，不默认放行
        return subprocess.CompletedProcess(cmd, 2, "", f"检查运行失败：{exc}")


def split_cells(line: str) -> list[str]:
    return 语法解析.split_cells(line)


def parse_tables(text: str) -> list[dict]:
    """把 Markdown 表格解析成 header/rows。rows 每行带原始行号。"""
    return 语法解析.parse_tables(text)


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


PROCESS_DOCS = {
    "D-1-1": "研读记录",
    "D-1-2": "计划清单",
    "D-1-3": "结果记录",
    "D-1-4": "审核记录",
    "D-1-5": "分项展示",
    "D-1-6": "展示记录",
}


def process_doc_name(code: str) -> str:
    return PROCESS_DOCS.get(str(code), "")


def process_doc_filename(code: str, step_id: str) -> str:
    """过程件文件名：编号-短名-步号.md；未登记短名的退回旧形状。"""
    name = process_doc_name(code)
    return f"{code}-{name}-{step_id}.md" if name else f"{code}-{step_id}.md"


def process_doc_path(step_dir, code: str, step_id: str) -> Path:
    return Path(step_dir) / process_doc_filename(code, step_id)


def find_process_doc(step_dir, code: str, step_id: str = ""):
    """先认新名，再认旧名，最后按编号通配；旧现场仍可读。

    找不到时返回新名路径（一个不存在的 Path），调用方照常 .is_file() 判缺件。
    """
    d = Path(step_dir)
    if step_id:
        for name in (process_doc_filename(code, step_id), f"{code}-{step_id}.md"):
            p = d / name
            if p.is_file():
                return p
        return d / process_doc_filename(code, step_id)
    found = artifact(d, int(str(code)[-1]))
    return found or (d / f"{code}.md")


def artifact(step_dir, n: int):
    step_dir = Path(step_dir)
    for p in sorted(step_dir.glob(f"D-1-{n}-*.md")):
        return p
    for p in sorted(step_dir.glob(f"D-1-{n}.md")):
        return p
    return None


PROFILE_DIR = path_of("params.root")

ALIAS = {
    "doc-authoring": "文档编制",
    "doc-authoring-templates": "文档模板",
    "报告编制手册": "报告编制",
}


def find_profile(key: str):
    """按名在参数目录的族目录里找档型；带指南号的旧名也认。"""
    m = re.match(r"^\d{2}-", key)
    names = [key] + ([key[m.end():]] if m else [])
    names = [ALIAS.get(n, n) for n in names]
    for name in names:
        for pattern in (name, f"*{name}.json", f"*{name}"):
            hits = sorted(p for p in PROFILE_DIR.rglob(pattern) if p.is_file())
            if hits:
                return hits[0]
    # 档型文件名是编号片，内部 name 才是全名；按 name 再找一次。
    for p in sorted(PROFILE_DIR.rglob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(raw, dict):
            nm = str(raw.get("name") or "")
            cands = set(names) | {key}
            if nm and (nm in cands or ALIAS.get(nm, nm) in cands):
                return p
    return None


PROFILE_DEFAULTS = {
    "monitor_required": True,
    "laziness_types": ["过程造假", "空转", "漏做", "事后补"],
    "poison_kind": "步骤",
    "poison_count": 3,
    "review_role": "审查代理",
    "allowed_agent_ids": ["审", "R-"],
}
PROFILE_FIELDS = tuple(PROFILE_DEFAULTS)


LEGACY_REL_PREFIXES = (
    ("20-判据资料/02-步骤清单", "steplist.dir"),
    ("20-判据资料/01-参数与登记", "params.root"),
    ("20-判据资料/03-规则集", "rules.rule_set_dir"),
    ("20-判据资料/04-风格范例", "examples.dir"),
    ("20-判据资料/05-类型模板", "templates.dir"),
)


def map_legacy_path(raw: str) -> str:
    """把旧实现目录或 05-实现方案 相对前缀映射成现行构件仓库相对路径；无对应返回原值。"""
    s = str(raw or "").strip().replace("\\", "/").lstrip("./")
    pre = "00-文档编制工具/05-实现方案/20-判据资料/"
    pairs = ((pre + "02-步骤清单", "steplist.dir"),
             (pre + "01-参数与登记", "params.root"),
             (pre + "03-规则集", "rules.rule_set_dir"),
             (pre + "04-风格范例", "examples.dir"),
             (pre + "05-类型模板", "templates.dir"))
    for legacy, name in pairs:
        if s == legacy or s.startswith(legacy + "/"):
            tail = s[len(legacy):].lstrip("/")
            try:
                p = path_of(name)
            except KeyError:
                break
            out = p.relative_to(ROOT).as_posix()
            return f"{out}/{tail}" if tail else out
    if s == "00-文档编制工具/02-系统需求/00-文档编制作业指南.md":
        return rel_path("design.guide")
    if s.startswith("00-文档编制工具/02-系统需求/"):
        try:
            base = path_of("design.manuals_dir").relative_to(ROOT).as_posix()
        except KeyError:
            return raw
        return base + "/" + s[len("00-文档编制工具/02-系统需求/"):]
    if s == "00-文档编制工具/01-相关方需求/01-文档编制路由说明.md":
        try:
            return rel_path("design.routing")
        except KeyError:
            return raw
    return raw


def resolve_tool_rel(raw: str) -> Path:
    """把 05-实现方案 下的相对路径、旧相对前缀或仓库相对路径解析成绝对路径。"""
    mapped = map_legacy_path(str(raw or ""))
    p = Path(mapped)
    if p.is_absolute():
        return p
    s = str(p).replace("\\", "/").lstrip("./")
    for legacy, name in LEGACY_REL_PREFIXES:
        if s == legacy or s.startswith(legacy + "/"):
            tail = s[len(legacy):].lstrip("/")
            try:
                base = path_of(name)
            except KeyError:
                break
            return (base / tail).resolve() if tail else base.resolve()
    if (ROOT / p).exists():
        return (ROOT / p).resolve()
    return (TOOL_DIR / p).resolve()


def manifest_path_for_binding(binding: dict | str | Path, tool_dir: Path | None = None) -> Path:
    """按类型绑定的 step_list_dir 求执行清单路径；禁止按短名拼接。"""
    if isinstance(binding, (str, Path)):
        data = json.loads(Path(binding).read_text(encoding="utf-8"))
    else:
        data = binding
    d = str((data or {}).get("step_list_dir") or "").strip()
    if not d:
        raise ValueError("绑定缺 step_list_dir")
    base = resolve_tool_rel(d)
    return base / "03-执行清单.json"


def load_profile(name_or_path: str | None = None) -> dict:
    """按名称或路径载入档型；缺省为文档编制。旧称 doc-authoring 按别名办理。

    schema 2 的档型必须写六个防偷懒字段；旧档型未写 schema 的，按默认值补齐。
    相对路径先按仓库根解析，再按 05-实现方案 目录解析。
    """
    if not name_or_path:
        path = find_profile("文档编制")
        if path is None:
            raise FileNotFoundError("找不到缺省档型：文档编制")
    else:
        key = ALIAS.get(name_or_path, name_or_path)
        p = Path(key)
        if p.is_file():
            path = p
        elif not p.is_absolute() and (ROOT / p).is_file():
            path = ROOT / p
        elif not p.is_absolute() and (TOOL_DIR / p).is_file():
            path = TOOL_DIR / p
        else:
            path = find_profile(key)
            if path is None:
                raise FileNotFoundError(f"找不到档型：{name_or_path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    schema = int(raw.get("schema", 1) or 1)
    if schema >= 2:
        missing = [k for k in PROFILE_FIELDS if k not in raw]
        if missing:
            raise ValueError(
                "档型 schema 2 缺字段：" + "、".join(missing) + f"（{path}）")
    data = dict(PROFILE_DEFAULTS)
    data.update(raw)
    data["schema"] = schema
    return data


def col(profile: dict, key: str) -> str:
    return profile.get("columns", {}).get(key, key)


def role_glob(profile: dict, role: str) -> str:
    return profile["artifacts"][role]["glob"]


def role_path(step_dir, profile: dict, role: str):
    if role not in (profile.get("artifacts") or {}):
        return None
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
    """从步目录向上找任务根：先认入口文件与运行台账，再认临时目录。

    步目录下也可能有发布暂存的 `临时/`；若先认 `临时/`，步目录会被误判为
    任务根，五查台账与时间核对就落错层。步目录名是「数字.数字」，第二遍
    跳过这类目录。
    """
    p = Path(step_dir).resolve()
    chain = [p] + list(p.parents)
    for anc in chain:
        if re.fullmatch(r"(?:\d+(?:\.\d+)?|T-\d{2})", anc.name):
            continue
        if ((anc / "入口文件.md").is_file()
                or (anc / "10-入口" / "00-入口文件.md").is_file()
                or (anc / "五查运行台账.jsonl").is_file()):
            return anc
    for anc in chain:
        if (anc / "临时").is_dir() and not re.fullmatch(r"(?:\d+(?:\.\d+)?|T-\d{2})", anc.name):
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
    m1 = re.search(r"开始\s*(\d{4}-\d{2}-\d{2})?\s*(\d{1,2}:\d{2}(?::\d{2})?)", text)
    m2 = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})?\s*(\d{1,2}:\d{2}(?::\d{2})?)", text)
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
        parts = time_s.split(":")
        h, m = int(parts[0]), int(parts[1])
        s = int(parts[2]) if len(parts) > 2 else 0
        return datetime.strptime(f"{d} {h:02d}:{m:02d}:{s:02d}", "%Y-%m-%d %H:%M:%S")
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


def stop_ledger(task_root) -> Ledger:
    return Ledger(Path(task_root) / "停点台账.jsonl")


def open_red_cards_list(root) -> list[dict]:
    """红牌台账里未闭合的牌，按开牌先后。"""
    p = Path(root) / "红牌台账.jsonl"
    issued: dict[str, dict] = {}
    closed: set[str] = set()
    for rec in Ledger(p).load():
        if rec.get("event") == "issue":
            issued[rec.get("card_id")] = rec
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return [v for k, v in issued.items() if k not in closed]


def red_cards_open(root) -> bool:
    return bool(open_red_cards_list(root))


def open_red_card(root, card_id: str, rule: str, reason: str,
                  evidence: str = "") -> dict:
    """开一张红牌；同一卡号已开过则不重复开。"""
    p = Path(root) / "红牌台账.jsonl"
    for rec in Ledger(p).load():
        if rec.get("event") == "issue" and str(rec.get("card_id")) == str(card_id):
            return rec
    return Ledger(p).append({
        "event": "issue",
        "card_id": str(card_id),
        "rule": str(rule),
        "reason": str(reason),
        "evidence": str(evidence),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


def stop_event(task_root, event: str, **fields) -> dict:
    """写一条停点台账事件；字段按命名传入。"""
    rec = {"event": str(event)}
    rec.update({k: v for k, v in fields.items() if v is not None})
    rec.setdefault("ts", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return stop_ledger(task_root).append(rec)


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
    """按 markdown-it 表与围栏外旧式竖线块切表；行号从 1 起。"""
    return [Table(header=t["header"], rows=t["rows"],
                  start=t["start"], end=t["end"])
            for t in 语法解析.parse_tables_full(lines)]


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
    return 语法解析.heading_level(line)


def find_heading(lines: list[str], prefix: str) -> int | None:
    """按行首前缀找标题，返回 0 起的下标。"""
    return 语法解析.find_heading(lines, prefix)


def section_range(lines: list[str], prefix: str) -> tuple[int, int] | None:
    """返回章节的行下标区间 [start, end)，start 为标题行。"""
    return 语法解析.section_range(lines, prefix)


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
    atomic_write_text(p, json.dumps(data, ensure_ascii=False, indent=2))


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


STEP_LIST_ALIASES = {
    "00-文档编制作业指南": "00-作业指南",
    "01-作业指南文本": "00-作业指南",
    "10-报告编制手册规定": "10-报告手册",
    "11-通用研究报告规定": "11-研究报告",
    "12-产品数据规范规定": "12-产品数据规范",
    "13-产品数据范例规定": "13-产品数据范例",
    "14-方法与概念解析规定": "14-方法概念解析",
    "15-问题与方案报告规定": "15-问题方案报告",
    "16-指南及其skill规定": "16-技能手册",
    "50-书稿编制手册规定": "50-书稿手册",
    "51-通用书稿章节规定": "51-通用书稿",
    "52-架构师各章节规定": "52-架构师书稿",
}


def step_list_name(guide: Path) -> str:
    """步骤清单目录名：指南文件名可长，目录名四到六字，用别名对上。"""
    return STEP_LIST_ALIASES.get(guide.stem, guide.stem)


def step_list_dir(guide: Path, tool_dir: Path | None = None) -> Path:
    base = path_of("steplist.dir")
    if tool_dir is not None and not str(base).startswith(str(ROOT / "00-文档编制工具-pro")):
        base = Path(tool_dir) / tool_rel("steplist.dir")
    return base / step_list_name(guide)


def manifest_path_for(guide: Path, tool_dir: Path | None = None) -> Path:
    """按 00 号指南求默认执行清单：03-执行清单 优先，其次 03-通用步骤表。"""
    d = step_list_dir(guide, tool_dir)
    composed = d / "03-执行清单.json"
    if composed.is_file():
        return composed
    for lname in ("steplist.general",):
        cand = d / path_of(lname).name
        if cand.is_file():
            return cand
    return d / "03-执行清单.json"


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


def split_sheet_ok(sheet: dict, policy: str, min_checks: int = 3) -> list[str]:
    errors = list(sheet.get("errors") or [])
    routes = sheet.get("routes") or []
    if not routes:
        errors.append("拆分单没有路")
        return errors
    for r in routes:
        if r["check_count"] < min_checks:
            errors.append(f"路 {r['route']} 检查项不足 {min_checks} 条（{r['check_count']}）")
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
        for key in ("模式", "拆分单", "路次", "回执", "提示词", "目标", "授权", "任务", "审阅根", "独立", "任务根", "拆分策略", "读者源", "产出", "产出件", "类别", "审查类别", "轮次", "拆分方案"):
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


def _confirm_nonce(root, nonce, confirmer="", answer="") -> bool:
    """豁免 grant 必须指得回一条 批次管理 确认 实名事件；指不回的一律不认。"""
    nonce = str(nonce or "").strip()
    if not nonce:
        return False
    roots = [Path(root or ROOT)]
    work = Path(ROOT) / ".ai-agent" / "work"
    if work.is_dir():
        roots.extend(p.parent for p in work.rglob("确认事件.jsonl"))
    seen = set()
    for base in roots:
        p = Path(base) / "确认事件.jsonl"
        if not p.is_file() or str(p) in seen:
            continue
        seen.add(str(p))
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") != "confirm" or rec.get("kind") != "exemption":
                continue
            if str(rec.get("nonce") or "").strip() != nonce:
                continue
            if confirmer and str(rec.get("confirmer") or "").strip() != str(confirmer).strip():
                continue
            if answer and str(rec.get("answer") or "").strip() != str(answer).strip():
                continue
            return True
    return False


def prompt_event_ok(nonce) -> bool:
    """提示词事件必须由 06 钩子写入，且标为肯定豁免请求。"""
    nonce = str(nonce or "").strip()
    if not nonce:
        return False
    p = Path(ROOT) / ".ai-agent" / "work" / ".运行态" / "提示词事件.jsonl"
    if not p.is_file():
        return False
    for rec in read_jsonl(p):
        if rec.get("event") != "prompt" or str(rec.get("nonce") or "").strip() != nonce:
            continue
        cur = session_id()
        sid = str(rec.get("session_id") or "").strip()
        if cur and sid and sid != cur:
            continue
        return bool(rec.get("exemption_requested"))
    return False


_prompt_ok = prompt_event_ok


def exempted(target, root=None) -> bool:
    d = read_exemption(root)
    if not d:
        return False
    base = Path(root or ROOT)
    t = Path(target).resolve()
    for g in d.get("grants") or []:
        if not approved(g.get("answer")):
            continue
        if _expired(g.get("expires")):
            continue
        if not _confirm_nonce(base, g.get("nonce"), g.get("confirmer", ""), g.get("answer", "")):
            continue
        if not _prompt_ok(g.get("prompt_nonce")):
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


# ---------------------------------------------------------------- 运行态与占用

def session_id() -> str:
    """当前会话标识；由 Claude Code 注入给 Bash 子进程。"""
    return os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def atomic_write_text(path, text: str) -> None:
    """同目录临时文件加 os.replace，两个进程不会读到半个状态。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.tmp-{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, p)


class 文件锁:
    """跨进程互斥锁；进程退出时由操作系统释放。"""

    def __init__(self, path, timeout: float = 10.0):
        self.path = Path(path)
        self.timeout = timeout
        self._fh = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        if fh.seek(0, os.SEEK_END) == 0:
            fh.write(b" ")
            fh.flush()
        deadline = time.time() + self.timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= deadline:
                    fh.close()
                    raise TimeoutError(f"取不到锁：{self.path}")
                time.sleep(0.05)
        self._fh = fh
        return self

    def __exit__(self, *exc):
        if self._fh is None:
            return False
        try:
            if os.name == "nt":
                import msvcrt
                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None
        return False


def project_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)


def work_root(anchor=None) -> Path:
    """就近取 .ai-agent/work；锚点本身是仓库根或任务根都能认。"""
    if anchor is not None:
        p = Path(anchor).resolve()
        if (p / ".ai-agent" / "work").is_dir():
            return p / ".ai-agent" / "work"
        for anc in [p] + list(p.parents):
            if anc.name == "work" and anc.parent.name == ".ai-agent":
                return anc
    return project_root() / ".ai-agent" / "work"


def runtime_dir(anchor=None) -> Path:
    return work_root(anchor) / ".运行态"


def is_under(path, base) -> bool:
    try:
        Path(path).resolve().relative_to(Path(base).resolve())
        return True
    except ValueError:
        return False


def owner_session(st: dict) -> str:
    own = (st or {}).get("owner") if isinstance(st, dict) else None
    if isinstance(own, dict):
        return str(own.get("session_id", "") or "").strip()
    if isinstance(own, str):
        return own.strip()
    return str((st or {}).get("session_id", "") or "").strip()


def state_at(path):
    """目标路径上溯最近的批次状态文件。"""
    if path is None:
        return None, None
    p = Path(path)
    start = p if p.is_dir() else p.parent
    for anc in [start] + list(start.parents):
        sp = anc / "批次状态.json"
        if sp.is_file():
            st = read_json_file(sp)
            if st:
                return sp, st
    return None, None


def active_states(anchor=None) -> list[tuple[Path, dict]]:
    work = work_root(anchor)
    if not work.is_dir():
        return []
    out = []
    for sp in work.rglob("批次状态.json"):
        st = read_json_file(sp)
        if st.get("active"):
            out.append((sp, st))
    return sorted(out, key=lambda x: str(x[0]))


def active_state(anchor=None, session_id: str = "", fallback_single: bool = True):
    """当前批次：先按目标路径锚定，再按会话归属，最后只认唯一无主批次。"""
    sid = str(session_id or "").strip()
    if anchor is not None:
        sp, st = state_at(anchor)
        if st and st.get("active"):
            owner = owner_session(st)
            if not owner or not sid or owner == sid:
                return sp, st
            return None, None
    owned = [(sp, st) for sp, st in active_states(anchor)
             if sid and owner_session(st) == sid]
    if len(owned) == 1:
        return owned[0]
    if len(owned) > 1:
        return None, None
    if fallback_single:
        actives = active_states(anchor)
        if len(actives) == 1 and not owner_session(actives[0][1]):
            return actives[0]
    return None, None


def marker_at(path):
    """只认监控为开的标记：监控关的批次不靠标记拦写入。"""
    if path is None:
        return None, None
    p = Path(path)
    start = p if p.is_dir() else p.parent
    for anc in [start] + list(start.parents):
        mp = anc / "指南执行.json"
        if mp.is_file():
            st = read_json_file(mp)
            if st.get("monitor_mode"):
                return mp, st
    return None, None


def marker_for_session(sid: str, anchor=None):
    sid = str(sid or "").strip()
    if not sid:
        return None, None
    work = work_root(anchor)
    if not work.is_dir():
        return None, None
    for mp in sorted(work.rglob("指南执行.json")):
        st = read_json_file(mp)
        if st.get("monitor_mode") and owner_session(st) == sid:
            return mp, st
    return None, None


# ---------------------------------------------------------------- 文档占用

CLAIM_FILE = "占用.json"


def claims_path(anchor=None) -> Path:
    return runtime_dir(anchor) / CLAIM_FILE


def read_claims(anchor=None) -> dict:
    d = read_json_file(claims_path(anchor))
    if not isinstance(d.get("documents"), dict):
        d["documents"] = {}
    return d


def write_claims(d: dict, anchor=None) -> None:
    atomic_write_text(claims_path(anchor),
                      json.dumps(d, ensure_ascii=False, indent=2))


def live_claim(rec: dict) -> bool:
    root = str(rec.get("task_root", "")).strip()
    if not root:
        return False
    sp = Path(root) / "批次状态.json"
    if not sp.is_file():
        return False
    st = read_json_file(sp)
    if not st.get("active"):
        return False
    return owner_session(st) == str(rec.get("session_id", "")).strip()


def document_conflict(doc, sid: str, anchor=None):
    key = str(Path(doc).resolve())
    sid = str(sid or "").strip()
    for k, rec in (read_claims(anchor).get("documents") or {}).items():
        if str(Path(k).resolve()) != key:
            continue
        if str(rec.get("session_id", "")).strip() == sid:
            continue
        if live_claim(rec):
            return rec
    return None


def claim_document(doc, st: dict, anchor=None, force: bool = False):
    key = str(Path(doc).resolve())
    sid = owner_session(st)
    root = str(Path(st.get("task_root", "")).resolve())
    with 文件锁(runtime_dir(anchor) / "占用.lock"):
        d = read_claims(anchor)
        docs = {k: v for k, v in d["documents"].items() if live_claim(v)}
        rec = docs.get(key)
        if rec and str(rec.get("session_id", "")).strip() != sid and not force:
            return False, (f"文档 {key} 已由会话 {rec.get('session_id') or '无主'}"
                           f"（批次 {rec.get('batch', '')}）占用")
        docs[key] = {
            "task_root": root,
            "session_id": sid,
            "batch": st.get("batch", ""),
            "since": now_text(),
        }
        d["documents"] = docs
        write_claims(d, anchor)
    return True, ""


def release_documents(task_root, anchor=None) -> int:
    root = str(Path(task_root).resolve())
    with 文件锁(runtime_dir(anchor) / "占用.lock"):
        d = read_claims(anchor)
        keep = {
            k: v for k, v in d["documents"].items()
            if str(Path(v.get("task_root", "")).resolve()) != root
        }
        removed = len(d["documents"]) - len(keep)
        d["documents"] = keep
        write_claims(d, anchor)
    return removed


def purge_claims(anchor=None) -> int:
    with 文件锁(runtime_dir(anchor) / "占用.lock"):
        d = read_claims(anchor)
        keep = {k: v for k, v in d["documents"].items() if live_claim(v)}
        removed = len(d["documents"]) - len(keep)
        d["documents"] = keep
        write_claims(d, anchor)
    return removed


def concrete_outputs(text, root) -> list[str]:
    """把产出声明里长得像路径的部分解析成绝对路径；描述性文字不算。"""
    out = []
    for part in re.split(r"[、,，;；]", str(text or "")):
        s = part.strip().strip("`")
        if not s or not any(k in s for k in (".md", "/", "\\")):
            continue
        p = Path(s)
        out.append(str((p if p.is_absolute() else Path(root) / p).resolve()))
    return out
# F1 段授权落地：2026-12-14 定稿（定2）
