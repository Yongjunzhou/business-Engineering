#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""旧版 2.0 锚冻结回归用的最小自含夹具：不依赖旧版指南归档文件。

生成一份含旧十列步骤表与两个条款章节的最小指南，并按基线文本现算
步骤表锚与条款锚写入 2.0 来源清单；被测变异只改指南文本。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 脚本底座 import clause_anchor, step_table_anchor  # noqa: E402

GUIDE_TEXT = """# 模型 2.0 测试指南

## 总则

非目标有十一条，见表1-5。

### 7.1.1 题目确定与原料阅读

开工先读用户提示词，取出题目、作者意图、范围与禁忌。

### 7.6.7 通读断点

中途不查阅资料、不改文字；读顺不标记。

## 附录 C 步骤表

| 步号 | 步骤名称 | 动作 | 输入 | 产出 | 判据 | 证据落点 | 角色 | 停点与授权 | 禁读项 |
|---|---|---|---|---|---|---|---|---|---|
| 1.1 | 题目确定与原料阅读 | 读提示词、定题、问作者、读原料 | 用户提示词 | 研读记录 | 7.1.1 | 读据 | 主笔 | 不停 | 全库 |
| 6.7 | 通读与断点 | 读顺不标记 | 正文 | 断点清单 | 7.6.7 | 断点清单 | 主笔 | 不停 | 全库 |
| 7.4 | 最终验收与收工 | 提交定稿 | 正文 | 交付说明 | 7.6.7 | 交付说明 | 主笔 | 停 | 全库 |
"""


def _fp(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _step(sid: str, name: str, action: str, clause: str,
          anchor: str, guide_path: Path) -> dict:
    return {
        "id": sid, "name": name, "action": action,
        "inputs": ["用户提示词"], "outputs": ["研读记录"],
        "criteria": {"clause": clause, "anchor": anchor, "quote": name},
        "evidence": "读据；研读记录", "role": "主笔",
        "stop": "无", "stop_point": "不停", "stop_type": "",
        "stop_id": "", "stop_condition": "", "confirm_role": "", "stop_auth": "",
        "forbidden": "全库、别步产出、别路回执",
        "monitor": "关", "split": "按特征", "work_dir": sid,
        "source": str(guide_path),
        "gate": ["python -c \"print('gate ok')\""],
    }


def write_guide(path: Path, text: str | None = None) -> Path:
    path.write_text(GUIDE_TEXT if text is None else text, encoding="utf-8")
    return path


def build_manifest(guide_path: Path, base_text: str = GUIDE_TEXT) -> dict:
    """按 base_text 现算锚，清单绑定到 guide_path；变异测试只改 guide_path 内容。"""
    table_anchor = step_table_anchor(base_text)
    steps = [
        _step("1.1", "题目确定与原料阅读", "读提示词、定题、问作者、读原料",
              "7.1.1", clause_anchor(base_text, "7.1.1"), guide_path),
        _step("6.7", "通读断点", "读顺不标记",
              "7.6.7", clause_anchor(base_text, "7.6.7"), guide_path),
        _step("7.4", "最终验收与收工", "提交定稿",
              "7.6.7", "", guide_path),
    ]
    return {
        "kind": "来源清单",
        "profile": "doc-authoring",
        "mode": "base",
        "model_version": "2.0",
        "confirmed_by": "测试人",
        "confirmed_at": "2026-12-17T00:00:00",
        "count": len(steps),
        "guide": {
            "path": str(guide_path),
            "fp": _fp(base_text),
            "lines": len(base_text.splitlines()),
            "section_anchor": table_anchor,
        },
        "steps": steps,
    }
