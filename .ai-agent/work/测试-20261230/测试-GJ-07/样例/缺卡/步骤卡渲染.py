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
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / "步骤卡索引.json"
REQUIRED_FIELDS = (
    "步骤编号", "步骤名称", "输入文档", "处理规则", "输出文档", "判据三层", "停点标记",
)


def load_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def card_path(step_id: str) -> Path:
    index = load_index()
    for row in index.get("steps") or []:
        if str(row.get("id")) == str(step_id):
            return HERE / str(row.get("card"))
    raise FileNotFoundError(f"缺步骤卡：{step_id}；按 IF-02 停在当前步骤并列出缺项清单")


def check_fields(text: str) -> list[str]:
    return [f for f in REQUIRED_FIELDS if f"| {f} |" not in text]


def render_step_card(step=None, focus: str = "", nonce: str = "", now: str = "",
                     grade: str = "", batch: str = "", work_dir: str = "",
                     agent: str = "主笔", output: str = "", criteria: str = "",
                     step_id: str = "", profile: dict | None = None,
                     views: list | None = None, policy_version: str = "") -> str:
    """按步骤编号渲染单张步骤卡；兼容旧调用签名，只取 step_id 与运行参数。"""
    sid = str(step_id or (step.get("id") if isinstance(step, dict) else step) or "").strip()
    if not sid:
        raise ValueError("缺步骤编号；按 IF-01 停在入口并列出可用入口")
    p = card_path(sid)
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
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step_id", nargs="?", default="", help="步骤编号，如 1-1")
    ap.add_argument("--grade", default="")
    ap.add_argument("--batch", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--output", default="")
    args = ap.parse_args()
    if not args.step_id:
        print("用法：python 步骤卡渲染.py <步骤编号> [--grade <等级>] [--batch <批次>]")
        return 2
    try:
        print(render_step_card(step_id=args.step_id, grade=args.grade, batch=args.batch,
                               work_dir=args.work_dir, output=args.output))
    except FileNotFoundError as exc:
        print(str(exc))
        return 1
    except ValueError as exc:
        print(str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
