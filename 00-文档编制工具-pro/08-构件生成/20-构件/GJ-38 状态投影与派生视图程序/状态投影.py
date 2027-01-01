#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""状态投影与派生视图程序（GJ-38）：事件序列、规则表版本与引擎版本的纯函数投影。

三层状态为步骤相位、门禁项集合与审查轮次；任务态、占用态与版本状态是独立维（04 号 §2）。
状态不回写事件日志，视图只读可整件重建（05 号 §2.3、02 号 §3.9）。
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import ENGINE_VERSION, GENESIS, SCHEMA_VERSION, SER_VER  # noqa: E402

GATE_TYPES = ("停点等待", "确认", "过程末审核", "待裁定", "阻断")


class 投影错误(Exception):
    """投影遇未知事件类型、未知 schema、未知 ser_ver 或状态组合不合法时停下报错。"""

    def __init__(self, 原因码: str, 说明: str = ""):
        super().__init__(原因码)
        self.原因码 = 原因码
        self.说明 = 说明


def 空状态() -> dict:
    return {
        "任务根编号": "",
        "规则表版本": "",
        "引擎版本": ENGINE_VERSION,
        "schema版本": SCHEMA_VERSION,
        "任务态": "空根",
        "占用态": "未占用",
        "占用": {"会话": "", "进程": "", "机器标识": "", "租约到期时刻": ""},
        "工作项": None,
        "停点记录": [],
        "确认记录": [],
        "裁定记录": [],
        "提交记录": [],
        "发布记录": [],
        "版本快照": [],
        "五查记录": [],
        "写入登记": [],
        "拦截记录": [],
        "熔断记录": [],
        "漂移记录": [],
        "修复记录": [],
        "规则迁移记录": [],
        "命令拒绝记录": [],
        "意图记录": [],
        "失败记录": [],
        "卡签发记录": [],
        "导入快照摘要": "",
        "暂停来源": None,
        "最后事件序号": 0,
        "头哈希": GENESIS,
    }


def _新工作项(work_item_id: str) -> dict:
    return {
        "工作项编号": work_item_id,
        "当前步": "1",
        "步骤相位": "未开工",
        "历史相位": {},
        "步骤清单": ["1", "2", "3", "4", "5", "6", "7"],
        "停点清单": [],
        "必读清单": [],
        "必读清单版本": "",
        "所需审查类别": [],
        "质量等级": "",
        "审查闭合": {},
        "裁定闭合": {},
        "追加轮次": {},
        "轮次": [],
        "轮次周期": 0,
        "门禁项": {},
        "版本": [],
        "读据": [],
        "读迹齐": {},
        "依赖": [],
        "子代理": [],
        "确认人": {},
    }


def _wi(state: dict) -> dict:
    if state.get("工作项") is None:
        raise 投影错误("状态组合非法", "尚无工作项")
    return state["工作项"]


def _wi_ensure(state: dict) -> dict:
    """已导入但尚未开工时，门禁项与确认类事件仍须有承载；占位工作项不持有正式步骤相位。"""
    if state.get("工作项") is None:
        wi = _新工作项("")
        wi["步骤相位"] = ""
        wi["占位"] = True
        state["工作项"] = wi
    return state["工作项"]


def _open_gates(state: dict, gate_type: str | None = None, block_source: str | None = None) -> list[dict]:
    wi = state.get("工作项")
    if not wi:
        return []
    out = []
    for item in wi["门禁项"].values():
        if item.get("状态") != "待处理":
            continue
        if gate_type is not None and item.get("门禁类型") != gate_type:
            continue
        if block_source is not None and item.get("来源") != block_source:
            continue
        out.append(item)
    return out


def _close_gate(state: dict, item: dict, event: dict) -> None:
    item["状态"] = "已关闭"
    item["关闭凭据"] = event.get("evt_id") or ("%s-E%s" % (state.get("任务根编号", ""), event.get("seq", "")))
    item["关闭事件序号"] = event.get("seq")
    item["关闭事件类型"] = event.get("type")


