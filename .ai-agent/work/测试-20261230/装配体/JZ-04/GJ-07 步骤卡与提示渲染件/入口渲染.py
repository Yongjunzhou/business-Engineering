#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口文件工具渲染块：一处登记，多处渲染。

从批次状态、步骤进度与步目录渲染「运行状态（工具渲染）」块；
作者只写说明性文字，不手改块内内容。已有块按标记原位替换，没有块时追加到文末。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import read_progress, read_text, sha8  # noqa: E402

START = "<!-- 入口工具渲染开始：作者不手改 -->"
END = "<!-- 入口工具渲染结束 -->"
SKIP_NAMES = {"路由卡.md", "停点卡.md", "停点动作清单.md", "停点议单.md"}


def entry_path(task_root: Path, entry: str = "") -> Path | None:
    root = Path(task_root)
    if entry:
        p = Path(entry)
        return p if p.is_absolute() else root / p
    for cand in (root / "10-入口" / "00-入口文件.md", root / "入口文件.md",
                 root / "10-入口" / "入口文件.md"):
        if cand.is_file():
            return cand
    return None


def _step_files(step_dir: Path, root: Path) -> list[tuple[str, str]]:
    if not step_dir.is_dir():
        return []
    root_r = root.resolve()
    out: list[tuple[str, str]] = []
    for p in sorted(step_dir.glob("*.md")):
        if p.name in SKIP_NAMES:
            continue
        try:
            rel = p.resolve().relative_to(root_r).as_posix()
        except Exception:
            rel = str(p)
        try:
            fp = sha8(p)
        except Exception:
            fp = ""
        out.append((rel, fp))
    return out


def render_block(task_root: Path, state: dict) -> str:
    root = Path(task_root)
    progress = read_progress(root) or {}
    steps_prog = progress.get("steps") or {}
    manifest = {}
    mp = Path(str(state.get("manifest") or ""))
    if not mp.is_absolute():
        mp = root / mp
    if mp.is_file():
        try:
            manifest = json.loads(read_text(mp))
        except Exception:
            manifest = {}
    names = {str(s.get("id")): str(s.get("name") or "") for s in (manifest.get("steps") or [])}
    passed = [str(k) for k, v in steps_prog.items() if str((v or {}).get("status")) == "passed"]
    cur = str(state.get("current_step") or "")
    cur_txt = f"{cur} {names.get(cur, '')}".strip() or "—"
    phase = str(state.get("phase") or "—")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [START, "## 运行状态（工具渲染）", "",
             "| 栏目 | 内容 |", "|---|---|",
             f"| 批次 | {state.get('batch', '')} |",
             f"| 工作项 | {state.get('work_item', '')} |",
             f"| 当前阶段 | {cur_txt} |",
             f"| 当前状态 | {phase} |",
             f"| 已过阶段 | {'、'.join(passed) or '无'} |",
             f"| 更新时刻 | {now} |", "",
             "### 阶段产出登记（工具渲染）", "",
             "| 阶段 | 文件 | 路径 | 指纹 |", "|---|---|---|---|"]
    any_rows = False
    for sid in sorted(steps_prog, key=lambda x: (len(str(x)), str(x))):
        rec = steps_prog.get(sid) or {}
        sdir = Path(str(rec.get("step_dir") or ""))
        if not sdir.is_absolute():
            sdir = root / sdir
        for rel, fp in _step_files(sdir, root):
            lines.append(f"| {sid} | {Path(rel).name} | {rel} | {fp} |")
            any_rows = True
    if not any_rows:
        lines.append("| — | — | — | — |")
    lines += ["", END]
    return "\n".join(lines)


def refresh_entry(task_root: Path, state: dict, entry: str = "") -> Path | None:
    """刷新入口文件工具渲染块，返回入口文件路径；找不到入口文件时返回 None。"""
    root = Path(task_root)
    p = entry_path(root, entry)
    if p is None or not p.is_file():
        return None
    text = read_text(p)
    block = render_block(root, state)
    if START in text and END in text:
        pre = text.split(START, 1)[0]
        post = text.split(END, 1)[1]
        new = pre + block + post
    else:
        new = text.rstrip() + "\n\n" + block + "\n"
    if new != text:
        p.write_text(new, encoding="utf-8")
    return p
