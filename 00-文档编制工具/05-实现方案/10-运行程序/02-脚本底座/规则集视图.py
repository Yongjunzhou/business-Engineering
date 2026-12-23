#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则集视图：读规则集第二部分的动作总表、适用分派表、提示词模板与回执表式。

所有消费方共用这一份解析与组装：
- 批次管理 发卡：按主笔步取视图，写进路由卡；
- 模型 3.0 审查起手参数：按审查路取视图，贴提示词块；
- 子代理闸、五查总跑、收工检查：核提示词块原文、指纹与执行单回执；
- 07-执行单据：视图模式生成与回执核对。

原文只存动作总表一处，视图由动作编号筛出，不改写、不摘要、不重排原行序。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 语法解析  # noqa: E402
from 路径登记 import path_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
RULE_DIR = ROOT / "00-文档编制工具" / "05-实现方案" / "20-判据资料" / "03-规则集"
RULE_FILES = {
    "01": RULE_DIR / "01-规则集-文风与表达.md",
    "02": RULE_DIR / "02-规则集-架构清单.md",
    "03": RULE_DIR / "03-规则集-过程与依据.md",
    "04": RULE_DIR / "05-规则集-检测与组织.md",
}
RULE_TITLES = {
    "01": "规则集 · 文风与表达",
    "02": "规则集 · 架构清单",
    "03": "规则集 · 过程与依据",
    "04": "规则集 · 检测与组织",
}
RULE_MEMBERS = {
    "01": ["01-规则集-文风与表达.md", "05-规则集-检测与组织.md"],
    "02": ["02-规则集-架构清单.md", "05-规则集-检测与组织.md"],
    "03": ["03-规则集-过程与依据.md", "04-规则集-内容与边界.md", "05-规则集-检测与组织.md"],
    "04": ["05-规则集-检测与组织.md"],
}
FILE_RULE_IDS = {
    "01-规则集-文风与表达.md": "01",
    "02-规则集-架构清单.md": "02",
    "03-规则集-过程与依据.md": "03",
    "04-规则集-内容与边界.md": "03",
    "05-规则集-检测与组织.md": "04",
}
ROLES = ("主笔", "过程质量审查代理", "文档质量审查代理", "规则核对者", "工具与钩子")
PROCESS_ROLE = "过程质量审查代理"
QUALITY_ROLE = "文档质量审查代理"
RULE_CHECK_ROLE = "规则核对者"
TOOL_ROLE = "工具与钩子"
_VIEW_PARAMS_FILE = path_of("checks.审查抽检")
ATTRIBUTION_FILE = path_of("rules.attribution")


def _load_view_trim() -> dict:
    """视图裁剪项只读归属表 view_trim；规则集 B.2 栏是副本，由回归核与表一致。"""
    try:
        d = json.loads(ATTRIBUTION_FILE.read_text(encoding="utf-8"))
        t = d.get("view_trim")
        return t if isinstance(t, dict) else {}
    except Exception:
        return {}


def _view_params() -> dict:
    try:
        d = json.loads(_VIEW_PARAMS_FILE.read_text(encoding="utf-8"))
        v = d.get("规则集视图")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


_VP = _view_params()
EMPTY_EVIDENCE = set(_VP.get("EMPTY_EVIDENCE") or ["无", "无问题", "已查", "已核对", "无异常", "—", "-", "/", "见上", "同上"])
PROCESS_MIN = int(_VP.get("PROCESS_MIN") or 3)
PROCESS_MAX = int(_VP.get("PROCESS_MAX") or 12)
QUALITY_MAX = int(_VP.get("QUALITY_MAX") or 10)
VIEW_ID_RE = re.compile(r"\b(\d{2}-[A-Za-z][A-Za-z0-9]*)\b")
ACTION_ID_RE = re.compile(r"\b(\d{2}-(?:\d{2}|F\d+)(?:-[A-Za-z]\d*)?)\b")
RECEIPT_COLS = tuple(_VP.get("RECEIPT_COLS") or ("序号", "动作原文", "适用判定", "证据位置", "不适用理由", "发现与处置"))
ACTION_VIEW_HEADER = tuple(_VP.get("ACTION_VIEW_HEADER") or ("序号", "编号", "对应章节", "执行动作", "通过判据", "跳过条件"))

