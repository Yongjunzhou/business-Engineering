#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""现有命令薄封装（GJ-39 批一接点）：老命令保留原实现与退出码，内部经新核命令入口追加影子事件。

影子期规则按批一拟案 §3.5：先完成老命令原校验与业务，再经新核命令入口追加对应事件；
新核追加失败不改老命令对外结果与退出码，失败记影子异常清单；调用次数记入任务根 调用台账.jsonl（派生件）。
仅当环境变量 DOC_TOOL_SHADOW=1 时启用；转发新核命令的子命令按批零产出件 01 对照表映射。
"""

from __future__ import annotations

import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import canonical_bytes, load_json, sha256_hex, sha256_text  # noqa: E402
from 事件日志 import read_valid, task_root_id_of  # noqa: E402
from 状态投影 import project  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
READONLY_MAP = {"查看": "看状态", "刷新入口": "重建视图", "收口": "收口判定", "审计": "对账"}
UNWIRED = ("覆盖", "提交", "确认", "答复", "依据")
KEEP_AS_IS = ("聚焦", "设置", "例外", "偏差", "快照", "并稿", "拟案", "申请")
CTRL_KEYS = {"角色", "会话", "进程", "机器", "命令编号", "幂等键", "期望序号", "任务根", "现在", "nonce",
             "参数哈希", "确认人编号", "作者会话", "项编号"}


def 影子启用() -> bool:
    return str(os.environ.get("DOC_TOOL_SHADOW", "")).strip() in ("1", "true", "on", "是的")


def _now() -> str:
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _parse_argv(argv: list[str]) -> dict:
    args: dict = {}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--"):
            key = tok[2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                args[key] = argv[i + 1]
                i += 2
            else:
                args[key] = True
                i += 1
        else:
            i += 1
    return args


def _entry():
    import 命令入口
    return 命令入口


def _confirmer() -> str:
    return os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01")


def _cred() -> str:
    return sha256_text("凭据-" + _confirmer())[:16]


def _rule_state(root: Path):
    events, _tail = read_valid(root)
    trid = task_root_id_of(events) or ("TR-" + sha256_text(str(root.resolve()))[:8])
    rule = None
    for ev in events:
        if ev.get("type") == "开工" and isinstance((ev.get("payload") or {}).get("规则表快照"), dict):
            rule = ev["payload"]["规则表快照"]
    state = project(events, task_root_id=trid, rule_version=str((rule or {}).get("规则表版本", "")), 规则表=rule)
    return events, state


def _own_hash(params: dict) -> str:
    clean = {k: v for k, v in params.items() if k not in CTRL_KEYS}
    return sha256_hex(canonical_bytes(clean))


def _call_protected(root: Path, command: str, params: dict) -> dict:
    """受保护通道命令的影子转发：先由确认通道签发确认卡，再由确认人经受保护段执行命令。"""
    entry = _entry()
    events, state = _rule_state(root)
    M = len(events)
    head = state.get("头哈希", "")
    confirmer = _confirmer()
    cid = "SHD-%s-%s" % (command, secrets.token_hex(4))
    ph = _own_hash(params)
    r1 = entry.执行(root, "签发确认卡", {
        "项编号": "", "目标命令编号": command, "确认人编号": confirmer, "命令编号": cid,
        "参数规范化哈希": ph, "期望序号": M + 1, "目标指纹": head, "动作": "签发",
    }, 角色="确认通道", 会话="确认通道")
    if r1.get("结论") != "成功":
        return {"影子步骤": "签发确认卡", "结论": r1.get("结论"), "原因码": r1.get("原因码", ""),
                "说明": r1.get("说明", "")}
    nonce = str((r1.get("交付") or {}).get("nonce", ""))
    p = dict(params)
    p.update({"nonce": nonce, "参数哈希": ph, "目标指纹": head})
    r2 = entry.执行(root, command, p, 角色="确认人", 命令编号=cid)
    return {"影子步骤": command, "结论": r2.get("结论"), "原因码": r2.get("原因码", ""),
            "说明": r2.get("说明", ""), "后事件序号": r2.get("后事件序号")}


def _shadow_开工(root: Path, args: dict) -> dict:
    entry = _entry()
    st = load_json(root / "批次状态.json", {}) or {}
    owner = str((st.get("owner") or {}).get("session_id", "") or "")
    trid = os.environ.get("DOC_SHADOW_TRID") or ("TR-" + sha256_text(root.resolve().as_posix())[:8])
    p = {
        "任务根编号": trid, "工作项编号": str(st.get("work_item", "") or ""),
        "确认人编号": _confirmer(), "确认人凭据摘要": _cred(),
        "质量等级": str(st.get("grade", "良好") or "良好"),
        "停点清单": list(st.get("stop_set") or []),
        "步骤清单": ["1", "2", "3", "4", "5", "6", "7"],
        "会话编号": owner, "批次": str(st.get("batch", "B-01") or "B-01"),
    }
    r = entry.执行(root, "开工", p, 角色="主笔", 会话=owner)
    rec = {"影子处置": "转发", "影子步骤": "开工", "结论": r.get("结论"), "原因码": r.get("原因码", ""),
           "说明": r.get("说明", "")}
    if r.get("结论") == "成功" and str(st.get("phase", "")) == "待读依据":
        step = str(st.get("current_step", "1") or "1")
        card_fp = sha256_text("卡-" + step + "-" + str(st.get("exec_hash", "")))[:16]
        r2 = entry.执行(root, "发卡", {"步号": step, "卡指纹": card_fp}, 角色="主笔", 会话=owner)
        rec["发卡结论"] = r2.get("结论")
        rec["发卡原因码"] = r2.get("原因码", "")
    return rec


def _shadow_发卡(root: Path, args: dict) -> dict:
    entry = _entry()
    events, state = _rule_state(root)
    wi = state.get("工作项") or {}
    st = load_json(root / "批次状态.json", {}) or {}
    owner = str((st.get("owner") or {}).get("session_id", "") or "")
    if wi.get("步骤相位") != "未开工":
        return {"影子处置": "转发", "影子步骤": "发卡", "结论": "跳过", "原因码": "状态组合非法",
                "说明": "新核步骤相位非未开工，影子跳过"}
    step = str(st.get("current_step", wi.get("当前步", "1")) or "1")
    r = entry.执行(root, "发卡", {"步号": step, "卡指纹": sha256_text("卡-" + step + "-" + _now())[:16]},
                   角色="主笔", 会话=owner)
    return {"影子处置": "转发", "影子步骤": "发卡", "结论": r.get("结论"), "原因码": r.get("原因码", ""),
            "说明": r.get("说明", "")}


def 批一封装(argv: list[str], rc: int) -> int:
    """由老命令入口在 run_command 之后调用；任何影子异常不改 rc。"""
    if not 影子启用():
        return rc
    if not argv:
        return rc
    sub = str(argv[0])
    try:
        args = _parse_argv(argv[1:])
        root_s = str(args.get("task-root") or args.get("root") or "")
        if not root_s and sub == "审计" and len(argv) > 1 and not str(argv[1]).startswith("--"):
            root_s = str(argv[1])
        if not root_s:
            return rc
        root = Path(root_s)
        if not root.is_absolute():
            root = (Path.cwd() / root).resolve()
        if not root.is_dir():
            return rc
        rec: dict = {"时刻": _now(), "子命令": sub, "退出码": rc}
        if rc != 0:
            rec.update({"影子处置": "旧命令未成功，不写影子"})
        elif sub in READONLY_MAP:
            entry = _entry()
            st = load_json(root / "批次状态.json", {}) or {}
            owner = str((st.get("owner") or {}).get("session_id", "") or "")
            r = entry.执行(root, READONLY_MAP[sub], {}, 角色="主笔", 会话=owner)
            rec.update({"影子处置": "只读映射", "新核命令": READONLY_MAP[sub], "结论": r.get("结论"),
                        "原因码": r.get("原因码", "")})
            if sub == "审计":
                res = r.get("结果") or {}
                rec["差异条数"] = res.get("差异条数")
                rec["比对维度数"] = len(res.get("比对维度") or [])
                rec["单路项数"] = len(res.get("单路项") or [])
        elif sub == "开工":
            rec.update(_shadow_开工(root, args))
        elif sub == "发卡":
            rec.update(_shadow_发卡(root, args))
        elif sub == "备料":
            entry = _entry()
            r = entry.执行(root, "备料", {"清单版本": str(args.get("清单版本", "v1")), "规则表版本": ""},
                           角色="主笔", 会话="")
            rec.update({"影子处置": "转发", "影子步骤": "备料", "结论": r.get("结论"), "原因码": r.get("原因码", "")})
        elif sub == "暂停":
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected(root, "暂停", {"确认人编号": _confirmer(), "缘由": str(args.get("reason", ""))})})
        elif sub == "释放":
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected(root, "释放任务", {"确认人编号": _confirmer(), "缘由": str(args.get("reason", ""))})})
        elif sub == "交接":
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected(root, "交接", {"确认人编号": _confirmer(), "新会话": str(args.get("new-session", "")),
                                                        "依据": str(args.get("reason", ""))})})
        elif sub == "重开":
            st = load_json(root / "批次状态.json", {}) or {}
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected(root, "重开一步", {"确认人编号": _confirmer(),
                                                            "工作项编号": str(st.get("work_item", "")),
                                                            "目标步": str(args.get("step", "")),
                                                            "缘由": str(args.get("reason", ""))})})
        elif sub == "关闭":
            entry = _entry()
            st = load_json(root / "批次状态.json", {}) or {}
            owner = str((st.get("owner") or {}).get("session_id", "") or "")
            r = entry.执行(root, "关闭", {"缘由": str(args.get("reason", "收口关闭"))}, 角色="主笔", 会话=owner)
            rec.update({"影子处置": "转发", "影子步骤": "关闭", "结论": r.get("结论"), "原因码": r.get("原因码", ""),
                        "说明": r.get("说明", "")})
        elif sub in UNWIRED:
            rec.update({"影子处置": "未接", "说明": "批一影子对账序列未接该子命令的转发"})
        elif sub in KEEP_AS_IS:
            rec.update({"影子处置": "保留薄封装", "说明": "原实现不改"})
        else:
            rec.update({"影子处置": "保留薄封装", "说明": "原实现不改"})
        with open(root / "调用台账.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception as exc:  # 影子异常不改老命令结果
        try:
            root = Path(str(_parse_argv(argv[1:]).get("task-root") or _parse_argv(argv[1:]).get("root") or ""))
            if str(root) and root.is_dir():
                with open(root / "影子异常.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"时刻": _now(), "子命令": sub, "异常": repr(exc)}, ensure_ascii=False) + "\n")
        except Exception:
            pass
    return rc


def 改版封装(argv: list[str], rc: int) -> int:
    """收口维护「改版」的影子转发：旧路五步照旧，另经新核命令入口追加规则迁移事件。"""
    if not 影子启用():
        return rc
    if not argv or str(argv[0]) != "改版":
        return rc
    try:
        args = _parse_argv(argv[1:])
        root_s = str(args.get("task-root") or "")
        if not root_s:
            return rc
        root = Path(root_s)
        if not root.is_absolute():
            root = (Path.cwd() / root).resolve()
        rules = str(args.get("rules", "") or "")
        files = [x.strip() for x in rules.replace(",", " ").replace("、", " ").split() if x.strip()]
        hashes = []
        for f in files:
            p = Path(f)
            p = p if p.is_absolute() else (Path.cwd() / p)
            if p.is_file():
                hashes.append(sha256_hex(p.read_bytes()))
        src_hash = sha256_text("|".join(hashes)) if hashes else sha256_text(rules)
        new_v = "RT-" + src_hash[:12]
        if rc == 0:
            rec = {"时刻": _now(), "子命令": "改版", "退出码": rc, "影子处置": "转发（受保护通道）"}
            rec.update(_call_protected(root, "迁移规则", {
                "确认人编号": _confirmer(), "新规则表版本": new_v, "来源哈希": src_hash,
                "质量等级": str(args.get("质量等级", "良好") or "良好"),
            }))
        else:
            rec = {"时刻": _now(), "子命令": "改版", "退出码": rc, "影子处置": "旧命令未成功，不写影子"}
        with open(root / "调用台账.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception:
        pass
    return rc