def _close_blocks_by_source(state: dict, source: str, event: dict, linkage: str | None = None) -> None:
    wi = state.get("工作项")
    if not wi:
        return
    for item in wi["门禁项"].values():
        if item.get("状态") != "待处理" or item.get("门禁类型") != "阻断":
            continue
        if item.get("来源") != source:
            continue
        if linkage is not None and item.get("关联待裁定编号") != linkage:
            continue
        _close_gate(state, item, event)


def _revoke_all_gates(state: dict, event: dict) -> list[str]:
    wi = state.get("工作项")
    ids = []
    if not wi:
        return ids
    for item in wi["门禁项"].values():
        if item.get("状态") == "待处理":
            item["状态"] = "已撤销"
            item["撤销凭据"] = event.get("evt_id") or ""
            item["撤销事件序号"] = event.get("seq")
            ids.append(item.get("项编号", ""))
    return ids


def _当前上限(state: dict, step: str, cls: str, 规则表: dict | None = None) -> int:
    wi = _wi(state)
    base = 1
    if 规则表:
        if cls == 规则表.get("过程末审核类别"):
            base = int(规则表.get("过程末审核轮次", 1) or 1)
        else:
            base = int(规则表.get("每类每阶段轮次上限", 1) or 1)
    return base + int(wi["追加轮次"].get("%s|%s" % (step, cls), 0))


def _latest_version_for_step(state: dict, step: str) -> dict | None:
    wi = state.get("工作项")
    if not wi:
        return None
    cands = [v for v in wi["版本"] if str(v.get("步号", "")) == str(step)]
    if not cands:
        return None
    return sorted(cands, key=lambda v: (str(v.get("事件编号", "")), int(v.get("版本号", 1) or 1)))[-1]


