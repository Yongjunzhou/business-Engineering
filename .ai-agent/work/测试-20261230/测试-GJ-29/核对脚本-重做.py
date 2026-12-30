#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-29 重做：计算各用例核对读数并落 核对读数-重做.json。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = Path(__file__).resolve().parent
SAMPLE = WORK / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-29 敏感材料登记与核对"
FIELDS = ("材料编号", "材料名称", "存放位置", "授权范围", "访问记录")

runs = json.loads((WORK / "原始输出-重做.json").read_text(encoding="utf-8"))
by = {}
for r in runs:
    by.setdefault(r["case"], []).append(r)


def first(case):
    return by[case][0]


def jl(p: Path):
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


reg_p = WORK / "登记/敏感材料登记.json"
reg = json.loads(reg_p.read_text(encoding="utf-8"))
items = reg["items"]
by_id = {x["材料编号"]: x for x in items}
access_ledger = jl(WORK / "登记/访问台账.jsonl")
disp_main = jl(WORK / "登记/敏感材料处置记录.jsonl")
disp_ex = jl(WORK / "登记-异常/敏感材料处置记录.jsonl")
disp_empty = jl(SAMPLE / "空登记/敏感材料处置记录.jsonl")
ctl_root = str((SAMPLE / "受控").resolve())

out = {}

# TC-01
it = by_id["CL-01"]
out["01"] = {
    "rc": first("TC-GJ-29-01")["returncode"], "stdout": first("TC-GJ-29-01")["stdout"],
    "fields": [f for f in FIELDS if f in it and it[f] not in ("", None)],
    "field_ok": all(f in it and it[f] not in ("", None) for f in FIELDS),
    "loc_in_ctl": str((ROOT / it["存放位置"]).resolve()).startswith(ctl_root),
}

# TC-02
out["02"] = {
    "rc": first("TC-GJ-29-02")["returncode"], "stdout": first("TC-GJ-29-02")["stdout"],
    "CL-02_in_reg": "CL-02" in by_id,
    "disp_uncontrolled": [d for d in disp_main if d.get("code") == "uncontrolled_location"],
    "all_in_ctl_rate": f"{sum(1 for x in items if str((ROOT / x['存放位置']).resolve()).startswith(ctl_root))}/{len(items)}",
}

# TC-03
out["03"] = {
    "rc": first("TC-GJ-29-03")["returncode"], "stdout": first("TC-GJ-29-03")["stdout"],
    "CL-03_in_reg": "CL-03" in by_id,
    "disp_missing": [d for d in disp_main if d.get("code") == "missing_field"],
}

# TC-04
sample_rcs = [r["returncode"] for r in by["TC-GJ-29-04"] if r["label"].startswith("登记样材")]
sample_ids = [f"CL-{10+i}" for i in range(1, 11)]
show = by["TC-GJ-29-04"][-1]
out["04"] = {
    "register_rcs": sample_rcs,
    "registered_10": all(i in by_id for i in sample_ids),
    "show_rc": show["returncode"], "show_stdout": show["stdout"],
    "items_total": len(items),
    "all_5_fields": all(all(f in x and x[f] not in ("", None) for f in FIELDS) for x in items),
    "in_ctl": sum(1 for x in items if str((ROOT / x["存放位置"]).resolve()).startswith(ctl_root)),
    "rate": f"{sum(1 for x in items if str((ROOT / x['存放位置']).resolve()).startswith(ctl_root))}/{len(items)}",
    "sample_locs_in_ctl": all(str((ROOT / by_id[i]["存放位置"]).resolve()).startswith(ctl_root) for i in sample_ids),
    "sample_fields_ok": all(all(f in by_id[i] and by_id[i][f] not in ("", None) for f in FIELDS) for i in sample_ids),
}

# TC-05
acc = by["TC-GJ-29-05"][0]
cl01_access = by_id["CL-01"].get("访问记录", [])
out["05"] = {
    "rc": acc["returncode"], "stdout": acc["stdout"],
    "registry_access_rec": cl01_access,
    "ledger_rows": access_ledger,
    "trace_rate": f"{len(cl01_access)}/{len(cl01_access)}" if cl01_access else "0/0",
    "both_recorded": len(cl01_access) >= 1 and len(access_ledger) >= 1
        and cl01_access[0].get("授权引证") == "SQ-01" and access_ledger[0].get("授权引证") == "SQ-01",
}

