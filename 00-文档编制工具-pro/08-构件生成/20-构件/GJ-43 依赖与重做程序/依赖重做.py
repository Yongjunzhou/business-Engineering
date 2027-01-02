#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依赖与重做程序（GJ-43）：条目指纹取用、变更清单、五级引用登记、依赖图、失效集与三档重做。

接口按 IF-46：输入变更清单、条目指纹、引用条目、引用底账；输出失效集、依赖重算结果、重做档位与引用登记。
条目指纹与比对公共件归 GJ-36 条目指纹.py，本模块只取用；参数从 GJ-04 核心机制参数表按逻辑名读，
重做阈值 `param.redo_threshold` 批四登正式取值 30% 起。

用法：
    python 依赖重做.py 参数 [逻辑名]
    python 依赖重做.py 基线 --旧 <文件> [--旧台账 <json>] [--out <json>]
    python 依赖重做.py 变更清单 --旧 <文件> --新 <文件> [--上游文件 <名称>] [--编号 CH-01] [--out <json>]
    python 依赖重做.py 依赖图 --登记 <json>
    python 依赖重做.py 失效集 --变更清单 <json> --登记 <json> [--重做后指纹 <json>] [--out <json>]
    python 依赖重做.py 档位 --变更清单 <json> [--全量条数 <n>] [--结构变更 <json>] [--拿不准] [--out <json>]
    python 依赖重做.py 校验登记 --登记 <json>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from 条目指纹 import (  # noqa: E402
    FP_VER, change_list_fp, collection_digest, diff_items, entry_fingerprints, fp_v0_text,
    fp_v1_item, items_from_file, items_from_text, verify_items,
)
from 引用登记 import (  # noqa: E402
    LEVELS, 规范化, 校验登记, 自事件抽取, 规范引用, 规范记录,
)
from 依赖图 import 依赖环, 建图, 环检测, 求失效集, 拓扑顺序  # noqa: E402
from 重做档位 import STRUCT_MARKS, 参数表, 判定, 读取参数, 阈值  # noqa: E402


def _条目(source, *, 名称: str = "条目") -> dict:
    if isinstance(source, dict):
        return {str(k): str(v) for k, v in source.items()}
    s = str(source)
    p = Path(s)
    if p.is_file():
        return items_from_file(p)
    if "\n" in s or s.strip().startswith("|"):
        return items_from_text(s)
    raise ValueError("%s来源不是文件也不是条目表：%s" % (名称, s[:80]))


def 补齐基线(旧, 旧台账: dict | None = None) -> dict:
    """旧版无指纹底账时补建一次基线指纹 fp_ver=1；旧台账旧值按 fp_ver=0 引用，不混用。"""
    items = _条目(旧, 名称="旧版")
    fps = entry_fingerprints(items)
    out = {"fp_ver": FP_VER, "基线指纹": fps["条目"], "基线条数": len(items),
           "集合摘要": collection_digest(items)}
    if isinstance(旧台账, dict) and 旧台账:
        out["旧值引用"] = {str(k): {"旧指纹": str(v), "fp_ver": 0} for k, v in 旧台账.items()}
    return out


def 变更清单(旧, 新, *, 上游文件: str = "", 编号: str = "CH-01") -> dict:
    """按条目编号对齐旧版与现行版产出变更清单，含变更清单指纹。"""
    old_items = _条目(旧, 名称="旧版")
    new_items = _条目(新, 名称="现行版")
    cl = {"编号": str(编号 or "CH-01"), "上游文件": str(上游文件 or "")}
    cl.update(diff_items(old_items, new_items))
    cl["变更清单指纹"] = change_list_fp(cl)
    return cl


def 失效结果(变更清单数据: dict, 登记记录, 重做后指纹: dict | None = None) -> dict:
    """求失效集并附三档判定；有环时返回异常读数。"""
    try:
        res = 求失效集(变更清单数据, 登记记录, 重做后指纹)
    except 依赖环 as exc:
        return {"通过": False, "异常": "依赖环", "环": exc.环, "说明": str(exc), "失效集": []}
    chk = 校验登记(登记记录)
    档 = 判定(变更清单数据, 底账检查=chk)
    res["通过"] = True
    res["档位"] = 档["档位"]
    res["档位理由"] = 档["理由"]
    res["底账检查"] = chk
    return res


