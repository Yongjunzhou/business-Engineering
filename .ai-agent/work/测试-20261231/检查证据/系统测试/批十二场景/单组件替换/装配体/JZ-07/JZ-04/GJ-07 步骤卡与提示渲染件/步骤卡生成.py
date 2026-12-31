#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步骤卡生成：按 GJ-01 作业指南、GJ-05 通用步骤表与 GJ-04 判据摘录生成 46 张步骤卡与卡片索引。

运行期不调用本文件；本文件只在构建维护期重出步骤卡与索引。重出后逐件重算 SHA-256。
用法：python 步骤卡生成.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import sys as _sys
HERE = Path(__file__).resolve().parent
SIB = HERE.parent
_BASE = SIB / "GJ-36 公共底座程序"
if str(_BASE) not in _sys.path:
    _sys.path.insert(0, str(_BASE))
from 路径登记 import path_of  # noqa: E402
GUIDE = Path(path_of("design.guide"))
STEP_TABLE = Path(path_of("steplist.general"))
EXCERPT_DIR = Path(path_of("excerpts.dir")) / "00-文档编制作业指南"
CN = {"1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七"}
CARD_DIR = HERE / "步骤卡"
INDEX = HERE / "步骤卡索引.json"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha8(p: Path) -> str:
    return sha256(p)[:8]


def rel_from_component(p: Path) -> str:
    try:
        return p.resolve().relative_to(SIB.resolve()).as_posix()
    except Exception:
        return p.as_posix()


def parse_guide_steps(text: str) -> dict[str, tuple[str, str]]:
    """返回步号 -> (步骤名, 条文正文)。"""
    out: dict[str, tuple[str, str]] = {}
    pat = re.compile(r"^#### 步骤 (\S+) ([^\n]+)\n(.*?)(?=^#### |\Z)", re.M | re.S)
    for m in pat.finditer(text):
        out[m.group(1)] = (m.group(2).strip(), m.group(3).strip())
    return out


