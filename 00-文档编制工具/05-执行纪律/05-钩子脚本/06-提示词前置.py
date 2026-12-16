#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置：每次提交判任务类型，按类型注入内容。

活动批次：注入步骤卡，并跑入口预检（五查；有承重句表与成品时再跑 77 号）。
无批次而像依据指南编制：出开工确认卡（含「是否严格按照指南运行？」一问，经
systemMessage 给用户看、additionalContext 进模型上下文），写入待确认状态；
下一句「是」查七件，齐则跑 11 号批次开工，不齐只列缺项；「不是」清状态。
其余：不预检，提示词原样交给模型。

不判语义；活动批次缺 指南执行.json、清单或当前步时退 2。
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import ensure_stdio, run_checks  # noqa: E402
from 段授权模型 import grade_consistency_problem  # noqa: E402


def _prompt_ledger() -> Path:
    return (Path(__file__).resolve().parents[3]
            / ".ai-agent" / "work" / ".运行态" / "提示词事件.jsonl")


def record_prompt(data: dict) -> None:
    """把带「豁免」字样的用户提示词记成事件；只有肯定语气的才标为请求。

    这份台账只由本钩子写，AI 不得直写；37 号登记豁免时凭此核对原话。
    """
    prompt = str(data.get("prompt") or "")
    if "豁免" not in prompt:
        return
    neg = bool(re.search(
        r"(不要|禁止|杜绝|不许|不得|别再|不能|勿|杜绝)[^。；\n]{0,12}豁免",
        prompt))
    pos = (not neg) and bool(re.search(
        r"(要求|批准|同意|允许|这次|本轮|可以|走|给|准)[^。；\n]{0,12}豁免",
        prompt))
    ts = datetime.now()
    rec = {
        "event": "prompt",
        "ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "session_id": str(data.get("session_id") or ""),
        "nonce": hashlib.sha256(
            (prompt + str(data.get("session_id") or "") + ts.isoformat()).encode("utf-8")
        ).hexdigest()[:8],
        "prompt_sha": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "prompt": prompt,
        "exemption_requested": pos,
    }
    p = _prompt_ledger()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        return


ROOT = Path(__file__).resolve().parents[3]
TOOL = Path(__file__).resolve().parents[1] / "01-工作脚本" / "03-逐步执行" / "77-承重句签收.py"

AUTHORING_SKILLS = re.compile(r"/(?:doc-authoring|next-chapter)\b")
WRITE_VERB = r"(?<![填书描抄默])写"
AUTHORING_VERBS = re.compile(
    r"(编制|撰写|新编|重写|改写|修订|起草|编写|写一份|写份|" + WRITE_VERB + ")")
DOC_TARGET = re.compile(
    r"(\.md\b|00-文档编制工具|报告|书稿|教材|手册|规范|文档|skill|"
    r"第[一二三四五六七八九十\d]+章|这份文档|该文档)")
QUESTION = re.compile(r"(分析|解释|为什么|是什么|怎么理解|讨论|评估|看看|判断)")
DISCUSS = re.compile(r"(先记着|后续再处理|这个问题|怎么办|有的[\s\S]{0,30}有的|是不是|能不能)")
# 问「怎么没有提示」「要不要改设置」这类元问题是讨论，不是编制任务。
META_Q = re.compile(
    r"(提示|确认卡|开工确认|入口预检|钩子|脚本|设置)")
META_ASK = re.compile(
    r"(怎么|为什么|为何|怎么没有|没有提示|是不是|是否|有没有|怎么办)")

# 依据某某手册、指南、作业指南、编制手册、编制指南、通用指南等编制文档，
# 不论文档类型是否写出，都要出开工确认卡。
REF_GUIDE = re.compile(
    r"(?:依据|根据|按照|遵照|参照|依照|按|照|依)\s*[^，。；\n]{0,60}?"
    r"(?:手册|指南|规范|规程|规则集)")
REF_GUIDE_VERB = (
    r"(?:编制(?!手册|指南)|撰写|新编|重写|改写|修订|起草|编写(?!手册|指南)"
    r"|写一份|写份|" + WRITE_VERB + ")")
