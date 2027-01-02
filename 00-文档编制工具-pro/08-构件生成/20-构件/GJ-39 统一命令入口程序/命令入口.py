#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一命令入口程序（GJ-39）：只读命令六条与写入命令五族四十条的统一入口。

规则以 04 号 §3（命令与事件、原因码）与 05 号 §5.2（追加十步）、06 号 §5（nonce 八项）为准。
机器可读输出固定字段：命令编号、前事件序号、后事件序号、结论、原因码、待裁定编号、下一步命令。
协议层拒绝不留事件；业务层拒绝追加命令拒绝事件并按处置开立门禁项；幂等查在期望序号与 nonce 核验之前。
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序",
           "GJ-41 受保护区程序", "GJ-43 依赖与重做程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import (  # noqa: E402
    ENGINE_VERSION, SCHEMA_VERSION, canonical_bytes, file_fp_v1, load_json, sha256_hex, sha256_text,
)
from 事件日志 import (  # noqa: E402
    CONTROL_EVENTS, archive_if_needed, load_event_types, load_params, log_path, read_valid, repair_locked,
    task_root_id_of, verify_chain, write_event_locked, 停下报错, 协议拒绝, 日志锁, 写后失败,
)
from 状态投影 import project, 投影错误  # noqa: E402
from 派生视图 import rebuild_views, 任务状态简报  # noqa: E402
import 规则表 as 规则表模块  # noqa: E402
import 证据摘要 as 证据摘要模块  # noqa: E402
import 锚点 as 锚点模块  # noqa: E402
import 依赖重做 as 依赖重做模块  # noqa: E402

MATRIX_FILE = _HERE / "命令矩阵.json"
CODES_FILE = _HERE / "原因码表.json"
ISSUE_DIR_REL = "受保护区/受保护写入区/签发记录"
CONFIRMER_DIR_REL = "受保护区/受保护写入区/确认人"
SNAP_DIR_REL = "受保护区/代理证据区/版本快照"
RECEIPT_DIR_REL = "受保护区/受保护写入区/发布回执"
CTRL_ARGS = {"角色", "会话", "进程", "机器", "命令编号", "幂等键", "期望序号", "任务根", "现在", "nonce", "参数哈希", "确认人编号", "作者会话", "说明"}
TZ8 = timezone(timedelta(hours=8))
CONFIRM_KINDS = ("gate", "red_card", "sampling", "reader", "after_fact", "exemption", "acceptance", "grade_basis",
                 "delete_merge", "single_route", "change_package", "import_switch")
CONCLUSIONS = {
    "拦一条命令": ("准", "驳回", "关闭"),
    "例外放行一道门": ("准", "驳回", "驳回并追加轮次", "关闭"),
    "熔断后允许停": ("准停", "驳回", "关闭"),
}
CORRECTION_WHITELIST = ("答复正文", "确认时刻", "复查意见", "凑数处数")
PROTECTED_COMMANDS = ("签发确认卡", "确认签署", "停点答复", "确认人裁定", "变更确认人", "更正", "暂停", "取消",
                      "释放任务", "重开任务", "重开一步", "交接", "迁移规则")
NO_ITEM_PROTECTED = ("变更确认人", "更正", "暂停", "取消", "释放任务", "重开任务", "重开一步", "交接", "迁移规则")
FORBIDDEN_CORRECTION_FIELDS = ("结论", "答复", "批准范围", "放行条目集合", "裁定结论", "变更清单指纹", "沿用清单")
FORBIDDEN_KIND_FIELDS = {"red_card": ("裁定",), "sampling": ("结论",), "exemption": ("放行哪一条",),
                         "veto": ("处置",)}

_MATRIX = None
_CODES = None
_TYPES = None

# 全局回执上下文：本模块不保存跨调用状态
_RUN: dict = {}


def load_matrix() -> dict:
    global _MATRIX
    if _MATRIX is None:
        m = load_json(MATRIX_FILE)
        if not isinstance(m, dict) or not isinstance(m.get("命令"), dict):
            raise 停下报错("规则缺失", "命令矩阵读不了")
        _MATRIX = m
    return _MATRIX


def load_codes() -> dict:
    global _CODES
    if _CODES is None:
        c = load_json(CODES_FILE)
        if not isinstance(c, dict) or not isinstance(c.get("原因码"), dict):
            raise 停下报错("规则缺失", "原因码表读不了")
        _CODES = c
    return _CODES


def load_types() -> dict:
    global _TYPES
    if _TYPES is None:
        _TYPES = load_event_types()
    return _TYPES


def _disposition(code: str) -> str:
    return str((load_codes()["原因码"].get(code) or {}).get("处置", "业务拒绝留事件"))


def _now_iso(现在: str | None = None) -> str:
    if 现在:
        return str(现在)
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _parse_time(s: str) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s))
        if t.tzinfo is None:
            t = t.replace(tzinfo=TZ8)
        return t
    except Exception:
        return None


def _deadline(now: str, hours: int = 0, days: int = 7) -> str:
    t = _parse_time(now) or datetime.now(TZ8)
    return (t + timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _sha8(text: str) -> str:
    return sha256_text(str(text))[:8]


def _args_reject():  # 占位，保持命名风格一致
    raise NotImplementedError


def _params_hash(args: dict) -> str:
    clean = {k: v for k, v in args.items() if k not in CTRL_ARGS}
    return sha256_hex(canonical_bytes(clean))


def _actor(角色: str, 会话: str, 进程: str = "", 机器: str = "") -> dict:
    if 角色 in ("确认人", "确认通道", "发布代理"):
        return {"kind": "受保护写入方", "role": 角色}
    if 角色 == "钩子":
        return {"kind": "钩子", "role": "钩子", "session": 会话}
    if 角色 == "工具维护者":
        return {"kind": "人", "role": "工具维护者"}
    if 角色 == "新会话":
        return {"kind": "会话", "role": "新会话", "session": 会话}
    if 角色 == "写者会话":
        return {"kind": "会话", "role": "写者会话", "session": 会话}
    return {"kind": "会话", "role": 角色 or "主笔", "session": 会话}


def _default_task_root_id(root: Path) -> str:
    return "TR-" + sha256_text(str(root.resolve()))[:8]


def _out(命令编号="", 前=0, 后=0, 结论="", 原因码="", 待裁定编号="", 下一步="", **extra) -> dict:
    out = {
        "命令编号": 命令编号, "前事件序号": 前, "后事件序号": 后, "结论": 结论,
        "原因码": 原因码, "待裁定编号": 待裁定编号, "下一步命令": 下一步,
    }
    out.update(extra)
    return out



# ------------------------------------------------------------------ 批二辅助


def _intercept_counts(events: list[dict]) -> dict:
    """同一原因码自上次裁定后连续拦截次数，由事件日志计得。"""
    pr_reason = {}
    for ev in events:
        if ev.get("type") == "门禁开立":
            pl = ev.get("payload") or {}
            if pl.get("门禁类型") == "待裁定":
                pr_reason[str(pl.get("项编号", ""))] = str(pl.get("原因码", ""))
    last_ruling = {}
    for ev in events:
        if ev.get("type") == "裁定":
            pl = ev.get("payload") or {}
            code = pr_reason.get(str(pl.get("待裁定编号", "")), "")
            if code:
                last_ruling[code] = max(last_ruling.get(code, 0), int(ev.get("seq", 0) or 0))
            if pl.get("类别") == "熔断后允许停":
                c2 = str(pl.get("原因码", "") or "")
                if c2:
                    last_ruling[c2] = max(last_ruling.get(c2, 0), int(ev.get("seq", 0) or 0))
    counts = {}
    for ev in events:
        if ev.get("type") == "拦截登记":
            pl = ev.get("payload") or {}
            code = str(pl.get("原因码", "") or "")
            if int(ev.get("seq", 0) or 0) > last_ruling.get(code, 0):
                counts[code] = counts.get(code, 0) + 1
    return counts


def _breaker_rounds(events: list[dict]) -> dict:
    """已登记熔断按 原因码|会话 计次，供钩子取下一个熔断轮次。"""
    out = {}
    for ev in events:
        if ev.get("type") == "熔断":
            pl = ev.get("payload") or {}
            key = "%s|%s" % (str(pl.get("原因码", "")), str(pl.get("会话", "")))
            out[key] = out.get(key, 0) + 1
    return out


def _as_dict(v) -> dict:
    if isinstance(v, dict):
        return dict(v)
    if isinstance(v, str) and v.strip():
        try:
            d = json.loads(v)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def _successor_of(events: list[dict]):
    for ev in events:
        if ev.get("type") == "开工":
            p = ev.get("payload") or {}
            sid = str(p.get("继任确认人编号", "") or "")
            cred = ""
            if sid:
                sc = p.get("继任确认人凭据种类与摘要")
                if isinstance(sc, dict):
                    cred = str(sc.get("凭据摘要", "") or "")
                cred = cred or str(p.get("继任确认人凭据摘要", "") or "")
            return sid, cred
    return "", ""


def _write_confirmer(root: Path, cid: str, 实名: str, 种类: str, 摘要: str, 生效期: str,
                     绑定命令编号: str, 角色: str = "确认人", extra: dict | None = None) -> Path:
    p = root / CONFIRMER_DIR_REL / (str(cid) + ".json")
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"确认人编号": str(cid), "实名": str(实名), "凭据种类": str(种类), "凭据摘要": str(摘要),
           "生效期": str(生效期), "绑定命令编号": str(绑定命令编号), "角色": 角色, "写入时刻": _now_iso()}
    if extra:
        rec.update(extra)
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _find_record_by_digest(root: Path, digest: str) -> dict | None:
    d = root / ISSUE_DIR_REL
    if not d.is_dir():
        return None
    for f in d.glob("*.json"):
        rec = load_json(f)
        if isinstance(rec, dict) and str(rec.get("nonce 摘要", "")) == digest:
            return rec
    return None


def _purge_expired_records(root: Path, now: str) -> None:
    d = root / ISSUE_DIR_REL
    if not d.is_dir():
        return
    now_t = _parse_time(now)
    for f in d.glob("*.json"):
        rec = load_json(f)
        if not isinstance(rec, dict) or rec.get("状态") != "未用":
            continue
        end = _parse_time(str((rec.get("有效期起止") or {}).get("止", "")))
        if end is not None and now_t is not None and now_t > end:
            rec["状态"] = "已作废"
            rec["状态时刻"] = now
            rec["清除时刻"] = now
            f.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ 只读命令

def _read_only(root: Path, command: str, args: dict, 角色: str, 会话: str, now: str) -> dict:
    if command == "校验链":
        res = verify_chain(root)
        return _out(结论=res.get("结论"), 原因码=res.get("原因码", ""), 结果=res,
                    下一步="写入命令在锁内修复" if res.get("尾行完整") == "不完整" else "")
    if command == "重建视图":
        try:
            state, tail = _project_root_safe(root)
            views = rebuild_views(root, state=state, write_cache=args.get("写视图", True) is not False)
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        return _out(结论="成功", 前=int(state.get("最后事件序号", 0)), 后=int(state.get("最后事件序号", 0)),
                    原因码="尾行不完整待修复" if tail.get("修复需要") else "", 结果=views,
                    下一步="写入命令在锁内修复" if tail.get("修复需要") else "")
    if command == "看状态":
        try:
            state, tail = _project_root_safe(root, rule=args.get("规则快照"))
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        brief = 任务状态简报(state)
        try:
            _evs, _t = read_valid(root)
            _counts = _intercept_counts(_evs)
            _rounds = _breaker_rounds(_evs)
        except Exception:
            _counts, _rounds = {}, {}
        return _out(结论="成功", 前=int(state.get("最后事件序号", 0)), 后=int(state.get("最后事件序号", 0)),
                    原因码="尾行不完整待修复" if tail.get("修复需要") else "",
                    结果={"状态简报": brief, "阻塞项清单": brief["阻塞项"], "超期项": brief["超期项"],
                          "拦截计数": _counts, "熔断轮次": _rounds,
                          "规则表版本": str(state.get("规则表版本", "") or "")})
    if command == "对账":
        try:
            from 对账 import 对账执行
        except Exception as exc:
            return _out(结论="停下报错", 原因码="规则缺失", 说明="对账模块读不了：%s" % exc)
        try:
            res = 对账执行(root, now=now)
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        try:
            _ev0, _tail0 = read_valid(root)
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        return _out(结论="成功" if int(res.get("差异条数", 0)) == 0 else "发现异常",
                    原因码="尾行不完整待修复" if _tail0.get("修复需要") else "",
                    结果=res, 下一步="写入命令在锁内修复" if _tail0.get("修复需要") else "")
    if command == "预演":
        target = str(args.get("目标命令") or "")
        try:
            state, tail = _project_root_safe(root, rule=args.get("规则快照"))
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        if target == "写入":
            target = str(args.get("命令") or "")
        if not target:
            return _out(结论="停下报错", 原因码="状态组合非法", 说明="预演须给 --目标命令")
        m = load_matrix().get("命令", {})
        spec = m.get(target)
        if spec is None or spec.get("族") == "只读":
            return _out(结论="停下报错", 原因码="状态组合非法", 说明="预演目标命令不合法")
        ctx = {"args": args, "state": state, "角色": 角色, "会话": 会话}
        code = _blocked_code(ctx, target, spec)
        if code:
            return _out(结论="待裁定" if code in ("待裁定未闭", "门禁项未闭合", "待确认") else "拒绝",
                        原因码="尾行不完整待修复" if tail.get("修复需要") else code,
                        下一步="签发确认卡" if code == "待确认" else "确认人裁定")
        if not _state_allows(target, spec, state):
            return _out(结论="拒绝", 原因码="尾行不完整待修复" if tail.get("修复需要") else "状态组合非法")
        return _out(结论="放行", 原因码="尾行不完整待修复" if tail.get("修复需要") else "",
                    下一步="写入命令在锁内修复" if tail.get("修复需要") else target)
    if command == "收口判定":
        try:
            state, tail = _project_root_safe(root, rule=args.get("规则快照"))
        except 停下报错 as exc:
            return _out(结论="停下报错", 原因码=exc.原因码, 说明=exc.说明)
        bad = []
        wi = state.get("工作项")
        if state.get("任务态") != "办理中":
            bad.append({"维度": "任务态", "现值": state.get("任务态"), "原因码": "状态组合非法"})
        if wi:
            for item in wi["门禁项"].values():
                if item.get("状态") == "待处理":
                    bad.append({"维度": "门禁项", "项编号": item.get("项编号"), "门禁类型": item.get("门禁类型"),
                                "原因码": "门禁项未闭合"})
            for s in wi.get("步骤清单", []):
                if wi["历史相位"].get(s) != "已通过":
                    bad.append({"维度": "步骤相位", "步号": s, "原因码": "状态组合非法"})
        if tail.get("修复需要"):
            bad.append({"维度": "尾行完整", "现值": "不完整", "原因码": "尾行不完整待修复"})
        tail_code = "尾行不完整待修复" if tail.get("修复需要") else ""
        if any(b.get("门禁类型") == "待裁定" for b in bad):
            return _out(结论="建议转待裁定", 原因码=tail_code or (bad[0].get("原因码") or ""),
                        结果={"不可停项清单": bad})
        return _out(结论="可停" if not bad else "不可停",
                    原因码=tail_code if tail_code else ("" if not bad else (bad[0].get("原因码") or "")),
                    结果={"不可停项清单": bad})
    return _out(结论="停下报错", 原因码="状态组合非法", 说明="未知只读命令")


def _project_root_safe(root: Path, rule: dict | None = None):
    events, tail = read_valid(root)
    trid = task_root_id_of(events) or _default_task_root_id(root)
    snap = _extract_rule_snapshot(events)
    state = project(events, task_root_id=trid, rule_version=(rule or {}).get("规则表版本", ""),
                    规则表=rule or snap)
    return state, tail


def _extract_rule_snapshot(events: list[dict]) -> dict | None:
    for ev in events:
        if ev.get("type") == "开工":
            p = ev.get("payload") or {}
            snap = p.get("规则表快照")
            if isinstance(snap, dict):
                return snap
    return None


# ------------------------------------------------------------------ 通用守卫辅助

def _wi(state: dict) -> dict:
    return state.get("工作项") or {}