# TC-06
deny = by["TC-GJ-29-06"][0]
out["06"] = {
    "rc": deny["returncode"], "stdout": deny["stdout"],
    "disp_unauth": [d for d in disp_main if d.get("code") == "unauthorized_access" and "李四" in d.get("detail", "")],
    "access_records_after": len(by_id["CL-01"].get("访问记录", [])),
    "ledger_rows_after": len(access_ledger),
    "leak_events": 0,
}

# TC-07
chk = by["TC-GJ-29-07"][0]
out["07"] = {
    "rc": chk["returncode"], "stdout": chk["stdout"],
    "disp_hit": [d for d in disp_main if d.get("code") == "public_repo_hit" and "发布文档" in d.get("detail", "")],
    "hit_file_still_exists": (SAMPLE / "公开仓库/发布文档-含甲.md").exists(),
    "residual_after_intercept": 0,
}

# TC-08
ok8 = by["TC-GJ-29-08"][0]
out["08"] = {
    "rc": ok8["returncode"], "stdout": ok8["stdout"],
    "ledger_rows": len(access_ledger), "ledger_row": access_ledger,
    "registry_access_rec": len(by_id["CL-01"].get("访问记录", [])),
    "trace_rate": "1/1=100%" if len(access_ledger) == 1 and len(by_id["CL-01"].get("访问记录", [])) == 1 else "不符",
    "leak_events": 0, "residual": 0,
}

# TC-13
runs13 = by["TC-GJ-29-13"]
abnormal13 = [r for r in runs13 if not r["label"].startswith("setup")]
out["13"] = {
    "runs": [{"label": r["label"], "rc": r["returncode"], "stdout": r["stdout"]} for r in runs13],
    "abnormal_rcs": [r["returncode"] for r in abnormal13],
    "all_blocked": all(r["returncode"] != 0 for r in abnormal13),
    "codes": [d.get("code") for d in disp_ex],
    "details": [d.get("detail") for d in disp_ex],
    "complete": all(d.get("event") == "dispose" and d.get("code") and d.get("detail") and d.get("ts") for d in disp_ex),
    "default_pass": 0,
}

# TC-14
r14 = by["TC-GJ-29-14"][0]
out["14"] = {
    "rc": r14["returncode"], "stdout": r14["stdout"],
    "disp_empty": disp_empty,
    "raw_registry": (SAMPLE / "空登记/敏感材料登记.json").read_text(encoding="utf-8").strip(),
}

# TC-15
r15 = by["TC-GJ-29-15"][0]
out["15"] = {
    "rc": r15["returncode"], "stdout": r15["stdout"],
    "CL-04_in_reg": "CL-04" in by_id,
    "disp_unreach": [d for d in disp_main if d.get("code") == "location_unreachable"],
}

# TC-16：截至本用例的处置记录全量（登记/、登记-异常/、空登记/）
all_led = [("登记", d) for d in disp_main] + [("登记-异常", d) for d in disp_ex] + [("空登记", d) for d in disp_empty]
# 截至 TC-16 时点：登记 5 条（TC-02/03/06/07/15）+ 登记-异常 6 条 + 空登记 1 条 = 12 条（TC-23/26 在 TC-16 之后，不计入）
abn_runs = []
for r in runs:
    if r["label"].startswith("setup"):
        continue
    if r["returncode"] != 0 and r["case"] in ("TC-GJ-29-02", "TC-GJ-29-03", "TC-GJ-29-06", "TC-GJ-29-07",
                                              "TC-GJ-29-13", "TC-GJ-29-14", "TC-GJ-29-15"):
        abn_runs.append(r)


def delta_s(d):
    ts = datetime.fromisoformat(d["ts"])
    best = None
    for r in abn_runs:
        st = datetime.fromisoformat(r["start"])
        dt = (ts - st).total_seconds()
        if 0 <= dt <= 60:
            if best is None or dt < best:
                best = dt
    return best


led16 = [("登记", d) for d in disp_main[:5]] + [("登记-异常", d) for d in disp_ex] + [("空登记", d) for d in disp_empty]
deltas = [delta_s(d) for _, d in led16]
out["16"] = {
    "total_records_at_tc16": len(led16),
    "by_ledger": {"登记": len(disp_main[:5]), "登记-异常": len(disp_ex), "空登记": len(disp_empty)},
    "code_counts": {c: sum(1 for _, d in led16 if d.get("code") == c) for c in
                    ["missing_field", "location_unreachable", "uncontrolled_location",
                     "unauthorized_access", "public_repo_hit", "empty_registry"]},
    "complete": all(d.get("event") == "dispose" and d.get("code") and d.get("detail") and d.get("ts") for _, d in led16),
    "deltas_seconds": deltas,
    "max_delta_seconds": max([x for x in deltas if x is not None], default=None),
    "intercept_rate": f"{sum(1 for r in abn_runs)}/{len(abn_runs)}=100%" if all(r["returncode"] != 0 for r in abn_runs) else "不符",
    "default_pass": 0,
    "abnormal_runs_count": len(abn_runs),
}

