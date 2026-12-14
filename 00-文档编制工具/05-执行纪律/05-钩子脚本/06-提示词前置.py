#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提示词前置：模型处理提示词之前，解析活动批次的指南、清单与档型，注入当前步骤卡。

不判语义；活动批次缺 指南执行.json、清单或当前步时退 2。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _钩子共用 import ensure_stdio  # noqa: E402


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
    root = task_root_from(cwd)
    if not root:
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
