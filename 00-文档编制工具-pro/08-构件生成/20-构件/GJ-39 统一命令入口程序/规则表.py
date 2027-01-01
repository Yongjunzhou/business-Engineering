#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则表派生（GJ-39）：从现行规则集正本派生规则表并记来源哈希，缺条目停下报错「规则缺失」。

来源取 GJ-04 判据参数与登记表的 05-质量等级.json 与 01-步骤规则表.json 两份正本；
批一规则表覆盖质量等级对应的阶段审查类别、每类每阶段轮次上限、过程末审核类别与轮次、停点步骤与否决轮次上限。
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import canonical_bytes, load_json, sha256_hex  # noqa: E402
from 事件日志 import 停下报错  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
GJ04 = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-04 判据参数与登记表"
QUALITY_FILE = GJ04 / "20-判定规则" / "04-核查参数" / "05-质量等级.json"
STEP_RULE_FILE = GJ04 / "20-判定规则" / "01-步骤规则表.json"


def derive(grade: str) -> dict:
    if not QUALITY_FILE.is_file() or not STEP_RULE_FILE.is_file():
        raise 停下报错("规则缺失", "规则集正本文件缺失")
    quality = load_json(QUALITY_FILE)
    if not isinstance(quality, dict) or not isinstance(quality.get("grades"), dict):
        raise 停下报错("规则缺失", "质量等级正本缺 grades")
    grades = quality["grades"]
    if grade not in grades:
        raise 停下报错("规则缺失", "质量等级正本无等级 %r" % (grade,))
    cfg = grades[grade]
    final = quality.get("final_review") or {}
    sha_q = sha256_hex(QUALITY_FILE.read_bytes())
    sha_s = sha256_hex(STEP_RULE_FILE.read_bytes())
    ver = "RT-" + sha256_hex(canonical_bytes({"质量等级": sha_q, "步骤规则表": sha_s}))[:12]
    return {
        "规则表版本": ver,
        "等级": grade,
        "阶段审查类别": list(cfg.get("stage_classes") or []),
        "按阶段覆盖": dict(cfg.get("stage_classes_by_stage") or {}),
        "每类每阶段轮次上限": int(cfg.get("rounds_per_class") or 1) or 1,
        "过程末审核类别": str(final.get("class") or "文档质量审查"),
        "过程末审核轮次": int(final.get("rounds") or 1) or 1,
        "停点步骤": list(cfg.get("mid_stop_steps") or []),
        "否决轮次上限": 1,
        "最终审核要求": bool(cfg.get("final_review", True)),
        "来源哈希": {"质量等级": sha_q, "步骤规则表": sha_s},
    }


def 所需类别(rule: dict | None, step: str) -> list[str]:
    if not rule:
        return []
    by = rule.get("按阶段覆盖") or {}
    if str(step) in by:
        return list(by[str(step)] or [])
    return list(rule.get("阶段审查类别") or [])
