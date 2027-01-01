#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重做档位（GJ-43）：核心机制参数读取与三档重做判定。

三档以 01 号 §3.5 为准：一档指针对齐，二档条目变更，三档结构变更。
结构变更判据五类：编号体系改动、条目分类口径改动、引用章表结构改动、变更条目占比达阈值、
引用底账缺失或判定有疑。阈值取 GJ-04 核心机制参数表 `param.redo_threshold`，批四登记正式取值 30% 起。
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
from 事件核公共 import load_json  # noqa: E402

GJ04_PARAMS_FILE = _SIB / "GJ-04 判据参数与登记表" / "20-判定规则" / "05-核心机制参数.json"
STRUCT_MARKS = ("编号体系改动", "条目分类口径改动", "引用章表结构改动")
DEFAULTS = {
    "param.anchor_interval": 50,
    "param.lease_duration": 8,
    "param.clock_skew_tolerance": 5,
    "param.lock_timeout": 10,
    "param.confirm_decision_deadline": 7,
    "param.nonce_ttl": 24,
    "param.circuit_breaker_threshold": 3,
    "param.redo_threshold": 0.3,
    "param.archive_segment_threshold": {"事件数": 500, "字节": 1048576},
}


def 参数表() -> dict:
    """读 GJ-04 核心机制参数表；文件缺失时返回空字典。"""
    try:
        raw = load_json(GJ04_PARAMS_FILE, {}) or {}
    except Exception:
        return {}
    p = raw.get("参数") if isinstance(raw, dict) else None
    return p if isinstance(p, dict) else {}


def 读取参数(name: str):
    """按逻辑名读参数取值；缺项按内置缺省。重做阈值返回 0 至 1 的比值。"""
    e = 参数表().get(name)
    if isinstance(e, dict) and "值" in e:
        v = e["值"]
        if name == "param.redo_threshold":
            v = float(v)
            return v / 100.0 if v > 1 else v
        return v
    return DEFAULTS.get(name)


def 阈值() -> float:
    t = 读取参数("param.redo_threshold")
    try:
        t = float(t)
    except (TypeError, ValueError):
        t = 0.3
    return t / 100.0 if t > 1 else t


def 判定(变更清单: dict, *, 全量条数: int | None = None, 结构变更: dict | None = None,
        底账检查: dict | None = None, 拿不准: bool = False, 阈值覆盖: float | None = None) -> dict:
    """三档判定：返回档位、名称、理由、重做范围与占比读数。"""
    cl = 变更清单 or {}
    changed_n = int(cl.get("变更条数", 0) or 0)
    total = int(全量条数) if 全量条数 else int(cl.get("全量条数", 0) or 0)
    if total > 0:
        ratio = round(changed_n / total, 6)
    else:
        ratio = float(cl.get("变更占比", 0) or 0)
    t = 阈值() if 阈值覆盖 is None else (float(阈值覆盖) / 100.0 if float(阈值覆盖) > 1 else float(阈值覆盖))
    marks = [k for k in STRUCT_MARKS if isinstance(结构变更, dict) and 结构变更.get(k)]
    底账不通过 = False
    if isinstance(底账检查, dict):
        底账不通过 = bool(底账检查.get("通过") is False or 底账检查.get("缺底账") or 底账检查.get("不可解析"))
    理由: list = []
    if marks:
        理由.append("结构变更：" + "、".join(marks))
    if 底账不通过:
        理由.append("引用底账缺失或不可解析")
    if 拿不准:
        理由.append("判定有疑")
    if changed_n > 0 and total > 0 and ratio >= t:
        理由.append("变更占比 %.2f%% 达阈值 %.0f%%" % (ratio * 100, t * 100))
    if 理由:
        return {"档位": "三档", "名称": "结构变更", "理由": 理由, "重做范围": "全量整步重做",
                "变更条数": changed_n, "全量条数": total, "变更占比": ratio, "阈值": t}
    if changed_n == 0:
        return {"档位": "一档", "名称": "指针对齐", "理由": ["条目零变化"],
                "重做范围": "指针对齐登记，不升版、不重签、不重跑",
                "变更条数": 0, "全量条数": total, "变更占比": 0.0, "阈值": t}
    return {"档位": "二档", "名称": "条目变更", "理由": ["变更清单非空，结构变更判据不成立"],
            "重做范围": "只重做失效集", "变更条数": changed_n, "全量条数": total,
            "变更占比": ratio, "阈值": t}
