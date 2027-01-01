#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依赖图（GJ-43）：依赖图构建、环检测、拓扑顺序、失效集求取与传递失效去重。

边方向为下游指向上游；拓扑顺序按上游先于下游。失效集按 01 号 §3.5：
直接引用新增、改动或删除条目的下游条目入失效集；失效条目的上一级条目按重做后指纹是否变化再判，
变了才失效；同一失效条目只出现一次并记全部来源路径；底账缺失或判定有疑由三档整步重做兜底。
"""
from __future__ import annotations

from collections import defaultdict

from 引用登记 import 规范化

MAX_PATHS = 20


class 依赖环(ValueError):
    """依赖图存在环：拒出失效集并报环路径。"""

    def __init__(self, 环: list):
        super().__init__("依赖图存在环：%s" % ("；".join("→".join(c) for c in 环)))
        self.环 = 环


def 建图(记录列表) -> dict:
    记录 = 规范化(记录列表)
    邻接: dict[str, list] = defaultdict(list)
    节点 = set()
    边 = []
    for rec in 记录:
        d = rec["条目编号"]
        节点.add(d)
        for ref in rec["引用"]:
            u = ref["条目编号"]
            节点.add(u)
            if u not in 邻接[d]:
                邻接[d].append(u)
                边.append({"下游": d, "上游": u})
    return {"节点": sorted(节点), "边": 边, "邻接": {k: sorted(v) for k, v in 邻接.items()}}


def 环检测(图: dict) -> list:
    """深度优先检出全部环，环路径按最小节点旋转去重。"""
    邻接 = 图.get("邻接") or {}
    颜色: dict[str, int] = {}
    环见: set = set()
    环表: list = []

    def dfs(n: str, 路径: list):
        颜色[n] = 1
        路径.append(n)
        for m in 邻接.get(n, []):
            c = 颜色.get(m, 0)
            if c == 0:
                dfs(m, 路径)
            elif c == 1:
                i = 路径.index(m)
                cyc = 路径[i:]
                k = min(range(len(cyc)), key=lambda x: cyc[x])
                cyc = cyc[k:] + cyc[:k]
                t = tuple(cyc)
                if t not in 环见:
                    环见.add(t)
                    环表.append(list(cyc))
        路径.pop()
        颜色[n] = 2

    for n in 图.get("节点") or []:
        if 颜色.get(n, 0) == 0:
            dfs(n, [])
    return 环表


def 拓扑顺序(图: dict) -> list:
    """上游先于下游的拓扑顺序；有环抛 依赖环。"""
    邻接 = 图.get("邻接") or {}
    节点 = list(图.get("节点") or [])
    依赖数 = {n: len(邻接.get(n, [])) for n in 节点}
    反邻接: dict[str, list] = defaultdict(list)
    for e in 图.get("边") or []:
        反邻接[e["上游"]].append(e["下游"])
    就绪 = sorted([n for n in 节点 if 依赖数[n] == 0])
    顺序: list = []
    while 就绪:
        n = 就绪.pop(0)
        顺序.append(n)
        for d in sorted(反邻接.get(n, [])):
            依赖数[d] -= 1
            if 依赖数[d] == 0:
                就绪.append(d)
                就绪.sort()
    if len(顺序) != len(节点):
        raise 依赖环(环检测(图))
    return 顺序


def _枚举路径(起点: str, 邻接: dict, 变更集: set, 变了, 限: int = MAX_PATHS) -> list:
    结果: list = []

    def dfs(n: str, 路径: list):
        if len(结果) >= 限:
            return
        for u in 邻接.get(n, []):
            if u in 路径:
                continue
            nxt = 路径 + [u]
            if u in 变更集:
                结果.append("→".join(nxt))
            elif u in 邻接 and 变了(u):
                dfs(u, nxt)

    dfs(起点, [起点])
    return 结果


def 求失效集(变更清单: dict, 记录列表, 重做后指纹: dict | None = None) -> dict:
    """按变更清单与引用登记求失效集；有环抛 依赖环。"""
    记录 = 规范化(记录列表)
    图 = 建图(记录)
    环 = 环检测(图)
    if 环:
        raise 依赖环(环)
    邻接 = 图["邻接"]
    顺序 = 拓扑顺序(图)
    cl = 变更清单 or {}
    变更集: set = set()
    类型: dict[str, str] = {}
    for k in ("新增", "改动", "删除"):
        for it in cl.get(k) or []:
            iid = str(it.get("条目编号", ""))
            if iid:
                变更集.add(iid)
                类型[iid] = k
    指纹: dict[str, str] = {}
    for rec in 记录:
        for ref in rec["引用"]:
            指纹.setdefault(ref["条目编号"], ref["指纹"])
    for it in (cl.get("改动") or []) + (cl.get("新增") or []):
        指纹[str(it.get("条目编号"))] = str(it.get("新指纹", 指纹.get(str(it.get("条目编号")), "")))
    for it in cl.get("删除") or []:
        指纹[str(it.get("条目编号"))] = str(it.get("旧指纹", 指纹.get(str(it.get("条目编号")), "")))
    重做 = {str(k): str(v) for k, v in (重做后指纹 or {}).items()}

    def 变了(u: str) -> bool:
        if u in 变更集:
            return True
        if u in 重做:
            return 重做[u] != str(指纹.get(u, ""))
        return True

    失效: dict[str, dict] = {}
    原始计数 = 0
    for d in 顺序:
        if d in 变更集:
            continue
        有转移 = [u for u in 邻接.get(d, []) if u in 变更集]
        if not 有转移:
            continue
        失效[d] = {"条目编号": d, "直接": True, "失效起因": [{"引用": u, "类型": "直接"} for u in 有转移]}
        原始计数 += len(有转移)
    # 传递失效：按拓扑顺序（上游先于下游）逐层并入，重做后指纹未变不传递
    for d in 顺序:
        if d in 变更集 or d in 失效:
            continue
        传递 = [u for u in 邻接.get(d, []) if u in 失效 and 变了(u)]
        if 传递:
            失效[d] = {"条目编号": d, "直接": False,
                       "失效起因": [{"引用": u, "类型": "传递"} for u in 传递]}
            原始计数 += len(传递)

    for d, item in 失效.items():
        item["来源路径"] = _枚举路径(d, 邻接, 变更集, 变了)
    失效清单 = [失效[d] for d in 顺序 if d in 失效]
    return {"失效集": 失效清单, "去重后条数": len(失效清单), "失效次数": 原始计数,
            "重复去重数": 原始计数 - len(失效清单), "拓扑顺序": 顺序,
            "变更条数": len(变更集), "环": []}