def _confirmer_id(state: dict) -> str:
    wi = state.get("工作项") or {}
    return str((wi.get("确认人") or {}).get("确认人编号", "") or "")


def _open_items(state: dict, gtype: str | None = None) -> list[dict]:
    wi = state.get("工作项") or {}
    out = []
    for item in (wi.get("门禁项") or {}).values():
        if item.get("状态") != "待处理":
            continue
        if gtype and item.get("门禁类型") != gtype:
            continue
        out.append(item)
    return sorted(out, key=lambda x: str(x.get("项编号")))


def _next_item_id(state: dict, prefix: str) -> str:
    wi = state.get("工作项") or {}
    n = 0
    for k in (wi.get("门禁项") or {}):
        if str(k).startswith(prefix + "-"):
            n += 1
    return "%s-%04d" % (prefix, n + 1)


def _blocked_code(ctx: dict, command: str, spec: dict) -> str | None:
    state = ctx["state"]
    args = ctx["args"]
    for item in _open_items(state):
        gt = item.get("门禁类型")
        if gt == "停点等待" and command in ("过步", "关闭", "发布"):
            return "停点未签"
        if gt == "确认" and item.get("被拦命令") == command:
            return "待确认"
        if gt == "过程末审核" and command in ("关闭", "发布"):
            return "门禁项未闭合"
        if gt == "待裁定":
            cat = item.get("类别")
            if cat == "拦一条命令" and item.get("被拦命令") == command:
                req_path = str(args.get("路径") or args.get("文件路径") or "")
                it_path = str(item.get("路径") or "")
                if command == "覆盖" and req_path and it_path and req_path != it_path:
                    continue
                return "待裁定未闭"
            if cat == "例外放行一道门" and command == "过步":
                return "待裁定未闭"
        if gt == "阻断":
            src = item.get("来源")
            if src == "熔断" and spec.get("改写命令"):
                return "门禁项未闭合"
            if src == "漂移" and command in ("覆盖", "还原", "提交", "发布", "过步", "关闭"):
                req_path = str(args.get("路径") or args.get("文件路径") or "")
                blk_path = str(item.get("路径") or "")
                if req_path and blk_path and req_path != blk_path:
                    continue
                tid = str(args.get("待裁定编号") or "")
                if command == "还原" and tid:
                    pr = _find_item(state, tid)
                    if pr and pr.get("状态") == "已关闭" and _conclusion_of(state, tid) == "驳回":
                        continue
                if command == "覆盖" and tid and str(item.get("关联待裁定编号") or "") == tid:
                    pr = _find_item(state, tid)
                    if pr and pr.get("状态") == "已关闭" and _conclusion_of(state, tid) == "准":
                        continue
                if command == "关闭" and item.get("来源") == "漂移" and _drift_blocks_closing(state):
                    return "门禁项未闭合"
                return "门禁项未闭合"
    return None


def _drift_blocks_closing(state: dict) -> bool:
    return True


def _conclusion_of(state: dict, 待裁定编号: str) -> str:
    wi = state.get("工作项") or {}
    item = (wi.get("门禁项") or {}).get(str(待裁定编号))
    if not item:
        return ""
    return str(item.get("裁定结论", ""))


def _find_item(state: dict, item_id: str) -> dict | None:
    wi = state.get("工作项") or {}
    return (wi.get("门禁项") or {}).get(str(item_id))


def _state_allows(command: str, spec: dict, state: dict) -> bool:
    ts = state.get("任务态", "空根")
    protected = bool(spec.get("受保护通道")) or bool(spec.get("受保护写入方"))
    if ts == "空根":
        return command in ("导入", "备料", "开工")
    if ts == "已导入":
        return command == "开工" or bool(spec.get("受保护通道"))
    if ts == "已取消":
        return False
    if ts == "已关闭":
        return command in ("重开任务", "变更确认人", "更正", "签发确认卡")
    if ts == "已暂停":
        if command in ("恢复", "占用", "接管") or spec.get("受保护通道"):
            return True
        return command in ("变更确认人", "更正")
    if ts == "已阻塞":
        if command in ("占用", "接管") or spec.get("受保护通道"):
            return True
        return not spec.get("改写命令")
    # 办理中
    return True


def _active_confirm_for(state: dict, command: str, kind: str | None = None) -> list[dict]:
    out = []
    for item in _open_items(state, "确认"):
        if item.get("被拦命令") != command and item.get("确认种类") != kind:
            continue
        if kind and item.get("确认种类") != kind:
            continue
        out.append(item)
    return out


def _signed_confirm(state: dict, kind: str, fp: str = "") -> bool:
    for rec in state.get("确认记录", []):
        if rec.get("事件类型") != "确认":
            continue
        if rec.get("确认种类") != kind:
            continue
        if fp:
            if kind == "change_package":
                zy = rec.get("专有栏") or {}
                val = str(zy.get("变更清单指纹", "") or "") if isinstance(zy, dict) else ""
                if not val:
                    val = str(rec.get("所审版本指纹", "") or "")
            else:
                val = str(rec.get("所审版本指纹", "") or "")
            if val != fp:
                continue
        return True
    return False


def _reject(code: str, 说明: str = "", gates: list[dict] | None = None) -> dict:
    return {"ok": False, "code": code, "说明": 说明, "gates": gates or []}


def _ok(events: list[dict], **extra) -> dict:
    d = {"ok": True, "events": events}
    d.update(extra)
    return d


def _ev(etype: str, payload: dict, step: str = "") -> dict:
    return {"type": etype, "payload": payload, "step": step}


def _gate_event(项编号: str, 门禁类型: str, 开立来源: str, 所需确认人: str, 拦截命令集: list,
                期限: str, **extra) -> dict:
    p = {"项编号": 项编号, "门禁类型": 门禁类型, "开立来源事件编号": 开立来源,
         "所需确认人": 所需确认人, "拦截命令集": 拦截命令集, "期限": 期限}
    p.update({k: v for k, v in extra.items() if v is not None})
    return _ev("门禁开立", p)


def _is_real_name(name: str) -> bool:
    n = str(name or "").strip()
    if not n:
        return False
    return n not in ("确认人", "待", "AI", "自动", "未知", "无")


def _latest_version(state: dict, 产出编号: str = "", 路径: str = "") -> dict | None:
    wi = state.get("工作项") or {}
    cands = []
    for v in wi.get("版本", []):
        if 产出编号 and str(v.get("产出编号")) != str(产出编号):
            continue
        if 路径 and str(v.get("路径")) != str(路径):
            continue
        cands.append(v)
    if not cands:
        return None
    return sorted(cands, key=lambda v: (int(v.get("版本号", 1) or 1), str(v.get("事件编号", ""))))[-1]


def _resolve_path(root: Path, p: str) -> Path:
    pp = Path(p)
    if pp.is_absolute():
        return pp
    if (root / p).is_file():
        return root / p
    return _HERE.parents[3] / p if len(_HERE.parents) > 3 else root / p


def _actual_fp(root: Path, p: str, args: dict) -> str:
    if args.get("实际指纹"):
        return str(args["实际指纹"])
    if not p:
        return ""
    pp = _resolve_path(root, p)
    if pp.is_file():
        return file_fp_v1(pp)
    return ""


def _params_of_command(args: dict) -> dict:
    return {k: v for k, v in args.items() if k not in CTRL_ARGS}


# ------------------------------------------------------------------ 各命令 handler

def _h_导入(ctx):
    state = ctx["state"]
    events = ctx["events"]
    for ev in events:
        if ev.get("type") in ("基线导入", "开工"):
            return _reject("状态组合非法", "已有基线导入或开工事件")
    from 旧状态导入 import import_root  # 经 GJ-42
    try:
        res = import_root(ctx["root"], tz=ctx["args"].get("来源时区", "+08:00"),
                          task_root_id=str(ctx["args"].get("任务根编号") or ctx["trid"]),
                          actor=ctx["actor"], command_id=ctx["command_id"], idem_key=ctx["idem_key"],
                          now=ctx["now"], payload_extra={})
    except 停下报错 as exc:
        if exc.原因码 == "导入源不可读":
            return _reject("导入源不可读", exc.说明)
        raise
    ev = _ev("基线导入", res["payload"])
    return _ok([ev], 导入结果=res)


def _h_备料(ctx):
    state = ctx["state"]
    if state.get("任务态") != "空根":
        return _reject("状态组合非法", "备料只适用空根")
    return _ok([_ev("备料登记", {"清单版本": str(ctx["args"].get("清单版本", "v1")),
                                "规则表版本": str(ctx["args"].get("规则表版本", ""))})])


def _h_开工(ctx):
    state = ctx["state"]
    args = ctx["args"]
    ts = state.get("任务态", "空根")
    if ts not in ("空根", "已导入"):
        return _reject("状态组合非法", "开工须空根或已导入")
    cid = str(args.get("确认人编号", "")).strip()
    if not cid:
        return _reject("无确认人", "开工须实名确认人")
    if not _is_real_name(cid):
        return _reject("确认人非实名", "确认人编号为泛称")
    real_name = str(args.get("确认人实名") or cid).strip()
    if not _is_real_name(real_name):
        return _reject("确认人非实名", "确认人实名缺失或为泛称")
    cred = str(args.get("确认人凭据摘要", "")).strip()
    if not cred:
        return _reject("无确认人", "确认人凭据未登记")
    if args.get("继任确认人编号"):
        if not str(args.get("继任确认人凭据摘要", "")).strip():
            return _reject("无确认人", "继任确认凭据未登记")
    if ts == "已导入":
        snap_fp = str(state.get("导入快照摘要", ""))
        if not _signed_confirm(state, "import_switch", snap_fp):
            gates = []
            if not _active_confirm_for(state, "开工", "import_switch"):
                gates.append({"门禁类型": "确认", "确认种类": "import_switch", "被拦命令": "开工",
                              "所审版本指纹": snap_fp, "拦截命令集": ["开工"], "所需确认人": cid})
            return _reject("未签切换确认", "已导入任务未签切换确认", gates)
    grade = str(args.get("质量等级", "良好") or "良好")
    try:
        rule = 规则表模块.derive(grade)
    except 停下报错:
        raise
    wi = str(args.get("工作项编号", "") or "")
    if not wi:
        batch = str(args.get("批次", "B-01") or "B-01")
        wi = "%s-1" % batch
    trid = str(args.get("任务根编号") or ctx["trid"])
    now = ctx["now"]
    lease = load_params()["租约时长"]
    t = _parse_time(now) or datetime.now(TZ8)
    lease_end = (t + timedelta(seconds=int(lease))).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    steps = args.get("步骤清单") if isinstance(args.get("步骤清单"), list) else ["1", "2", "3", "4", "5", "6", "7"]
    stops = args.get("停点清单") if isinstance(args.get("停点清单"), list) else list(rule.get("停点步骤") or [])
    must_read = args.get("必读清单") if isinstance(args.get("必读清单"), list) else []
    req_classes = args.get("所需审查类别") if isinstance(args.get("所需审查类别"), list) else 规则表模块.所需类别(rule, steps[0] if steps else "1")
    payload = {
        "任务根编号": trid, "工作项编号": wi,
        "确认人编号": cid, "确认人凭据种类": str(args.get("确认人凭据种类", "受保护终端会话标识")),
        "确认人凭据摘要": cred, "确认人生效期": str(args.get("确认人生效期", "长期")),
        "规则表版本": rule["规则表版本"], "引擎版本": ENGINE_VERSION, "schema版本": SCHEMA_VERSION,
        "占用会话": str(args.get("会话编号") or ctx["会话"]), "进程": str(args.get("进程") or ctx["进程"] or str(os.getpid())),
        "机器标识": str(args.get("机器标识") or ctx["机器"] or "本机"),
        "租约到期时刻": lease_end,
        "质量等级": grade, "步骤清单": steps, "停点清单": stops, "必读清单": must_read,
        "必读清单版本": str(args.get("必读清单版本", "v1")), "所需审查类别": req_classes,
        "规则表快照": rule,
    }
    if args.get("继任确认人编号"):
        payload["继任确认人编号"] = str(args["继任确认人编号"])
        payload["继任确认人凭据种类与摘要"] = {"凭据种类": str(args.get("继任确认人凭据种类", "受保护终端会话标识")),
                                      "凭据摘要": str(args.get("继任确认人凭据摘要", ""))}
        payload["继任确认人生效期"] = str(args.get("继任确认人生效期", "长期"))
    # 登记确认人最小映射（受保护区受保护写入区确认人目录，不入公开仓库）
    try:
        _write_confirmer(ctx["root"], cid, real_name, str(args.get("确认人凭据种类", "受保护终端会话标识")),
                         cred, str(args.get("确认人生效期", "长期")), ctx["command_id"],
                         extra={"绑定开工命令编号": ctx["command_id"]})
        if args.get("继任确认人编号"):
            sid = str(args["继任确认人编号"])
            _write_confirmer(ctx["root"], sid, str(args.get("继任确认人实名") or sid),
                             str(args.get("继任确认人凭据种类", "受保护终端会话标识")),
                             str(args.get("继任确认人凭据摘要", "")), str(args.get("继任确认人生效期", "长期")),
                             ctx["command_id"], 角色="继任确认人")
    except OSError:
        pass
    return _ok([_ev("开工", payload)], 规则表=rule)