def _apply(state: dict, ev: dict, 规则表: dict | None = None) -> None:
    etype = ev.get("type")
    payload = ev.get("payload") or {}
    seq = ev.get("seq")

    if etype == "基线导入":
        state["任务态"] = "已导入"
        if payload.get("任务根编号"):
            state["任务根编号"] = str(payload["任务根编号"])
        state["导入快照摘要"] = str(payload.get("导入时快照摘要", ""))
        return
    if etype == "备料登记":
        return
    if etype == "开工":
        state["任务态"] = "办理中"
        state["占用态"] = "占用中"
        if payload.get("任务根编号"):
            state["任务根编号"] = str(payload["任务根编号"])
        state["规则表版本"] = str(payload.get("规则表版本", ""))
        state["引擎版本"] = str(payload.get("引擎版本", state.get("引擎版本", "")))
        state["占用"] = {"会话": str(payload.get("占用会话", "")), "进程": str(payload.get("进程", "")),
                      "机器标识": str(payload.get("机器标识", "")),
                      "租约到期时刻": str(payload.get("租约到期时刻", ""))}
        wi = _新工作项(str(payload.get("工作项编号", "") or "W-01"))
        old_wi = state.get("工作项")
        if isinstance(old_wi, dict) and old_wi.get("门禁项"):
            wi["门禁项"] = dict(old_wi["门禁项"])
        for k in ("步骤清单", "停点清单", "必读清单", "所需审查类别"):
            if isinstance(payload.get(k), list):
                wi[k] = list(payload[k])
        wi["必读清单版本"] = str(payload.get("必读清单版本", ""))
        wi["质量等级"] = str(payload.get("质量等级", ""))
        wi["确认人"] = {
            "确认人编号": str(payload.get("确认人编号", "")),
            "凭据种类": str(payload.get("确认人凭据种类", "")),
            "凭据摘要": str(payload.get("确认人凭据摘要", "")),
            "生效期": str(payload.get("确认人生效期", "")),
        }
        state["工作项"] = wi
        return
    if etype == "规则迁移":
        state["规则表版本"] = str(payload.get("新规则表版本", state.get("规则表版本", "")))
        if payload.get("引擎版本"):
            state["引擎版本"] = str(payload["引擎版本"])
        state["规则迁移记录"].append({"事件编号": ev.get("evt_id"), "旧规则表版本": payload.get("旧规则表版本"),
                                 "新规则表版本": payload.get("新规则表版本")})
        return
    if etype == "修复":
        state["修复记录"].append({"事件编号": ev.get("evt_id"), "事件序号": seq,
                               "截断位置": payload.get("截断位置"),
                               "被截断尾行摘要": payload.get("被截断尾行摘要"),
                               "留存位置": payload.get("留存位置"),
                               "原尾行长度": payload.get("原尾行长度"),
                               "前有效序号": payload.get("前有效序号"),
                               "前有效哈希": payload.get("前有效哈希")})
        return
    if etype in ("命令拒绝", "命令意图", "失败"):
        bucket = {"命令拒绝": "命令拒绝记录", "命令意图": "意图记录", "失败": "失败记录"}[etype]
        state[bucket].append({"事件编号": ev.get("evt_id"), "事件序号": seq, "命令": payload.get("命令"),
                            "原因码": payload.get("原因码"), "命令编号": payload.get("命令编号") or ev.get("command_id"),
                            "命令参数": payload.get("命令参数"), "已执行副作用范围": payload.get("已执行副作用范围")})
        return
    if etype == "确认卡签发":
        state["卡签发记录"].append({"事件编号": ev.get("evt_id"), "事件序号": seq,
                                "命令编号": payload.get("命令编号"), "动作": payload.get("动作"),
                                "项编号": payload.get("项编号"), "nonce 摘要": payload.get("nonce 摘要"),
                                "确认人编号": payload.get("确认人编号"), "目标命令编号": payload.get("目标命令编号")})
        return
    if etype == "子代理派发" or etype == "子代理收工":
        wi = _wi(state)
        wi["子代理"].append({"事件类": etype, "子代理编号": payload.get("子代理编号"),
                          "子代理会话编号": payload.get("子代理会话编号"),
                          "父会话编号": payload.get("父会话编号"),
                          "路次": payload.get("路次"), "轮次": payload.get("轮次"),
                          "事件编号": ev.get("evt_id")})
        return
    if etype == "拦截登记":
        state["拦截记录"].append({"事件编号": ev.get("evt_id"), "原因码": payload.get("原因码"),
                             "会话": payload.get("会话"), "事件序号": payload.get("事件序号")})
        return
    if etype == "熔断":
        state["熔断记录"].append({"事件编号": ev.get("evt_id"), "原因码": payload.get("原因码"),
                             "连续拦截次数": payload.get("连续拦截次数"), "去重键": payload.get("去重键"),
                             "熔断轮次": payload.get("熔断轮次")})
        state["任务态"] = "已阻塞"
        return
    if etype == "漂移":
        state["漂移记录"].append({"事件编号": ev.get("evt_id"), "文件路径": payload.get("文件路径"),
                             "登记指纹": payload.get("登记指纹"), "现行指纹": payload.get("现行指纹"),
                             "判定来源": payload.get("判定来源"),
                             "待裁定编号": payload.get("待裁定编号")})
        return
    if etype == "写入登记":
        state["写入登记"].append({"事件编号": ev.get("evt_id"), "文件路径": payload.get("文件路径"),
                             "写后指纹": payload.get("写后指纹"),
                             "写入前登记指纹": payload.get("写入前登记指纹"),
                             "会话": payload.get("会话"), "工具": payload.get("工具"),
                             "漂移检查结果": payload.get("漂移检查结果")})
        return
    if etype == "占用":
        state["占用态"] = "占用中"
        state["占用"] = {"会话": str(payload.get("会话编号", "")), "进程": str(payload.get("进程", "")),
                      "机器标识": str(payload.get("机器标识", "")),
                      "租约到期时刻": str(payload.get("租约到期时刻", ""))}
        return
    if etype == "接管":
        state["占用态"] = "已接管"
        state["占用"] = {"会话": str(payload.get("会话编号", "")), "进程": str(payload.get("进程", "")),
                      "机器标识": str(payload.get("机器标识", "")),
                      "租约到期时刻": str(payload.get("租约到期时刻", ""))}
        return
    if etype == "交接":
        state["占用态"] = "占用中"
        state["占用"] = {"会话": str(payload.get("会话编号", "")), "进程": str(payload.get("进程", "")),
                      "机器标识": str(payload.get("机器标识", "")),
                      "租约到期时刻": str(payload.get("租约到期时刻", ""))}
        return
    if etype == "释放占用":
        state["占用态"] = "已释放"
        state["占用"] = {"会话": "", "进程": "", "机器标识": "", "租约到期时刻": ""}
        return
    if etype == "发卡":
        wi = _wi(state)
        wi["当前步"] = str(payload.get("步号", wi["当前步"]))
        wi["步骤相位"] = "待读依据"
        if payload.get("卡指纹"):
            wi["卡指纹"] = str(payload["卡指纹"])
        return
    if etype == "重发卡":
        wi = _wi(state)
        wi["当前步"] = str(payload.get("步号", wi["当前步"]))
        wi["步骤相位"] = "待读依据"
        if payload.get("卡指纹"):
            wi["卡指纹"] = str(payload["卡指纹"])
        return
    if etype == "停点卡":
        return
    if etype == "暂停":
        state["任务态"] = "已暂停"
        state["暂停来源"] = {"事件编号": ev.get("evt_id"), "事件序号": seq}
        state["暂停恢复目标"] = payload.get("恢复目标")
        return
    if etype == "恢复":
        state["任务态"] = "办理中"
        tgt = payload.get("目标状态")
        if isinstance(tgt, dict) and state.get("工作项") is not None:
            wi = state["工作项"]
            if tgt.get("步骤相位"):
                wi["步骤相位"] = tgt["步骤相位"]
            if isinstance(tgt.get("门禁项集合"), dict):
                cur_g = wi.get("门禁项") or {}
                merged = {}
                for gid, gg in tgt["门禁项集合"].items():
                    c = cur_g.get(gid)
                    if c and c.get("状态") in ("已关闭", "已撤销"):
                        merged[gid] = c
                    else:
                        merged[gid] = gg
                for gid, c in cur_g.items():
                    if gid not in merged:
                        merged[gid] = c
                wi["门禁项"] = merged
            if isinstance(tgt.get("轮次表"), list):
                wi["轮次"] = tgt["轮次表"]
            if isinstance(tgt.get("版本状态表"), list):
                wi["版本"] = tgt["版本状态表"]
        state["暂停来源"] = None
        state["暂停恢复目标"] = None
        return
    if etype == "取消":
        state["任务态"] = "已取消"
        state["占用态"] = "已释放"
        _revoke_all_gates(state, ev)
        return
    if etype == "释放任务":
        state["任务态"] = "已关闭"
        state["占用态"] = "已释放"
        state["关闭方式"] = "释放任务关闭"
        _revoke_all_gates(state, ev)
        return
    if etype == "关闭":
        state["任务态"] = "已关闭"
        state["占用态"] = "已释放"
        state["关闭方式"] = "收口关闭"
        return
    if etype == "重开任务":
        state["任务态"] = "办理中"
        wi = _wi(state) if state.get("工作项") else None
        if wi is None:
            wi = _新工作项("W-01")
            state["工作项"] = wi
        wi["步骤相位"] = "未开工"
        wi["当前步"] = (wi["步骤清单"] or ["1"])[0]
        wi["历史相位"] = {}
        wi["轮次周期"] = int(wi.get("轮次周期", 0)) + 1
        return
    if etype == "重开一步":
        wi = _wi(state)
        tgt = str(payload.get("目标步", ""))
        wi["当前步"] = tgt
        wi["步骤相位"] = "待读依据"
        wi["轮次周期"] = int(wi.get("轮次周期", 0)) + 1
        after = payload.get("其后各步相位")
        if isinstance(after, dict):
            for s, ph in after.items():
                if str(s) != tgt:
                    wi["历史相位"].pop(str(s), None)
        if payload.get("新卡指纹"):
            wi["卡指纹"] = str(payload["新卡指纹"])
        return
    if etype == "过步":
        wi = _wi(state)
        step = str(payload.get("步号", wi.get("当前步", "")))
        wi["历史相位"][step] = "已通过"
        nxt = str(payload.get("下一步", "") or "")
        if nxt:
            wi["当前步"] = nxt
            wi["步骤相位"] = "未开工"
        else:
            wi["步骤相位"] = "已通过"
        return
    if etype == "门禁开立":
        wi = _wi_ensure(state)
        item_id = str(payload.get("项编号", ""))
        existing = wi["门禁项"].get(item_id)
        base = {
            "项编号": item_id,
            "门禁类型": payload.get("门禁类型"),
            "开立来源": payload.get("开立来源事件编号"),
            "所需确认人": payload.get("所需确认人"),
            "拦截命令集": payload.get("拦截命令集") or [],
            "期限": payload.get("期限"),
            "状态": "待处理",
            "关闭凭据": "",
        }
        for k in ("确认种类", "被拦命令", "参数摘要", "所审版本指纹", "类别", "原因码", "所审指纹",
                  "恢复方式", "步号", "停点编号", "停点卡指纹", "卡指纹", "否决轮次", "来源",
                  "关联待裁定编号", "关联门禁项", "阶段", "审查类别", "产出编号", "路径"):
            if k in payload:
                base[k] = payload[k]
        if existing is None:
            wi["门禁项"][item_id] = base
        else:
            if payload.get("更新前卡指纹"):
                existing["更新前卡指纹"] = payload["更新前卡指纹"]
            for k, v in base.items():
                if v not in (None, "", []) or k in ("卡指纹", "否决轮次"):
                    existing[k] = v
            existing["状态"] = "待处理"
        return
    if etype == "停点签认":
        wi = _wi_ensure(state)
        item = wi["门禁项"].get(str(payload.get("停点项编号", "")))
        if item is not None and item.get("状态") == "待处理":
            _close_gate(state, item, ev)
        state["停点记录"].append({"事件编号": ev.get("evt_id"), "事件类型": "停点签认",
                             "停点项编号": payload.get("停点项编号"), "停点编号": payload.get("停点编号"),
                             "确认人编号": payload.get("确认人编号"), "答复": payload.get("答复"),
                             "确认时刻": payload.get("确认时刻"), "停点卡指纹": payload.get("停点卡指纹")})
        return
    if etype == "停点否决":
        wi = _wi_ensure(state)
        item = wi["门禁项"].get(str(payload.get("停点项编号", "")))
        if item is not None:
            item["否决轮次"] = int(payload.get("否决轮次", int(item.get("否决轮次", 0)) + 1))
            item["最近答复"] = "否决"
        state["停点记录"].append({"事件编号": ev.get("evt_id"), "事件类型": "停点否决",
                             "停点项编号": payload.get("停点项编号"), "停点编号": payload.get("停点编号"),
                             "确认人编号": payload.get("确认人编号"), "答复": payload.get("答复"),
                             "确认时刻": payload.get("确认时刻"), "否决轮次": payload.get("否决轮次")})
        return
    if etype in ("确认", "否决"):
        wi = _wi_ensure(state)
        item = wi["门禁项"].get(str(payload.get("确认项编号", "")))
        if item is not None and item.get("状态") == "待处理":
            _close_gate(state, item, ev)
            if etype == "否决":
                item["结论"] = "否决"
        state["确认记录"].append({"事件编号": ev.get("evt_id"), "事件类型": etype,
                             "确认项编号": payload.get("确认项编号"), "确认种类": payload.get("确认种类"),
                             "产出编号": payload.get("产出编号"), "所审版本指纹": payload.get("所审版本指纹"),
                             "规则版本": payload.get("规则版本"), "确认人编号": payload.get("确认人编号"),
                             "答复": payload.get("答复"), "确认时刻": payload.get("确认时刻"),
                             "专有栏": payload.get("专有栏")})
        return
    if etype == "裁定":
        wi = _wi_ensure(state)
        item_id = str(payload.get("待裁定编号", ""))
        item = wi["门禁项"].get(item_id)
        if item is not None and item.get("状态") == "待处理":
            _close_gate(state, item, ev)
        if item is not None:
            item["裁定结论"] = payload.get("结论")
            item["裁定事件"] = ev.get("evt_id")
        state["裁定记录"].append({"事件编号": ev.get("evt_id"), "待裁定编号": item_id,
                             "类别": payload.get("类别"), "结论": payload.get("结论"),
                             "确认人编号": payload.get("确认人编号"), "所审指纹": payload.get("所审指纹"),
                             "确认时刻": payload.get("确认时刻")})
        cat = payload.get("类别")
        concl = payload.get("结论")
        if cat == "熔断后允许停":
            _close_blocks_by_source(state, "熔断", ev)
            if concl == "准停":
                state["任务态"] = "已暂停"
                state["暂停来源"] = {"事件编号": ev.get("evt_id"), "事件序号": seq}
                state["暂停恢复目标"] = payload.get("恢复目标")
            elif concl in ("驳回", "关闭"):
                state["任务态"] = "办理中"
        elif cat == "拦一条命令":
            if concl == "关闭":
                _close_blocks_by_source(state, "漂移", ev, linkage=item_id)
        elif cat == "例外放行一道门":
            step = str(payload.get("阶段", "") or (item or {}).get("阶段", "") or "")
            cls = str(payload.get("审查类别", "") or (item or {}).get("审查类别", "") or "")
            if concl == "准":
                if step and cls:
                    wi["裁定闭合"]["%s|%s" % (step, cls)] = ev.get("evt_id")
                rel_gate = (item or {}).get("关联门禁项") or ""
                g = wi["门禁项"].get(str(rel_gate)) if rel_gate else None
                if g is not None and g.get("状态") == "待处理":
                    _close_gate(state, g, ev)
                fp = payload.get("所审指纹") or (item or {}).get("所审指纹") or (item or {}).get("所审版本指纹")
                for v in wi["版本"]:
                    if v.get("状态") == "待审" and (not fp or v.get("内容指纹") == fp):
                        v["状态"] = "已批准"
            elif concl == "驳回并追加轮次":
                if step and cls:
                    key = "%s|%s" % (step, cls)
                    wi["追加轮次"][key] = int(wi["追加轮次"].get(key, 0)) + 1
        return
    if etype == "确认人变更":
        wi = _wi_ensure(state)
        wi["确认人"] = {"确认人编号": str(payload.get("新确认人编号", "")),
                    "凭据种类": str((payload.get("新确认人凭据种类与摘要") or {}).get("凭据种类", ""))
                    if isinstance(payload.get("新确认人凭据种类与摘要"), dict) else "",
                    "凭据摘要": str((payload.get("新确认人凭据种类与摘要") or {}).get("凭据摘要", ""))
                    if isinstance(payload.get("新确认人凭据种类与摘要"), dict) else "",
                    "生效期": str(payload.get("生效期", ""))}
        for item in wi["门禁项"].values():
            if item.get("状态") == "待处理":
                item["所需确认人"] = str(payload.get("新确认人编号", ""))
        return
    if etype == "更正":
        return
    if etype == "读据事件":
        wi = _wi(state)
        wi["读据"].append({"read_id": payload.get("read_id"), "文件路径": payload.get("文件路径"),
                        "行段": payload.get("行段"), "引句指纹": payload.get("引句指纹"),
                        "指纹规则版本": payload.get("指纹规则版本"), "步号": str(payload.get("步号", "")),
                        "事件编号": ev.get("evt_id")})
        return
    if etype == "读迹齐":
        wi = _wi(state)
        step = str(payload.get("步号", wi.get("当前步", "")))
        wi["读迹齐"][step] = True
        if wi.get("当前步") == step and wi.get("步骤相位") == "待读依据":
            wi["步骤相位"] = "可产出"
        return
    if etype == "登记产出":
        wi = _wi(state)
        wi["版本"].append({
            "产出编号": payload.get("产出编号"), "版本号": payload.get("版本号"),
            "状态": "待审", "内容指纹": payload.get("内容指纹"),
            "指纹规则版本": payload.get("指纹规则版本"), "路径": payload.get("路径"),
            "步号": str(payload.get("步号", "")), "事件编号": ev.get("evt_id"),
        })
        if wi.get("步骤相位") == "可产出":
            wi["步骤相位"] = "待审查"
        return
    if etype == "覆盖登记":
        wi = _wi(state)
        for v in wi["版本"]:
            if str(v.get("产出编号")) == str(payload.get("产出编号")) and str(v.get("版本号")) == str(payload.get("旧版本号")):
                v["状态"] = "已替代"
                v["被替代于"] = ev.get("evt_id")
        wi["版本"].append({
            "产出编号": payload.get("产出编号"), "版本号": payload.get("新版本号"),
            "状态": "待审", "内容指纹": payload.get("新内容指纹"),
            "指纹规则版本": payload.get("指纹规则版本"), "路径": payload.get("路径", ""),
            "步号": str(payload.get("步号", wi.get("当前步", ""))), "事件编号": ev.get("evt_id"),
            "替代关系": payload.get("替代关系"),
        })
        if payload.get("待裁定编号"):
            _close_blocks_by_source(state, "漂移", ev, linkage=str(payload.get("待裁定编号")))
        return
    if etype == "文件还原":
        _close_blocks_by_source(state, "漂移", ev, linkage=str(payload.get("待裁定编号", "")) or None)
        return
    if etype == "依赖登记":
        wi = _wi(state)
        wi["依赖"].append({"产出编号": payload.get("产出编号"),
                        "引用条目编号与指纹": payload.get("引用条目编号与指纹"),
                        "指纹规则版本": payload.get("指纹规则版本"), "事件编号": ev.get("evt_id")})
        return
    if etype == "依赖重算":
        wi = _wi(state)
        wi["依赖"].append({"事件编号": ev.get("evt_id"), "事件类": "依赖重算",
                        "产出编号": payload.get("产出编号"),
                        "变更清单编号": payload.get("变更清单编号"), "失效集": payload.get("失效集")})
        out_id = payload.get("产出编号")
        if out_id:
            for v in wi["版本"]:
                if str(v.get("产出编号")) == str(out_id) and v.get("状态") == "已批准":
                    v["状态"] = "已过期"
        return
    if etype == "五查登记":
        state["五查记录"].append({"事件编号": ev.get("evt_id"), "产出指纹": payload.get("产出指纹"),
                             "指纹规则版本": payload.get("指纹规则版本"),
                             "检查项读数": payload.get("检查项读数"), "结论": payload.get("结论")})
        return
    if etype == "版本快照":
        state["版本快照"].append({"事件编号": ev.get("evt_id"), "文档编号": payload.get("文档编号"),
                             "版本号": payload.get("版本号"), "快照路径": payload.get("快照路径"),
                             "sha256": payload.get("sha256"), "基序号": payload.get("基序号"),
                             "基哈希": payload.get("基哈希")})
        return
    if etype == "提交":
        state["提交记录"].append({"事件编号": ev.get("evt_id"), "版本号": payload.get("版本号"),
                             "包哈希": payload.get("包哈希"), "文件路径与指纹": payload.get("文件路径与指纹")})
        return
    if etype == "发布":
        state["发布记录"].append({"事件编号": ev.get("evt_id"), "版本号": payload.get("版本号"),
                             "包哈希": payload.get("包哈希"), "文件路径与指纹": payload.get("文件路径与指纹")})
        return
    if etype == "审查回执":
        wi = _wi(state)
        step = str(payload.get("步号") or payload.get("阶段") or wi.get("当前步", ""))
        cls = str(payload.get("类别", ""))
        concl = str(payload.get("结论", ""))
        must = int(payload.get("必改项数", 0) or 0)
        wi["轮次"].append({"阶段": payload.get("阶段"), "步号": step, "类别": cls,
                        "轮次序号": payload.get("轮次序号"), "轮次周期": payload.get("轮次周期"),
                        "路次": payload.get("路次"), "结论": concl, "必改项数": must,
                        "所审版本指纹": payload.get("所审版本指纹"),
                        "回执路径与sha256": payload.get("回执路径与sha256"),
                        "事件编号": ev.get("evt_id")})
        ok = (concl == "合格" and must == 0)
        if cls == "过程末审核":
            for item in wi["门禁项"].values():
                if item.get("门禁类型") == "过程末审核" and item.get("状态") == "待处理":
                    if ok:
                        _close_gate(state, item, ev)
                    break
        else:
            if ok:
                wi["审查闭合"]["%s|%s" % (step, cls)] = ev.get("evt_id")
                # V03：所需类别全部闭合合格则对应版本转已批准
                req = list(wi.get("所需审查类别") or [])
                if req and all(("%s|%s" % (step, c)) in wi["审查闭合"] or ("%s|%s" % (step, c)) in wi["裁定闭合"]
                               for c in req):
                    fp = payload.get("所审版本指纹")
                    for v in wi["版本"]:
                        if v.get("状态") == "待审" and (not fp or v.get("内容指纹") == fp):
                            v["状态"] = "已批准"
                elif not req:
                    fp = payload.get("所审版本指纹")
                    for v in wi["版本"]:
                        if v.get("状态") == "待审" and (not fp or v.get("内容指纹") == fp):
                            v["状态"] = "已批准"
            if wi.get("步骤相位") in ("待审查", "待复核") and cls != "过程末审核":
                if not ok:
                    wi["步骤相位"] = "待修改"
        return
    if etype == "修改处置":
        wi = _wi(state)
        path = str(payload.get("路径", "步骤级"))
        if path == "过程末审核":
            pass
        else:
            if wi.get("步骤相位") == "待修改":
                wi["步骤相位"] = "待复核"
        step = str(payload.get("步号") or wi.get("当前步", ""))
        v = _latest_version_for_step(state, step)
        if v is not None and v.get("状态") in ("待审", "已批准"):
            v["状态"] = "草稿"
        return
    raise 投影错误("未知事件类型", "未登记的事件类型：%r" % (etype,))