def 依赖登记校验(产出编号: str, 引用条目) -> tuple:
    """依赖登记命令的参数校验：引用条目可解析并带指纹。"""
    refs = 引用条目
    if isinstance(refs, str):
        try:
            refs = json.loads(refs)
        except Exception:
            return False, {"原因码": "引用条目不可解析", "说明": "引用条目不是合法 JSON"}
    try:
        rec = 规范记录({"产出编号": str(产出编号 or ""), "引用条目编号与指纹": refs})
    except ValueError as exc:
        return False, {"原因码": "引用条目不可解析", "说明": str(exc)}
    return True, {"产出编号": rec["条目编号"], "引用条目编号与指纹": rec["引用"],
                  "指纹规则版本": FP_VER}


def 依赖重算校验(产出编号: str, 失效集, *, 变更清单数据: dict | None = None,
                登记记录=None, 重做后指纹: dict | None = None) -> tuple:
    """依赖重算命令的参数校验：失效集非空、引用底账齐，按变更清单复算失效集。"""
    fx = 失效集
    if isinstance(fx, str):
        try:
            fx = json.loads(fx)
        except Exception:
            return False, {"原因码": "依赖失效集为空", "说明": "失效集不是合法 JSON"}
    if 登记记录 is not None:
        chk = 校验登记(登记记录)
        if not chk["通过"]:
            return False, {"原因码": "引用条目不可解析",
                           "说明": "引用底账缺失或不可解析，按三档整步重做", "底账检查": chk}
        if not 规范化(登记记录):
            return False, {"原因码": "引用条目不可解析",
                           "说明": "引用登记底账为空，按三档整步重做", "底账检查": chk}
    if isinstance(变更清单数据, dict) and 登记记录 is not None:
        try:
            res = 求失效集(变更清单数据, 登记记录, 重做后指纹)
        except 依赖环 as exc:
            return False, {"原因码": "状态组合非法", "说明": str(exc) + "，按三档整步重做",
                           "档位": "三档", "环": exc.环}
        ids = [x["条目编号"] for x in res["失效集"]]
        if not ids:
            return False, {"原因码": "依赖失效集为空", "说明": "按变更清单复算失效集为空"}
        return True, {"产出编号": str(产出编号 or ""), "变更清单编号": str(变更清单数据.get("编号", "")),
                      "失效集": ids, "失效明细": res["失效集"], "拓扑顺序": res["拓扑顺序"],
                      "重复去重数": res["重复去重数"], "指纹规则版本": FP_VER}
    if not isinstance(fx, list) or not fx:
        return False, {"原因码": "依赖失效集为空", "说明": "失效集为空"}
    ids = []
    for x in fx:
        if isinstance(x, dict):
            iid = str(x.get("条目编号", "") or "").strip()
        else:
            iid = str(x or "").strip()
        if not iid:
            return False, {"原因码": "引用条目不可解析", "说明": "失效集条目缺条目编号"}
        ids.append(iid)
    if 产出编号 and 登记记录 is not None:
        recs = 规范化(登记记录)
        if not any(r["条目编号"] == str(产出编号) for r in recs):
            return False, {"原因码": "引用条目不可解析", "说明": "产出 %s 无依赖登记底账" % 产出编号}
    return True, {"产出编号": str(产出编号 or ""), "失效集": ids, "指纹规则版本": FP_VER}


def 五级登记校验(记录列表) -> dict:
    return 校验登记(记录列表)