REF_GUIDE_SPAN = re.compile(
    r"(?:依据|根据|按照|遵照|参照|依照|按|照|依)\s*"
    r"([^，。；\n]{1,80}?)(?=" + REF_GUIDE_VERB + r"|[，。；\n]|$)")
DOC_SPAN = re.compile(
    r"(?:重写|改写|修订|编制|撰写|新编|起草|编写|写一份|写份|" + WRITE_VERB + r")\s*"
    r"([^，。；\n]{1,80})")
CONTEXT_BLOCK = re.compile(
    r"<(ide_opened_file|ide_selection|system-reminder)>[\s\S]*?</\1>")
# 后台任务完成通知、子代理消息与钩子回注不是用户开口，不得当编制任务判。
NON_USER_NOTICE = re.compile(
    r"<task-notification>|SYSTEM NOTIFICATION - NOT USER INPUT"
    r"|Another Claude session sent a message:"
    r"|UserPromptSubmit hook additional context:"
    r"|This is an automated background-task event")

PENDING = ROOT / ".ai-agent" / "work" / ".运行态" / "开工确认.json"
PENDING_TTL = 600

GUIDE_DIR = ROOT / "00-文档编制工具" / "00-指南手册"

GUIDES = (
    (re.compile(r"方法与概念解析|概念解析|解析报告"),
     "00-文档编制工具/00-指南手册/14-方法与概念解析编制手册.md",
     "14 号《方法与概念解析编制手册》"),
    (re.compile(r"研究报告"),
     "00-文档编制工具/00-指南手册/11-通用研究报告编制手册.md",
     "11 号《通用研究报告编制手册》"),
    (re.compile(r"问题与方案"),
     "00-文档编制工具/00-指南手册/15-问题与方案报告编制手册.md",
     "15 号《问题与方案报告编制手册》"),
    (re.compile(r"产品数据规范"),
     "00-文档编制工具/00-指南手册/12-产品数据规范编制手册.md",
     "12 号《产品数据规范编制手册》"),
    (re.compile(r"产品数据"),
     "00-文档编制工具/00-指南手册/13-产品数据范例编制手册.md",
     "13 号《产品数据范例编制手册》"),
    (re.compile(r"书稿|第[一二三四五六七八九十\d]+章"),
     "00-文档编制工具/00-指南手册/51-通用书稿逐章编制手册.md",
     "51 号《通用书稿逐章编制手册》"),
    (re.compile(r"skill|技能包"),
     "00-文档编制工具/00-指南手册/16-人类与AI共用skill编制手册.md",
     "16 号《人类与AI共用skill编制手册》"),
)

# 指南名称词到手册文件的映射；编号写法另由目录扫描解析。
GUIDE_ALIASES = (
    (re.compile(r"通用指南|文档编制通用指南|00\s*号"), "00"),
    (re.compile(r"路由说明|路由"), "01"),
    (re.compile(r"通用模型|文档编制通用模型"), "05"),
    (re.compile(r"落地方案"), "07"),
    (re.compile(r"分层与调用接口"), "04"),
)

AFFIRM = re.compile(r"^(是|好|可以|同意|开工|确认|行|ok|OK)[。！!，,\s]*$")
DENY = re.compile(r"^(不是|不|取消|不开工|暂不|先不|否)[。！!，,\s]*$")
DOC_RE = re.compile(r"[\w\-./一-鿿]+\.md")

SEVEN = (
    ("七样参数", (r"七样参数", r"所写文档[\s\S]{0,80}上位依据")),
    ("阶段产出表", (r"阶段产出",)),
    ("依据登记", (r"依据登记",)),
    ("等级登记", (r"等级登记", r"质量等级")),
    ("风险登记", (r"风险登记", r"风险级")),
    ("停点清单", (r"停点清单",)),
    ("清单冻结回执", (r"冻结",)),
)


