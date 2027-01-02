#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""切换适配（GJ-42 批五）：按任务根单写者切换、切换门规范化语义差分、退回旧核与旧核只读兼容层。

规则以 05 号 §9、§12 与 02 号 §6.6 为准：一个任务根只在一个核里写；切换前做规范化语义差分不比字节；
差异 0 条且确认种类 import_switch 已签为过切换门；未过切换门的任务退回旧核办理，退回后新核只读不写；
过了切换门的任务只在核内以追加事件更正；已切换任务根旧状态文件只读，旧核读经本件只读兼容层取投影换算视图。

用法（只读查询）：
    python 切换适配.py 归属 --root <任务根>
    python 切换适配.py 切换门 --root <任务根>
    python 切换适配.py 只读状态 --root <任务根>
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序",
           "GJ-39 统一命令入口程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from 事件核公共 import load_json, sha256_text  # noqa: E402
from 事件日志 import read_valid, task_root_id_of, 停下报错  # noqa: E402
from 状态投影 import project  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
LOG_NAME = "事件日志.jsonl"
SWITCH_RECORD = "切换记录.json"

OLD_STATE_FILES = ("批次状态.json", "工作项状态.json", "步骤进度.json", "入口文件.md", "开工记录.json",
                   "指南执行.json", "审查台账.jsonl", "子代理台账.jsonl", "五查运行台账.jsonl", "取证事件.jsonl",
                   "快照索引.jsonl", "文档登记.jsonl", "提交历史.jsonl", "发布回执.jsonl", "确认事件.jsonl",
                   "停点台账.jsonl", "红牌台账.jsonl", "提示词事件.jsonl", "依赖登记.jsonl", "开关台账.jsonl")
OLD_STATE_DIRS = ("90-停点清单", "读据快照", "快照", "过程末审核", "1", "2", "3", "4", "5", "6", "7")

归属取值 = ("旧核未导入", "已导入未切换", "已切换", "已退回旧核")


def _now(现在: str = "") -> str:
    if 现在:
        return str(现在)
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _events(root: Path) -> tuple[list[dict], dict]:
    return read_valid(root)


def 归属(root: str | Path) -> str:
    """按事件日志与切换记录判任务根归属，取四态之一。"""
    root = Path(root)
    if not (root / LOG_NAME).is_file():
        return "旧核未导入"
    try:
        events, _tail = _events(root)
    except 停下报错:
        return "旧核未导入"
    kinds = [ev.get("type") for ev in events]
    if "开工" in kinds:
        return "已切换"
    if "基线导入" in kinds:
        for ev in events:
            if ev.get("type") == "否决" and str((ev.get("payload") or {}).get("确认种类", "")) == "import_switch":
                return "已退回旧核"
        for rec in _switch_records(root):
            if isinstance(rec, dict) and rec.get("动作") == "退回旧核":
                return "已退回旧核"
        return "已导入未切换"
    return "旧核未导入"


def 已切换(root: str | Path) -> bool:
    return 归属(root) == "已切换"


def _switch_records(root: Path) -> list[dict]:
    p = root / SWITCH_RECORD
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def 切换门(root: str | Path, 现在: str = "") -> dict:
    """切换门判定：规范化语义差分 0 条为过门，不比字节。"""
    root = Path(root)
    try:
        events, _tail = _events(root)
    except 停下报错 as exc:
        return {"通过": False, "原因码": "哈希链中断", "说明": exc.说明 or exc.原因码,
                "差异条数": None, "口径": "规范化语义差分，不比字节"}
    if not any(ev.get("type") == "基线导入" for ev in events):
        return {"通过": False, "原因码": "状态组合非法", "说明": "无基线导入事件，不适用切换门",
                "差异条数": None, "口径": "规范化语义差分，不比字节"}
    from 对账 import 对账执行
    res = 对账执行(root, now=现在 or None)
    n = int(res.get("差异条数", 0))
    return {
        "通过": n == 0,
        "差异条数": n,
        "差异清单": list(res.get("差异清单") or []),
        "比对维度数": len(res.get("比对维度") or []),
        "比对维度": list(res.get("比对维度") or []),
        "单路项数": len(res.get("单路项") or []),
        "单路项": list(res.get("单路项") or []),
        "事件数": res.get("事件数"),
        "头序号": res.get("头序号"),
        "头哈希": res.get("头哈希"),
        "来源时区": res.get("来源时区"),
        "口径": "规范化语义差分，不比字节",
    }


def 过切换门(root: str | Path, 现在: str = "") -> dict:
    """已导入未切换根的可切换判定：归属、切换门结果与 import_switch 签署状态。"""
    root = Path(root)
    st = 归属(root)
    out = {"归属": st, "可切换": False, "切换门": None, "切换确认已签": False}
    if st != "已导入未切换":
        out["说明"] = "任务根归属为%s，不适用切换门" % st
        return out
    gate = 切换门(root, 现在=现在)
    out["切换门"] = gate
    out["可切换"] = bool(gate.get("通过"))
    for r in _switch_records(root):
        if isinstance(r, dict) and r.get("动作") == "切换确认已签":
            out["切换确认已签"] = True
            break
    return out


