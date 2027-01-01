#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对账命令（GJ-39 只读命令第三条）：批一影子对账维度与批三受保护区重算合在一处。

归一化规则按批一拟案 §3.6：字段顺序与空白不参与比较；时刻按基线导入事件所记来源时区统一换算；
路径统一 POSIX 与 NFC；旧台账 16 位哈希链与事件哈希链不入语义比较；指纹按原值与 fp_ver 比较；
集合按主键排序。两条路都有承载的维度逐项比对出差异清单；旧路无承载且新核有值的维度列单路项不判差异。
批三按拟案 §3.5 扩入受管文件、代理证据区与受保护写入区证据重算，由 GJ-41 漂移.reconcile_all 供数。
对账只读，不写事件、不改文件。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import canonical_text, legacy_time_to_iso, load_json, nfc, posix_rel, sha256_text  # noqa: E402
from 事件日志 import read_valid, task_root_id_of, 停下报错  # noqa: E402
from 状态投影 import project  # noqa: E402

TZ = "+08:00"
DIMENSIONS = ("任务态", "占用态与占用", "步骤相位", "门禁项", "审查轮次表", "版本状态表",
              "读据记录", "确认与停点记录", "依赖登记", "发布登记")


def _norm_time(s, tz: str = TZ) -> str:
    if not s:
        return ""
    t = str(s).strip()
    if "T" in t:
        return t
    try:
        return legacy_time_to_iso(t, tz or TZ)
    except ValueError:
        return t


def _norm_time_tz(s, tz: str = TZ) -> str:
    return _norm_time(s, tz)


def _source_tz(events: list[dict]) -> str:
    for ev in events:
        if ev.get("type") == "基线导入":
            pl = ev.get("payload") or {}
            tz = str(pl.get("来源时区", "") or "").strip()
            if not tz:
                for item in pl.get("来源明细") or []:
                    if isinstance(item, dict) and item.get("来源时区"):
                        tz = str(item["来源时区"]).strip()
                        break
            if tz:
                return tz
    return TZ


def _sort_key(x) -> str:
    return canonical_text(x)


def _sorted(seq) -> list:
    return sorted(seq, key=_sort_key)


def _extract_rule_snapshot(events: list[dict]) -> dict | None:
    for ev in events:
        if ev.get("type") == "开工":
            snap = (ev.get("payload") or {}).get("规则表快照")
            if isinstance(snap, dict):
                return snap
    return None


def event_semantic(state: dict) -> dict:
    wi = state.get("工作项") or {}
    occ_state = state.get("占用态", "未占用")
    occ = state.get("占用") or {}
    gates = []
    for it in (wi.get("门禁项") or {}).values():
        if it.get("状态") == "待处理":
            gates.append({"类型": it.get("门禁类型", ""), "步": str(it.get("步号", "") or ""),
                          "状态": "待处理"})
    sem = {
        "任务态": state.get("任务态", "空根"),
        "占用态与占用": {"占用态": occ_state,
                    "会话": str(occ.get("会话", "") or "") if occ_state in ("占用中", "已接管") else ""},
        "步骤相位": {"当前步": str(wi.get("当前步", "") or ""),
                 "步骤相位": str(wi.get("步骤相位") or ""),
                 "历史相位": _sorted([str(k) for k, v in (wi.get("历史相位") or {}).items() if v == "已通过"])},
        "门禁项": _sorted(gates),
        "审查轮次表": _sorted([{"步": str(r.get("步号", "") or ""), "类别": str(r.get("类别", "")),
                            "序号": int(r.get("轮次序号", 0) or 0), "周期": int(r.get("轮次周期", 0) or 0),
                            "结论": str(r.get("结论", "")), "必改项数": int(r.get("必改项数", 0) or 0)}
                           for r in wi.get("轮次", [])]),
        "版本状态表": _sorted([{"产出编号": str(v.get("产出编号", "")), "版本号": v.get("版本号"),
                            "状态": str(v.get("状态", "")), "内容指纹": str(v.get("内容指纹", "")),
                            "fp_ver": v.get("指纹规则版本")} for v in wi.get("版本", [])]),
        "读据记录": _sorted([{"read_id": str(r.get("read_id", "")), "文件路径": str(r.get("文件路径", "")),
                          "步号": str(r.get("步号", ""))} for r in wi.get("读据", [])]),
        "确认与停点记录": _sorted(
            [{"类型": str(r.get("事件类型", "")), "确认人编号": str(r.get("确认人编号", "")),
              "答复": str(r.get("答复", "")), "确认时刻": _norm_time(r.get("确认时刻", ""))}
             for r in state.get("确认记录", []) + state.get("停点记录", [])]),
        "依赖登记": _sorted([{"产出编号": str(r.get("产出编号", "")),
                          "引用条目编号与指纹": r.get("引用条目编号与指纹"),
                          "事件类": str(r.get("事件类", "依赖登记"))} for r in wi.get("依赖", [])]),
        "发布登记": _sorted([{"版本号": str(r.get("版本号", "")), "包哈希": str(r.get("包哈希", "")),
                          "文件路径与指纹": r.get("文件路径与指纹")} for r in state.get("发布记录", [])]),
    }
    return sem