def project(events: list[dict], *, task_root_id: str = "", rule_version: str = "",
            规则表: dict | None = None) -> dict:
    """纯函数投影：事件序列 + 规则表版本 + 引擎版本 → 状态。"""
    state = 空状态()
    if task_root_id:
        state["任务根编号"] = task_root_id
    if rule_version:
        state["规则表版本"] = rule_version
    prev_hash = GENESIS
    for i, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise 投影错误("状态组合非法", "事件不是对象")
        if ev.get("schema") != SCHEMA_VERSION:
            raise 投影错误("未知 schema", "schema=%r" % (ev.get("schema"),))
        if ev.get("ser_ver") != SER_VER:
            raise 投影错误("未知 ser_ver", "ser_ver=%r" % (ev.get("ser_ver"),))
        if ev.get("seq") != i + 1:
            raise 投影错误("状态组合非法", "事件序号不连续：期望 %d 得 %r" % (i + 1, ev.get("seq")))
        if ev.get("prev_hash") != prev_hash:
            raise 投影错误("状态组合非法", "前序哈希不符于事件 %r" % (ev.get("seq"),))
        _apply(state, ev, 规则表)
        prev_hash = ev.get("hash", prev_hash)
        state["最后事件序号"] = ev.get("seq")
        state["头哈希"] = ev.get("hash", prev_hash)
    if state.get("工作项") is None:
        state["工作项"] = None
    return state


def project_root(root: str | Path, *, rule_version: str = "", 规则表: dict | None = None) -> tuple[dict, dict]:
    """从任务根事件日志投影；返回 (state, tail)。尾行不完整时按最后有效事件计算。"""
    from 事件日志 import read_valid, task_root_id_of  # 延迟导入避免循环
    events, tail = read_valid(root)
    state = project(events, task_root_id=task_root_id_of(events), rule_version=rule_version, 规则表=规则表)
    if not state.get("任务根编号"):
        state["任务根编号"] = task_root_id_of(events)
    return state, tail


def copy_state(state: dict) -> dict:
    return copy.deepcopy(state)