def 退回旧核(root: str | Path, *, 缘由: str, 差分条数: int | None = None, 时刻: str = "",
          登记人: str = "工具维护者") -> dict:
    """退回旧核登记：写切换记录派生件，新核不追加事件；已切换根不得退回。"""
    root = Path(root)
    st = 归属(root)
    if st == "已切换":
        return {"结论": "拒绝", "原因码": "状态组合非法", "说明": "已过切换门的任务只在核内更正，不承诺跨核回滚"}
    recs = _switch_records(root)
    rec = {"动作": "退回旧核", "缘由": str(缘由 or ""), "差分条数": 差分条数,
           "时刻": _now(时刻), "登记人": str(登记人 or "")}
    for old in recs:
        if isinstance(old, dict) and old.get("动作") == "退回旧核" and old.get("缘由") == rec["缘由"] \
                and old.get("差分条数") == rec["差分条数"]:
            return {"结论": "成功", "幂等命中": True, "记录": old}
    recs.append(rec)
    p = root / SWITCH_RECORD
    p.write_text(json.dumps(recs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"结论": "成功", "幂等命中": False, "记录": rec}


def 记切换确认已签(root: str | Path, *, 确认事件编号: str = "", 时刻: str = "") -> dict:
    """切换确认已签登记：确认种类 import_switch 的确认事件落盘后记切换记录。"""
    root = Path(root)
    recs = _switch_records(root)
    for old in recs:
        if isinstance(old, dict) and old.get("动作") == "切换确认已签":
            return {"结论": "成功", "幂等命中": True, "记录": old}
    rec = {"动作": "切换确认已签", "确认事件编号": str(确认事件编号 or ""), "时刻": _now(时刻)}
    recs.append(rec)
    (root / SWITCH_RECORD).write_text(json.dumps(recs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"结论": "成功", "幂等命中": False, "记录": rec}


def _rel_in_old_state(root: Path, target: str | Path) -> str:
    t = Path(target)
    if not t.is_absolute():
        t = root / t
    try:
        rel = t.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return ""
    return rel


def 旧状态文件(root: str | Path, target: str | Path) -> bool:
    """判目标是否为旧核状态文件或旧状态目录下的文件。"""
    root = Path(root)
    rel = _rel_in_old_state(root, target)
    if not rel:
        return False
    if rel in OLD_STATE_FILES:
        return True
    top = rel.split("/", 1)[0]
    return top in OLD_STATE_DIRS and (len(rel.split("/")) > 1 or rel in OLD_STATE_DIRS)


def 核单写者(root: str | Path, 目标: str | Path) -> dict:
    """已切换任务根单写者守卫：经老命令或兼容层写旧状态文件一律拒绝。"""
    root = Path(root)
    if not 已切换(root):
        return {"允许": True, "原因码": "", "说明": ""}
    if 旧状态文件(root, 目标):
        return {"允许": False, "原因码": "状态组合非法",
                "说明": "已切换任务根的旧状态文件只读，写入经新核命令入口"}
    return {"允许": True, "原因码": "", "说明": ""}


def 只读旧状态(root: str | Path) -> dict:
    """旧核只读兼容层：从新核投影换算旧状态只读视图，不写事件、不改投影。"""
    root = Path(root)
    events, tail = _events(root)
    trid = task_root_id_of(events) or ("TR-" + sha256_text(str(root.resolve()))[:8])
    rule = None
    for ev in events:
        if ev.get("type") == "开工":
            snap = (ev.get("payload") or {}).get("规则表快照")
            if isinstance(snap, dict):
                rule = snap
    state = project(events, task_root_id=trid, rule_version=str((rule or {}).get("规则表版本", "")), 规则表=rule)
    wi = state.get("工作项") or {}
    hist = wi.get("历史相位") or {}
    cur = str(wi.get("当前步", "") or "")
    phase = str(wi.get("步骤相位", "") or "")
    steps = {}
    for s in (wi.get("步骤清单") or []):
        if hist.get(s) == "已通过":
            status = "passed"
        elif s == cur and phase not in ("", "未开工"):
            status = "current"
        else:
            status = "pending"
        steps[str(s)] = {"status": status, "phase": hist.get(s, "")}
    gates = [dict(item) for item in (wi.get("门禁项") or {}).values()]
    open_gates = [g for g in gates if g.get("状态") == "待处理"]
    stops = [g for g in gates if g.get("门禁类型") == "停点等待"]
    return {
        "只读": True,
        "任务根编号": trid,
        "任务态": state.get("任务态", ""),
        "占用态": state.get("占用态", ""),
        "批次状态": {"phase": phase, "current_step": cur, "task_state": state.get("任务态", ""),
                 "readonly": True, "last_seq": state.get("最后事件序号", 0)},
        "步骤进度": {"steps": steps},
        "停点台账": stops,
        "未闭门禁": open_gates,
        "确认人编号": str((wi.get("确认人") or {}).get("确认人编号", "") or ""),
        "尾行完整": "不完整" if tail.get("修复需要") else "完整",
    }


def 兼容层写(root: str | Path, 目标: str | Path = "", 内容=None) -> dict:
    """旧核只读兼容层写入口：已切换根一律拒绝；未切换根不经兼容层。"""
    root = Path(root)
    if 已切换(root):
        return {"结论": "拒绝", "原因码": "状态组合非法", "说明": "旧核只读兼容层不接受写入"}
    return {"结论": "允许", "原因码": "", "说明": "未切换根不经只读兼容层，按旧核办理"}


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="切换适配.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("归属", "切换门", "只读状态", "过切换门"):
        p = sub.add_parser(name)
        p.add_argument("--root", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "归属":
        print(json.dumps({"归属": 归属(a.root)}, ensure_ascii=False))
        return 0
    if a.cmd == "切换门":
        print(json.dumps(切换门(a.root), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "过切换门":
        print(json.dumps(过切换门(a.root), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "只读状态":
        if not 已切换(a.root):
            print(json.dumps({"结论": "拒绝", "原因码": "状态组合非法", "说明": "旧状态只读视图只对已切换任务根开放"},
                             ensure_ascii=False))
            return 1
        print(json.dumps(只读旧状态(a.root), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_main())