_CACHE: dict[str, dict] = {}


def _sha8(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


def _sha8_text(text: str) -> str:
    return _sha8(text.encode("utf-8"))


def _cells(line: str) -> list[str]:
    return 语法解析.split_cells(line)


def _parse_tables_with_lines(lines: list[str]) -> list[dict]:
    return 语法解析.parse_tables_with_lines(lines)


def _col(header: list[str], *names: str) -> int:
    for i, h in enumerate(header):
        if any(n in h for n in names):
            return i
    return -1


def _find_action_table(tables: list[dict]) -> dict | None:
    for t in tables:
        h = t["header"]
        if (_col(h, "编号") >= 0
                and _col(h, "执行动作", "检查或执行动作") >= 0
                and _col(h, "通过判据") >= 0 and _col(h, "跳过条件") >= 0):
            return t
    return None


def _find_view_table(tables: list[dict]) -> dict | None:
    for t in tables:
        h = t["header"]
        if _col(h, "视图号") >= 0 and _col(h, "动作编号") >= 0:
            return t
    return None


def _find_receipt_table(tables: list[dict]) -> dict | None:
    for t in tables:
        h = t["header"]
        if (_col(h, "动作原文") >= 0 and _col(h, "适用判定") >= 0
                and _col(h, "证据位置") >= 0):
            return t
    return None


def _extract_prompt_template(lines: list[str]) -> str:
    """取 B.3 视图提示词段（原文）中的第一个 fenced code block。"""
    start = None
    for i, line in enumerate(lines):
        if "视图提示词段" in line:
            start = i + 1
            break
    if start is None:
        return ""
    in_block = False
    buf: list[str] = []
    for line in lines[start:]:
        if not in_block:
            if line.strip().startswith("```"):
                in_block = True
            continue
        if line.strip().startswith("```"):
            break
        buf.append(line.rstrip("\n"))
    return "\n".join(buf).strip("\n")


def _norm(text: str) -> str:
    s = str(text or "").replace("**", "").replace("`", "")
    return re.sub(r"\s+", "", s)


def resolve_path(rule: str | Path) -> Path:
    raw = str(rule or "").strip()
    if raw in RULE_FILES:
        return RULE_FILES[raw]
    if raw.endswith(".md") and raw in FILE_RULE_IDS:
        return RULE_DIR / raw
    if raw + ".md" in FILE_RULE_IDS:
        return RULE_DIR / (raw + ".md")
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / raw
    if p.is_file():
        return p
    if p.name in FILE_RULE_IDS and (RULE_DIR / p.name).is_file():
        return RULE_DIR / p.name
    m = re.match(r"^(\d{2})", p.name)
    if m and m.group(1) in RULE_FILES:
        return RULE_FILES[m.group(1)]
    return p


def rule_id_of(rule: str | Path) -> str:
    raw = str(rule or "").strip()
    if raw in RULE_FILES:
        return raw
    name = Path(raw).name
    if name in FILE_RULE_IDS:
        return FILE_RULE_IDS[name]
    if not name.endswith(".md") and name + ".md" in FILE_RULE_IDS:
        return FILE_RULE_IDS[name + ".md"]
    m = re.match(r"^(\d{2})", name)
    return m.group(1) if m and m.group(1) in RULE_FILES else ""


def _parse_action_file(lines: list[str], rid: str, res: dict, filename: str = "") -> tuple:
    """把一文件 B.1 动作表并入 res；返回 (range 或 None, 有无动作表)。

    B.1 只写动作本体五列，或 05 号加落地检查一列。原序号、适用角色、适用环节、
    落地检查以及 -Q 副本由解析器按表与视图派生。
    """
    tables = _parse_tables_with_lines(lines)
    at = _find_action_table(tables)
    if at is None:
        return None, False
    h = at["header"]
    ci = {
        "id": _col(h, "编号"),
        "no": _col(h, "原序号", "序号"),
        "role": _col(h, "适用角色"),
        "stage": _col(h, "适用环节"),
        "section": _col(h, "对应章节"),
        "text": _col(h, "执行动作", "检查或执行动作"),
        "criterion": _col(h, "通过判据"),
        "skip": _col(h, "跳过条件"),
        "landing": _col(h, "落地检查"),
    }

    def cell(cells: list[str], k: str) -> str:
        i = ci[k]
        return cells[i].strip() if 0 <= i < len(cells) else ""

    seq = 0
    for ln, cells in at["rows"]:
        if not any(str(c).strip() for c in cells):
            continue
        aid = cell(cells, "id")
        if not aid:
            continue
        if rid and not aid.startswith(rid + "-"):
            continue
        if aid in res["actions"]:
            res["errors"].append(f"动作编号重复：{aid}")
            continue
        seq += 1
        raw_no = cell(cells, "no")
        m = re.search(r"\d+", raw_no) if raw_no else None
        if m:
            no = int(m.group(0))
        else:
            m2 = re.match(r"^\d{2}-(\d+)", aid)
            no = int(m2.group(1)) if m2 else seq
        res["actions"][aid] = {
            "id": aid, "no": no, "role": cell(cells, "role"), "stage": cell(cells, "stage"),
            "section": cell(cells, "section"), "text": cell(cells, "text"),
            "criterion": cell(cells, "criterion"), "skip": cell(cells, "skip"),
            "landing": cell(cells, "landing"),
            "line": ln, "raw": lines[ln - 1].strip(),
            "_file": filename,
        }
    return (at["start"], at["end"]), True


def _parse_view_file(lines: list[str], rid: str, res: dict) -> bool:
    """把一文件 B.2 适用分派表并入 res；返回有无视图表。"""
    tables = _parse_tables_with_lines(lines)
    vt = _find_view_table(tables)
    if vt is None:
        return False
    h = vt["header"]
    i_vid = _col(h, "视图号")
    i_role = _col(h, "使用角色")
    i_stage = _col(h, "适用环节")
    i_acts = _col(h, "动作编号")
    i_prompt = _col(h, "提示词段")
    i_rec = _col(h, "回执落点", "回执")
    i_nj = _col(h, "不判机械子项")
    for ln, cells in vt["rows"]:
        if not any(str(c).strip() for c in cells):
            continue

        def cell2(i: int) -> str:
            return cells[i].strip() if 0 <= i < len(cells) else ""

        vid = cell2(i_vid)
        if not vid:
            continue
        if rid and not vid.startswith(rid + "-"):
            continue
        if vid in res["views"]:
            res["errors"].append(f"视图号重复：{vid}")
            continue
        ids = ACTION_ID_RE.findall(cell2(i_acts))
        ids = sorted(dict.fromkeys(ids), key=lambda x: res["actions"].get(x, {}).get("no", 999))
        res["views"][vid] = {
            "view_id": vid, "role": cell2(i_role), "stage": cell2(i_stage),
            "action_ids": ids, "prompt_ref": cell2(i_prompt),
            "receipt_path": cell2(i_rec),
            "not_judged": (cell2(i_nj) if i_nj >= 0 else ""),
            "trim_cell": (cell2(i_nj) if i_nj >= 0 else None),
            "line": ln,
        }
    return True


def parse_rule_set(rule: str | Path, use_cache: bool = True) -> dict:
    p = resolve_path(rule)
    key = str(p.resolve()) if p.exists() else str(p)
    if use_cache and key in _CACHE:
        return _CACHE[key]
    raw = str(rule or "").strip()
    rid = ""
    if raw in RULE_FILES:
        rid = raw
    elif p.name in FILE_RULE_IDS:
        rid = FILE_RULE_IDS[p.name]
    elif raw.endswith(".md") and raw in FILE_RULE_IDS:
        rid = FILE_RULE_IDS[raw]
    res: dict = {"id": rid or rule_id_of(p), "path": p, "errors": [],
                 "actions": {}, "views": {}, "action_order": [],
                 "view_order": [], "prompt_template": "",
                 "receipt_header": list(RECEIPT_COLS),
                 "action_table_range": None, "sha8": "", "lines": []}
    members = [RULE_DIR / n for n in RULE_MEMBERS.get(rid, [])] if rid else []
    if not members:
        members = [p]
    if not p.is_file():
        res["errors"].append(f"规则集不存在：{p}")
        return res
    if rid and p not in members:
        members = [p] + [x for x in members if x != p]

    readers = []
    for mf in members:
        if not mf.is_file():
            continue
        data = mf.read_bytes()
        from 依赖守卫 import decode_bytes
        lines = decode_bytes(data).splitlines()
        readers.append((mf, data, lines))
    if not readers:
        res["errors"].append(f"规则集不存在：{p}")
        return res
    # 主文件指纹与行
    for mf, data, lines in readers:
        if mf.resolve() == p.resolve():
            res["sha8"] = _sha8(data)
            res["lines"] = lines
            break
    else:
        mf, data, lines = readers[0]
        res["sha8"] = _sha8(data)
        res["lines"] = lines

    any_action_table = False
    for mf, data, lines in readers:
        rng, has = _parse_action_file(lines, rid, res, mf.name)
        if has:
            any_action_table = True
            if res["action_table_range"] is None:
                res["action_table_range"] = rng
    if not any_action_table:
        res["errors"].append("缺 B.1 动作总表（需有编号、执行动作、通过判据、跳过条件列）")

    any_view_table = False
    for mf, data, lines in readers:
        if _parse_view_file(lines, rid, res):
            any_view_table = True
    _derive_actions(res, rid)
    if rid in ("01", "02", "03"):
        trim_map = _load_view_trim()
        for vid, v in res["views"].items():
            v["not_judged"] = str(trim_map.get(vid, "—") or "—").strip()
    res["view_order"] = list(res["views"])
    if rid in ("01", "02", "03") and not any_view_table:
        res["errors"].append("缺 B.2 适用分派表（需有视图号、动作编号列）")

    for mf, data, lines in readers:
        tmpl = _extract_prompt_template(lines)
        if tmpl and not res["prompt_template"]:
            res["prompt_template"] = tmpl
        rt = _find_receipt_table(_parse_tables_with_lines(lines))
        if rt is not None and res["receipt_header"] == list(RECEIPT_COLS):
            res["receipt_header"] = rt["header"]
    if rid in ("01", "02", "03"):
        if not res["prompt_template"]:
            res["errors"].append("缺 B.3 视图提示词段（原文）代码块")
        if res["receipt_header"] == list(RECEIPT_COLS):
            # 可能在 B.4 中给出与默认同名的表头；只有完全没找到时补错误
            pass

    _validate_views(res)
    if use_cache:
        _CACHE[key] = res
    return res


def _derive_actions(r: dict, rid: str) -> None:
    """派生 B.1 删去的行与列：-Q 副本、适用角色、适用环节、落地检查与默认跳过条件。"""
    actions = r.get("actions") or {}
    views = r.get("views") or {}
    if not r.get("view_order"):
        r["view_order"] = list(views)

    def role_for(a: dict) -> str:
        aid = a["id"]
        fn = str(a.get("_file") or "")
        if "05-规则集" in fn:
            return TOOL_ROLE
        if "03-规则集" in fn or "04-规则集" in fn:
            return PROCESS_ROLE
        if aid.endswith("-Q"):
            return QUALITY_ROLE
        return "主笔"

    # -Q 副本：按文档质量审查视图引用的编号，从主行生成
    for vid in r.get("view_order") or []:
        v = views.get(vid) or {}
        for aid in v.get("action_ids") or []:
            if not aid.endswith("-Q") or aid in actions:
                continue
            base = actions.get(aid[:-2])
            if base is None:
                r["errors"].append(f"缺主行动作，无法派生 {aid}")
                continue
            a = dict(base)
            a["id"] = aid
            actions[aid] = a
    # 兼容视图在 actions 建好后补 action_ids 顺序；先确保 -Q 已建
    for a in actions.values():
        aid = a["id"]
        if not a.get("role"):
            a["role"] = role_for(a)
        if a["role"] not in ROLES:
            r["errors"].append(f"{aid} 适用角色不合：{a['role'] or '空'}")
        # 适用环节由视图并集派生
        stages: list[str] = []
        for vid in r.get("view_order") or []:
            v = views.get(vid) or {}
            if aid in (v.get("action_ids") or []):
                st = str(v.get("stage") or "").strip()
                if st and st not in stages:
                    stages.append(st)
        a["stage"] = "；".join(stages) if stages else ("—" if a["role"] == TOOL_ROLE else "")
        if a["role"] != TOOL_ROLE and not a["stage"]:
            r["errors"].append(f"{aid} 缺适用环节")
        # 落地检查
        if not str(a.get("landing") or "").strip():
            if a["role"] == TOOL_ROLE:
                r["errors"].append(f"{aid} 工具与钩子动作缺落地检查")
            elif a["role"] == "主笔":
                a["landing"] = "执行单回执"
            else:
                a["landing"] = "执行单回执；D-5-3 审查回执"
        # 跳过条件默认值
        if not str(a.get("skip") or "").strip():
            fn = str(a.get("_file") or "")
            if "01-规则集" in fn or "02-规则集" in fn:
                a["skip"] = "每轮都要执行。"
            elif "03-规则集" in fn or "04-规则集" in fn:
                a["skip"] = "每轮都要查。"
    # 视图内动作按原序号升序重排（含派生 -Q 行）
    for vid in r.get("view_order") or []:
        v = views.get(vid) or {}
        ids = v.get("action_ids") or []
        v["action_ids"] = sorted(ids, key=lambda x: actions.get(x, {}).get("no", 999))
    if rid and actions:
        r["action_order"] = sorted(actions, key=lambda x: actions[x]["no"])


def _validate_views(r: dict) -> None:
    for vid, v in r.get("views", {}).items():
        ids = v["action_ids"]
        if not ids:
            r["errors"].append(f"{vid} 没有动作编号")
            continue
        role = v["role"]
        stage = v["stage"]
        n = len(ids)
        if role in (QUALITY_ROLE, "文档质量审查") or "质量维度" in stage or "文档质量审查" in stage:
            cap = QUALITY_MAX
        elif role in (PROCESS_ROLE, "过程符合性审查", "过程符合性审查代理") or "过程审查" in stage or "代理审查" in stage:
            cap = PROCESS_MAX
        else:
            cap = 999
        if n < PROCESS_MIN and cap != 999:
            r["errors"].append(f"{vid} 条数 {n} 少于 {PROCESS_MIN} 条")
        if n > cap:
            r["errors"].append(f"{vid} 条数 {n} 超过上限 {cap} 条")
        for aid in ids:
            a = r.get("actions", {}).get(aid)
            if a is None:
                r["errors"].append(f"{vid} 引用不存在的动作编号 {aid}")
                continue
            if a["role"] == TOOL_ROLE:
                r["errors"].append(f"{vid} 收进了工具与钩子动作 {aid}")
            if role != RULE_CHECK_ROLE and a["role"] != role:
                r["errors"].append(f"{vid} 角色 {role} 与动作 {aid} 角色 {a['role']} 不符")
        ordered = sorted(ids, key=lambda x: r["actions"].get(x, {}).get("no", 999))
        if ordered != ids:
            r["errors"].append(f"{vid} 动作编号未按原序号升序")


def list_views(rule: str | Path) -> list[dict]:
    r = parse_rule_set(rule)
    return [r["views"][v] for v in r["view_order"]]


def get_view(rule: str | Path, view_id: str) -> dict | None:
    r = parse_rule_set(rule)
    return (r.get("views") or {}).get(str(view_id or "").strip())


def extract_view_ids(text: str) -> list[str]:
    return list(dict.fromkeys(VIEW_ID_RE.findall(str(text or ""))))


def extract_action_ids(text: str) -> list[str]:
    return list(dict.fromkeys(ACTION_ID_RE.findall(str(text or ""))))


def views_for_review(rule: str | Path, review_class: str = "",
                     criteria: str = "", face: str = "") -> list[dict]:
    """按判据栏的视图号或检查面取视图；判据栏没有时按检查面匹配。"""
    r = parse_rule_set(rule)
    ids = extract_view_ids(criteria)
    out = [r["views"][x] for x in ids if x in r.get("views", {})]
    if out:
        return out
    if face:
        for vid in r["view_order"]:
            v = r["views"][vid]
            if face in v["stage"]:
                out.append(v)
        return out
    return []


def views_for_step(rule: str | Path, step_id: str) -> list[dict]:
    """主笔步视图：适用角色为主笔且适用环节含该步号。"""
    r = parse_rule_set(rule)
    sid = str(step_id or "").strip()
    out: list[dict] = []
    for vid in r["view_order"]:
        v = r["views"][vid]
        if v["role"] != "主笔" and not v["stage"].startswith("主笔写作"):
            continue
        if sid and (sid in v["stage"] or re.search(rf"第\s*{re.escape(sid)}\s*步", v["stage"])):
            out.append(v)
    return out


def _action_table_lines(r: dict, view: dict) -> list[str]:
    header = "| " + " | ".join(ACTION_VIEW_HEADER) + " |"
    sep = "|" + "|".join("---" for _ in ACTION_VIEW_HEADER) + "|"
    out = [header, sep]
    n = 0
    for aid in view["action_ids"]:
        a = r["actions"][aid]
        n += 1
        vals = [str(n), aid, a["section"], a["text"], a["criterion"], a["skip"]]
        out.append("| " + " | ".join(vals) + " |")
    return out


def _receipt_table_lines(r: dict, view: dict) -> list[str]:
    header = "| " + " | ".join(RECEIPT_COLS) + " |"
    sep = "|" + "|".join("---" for _ in RECEIPT_COLS) + "|"
    out = [header, sep]
    n = 0
    for aid in view["action_ids"]:
        a = r["actions"][aid]
        n += 1
        out.append(f"| {n} | {a['text']} | | | | |")
    return out


def _view_core(r: dict, view: dict) -> str:
    lines: list[str] = []
    lines.append("## 一、提示词")
    lines.append("")
    lines.append(r["prompt_template"])
    lines.append("")
    not_judged = str(view.get("not_judged") or "").strip()
    if not_judged and not_judged != "—":
        lines.append("本视图不判以下已由脚本或机械预检判的机械子项，只判语义项：" + not_judged)
        lines.append("")
    lines.append("## 二、动作表")
    lines.append("")
    lines.extend(_action_table_lines(r, view))
    lines.append("")
    lines.append("## 三、执行回执")
    lines.append("")
    lines.extend(_receipt_table_lines(r, view))
    return "\n".join(lines).strip("\n") + "\n"


def action_table_lines(rule: str | Path, view_id: str) -> list[str]:
    r = parse_rule_set(rule)
    v = (r.get("views") or {}).get(str(view_id or "").strip())
    if v is None:
        raise KeyError(f"未知视图：{view_id}")
    return _action_table_lines(r, v)


def receipt_table_lines(rule: str | Path, view_id: str) -> list[str]:
    r = parse_rule_set(rule)
    v = (r.get("views") or {}).get(str(view_id or "").strip())
    if v is None:
        raise KeyError(f"未知视图：{view_id}")
    return _receipt_table_lines(r, v)


REGISTRY_PATH = path_of("rules.step_registry")


def view_info(rule: str | Path, view_id: str) -> dict:
    r = parse_rule_set(rule)
    vid = str(view_id or "").strip()
    v = (r.get("views") or {}).get(vid)
    if v is None:
        return {}
    try:
        src = r["path"].resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        src = r["path"].as_posix()
    return {"rule": r.get("id") or rule_id_of(rule), "view_id": vid,
            "role": v.get("role"), "stage": v.get("stage"),
            "source": src, "source_range": view_source_range(rule, vid),
            "rule_fp": r.get("sha8", ""),
            "view_fp": view_fingerprint(rule, vid),
            "receipt": v.get("receipt_path", ""),
            "blocks": len(v.get("action_ids") or [])}


def step_views(step_id: str) -> list[dict]:
    """按 01-步骤规则表.json 的 step_views 表取该步主笔写作视图信息。"""
    try:
        reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    groups = ((reg.get("step_views") or {}).get("steps") or {}).get(str(step_id)) or []
    out: list[dict] = []
    for g in groups:
        rule = str(g.get("rule") or "").strip()
        for vid in g.get("views") or []:
            info = view_info(rule, str(vid))
            if info:
                out.append(info)
    return out


def view_fingerprint(rule: str | Path, view_id: str) -> str:
    r = parse_rule_set(rule)
    v = r.get("views", {}).get(str(view_id or "").strip())
    if v is None:
        return ""
    return _sha8_text(_view_core(r, v))


def view_source_range(rule: str | Path, view_id: str) -> str:
    r = parse_rule_set(rule)
    v = r.get("views", {}).get(str(view_id or "").strip())
    if v is None or not r.get("action_table_range"):
        return ""
    start, end = r["action_table_range"]
    return f"B.1 第 {start}-{end} 行"


def render_prompt_block(rule: str | Path, view_id: str) -> str:
    r = parse_rule_set(rule)
    vid = str(view_id or "").strip()
    v = r.get("views", {}).get(vid)
    if v is None:
        raise KeyError(f"未知视图：{vid}")
    rel = r["path"]
    try:
        rel_s = rel.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        rel_s = rel.as_posix()
    fp = view_fingerprint(rule, vid)
    rng = view_source_range(rule, vid)
    core = _view_core(r, v)
    meta = (f"> 视图：{vid}｜使用角色：{v['role']}｜适用环节：{v['stage']}｜"
            f"规则集：{rel_s}｜规则集指纹：{r['sha8']}｜源行段：{rng}｜视图内容指纹：{fp}")
    return f"# 执行单提示词块 · {vid}\n\n{meta}\n\n{core}"


def normalize_block_text(text: str) -> str:
    return "\n".join(line.strip() for line in str(text or "").splitlines() if line.strip())


def verify_block(rule: str | Path, view_id: str, text: str) -> tuple[bool, str]:
    """核所贴提示词块与规则集正本逐字一致，且指纹对得上。"""
    try:
        want = render_prompt_block(rule, view_id)
    except KeyError as exc:
        return False, str(exc)
    if not normalize_block_text(want) in normalize_block_text(text):
        return False, f"提示词块 {view_id} 与规则集正本不一致或缺失"
    r = parse_rule_set(rule)
    v = (r.get("views") or {}).get(str(view_id or "").strip())
    if v is None:
        return False, f"视图不存在：{view_id}"
    return True, ""


def _receipt_text_from(receipt) -> str:
    if isinstance(receipt, Path):
        return receipt.read_text(encoding="utf-8", errors="replace") if receipt.is_file() else ""
    s = str(receipt or "")
    p = Path(s)
    if "\n" not in s and p.is_file():
        return p.read_text(encoding="utf-8", errors="replace")
    return s


def check_receipt(rule: str | Path, view_id: str, receipt, structure_only: bool = False) -> list[str]:
    """核执行单回执：行数、序号、动作原文、适用判定、证据位置与不适用理由。"""
    return check_receipt_views([(rule, view_id)], receipt, structure_only=structure_only)


def check_receipt_views(view_pairs, receipt, structure_only: bool = False) -> list[str]:
    """核合并视图或单视图执行单回执：各视图动作按序拼接成期望行，接受一张合并表或按视图顺序的多张表。"""
    expected = []
    for rule, view_id in view_pairs:
        r = parse_rule_set(rule)
        vid = str(view_id or "").strip()
        v = r.get("views", {}).get(vid)
        if v is None:
            return [f"未知视图：{vid}"]
        expected += [r["actions"][aid] for aid in v["action_ids"]]
    text = _receipt_text_from(receipt)
    label = "、".join(str(v) for _r, v in view_pairs)
    if not text.strip():
        return [f"执行单回执缺失或为空：{label}"]
    tables = _parse_tables_with_lines(text.splitlines())
    need = ("动作原文", "适用判定", "证据位置", "不适用理由", "发现与处置")
    rtables = []
    for t in tables:
        h = t["header"]
        if (_col(h, "动作原文") >= 0 and _col(h, "适用判定") >= 0
                and _col(h, "证据位置") >= 0 and _col(h, "不适用理由") >= 0):
            rtables.append(t)
    if not rtables:
        return ["回执里找不到执行回执表（需有 序号、动作原文、适用判定、证据位置、不适用理由、发现与处置 列）"]
    problems: list[str] = []
    all_rows: list[tuple[int, list[str]]] = []
    for t in rtables:
        h = t["header"]
        cols = {n: _col(h, n) for n in ("序号", "动作原文", "适用判定", "证据位置", "不适用理由", "发现与处置")}
        missing = [n for n, i in cols.items() if i < 0]
        if missing:
            problems.append("回执表缺列：" + "、".join(missing))
            continue
        rows = [(ln, cells) for ln, cells in t["rows"] if any(str(c).strip() for c in cells)]
        numbers = []
        for ln, cells in rows:
            raw_no = cells[cols["序号"]].strip() if cols["序号"] < len(cells) else ""
            if raw_no.isdigit():
                numbers.append(int(raw_no))
            else:
                problems.append(f"第 {ln} 行：序号不是数字：{raw_no or '空'}")
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            problems.append("序号不连续：应为 1 至 %d 连续编号，实为 %s"
                            % (len(rows), "、".join(str(x) for x in numbers)))
        if len(numbers) != len(set(numbers)):
            problems.append("序号有重号")
        all_rows += rows
    if len(all_rows) != len(expected):
        problems.append(f"行数不对：视图 {label} 有 {len(expected)} 条动作，回执有 {len(all_rows)} 行")
    for idx, (ln, cells) in enumerate(all_rows, start=1):
        def cell(i: int) -> str:
            return cells[i].strip() if 0 <= i < len(cells) else ""
        # find the column indices of the table this row belongs to: rows stored raw, but column order same as header; use generic positions
        # Since all tables have identical registered header order, locate by row's table header is skipped; rely on order below.
        pass
    # Re-run per-table row validation with its own header indices, in global expected order.
    idx = 0
    for t in rtables:
        h = t["header"]
        cols = {n: _col(h, n) for n in ("序号", "动作原文", "适用判定", "证据位置", "不适用理由", "发现与处置")}
        if any(i < 0 for i in cols.values()):
            continue
        rows = [(ln, cells) for ln, cells in t["rows"] if any(str(c).strip() for c in cells)]
        for ln, cells in rows:
            idx += 1
            def cell(name: str) -> str:
                i = cols[name]
                return cells[i].strip() if 0 <= i < len(cells) else ""
            if idx <= len(expected):
                exp = expected[idx - 1]
                if _norm(cell("动作原文")) != _norm(exp["text"]):
                    problems.append(f"第 {ln} 行：动作原文与动作表 {exp['id']} 不一致，按改写处理")
            if structure_only:
                continue
            verdict = cell("适用判定")
            if verdict not in ("适用", "不适用"):
                problems.append(f"第 {ln} 行：适用判定应填「适用」或「不适用」，实为「{verdict or '空'}」")
                continue
            if verdict == "适用":
                ev = cell("证据位置")
                if not ev or ev in EMPTY_EVIDENCE:
                    problems.append(f"第 {ln} 行：适用行缺证据位置，按没有执行处理")
            else:
                if not cell("不适用理由"):
                    problems.append(f"第 {ln} 行：不适用行缺理由")
    return problems

def make_execution_receipt_text(rule: str | Path, view_id: str,
                                title: str = "") -> str:
    """生成一张空执行单回执，供工具与测试用；不写文件。"""
    r = parse_rule_set(rule)
    v = r.get("views", {}).get(str(view_id or "").strip())
    if v is None:
        raise KeyError(f"未知视图：{view_id}")
    lines = [f"# 执行单回执 · {view_id}", ""]
    if title:
        lines += [f"> {title}", ""]
    lines.extend(_receipt_table_lines(r, v))
    return "\n".join(lines) + "\n"


def ruleset_errors(rule: str | Path) -> list[str]:
    return list(parse_rule_set(rule).get("errors") or [])