def read_pending() -> dict | None:
    try:
        rec = json.loads(PENDING.read_text(encoding="utf-8"))
    except Exception:
        return None
    if float(rec.get("expires_at") or 0) < time.time():
        clear_pending()
        return None
    return rec


def write_pending(rec: dict) -> None:
    try:
        PENDING.parent.mkdir(parents=True, exist_ok=True)
        PENDING.write_text(json.dumps(rec, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    except Exception:
        return


def clear_pending() -> None:
    try:
        PENDING.unlink()
    except Exception:
        return


def clean_prompt(prompt: str) -> str:
    """去掉 IDE 注入的已打开文件与选区块，只留用户这句话。"""
    return CONTEXT_BLOCK.sub("", prompt).strip()


def manual_catalog() -> dict[str, tuple[str, str, Path]]:
    """扫指南手册目录，按两位编号建表；返回相对路径、显示名与路径。"""
    cat: dict[str, tuple[str, str, Path]] = {}
    if not GUIDE_DIR.is_dir():
        return cat
    for p in sorted(GUIDE_DIR.glob("*.md")):
        m = re.match(r"(\d{2})-(.+)\.md$", p.name)
        if not m:
            continue
        num, title = m.group(1), m.group(2)
        try:
            rel = str(p.relative_to(ROOT))
        except ValueError:
            rel = str(p)
        cat[num] = (rel, f"{num} 号《{title}》", p)
    return cat


def resolve_manual(text: str, catalog: dict[str, tuple[str, str, Path]]) -> tuple[str, str] | None:
    """把一句话里的手册引用解析到文件：先看 .md 路径，再看编号，再看别名与关键词。"""
    for m in re.finditer(r"[\w\-./一-鿿]+\.md", text):
        raw = m.group(0)
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT / raw
        if p.is_file():
            for rel, name, mp in catalog.values():
                if mp.resolve() == p.resolve():
                    return rel, name
            try:
                return str(p.resolve().relative_to(ROOT)), raw
            except ValueError:
                return str(p.resolve()), raw
    for m in re.finditer(r"(?<!\d)(\d{2})(?!\d)", text):
        num = m.group(1)
        if num in catalog:
            return catalog[num][0], catalog[num][1]
    for rel, name, mp in catalog.values():
        title = mp.stem.split("-", 1)[1] if "-" in mp.stem else mp.stem
        if title and title in text:
            return rel, name
    for pat, num in GUIDE_ALIASES:
        if pat.search(text) and num in catalog:
            return catalog[num][0], catalog[num][1]
    for pat, path, name in GUIDES:
        if pat.search(text):
            return path, name
    return None


def resolve_doc_file(text: str, catalog: dict[str, tuple[str, str, Path]]) -> tuple[str, str] | None:
    """把文档指称解析成已有手册文件；只认手册名或编号，不把报告类型当文件。"""
    if ("手册" not in text and "指南" not in text
            and not re.search(r"(?<!\d)\d{2}\s*号", text)):
        return None
    for m in re.finditer(r"[\w\-./一-鿿]+\.md", text):
        raw = m.group(0)
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT / raw
        if p.is_file():
            return str(p.resolve()), raw
    for m in re.finditer(r"(?<!\d)(\d{2})(?!\d)", text):
        num = m.group(1)
        if num in catalog:
            rel, _name, p = catalog[num]
            return str(p.resolve()), rel
    for rel, _name, mp in catalog.values():
        title = mp.stem.split("-", 1)[1] if "-" in mp.stem else mp.stem
        if title and title in text:
            return str(mp.resolve()), rel
    for pat, num in GUIDE_ALIASES:
        if pat.search(text) and num in catalog:
            rel, _name, p = catalog[num]
            return str(p.resolve()), rel
    return None


def infer_guide(prompt: str) -> tuple[str, str]:
    text = clean_prompt(prompt)
    catalog = manual_catalog()
    m = REF_GUIDE_SPAN.search(text)
    if m:
        got = resolve_manual(m.group(1), catalog)
        if got:
            return got
        raw = m.group(1).strip()
        if raw:
            return "", f"{raw}（未对应到文件）"
    # 没写「依据」时，把正在被编写的手册从取指南的文本里摘掉，
    # 免得把「重写 14 号手册」里的 14 当成指南。
    fallback = text
    dm = DOC_SPAN.search(text)
    if dm and resolve_doc_file(dm.group(1), catalog):
        fallback = text[:dm.start(1)] + " " + text[dm.end(1):]
    got = resolve_manual(fallback, catalog)
    if got:
        return got
    return "", "未定"


def infer_doc(prompt: str, cwd: Path) -> tuple[str, str]:
    text = clean_prompt(prompt)
    catalog = manual_catalog()
    for m in DOC_SPAN.finditer(text):
        got = resolve_doc_file(m.group(1), catalog)
        if got:
            return got
    for m in DOC_SPAN.finditer(text):
        d = DOC_RE.search(m.group(1))
        if d:
            raw = d.group(0)
            p = Path(raw)
            if not p.is_absolute():
                p = cwd / raw
            return (str(p.resolve()) if p.is_file() else raw), raw
    d = DOC_RE.search(text)
    if d:
        raw = d.group(0)
        p = Path(raw)
        if not p.is_absolute():
            p = cwd / raw
        return (str(p.resolve()) if p.is_file() else raw), raw
    return "", ""


def entry_file(task_root: Path) -> Path | None:
    for cand in (task_root / "10-入口" / "00-入口文件.md",
                 task_root / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def check_seven(task_root: Path) -> list[str]:
    p = entry_file(task_root)
    if p is None:
        return [name for name, _ in SEVEN]
    text = p.read_text(encoding="utf-8", errors="replace")
    missing = []
    for name, pats in SEVEN:
        if not any(re.search(x, text) for x in pats):
            missing.append(name)
    return missing


def build_proposal(prompt: str, cwd: Path, data: dict) -> dict:
    guide, gname = infer_guide(prompt)
    doc_abs, doc_show = infer_doc(prompt, cwd)
    text = clean_prompt(prompt)
    level = next((x for x in ("优加", "优秀", "良好", "合格", "一般")
                  if x in text), "良好")
    slug = Path(doc_show).stem if doc_show else "文档"
    day = datetime.now().strftime("%Y%m%d")
    root = ROOT / ".ai-agent" / "work" / f"{slug}-{day}"
    missing = check_seven(root)
    nonce = hashlib.sha256(
        (prompt + str(data.get("session_id") or "")).encode("utf-8")
    ).hexdigest()[:8]
    return {
        "session_id": str(data.get("session_id") or ""),
        "guide": guide,
        "guide_name": gname,
        "doc": doc_show,
        "doc_abs": doc_abs,
        "level": level,
        "task_root": str(root),
        "batch": f"{slug}-{day}",
        "profile": "doc-authoring",
        "missing": missing,
        "nonce": nonce,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "expires_at": time.time() + PENDING_TTL,
    }


def emit_to_user_and_context(text: str, note: str = "") -> None:
    """同一份提示既给用户看（systemMessage），也进模型上下文（additionalContext）。

    note 只进模型上下文。给模型的指令不挪到用户那份里，免得两处混写。
    """
    context = text + ("\n" + note if note else "")
    print(json.dumps({
        "systemMessage": text,
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        },
    }, ensure_ascii=False))


def confirmation_card(rec: dict) -> str:
    lines = ["入口预检：检测到依据指南编制文档的任务。",
             "是否严格按照作业指南编制文档？",
             f"指南：{rec['guide_name']}",
             f"文档：{rec['doc'] or '未定，请指明路径'}",
             f"等级：{rec['level']}",
             f"任务根：{rec['task_root']}",
             f"批次：{rec['batch']}"]
    if rec["missing"]:
        lines.append("七件：缺 " + "、".join(rec["missing"]))
        lines.append("补齐七件后回复「是」开工；回复「不是」取消；或直接说改哪一项。")
    else:
        lines.append("七件：齐")
        lines.append("回复「是」开工；回复「不是」取消；或直接说改哪一项。")
    return "\n".join(lines)


def start_batch(rec: dict) -> list[str]:
    if not rec.get("guide"):
        return ["入口预检：指南未定，未开工。"]
    doc = rec.get("doc_abs") or rec.get("doc")
    if not doc:
        return ["入口预检：文档未定，未开工。"]
    root = Path(rec["task_root"])
    manifest = root / "清单" / "执行清单.json"
    if not manifest.is_file():
        cands = sorted(root.glob("manifests/*.json"))
        manifest = cands[0] if cands else None
    if manifest is None:
        return ["入口预检：清单未冻结，未开工。先按 00 号 6.2 解析并冻结清单。"]
    tool = (Path(__file__).resolve().parents[1]
            / "01-工作脚本" / "02-开工发卡" / "11-批次开工.py")
    profile = rec.get("profile") or "doc-authoring"
    try:
        mdata = json.loads(manifest.read_text(encoding="utf-8"))
        if mdata.get("profile"):
            profile = str(mdata["profile"])
    except Exception:
        pass
    cmd = [sys.executable, str(tool),
           "--guide", str(ROOT / rec["guide"]),
           "--profile", profile,
           "--batch", rec["batch"],
           "--task-root", str(root),
           "--output", str(doc),
           "--manifest", str(manifest),
           "--confirmer", "用户"]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    except Exception as exc:
        return [f"入口预检：批次开工未跑（{exc}）"]
    out = (cp.stdout or cp.stderr or "").strip().splitlines()
    status = "开工成功" if cp.returncode == 0 else f"开工失败（退出 {cp.returncode}）"
    return [f"入口预检：{status}"] + ["  " + x for x in out[-12:]]


def classify(prompt: str, root: Path | None) -> str:
    """判这一条提示词是不是编制文档的任务。有活动批次即活动任务。"""
    if root:
        return "active"
    text = clean_prompt(prompt)
    if META_Q.search(text) and META_ASK.search(text):
        return "none"
    if AUTHORING_SKILLS.search(text):
        return "new"
    if REF_GUIDE.search(text) and AUTHORING_VERBS.search(text):
        return "new"
    if DISCUSS.search(text) and not DOC_RE.search(text):
        return "none"
    if AUTHORING_VERBS.search(text) and DOC_TARGET.search(text):
        if QUESTION.search(text) and not re.search(
                r"(编制|撰写|重写|改写|修订|起草|编写)", text):
            return "none"
        return "new"
    return "none"


def precheck_active(root: Path, st: dict, step_id: str) -> list[str]:
    """活动批次：跑五查；有承重句表与成品时，再跑 77 号。"""
    lines: list[str] = []
    step_dir = Path(str(st.get("step_dir") or root))
    cp = run_checks(str(step_dir), mode="strict", ledger=False,
                    batch=str(st.get("batch") or ""),
                    profile=str(st.get("profile") or "doc-authoring"),
                    timeout=10)
    if cp.returncode == 0:
        lines.append("入口预检：五查通过")
    else:
        lines.append(f"入口预检：五查失败（退出 {cp.returncode}）")
        out = (cp.stdout or cp.stderr or "").strip().splitlines()
        lines += ["  " + x for x in out[-10:]]

    table = None
    for cand in (step_dir / "承重句表.md", root / "承重句表.md"):
        if cand.is_file():
            table = cand
            break
    if table is None:
        table = next(iter(step_dir.rglob("承重句表.md")), None)
    doc = Path(str(st.get("document") or st.get("doc") or st.get("output") or ""))
    if not doc.is_absolute():
        doc = root / doc
    if table and doc.is_file() and TOOL.is_file():
        try:
            cp2 = subprocess.run(
                [sys.executable, str(TOOL), "--table", str(table), "--doc", str(doc)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=10)
            if cp2.returncode == 0:
                lines.append("入口预检：承重句签收通过")
            else:
                lines.append(f"入口预检：承重句签收失败（退出 {cp2.returncode}）")
                out = (cp2.stdout or cp2.stderr or "").strip().splitlines()
                lines += ["  " + x for x in out[-10:]]
        except Exception as exc:
            lines.append(f"入口预检：承重句签收未跑（{exc}）")
    return lines


def task_root_from(cwd: Path) -> Path | None:
    for anc in [cwd] + list(cwd.parents):
        if (anc / "批次状态.json").is_file():
            return anc
    return None


def main() -> int:
    ensure_stdio()
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    raw_prompt = str(data.get("prompt") or "")
    if NON_USER_NOTICE.search(raw_prompt):
        return 0
    record_prompt(data)
    cwd = Path(data.get("cwd") or ".").resolve()
    prompt = str(data.get("prompt") or "")
    sid = str(data.get("session_id") or "")
    pend = read_pending()
    if pend and pend.get("session_id") == sid:
        s = prompt.strip()
        if DENY.match(s):
            clear_pending()
            print("入口预检：已取消，不开工。")
            return 0
        if AFFIRM.match(s):
            missing = check_seven(Path(pend["task_root"]))
            if missing:
                print("入口预检：七件缺 " + "、".join(missing) + "；未开工。")
                return 0
            for line in start_batch(pend):
                print(line)
            clear_pending()
            return 0
    root = task_root_from(cwd)
    kind = classify(prompt, root)
    if kind == "none":
        return 0
    if kind == "new":
        rec = build_proposal(prompt, cwd, data)
        write_pending(rec)
        emit_to_user_and_context(confirmation_card(rec),
                                 "【给模型】以上确认卡须原样复述给用户，"
                                 "并等用户答复后再继续；不得静默开工。"
                                 "对话用平实人话：先说做什么与下一步，"
                                 "不用术语堆，不用选项卡片。")
        return 0
    try:
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return 0
    if not st.get("active"):
        return 0
    marker = root / "指南执行.json"
    if not marker.is_file():
        print("提示词前置：活动批次缺 指南执行.json，退 2", file=sys.stderr)
        return 2
    try:
        mk = json.loads(marker.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        print("提示词前置：指南执行.json 读不了，退 2", file=sys.stderr)
        return 2
    manifest_path = Path(str(st.get("manifest") or ""))
    if manifest_path and not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    if not manifest_path.is_file():
        print(f"提示词前置：步骤清单不存在 {manifest_path}，退 2", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        print("提示词前置：步骤清单读不了，退 2", file=sys.stderr)
        return 2
    gproblem = grade_consistency_problem(st)
    if gproblem:
        print(f"提示词前置：等级或停点集合核对未过：{gproblem}；要求确认人重签", file=sys.stderr)
        return 2
    step_id = str(st.get("current_step") or "")
    step = next((s for s in manifest.get("steps", [])
                 if str(s.get("id")) == step_id), None)
    if step is None:
        print(f"提示词前置：清单里没有当前步 {step_id}，退 2", file=sys.stderr)
        return 2
    guide = Path(str(mk.get("guide") or st.get("guide") or ""))
    if guide and not guide.is_absolute():
        guide = root / guide
    if guide and not guide.is_file():
        print(f"提示词前置：指南不存在 {guide}，退 2", file=sys.stderr)
        return 2
    card = Path(str(st.get("step_dir") or "")) / "路由卡.md"
    for line in precheck_active(root, st, step_id):
        print(line)
    phase = str(st.get("phase") or "")
    phase_text = f"｜阶段 {phase}" if phase else ""
    print(f"提示词前置：批次 {st.get('batch', '')}｜步 {step_id}｜"
          f"工作项 {st.get('work_item') or st.get('batch', '')}{phase_text}")
    if card.is_file():
        print(card.read_text(encoding="utf-8", errors="replace"))
    else:
        print(f"步 {step_id}：{step.get('name', '')}；"
              f"停点 {step.get('stop') or '无'}；禁读项 {step.get('forbidden') or '无'}")
    print("对话要求：一律用平实人话回复，先说结论与下一步，再说必要理由；"
          "不堆术语，不用选项卡片。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