def _h_发卡(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法", "发卡须办理中")
    wi = _wi(state)
    if wi.get("步骤相位") != "未开工":
        return _reject("状态组合非法", "发卡须步骤相位未开工")
    step = str(args.get("步号", "") or wi.get("当前步", "1"))
    if wi.get("步骤清单") and step not in wi["步骤清单"]:
        return _reject("步不在清单", "步号 %s 不在清单" % step)
    code = _blocked_code(ctx, "发卡", load_matrix()["命令"]["发卡"])
    if code:
        return _reject(code)
    card_fp = str(args.get("卡指纹", "") or ("card-" + step + "-" + ctx["now"]))
    stop = step in (wi.get("停点清单") or [])
    events = [_ev("发卡", {"步号": step, "卡指纹": card_fp}, step=step)]
    if stop:
        sp_id = _next_item_id(state, "SP")
        stop_no = str(args.get("停点编号", "") or ("S-" + step))
        events.append(_ev("停点卡", {"停点编号": stop_no, "停点项编号": sp_id,
                                    "议单指纹": str(args.get("议单指纹", "议题-" + step)),
                                    "停点原因": str(args.get("停点原因", "步在停点清单"))}, step=step))
        src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
        events.append(_gate_event(sp_id, "停点等待", src, _confirmer_id(state),
                                  ["过步", "关闭", "发布"], _deadline(ctx["now"]),
                                  步号=step, 停点编号=stop_no, 停点卡指纹=card_fp, 卡指纹=card_fp))
    return _ok(events)


def _h_重发卡(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    items = [x for x in _open_items(state, "停点等待") if int(x.get("否决轮次", 0) or 0) > 0]
    if not items:
        return _reject("状态组合非法", "无被否决的待处理停点项")
    item = items[0]
    code = _blocked_code(ctx, "重发卡", load_matrix()["命令"]["重发卡"])
    if code:
        return _reject(code)
    rule = ctx.get("rule") or {}
    limit = int(rule.get("否决轮次上限", 1) or 1)
    veto = int(item.get("否决轮次", 0) or 0)
    tid = str(args.get("待裁定编号", "") or "")
    exempt = False
    if tid:
        pr = _find_item(state, tid)
        if pr and pr.get("状态") == "已关闭" and _conclusion_of(state, tid) == "准":
            exempt = True
    if veto >= limit and not exempt:
        gates = [{"门禁类型": "待裁定", "类别": "拦一条命令", "被拦命令": "重发卡",
                  "原因码": "轮次超限", "拦截命令集": ["重发卡"]}]
        return _reject("轮次超限", "否决轮次达上限", gates)
    step = str(args.get("步号", "") or item.get("步号", "") or _wi(state).get("当前步", ""))
    card_fp = str(args.get("卡指纹", "") or ("card-" + step + "-" + ctx["now"]))
    old_fp = str(item.get("卡指纹", "") or item.get("停点卡指纹", ""))
    events = [_ev("重发卡", {"步号": step, "卡指纹": card_fp, "否决轮次": veto, "更新前卡指纹": old_fp}, step=step)]
    events.append(_ev("停点卡", {"停点编号": item.get("停点编号", "S-" + step), "停点项编号": item.get("项编号"),
                                "议单指纹": str(args.get("议单指纹", "议题-" + step)), "停点原因": "重发卡",
                                "更新前卡指纹": old_fp}, step=step))
    src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
    events.append(_gate_event(item.get("项编号"), "停点等待", src, _confirmer_id(state),
                              ["过步", "关闭", "发布"], _deadline(ctx["now"]),
                              步号=step, 停点编号=item.get("停点编号"), 停点卡指纹=card_fp, 卡指纹=card_fp,
                              更新前卡指纹=old_fp))
    return _ok(events)


def _h_占用(ctx):
    state = ctx["state"]
    ts = state.get("任务态")
    occ = state.get("占用态")
    if ts == "办理中":
        pass
    elif ts in ("已暂停", "已阻塞"):
        if occ not in ("未占用", "已释放"):
            return _reject("状态组合非法", "占用态非未占用或已释放")
    else:
        return _reject("状态组合非法", "任务态不许占用")
    if occ not in ("未占用", "已释放"):
        return _reject("状态组合非法", "占用态非未占用或已释放")
    now = ctx["now"]
    lease = load_params()["租约时长"]
    t = _parse_time(now) or datetime.now(TZ8)
    payload = {"会话编号": ctx["会话"], "进程": ctx["进程"] or str(os.getpid()),
               "机器标识": ctx["机器"] or "本机",
               "租约到期时刻": (t + timedelta(seconds=int(lease))).strftime("%Y-%m-%dT%H:%M:%S+08:00")}
    return _ok([_ev("占用", payload)])


def _reconcile_intents(ctx) -> list[dict]:
    """锁内按意图事件对账旧写者未结意图：未结的意图追加失败事件清零。"""
    events = ctx["state"].get("意图记录", [])
    resolved = set()
    for ev in ctx["events"]:
        if ev.get("type") in ("提交", "发布", "覆盖登记", "文件还原", "失败"):
            resolved.add(ev.get("command_id"))
    out = []
    for rec in events:
        cid = rec.get("命令编号")
        if cid and cid not in resolved:
            out.append(_ev("失败", {"命令编号": cid, "命令": rec.get("命令") or "",
                                   "已执行副作用范围": "", "失败原因": "接管或交接对账清理"}))
    return out


def _h_接管(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") not in ("办理中", "已暂停", "已阻塞"):
        return _reject("状态组合非法")
    old_sess = str((state.get("占用") or {}).get("会话", ""))
    new_sess = ctx["会话"]
    if not new_sess or new_sess == old_sess:
        return _reject("新旧会话相同")
    tid = str(args.get("待裁定编号", "") or "")
    expired = False
    end = _parse_time(str((state.get("占用") or {}).get("租约到期时刻", "")))
    now_t = _parse_time(ctx["now"]) or datetime.now(TZ8)
    skew = load_params()["时钟偏差容忍"]
    if end is not None and now_t > end + timedelta(seconds=int(skew)):
        expired = True
    ruled = bool(tid and _find_item(state, tid) and _find_item(state, tid).get("状态") == "已关闭"
                 and _conclusion_of(state, tid) == "准")
    if not expired and not ruled:
        gates = [{"门禁类型": "待裁定", "类别": "拦一条命令", "被拦命令": "接管",
                  "原因码": "占用待裁定", "拦截命令集": ["接管"]}]
        return _reject("占用待裁定", "旧占用未到期且无确认人裁定", gates)
    now = ctx["now"]
    lease = load_params()["租约时长"]
    t = _parse_time(now) or datetime.now(TZ8)
    events = _reconcile_intents(ctx)
    events.append(_ev("接管", {"会话编号": new_sess, "进程": ctx["进程"] or str(os.getpid()),
                              "机器标识": ctx["机器"] or "本机",
                              "租约到期时刻": (t + timedelta(seconds=int(lease))).strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                              "前会话": old_sess, "旧占用最后事件序号": ctx["M"],
                              "依据": "租约到期" if expired else "确认人裁定"}))
    return _ok(events)


def _h_交接(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    old_sess = str((state.get("占用") or {}).get("会话", ""))
    new_sess = str(args.get("新会话", "") or "")
    if not new_sess or new_sess == old_sess:
        return _reject("新旧会话相同")
    now = ctx["now"]
    lease = load_params()["租约时长"]
    t = _parse_time(now) or datetime.now(TZ8)
    events = _reconcile_intents(ctx)
    events.append(_ev("交接", {"会话编号": new_sess, "进程": str(args.get("进程", ctx["进程"] or str(os.getpid()))),
                              "机器标识": str(args.get("机器标识", ctx["机器"] or "本机")),
                              "租约到期时刻": (t + timedelta(seconds=int(lease))).strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                              "前会话": old_sess, "旧占用最后事件序号": ctx["M"],
                              "依据": str(args.get("依据", "确认人交接"))}))
    return _ok(events)


def _h_暂停(ctx):
    state = ctx["state"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    code = _blocked_code(ctx, "暂停", load_matrix()["命令"]["暂停"])
    if code:
        return _reject(code)
    wi = _wi(state)
    goal = {"步骤相位": wi.get("步骤相位"), "门禁项集合": wi.get("门禁项"),
            "轮次表": wi.get("轮次"), "版本状态表": wi.get("版本")}
    return _ok([_ev("暂停", {"恢复目标": goal})])


def _h_恢复(ctx):
    state = ctx["state"]
    if state.get("任务态") != "已暂停":
        return _reject("状态组合非法")
    src = state.get("暂停来源") or {}
    goal = state.get("暂停恢复目标") or {}
    wi = _wi(state)
    if goal.get("步骤相位") and wi.get("步骤相位") != goal.get("步骤相位"):
        return _reject("状态组合非法", "步骤相位与恢复目标不一致")
    cur_gates = wi.get("门禁项") or {}
    tgt_gates = goal.get("门禁项集合") if isinstance(goal.get("门禁项集合"), dict) else cur_gates
    merged = {}
    for gid, gg in (tgt_gates or {}).items():
        c = cur_gates.get(gid)
        if c and c.get("状态") in ("已关闭", "已撤销"):
            merged[gid] = c
        else:
            merged[gid] = gg
    for gid, c in cur_gates.items():
        if gid not in merged:
            merged[gid] = c
    target = {"步骤相位": goal.get("步骤相位", wi.get("步骤相位")),
              "门禁项集合": merged,
              "轮次表": goal.get("轮次表", wi.get("轮次")),
              "版本状态表": goal.get("版本状态表", wi.get("版本"))}
    return _ok([_ev("恢复", {"目标状态": target, "暂停来源事件编号": src.get("事件编号", "")})])


def _h_取消(ctx):
    state = ctx["state"]
    if state.get("任务态") not in ("办理中", "已暂停", "已阻塞"):
        return _reject("状态组合非法")
    return _ok([_ev("取消", {"缘由": str(ctx["args"].get("缘由", "")), "撤销的门禁项编号": []})])


def _h_释放占用(ctx):
    state = ctx["state"]
    if state.get("占用态") not in ("占用中", "已接管"):
        return _reject("状态组合非法", "占用态不是占用中或已接管")
    return _ok([_ev("释放占用", {"会话编号": ctx["会话"]})])


def _h_释放任务(ctx):
    state = ctx["state"]
    if state.get("任务态") not in ("办理中", "已暂停", "已阻塞"):
        return _reject("状态组合非法")
    if _提交未完成数(ctx["events"]) > 0:
        return _reject("提交未完成")
    return _ok([_ev("释放任务", {"缘由": str(ctx["args"].get("缘由", "")), "关闭方式": "释放任务关闭",
                                "撤销的门禁项编号": []})])


def _提交未完成数(events: list[dict]) -> int:
    resolved = set()
    intents = set()
    for ev in events:
        if ev.get("type") in ("提交", "失败"):
            resolved.add(ev.get("command_id"))
        if ev.get("type") == "命令意图" and (ev.get("payload") or {}).get("命令") == "提交":
            intents.add(ev.get("command_id"))
    return len([c for c in intents if c not in resolved])


def _h_关闭(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    wi = _wi(state)
    if wi.get("步骤相位") != "已通过" or any((wi.get("历史相位") or {}).get(s) != "已通过" for s in (wi.get("步骤清单") or [])):
        return _reject("状态组合非法", "全部步骤未通过")
    if _open_items(state, "过程末审核"):
        return _reject("门禁项未闭合", "过程末审核未闭合")
    if _open_items(state):
        return _reject("门禁项未闭合", "有未闭合门禁项")
    if not _signed_confirm(state, "acceptance"):
        gates = [{"门禁类型": "确认", "确认种类": "acceptance", "被拦命令": "关闭",
                  "所审版本指纹": str(args.get("所审版本指纹", "")), "拦截命令集": ["关闭"]}]
        return _reject("待确认", "交付确认未签", gates)
    return _ok([_ev("关闭", {"缘由": str(args.get("缘由", "收口关闭")), "关闭方式": "收口关闭", "撤销的门禁项编号": []})])


def _h_重开任务(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "已关闭":
        return _reject("状态组合非法")
    cid = str(args.get("确认人编号", "") or ctx.get("确认人编号", ""))
    if not cid:
        return _reject("无确认人")
    wi = _wi(state)
    new_cycle = int(wi.get("轮次周期", 0) or 0) + 1
    return _ok([_ev("重开任务", {"目标步骤相位": "未开工", "确认人编号": cid,
                                "新轮次周期编号": str(new_cycle), "缘由": str(args.get("缘由", ""))})])


def _h_重开一步(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    wi = _wi(state)
    if not str(args.get("工作项编号", "") or "").strip():
        return _reject("状态组合非法", "工作项编号必填")
    tgt = str(args.get("目标步", "") or "")
    if not tgt or (wi.get("历史相位") or {}).get(tgt) != "已通过":
        return _reject("状态组合非法", "目标步不是已通过步")
    blocked = [x for x in _open_items(state)
               if x.get("门禁类型") in ("停点等待", "确认", "待裁定", "阻断")
               and (str(x.get("步号", "")) in (tgt, str(wi.get("当前步", ""))) or not x.get("步号"))]
    if blocked:
        return _reject("门禁项未闭合", "当前步或重置步有未闭合门禁项")
    card_fp = str(args.get("卡指纹", "") or ("card-" + tgt + "-" + ctx["now"]))
    new_cycle = int(wi.get("轮次周期", 0) or 0) + 1
    steps = wi.get("步骤清单") or []
    after = {}
    if tgt in steps:
        idx = steps.index(tgt)
        for s in steps[idx:]:
            if s != tgt:
                after[s] = "未开工"
    events = [_ev("重开一步", {"目标步": tgt, "其后各步相位": after, "新轮次周期编号": str(new_cycle),
                              "新卡指纹": card_fp}), _ev("发卡", {"步号": tgt, "卡指纹": card_fp}, step=tgt)]
    if tgt in (wi.get("停点清单") or []):
        sp_id = _next_item_id(state, "SP")
        stop_no = str(args.get("停点编号", "") or ("S-" + tgt))
        events.append(_ev("停点卡", {"停点编号": stop_no, "停点项编号": sp_id,
                                    "议单指纹": str(args.get("议单指纹", "议题-" + tgt)), "停点原因": "重开一步"},
                          step=tgt))
        src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
        events.append(_gate_event(sp_id, "停点等待", src, _confirmer_id(state), ["过步", "关闭", "发布"],
                                  _deadline(ctx["now"]), 步号=tgt, 停点编号=stop_no, 停点卡指纹=card_fp,
                                  卡指纹=card_fp))
    return _ok(events)


def _closed_classes(state: dict, step: str) -> set:
    wi = _wi(state)
    out = set()
    for k in (wi.get("审查闭合") or {}):
        if str(k).startswith(step + "|"):
            out.add(k.split("|", 1)[1])
    for k in (wi.get("裁定闭合") or {}):
        if str(k).startswith(step + "|"):
            out.add(k.split("|", 1)[1])
    return out


def _h_过步(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    wi = _wi(state)
    phase = wi.get("步骤相位")
    if phase not in ("待审查", "待复核"):
        return _reject("状态组合非法", "过步须待审查或待复核")
    step = str(wi.get("当前步", ""))
    code = _blocked_code(ctx, "过步", load_matrix()["命令"]["过步"])
    if code:
        return _reject(code)
    if any(v.get("状态") == "已过期" and str(v.get("步号", "")) == step for v in wi.get("版本", []) or []):
        return _reject("依赖过期")
    rule = ctx.get("rule") or {}
    req = 规则表模块.所需类别(rule, step) or list(wi.get("所需审查类别") or [])
    closed = _closed_classes(state, step)
    missing = [c for c in req if c not in closed]
    if missing:
        gates = [{"门禁类型": "待裁定", "类别": "例外放行一道门", "被拦命令": "过步",
                  "原因码": "审查未闭合", "拦截命令集": ["过步"], "步号": step, "阶段": step,
                  "审查类别": missing[0], "所审版本指纹": ""}]
        return _reject("审查未闭合", "所需类别未闭合：%s" % "、".join(missing), gates)
    steps = wi.get("步骤清单") or ["1", "2", "3", "4", "5", "6", "7"]
    nxt = ""
    if step in steps:
        i = steps.index(step)
        if i + 1 < len(steps):
            nxt = steps[i + 1]
    last = (nxt == "")
    cred = "%s|%s" % (step, next(iter(closed), "")) if closed else ""
    events = [_ev("过步", {"步号": step, "下一步": nxt, "末步标识": "是" if last else "否",
                          "审查闭合凭据": cred}, step=step)]
    if last and rule.get("最终审核要求", True) and not _open_items(state, "过程末审核"):
        fr_id = _next_item_id(state, "FR")
        src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
        events.append(_gate_event(fr_id, "过程末审核", src, _confirmer_id(state), ["关闭", "发布"],
                                  _deadline(ctx["now"]), 步号=step))
    return _ok(events)


def _h_迁移规则(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    new_v = str(args.get("新规则表版本", "") or "")
    src_hash = str(args.get("来源哈希", "") or "")
    if not new_v or not src_hash:
        return _reject("规则表版本不可固定", "须给新规则表版本与来源哈希")
    try:
        rule = 规则表模块.derive(str(args.get("质量等级", "良好") or "良好"))
    except 停下报错:
        rule = {}
    real_ver = str((rule or {}).get("规则表版本", ""))
    real_hash = sha256_hex(canonical_bytes((rule or {}).get("来源哈希") or {})) if rule else ""
    if not real_ver or new_v != real_ver or src_hash != real_hash:
        return _reject("规则表版本不可固定", "新规则表版本未在 GJ-04 登记或来源哈希不符")
    gates = [x.get("项编号") for x in _open_items(state)]
    payload = {"旧规则表版本": str(state.get("规则表版本", "")), "新规则表版本": new_v,
               "引擎版本": ENGINE_VERSION, "非闭合门禁重签清单": gates,
               "确认人编号": str(args.get("确认人编号", "")), "nonce 摘要": ctx.get("nonce_digest", ""),
               "来源哈希": src_hash}
    if rule.get("规则表快照") is not None:
        payload["规则表快照"] = rule
    else:
        payload["规则表快照"] = rule if isinstance(rule, dict) and rule else None
    payload = {k: v for k, v in payload.items() if v is not None}
    return _ok([_ev("规则迁移", payload)])


def _h_登记子代理事件(ctx):
    args = ctx["args"]
    etype = str(args.get("事件类", "") or "")
    if etype not in ("子代理派发", "子代理收工"):
        return _reject("状态组合非法", "事件类须子代理派发或子代理收工")
    for k in ("子代理编号", "子代理会话编号", "父会话编号", "路次", "轮次"):
        if not str(args.get(k, "") or "").strip() and args.get(k) != 0:
            return _reject("状态组合非法", "缺 %s" % k)
    payload = {"子代理编号": str(args["子代理编号"]), "子代理会话编号": str(args["子代理会话编号"]),
               "父会话编号": str(args["父会话编号"]), "路次": str(args["路次"]), "轮次": int(args["轮次"])}
    return _ok([_ev(etype, payload)])


def _h_登记拦截(ctx):
    if ctx["角色"] != "钩子":
        return _reject("状态组合非法", "登记拦截须钩子调用")
    args = ctx["args"]
    for k in ("拦截实例编号", "原因码", "会话", "事件序号", "参数指纹"):
        if not str(args.get(k, "") or "").strip() and args.get(k) != 0:
            return _reject("状态组合非法", "缺 %s" % k)
    code = str(args["原因码"])
    if code not in load_codes()["原因码"]:
        return _reject("状态组合非法", "原因码不在封闭清单")
    return _ok([_ev("拦截登记", {"拦截实例编号": str(args["拦截实例编号"]), "原因码": code,
                                "会话": str(args["会话"]), "事件序号": int(args["事件序号"]),
                                "参数指纹": str(args["参数指纹"])})])


def _h_登记熔断(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if ctx["角色"] != "钩子":
        return _reject("状态组合非法", "登记熔断须钩子调用")
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法", "登记熔断须任务态办理中")
    code = str(args.get("原因码", "") or "")
    if not code:
        return _reject("状态组合非法")
    if code not in load_codes()["原因码"]:
        return _reject("状态组合非法", "原因码不在封闭清单")
    pr_reason = {}
    for ev in ctx["events"]:
        if ev.get("type") == "门禁开立":
            p = ev.get("payload") or {}
            if p.get("门禁类型") == "待裁定":
                pr_reason[str(p.get("项编号", ""))] = str(p.get("原因码", ""))
    last_ruling_seq = 0
    for ev in ctx["events"]:
        if ev.get("type") == "裁定":
            p = ev.get("payload") or {}
            pid = str(p.get("待裁定编号", ""))
            if p.get("类别") == "熔断后允许停" or pr_reason.get(pid, "") == code:
                last_ruling_seq = max(last_ruling_seq, int(ev.get("seq", 0) or 0))
    count = 0
    for ev in ctx["events"]:
        if ev.get("type") == "拦截登记" and int(ev.get("seq", 0) or 0) > last_ruling_seq:
            if (ev.get("payload") or {}).get("原因码") == code:
                count += 1
    threshold = int(args.get("阈值") or load_params().get("熔断阈值", 3) or 3)
    if count < threshold:
        return _reject("阈值未达", "连续拦截 %d 次未达阈值 %d" % (count, threshold))
    round_no = int(args.get("熔断轮次", 1) or 1)
    dedupe = "%s|%s|%s" % (code, ctx["会话"], round_no)
    for ev in ctx["events"]:
        if ev.get("type") == "熔断" and (ev.get("payload") or {}).get("去重键") == dedupe:
            return _reject("状态组合非法", "去重键已登记")
    pr_id = _next_item_id(state, "PR")
    bl_id = _next_item_id(state, "BL")
    src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
    dl = _deadline(ctx["now"], days=load_params().get("确认决期限天", 7))
    events = [
        _ev("熔断", {"原因码": code, "连续拦截次数": count, "去重键": dedupe,
                    "熔断轮次": round_no, "会话": ctx["会话"], "阻断命令集": ["全部改写命令"]}),
        _gate_event(pr_id, "待裁定", src, _confirmer_id(state), ["全部改写命令"], dl,
                    类别="熔断后允许停", 被拦命令="", 原因码=code, 所审指纹="",
                    恢复方式="裁定准停后关闭待裁定项与阻断项并按恢复命令写目标状态；驳回或关闭回办理中"),
        _gate_event(bl_id, "阻断", src, _confirmer_id(state), ["全部改写命令"], dl,
                    来源="熔断", 关联待裁定编号=pr_id, 原因码=code),
    ]
    return _ok(events, 待裁定编号=pr_id)


def _registered_evidence_fp(events: list[dict], path: str) -> str:
    p = str(path or "").replace("\\", "/")
    for ev in events:
        pl = ev.get("payload") or {}
        et = ev.get("type")
        if et == "审查回执":
            pr = pl.get("回执路径与sha256") or pl.get("证据与回执路径")
            if isinstance(pr, (list, tuple)) and len(pr) >= 2 and str(pr[0]).replace("\\", "/") == p:
                return str(pr[1])
        elif et == "版本快照" and str(pl.get("快照路径", "")).replace("\\", "/") == p:
            return str(pl.get("sha256", ""))
        elif et == "修复" and str(pl.get("留存位置", "")).replace("\\", "/") == p:
            return str(pl.get("被截断尾行摘要", ""))
        elif et == "读据事件" and str(pl.get("证据路径", "")).replace("\\", "/") == p:
            return str(pl.get("证据sha256", ""))
        elif et == "五查登记" and str(pl.get("证据路径", "")).replace("\\", "/") == p:
            return str(pl.get("证据sha256", ""))
        elif et == "基线导入":
            for item in pl.get("来源明细") or []:
                if not isinstance(item, dict):
                    continue
                sha = str(item.get("导入时快照 sha256") or item.get("导入时快照sha256") or "")
                if str(item.get("导入时快照路径", "")).replace("\\", "/") == p:
                    return sha
                rel = str(item.get("来源文件路径", "") or "")
                if rel.endswith(".jsonl") and "/" not in rel and \
                        p == "受保护区/代理证据区/导入旧台账复制/%s" % rel:
                    return sha
        elif et == "发布":
            fp_obj = pl.get("文件路径与指纹") or {}
            fp = str(fp_obj.get("指纹", "") if isinstance(fp_obj, dict) else "")
            ver = str(pl.get("版本号", "") or "")
            if p.startswith("受保护区/受保护写入区/发布回执/"):
                if p.endswith("发布回执-%s.json" % ver):
                    return fp
            if p.startswith("受保护区/受保护写入区/发布快照/"):
                if p.rsplit("/", 1)[-1].startswith("发布快照-%s" % ver):
                    return fp
    return ""


def _h_登记漂移(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") != "办理中":
        return _reject("状态组合非法")
    path = str(args.get("文件路径", "") or "")
    cur_fp = str(args.get("现行指纹", "") or "")
    reg_fp = str(args.get("登记指纹", "") or "")
    if not path:
        return _reject("状态组合非法", "缺文件路径")
    area = str(args.get("区域", "") or "")
    if not area:
        if path.startswith("受保护区/受保护写入区/"):
            area = "受保护写入区"
        elif path.startswith("受保护区/代理证据区/"):
            area = "代理证据区"
        else:
            area = "受管文件"
    if area not in ("受管文件", "代理证据区", "受保护写入区"):
        return _reject("状态组合非法", "区域取受管文件、代理证据区或受保护写入区")
    if not cur_fp:
        pp = _resolve_path(ctx["root"], path)
        if pp.is_file():
            cur_fp = file_fp_v1(pp)
    if not cur_fp:
        return _reject("状态组合非法", "缺现行指纹")
    source = str(args.get("判定来源", "") or "主笔核对")
    if not source:
        source = "主笔核对"
    if source not in ("写入后查", "对账发现", "主笔核对"):
        return _reject("状态组合非法", "判定来源取写入后查、对账发现或主笔核对")
    registered = reg_fp
    if area == "受管文件":
        v = _latest_version(state, 路径=path)
        registered = str((v or {}).get("内容指纹", "") or reg_fp)
        if v is not None and str(v.get("内容指纹")) == cur_fp:
            return _reject("状态组合非法", "现行指纹与登记一致，无漂移")
    else:
        registered = _registered_evidence_fp(ctx["events"], path) or reg_fp
        if not registered:
            return _reject("状态组合非法", "证据区文件没有事件登记摘要")
        if registered == cur_fp:
            return _reject("状态组合非法", "现行指纹与登记一致，无漂移")
    pr_id = _next_item_id(state, "PR")
    bl_id = _next_item_id(state, "BL")
    src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
    events = [
        _ev("漂移", {"文件路径": path, "登记指纹": registered, "现行指纹": cur_fp,
                    "判定来源": source, "待裁定项编号": pr_id, "区域": area}),
        _gate_event(pr_id, "待裁定", src, _confirmer_id(state), ["覆盖"], _deadline(ctx["now"]),
                    类别="拦一条命令", 被拦命令="覆盖", 原因码="内容漂移", 所审指纹=cur_fp,
                    恢复方式="结论为准后带待裁定编号覆盖重登；驳回后还原文件", 区域=area, 路径=path),
        _gate_event(bl_id, "阻断", src, _confirmer_id(state), ["覆盖", "还原", "提交", "发布", "过步", "关闭"],
                    _deadline(ctx["now"]), 来源="漂移", 关联待裁定编号=pr_id, 路径=path,
                    原因码="内容漂移", 区域=area),
    ]
    return _ok(events, 待裁定编号=pr_id)


def _h_写入登记(ctx):
    args = ctx["args"]
    for k in ("文件路径", "写后指纹", "写入前登记指纹", "会话", "工具"):
        if k not in args:
            return _reject("状态组合非法", "缺 %s" % k)
    payload = {"文件路径": str(args["文件路径"]), "写后指纹": str(args["写后指纹"]),
               "写入前登记指纹": str(args["写入前登记指纹"]), "会话": str(args["会话"]),
               "工具": str(args["工具"]), "漂移检查结果": str(args.get("漂移检查结果", "一致"))}
    diff = str(payload["漂移检查结果"]) not in ("", "一致", "无差异")
    events = [_ev("写入登记", payload)]
    if diff:
        state = ctx["state"]
        pr_id = _next_item_id(state, "PR")
        bl_id = _next_item_id(state, "BL")
        src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
        events.append(_ev("漂移", {"文件路径": payload["文件路径"],
                                  "登记指纹": payload["写入前登记指纹"], "现行指纹": payload["写后指纹"],
                                  "判定来源": "写入后查", "待裁定项编号": pr_id}))
        events.append(_gate_event(pr_id, "待裁定", src, _confirmer_id(state), ["覆盖"], _deadline(ctx["now"]),
                                  类别="拦一条命令", 被拦命令="覆盖", 原因码="内容漂移",
                                  所审指纹=payload["写后指纹"], 恢复方式="准后带待裁定编号重登；驳回后还原",
                                  路径=payload["文件路径"]))
        events.append(_gate_event(bl_id, "阻断", src, _confirmer_id(state),
                                  ["覆盖", "还原", "提交", "发布", "过步", "关闭"], _deadline(ctx["now"]),
                                  来源="漂移", 关联待裁定编号=pr_id, 路径=payload["文件路径"], 原因码="内容漂移"))
        return _ok(events, 待裁定编号=pr_id)
    return _ok(events)


def _h_登记读据(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    if wi.get("步骤相位") != "待读依据":
        return _reject("状态组合非法", "登记读据须待读依据")
    code = _blocked_code(ctx, "登记读据", load_matrix()["命令"]["登记读据"])
    if code:
        return _reject(code)
    fpath = str(args.get("文件路径", "") or "")
    if not fpath:
        return _reject("状态组合非法", "缺文件路径")
    pp = _resolve_path(ctx["root"], fpath)
    if not pp.is_file():
        return _reject("状态组合非法", "依据文件不在册：%s" % fpath)
    read_id = str(args.get("read_id", "") or ("R-" + _sha8(fpath + ctx["now"])))
    step = str(wi.get("当前步", "1"))
    payload = {"read_id": read_id, "文件路径": fpath, "行段": str(args.get("行段", "全文")),
               "引句指纹": str(args.get("引句指纹", "")), "指纹规则版本": 1, "步号": step}
    orig = str(args.get("原件路径", "") or args.get("读据快照", "") or "")
    if orig:
        op = _resolve_path(ctx["root"], orig)
        if op.is_file():
            try:
                ref = 证据摘要模块.write_evidence(ctx["root"], "读据快照", op.name, source=op)
                payload.update({"证据路径": ref["路径"], "证据sha256": ref["sha256"]})
            except Exception:
                pass
    events = [_ev("读据事件", payload, step=step)]
    need = list(wi.get("必读清单") or [])
    if need:
        have = {str(x.get("文件路径")) for x in wi.get("读据", [])} | {str(x.get("read_id")) for x in wi.get("读据", [])}
        have |= {fpath, read_id}
        missing = [x for x in need if str(x) not in have]
    else:
        missing = []
    if not missing:
        events.append(_ev("读迹齐", {"步号": step, "必读清单版本": str(wi.get("必读清单版本", "v1"))}, step=step))
    return _ok(events)


def _h_登记产出(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    if wi.get("步骤相位") != "可产出":
        return _reject("状态组合非法", "登记产出须可产出")
    code = _blocked_code(ctx, "登记产出", load_matrix()["命令"]["登记产出"])
    if code:
        return _reject(code)
    if args.get("待裁定编号"):
        return _reject("状态组合非法", "漂移重登只许覆盖命令")
    path = str(args.get("路径", "") or "")
    fp = str(args.get("内容指纹", "") or "")
    if not fp and path:
        fp = _actual_fp(ctx["root"], path, args)
    if not fp:
        return _reject("状态组合非法", "缺内容指纹")
    step = str(wi.get("当前步", "1"))
    out_id = str(args.get("产出编号", "") or ("AF-" + step))
    ver = int(args.get("版本号", 1) or 1)
    payload = {"步号": step, "产出编号": out_id, "路径": path, "内容指纹": fp,
               "指纹规则版本": int(args.get("指纹规则版本", 1) or 1), "版本号": ver}
    return _ok([_ev("登记产出", payload, step=step)])


def _snapshot_copy(root: Path, doc_id: str, ver, src_path: str) -> dict | None:
    pp = _resolve_path(root, src_path) if src_path else None
    if pp is None or not pp.is_file():
        return None
    name = "%s-v%s.md" % (doc_id.replace("/", "_"), ver)
    try:
        ref = 证据摘要模块.write_evidence(root, "版本快照", name, source=pp)
        return {"快照路径": ref["路径"], "sha256": ref["sha256"]}
    except Exception:
        rel = "%s/%s-v%s.md" % (SNAP_DIR_REL, doc_id.replace("/", "_"), ver)
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pp, dest)
        return {"快照路径": rel, "sha256": sha256_hex(dest.read_bytes())}


def _h_覆盖(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    out_id = str(args.get("产出编号", "") or "")
    if not out_id:
        return _reject("状态组合非法", "缺产出编号")
    old = _latest_version(state, 产出编号=out_id)
    if old is None:
        return _reject("状态组合非法", "目标产出未登记")
    new_fp = str(args.get("新内容指纹", "") or "")
    if not new_fp:
        new_fp = _actual_fp(ctx["root"], str(args.get("路径", "") or str(old.get("路径", ""))), args)
    if not new_fp:
        return _reject("状态组合非法", "缺新内容指纹")
    if str(new_fp) == str(old.get("内容指纹")):
        return _reject("覆盖内容未变")
    tid = str(args.get("待裁定编号", "") or "")
    if tid:
        pr = _find_item(state, tid)
        if not (pr and pr.get("状态") == "已关闭" and _conclusion_of(state, tid) == "准"):
            return _reject("状态组合非法", "重登须待裁定项已闭合且结论为准")
        if str(pr.get("所审指纹", "")) != str(new_fp):
            return _reject("重登指纹不符")
    else:
        code = _blocked_code(ctx, "覆盖", load_matrix()["命令"]["覆盖"])
        if code:
            return _reject(code)
    new_ver = int(old.get("版本号", 1) or 1) + 1
    payload = {"产出编号": out_id, "旧版本号": old.get("版本号"), "新版本号": new_ver,
               "新内容指纹": new_fp, "指纹规则版本": int(args.get("指纹规则版本", 1) or 1),
               "替代关系": {"被替代": old.get("版本号"), "替代": new_ver},
               "步号": str(wi.get("当前步", "")), "路径": str(args.get("路径", "") or old.get("路径", ""))}
    if tid:
        payload["待裁定编号"] = tid
    snap = _snapshot_copy(ctx["root"], out_id, new_ver, payload["路径"])

    def side(c):
        return None

    events = [_ev("覆盖登记", payload, step=payload["步号"])]
    if snap:
        events.append(_ev("版本快照", {"文档编号": out_id, "版本号": new_ver, "快照路径": snap["快照路径"],
                                      "sha256": snap["sha256"], "基序号": ctx["M"], "基哈希": ctx["head_hash"]}))
    intent = {"命令编号": ctx["command_id"], "命令": "覆盖", "参数哈希": ctx["ph"], "幂等键": ctx["idem_key"],
              "目标路径清单": [payload["路径"]], "预期产物指纹": [new_fp],
              "临时文件路径": "", "改动前登记指纹": str(old.get("内容指纹", "")), "可清理项": [],
              "命令参数": _params_of_command(args)}
    return {"ok": True, "intent": intent, "side": side, "events": events}


def _h_还原(ctx):
    state = ctx["state"]
    args = ctx["args"]
    tid = str(args.get("待裁定编号", "") or "")
    pr = _find_item(state, tid) if tid else None
    if not (pr and pr.get("状态") == "已关闭" and _conclusion_of(state, tid) == "驳回"):
        return _reject("还原条件不成立", "待裁定项须已闭合且结论为驳回")
    path = str(args.get("路径", "") or "")
    reg_fp = str(args.get("登记指纹", "") or "")
    src_rel = str(args.get("还原来源", "") or "")
    src = ctx["root"] / src_rel if src_rel else None
    if src is None or not src.is_file():
        return _reject("还原条件不成立", "代理证据区无登记版本可还原")
    fp = file_fp_v1(src)
    if reg_fp and fp != reg_fp:
        return _reject("还原条件不成立", "还原后指纹不等于登记指纹")
    target = _resolve_path(ctx["root"], path)

    def side(c):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        return None

    intent = {"命令编号": ctx["command_id"], "命令": "还原", "参数哈希": ctx["ph"], "幂等键": ctx["idem_key"],
              "目标路径清单": [path], "预期产物指纹": [fp], "临时文件路径": "",
              "改动前登记指纹": str(args.get("改动前指纹", "")), "可清理项": [],
              "命令参数": _params_of_command(args)}
    events = [_ev("文件还原", {"路径": path, "登记指纹": reg_fp or fp, "还原来源": src_rel, "待裁定编号": tid})]
    return {"ok": True, "intent": intent, "side": side, "events": events}


def _dep_registry_from_state(state: dict) -> list:
    """从投影取依赖登记记录生引用登记清单；依赖重算事件不充底账。"""
    out = []
    for rec in _wi(state).get("依赖", []) or []:
        if rec.get("事件类") == "依赖重算":
            continue
        out.append({"产出编号": rec.get("产出编号"),
                    "引用条目编号与指纹": rec.get("引用条目编号与指纹")})
    return out


def _h_依赖登记(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if _blocked_code(ctx, "依赖登记", load_matrix()["命令"]["依赖登记"]):
        return _reject("门禁项未闭合")
    out_id = str(args.get("产出编号", "") or "")
    if _latest_version(state, 产出编号=out_id) is None:
        return _reject("状态组合非法", "产出未登记")
    ok, res = 依赖重做模块.依赖登记校验(out_id, args.get("引用条目编号与指纹"))
    if not ok:
        return _reject(res.get("原因码", "引用条目不可解析"), res.get("说明", ""))
    return _ok([_ev("依赖登记", {"产出编号": res["产出编号"],
                                "引用条目编号与指纹": res["引用条目编号与指纹"],
                                "指纹规则版本": res["指纹规则版本"]})])


def _h_依赖重算(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if _blocked_code(ctx, "依赖重算", load_matrix()["命令"]["依赖重算"]):
        return _reject("门禁项未闭合")
    out_id = str(args.get("产出编号", "全部") or "全部")
    regs = _dep_registry_from_state(state)
    cl = args.get("变更清单")
    if isinstance(cl, str):
        try:
            cl = json.loads(cl)
        except Exception:
            return _reject("状态组合非法", "变更清单不是合法 JSON")
    rf = args.get("重做后指纹")
    if isinstance(rf, str):
        try:
            rf = json.loads(rf)
        except Exception:
            rf = None
    ok, res = 依赖重做模块.依赖重算校验(
        out_id if out_id != "全部" else "", args.get("失效集"),
        变更清单数据=cl if isinstance(cl, dict) else None,
        登记记录=regs, 重做后指纹=rf if isinstance(rf, dict) else None)
    if not ok:
        return _reject(res.get("原因码", "依赖失效集为空"), res.get("说明", ""))
    refs: list = []
    for r in regs:
        if out_id == "全部" or str(r.get("产出编号")) == out_id:
            for x in (r.get("引用条目编号与指纹") or []):
                refs.append({"条目编号": x.get("条目编号"), "指纹": x.get("指纹"),
                             "fp_ver": int(x.get("fp_ver", x.get("指纹规则版本", 1)) or 1)})
            if out_id != "全部":
                break
    payload = {"产出编号": out_id, "引用条目编号与指纹": refs, "指纹规则版本": 1,
               "变更清单编号": str(res.get("变更清单编号") or args.get("变更清单编号", "CH-01")),
               "失效集": res.get("失效集", [])}
    return _ok([_ev("依赖重算", payload)])


def _h_五查登记(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    if wi.get("步骤相位") not in ("可产出", "待修改"):
        return _reject("状态组合非法")
    code = _blocked_code(ctx, "五查登记", load_matrix()["命令"]["五查登记"])
    if code:
        return _reject(code)
    fp = str(args.get("产出指纹", "") or "")
    latest = _latest_version(state)
    if latest is not None and fp and str(latest.get("内容指纹")) != fp:
        return _reject("版本指纹不符")
    payload = {"产出指纹": fp, "指纹规则版本": int(args.get("指纹规则版本", 1) or 1),
               "检查项读数": args.get("检查项读数", ""), "结论": str(args.get("结论", "通过"))}
    orig = str(args.get("证据原件", "") or args.get("检查证据路径", "") or "")
    if orig:
        op = _resolve_path(ctx["root"], orig)
        if op.is_file():
            try:
                ref = 证据摘要模块.write_evidence(ctx["root"], "检查证据", op.name, source=op)
                payload.update({"证据路径": ref["路径"], "证据sha256": ref["sha256"]})
            except Exception:
                pass
    return _ok([_ev("五查登记", payload)])


def _submit_guard(ctx, command: str):
    state = ctx["state"]
    args = ctx["args"]
    code = _blocked_code(ctx, command, load_matrix()["命令"][command])
    if code:
        return _reject(code)
    if any(v.get("状态") == "已过期" for v in _wi(state).get("版本", [])):
        return _reject("依赖过期")
    tid = str(args.get("待裁定编号", "") or "")
    if tid:
        pr = _find_item(state, tid)
        if pr is not None and pr.get("门禁类型") == "待裁定":
            if pr.get("状态") != "已关闭" or _conclusion_of(state, tid) != "准":
                return _reject("待裁定未闭")
            seen = str(pr.get("所审指纹", "") or "")
            cur_actual = _actual_fp(ctx["root"], str(args.get("文件路径", "") or ""), args)
            if seen and cur_actual and str(cur_actual) != seen:
                return _reject("版本指纹不符", "内容指纹已变，旧参数作废，按新参数重签确认卡")
    path = str(args.get("文件路径", "") or "")
    latest = _latest_version(state, 产出编号=str(args.get("产出编号", "")), 路径=path)
    if latest is None and not args.get("内容指纹"):
        return _reject("状态组合非法", "产出未登记")
    registered = str((latest or {}).get("内容指纹", "") or args.get("登记指纹", ""))
    actual = _actual_fp(ctx["root"], path, args)
    if actual and registered and str(actual) != registered:
        pr_id = _next_item_id(ctx["state"], "PR")
        bl_id = _next_item_id(ctx["state"], "BL")
        gates = [
            {"门禁类型": "阻断", "来源": "漂移", "关联待裁定编号": pr_id, "路径": path,
             "原因码": "内容漂移", "拦截命令集": ["覆盖", "还原", "提交", "发布", "过步", "关闭"]},
            {"门禁类型": "待裁定", "类别": "拦一条命令", "被拦命令": command, "原因码": "内容漂移",
             "所审指纹": actual, "拦截命令集": [command], "路径": path},
        ]
        return _reject("内容漂移", "实际文件指纹与事件登记一致不成立", gates)
    cp = str(args.get("变更清单指纹", "") or "")
    if cp and not _signed_confirm(state, "change_package", cp):
        if not _active_confirm_for(state, command, "change_package"):
            return _reject("待确认", "存在变更包未按变更包签认", [
                {"门禁类型": "确认", "确认种类": "change_package", "被拦命令": command,
                 "所审版本指纹": cp, "拦截命令集": [command]}])
        return _reject("待确认", "变更包确认项待处理")
    return None


def _h_提交(ctx):
    state = ctx["state"]
    args = ctx["args"]
    rej = _submit_guard(ctx, "提交")
    if rej:
        return rej
    path = str(args.get("文件路径", "") or "")
    latest = _latest_version(state, 产出编号=str(args.get("产出编号", "")), 路径=path)
    out_id = str((latest or {}).get("产出编号", args.get("产出编号", "AF-1")))
    ver = str(args.get("版本号", (latest or {}).get("版本号", 1)))
    fp = _actual_fp(ctx["root"], path, args) or str(args.get("内容指纹", "") or (latest or {}).get("内容指纹", ""))
    payload = {"版本号": ver, "包哈希": str(args.get("包哈希", "") or fp), "文件路径与指纹": {"路径": path, "指纹": fp},
               "指纹规则版本": int(args.get("指纹规则版本", 1) or 1),
               "前序版本": str((latest or {}).get("版本号", "") if latest else "")}
    snap = _snapshot_copy(ctx["root"], out_id, ver, path)

    def side(c):
        return None

    events = [_ev("提交", payload)]
    if snap:
        events.append(_ev("版本快照", {"文档编号": out_id, "版本号": ver, "快照路径": snap["快照路径"],
                                      "sha256": snap["sha256"], "基序号": ctx["M"], "基哈希": ctx["head_hash"]}))
    intent = {"命令编号": ctx["command_id"], "命令": "提交", "参数哈希": ctx["ph"], "幂等键": ctx["idem_key"],
              "目标路径清单": [path], "预期产物指纹": [fp], "临时文件路径": "", "改动前登记指纹": "",
              "可清理项": [], "命令参数": _params_of_command(args)}
    return {"ok": True, "intent": intent, "side": side, "events": events}


def _h_发布(ctx):
    state = ctx["state"]
    args = ctx["args"]
    rej = _submit_guard(ctx, "发布")
    if rej:
        return rej
    path = str(args.get("文件路径", "") or "")
    latest = _latest_version(state, 产出编号=str(args.get("产出编号", "")), 路径=path)
    out_id = str((latest or {}).get("产出编号", args.get("产出编号", "AF-1")))
    ver = str(args.get("版本号", (latest or {}).get("版本号", 1)))
    fp = _actual_fp(ctx["root"], path, args) or str(args.get("内容指纹", "") or (latest or {}).get("内容指纹", ""))
    payload = {"版本号": ver, "包哈希": str(args.get("包哈希", "") or fp), "文件路径与指纹": {"路径": path, "指纹": fp},
               "指纹规则版本": int(args.get("指纹规则版本", 1) or 1),
               "前序版本": str((latest or {}).get("版本号", "") if latest else "")}
    snap = _snapshot_copy(ctx["root"], out_id, ver, path)
    receipt = {"版本号": ver, "文件路径": path, "指纹": fp, "发布时刻": ctx["now"],
               "确认人编号": str(ctx["args"].get("确认人编号", ""))}
    tmp = ctx["root"] / RECEIPT_DIR_REL / ("发布回执-%s.tmp" % ver)

    def side(c):
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        dest = tmp.with_name("发布回执-%s.json" % ver)
        os.replace(tmp, dest)
        src_p = _resolve_path(ctx["root"], path) if path else None
        if src_p is not None and src_p.is_file():
            suffix = src_p.suffix or ".bin"
            证据摘要模块.write_evidence(ctx["root"], "发布快照", "发布快照-%s%s" % (ver, suffix), source=src_p)
        return None

    events = [_ev("发布", payload)]
    if snap:
        events.append(_ev("版本快照", {"文档编号": out_id, "版本号": ver, "快照路径": snap["快照路径"],
                                      "sha256": snap["sha256"], "基序号": ctx["M"], "基哈希": ctx["head_hash"]}))
    intent = {"命令编号": ctx["command_id"], "命令": "发布", "参数哈希": ctx["ph"], "幂等键": ctx["idem_key"],
              "目标路径清单": [path], "预期产物指纹": [fp], "临时文件路径": str(tmp), "改动前登记指纹": "",
              "可清理项": [str(tmp)], "命令参数": _params_of_command(args)}
    return {"ok": True, "intent": intent, "side": side, "events": events}


def _h_审查回执登记(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    sess = ctx["会话"]
    if ctx["角色"] != "审查子代理":
        return _reject("作者同体" if ctx["角色"] in ("主笔", "写者会话") else "状态组合非法",
                       "审查回执须由审查子代理提交")
    author_sess = str((state.get("占用") or {}).get("会话", "") or "")
    if author_sess and str(sess) == author_sess:
        return _reject("作者同体", "审查子代理会话与作者同会话")
    dispatched = [x for x in wi.get("子代理", []) if x.get("事件类") == "子代理派发"
                  and str(x.get("子代理会话编号")) == str(sess)]
    if not dispatched:
        return _reject("状态组合非法", "会话不是派发记录中的子代理会话")
    disp = dispatched[-1]
    route = str(args.get("路次", "") or disp.get("路次", "") or "")
    if route != str(disp.get("路次", "") or ""):
        return _reject("状态组合非法", "回执路次与派发记录不一致")
    role_decl = str(args.get("角色", "审查子代理") or "审查子代理")
    if role_decl != "审查子代理":
        return _reject("状态组合非法", "回执角色须审查子代理")
    path = str(args.get("回执路径", "") or "")
    sha = str(args.get("sha256", "") or "")
    if not path or not sha:
        return _reject("状态组合非法", "缺证据与回执路径或 sha256")
    ev_path, ev_sha = path, sha
    root = ctx["root"]
    try:
        rp = _resolve_path(root, path)
        if path.startswith("受保护区/代理证据区/审查回执/") and rp.is_file():
            ev_sha = 证据摘要模块.digest_of_file(rp)
        elif rp.is_file() and not path.startswith("受保护区/"):
            ref = 证据摘要模块.write_evidence(root, "审查回执", rp.name, source=rp)
            ev_path, ev_sha = ref["路径"], ref["sha256"]
    except Exception:
        pass
    cls = str(args.get("类别", "") or "")
    step = str(args.get("步号") or args.get("阶段") or wi.get("当前步", ""))
    rule = ctx.get("rule") or {}
    req = 规则表模块.所需类别(rule, step)
    final_cls = str(rule.get("过程末审核类别", "文档质量审查") or "文档质量审查")
    if cls == "过程末审核":
        if not _open_items(state, "过程末审核"):
            return _reject("状态组合非法", "无过程末审核门禁")
    elif cls not in req:
        return _reject("本阶段无所需审查类别", "类别 %s 不在本阶段所需类别" % cls)
    if wi.get("步骤相位") not in ("待审查", "待复核") and cls != "过程末审核":
        return _reject("状态组合非法", "步骤相位非待审查或待复核")
    fp = str(args.get("所审版本指纹", "") or "")
    latest = _latest_version(state)
    if latest is not None and str(latest.get("内容指纹")) != str(fp):
        return _reject("版本指纹不符", "所审版本指纹不是现行版本")
    cycle = int(wi.get("轮次周期", 0) or 0)
    used = 0
    for r in wi.get("轮次", []):
        if str(r.get("步号")) == step and str(r.get("类别")) == cls and int(r.get("轮次周期", 0) or 0) == cycle:
            used += 1
    seq = int(args.get("轮次序号", used + 1) or (used + 1))
    if seq != used + 1:
        return _reject("状态组合非法", "回执序号须等于已用轮次加一")
    upper = _当前上限(state, step, cls, rule)
    concl = str(args.get("结论", "") or "")
    if concl not in ("合格", "不合格"):
        return _reject("状态组合非法", "结论须合格或不合格")
    must = int(args.get("必改项数", 0) or 0)
    if seq > upper:
        gates = [{"门禁类型": "待裁定", "类别": "例外放行一道门", "被拦命令": "审查回执登记",
                  "原因码": "轮次超限", "拦截命令集": ["过步"], "步号": step, "阶段": step,
                  "审查类别": cls, "所审版本指纹": fp}]
        return _reject("轮次超限", "回执序号超过当前上限", gates)
    rule_ver = str(args.get("规则版本") or state.get("规则表版本", "") or "")
    payload = {"阶段": step, "步号": step, "类别": cls, "轮次序号": seq, "轮次周期": cycle,
               "路次": route, "结论": concl, "必改项数": must,
               "回执路径与sha256": [ev_path, ev_sha], "所审版本指纹": fp, "规则版本": rule_ver,
               "角色": role_decl, "子代理会话编号": str(sess), "证据与回执路径": [ev_path, ev_sha],
               "sha256": ev_sha}
    events = [_ev("审查回执", payload, step=step)]
    bad = (concl != "合格" or must > 0)
    if bad and seq == upper:
        pr_id = _next_item_id(state, "PR")
        src = "%s-E%d" % (ctx["trid"], ctx["M"] + 1)
        extra = {"类别": "例外放行一道门", "被拦命令": "审查回执登记", "原因码": "轮次超限",
                 "步号": step, "阶段": step, "审查类别": cls, "所审版本指纹": fp,
                 "参数摘要": ctx.get("ph", ""), "恢复方式": "裁定准后记裁定闭合；驳回后修改重审；驳回并追加轮次上限递加一轮"}
        if cls == "过程末审核":
            fr = (_open_items(state, "过程末审核") or [None])[0]
            if fr:
                extra["关联门禁项"] = fr.get("项编号")
                extra["所审指纹"] = fp
        events.append(_gate_event(pr_id, "待裁定", src, _confirmer_id(state), ["过步"],
                                  _deadline(ctx["now"], days=load_params().get("确认决期限天", 7)), **extra))
        return _ok(events, 待裁定编号=pr_id)
    return _ok(events)


def _h_修改处置登记(ctx):
    state = ctx["state"]
    args = ctx["args"]
    wi = _wi(state)
    is_final = False
    if wi.get("步骤相位") == "待修改":
        pass
    elif _open_items(state, "过程末审核"):
        fb = [r for r in wi.get("轮次", []) if r.get("类别") == "过程末审核"]
        if fb and (fb[-1].get("结论") != "合格" or int(fb[-1].get("必改项数", 0) or 0) > 0):
            is_final = True
        else:
            return _reject("状态组合非法", "过程末审核最近回执无必改项")
    else:
        return _reject("状态组合非法", "修改处置登记须待修改或过程末审核待处理")
    code = _blocked_code(ctx, "修改处置登记", load_matrix()["命令"]["修改处置登记"])
    if code:
        return _reject(code)
    items = args.get("必改项清单")
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except Exception:
            items = [items]
    if not isinstance(items, list):
        items = []
    last = None
    for r in reversed(wi.get("轮次", [])):
        if (is_final and r.get("类别") == "过程末审核") or (not is_final and r.get("类别") != "过程末审核"):
            last = r
            break
    need = int((last or {}).get("必改项数", 0) or 0)
    if need and len(items) < need:
        return _reject("状态组合非法", "处置表未覆盖本轮全部必改项")
    payload = {"轮次": int(args.get("轮次", len(wi.get("轮次", [])) or 1) or 1),
               "必改项清单": items, "处置与证据位置": args.get("处置与证据位置", "见修改处置表"),
               "步号": str(wi.get("当前步", "")), "路径": "过程末审核" if is_final else "步骤级"}
    return _ok([_ev("修改处置", payload, step=payload["步号"])])


def _当前上限(state: dict, step: str, cls: str, rule: dict | None) -> int:
    wi = _wi(state)
    base = 1
    if rule:
        if cls == str(rule.get("过程末审核类别", "")):
            base = int(rule.get("过程末审核轮次", 1) or 1)
        else:
            base = int(rule.get("每类每阶段轮次上限", 1) or 1)
    return base + int((wi.get("追加轮次") or {}).get("%s|%s" % (step, cls), 0))


def _h_签发确认卡(ctx):
    state = ctx["state"]
    args = ctx["args"]
    root = ctx["root"]
    confirmer = str(args.get("确认人编号", "") or "").strip()
    if not _is_real_name(confirmer):
        return _reject("确认人非实名", "签发确认卡须实名确认人")
    action = str(args.get("动作", "签发") or "签发")
    if action not in ("签发", "重发"):
        return _reject("状态组合非法", "动作取签发或重发")
    item_id = str(args.get("项编号", "") or "")
    target_cmd = str(args.get("目标命令编号", "") or "")
    cur = _confirmer_id(state)
    if cur and confirmer != cur:
        succ_id, _succ_cred = _successor_of(ctx["events"])
        if not (target_cmd == "变更确认人" and succ_id and confirmer == succ_id):
            return _reject("状态组合非法", "确认人非现行确认人")
    if item_id:
        item = _find_item(state, item_id)
        if item is None or item.get("状态") != "待处理":
            return _reject("状态组合非法", "目标项不存在或已闭合")
        if item.get("门禁类型") not in ("确认", "停点等待", "待裁定"):
            return _reject("状态组合非法", "签发目标须确认项、停点项或待裁定项")
    elif target_cmd not in NO_ITEM_PROTECTED:
        return _reject("状态组合非法", "无项时目标命令须为九条无项受保护命令之一")
    cid = str(args.get("命令编号", "") or "")
    if not cid:
        return _reject("状态组合非法", "缺被签命令编号")
    if target_cmd and target_cmd not in PROTECTED_COMMANDS:
        return _reject("状态组合非法", "目标命令不是受保护通道命令")
    prev_evt = str(args.get("前序签发事件编号", "") or "")
    if action == "重发":
        if not prev_evt:
            return _reject("状态组合非法", "重发须记前序签发事件编号")
        if not any(ev.get("evt_id") == prev_evt and ev.get("type") == "确认卡签发" for ev in ctx["events"]):
            return _reject("状态组合非法", "前序签发事件不存在")
    if _load_record(root, cid) is not None:
        return _reject("状态组合非法", "签发与重发须用新命令编号")
    nonce_plain = secrets.token_hex(16)
    digest = sha256_text(nonce_plain)
    now = ctx["now"]
    t0 = _parse_time(now) or datetime.now(TZ8)
    ttl = int(args.get("有效期小时") or load_params().get("nonce有效期小时", 24) or 24)
    valid = {"起": now, "止": (t0 + timedelta(hours=ttl)).strftime("%Y-%m-%dT%H:%M:%S+08:00")}
    exp_seq = int(args.get("被签命令期望序号", 0) or 0)
    if not exp_seq:
        exp_seq = ctx["M"] + 2
    param_hash = str(args.get("参数规范化哈希", "") or "")
    target_fp = str(args.get("目标指纹", "") or "")
    payload = {
        "任务根编号": ctx["trid"], "项编号": item_id, "目标命令编号": target_cmd,
        "确认人编号": confirmer, "动作": action, "前序签发事件编号": prev_evt,
        "命令编号": cid, "参数规范化哈希": param_hash, "期望序号": exp_seq,
        "目标指纹": target_fp, "有效期起止": valid, "nonce 摘要": digest,
        "规则版本": str(state.get("规则表版本", "") or ""),
    }
    record = {"任务根编号": ctx["trid"], "确认人编号": confirmer, "命令编号": cid,
              "参数规范化哈希": param_hash, "期望序号": exp_seq, "目标指纹": target_fp,
              "有效期起止": valid, "nonce 摘要": digest, "状态": "未用", "状态时刻": now}
    _purge_expired_records(root, now)
    rec_path = root / ISSUE_DIR_REL / (cid + ".json")
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return _ok([_ev("确认卡签发", payload)], 交付={"nonce": nonce_plain, "签发记录": str(rec_path.as_posix())})


def _normalize_carried(carried):
    """沿用清单规范化：逐条三栏原确认记录编号、条目编号与指纹非空。"""
    if carried is None or carried == "":
        return True, []
    if isinstance(carried, str):
        try:
            carried = json.loads(carried)
        except Exception:
            return False, "沿用清单须为逐条列三栏的 JSON 列表"
    if isinstance(carried, dict):
        carried = carried.get("沿用清单") or carried.get("条目") or []
    if not isinstance(carried, list):
        return False, "沿用清单须为列表"
    out = []
    for it in carried:
        if not isinstance(it, dict):
            return False, "沿用清单每项须为对象"
        rec_id = str(it.get("原确认记录编号", "") or "").strip()
        iid = str(it.get("条目编号", "") or "").strip()
        fpr = str(it.get("指纹", "") or "").strip()
        if not rec_id or not iid or not fpr:
            return False, "沿用清单每条须列原确认记录编号、条目编号与指纹三栏"
        out.append({"原确认记录编号": rec_id, "条目编号": iid, "指纹": fpr})
    return True, out


def _h_确认签署(ctx):
    state = ctx["state"]
    args = ctx["args"]
    item_id = str(args.get("确认项编号", "") or args.get("项编号", "") or "")
    item = _find_item(state, item_id)
    if item is None or item.get("门禁类型") != "确认" or item.get("状态") != "待处理":
        return _reject("确认项不存在")
    kind = str(args.get("确认种类", "") or item.get("确认种类", "") or "")
    if kind not in CONFIRM_KINDS or kind != item.get("确认种类"):
        return _reject("确认种类不符")
    if str(state.get("规则表版本", "")) != str(args.get("规则版本", state.get("规则表版本", ""))):
        return _reject("状态组合非法", "规则版本非开工固定现行版本")
    fp = str(args.get("所审版本指纹", "") or item.get("所审版本指纹", "") or "")
    if item.get("所审版本指纹") and fp != item.get("所审版本指纹"):
        return _reject("版本指纹不符")
    if kind not in ("import_switch", "change_package") and item.get("所审版本指纹"):
        latest = _latest_version(state)
        if latest is not None and str(latest.get("内容指纹")) != str(item.get("所审版本指纹")):
            return _reject("版本指纹不符", "所审版本非现行版本")
    carried_norm: list = []
    if kind == "change_package":
        zy0 = _as_dict(args.get("专有栏", {}))
        item_fp = str(item.get("所审版本指纹", "") or "")
        cp_fp = str(args.get("变更清单指纹", "") or zy0.get("变更清单指纹", "") or "")
        if cp_fp and item_fp and cp_fp != item_fp:
            return _reject("版本指纹不符", "变更清单指纹与确认项所审指纹不符")
        if item_fp:
            fp = item_fp
        if not str(args.get("变更包编号", "") or zy0.get("变更包编号", "") or ""):
            return _reject("状态组合非法", "缺变更包编号")
        carried = args.get("沿用清单")
        if carried is None:
            carried = zy0.get("沿用清单")
        ok_c, norm_c = _normalize_carried(carried)
        if not ok_c:
            return _reject("状态组合非法", norm_c)
        carried_norm = norm_c
    answer = str(args.get("答复", "") or "")
    if answer not in ("同意", "否决"):
        return _reject("状态组合非法", "答复须同意或否决")
    etype = "确认" if answer == "同意" else "否决"
    zy = _as_dict(args.get("专有栏", {}))
    if kind == "change_package":
        for k in ("变更包编号", "变更清单指纹", "沿用清单"):
            if k in args and k not in zy:
                zy[k] = args[k]
        if not str(zy.get("变更清单指纹", "") or ""):
            zy["变更清单指纹"] = str(item.get("所审版本指纹", "") or fp)
        zy["沿用清单"] = carried_norm
    payload = {"确认项编号": item_id, "确认种类": kind, "产出编号": str(args.get("产出编号", "") or ""),
               "所审版本指纹": item.get("所审版本指纹", fp), "规则版本": str(state.get("规则表版本", "")),
               "nonce 摘要": ctx.get("nonce_digest", ""), "确认人编号": str(args.get("确认人编号", "")),
               "答复": answer, "答复正文": str(args.get("答复正文", "")), "确认时刻": ctx["now"],
               "批准范围": str(args.get("批准范围", "本次确认")), "专有栏": zy,
               "复查意见": str(args.get("复查意见", "")), "凑数处数": int(args.get("凑数处数", 0) or 0)}
    return _ok([_ev(etype, payload)])


def _h_停点答复(ctx):
    state = ctx["state"]
    args = ctx["args"]
    item_id = str(args.get("停点项编号", "") or args.get("项编号", "") or "")
    item = _find_item(state, item_id)
    if item is None or item.get("门禁类型") != "停点等待" or item.get("状态") != "待处理":
        return _reject("停点项不存在")
    confirmer = str(args.get("确认人编号", "") or "")
    req = str(item.get("所需确认人", "") or "")
    if req and confirmer and req != confirmer:
        return _reject("状态组合非法", "非该项所需确认人")
    answer = str(args.get("答复", "") or "")
    if answer not in ("签", "否决"):
        return _reject("状态组合非法", "答复须签或否决")
    etype = "停点签认" if answer == "签" else "停点否决"
    payload = {"停点项编号": item_id, "停点编号": item.get("停点编号", ""),
               "停点卡指纹": item.get("停点卡指纹") or item.get("卡指纹", ""),
               "所审版本指纹": str(args.get("所审版本指纹", "") or ""),
               "规则版本": str(state.get("规则表版本", "")), "nonce 摘要": ctx.get("nonce_digest", ""),
               "确认人编号": confirmer, "答复": answer,
               "答复正文": str(args.get("答复正文", "")), "确认时刻": ctx["now"],
               "批准范围": str(args.get("批准范围", "本次停点"))}
    if etype == "停点否决":
        payload["否决轮次"] = int(item.get("否决轮次", 0) or 0) + 1
    return _ok([_ev(etype, payload)])


def _h_确认人裁定(ctx):
    state = ctx["state"]
    args = ctx["args"]
    tid = str(args.get("待裁定编号", "") or "")
    item = _find_item(state, tid)
    if item is None or item.get("门禁类型") != "待裁定" or item.get("状态") != "待处理":
        return _reject("待裁定项不存在")
    if tid != str(item.get("项编号")):
        return _reject("待裁定编号不一致")
    if args.get("类别") and str(args.get("类别")) != str(item.get("类别", "")):
        return _reject("状态组合非法", "裁定类别与待裁定项不符")
    cat = str(item.get("类别", ""))
    concl = str(args.get("结论", "") or "")
    if concl not in CONCLUSIONS.get(cat, ()):
        return _reject("状态组合非法", "结论与类别不符")
    if concl == "关闭":
        dl = _parse_time(str(item.get("期限", "") or ""))
        now_t = _parse_time(ctx["now"]) or datetime.now(TZ8)
        if dl is None or now_t <= dl:
            return _reject("状态组合非法", "关闭仅限超期项")
    payload = {"待裁定编号": tid, "类别": cat, "结论": concl,
               "批准范围": str(args.get("批准范围", "本次裁定")),
               "产出编号": str(args.get("产出编号", "") or ""),
               "所审指纹": str(item.get("所审指纹", item.get("所审版本指纹", "")) or ""),
               "规则版本": str(state.get("规则表版本", "")), "nonce 摘要": ctx.get("nonce_digest", ""),
               "确认人编号": str(args.get("确认人编号", "")), "确认时刻": ctx["now"],
               "阶段": str(item.get("阶段", "") or ""), "审查类别": str(item.get("审查类别", "") or "")}
    if cat == "熔断后允许停" and concl == "准停":
        goal = args.get("恢复目标")
        if isinstance(goal, str):
            try:
                goal = json.loads(goal)
            except Exception:
                goal = None
        if not isinstance(goal, dict) or not all(k in goal for k in ("步骤相位", "门禁项集合", "轮次表", "版本状态表")):
            return _reject("状态组合非法", "准停须带恢复目标四项")
        goal = json.loads(json.dumps(goal, ensure_ascii=False))
        gs = goal.get("门禁项集合")
        if isinstance(gs, dict):
            for gid, gg in list(gs.items()):
                if not isinstance(gg, dict):
                    continue
                is_pair = gid == tid or (gg.get("门禁类型") == "阻断" and gg.get("来源") == "熔断")
                if is_pair and gg.get("状态") == "待处理":
                    gg["状态"] = "已关闭"
                    gg.pop("关闭凭据", None)
        payload["恢复目标"] = goal
    return _ok([_ev("裁定", payload)])


def _h_变更确认人(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") not in ("办理中", "已暂停", "已阻塞", "已关闭"):
        return _reject("状态组合非法")
    cur = _confirmer_id(state)
    succ_id, _succ_cred = _successor_of(ctx["events"])
    initiator = str(args.get("确认人编号", "") or cur)
    if initiator != cur and not (succ_id and initiator == succ_id):
        return _reject("状态组合非法", "发起人非现任或继任确认人")
    new_c = str(args.get("新确认人编号", "") or "")
    if not _is_real_name(new_c):
        return _reject("确认人非实名", "新确认人实名缺失或为泛称")
    if not str(args.get("新确认人凭据摘要", "") or "").strip():
        return _reject("无确认人", "新确认人凭据未登记")
    payload = {"原确认人编号": cur, "新确认人编号": new_c,
               "新确认人凭据种类与摘要": {"凭据种类": str(args.get("新确认人凭据种类", "受保护终端会话标识")),
                                    "凭据摘要": str(args.get("新确认人凭据摘要", ""))},
               "生效期": str(args.get("生效期", "长期")), "依据": str(args.get("依据", "")),
               "nonce 摘要": ctx.get("nonce_digest", ""), "规则版本": str(state.get("规则表版本", ""))}
    now = ctx["now"]
    issue_dir = ctx["root"] / ISSUE_DIR_REL
    if issue_dir.is_dir():
        for f in issue_dir.glob("*.json"):
            rec = load_json(f)
            if isinstance(rec, dict) and rec.get("状态") == "未用":
                rec["状态"] = "已作废"
                rec["状态时刻"] = now
                f.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        _write_confirmer(ctx["root"], new_c, str(args.get("新确认人实名") or new_c),
                         str(args.get("新确认人凭据种类", "受保护终端会话标识")),
                         str(args.get("新确认人凭据摘要", "")), str(args.get("生效期", "长期")),
                         ctx["command_id"], 角色="确认人",
                         extra={"原确认人编号": cur, "变更依据": str(args.get("依据", ""))})
    except OSError:
        pass
    return _ok([_ev("确认人变更", payload)])


def _h_更正(ctx):
    state = ctx["state"]
    args = ctx["args"]
    if state.get("任务态") not in ("办理中", "已暂停", "已阻塞", "已关闭"):
        return _reject("状态组合非法")
    cur = _confirmer_id(state)
    actor_c = str(args.get("确认人编号", "") or "")
    if cur and actor_c and actor_c != cur:
        return _reject("受保护写入方身份不符", "更正权归现任确认人")
    target_evt = str(args.get("指向原事件编号", "") or "")
    target = None
    for ev in ctx["events"]:
        if ev.get("evt_id") == target_evt:
            target = ev
            break
    if target is None or target.get("type") not in ("确认", "否决", "停点签认", "停点否决", "裁定"):
        return _reject("状态组合非法", "更正须指向原确认、否决、停点签认、停点否决或裁定事件")
    field = str(args.get("更正字段", "") or "")
    if field in FORBIDDEN_CORRECTION_FIELDS:
        return _reject("更正越界", "结论性栏不得更正")
    old_payload = target.get("payload") or {}
    kind = str(old_payload.get("确认种类", "") or "")
    if target.get("type") in ("否决",):
        kind = kind or "veto"
    if field in FORBIDDEN_KIND_FIELDS.get(kind, ()):
        return _reject("更正越界", "专有栏结论性字段不得更正")
    if field.startswith("专有栏."):
        sub = field.split(".", 1)[1]
        if sub in FORBIDDEN_KIND_FIELDS.get(kind, ()):
            return _reject("更正越界", "专有栏结论性字段不得更正")
        before = (old_payload.get("专有栏") or {}).get(sub) if isinstance(old_payload.get("专有栏"), dict) else None
        new_val = args.get("新取值", "")
    elif field in CORRECTION_WHITELIST:
        before = old_payload.get(field)
        new_val = args.get("新取值", "")
    else:
        return _reject("更正越界", "更正字段不在白名单")
    if target.get("type") in ("确认", "否决") and field == "答复" and new_val != before:
        return _reject("更正越界", "结论翻转不得以更正办理")
    payload = {"指向原事件编号": target_evt,
               "更正前后取值": {field: {"前": before, "后": new_val}},
               "确认人编号": actor_c or cur, "nonce 摘要": ctx.get("nonce_digest", ""),
               "规则版本": str(state.get("规则表版本", ""))}
    return _ok([_ev("更正", payload)])


HANDLERS = {
    "导入": _h_导入, "备料": _h_备料, "开工": _h_开工, "发卡": _h_发卡, "重发卡": _h_重发卡,
    "占用": _h_占用, "接管": _h_接管, "交接": _h_交接, "暂停": _h_暂停, "恢复": _h_恢复,
    "取消": _h_取消, "释放占用": _h_释放占用, "释放任务": _h_释放任务, "关闭": _h_关闭,
    "重开任务": _h_重开任务, "重开一步": _h_重开一步, "过步": _h_过步, "迁移规则": _h_迁移规则,
    "登记子代理事件": _h_登记子代理事件, "登记拦截": _h_登记拦截, "登记熔断": _h_登记熔断,
    "登记漂移": _h_登记漂移, "写入登记": _h_写入登记,
    "登记读据": _h_登记读据, "登记产出": _h_登记产出, "覆盖": _h_覆盖, "还原": _h_还原,
    "依赖登记": _h_依赖登记, "依赖重算": _h_依赖重算, "五查登记": _h_五查登记, "提交": _h_提交, "发布": _h_发布,
    "审查回执登记": _h_审查回执登记, "修改处置登记": _h_修改处置登记,
    "签发确认卡": _h_签发确认卡, "确认签署": _h_确认签署, "停点答复": _h_停点答复,
    "确认人裁定": _h_确认人裁定, "变更确认人": _h_变更确认人, "更正": _h_更正,
}

IDEM_KEY_SPECIAL = {"导入": "源文件指纹", "登记读据": "read_id"}


IDEM_COMBO = {
    "发卡": ("命令编号", "步号"),
    "重发卡": ("命令编号", "步号", "否决轮次"),
    "过步": ("命令编号", "步号"),
    "登记子代理事件": ("子代理编号", "事件类"),
    "登记拦截": ("拦截实例编号",),
    "登记熔断": ("原因码", "会话", "熔断轮次"),
    "登记漂移": ("路径", "现行指纹"),
    "写入登记": ("路径", "写后指纹"),
    "登记产出": ("内容指纹", "指纹规则版本"),
    "覆盖": ("新内容指纹", "指纹规则版本"),
    "还原": ("路径", "登记指纹"),
    "依赖登记": ("产出编号", "内容指纹"),
    "五查登记": ("产出指纹", "五查批次"),
    "审查回执登记": ("回执路径", "sha256"),
    "修改处置登记": ("命令编号", "轮次"),
}


def _make_idem(command: str, spec: dict, args: dict, command_id: str, 会话: str = "") -> str:
    if spec.get("受保护通道") or spec.get("受保护写入方"):
        return command_id
    v = args.get("幂等键")
    if v:
        return str(v)
    if command == "导入":
        return command_id
    if command == "登记读据":
        return str(args.get("read_id") or command_id)
    parts = IDEM_COMBO.get(command)
    if not parts:
        return command_id
    vals = []
    for k in parts:
        if k == "命令编号":
            val = command_id
        elif k == "路径":
            val = args.get("路径", args.get("文件路径", ""))
        elif k == "会话":
            val = args.get("会话", 会话)
        elif k == "指纹规则版本":
            val = args.get(k, 1)
        else:
            val = args.get(k, "")
        vals.append(str(val))
    return "|".join(vals)


def _idem_lookup(events: list[dict], spec: dict, idem_key: str):
    succ = set(spec.get("成功事件") or [])
    for ev in events:
        if ev.get("idem_key") == idem_key and ev.get("type") in succ:
            return ev
    return None


def _idem_conflict(events: list[dict], spec: dict, command_id: str, idem_key: str) -> bool:
    succ = set(spec.get("成功事件") or [])
    for ev in events:
        if ev.get("command_id") == command_id and ev.get("type") in succ and ev.get("idem_key") != idem_key:
            return True
    return False


def _find_confirmer_toolman():
    return None


def _issue_path(root: Path, cid: str) -> Path:
    return root / ISSUE_DIR_REL / (cid + ".json")


def _load_record(root: Path, cid: str) -> dict | None:
    p = _issue_path(root, cid)
    d = load_json(p) if p.is_file() else None
    return d if isinstance(d, dict) else None


def _mark_record(root: Path, cid: str, status: str, now: str = "") -> None:
    p = _issue_path(root, cid)
    rec = _load_record(root, cid)
    if rec is None:
        return
    rec["状态"] = status
    rec["状态时刻"] = now or _now_iso()
    if status == "已作废":
        rec["清除时刻"] = now or _now_iso()
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")


def _check_protocol_nonce(ctx: dict, spec: dict, rec: dict | None) -> tuple[str | None, str]:
    """06 号 §5.2 八项核验；通过返回 (None, nonce 摘要)，失败返回 (原因码, "")。"""
    root = ctx["root"]
    args = ctx["args"]
    cid = ctx["command_id"]
    plain = str(args.get("nonce", "") or "")
    if not plain:
        return "nonce 无效", ""
    digest = sha256_text(plain)
    if rec is None:
        found = _find_record_by_digest(root, digest)
        if found is not None:
            st = str(found.get("状态", ""))
            if st == "已用":
                return "nonce 已用", ""
            if st == "已作废":
                return "nonce 无效", ""
            return "nonce 绑定不符", ""
        return "nonce 无效", ""
    if str(rec.get("nonce 摘要")) != digest:
        return "nonce 无效", ""
    status = str(rec.get("状态", ""))
    if status == "已作废":
        return "nonce 无效", ""
    if status == "已用":
        return "nonce 已用", ""
    if status != "未用":
        return "nonce 无效", ""
    now_t = _parse_time(ctx["now"]) or datetime.now(TZ8)
    end = _parse_time(str((rec.get("有效期起止") or {}).get("止", "")))
    if end is None or now_t > end:
        return "nonce 过期", ""
    if str(rec.get("任务根编号", "")) != str(ctx["trid"]):
        return "nonce 绑定不符", ""
    if str(rec.get("命令编号", "")) != str(cid):
        return "nonce 绑定不符", ""
    confirmer = str(args.get("确认人编号", "") or "")
    if not confirmer or str(rec.get("确认人编号", "")) != confirmer:
        return "nonce 绑定不符", ""
    if str(args.get("参数哈希", "") or "") != str(rec.get("参数规范化哈希", "")):
        return "nonce 绑定不符", ""
    if str(args.get("目标指纹", "") or "") != str(rec.get("目标指纹", "")):
        return "nonce 绑定不符", ""
    item_id = str(args.get("项编号", "") or args.get("确认项编号", "") or args.get("停点项编号", "")
                  or args.get("待裁定编号", "") or rec.get("项编号", "") or "")
    item = _find_item(ctx["state"], item_id) if item_id else None
    if item_id and item is None:
        return "nonce 绑定不符", ""
    if item is not None:
        req = str(item.get("所需确认人", "") or "")
        if req and req != confirmer:
            return "nonce 绑定不符", ""
        gtype = item.get("门禁类型")
        if gtype == "确认":
            item_fp = str(item.get("所审版本指纹", "") or "")
            if str(item.get("确认种类", "")) in ("import_switch", "change_package"):
                cur_fp = item_fp
            else:
                latest = _latest_version(ctx["state"])
                cur_fp = str(latest.get("内容指纹")) if latest is not None else item_fp
        elif gtype == "停点等待":
            cur_fp = str(item.get("停点卡指纹") or item.get("卡指纹") or "")
        elif gtype == "待裁定":
            cur_fp = str(item.get("所审指纹", item.get("所审版本指纹", "")) or "")
        else:
            cur_fp = str(rec.get("目标指纹", ""))
        if str(rec.get("目标指纹", "")) != cur_fp:
            return "nonce 绑定不符", ""
    return None, digest


def 执行(root: str | Path, command: str, 参数: dict | None = None, *, 角色: str = "主笔", 会话: str = "",
         进程: str = "", 机器: str = "", 命令编号: str | None = None, 幂等键: str | None = None,
         期望序号: int | None = None, 现在: str | None = None) -> dict:
    args = dict(参数 or {})
    root = Path(root)
    now = _now_iso(现在 or args.get("现在"))
    matrix = load_matrix()
    codes = load_codes()
    m = matrix.get("命令", {})
    spec = m.get(command)
    if spec is None:
        return _out(命令编号="", 结论="停下报错", 原因码="状态组合非法", 说明="未知命令：%s" % command)
    if spec.get("族") == "只读":
        return _read_only(root, command, args, 角色, 会话, now)

    cid = str(命令编号 or args.get("命令编号") or ("C-%s-%s" % (command, secrets.token_hex(4))))
    idem = str(幂等键 or args.get("幂等键") or _make_idem(command, spec, args, cid, 会话=会话))
    if command == "导入" and not (幂等键 or args.get("幂等键")):
        try:
            from 旧状态导入 import import_source_fingerprint
            fp = import_source_fingerprint(root)
            if fp:
                idem = fp
        except Exception:
            pass
    actor = _actor(角色, 会话, 进程, 机器)
    ph = _params_hash(args)
    is_protected = bool(spec.get("受保护通道"))
    is_pw = bool(spec.get("受保护写入方"))
    if (is_protected or is_pw) and actor.get("kind") != "受保护写入方":
        return _out(cid, 0, 0, "拒绝", "受保护写入方身份不符", 下一步="由受保护写入方通道执行")
    if actor.get("kind") == "受保护写入方" and spec.get("族") == "确认" and command != "签发确认卡":
        if str(args.get("作者会话", "") or "") and str(args.get("作者会话")) == str(会话 or ""):
            return _out(cid, 0, 0, "拒绝", "作者同体")

    timeout = load_params()["锁超时"]
    try:
        with 日志锁(root, timeout):
            started = time.time()
            events0, tail0 = read_valid(root)
            trid = task_root_id_of(events0) or str(args.get("任务根编号") or "") or _default_task_root_id(root)
            if tail0.get("修复需要"):
                before_n = len(events0)
                try:
                    repair_locked(root, trid, actor, now)
                except 停下报错 as exc:
                    return _out(cid, before_n, before_n, "停下报错", exc.原因码, 说明=exc.说明)
                events1, tail1 = read_valid(root)
                if spec.get("消费nonce"):
                    _mark_record(root, cid, "已作废", now)
                return _out(cid, before_n, len(events1), "拒绝", "期望序号冲突", 下一步="重读后重试",
                            说明="尾行修复已追加修复事件，本次按期望序号冲突拒绝")
            events = events0
            M = int(tail0["前有效序号"])
            head_hash = str(tail0["前有效哈希"])
            rule = _extract_rule_snapshot(events)
            try:
                state = project(events, task_root_id=trid, rule_version=str((rule or {}).get("规则表版本", "")),
                                规则表=rule)
            except 投影错误 as exc:
                return _out(cid, M, M, "停下报错", exc.原因码, 说明=exc.说明)
            types = load_types()
            if command not in types and command not in ("导入",):
                pass

            # 第 4 步 核身份与占用
            if command not in ("导入", "备料", "开工", "占用", "接管"):
                if actor.get("kind") != "受保护写入方" and state.get("任务态") in ("办理中", "已暂停", "已阻塞"):
                    occ = state.get("占用态")
                    sess = str((state.get("占用") or {}).get("会话", ""))
                    if occ not in ("占用中", "已接管"):
                        return _out(cid, M, M, "拒绝", "占用冲突")
                    if 角色 in ("主笔", "写者会话") and sess and 会话 and str(会话) != sess:
                        return _out(cid, M, M, "拒绝", "占用冲突")
            # 作者同体：确认人与作者同一会话按协议层拒绝
            if is_protected and command not in ("签发确认卡",):
                authors = set()
                if str(args.get("作者会话", "") or ""):
                    authors.add(str(args.get("作者会话")))
                occ_sess = str((state.get("占用") or {}).get("会话", "") or "")
                if occ_sess:
                    authors.add(occ_sess)
                if 会话 and str(会话) in authors:
                    return _out(cid, M, M, "拒绝", "作者同体")
            # 重发卡缺省幂等键含停点项现行否决轮次与步号
            if command == "重发卡" and not (幂等键 or args.get("幂等键")) and not args.get("否决轮次"):
                _items = [x for x in _open_items(state, "停点等待") if int(x.get("否决轮次", 0) or 0) > 0]
                _veto = int(_items[0].get("否决轮次", 0) or 0) if _items else 0
                _step = str(args.get("步号", "") or (_items[0].get("步号", "") if _items else ""))
                idem = _make_idem(command, spec, dict(args, 步号=_step, 否决轮次=_veto), cid, 会话=会话)
            # 第 5 步 核幂等（先于期望序号与 nonce）
            hit = _idem_lookup(events, spec, idem)
            if hit is not None:
                return _out(cid, M, M, "成功", "", 后事件序号=hit.get("seq"),
                            幂等命中=True, 首次事件编号=hit.get("evt_id"), 首次事件序号=hit.get("seq"),
                            结果={"复用首次结果": hit.get("type")})
            if _idem_conflict(events, spec, cid, idem):
                return _out(cid, M, M, "拒绝", "幂等重复")

            # 第 6 步 核期望序号
            rec = _load_record(root, cid) if spec.get("消费nonce") else None
            if spec.get("消费nonce"):
                if rec is not None:
                    exp = int(rec.get("期望序号", 0) or 0)
                    if exp != M + 1:
                        _mark_record(root, cid, "已作废", now)
                        return _out(cid, M, M, "拒绝", "期望序号冲突", 下一步="确认通道重发确认卡")
            else:
                exp = int(期望序号) if 期望序号 is not None else (
                    int(args.get("期望序号")) if str(args.get("期望序号", "")).strip() else M + 1)
                if exp != M + 1:
                    return _out(cid, M, M, "拒绝", "期望序号冲突", 下一步="重读后重试")

            # 第 7 步 核 nonce
            nonce_digest = ""
            if spec.get("消费nonce"):
                err, nonce_digest = _check_protocol_nonce(
                    {"root": root, "args": args, "command_id": cid, "now": now, "trid": trid, "state": state},
                    spec, rec)
                if err:
                    if rec is not None and str(rec.get("状态")) == "未用":
                        _mark_record(root, cid, "已作废", now)
                    return _out(cid, M, M, "拒绝", err)
                _mark_record(root, cid, "已用", now)

            # 第 8 步 核守卫
            ctx = {
                "root": root, "args": args, "actor": actor, "角色": 角色, "会话": 会话 or "会话-01",
                "进程": 进程, "机器": 机器, "cmd": command, "command_id": cid, "idem_key": idem,
                "now": now, "events": events, "state": state, "M": M, "head_hash": head_hash,
                "trid": trid, "rule": rule, "ph": ph, "nonce_digest": nonce_digest, "确认人编号": str(args.get("确认人编号", "")),
            }
            # 状态相容与门禁拦截
            code = None
            if not _state_allows(command, spec, state):
                code = "状态组合非法"
            if code is None:
                code = _blocked_code(ctx, command, spec)
            outcome = None
            if code is None:
                handler = HANDLERS.get(command)
                if handler is None:
                    return _out(cid, M, M, "停下报错", "状态组合非法", 说明="命令未实现")
                try:
                    outcome = handler(ctx)
                except 停下报错 as exc:
                    return _out(cid, M, M, "停下报错", exc.原因码, 说明=exc.说明)
                except 协议拒绝 as exc:
                    return _out(cid, M, M, "拒绝", exc.原因码)
            else:
                outcome = {"ok": False, "code": code, "说明": "", "gates": []}

            if not outcome.get("ok"):
                code = outcome.get("code") or "状态组合非法"
                disp = _disposition(code)
                if disp == "协议拒绝不留事件":
                    return _out(cid, M, M, "拒绝", code, 说明=str(outcome.get("说明", "")),
                                处置=disp)
                gates = outcome.get("gates") or []
                if code in ("待确认", "未签切换确认") and not gates:
                    gates = [{"门禁类型": "确认"}]
                latest_v = _latest_version(state)
                latest_fp = str(latest_v.get("内容指纹", "")) if latest_v is not None else ""
                reuse_pr = ""
                if disp == "业务拒绝并开立待裁定" and not any(g.get("门禁类型") == "待裁定" for g in gates):
                    cat = "例外放行一道门" if (command == "审查回执登记" and code == "轮次超限") else "拦一条命令"
                    for it in _open_items(state, "待裁定"):
                        if it.get("类别") == cat and it.get("原因码") == code and \
                                (not it.get("被拦命令") or it.get("被拦命令") == command) and \
                                (not it.get("参数摘要") or it.get("参数摘要") == ph):
                            reuse_pr = str(it.get("项编号", ""))
                            break
                    if not reuse_pr:
                        gates = list(gates) + [{"门禁类型": "待裁定", "类别": cat, "被拦命令": command,
                                                "原因码": code, "参数摘要": ph, "所审指纹": latest_fp,
                                                "恢复方式": "按 04 号表4-4 该类恢复方式办理"}]
                if disp == "业务拒绝并开立阻断与待裁定" and not gates:
                    gates = [{"门禁类型": "待裁定", "类别": "拦一条命令", "被拦命令": command,
                              "原因码": code, "参数摘要": ph, "所审指纹": latest_fp,
                              "恢复方式": "按 04 号表4-4 该类恢复方式办理"},
                             {"门禁类型": "阻断", "来源": "漂移", "原因码": code, "关联待裁定编号": ""}]
                # 开立门禁的项编号在追加前先定
                prepared = []
                pr_id = ""
                for g in gates:
                    gt = g.get("门禁类型", "确认")
                    prefix = {"停点等待": "SP", "确认": "CF", "过程末审核": "FR", "待裁定": "PR", "阻断": "BL"}.get(gt, "CF")
                    gid = str(g.get("项编号", "") or _next_item_id(state, prefix))
                    g = dict(g)
                    g["项编号"] = gid
                    if gt == "阻断" and not g.get("关联待裁定编号") and pr_id:
                        g["关联待裁定编号"] = pr_id
                    prepared.append(g)
                    if gt == "待裁定":
                        pr_id = gid
                if not pr_id and reuse_pr:
                    pr_id = reuse_pr
                seq = M + 1
                rej_id = "%s-E%d" % (trid, seq)
                rej_payload = {"命令": command, "参数哈希": ph, "原因码": code, "处置": disp,
                               "待裁定编号": pr_id, "说明": str(outcome.get("说明", ""))}
                actor_ev = actor
                ev = write_event_locked(root, trid, seq, head_hash, command_id=cid, idem_key=idem,
                                        causation="", actor=actor_ev, step=_step_of(state), etype="命令拒绝",
                                        payload=rej_payload)
                prev = ev["hash"]
                seq += 1
                for g in prepared:
                    gt = g.get("门禁类型", "确认")
                    confirmer = str(g.get("所需确认人") or _confirmer_id(state))
                    intercept = g.get("拦截命令集")
                    if intercept is None:
                        intercept = {"停点等待": ["过步", "关闭", "发布"], "确认": [g.get("被拦命令", command)],
                                     "过程末审核": ["关闭", "发布"], "待裁定": [g.get("被拦命令", "") or "过步"],
                                     "阻断": ["全部改写命令"] if g.get("来源") == "熔断" else
                                     ["覆盖", "还原", "提交", "发布", "过步", "关闭"]}.get(gt, [])
                    payload = {"项编号": g["项编号"], "门禁类型": gt, "开立来源事件编号": rej_id,
                               "所需确认人": confirmer, "拦截命令集": intercept,
                               "期限": str(g.get("期限") or _deadline(now, days=load_params().get("确认决期限天", 7)))}
                    for k in ("确认种类", "被拦命令", "参数摘要", "所审版本指纹", "类别", "原因码", "所审指纹",
                              "恢复方式", "步号", "停点编号", "停点卡指纹", "卡指纹", "来源", "关联待裁定编号",
                              "关联门禁项", "阶段", "审查类别", "路径"):
                        if k in g and g[k] not in (None,):
                            payload[k] = g[k]
                    if "被拦命令" in payload and "确认" == gt and "参数摘要" not in payload:
                        payload["参数摘要"] = ph
                    ev = write_event_locked(root, trid, seq, prev, command_id=cid, idem_key=idem,
                                            causation=rej_id, actor=actor, step=_step_of(state),
                                            etype="门禁开立", payload=payload)
                    prev = ev["hash"]
                    seq += 1
                _archive(root, now)
                next_cmd = "签发确认卡" if code in ("待确认", "未签切换确认") else (
                    "确认人裁定" if pr_id else "看状态")
                return _out(cid, M, seq - 1, "拒绝", code, 待裁定编号=pr_id, 下一步=next_cmd,
                            说明=str(outcome.get("说明", "")), 处置=disp)

            # 第 9 步 组装并落盘
            events_to_write = list(outcome.get("events") or [])
            intent = outcome.get("intent")
            side = outcome.get("side")
            anchor_extra = {}
            anchor_alerts = []
            if command in PROTECTED_ANCHOR_COMMANDS:
                try:
                    latest = 锚点模块.latest_anchor(root)
                    _rv = _rule_version_of(state, rule)
                    _wr = _anchor_writer_for(command)
                    if latest is None:
                        rec = 锚点模块.write_anchor(root, trid, M, head_hash, _rv, ENGINE_VERSION, _wr, now)
                        anchor_extra["初始锚点"] = {"锚点序号": rec["锚点序号"], "写入方": _wr}
                    elif M > int(latest.get("锚点序号", 0) or 0):
                        rec = 锚点模块.write_anchor(root, trid, M, head_hash, _rv, ENGINE_VERSION, _wr, now)
                        anchor_extra["待写锚点补写"] = {"锚点序号": rec["锚点序号"], "写入方": _wr}
                except Exception as exc:
                    anchor_alerts.append("写锚点失败：%s；已落事件不撤销，提示确认人补写锚点" % exc)
            seq = M + 1
            prev = head_hash
            written = []
            if intent is not None:
                ev = write_event_locked(root, trid, seq, prev, command_id=cid, idem_key=idem,
                                        causation="", actor=actor, step=_step_of(state), etype="命令意图",
                                        payload=intent)
                written.append(ev)
                prev = ev["hash"]
                seq += 1
                try:
                    if side is not None:
                        side(ctx)
                except Exception as exc:
                    ev = write_event_locked(root, trid, seq, prev, command_id=cid, idem_key=idem,
                                            causation=written[0]["evt_id"], actor=actor,
                                            step=_step_of(state), etype="失败",
                                            payload={"命令编号": cid, "命令": command,
                                                     "已执行副作用范围": "副作用执行报错",
                                                     "失败原因": str(exc)})
                    written.append(ev)
                    _archive(root, now)
                    return _out(cid, M, seq, "失败", "状态组合非法", 说明=str(exc))
            for item in events_to_write:
                etype = item["type"]
                if etype not in types:
                    return _out(cid, M, seq - 1, "停下报错", "未知事件类型",
                                说明="事件类型不在封闭集中：%s" % etype)
                ev = write_event_locked(root, trid, seq, prev, command_id=cid, idem_key=idem,
                                        causation=written[0]["evt_id"] if written else "",
                                        actor=actor, step=str(item.get("step") or _step_of(state)),
                                        etype=etype, payload=item["payload"])
                written.append(ev)
                prev = ev["hash"]
                seq += 1
            _archive(root, now)
            extra = {}
            if outcome.get("交付"):
                extra["交付"] = outcome["交付"]
            if outcome.get("待裁定编号"):
                extra["待裁定编号"] = outcome["待裁定编号"]
            if outcome.get("规则表"):
                extra["规则表"] = outcome["规则表"]
            if command in PROTECTED_ANCHOR_COMMANDS and written:
                try:
                    rec = 锚点模块.write_anchor(root, trid, seq - 1, prev, _rule_version_of(state, rule),
                                               ENGINE_VERSION, _anchor_writer_for(command), now)
                    anchor_extra["同次追写锚点"] = {"锚点序号": rec["锚点序号"],
                                                "写入方": _anchor_writer_for(command)}
                except Exception as exc:
                    anchor_alerts.append("写锚点失败：%s；已落事件不撤销，提示确认人补写锚点" % exc)
            if anchor_extra:
                extra["锚点"] = anchor_extra
            if anchor_alerts:
                extra["锚点告警"] = anchor_alerts
            try:
                _pend = 锚点模块.derive_pending(root, seq - 1)
                extra["锚点状态"] = {"待写": bool(_pend["待写锚点"]), "最新锚点序号": _pend["最新锚点序号"],
                                   "头序号": _pend["头序号"]}
            except Exception:
                pass
            if command == "导入":
                try:
                    _evs_now, _t_now = read_valid(root)
                    extra["导入后对账"] = 证据摘要模块.import_post_reconcile(root, _evs_now)
                except Exception as exc:
                    extra["导入后对账"] = {"差异条数": -1, "说明": str(exc)}
            elapsed = round(time.time() - started, 4)
            return _out(cid, M, seq - 1, "成功", "", 结果={"事件": [w["evt_id"] for w in written],
                                                         "事件类型": [w["type"] for w in written],
                                                         "耗时秒": elapsed}, **extra)
    except 写后失败 as exc:
        return _out(cid, 0, 0, "失败", exc.原因码, 说明=exc.说明)
    except 协议拒绝 as exc:
        return _out(cid, 0, 0, "拒绝", exc.原因码)
    except 停下报错 as exc:
        return _out(cid, 0, 0, "停下报错", exc.原因码, 说明=exc.说明)


def _step_of(state: dict) -> str:
    wi = state.get("工作项") or {}
    return str(wi.get("当前步", "") or "")


ANCHOR_WRITER = {"签发确认卡": "确认通道", "发布": "发布代理"}
PROTECTED_ANCHOR_COMMANDS = PROTECTED_COMMANDS + ("发布",)


def _anchor_writer_for(command: str) -> str:
    return ANCHOR_WRITER.get(command, "确认人")


def _rule_version_of(state: dict, rule: dict | None) -> str:
    return str((rule or {}).get("规则表版本", "") or state.get("规则表版本", "") or "")


def _archive(root: Path, now: str) -> None:
    try:
        archive_if_needed(root, now=now)
    except Exception:
        pass


# ------------------------------------------------------------------ CLI

def _parse_cli(argv: list[str]) -> tuple[str, dict]:
    if not argv:
        return "", {}
    command = argv[0]
    args: dict = {}
    i = 1
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--"):
            key = tok[2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                val = argv[i + 1]
                i += 2
            else:
                val = True
                i += 1
            if key in args:
                if isinstance(args[key], list):
                    args[key].append(val)
                else:
                    args[key] = [args[key], val]
            else:
                args[key] = val
        else:
            i += 1
    return command, args


def _旧名停用(argv: list[str]) -> int | None:
    """批三撤名：在 _parse_cli 之前以 argv[0] 为旧命令名、argv[1] 为非旗标子命令查旧名停用表；命中返回停用码 2。"""
    if not argv:
        return None
    command = str(argv[0])
    sub = str(argv[1]) if len(argv) > 1 and not str(argv[1]).startswith("--") else ""
    try:
        import 薄封装
    except Exception:
        return None
    return 薄封装.查旧名停用(command, sub)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    stop = _旧名停用(argv)
    if stop is not None:
        return stop
    command, args = _parse_cli(argv)
    if not command:
        print("用法：命令入口.py <命令> --任务根 <路径> [--角色 角色] [--会话 会话] [参数...]")
        return 2
    root = str(args.pop("任务根", "") or "")
    if not root:
        print(json.dumps(_out(结论="停下报错", 原因码="状态组合非法", 说明="缺 --任务根"), ensure_ascii=False))
        return 2
    role = str(args.pop("角色", "主笔") or "主笔")
    sess = str(args.pop("会话", "") or "")
    proc = str(args.pop("进程", "") or "")
    mach = str(args.pop("机器", "") or "")
    cid = args.pop("命令编号", None)
    idem = args.pop("幂等键", None)
    exp = args.pop("期望序号", None)
    now = args.pop("现在", None)
    try:
        exp = int(exp) if str(exp).strip() else None
    except Exception:
        exp = None
    res = 执行(root, command, args, 角色=role, 会话=sess, 进程=proc, 机器=mach,
               命令编号=str(cid) if cid else None, 幂等键=str(idem) if idem else None,
               期望序号=exp, 现在=str(now) if now else None)
    print(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=False))
    if res.get("结论") in ("成功", "通过", "可停", "放行", "发现异常", "不可停", "建议转待裁定"):
        return 0
    if res.get("结论") == "停下报错":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
