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
AUTHORING_VERBS = re.compile(r"(编制|撰写|新编|重写|改写|修订|起草|写一份|写份)")
DOC_TARGET = re.compile(
    r"(\.md\b|00-文档编制工具|报告|书稿|教材|手册|规范|skill|"
    r"第[一二三四五六七八九十\d]+章|这份文档|该文档)")
QUESTION = re.compile(r"(分析|解释|为什么|是什么|怎么理解|讨论|评估|看看|判断)")
DISCUSS = re.compile(r"(先记着|后续再处理|这个问题|怎么办|有的[\s\S]{0,30}有的|是不是|能不能)")

PENDING = ROOT / ".ai-agent" / "work" / ".运行态" / "开工确认.json"
PENDING_TTL = 600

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


def infer_guide(prompt: str) -> tuple[str, str]:
    for pat, path, name in GUIDES:
        if pat.search(prompt):
            return path, name
    return "", "未定"


def infer_doc(prompt: str, cwd: Path) -> tuple[str, str]:
    m = DOC_RE.search(prompt)
    if not m:
        return "", ""
    raw = m.group(0)
    p = Path(raw)
    if not p.is_absolute():
        p = cwd / raw
    return (str(p.resolve()) if p.is_file() else raw), raw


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
    level = next((x for x in ("优加", "优秀", "良好", "合格", "一般")
                  if x in prompt), "良好")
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


def emit_to_user_and_context(text: str) -> None:
    """同一份提示既给用户看（systemMessage），也进模型上下文（additionalContext）。"""
    print(json.dumps({
        "systemMessage": text,
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": text,
        },
    }, ensure_ascii=False))


def confirmation_card(rec: dict) -> str:
    lines = ["入口预检：检测到依据指南编制文档的任务。",
             "是否严格按照指南运行？",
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
    cmd = [sys.executable, str(tool),
           "--guide", str(ROOT / rec["guide"]),
           "--profile", rec.get("profile") or "doc-authoring",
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
    if AUTHORING_SKILLS.search(prompt):
        return "new"
    if DISCUSS.search(prompt) and not DOC_RE.search(prompt):
        return "none"
    if AUTHORING_VERBS.search(prompt) and DOC_TARGET.search(prompt):
        if QUESTION.search(prompt) and not re.search(
                r"(编制|撰写|重写|改写|修订|起草)", prompt):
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
        emit_to_user_and_context(confirmation_card(rec))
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
    print(f"提示词前置：批次 {st.get('batch', '')}｜步 {step_id}｜"
          f"工作项 {st.get('work_item') or st.get('batch', '')}")
    if card.is_file():
        print(card.read_text(encoding="utf-8", errors="replace"))
    else:
        print(f"步 {step_id}：{step.get('name', '')}；"
              f"停点 {step.get('stop') or '无'}；禁读项 {step.get('forbidden') or '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