def _read_jsonl(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def legacy_semantic(root: str | Path, tz: str = TZ) -> tuple[dict, dict]:
    root = Path(root)
    batch = load_json(root / "批次状态.json", {}) or {}
    ws = load_json(root / "工作项状态.json", {}) or {}
    progress = load_json(root / "步骤进度.json", {}) or {}
    stop_ledger = _read_jsonl(root / "停点台账.jsonl")
    confirm_ledger = _read_jsonl(root / "确认事件.jsonl")
    review_ledger = _read_jsonl(root / "审查台账.jsonl")
    evidence_ledger = _read_jsonl(root / "取证事件.jsonl")
    doc_ledger = _read_jsonl(root / "文档登记.jsonl")
    dep_ledger = _read_jsonl(root / "依赖登记.jsonl")
    pub_ledger = _read_jsonl(root / "发布回执.jsonl")
    snap_ledger = _read_jsonl(root / "快照索引.jsonl")

    carriers = {
        "任务态": bool(batch) or bool(progress),
        "占用态与占用": bool(batch),
        "步骤相位": bool(batch) or bool(progress),
        "门禁项": bool(batch) or bool(stop_ledger),
        "审查轮次表": (root / "审查台账.jsonl").is_file(),
        "版本状态表": any((root / n).is_file() for n in ("文档登记.jsonl", "提交历史.jsonl", "快照索引.jsonl")),
        "读据记录": (root / "取证事件.jsonl").is_file(),
        "确认与停点记录": any((root / n).is_file() for n in ("确认事件.jsonl", "停点台账.jsonl")),
        "依赖登记": (root / "依赖登记.jsonl").is_file(),
        "发布登记": (root / "发布回执.jsonl").is_file(),
    }
    if not batch and not progress:
        task_state = "空根"
    else:
        if batch.get("active"):
            paused = any(str((v or {}).get("status", "")) == "paused"
                         for v in (ws.get("work_items") or {}).values())
            task_state = "已暂停" if paused else "办理中"
        else:
            task_state = "已关闭" if str(batch.get("batch", "") or "").strip() else "空根"
    owner = batch.get("owner") or {}
    occ_state = "未占用"
    occ_sess = ""
    if batch:
        if batch.get("active"):
            occ_state = "占用中"
            occ_sess = str(owner.get("session_id", "") or "")
        else:
            occ_state = "已释放"
    cur_step = str(batch.get("current_step", "") or "")
    phase = str(batch.get("phase", "") or "") if task_state in ("办理中", "已暂停") else (
        str(batch.get("phase", "") or "") if task_state == "已关闭" else "")
    if not batch and progress:
        steps_ = progress.get("steps") or {}
        cur_step = next((k for k, v in steps_.items() if str(v.get("status")) == "current"), "")
    passed = _sorted([str(k) for k, v in ((progress.get("steps") or {}) if progress else {}).items()
                      if str(v.get("status")) == "passed"])
    old_step = {"当前步": cur_step, "步骤相位": phase if task_state != "空根" else "", "历史相位": passed}
    gates = []
    if task_state in ("办理中", "已暂停"):
        stop_steps = {str(s) for s in (batch.get("stop_set") or [])}
        for row in (progress.get("steps") or {}).values():
            if str(row.get("status")) == "current" and cur_step in stop_steps:
                signed = any(str(r.get("event", "")) in ("stop_close", "stop_sign", "停点闭合", "停点签认")
                             and str(r.get("step", "") or r.get("stop_id", "")) in (cur_step, "S-" + cur_step)
                             for r in stop_ledger)
                if not signed:
                    gates.append({"类型": "停点等待", "步": cur_step, "状态": "待处理"})
        if not gates and cur_step and cur_step in stop_steps and phase == "待读依据":
            signed = any(str(r.get("event", "")) in ("stop_close", "stop_sign", "停点闭合", "停点签认")
                         for r in stop_ledger)
            if not signed:
                gates.append({"类型": "停点等待", "步": cur_step, "状态": "待处理"})
    review_rows = _sorted([{"步": str(r.get("step", "")), "类别": str(r.get("class", "")),
                            "序号": int(r.get("round", 0) or 0), "周期": 0,
                            "结论": str(r.get("conclusion", r.get("result", ""))), "必改项数": 0}
                           for r in review_ledger])
    version_rows = _sorted([{"产出编号": str(r.get("document", "")), "版本号": r.get("version"),
                             "状态": "", "内容指纹": str(r.get("fp", "")), "fp_ver": 0}
                            for r in doc_ledger])
    read_rows = _sorted([{"read_id": str(r.get("read_id", "")), "文件路径": str(r.get("file", "")),
                          "步号": str(r.get("step", ""))}
                         for r in evidence_ledger if r.get("event") == "read"])
    confirm_rows = _sorted(
        [{"类型": str(r.get("event", "")), "确认人编号": str(r.get("confirmer", "")),
          "答复": str(r.get("answer", "")), "确认时刻": _norm_time_tz(r.get("ts", ""), tz)}
         for r in confirm_ledger]
        + [{"类型": str(r.get("event", "")), "确认人编号": str(r.get("confirmer", "")),
            "答复": str(r.get("answer", "")), "确认时刻": _norm_time_tz(r.get("ts", ""), tz)}
           for r in stop_ledger if r.get("confirmer") is not None])
    dep_rows = _sorted([r for r in dep_ledger])
    pub_rows = _sorted([{"版本号": str(r.get("版本号", "")), "包哈希": str(r.get("发布包哈希", "")),
                         "文件路径与指纹": {"路径": str(r.get("document", "")), "指纹": str(r.get("fp", ""))}}
                        for r in pub_ledger])
    sem = {
        "任务态": task_state,
        "占用态与占用": {"占用态": occ_state, "会话": occ_sess if occ_state in ("占用中", "已接管") else ""},
        "步骤相位": old_step,
        "门禁项": _sorted(gates),
        "审查轮次表": review_rows,
        "版本状态表": version_rows,
        "读据记录": read_rows,
        "确认与停点记录": confirm_rows,
        "依赖登记": dep_rows,
        "发布登记": pub_rows,
    }
    return sem, carriers


def _empty_new(dim: str, val) -> bool:
    if dim == "任务态":
        return val in ("空根", "")
    if dim == "占用态与占用":
        return val.get("占用态") in ("未占用", "") and not val.get("会话")
    if dim == "步骤相位":
        return not val.get("步骤相位") and not val.get("当前步") and not val.get("历史相位")
    if isinstance(val, (list, dict)):
        return not val
    return not val


def _carried_fields(dim: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """按旧台账承载字段归一：返回 (比对列, 旧路不承载列)。"""
    if dim == "审查轮次表":
        return ("步", "类别", "序号", "结论"), ("周期", "必改项数")
    if dim == "版本状态表":
        return ("产出编号", "版本号", "内容指纹"), ("状态", "fp_ver")
    return (), ()


def _project_rows(rows: list, keep: tuple[str, ...]) -> list[dict]:
    return _sorted([{k: r.get(k) for k in keep} for r in rows])


def 对账执行(root: str | Path, now: str | None = None) -> dict:
    root = Path(root)
    events, tail = read_valid(root)
    trid = task_root_id_of(events) or ("TR-" + sha256_text(str(root.resolve()))[:8])
    rule = _extract_rule_snapshot(events)
    state = project(events, task_root_id=trid, rule_version=str((rule or {}).get("规则表版本", "")), 规则表=rule)
    new_sem = event_semantic(state)
    tz = _source_tz(events)
    old_sem, carriers = legacy_semantic(root, tz=tz)
    diffs = []
    compared = []
    single = []
    idx = 0
    for dim in DIMENSIONS:
        if not carriers.get(dim):
            if _empty_new(dim, new_sem[dim]):
                compared.append(dim)
                continue
            single.append({"维度": dim, "事件路径值": new_sem[dim], "说明": "旧路无承载，列单路项不判差异"})
            continue
        compared.append(dim)
        keep, dropped = _carried_fields(dim)
        a_rows, b_rows = new_sem[dim], old_sem[dim]
        if keep:
            for col in dropped:
                vals = [r.get(col) for r in a_rows if r.get(col) not in (None, "", 0)]
                if vals:
                    single.append({"维度": "%s.%s" % (dim, col), "事件路径值": vals,
                                   "说明": "旧台账缺承载列，列单路项不判差异"})
            a_rows = _project_rows(a_rows, keep)
            b_rows = _project_rows(b_rows, keep)
        a = canonical_text(a_rows)
        b = canonical_text(b_rows)
        if a != b:
            idx += 1
            diffs.append({"差异编号": "D-%04d" % idx, "区域": "影子对账", "维度": dim,
                          "对象编号": dim, "事件路径值": a_rows, "旧路径值": b_rows,
                          "定位": "事件投影 seq=%s / 旧状态文件" % (state.get("最后事件序号", 0)),
                          "差异型": "语义不等"})
    # 批三：受管文件、代理证据区与受保护写入区重算
    reserve = {"受管文件": {"核对项数": 0, "差异条数": 0},
               "代理证据区": {"核对项数": 0, "差异条数": 0},
               "受保护写入区": {"核对项数": 0, "差异条数": 0}}
    try:
        if str(_HERE.parent / "GJ-41 受保护区程序") not in sys.path:
            sys.path.insert(0, str(_HERE.parent / "GJ-41 受保护区程序"))
        from 漂移 import reconcile_all
        rec = reconcile_all(root, events)
        reserve = {"受管文件": rec["受管文件"], "代理证据区": rec["代理证据区"],
                   "受保护写入区": rec["受保护写入区"]}
        for d in rec["差异清单"]:
            idx += 1
            item = dict(d)
            item["差异编号"] = "D-%04d" % idx
            diffs.append(item)
    except Exception as exc:  # 受保护区模块缺失或异常按停下报错处置
        raise 停下报错("规则缺失", "受保护区对账模块异常：%s" % exc)
    return {
        "命令": "对账",
        "差异条数": len(diffs),
        "差异清单": diffs,
        "比对维度": compared,
        "单路项": single,
        "受管文件对账": reserve["受管文件"],
        "证据区对账": reserve["代理证据区"],
        "受保护写入区对账": reserve["受保护写入区"],
        "来源时区": tz,
        "事件数": len(events),
        "头序号": state.get("最后事件序号", 0),
        "头哈希": state.get("头哈希", ""),
        "尾行完整": "不完整" if tail.get("修复需要") else "完整",
        "对账时刻": now or datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%dT%H:%M:%S+08:00"),
    }
