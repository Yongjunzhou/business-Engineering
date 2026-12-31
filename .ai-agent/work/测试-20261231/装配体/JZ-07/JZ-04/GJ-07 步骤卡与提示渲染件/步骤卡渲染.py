#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步骤卡渲染：按步骤编号取单张步骤卡并按档型与运行参数渲染。

运行期只读 步骤卡索引.json 与当前步骤的一张步骤卡，不读整份通用步骤表，
不读判据摘录索引与摘录目录。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
_SIB = HERE.parent
_BASE = _SIB / "GJ-36 公共底座程序"
if str(_BASE) not in sys.path:
    sys.path.insert(0, str(_BASE))
from 路径登记 import path_of  # noqa: E402
ROOT = Path(__file__).resolve().parents[4]
INDEX = HERE / "步骤卡索引.json"
ENTRIES = ("/doc-authoring", "/execution-sheet")
REQUIRED_FIELDS = (
    "步骤编号", "步骤名称", "输入文档", "处理规则", "输出文档", "判据三层", "停点标记",
)


def load_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def available_profiles() -> list[str]:
    """可用档型枚举：参数目录 10-编制设定 下的档型配置名。"""
    names: list[str] = []
    for p in sorted((Path(path_of("params.root")) / "10-编制设定").glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(d, dict) and d.get("name") and d.get("mode"):
            names.append(str(d["name"]))
    return names or ["doc-authoring"]


def _ledger_path(task_root: str = "") -> Path:
    if task_root:
        return Path(task_root) / "五查运行台账.jsonl"
    return ROOT / ".ai-agent" / "work" / ".运行态" / "五查运行台账.jsonl"


def record_run(event: str, reason: str, task_root: str = "", **extra) -> None:
    """写运行台账：入口、档型无匹配与接口调用报错都留一条记录。"""
    try:
        from 脚本底座 import Ledger
        rec = {
            "event": event,
            "role": "system",
            "command": "步骤卡渲染",
            "reason": reason,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            **extra,
        }
        Ledger(_ledger_path(task_root)).append(rec)
    except Exception:
        pass


def card_path(step_id: str) -> Path:
    index = load_index()
    rows = index.get("steps") or []
    for row in rows:
        if str(row.get("id")) == str(step_id):
            return HERE / str(row.get("card"))
    # 阶段号（1 至 7）取该阶段第一张步骤卡，默认清单步号与卡片步号由此对上。
    for row in rows:
        if str(row.get("stage")) == str(step_id):
            return HERE / str(row.get("card"))
    raise FileNotFoundError(f"缺步骤卡：{step_id}；按 IF-02 停在当前步骤并列出缺项清单")


def check_fields(text: str) -> list[str]:
    return [f for f in REQUIRED_FIELDS if f"| {f} |" not in text]


def review_notice_text(grade: str = "", policy_version: str = "", step_id: str = "") -> str:
    """按质量等级渲染路由卡审查预告：本阶段是否独立审查、脚本复核与第七阶段末质量审核。"""
    try:
        import 公共底座
        pv = str(policy_version or "").strip()
        st = {"model_version": "4.0", "quality_policy_version": pv,
              "grade": str(grade or "").strip(), "current_step": str(step_id or "").strip()}
        if pv and pv != 公共底座.POLICY_VERSION:
            return "本阶段产出不设独立审查，按等级停点与审查办理。"
        classes = 公共底座.stage_review_classes(st) if pv else []
        script = 公共底座.script_review_required(st) if pv else False
    except Exception:
        return "本阶段产出不设独立审查，按等级停点与审查办理。"
    if not classes:
        head = ("本阶段产出不设阶段独立审查，将接受基于脚本的规则复核" if script
                else "本阶段产出不设阶段独立审查")
    elif classes == ["规则复核"]:
        head = "本阶段产出将接受基于语义的规则复核"
    elif classes == ["规则复核", "过程符合性审查"]:
        head = "本阶段产出将接受基于语义的规则复核与过程质量审核两类独立审核"
    else:
        head = "本阶段产出将接受基于语义的规则复核、过程质量审核与文档质量审核三类独立审核"
    parts = [head]
    if script and "基于脚本的规则复核" not in head:
        parts.append("另由主笔做基于脚本的规则复核")
    parts.append("第七阶段末将做文档质量审核一轮")
    return "；".join(parts)


def render_step_card(step=None, focus: str = "", nonce: str = "", now: str = "",
                     grade: str = "", batch: str = "", work_dir: str = "",
                     agent: str = "主笔", output: str = "", criteria: str = "",
                     step_id: str = "", profile: dict | None = None,
                     views: list | None = None, policy_version: str = "",
                     entry: str = "", task_root: str = "", **kwargs) -> str:
    """按步骤编号渲染单张步骤卡；入口、档型与参数无匹配时停在入口并写运行台账。"""
    readings = kwargs.pop("readings", None)
    if kwargs:
        bad = "、".join(sorted(kwargs))
        msg = (f"接口参数不符：{bad}；停在当前步骤；"
               "由调用构件工具维护者修复后重试")
        record_run("if37_error", msg, task_root, command_params=bad)
        raise ValueError(msg)
    pname = str((profile or {}).get("name") or "doc-authoring")
    if entry and entry not in ENTRIES:
        msg = (f"入口无匹配：{entry}；停在入口；可用入口：{'、'.join(ENTRIES)}；"
               f"可用档型：{'、'.join(available_profiles())}")
        record_run("entry_no_match", msg, task_root, entry=entry)
        raise ValueError(msg)
    if pname not in available_profiles():
        msg = (f"档型无匹配：{pname}；停在入口；可用入口：{'、'.join(ENTRIES)}；"
               f"可用档型：{'、'.join(available_profiles())}")
        record_run("profile_no_match", msg, task_root, profile=pname)
        raise ValueError(msg)
    sid = str(step_id or (step.get("id") if isinstance(step, dict) else step) or "").strip()
    if not sid:
        msg = (f"缺步骤编号；按 IF-01 停在入口并列出可用入口：{'、'.join(ENTRIES)}；"
               f"可用档型：{'、'.join(available_profiles())}；"
               "由调用构件工具维护者修复后重试")
        record_run("entry_no_match", msg, task_root)
        raise ValueError(msg)
    try:
        p = card_path(sid)
    except FileNotFoundError as exc:
        record_run("if37_error", str(exc), task_root, step=sid)
        raise
    text = p.read_text(encoding="utf-8")
    missing = check_fields(text)
    if missing:
        raise ValueError(f"步骤卡 {sid} 缺字段：{'、'.join(missing)}；按 IF-02 停在当前步骤")
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    lines = [
        text.rstrip(),
        "",
        "## 运行信息",
        "",
        "| 项 | 内容 |",
        "|---|---|",
        f"| 步骤卡文件 | `步骤卡/{sid}.md`；SHA-256 `{sha}` |",
        f"| 档型 | {(profile or {}).get('name', 'doc-authoring')} |",
        f"| 质量等级 | {grade or '按开工确认单'} |",
        f"| 批次与工作项 | {focus or batch} |",
        f"| 工作目录 | {work_dir or sid} |",
        f"| 代理 | {agent} |",
        f"| 产出 | {output or '按步骤卡输出文档栏'} |",
        f"| 判据 | {criteria or '按步骤卡判据三层'} |",
        f"| nonce | {nonce} |",
        f"| 发卡时间 | {now or datetime.now().strftime('%Y-%m-%d %H:%M')} |",
        "",
    ]
    lines += ["## 审查预告", "", review_notice_text(grade, policy_version, sid), ""]
    if readings:
        lines += ["## 必读依据清单", ""]
        for r in readings:
            s, e = r.get("start"), r.get("end")
            rng = f" 行 {s}-{e}" if s is not None and e is not None else ""
            purpose = f"：{r.get('purpose')}" if r.get("purpose") else ""
            lines.append(f"- {r.get('kind', '依据')} `{r.get('path', '')}`{rng}{purpose}")
        lines.append("")
    vids: list[str] = []
    for v in views or []:
        vid = str(v.get("view_id") or v.get("id") or "").strip() if isinstance(v, dict) else str(v or "").strip()
        if vid:
            vids.append(vid)
    if vids:
        lines += ["## 本阶段执行单提示词（原文）", "",
                  f"本阶段适用视图：{'、'.join(vids)}。", "",
                  "主笔按各提示词块逐条做并填写执行单回执，落 执行单回执/<视图号>-回执.md。", ""]
        try:
            import 规则集视图
            for vid in vids:
                lines.append(规则集视图.render_prompt_block(str(vid)[:2], vid).rstrip())
                lines.append("")
        except Exception as exc:
            lines.append(f"（提示词块渲染失败：{exc}）")
            lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step_id", nargs="?", default="", help="步骤编号，如 1-1")
    ap.add_argument("--grade", default="")
    ap.add_argument("--batch", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--output", default="")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--entry", default="/doc-authoring")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()
    try:
        print(render_step_card(step_id=args.step_id, grade=args.grade, batch=args.batch,
                               work_dir=args.work_dir, output=args.output,
                               profile={"name": args.profile}, entry=args.entry,
                               task_root=args.task_root))
    except FileNotFoundError as exc:
        print(str(exc))
        return 1
    except ValueError as exc:
        print(str(exc))
        return 2 if ("无匹配" in str(exc) or "缺步骤编号" in str(exc)) else 1
    return 0


def __getattr__(name: str):
    if name.startswith("render_"):
        def _missing(*_a, **_k):
            msg = (f"接口名不符：{name}；停在当前步骤；"
                   "由调用构件工具维护者修复后重试")
            record_run("if37_error", msg)
            raise ValueError(msg)
        return _missing
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    raise SystemExit(main())
