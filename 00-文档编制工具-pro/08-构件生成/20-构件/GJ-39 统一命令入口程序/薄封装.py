#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""现有命令薄封装（GJ-39 批五）：按任务根自动分派，已切换任务根转发新核，未切换任务根行为不变。

批三撤名后：原转发新核命令 16 条与只读映射 28 条共 44 条旧子命令，加 取证发布、证据查询 两命令名共 46 个旧名移入旧名停用表；
余保留薄封装 115 条。旧名调用按 原因码 旧名已停用 拒绝，返回替代命令与下一步命令，退出码 2，不写事件。
- 入口预分派(command, argv)：先查旧名停用表，命中即拒；未命中时已切换任务根先拍旧状态文件快照并返回 None，
  由老实现照旧运行；未切换或无法定位任务根时返回 None，由老实现照旧运行。
- 后登记(command, argv, rc)：已切换根上保留薄封装子命令运行后记调用台账，并在命令行给出产出指纹且
  事件目标为五查登记时经命令入口登记。
- 批一封装、改版封装保留为旧根影子开关 DOC_TOOL_SHADOW=1 下的批一接点，供旧任务根影子对账使用。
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
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序",
           "GJ-42 旧状态导入器与切换适配程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import canonical_bytes, load_json, sha256_hex, sha256_text  # noqa: E402
from 事件日志 import read_valid, task_root_id_of  # noqa: E402
from 状态投影 import project  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
CTRL_KEYS = {"角色", "会话", "进程", "机器", "命令编号", "幂等键", "期望序号", "任务根", "现在", "nonce",
             "参数哈希", "确认人编号", "作者会话", "项编号"}

# 批三撤名旧名停用表 46 条：由 169 条去向表 44 条退场子命令加 取证发布、证据查询 两命令名派生，见 旧名停用表.json
_STOP_FILE = _HERE / "旧名停用表.json"
_STOP: dict | None = None


def load_stop_table() -> dict:
    """读旧名停用表，键为 (旧命令名, 旧子命令)，两命令名行的旧子命令为空串。"""
    global _STOP
    if _STOP is None:
        d = load_json(_STOP_FILE)
        if not isinstance(d, dict) or not isinstance(d.get("行"), list):
            raise RuntimeError("旧名停用表读不了")
        _STOP = {(str(r.get("旧命令名", "")), str(r.get("旧子命令", "") or "")): r for r in d["行"]}
    return _STOP


def 停用结果(command: str, sub: str, row: dict) -> dict:
    """旧名停用拒绝的统一返回：结论拒绝、原因码 旧名已停用、替代命令、下一步命令、原旧名。"""
    old = "%s %s" % (command, sub) if sub else command
    return {
        "命令编号": "", "前事件序号": 0, "后事件序号": 0,
        "结论": "拒绝", "原因码": str(row.get("原因码", "旧名已停用")), "待裁定编号": "",
        "下一步命令": str(row.get("下一步命令", "")), "替代命令": str(row.get("替代命令", "")),
        "原旧名": old, "说明": "旧名「%s」已停用，请改用「%s」。" % (old, row.get("替代命令", "")),
    }


def 查旧名停用(command: str, sub: str = "") -> int | None:
    """按旧命令名与旧子命令查旧名停用表；命中打印停用结果并返回 2，未命中返回 None。"""
    row = load_stop_table().get((str(command), str(sub or "")))
    if row is None:
        return None
    print(json.dumps(停用结果(str(command), str(sub or ""), row), ensure_ascii=False))
    return 2


def 停用检查(command: str, argv: list[str]) -> int | None:
    """旧入口脚本查停用表：固定命令名加 argv[0] 为旧子命令；命中返回 2，未命中返回 None。"""
    if not argv:
        return None
    return 查旧名停用(command, str(argv[0]))


PROTECTED_FORWARD = {"交接", "暂停", "重开任务", "重开一步", "确认签署", "停点答复", "迁移规则"}
READONLY_OK = {"成功", "通过", "放行", "可停", "可停", ""}
CTRL_KEYS_OLD = CTRL_KEYS
_PRE_STATE: dict = {}
_OLD_SNAPSHOT_FILES = ("批次状态.json", "工作项状态.json", "步骤进度.json", "入口文件.md", "开工记录.json",
                       "指南执行.json", "审查台账.jsonl", "子代理台账.jsonl", "五查运行台账.jsonl", "取证事件.jsonl",
                       "快照索引.jsonl", "文档登记.jsonl", "提交历史.jsonl", "发布回执.jsonl", "确认事件.jsonl",
                       "停点台账.jsonl", "红牌台账.jsonl", "提示词事件.jsonl", "依赖登记.jsonl", "开关台账.jsonl")