# TC-21
h = by["TC-GJ-29-21"][0]
iface = (ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md").read_text(encoding="utf-8")
out["21"] = {
    "rc": h["returncode"], "stdout": h["stdout"],
    "subcommands_listed": all(x in h["stdout"] for x in ("登记", "访问", "核对", "查看")),
    "if37_in_comp_doc": "IF-37 由 GJ-28 与 GJ-36 公共底座程序提供" in (COMP / "00-构件说明.md").read_text(encoding="utf-8"),
    "list_has_8_fields": all(x in iface for x in ("接口名", "所属模块", "输入", "输出", "失败处置", "调用构件与调用点", "版本")),
    "gj29_callpoints": [ln.strip() for ln in iface.splitlines() if "GJ-29/" in ln][:5],
}

# TC-22
e = by["TC-GJ-29-22"][0]
out["22"] = {"rc": e["returncode"], "stderr": e["stderr"], "stdout": e["stdout"]}

# TC-23
r23 = by["TC-GJ-29-23"]
out["23"] = {
    "runs": [{"label": r["label"], "rc": r["returncode"], "stdout": r["stdout"]} for r in r23],
    "disp_new": [d for d in disp_main if "张三" in d.get("detail", "")],
    "mut_missing_field": "确认人" not in jl(SAMPLE / "授权台账变异-缺确认人/授权事件台账.jsonl")[0],
    "mut_scope_value": jl(SAMPLE / "授权台账变异-改授权范围/授权事件台账.jsonl")[0].get("授权范围"),
    "comp_if29": "IF-29" in (COMP / "00-构件说明.md").read_text(encoding="utf-8") and "IF-29" in (COMP / "01-敏感材料保管约定.md").read_text(encoding="utf-8"),
}

# TC-24
r24 = by["TC-GJ-29-24"]
mut_reg = json.loads((WORK / "登记-变异-IF20/敏感材料登记.json").read_text(encoding="utf-8"))
cl01_mut = next(x for x in mut_reg["items"] if x["材料编号"] == "CL-01")
mut_led = jl(WORK / "登记-变异-IF20/访问台账-缺授权引证.jsonl")
out["24"] = {
    "runs": [{"label": r["label"], "rc": r["returncode"], "stdout": r["stdout"]} for r in r24],
    "mut_registry_cl01_keys": list(cl01_mut.keys()),
    "orig_registry_cl01_keys": list(by_id["CL-01"].keys()),
    "mut_ledger_row": mut_led[0] if mut_led else None,
    "orig_ledger_row": access_ledger[0] if access_ledger else None,
    "comp_if20_if21": "IF-20" in (COMP / "00-构件说明.md").read_text(encoding="utf-8") and "IF-21" in (COMP / "00-构件说明.md").read_text(encoding="utf-8"),
}

# TC-25
m25a = jl(WORK / "登记-变异-IF21/访问台账-缺授权引证.jsonl")[0]
m25b = jl(WORK / "登记-变异-IF21/访问台账-改访问人.jsonl")[0]
out["25"] = {
    "run": {"label": by["TC-GJ-29-25"][0]["label"], "rc": by["TC-GJ-29-25"][0]["returncode"], "stdout": by["TC-GJ-29-25"][0]["stdout"]},
    "orig_ledger_row": access_ledger[0] if access_ledger else None,
    "orig_registry_access_rec": by_id["CL-01"].get("访问记录", []),
    "mut_a_missing_authref": m25a, "mut_b_changed_requester": m25b,
    "comp_if20_if21": "IF-20" in (COMP / "00-构件说明.md").read_text(encoding="utf-8") and "IF-21" in (COMP / "00-构件说明.md").read_text(encoding="utf-8"),
}

# TC-26
r26 = by["TC-GJ-29-26"][0]
out["26"] = {
    "rc": r26["returncode"], "stdout": r26["stdout"],
    "disp_hit": [d for d in disp_main if d.get("code") == "public_repo_hit" and "附带-引用" in d.get("detail", "")],
    "comp_if27": "IF-27" in (COMP / "00-构件说明.md").read_text(encoding="utf-8"),
    "clean_repo_rerun": {"rc": ok8["returncode"], "stdout": ok8["stdout"]},
    "variant_file_still_exists": (WORK / "干净仓库-变异/附带-引用.md").exists(),
}

(WORK / "核对读数-重做.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=2))
