#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用登记（GJ-43）：五级引用登记的规范、校验与自事件台账抽取。

五级按 01 号 §3.4：文档层、开工层、集成层、测试层、交付层。
每条登记记所引文件、条目编号、指纹与指纹规则版本；引用条目不可解析或缺底账时逐条列出，不自动补齐。
"""
from __future__ import annotations

LEVELS = ("文档层", "开工层", "集成层", "测试层", "交付层")
REF_FIELDS = ("条目编号", "指纹", "fp_ver")


def 规范引用(ref) -> dict:
    """规范一条引用：条目编号非空、指纹非空，fp_ver 缺省 1；不合抛 ValueError。"""
    if not isinstance(ref, dict):
        raise ValueError("引用条目不是对象")
    iid = str(ref.get("条目编号", "") or "").strip()
    if not iid:
        raise ValueError("引用条目缺条目编号")
    if "指纹" not in ref or ref.get("指纹") in (None, ""):
        raise ValueError("引用条目缺指纹：%s" % iid)
    if "fp_ver" not in ref and "指纹规则版本" not in ref:
        raise ValueError("引用条目缺 fp_ver：%s" % iid)
    fp_ver = ref.get("fp_ver", ref.get("指纹规则版本", 1))
    try:
        fp_ver = int(fp_ver or 1)
    except (TypeError, ValueError):
        raise ValueError("引用条目 fp_ver 不合法：%s" % iid)
    return {"条目编号": iid, "指纹": str(ref.get("指纹")), "fp_ver": fp_ver}


def 规范记录(rec) -> dict:
    """规范一条引用登记记录，兼容依赖登记事件载荷与五级登记记录两种写法。"""
    if not isinstance(rec, dict):
        raise ValueError("引用登记记录不是对象")
    out = dict(rec)
    if "条目编号" not in out and "产出编号" in out:
        out["条目编号"] = out.get("产出编号")
    refs = out.get("引用")
    if refs is None:
        refs = out.get("引用条目编号与指纹")
    if isinstance(refs, str):
        import json
        try:
            refs = json.loads(refs)
        except Exception:
            raise ValueError("引用条目不是合法 JSON")
    if not isinstance(refs, list):
        raise ValueError("引用条目清单缺失")
    out["引用"] = [规范引用(x) for x in refs]
    out["条目编号"] = str(out.get("条目编号", "") or "").strip()
    if not out["条目编号"]:
        raise ValueError("登记记录缺条目编号")
    if not out["引用"]:
        raise ValueError("引用条目清单为空：%s" % out["条目编号"])
    out.setdefault("层级", str(out.get("层级", "") or ""))
    return out


def 规范化(记录列表) -> list:
    if isinstance(记录列表, dict):
        记录列表 = 记录列表.get("登记") or 记录列表.get("记录") or []
    out = []
    for rec in (记录列表 or []):
        out.append(规范记录(rec))
    return out


def 自事件抽取(事件列表) -> list:
    """从事件序列抽依赖登记记录为引用登记。"""
    out = []
    for ev in (事件列表 or []):
        if ev.get("type") != "依赖登记":
            continue
        pl = ev.get("payload") or {}
        try:
            rec = 规范记录({"产出编号": pl.get("产出编号"),
                            "引用条目编号与指纹": pl.get("引用条目编号与指纹"),
                            "层级": pl.get("层级", ""),
                            "来源文件": pl.get("来源文件", ""),
                            "事件编号": ev.get("evt_id")})
        except ValueError:
            rec = {"条目编号": str(pl.get("产出编号", "") or ""), "引用": [],
                   "层级": pl.get("层级", ""), "事件编号": ev.get("evt_id"), "不合": True}
        out.append(rec)
    return out


def 校验登记(记录列表) -> dict:
    """引用底账完整校验：逐条核引用条目可解析、指纹带 fp_ver 与层级齐备。

    返回缺底账（记录缺失或引用清单空）与不可解析（条目编号、指纹缺失或格式不合）两类清单。
    """
    if isinstance(记录列表, dict):
        记录列表 = 记录列表.get("登记") or 记录列表.get("记录") or []
    缺底账: list = []
    不可解析: list = []
    规范: list = []
    层级见 = set()
    for idx, rec in enumerate(记录列表 or []):
        try:
            r = 规范记录(rec)
        except ValueError as exc:
            ident = ""
            if isinstance(rec, dict):
                ident = str(rec.get("条目编号") or rec.get("产出编号") or "") or ("第 %d 条" % (idx + 1))
            else:
                ident = "第 %d 条" % (idx + 1)
            if "清单为空" in str(exc) or "清单缺失" in str(exc) or "缺条目编号" in str(exc):
                缺底账.append({"对象": ident, "说明": str(exc)})
            else:
                不可解析.append({"对象": ident, "说明": str(exc)})
            continue
        if r.get("层级"):
            if r["层级"] not in LEVELS:
                不可解析.append({"对象": r["条目编号"], "说明": "层级不在五级内：%s" % r["层级"]})
            else:
                层级见.add(r["层级"])
        规范.append(r)
    return {"通过": not 缺底账 and not 不可解析, "缺底账": 缺底账, "不可解析": 不可解析,
            "条数": len(规范), "层级见": sorted(层级见),
            "层级齐全": all(x in 层级见 for x in LEVELS) and bool(规范)}