_OLD_SNAPSHOT_DIRS = ("90-停点清单", "读据快照", "快照", "过程末审核", "1", "2", "3", "4", "5", "6", "7")
READONLY_MAP_OLD = {"查看": "看状态", "刷新入口": "重建视图", "收口": "收口判定", "审计": "对账"}
UNWIRED_OLD = ("覆盖", "提交", "确认", "答复", "依据")
KEEP_AS_IS_OLD = ("聚焦", "设置", "例外", "偏差", "快照", "并稿", "拟案", "申请")


# ------------------------------------------------------------------ 基础

def _now() -> str:
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _entry():
    import 命令入口
    return 命令入口


def _switch_module():
    import 切换适配
    return 切换适配


def _parse(argv: list[str]) -> tuple[dict, list[str]]:
    args: dict = {}
    pos: list[str] = []
    i = 0
    while i < len(argv):
        tok = str(argv[i])
        if tok.startswith("--"):
            if "=" in tok:
                k, v = tok[2:].split("=", 1)
                args[k] = v
                i += 1
            else:
                key = tok[2:]
                if i + 1 < len(argv) and not str(argv[i + 1]).startswith("--"):
                    args[key] = argv[i + 1]
                    i += 2
                else:
                    args[key] = True
                    i += 1
        else:
            pos.append(tok)
            i += 1
    return args, pos


def _root_of(args: dict, pos: list[str]) -> Path | None:
    cands = [args.get("task-root"), args.get("root"), args.get("任务根"), args.get("root-dir")]
    cands += [p for p in pos]
    for c in cands:
        if not c or c is True:
            continue
        p = Path(str(c))
        if not p.is_absolute():
            p = (Path.cwd() / p)
        try:
            cur = p if p.is_dir() else p.parent
            for anc in [cur] + list(cur.parents):
                if (anc / "事件日志.jsonl").is_file() or (anc / "批次状态.json").is_file():
                    return anc.resolve()
                if anc == p:
                    break
        except OSError:
            continue
    return None


def _core_state(root: Path):
    events, _tail = read_valid(root)
    trid = task_root_id_of(events) or ("TR-" + sha256_text(str(root.resolve()))[:8])
    rule = None
    for ev in events:
        if ev.get("type") == "开工" and isinstance((ev.get("payload") or {}).get("规则表快照"), dict):
            rule = ev["payload"]["规则表快照"]
    state = project(events, task_root_id=trid, rule_version=str((rule or {}).get("规则表版本", "")), 规则表=rule)
    return events, state, trid


def _owner(state: dict, args: dict | None = None) -> str:
    args = args or {}
    sess = str((state.get("占用") or {}).get("会话", "") or "")
    if sess:
        return sess
    wi = state.get("工作项") or {}
    conf = str((wi.get("确认人") or {}).get("确认人编号", "") or "")
    return str(args.get("session") or args.get("会话") or conf or "会话-01")


