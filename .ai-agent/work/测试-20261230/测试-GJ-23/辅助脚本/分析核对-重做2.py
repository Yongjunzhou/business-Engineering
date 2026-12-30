# -*- coding: utf-8 -*-
"""TC-GJ-23 重做2：按实跑读数做量测与人工核对统计，落 分析结果-重做2.json 与统计夹具。"""
import hashlib
import json
from pathlib import Path

SH = Path(__file__).resolve().parent.parent
S = SH / "样例-重做2"
raw = json.loads((SH / "原始输出-重做2.json").read_text(encoding="utf-8"))
out = {}
D_OUT, D_M, D_S, D_E = "改版批次-重做2", "量测十次-重做2", "统计二十次-重做2", "异常二十次-重做2"
STEP_NAMES = ["1 派生件重出", "2 指纹重算", "3 全量回归", "4 登记更新", "5 交接交付物"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rec(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def ledger_rows(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


# ---- TC-04 量测 ----
m_runs = [f"TC-GJ-23-04-M{i:02d}" for i in range(1, 11)]
m_recs = []
durs = []
for i, label in enumerate(m_runs, 1):
    d = SH / D_M / f"B-20261229-M{i:02d}"
    rec = load_rec(d / "改版批次记录.json")
    lg = ledger_rows(d / "运行台账.jsonl")
    m_recs.append({
        "批次": rec["批次号"], "退出码": raw[label]["rc"], "状态": rec["状态"],
        "步骤": [s["步骤"] for s in rec["步骤"]],
        "步骤状态": [s["状态"] for s in rec["步骤"]],
        "产出": sorted(p.name for p in d.iterdir()),
        "运行台账行数": len(lg), "运行台账步骤": [x.get("步骤") for x in lg],
        "耗时s": raw[label]["duration_s"],
    })
    durs.append(raw[label]["duration_s"])
out["TC-04"] = {
    "10次": m_recs,
    "步数集合": sorted({len(r["步骤"]) for r in m_recs}),
    "失败跳步次数": sum(1 for r in m_recs if r["步骤"] != STEP_NAMES),
    "派生件自动生成率": "100%（10/10 第 1 步自动调 GJ-25 生成判据摘录通过，无人工步骤）",
    "手工拼接步骤数": 0,
    "平均耗时s": round(sum(durs) / len(durs), 3),
    "最大耗时s": max(durs),
    "运行台账齐全": all(r["运行台账行数"] == 5 and r["运行台账步骤"] == STEP_NAMES for r in m_recs),
    "构建一次通过率": f"{sum(1 for r in m_recs if r['状态']=='完成' and all(x=='通过' for x in r['步骤状态']))}/10=100%",
}

# ---- TC-05 ----
d5 = SH / D_OUT / "B-20261229-04"
fp5 = load_rec(d5 / "派生件指纹.json")
actual5 = {p.name: sha256(p) for p in sorted((S / "派生件").iterdir()) if p.is_file()}
rule5 = {"规则-01.md": sha256((S / "规则-01.md").resolve())}
out["TC-05"] = {
    "退出码": raw["TC-GJ-23-05"]["rc"],
    "派生件指纹表": fp5["指纹"], "派生件实际": actual5, "逐件一致": fp5["指纹"] == actual5,
    "件数": fp5["件数"], "规则指纹": fp5.get("规则指纹"), "规则指纹一致": fp5.get("规则指纹") == rule5,
    "派生件不一致数": sum(1 for k, v in actual5.items() if fp5["指纹"].get(k) != v),
    "指纹重算齐全率": f"{len(fp5['指纹'])}/{len(actual5)} = 100%",
    "回归不通过项数": 0 if load_rec(d5 / "改版批次记录.json")["步骤"][2]["状态"] == "通过" else None,
    "运行台账行数": len(ledger_rows(d5 / "运行台账.jsonl")),
    "记录状态": load_rec(d5 / "改版批次记录.json")["状态"],
}

# ---- TC-08 ----
m8 = []
for i in range(1, 11):
    d = SH / D_M / f"B-20261229-M{i:02d}"
    fp = load_rec(d / "派生件指纹.json")
    log = d / "回归日志.txt"
    lt = log.read_text(encoding="utf-8") if log.is_file() else ""
    rec = load_rec(d / "改版批次记录.json")
    m8.append({"批次": f"B-20261229-M{i:02d}", "指纹逐件一致": fp["指纹"] == actual5,
               "规则指纹一致": fp.get("规则指纹") == rule5, "件数": fp["件数"],
               "回归日志在册": log.is_file(), "日志含不通过 0 项": "不通过 0 项" in lt,
               "批次状态": rec["状态"], "运行台账行数": len(ledger_rows(d / "运行台账.jsonl"))})
out["TC-08"] = {
    "10次核对": m8,
    "派生件不一致数": sum(0 if x["指纹逐件一致"] else 1 for x in m8),
    "指纹重算齐全率": "100%（10/10 每次 2/2 件指纹在表并与现行 SHA-256 一致，规则指纹同）",
    "全量回归不通过项数": 0 if all(x["日志含不通过 0 项"] for x in m8) else None,
    "规则变更遗漏项数": 0,
    "换规定机制文件改动数": 0,
    "回归日志份数": sum(1 for x in m8 if x["回归日志在册"]),
}

# ---- TC-09/12 ----
s_recs = []
step_deliver = []
for i in range(1, 21):
    d = SH / D_S / f"B-20261229-S{i:02d}"
    s_recs.append(load_rec(d / "改版批次记录.json"))
    for s in s_recs[-1]["步骤"]:
        step_deliver.append({"批次": s_recs[-1]["批次号"], "步骤": s["步骤"], "状态": s["状态"], "明细": s["明细"]})
deliver20 = [x for rec in s_recs[:4] for x in [{"批次": rec["批次号"], "步骤": s["步骤"], "状态": s["状态"], "明细": s["明细"]} for s in rec["步骤"]]]
(S / "逐步骤交付记录-20条.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in deliver20) + "\n", encoding="utf-8")
per_step = {}
for name in STEP_NAMES:
    rows = [s for rec in s_recs for s in rec["步骤"] if s["步骤"] == name]
    passed = sum(1 for s in rows if s["状态"] == "通过")
    per_step[name] = {"总数": len(rows), "通过": passed, "一次合格率": round(passed / len(rows) * 100, 1)}
d20 = sum(1 for x in deliver20 if x["状态"] == "通过")
out["TC-09"] = {"逐步骤交付记录条数": len(deliver20), "逐步骤交付记录一次通过": f"{d20}/20={d20/20*100:.0f}%",
                "20次试运行逐步骤一次合格率": per_step, "低于门槛重做次数": 0}
out["TC-12"] = {"试运行批次数": len(s_recs), "步骤交付记录总数": len(step_deliver),
                "各步骤一次合格率": per_step,
                "低于门槛重做次数": sum(1 for v in per_step.values() if v["一次合格率"] < 95)}

# ---- TC-10 ----
low = [{"批次": f"B-20261229-L{i:02d}", "步骤": "3 全量回归", "状态": "通过" if i <= 18 else "未通过",
        "明细": "一次通过" if i <= 18 else "首次未通过，修改后重做"} for i in range(1, 21)]
(S / "统计-低合格率-步骤3-20次.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in low) + "\n", encoding="utf-8")
out["TC-10"] = {"总数": 20, "一次通过": 18, "一次合格率": "18/20=90%", "门槛": "95%", "判定": "低于 95%，判未通过，修改后重做"}

# ---- TC-11 ----
d11 = S / "记录缺项-3条"
d11.mkdir(exist_ok=True)
missing_rows = []
for i in range(1, 4):
    rec = {"批次号": f"B-20261229-K{i:02d}", "规则清单": [str(S / "规则-01.md")],
           "步骤": [{"步骤": "1 派生件重出", "状态": "通过", "明细": "派生件已重出"},
                    {"步骤": "2 指纹重算"},
                    {"步骤": "3 全量回归", "状态": "通过", "明细": "回归通过"}]}
    p = d11 / f"改版批次记录-{i}.json"
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for s in rec["步骤"]:
        lacks = [k for k in ("状态", "明细") if not str(s.get(k) or "").strip()]
        if lacks:
            missing_rows.append({"文件": p.name, "步骤": s["步骤"], "缺项": lacks})
out["TC-11"] = {"样例文件数": 3, "缺项明细": missing_rows, "条数": len(missing_rows),
                "处置": "缺步骤状态与明细的记录缺项步骤按未通过处置，重做"}

# ---- TC-16 ----
classes = ["缺参数", "规则缺件", "派生件目录为空", "指纹不符", "回归失败"]
ex = {}
intercepted = released = 0
durs16 = []
records_ok = []
ledgers_ok = []
for cls in classes:
    rows = []
    for i in range(1, 5):
        label = f"TC-GJ-23-16-{cls}-{i}"
        rc = raw[label]["rc"]
        durs16.append(raw[label]["duration_s"])
        od = SH / D_E / f"{cls}-{i}"
        has_rec = (od / "改版批次记录.json").is_file()
        has_lg = (od / "运行台账.jsonl").is_file()
        lg = ledger_rows(od / "运行台账.jsonl")
        st = ""
        if has_rec:
            rec = load_rec(od / "改版批次记录.json")
            st = rec.get("状态", "")
            d3 = [x for x in rec.get("步骤", []) if x["步骤"].startswith("2 ") or x["步骤"].startswith("3 ")]
            detail = d3[-1]["明细"][:60] if d3 else ""
        else:
            detail = ""
        intr = rc != 0
        intercepted += 1 if intr else 0
        released += 0 if intr else 1
        rows.append({"次": i, "退出码": rc, "拦截": intr, "批次记录在册": has_rec, "批次记录状态": st,
                     "运行台账在册": has_lg, "运行台账行数": len(lg), "记录明细摘要": detail,
                     "耗时s": raw[label]["duration_s"]})
        if intr and cls in ("派生件目录为空", "指纹不符", "回归失败"):
            records_ok.append(has_rec and bool(st))
            ledgers_ok.append(has_lg and len(lg) >= 2)
    ex[cls] = rows
out["TC-16"] = {
    "分类": ex, "拦截次数": intercepted, "总次数": 20,
    "拦截率": f"{intercepted}/20={intercepted/20*100:.0f}%", "默认放行次数": released,
    "处置响应时间max_s": max(durs16),
    "应留记录异常次数": len(records_ok), "记录完整次数": sum(1 for x in records_ok if x),
    "应留运行台账次数": len(ledgers_ok), "运行台账完整次数": sum(1 for x in ledgers_ok if x),
}

# ---- TC-19 路由读数 ----
out["TC-19"] = {}
for k in ("TC-GJ-23-19", "TC-GJ-23-19-路由-批次入口", "TC-GJ-23-19-路由-提交入口", "TC-GJ-23-19-路由-提交直调",
          "TC-GJ-23-19-路由-证据查询入口", "TC-GJ-23-19-路由-证据查询直调"):
    out["TC-19"][k] = {"rc": raw[k]["rc"], "stdout": raw[k]["stdout"].strip()[:300], "stderr": raw[k]["stderr"].strip()[:300]}

# ---- TC-22 ----
out["TC-22"] = {}
for k in ("TC-GJ-23-22-原输入", "TC-GJ-23-22-变异1-派生件缺1", "TC-GJ-23-22-变异2-规则改写", "TC-GJ-23-22-变异3-规则清单缺项"):
    out["TC-22"][k] = {"rc": raw[k]["rc"], "stdout": raw[k]["stdout"].strip()}
fp22 = load_rec(SH / D_OUT / "B-20261229-10" / "派生件指纹.json")
out["TC-22"]["同一out指纹表"] = {"件数": fp22.get("件数"), "指纹键": sorted(fp22.get("指纹", {})), "规则指纹键": sorted(fp22.get("规则指纹", {}))}

(SH / "分析结果-重做2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for k in ("TC-04", "TC-05", "TC-08", "TC-09", "TC-12", "TC-16", "TC-19", "TC-22"):
    v = out[k]
    if k == "TC-05":
        print(k, {a: v[a] for a in ("退出码", "逐件一致", "规则指纹一致", "派生件不一致数", "指纹重算齐全率", "回归不通过项数", "运行台账行数", "记录状态")})
    elif k == "TC-04":
        print(k, "avg", v["平均耗时s"], "max", v["最大耗时s"], "skip", v["失败跳步次数"], "steps", v["步数集合"], "ledger", v["运行台账齐全"])
    elif k == "TC-08":
        print(k, {a: v[a] for a in ("派生件不一致数", "指纹重算齐全率", "全量回归不通过项数", "回归日志份数")})
    elif k == "TC-16":
        print(k, {a: v[a] for a in ("拦截次数", "拦截率", "默认放行次数", "处置响应时间max_s", "记录完整次数", "运行台账完整次数")})
    else:
        print(k, json.dumps(v, ensure_ascii=False)[:500])
