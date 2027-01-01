#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""派生视图（GJ-38）：七类视图由事件重算，附生成序号与校验方式，可整件重建，视图区只读。

七类为入口渲染块、阶段产出表、展示件清单、依赖状态表、审查台账、发布回执对账表与任务状态简报（02 号 §3.9、05 号 §2.3）。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import atomic_write_text  # noqa: E402

VIEW_NAMES = ("入口渲染块", "阶段产出表", "展示件清单", "依赖状态表", "审查台账", "发布回执对账表", "任务状态简报")
CACHE_DIR = "派生视图"


def 生成序号(state: dict) -> dict:
    return {
        "基序号": int(state.get("最后事件序号", 0) or 0),
        "基哈希": str(state.get("头哈希", "") or ""),
        "规则表版本": str(state.get("规则表版本", "") or ""),
        "引擎版本": str(state.get("引擎版本", "") or ""),
        "校验方式": "事件重算后与存储行逐项比对；人工改视图不改状态，下次重算覆盖",
    }


def _blocking_items(state: dict) -> list[dict]:
    wi = state.get("工作项")
    if not wi:
        return []
    out = []
    for item in wi["门禁项"].values():
        if item.get("状态") != "待处理":
            continue
        if item.get("门禁类型") in ("阻断", "待裁定"):
            out.append({"项编号": item.get("项编号"), "门禁类型": item.get("门禁类型"),
                        "类别": item.get("类别"), "原因码": item.get("原因码"),
                        "拦截命令集": item.get("拦截命令集"), "步号": item.get("步号")})
    return sorted(out, key=lambda x: str(x.get("项编号")))


def _pending_decisions(state: dict) -> list[str]:
    wi = state.get("工作项")
    if not wi:
        return []
    return sorted(str(item.get("项编号")) for item in wi["门禁项"].values()
                  if item.get("状态") == "待处理" and item.get("门禁类型") == "待裁定")


def _overdue_items(state: dict, now: datetime | None = None) -> list[dict]:
    wi = state.get("工作项")
    if not wi:
        return []
    now = now or datetime.now(timezone(timedelta(hours=8)))
    out = []
    for item in wi["门禁项"].values():
        if item.get("状态") != "待处理":
            continue
        dl = str(item.get("期限", "") or "")
        if not dl:
            continue
        try:
            t = datetime.fromisoformat(dl)
        except ValueError:
            continue
        if now.tzinfo is None:
            now = now.replace(tzinfo=t.tzinfo)
        if t.tzinfo is None:
            t = t.replace(tzinfo=now.tzinfo)
        if now > t:
            out.append({"项编号": item.get("项编号"), "门禁类型": item.get("门禁类型"),
                        "期限": dl, "逾期天数": max(1, (now - t).days)})
    return out


def 任务状态简报(state: dict, now: datetime | None = None) -> dict:
    wi = state.get("工作项") or {}
    pending_dec = _pending_decisions(state)
    next_cmds = ["看状态", "校验链", "对账", "预演", "重建视图", "收口判定"]
    tstate = state.get("任务态")
    if tstate == "空根":
        next_cmds += ["导入", "备料", "开工"]
    elif tstate == "已导入":
        next_cmds += ["开工"]
    elif tstate == "已暂停":
        next_cmds += ["恢复", "占用", "接管"]
    elif tstate == "办理中":
        next_cmds += ["发卡", "过步", "暂停", "关闭"]
    return {
        "步骤相位": wi.get("步骤相位", ""),
        "阻塞项": _blocking_items(state),
        "待裁定编号": pending_dec,
        "下一步可执行命令": next_cmds,
        "最后事件序号": int(state.get("最后事件序号", 0) or 0),
        "头哈希": str(state.get("头哈希", "") or ""),
        "超期项": _overdue_items(state, now),
        "任务态": tstate,
        "占用态": state.get("占用态"),
        "工作项编号": wi.get("工作项编号", ""),
        "当前步": wi.get("当前步", ""),
    }


def 入口渲染块(state: dict) -> str:
    b = 任务状态简报(state)
    wi = state.get("工作项") or {}
    lines = [
        "# 入口渲染块（投影视图，只读）",
        "",
        "- 任务态：%s" % b["任务态"],
        "- 占用态：%s" % b["占用态"],
        "- 工作项：%s" % (b["工作项编号"] or "无"),
        "- 当前步：%s" % (b["当前步"] or "无"),
        "- 步骤相位：%s" % (b["步骤相位"] or "无"),
        "- 阻塞项：%s" % ("、".join(str(x.get("项编号")) for x in b["阻塞项"]) or "无"),
        "- 待裁定编号：%s" % ("、".join(b["待裁定编号"]) or "无"),
        "- 生成序号：%s" % json.dumps(生成序号(state), ensure_ascii=False, sort_keys=True),
    ]
    return "\n".join(lines) + "\n"