def _confirmer(args: dict) -> str:
    return str(args.get("确认人编号") or os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"))


def _realname(args: dict, confirmer: str) -> str:
    return str(args.get("确认人实名") or os.environ.get("DOC_SHADOW_CONFIRMER_NAME", "张三") or confirmer)


def _record_call(root: Path, rec: dict) -> None:
    try:
        with open(root / "调用台账.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except OSError:
        pass


def _emit(result: dict) -> int:
    print(json.dumps(result, ensure_ascii=False))
    concl = str(result.get("结论", ""))
    if result.get("成功") is True:
        return 0
    return 0 if concl in READONLY_OK else 1


# ------------------------------------------------------------------ 受保护通道转发

def _call_protected(root: Path, command: str, params: dict, *, item_id: str = "",
                    target_fp: str | None = None) -> tuple[dict, dict]:
    entry = _entry()
    events, state, _trid = _core_state(root)
    head = str(state.get("头哈希", ""))
    cid = "SHD-%s-%s" % (command, secrets.token_hex(4))
    ph = sha256_hex(canonical_bytes({k: v for k, v in params.items() if k not in CTRL_KEYS}))
    fp = head if target_fp is None else target_fp
    r1 = entry.执行(root, "签发确认卡", {
        "项编号": item_id, "目标命令编号": command, "确认人编号": params.get("确认人编号", ""),
        "命令编号": cid, "参数规范化哈希": ph, "期望序号": len(events) + 1, "目标指纹": fp, "动作": "签发",
    }, 角色="确认通道", 会话="确认通道")
    if r1.get("结论") != "成功":
        return r1, {"步骤": "签发确认卡"}
    nonce = str((r1.get("交付") or {}).get("nonce", ""))
    p = dict(params)
    p.update({"nonce": nonce, "参数哈希": ph, "目标指纹": fp, "作者会话": params.get("作者会话", "")})
    r2 = entry.执行(root, command, p, 角色="确认人", 会话="确认人-01", 命令编号=cid)
    return r2, {"步骤": command, "签发事件": r1.get("后事件序号"), "执行事件": r2.get("后事件序号")}


def _find_open(state: dict, gtype: str) -> list[dict]:
    wi = state.get("工作项") or {}
    out = [dict(x) for x in (wi.get("门禁项") or {}).values()
           if x.get("状态") == "待处理" and x.get("门禁类型") == gtype]
    return sorted(out, key=lambda x: str(x.get("项编号")))


# ------------------------------------------------------------------ 转发实现

def _forward(root: Path, command: str, sub: str, args: dict) -> dict:
    entry = _entry()
    events, state, trid = _core_state(root)
    owner = _owner(state, args)
    confirmer = _confirmer(args)

    if command == "批次管理" and sub == "备料":
        return entry.执行(root, "备料", {"清单版本": str(args.get("清单版本", "v1") or "v1"),
                                      "规则表版本": str(args.get("规则表版本", "") or "")},
                          角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "开工":
        p = {
            "任务根编号": trid, "工作项编号": str(args.get("工作项编号", "W-1") or "W-1"),
            "确认人编号": confirmer, "确认人实名": _realname(args, confirmer),
            "确认人凭据摘要": str(args.get("确认人凭据摘要") or ("cred-" + confirmer)),
            "质量等级": str(args.get("质量等级", "良好") or "良好"),
            "步骤清单": args.get("步骤清单") if isinstance(args.get("步骤清单"), list) else ["1", "2", "3", "4", "5", "6", "7"],
            "停点清单": args.get("停点清单") if isinstance(args.get("停点清单"), list) else [],
            "会话编号": str(args.get("会话编号") or owner), "批次": str(args.get("批次", "B-01") or "B-01"),
        }
        return entry.执行(root, "开工", p, 角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "发卡":
        wi = state.get("工作项") or {}
        step = str(args.get("步号") or args.get("step") or wi.get("当前步", "1") or "1")
        card = str(args.get("卡指纹") or sha256_text("卡-" + step + "-" + _now())[:16])
        return entry.执行(root, "发卡", {"步号": step, "卡指纹": card}, 角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "释放":
        if args.get("释放任务") or args.get("task") == "释放任务":
            r, meta = _call_protected(root, "释放任务", {"确认人编号": confirmer,
                                                      "缘由": str(args.get("reason") or args.get("缘由") or "释放任务")})
            r.setdefault("受保护转发", meta)
            return r
        return entry.执行(root, "释放占用", {}, 角色="写者会话", 会话=owner)
    if command == "批次管理" and sub == "交接":
        r, meta = _call_protected(root, "交接", {"确认人编号": confirmer,
                                              "新会话": str(args.get("new-session") or args.get("新会话") or ""),
                                              "依据": str(args.get("reason") or args.get("依据") or "")})
        r.setdefault("受保护转发", meta)
        return r
    if command == "批次管理" and sub == "关闭":
        return entry.执行(root, "关闭", {"缘由": str(args.get("reason") or args.get("缘由") or "收口关闭")},
                          角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "暂停":
        r, meta = _call_protected(root, "暂停", {"确认人编号": confirmer,
                                              "缘由": str(args.get("reason") or args.get("缘由") or "暂停")})
        r.setdefault("受保护转发", meta)
        return r
    if command == "批次管理" and sub == "重开":
        step = str(args.get("step") or args.get("目标步") or "")
        if step:
            wi = state.get("工作项") or {}
            r, meta = _call_protected(root, "重开一步", {
                "确认人编号": confirmer, "工作项编号": str(args.get("工作项编号") or wi.get("工作项编号") or "W-01"),
                "目标步": step, "缘由": str(args.get("reason") or args.get("缘由") or "重开一步")})
        else:
            r, meta = _call_protected(root, "重开任务", {
                "确认人编号": confirmer, "目标步骤相位": "未开工",
                "缘由": str(args.get("reason") or args.get("缘由") or "重开任务")})
        r.setdefault("受保护转发", meta)
        return r
    if command == "批次管理" and sub == "覆盖":
        wi = state.get("工作项") or {}
        vers = wi.get("版本") or []
        out_id = str(args.get("产出编号") or (vers[-1].get("产出编号") if vers else "") or "AF-1")
        path = str(args.get("path") or args.get("路径") or "")
        p = {"产出编号": out_id, "路径": path, "新内容指纹": str(args.get("新内容指纹", "") or ""),
             "版本号": str(args.get("版本号", "") or ""), "指纹规则版本": int(args.get("指纹规则版本", 1) or 1)}
        if args.get("待裁定编号"):
            p["待裁定编号"] = str(args.get("待裁定编号"))
        return entry.执行(root, "覆盖", p, 角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "依据":
        p = {"read_id": str(args.get("read_id", "") or ""),
             "文件路径": str(args.get("文件路径") or args.get("path") or ""),
             "行段": str(args.get("行段", "全文") or "全文"),
             "引句指纹": str(args.get("引句指纹", "") or ""),
             "原件路径": str(args.get("原件路径", "") or "")}
        return entry.执行(root, "登记读据", p, 角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "提交":
        p = {"产出编号": str(args.get("产出编号", "") or ""),
             "文件路径": str(args.get("文件路径") or args.get("path") or ""),
             "版本号": str(args.get("版本号", "") or ""), "内容指纹": str(args.get("内容指纹", "") or ""),
             "包哈希": str(args.get("包哈希", "") or "")}
        return entry.执行(root, "提交", p, 角色="主笔", 会话=owner)
    if command == "批次管理" and sub == "确认":
        items = _find_open(state, "确认")
        item = None
        want = str(args.get("确认项编号") or args.get("项编号") or "")
        for it in items:
            if not want or str(it.get("项编号")) == want:
                item = it
                break
        if item is None:
            return {"结论": "拒绝", "原因码": "确认项不存在", "说明": "无待处理确认项可签署"}
        kind = str(item.get("确认种类", "") or "")
        p = {"确认项编号": str(item.get("项编号")), "确认种类": kind,
             "所审版本指纹": str(item.get("所审版本指纹", "") or ""), "确认人编号": confirmer,
             "答复": str(args.get("答复") or args.get("answer") or "同意"),
             "答复正文": str(args.get("答复正文", "") or ""), "批准范围": str(args.get("批准范围", "本次确认") or "本次确认"),
             "专有栏": args.get("专有栏") if isinstance(args.get("专有栏"), dict) else {}}
        r, meta = _call_protected(root, "确认签署", p, item_id=str(item.get("项编号")),
                                  target_fp=str(item.get("所审版本指纹", "") or ""))
        r.setdefault("受保护转发", meta)
        if r.get("结论") == "成功" and kind == "import_switch" and p["答复"] == "同意":
            try:
                _switch_module().记切换确认已签(root, 确认事件编号="", 时刻=_now())
            except Exception:
                pass
        return r
    if command == "批次管理" and sub == "答复":
        items = _find_open(state, "停点等待")
        item = None
        want = str(args.get("停点项编号") or args.get("项编号") or "")
        for it in items:
            if not want or str(it.get("项编号")) == want:
                item = it
                break
        if item is None:
            return {"结论": "拒绝", "原因码": "停点项不存在", "说明": "无待处理停点项可答复"}
        card_fp = str(item.get("停点卡指纹") or item.get("卡指纹") or "")
        p = {"停点项编号": str(item.get("项编号")), "停点编号": str(item.get("停点编号") or ""),
             "停点卡指纹": card_fp, "确认人编号": confirmer,
             "答复": str(args.get("答复") or args.get("answer") or "签"),
             "答复正文": str(args.get("答复正文", "") or ""), "批准范围": str(args.get("批准范围", "本次停点") or "本次停点")}
        r, meta = _call_protected(root, "停点答复", p, item_id=str(item.get("项编号")), target_fp=card_fp)
        r.setdefault("受保护转发", meta)
        return r
    if command == "收口维护" and sub == "改版":
        rules = str(args.get("rules") or args.get("规则文件") or "")
        files = [x.strip() for x in rules.replace(",", " ").replace("、", " ").split() if x.strip()]
        hashes = []
        for f in files:
            pth = Path(f)
            pth = pth if pth.is_absolute() else (Path.cwd() / pth)
            if pth.is_file():
                hashes.append(sha256_hex(pth.read_bytes()))
        src_hash = sha256_text("|".join(hashes)) if hashes else sha256_text(rules)
        new_v = "RT-" + src_hash[:12]
        r, meta = _call_protected(root, "迁移规则", {
            "确认人编号": confirmer, "新规则表版本": new_v, "来源哈希": src_hash,
            "质量等级": str(args.get("质量等级", "良好") or "良好")})
        r.setdefault("受保护转发", meta)
        return r
    if command == "发布代理" and sub in ("正本", "发布记录"):
        p = {"产出编号": str(args.get("产出编号", "") or ""),
             "文件路径": str(args.get("文件路径") or args.get("path") or ""),
             "版本号": str(args.get("版本号", "") or ""), "内容指纹": str(args.get("内容指纹", "") or ""),
             "包哈希": str(args.get("包哈希", "") or "")}
        return entry.执行(root, "发布", p, 角色="发布代理", 会话="发布代理")
    return {"结论": "停下报错", "原因码": "状态组合非法", "说明": "薄封装未定义的转发：%s %s" % (command, sub)}


# ------------------------------------------------------------------ 入口预分派与后登记

def _alias_hint(command: str, sub: str, target: str) -> None:
    """别名期替代命令提示，写标准错误，不扰标准输出机器可读结果。"""
    print("别名期提示：旧名「%s %s」请改用「%s」。" % (command, sub, target.replace("|", "或")),
          file=sys.stderr)


def 入口预分派(command: str, argv: list[str]) -> int | None:
    """旧入口预分派：先查旧名停用表，命中按 旧名已停用 拒绝并返回退出码 2；
    未命中时已切换任务根先拍旧状态文件快照并返回 None，由老实现照旧运行；未切换或无法定位任务根返回 None。
    """
    stop = 停用检查(command, argv)
    if stop is not None:
        return stop
    if not argv:
        return None
    sub = str(argv[0])
    args, pos = _parse([str(x) for x in argv[1:]])
    root = _root_of(args, pos)
    if root is None:
        return None
    sw = _switch_module()
    if sw.归属(root) != "已切换":
        return None
    # 保留薄封装：已切换根先拍旧状态文件快照，原实现运行后由后登记还原被写的旧状态文件
    snap = {}
    for name in _OLD_SNAPSHOT_FILES:
        f = root / name
        if f.is_file():
            try:
                snap[name] = f.read_bytes()
            except OSError:
                pass
    for d in _OLD_SNAPSHOT_DIRS:
        dp = root / d
        if dp.is_dir():
            try:
                for f in sorted(dp.rglob("*")):
                    if f.is_file():
                        snap[str(f.relative_to(root)).replace("\\", "/")] = f.read_bytes()
            except OSError:
                pass
    _PRE_STATE[(str(root), command, sub)] = snap
    return None


def 后登记(command: str, argv: list[str], rc: int) -> int:
    """已切换任务根上保留薄封装子命令运行后记调用台账；给出产出指纹且事件目标为五查登记时经命令入口登记。"""
    if not argv:
        return rc
    sub = str(argv[0])
    args, pos = _parse([str(x) for x in argv[1:]])
    root = _root_of(args, pos)
    if root is None:
        return rc
    try:
        sw = _switch_module()
        if sw.归属(root) != "已切换":
            return rc
    except Exception:
        return rc
    rec = {"时刻": _now(), "命令": command, "子命令": sub, "任务根": str(root), "核心": "新核",
           "处置": "保留薄封装", "退出码": rc}
    snap = _PRE_STATE.pop((str(root), command, sub), None)
    if snap is not None:
        changed = []
        for name, old_bytes in snap.items():
            f = root / name
            try:
                cur_bytes = f.read_bytes() if f.is_file() else None
            except OSError:
                cur_bytes = None
            if cur_bytes != old_bytes:
                changed.append(name)
                try:
                    f.write_bytes(old_bytes)
                except OSError:
                    pass
        rec["旧状态文件还原"] = changed
        rec["旧状态文件只读"] = True
        new_created = []
        cands = list(_OLD_SNAPSHOT_FILES)
        for d in _OLD_SNAPSHOT_DIRS:
            dp = root / d
            if dp.is_dir():
                try:
                    for f in sorted(dp.rglob("*")):
                        if f.is_file():
                            cands.append(str(f.relative_to(root)).replace("\\", "/"))
                except OSError:
                    pass
        for name in cands:
            if name in snap:
                continue
            f = root / name
            if f.is_file():
                try:
                    f.unlink()
                    new_created.append(name)
                except OSError:
                    pass
        rec["新增旧状态文件清理"] = new_created
    if args.get("产出指纹") and command in ("五查总跑", "证据核对", "结构核对", "形式扫描", "类型绑定", "集成核对"):
        try:
            fp = str(args.get("产出指纹"))
            r = _entry().执行(root, "五查登记", {
                "产出指纹": fp, "指纹规则版本": 1,
                "检查项读数": {"命令": command, "子命令": sub, "退出码": rc},
                "结论": "通过" if rc == 0 else "不通过"},
                角色="主笔", 会话=_owner({}, args))
            rec["事件目标"] = "五查登记"
            rec["登记结论"] = r.get("结论")
            rec["登记原因码"] = r.get("原因码", "")
        except Exception as exc:
            rec["登记结论"] = "异常"
            rec["登记原因码"] = repr(exc)
    else:
        rec["事件目标"] = "无事件或按对照表由原实现承载"
    _record_call(root, rec)
    return rc


# ------------------------------------------------------------------ 批一影子接点（旧根）

def 影子启用() -> bool:
    return str(os.environ.get("DOC_TOOL_SHADOW", "")).strip() in ("1", "true", "on", "是的")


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
    clean = {k: v for k, v in params.items() if k not in CTRL_KEYS_OLD}
    return sha256_hex(canonical_bytes(clean))


def _call_protected_shadow(root: Path, command: str, params: dict) -> dict:
    """受保护通道命令的影子转发：先由确认通道签发确认卡，再由确认人经受保护段执行命令。"""
    entry = _entry()
    events, state = _rule_state(root)
    M = len(events)
    head = state.get("头哈希", "")
    confirmer = os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01")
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
        "确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"),
        "确认人凭据摘要": sha256_text("凭据-" + os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"))[:16],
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
        args, pos = _parse([str(x) for x in argv[1:]])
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
        elif sub in READONLY_MAP_OLD:
            entry = _entry()
            st = load_json(root / "批次状态.json", {}) or {}
            owner = str((st.get("owner") or {}).get("session_id", "") or "")
            r = entry.执行(root, READONLY_MAP_OLD[sub], {}, 角色="主笔", 会话=owner)
            rec.update({"影子处置": "只读映射", "新核命令": READONLY_MAP_OLD[sub], "结论": r.get("结论"),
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
                        **_call_protected_shadow(root, "暂停", {"确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"),
                                                               "缘由": str(args.get("reason", ""))})})
        elif sub == "释放":
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected_shadow(root, "释放任务", {"确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"),
                                                                   "缘由": str(args.get("reason", ""))})})
        elif sub == "交接":
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected_shadow(root, "交接", {"确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"),
                                                              "新会话": str(args.get("new-session", "")),
                                                              "依据": str(args.get("reason", ""))})})
        elif sub == "重开":
            st = load_json(root / "批次状态.json", {}) or {}
            rec.update({"影子处置": "转发（受保护通道）",
                        **_call_protected_shadow(root, "重开一步", {"确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"),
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
        elif sub in UNWIRED_OLD:
            rec.update({"影子处置": "未接", "说明": "批一影子对账序列未接该子命令的转发"})
        elif sub in KEEP_AS_IS_OLD:
            rec.update({"影子处置": "保留薄封装", "说明": "原实现不改"})
        else:
            rec.update({"影子处置": "保留薄封装", "说明": "原实现不改"})
        with open(root / "调用台账.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception as exc:  # 影子异常不改老命令结果
        try:
            args2, _ = _parse([str(x) for x in argv[1:]])
            root = Path(str(args2.get("task-root") or args2.get("root") or ""))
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
        args, _pos = _parse([str(x) for x in argv[1:]])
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
            rec.update(_call_protected_shadow(root, "迁移规则", {
                "确认人编号": os.environ.get("DOC_SHADOW_CONFIRMER_ID", "U-01"), "新规则表版本": new_v,
                "来源哈希": src_hash, "质量等级": str(args.get("质量等级", "良好") or "良好"),
            }))
        else:
            rec = {"时刻": _now(), "子命令": "改版", "退出码": rc, "影子处置": "旧命令未成功，不写影子"}
        with open(root / "调用台账.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception:
        pass
    return rc