def parse_excerpt_headers(excerpt_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in sorted(excerpt_dir.glob("6.*.md")):
        stage = p.stem.split(".")[-1]
        text = p.read_text(encoding="utf-8")
        m = re.search(r"\| 来源行段 \| ([^|]+) \|", text)
        out[stage] = {
            "path": rel_from_component(p),
            "sha256": sha256(p),
            "span": m.group(1).strip() if m else "",
            "block": p.stem,
        }
    return out


def input_doc(block: str, prev_outputs: list[str], stage_inputs: list[str]) -> str:
    m = re.search(r"以(.+?)为输入", block)
    if m:
        return m.group(1).strip()
    if prev_outputs:
        return "；".join(prev_outputs)
    if stage_inputs:
        return "；".join(stage_inputs)
    return "当前步骤输入文档"


def build() -> list[dict]:
    guide_text = GUIDE.read_text(encoding="utf-8")
    guide_steps = parse_guide_steps(guide_text)
    table = json.loads(STEP_TABLE.read_text(encoding="utf-8"))
    excerpts = parse_excerpt_headers(EXCERPT_DIR)
    guide_sha = sha256(GUIDE)
    table_sha = sha256(STEP_TABLE)
    CARD_DIR.mkdir(parents=True, exist_ok=True)
    index_steps: list[dict] = []

    for stage in table["steps"]:
        stage_id = str(stage["id"])
        stage_name = str(stage.get("name") or "")
        ex = excerpts.get(stage_id, {})
        prev_outputs: list[str] = []
        for sub in stage.get("substeps") or []:
            sid = str(sub.get("id") or "")
            name = str(sub.get("name") or "")
            gname, body = guide_steps.get(sid, (name, ""))
            if gname:
                name = gname
            outputs = [str(x) for x in (sub.get("outputs") or [])]
            inp = input_doc(body, prev_outputs, [str(x) for x in (stage.get("inputs") or [])])
            checkpoint = str(sub.get("checkpoint") or "")
            role = str(sub.get("role") or "")
            criteria_ref = str(sub.get("criteria_ref") or "")
            stop = str(stage.get("stop") or "按等级停点")
            lines = [
                f"# 步骤卡 {sid} {name}",
                "",
                "> **用途**：供主笔按步骤编号取用本步步骤卡，卡内自带本步条文。",
                "> **正本**：本文件随构件 GJ-07 步骤卡与提示渲染件交付。",
                "",
                "## 步骤卡字段",
                "",
                "| 字段 | 内容 |",
                "|---|---|",
                f"| 步骤编号 | {sid} |",
                f"| 步骤名称 | {name} |",
                f"| 输入文档 | {inp} |",
                f"| 处理规则 | 输入接收、处理与内容生成、结果记录回执 3 段；角色 {role}；判据锚 {criteria_ref} |",
                f"| 输出文档 | {'；'.join(outputs) if outputs else '未列产出'} |",
                "| 判据三层 | 步骤检查（代码）；语义判断（独立审查子代理）；决策确认（确认人） |",
                f"| 停点标记 | {stop}；阶段{CN.get(stage_id, stage_id)} {stage_name}；检查点 {checkpoint} |",
                "",
                "## 本步条文",
                "",
                "### 作业指南条文",
                "",
                body,
                "",
                "### 步骤表条目",
                "",
                "| 项 | 内容 |",
                "|---|---|",
                f"| 角色 | {role} |",
                f"| 检查点 | {checkpoint} |",
                f"| 判据锚 | {criteria_ref} |",
                f"| 产出 | {'；'.join(outputs) if outputs else '未列产出'} |",
                "",
                "### 判据摘录来源",
                "",
                "| 项 | 内容 |",
                "|---|---|",
                f"| 来源正本 | GJ-01 作业指南文本与 GJ-04 判据摘录 {ex.get('block', '')} |",
                f"| 作业指南路径 | `{rel_from_component(GUIDE)}`；SHA-256 `{guide_sha}` |",
                f"| 步骤表路径 | `{rel_from_component(STEP_TABLE)}`；SHA-256 `{table_sha}` |",
                f"| 判据摘录路径 | `{ex.get('path', '')}`；行段 {ex.get('span', '')}；SHA-256 `{ex.get('sha256', '')}` |",
                "",
            ]
            card = CARD_DIR / f"{sid}.md"
            card.write_text("\n".join(lines) + "\n", encoding="utf-8")
            index_steps.append({
                "id": sid,
                "name": name,
                "stage": stage_id,
                "stage_name": stage_name,
                "checkpoint": checkpoint,
                "role": role,
                "criteria_ref": criteria_ref,
                "stop": stop,
                "card": f"步骤卡/{sid}.md",
                "card_sha256": sha256(card),
            })
            prev_outputs = outputs

    index = {
        "schema": 1,
        "note": "每步一卡；运行期按步骤编号只取本索引对应行与单张步骤卡，不读整份通用步骤表与判据摘录索引",
        "sources": {
            "guide": {"path": rel_from_component(GUIDE), "sha256": guide_sha},
            "step_table": {"path": rel_from_component(STEP_TABLE), "sha256": table_sha},
            "excerpts_dir": rel_from_component(EXCERPT_DIR),
        },
        "count": len(index_steps),
        "steps": index_steps,
    }
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return index_steps


def check() -> int:
    if not INDEX.is_file():
        print("缺步骤卡索引；先运行 步骤卡生成.py")
        return 1
    data = json.loads(INDEX.read_text(encoding="utf-8"))
    if data.get("count") != 46 or len(data.get("steps") or []) != 46:
        print("步骤卡数量不是 46")
        return 1
    bad = []
    for row in data["steps"]:
        p = HERE / row["card"]
        if not p.is_file() or sha256(p) != row.get("card_sha256"):
            bad.append(row["id"])
    if bad:
        print("步骤卡缺失或指纹不符：" + "、".join(bad))
        return 1
    print("通过；步骤卡 46 张与索引一致")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只核现有卡片与索引，不重出")
    args = ap.parse_args()
    if args.check:
        return check()
    steps = build()
    print(f"已生成步骤卡 {len(steps)} 张与索引")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