def 阶段产出表(state: dict) -> list[dict]:
    wi = state.get("工作项") or {}
    steps = list(wi.get("步骤清单") or [])
    cur = str(wi.get("当前步", ""))
    rows = []
    for s in steps:
        ph = wi["历史相位"].get(s) or (wi.get("步骤相位") if s == cur else "未开工")
        vers = [v for v in wi.get("版本", []) if str(v.get("步号", "")) == s]
        latest = sorted(vers, key=lambda v: str(v.get("事件编号", "")))[-1] if vers else None
        rows.append({
            "步号": s,
            "步骤相位": ph,
            "产出编号": (latest or {}).get("产出编号", ""),
            "版本号": (latest or {}).get("版本号", ""),
            "版本状态": (latest or {}).get("状态", ""),
            "内容指纹": (latest or {}).get("内容指纹", ""),
            "指纹规则版本": (latest or {}).get("指纹规则版本", ""),
        })
    return rows


def 展示件清单(state: dict) -> list[dict]:
    wi = state.get("工作项") or {}
    out = []
    for v in wi.get("版本", []):
        if v.get("状态") == "已替代":
            continue
        out.append({"产出编号": v.get("产出编号"), "版本号": v.get("版本号"),
                    "状态": v.get("状态"), "路径": v.get("路径"),
                    "内容指纹": v.get("内容指纹"), "指纹规则版本": v.get("指纹规则版本")})
    return out


def 依赖状态表(state: dict) -> list[dict]:
    wi = state.get("工作项") or {}
    return list(wi.get("依赖", []))


def 审查台账(state: dict) -> list[dict]:
    wi = state.get("工作项") or {}
    return list(wi.get("轮次", []))


def 发布回执对账表(state: dict) -> list[dict]:
    out = []
    for p in state.get("发布记录", []):
        snap = [s for s in state.get("版本快照", []) if str(s.get("版本号")) == str(p.get("版本号"))]
        out.append({"事件编号": p.get("事件编号"), "版本号": p.get("版本号"),
                    "包哈希": p.get("包哈希"), "文件路径与指纹": p.get("文件路径与指纹"),
                    "版本快照数": len(snap),
                    "快照一致": all(s.get("文档编号") for s in snap) if snap else False})
    return out


def render_views(state: dict, now: datetime | None = None) -> dict:
    gen = 生成序号(state)
    return {
        "生成序号": gen,
        "入口渲染块": 入口渲染块(state),
        "阶段产出表": 阶段产出表(state),
        "展示件清单": 展示件清单(state),
        "依赖状态表": 依赖状态表(state),
        "审查台账": 审查台账(state),
        "发布回执对账表": 发布回执对账表(state),
        "任务状态简报": 任务状态简报(state, now),
    }


def rebuild_views(root: str | Path, state: dict | None = None, write_cache: bool = True) -> dict:
    """重建视图：由事件重算七类视图；写入派生视图缓存目录（派生件，非状态权威）。"""
    from 状态投影 import project_root
    if state is None:
        state, _tail = project_root(root)
    views = render_views(state)
    rootp = Path(root)
    if write_cache and rootp.is_dir():
        cache = rootp / CACHE_DIR
        cache.mkdir(parents=True, exist_ok=True)
        atomic_write_text(cache / "任务状态简报.json",
                          json.dumps({"生成序号": views["生成序号"], "任务状态简报": views["任务状态简报"]},
                                     ensure_ascii=False, indent=2, sort_keys=True))
        for name in ("阶段产出表", "展示件清单", "依赖状态表", "审查台账", "发布回执对账表"):
            atomic_write_text(cache / (name + ".json"),
                              json.dumps({"生成序号": views["生成序号"], name: views[name]},
                                         ensure_ascii=False, indent=2, sort_keys=True))
        atomic_write_text(cache / "入口渲染块.md",
                          "<!-- 生成序号 %s -->\n%s" % (
                              json.dumps(views["生成序号"], ensure_ascii=False, sort_keys=True),
                              views["入口渲染块"]))
    return views