def _json_out(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__.strip().splitlines()[-6])
        return 2
    sub, rest = argv[0], argv[1:]
    if sub == "参数":
        if rest:
            print(json.dumps({"逻辑名": rest[0], "值": 读取参数(rest[0])}, ensure_ascii=False))
        else:
            print(_json_out({"参数": 参数表(), "重做阈值": 阈值()}))
        return 0
    if sub == "基线":
        ap = argparse.ArgumentParser(prog="依赖重做.py 基线")
        ap.add_argument("--旧", required=True)
        ap.add_argument("--旧台账", default="")
        ap.add_argument("--out", default="")
        a = ap.parse_args(rest)
        try:
            ledger = json.loads(Path(a.旧台账).read_text(encoding="utf-8")) if a.旧台账 else None
            res = 补齐基线(a.旧, ledger)
        except Exception as exc:
            print("补建基线失败：%s" % exc)
            return 2
        txt = _json_out(res)
        print(txt)
        if a.out:
            Path(a.out).write_text(txt + "\n", encoding="utf-8")
        return 0
    if sub == "变更清单":
        ap = argparse.ArgumentParser(prog="依赖重做.py 变更清单")
        ap.add_argument("--旧", required=True)
        ap.add_argument("--新", required=True)
        ap.add_argument("--上游文件", default="")
        ap.add_argument("--编号", default="CH-01")
        ap.add_argument("--out", default="")
        a = ap.parse_args(rest)
        try:
            res = 变更清单(a.旧, a.新, 上游文件=a.上游文件, 编号=a.编号)
        except Exception as exc:
            print("变更清单失败：%s" % exc)
            return 2
        txt = _json_out(res)
        print(txt)
        if a.out:
            Path(a.out).write_text(txt + "\n", encoding="utf-8")
        return 0
    if sub == "依赖图":
        ap = argparse.ArgumentParser(prog="依赖重做.py 依赖图")
        ap.add_argument("--登记", required=True)
        a = ap.parse_args(rest)
        recs = json.loads(Path(a.登记).read_text(encoding="utf-8"))
        try:
            g = 建图(recs)
            cyc = 环检测(g)
            out = {"节点数": len(g["节点"]), "边数": len(g["边"]), "环": cyc}
            if not cyc:
                out["拓扑顺序"] = 拓扑顺序(g)
            print(_json_out(out))
            return 0 if not cyc else 1
        except ValueError as exc:
            print("依赖图不合：%s" % exc)
            return 1
    if sub == "失效集":
        ap = argparse.ArgumentParser(prog="依赖重做.py 失效集")
        ap.add_argument("--变更清单", required=True)
        ap.add_argument("--登记", required=True)
        ap.add_argument("--重做后指纹", default="")
        ap.add_argument("--out", default="")
        a = ap.parse_args(rest)
        cl = json.loads(Path(a.变更清单).read_text(encoding="utf-8"))
        reg = json.loads(Path(a.登记).read_text(encoding="utf-8"))
        rf = json.loads(Path(a.重做后指纹).read_text(encoding="utf-8")) if a.重做后指纹 else None
        res = 失效结果(cl, reg, rf)
        txt = _json_out(res)
        print(txt)
        if a.out:
            Path(a.out).write_text(txt + "\n", encoding="utf-8")
        return 0 if res.get("通过") else 1
    if sub == "档位":
        ap = argparse.ArgumentParser(prog="依赖重做.py 档位")
        ap.add_argument("--变更清单", required=True)
        ap.add_argument("--全量条数", type=int, default=0)
        ap.add_argument("--结构变更", default="")
        ap.add_argument("--底账检查", default="")
        ap.add_argument("--拿不准", action="store_true")
        ap.add_argument("--out", default="")
        a = ap.parse_args(rest)
        cl = json.loads(Path(a.变更清单).read_text(encoding="utf-8"))
        sm = json.loads(Path(a.结构变更).read_text(encoding="utf-8")) if a.结构变更 else None
        ck = json.loads(Path(a.底账检查).read_text(encoding="utf-8")) if a.底账检查 else None
        res = 判定(cl, 全量条数=a.全量条数 or None, 结构变更=sm, 底账检查=ck, 拿不准=a.拿不准)
        txt = _json_out(res)
        print(txt)
        if a.out:
            Path(a.out).write_text(txt + "\n", encoding="utf-8")
        return 0
    if sub == "校验登记":
        ap = argparse.ArgumentParser(prog="依赖重做.py 校验登记")
        ap.add_argument("--登记", required=True)
        a = ap.parse_args(rest)
        recs = json.loads(Path(a.登记).read_text(encoding="utf-8"))
        res = 校验登记(recs)
        print(_json_out(res))
        return 0 if res["通过"] else 1
    print("未知子命令：%s" % sub)
    return 2


if __name__ == "__main__":
    sys.exit(main())
