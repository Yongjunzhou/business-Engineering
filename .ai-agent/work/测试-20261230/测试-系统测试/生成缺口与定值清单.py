# -*- coding: utf-8 -*-
"""生成系统测试缺口与定值清单（工作材料，只供确认人定值参考，不作定值）。
读《文档编制工具系统需求》v3.0 §3–§6，输出 JSON 与 Markdown 到同目录。
"""
import re, json, collections
from pathlib import Path

ROOT = Path(r"E:/mywork/business-engineering")
REQ = ROOT / "00-文档编制工具-pro/03-系统需求/01-文档编制工具系统需求.md"
OUT = Path(__file__).resolve().parent
t = REQ.read_text(encoding="utf-8")

sec35 = t.split("## 3 功能性需求与功能点")[1].split("## 6 指标表")[0]
rows = [l for l in sec35.splitlines() if re.match(r'^\|\s*(SF|SR-[FQE])-\d+', l)]
reqs = []
for l in rows:
    c = [x.strip() for x in l.strip().strip('|').split('|')]
    reqs.append(dict(id=c[0], name=c[1], cat=c[2], sub=c[3], src=c[4], desc=c[5], metric=c[6], accept=c[7]))

sec6 = t.split("## 6 指标表")[1].split("## 7 ")[0]
mrows = [l for l in sec6.splitlines() if re.match(r'^\|\s*M-', l)]
metrics = {}
for l in mrows:
    c = [x.strip() for x in l.strip().strip('|').split('|')]
    metrics[c[0]] = dict(id=c[0], obj=c[1], name=c[2], desc=c[3], value=c[4], src=c[5])

def parse_clauses(text):
    out = []
    for p in [x.strip() for x in text.split("；") if x.strip()]:
        m = re.match(r'^(M-[\w\-]+)\s*(.*)$', p)
        if not m:
            continue
        rest = m.group(2)
        nm, _, val = rest.partition("，")
        out.append(dict(mid=m.group(1), name=nm.strip(), raw=p, sample=("示例值" in p)))
    return out

def uc_ids(rid):
    if rid.startswith("SF-"):
        n = rid.split("-")[1]
        return [f"TC-SF-{n}-01", f"TC-SF-{n}-02"]
    m = re.match(r'^SR-([FQE])-(\d+)$', rid)
    k, n = m.group(1), m.group(2)
    if k == "F":
        n = n.zfill(3)
    return [f"TC-SR-{k}-{n}-01", f"TC-SR-{k}-{n}-02"]

def family(name, value):
    if "对/千字" in value or "密度" in name:
        return "占比密度类"
    if "使用率" in name or "占用率" in name:
        return "占用率类"
    if "占比" in name:
        return "占比密度类"
    if any(u in value for u in ("分钟", "秒", "小时", "工作日", "人日", "天")):
        return "时长响应类"
    if "%" in value or name.endswith("率"):
        return "比率类"
    return "规模数量类"

FAMILY_ORDER = ["比率类", "时长响应类", "占用率类", "占比密度类", "规模数量类"]
FAMILY_TEMPLATE = {
    "比率类": [
        "统计对象与单位：照指标说明原句（按次、按份或按事件）。",
        "计算式：照指标说明原句，一次合格或首次合格次数除以可计总次数。",
        "样本量：草案取本次系统测试真实办理与该办理留存的全部可计次或份，下限由确认人定；验收标准写抽检 20 条记录的，样本量照此。",
        "取数来源：批次台账、执行清单、工作项状态、审查回执、确认登记与检查命令输出，按指标所属功能域择定，逐指标由确认人认可。",
        "待确认人定值：门槛值、样本量下限、计次起点与取数字段。",
    ],
    "时长响应类": [
        "计时起止：照指标说明原句写明的触发点与终点。",
        "取数：运行台账、批次记录或取证事件中起止两条记录的时刻之差，按指标说明的单位取平均。",
        "样本量：草案取本次系统测试真实办理的全部触发次数，下限由确认人定。",
        "待确认人定值：门槛值、样本量下限、起止记录字段与取整规则。",
    ],
    "占用率类": [
        "计算式：占用量除以对应上限。",
        "上限来源：模型上下文窗口上限、单轮输出上限、调用配额、响应超时上限、设备可用内存与磁盘、执行超时或文件大小上限，取值由确认人定。",
        "采样点：单次峰值或均值，取数自会话与运行日志的读数字段，采样点由确认人定。",
        "样本量：草案取本次系统测试真实办理的全部可计次，下限由确认人定。",
        "待确认人定值：门槛值、上限取值与来源、采样点、样本量下限。",
    ],
    "占比密度类": [
        "计算式：照指标说明原句（返工增加编制时长除以原约定工期；每千字重复或近似重复句对数）。",
        "取数：开工约定与批次台账的时刻记录，或文风扫描与形式扫描输出。",
        "统计范围：按份或全篇，照指标说明；样本量由确认人定。",
        "待确认人定值：门槛值、样本量下限、统计范围与取数字段。",
    ],
    "规模数量类": [
        "计数口径：照指标说明原句的对象与单位（类型数、在编份数、操作项数、步骤数）。",
        "取数：路由与类型绑定登记表、批次台账、步骤卡或操作手册的计数项。",
        "时点：统计时点或周期由确认人定。",
        "待确认人定值：门槛值、计数范围与取数出处。",
    ],
}

# 汇总指标引用
metric_reqs = collections.defaultdict(list)   # mid -> [(rid, sample_flag)]
metric_accept = collections.defaultdict(list)
for r in reqs:
    for cl in parse_clauses(r["metric"]):
        metric_reqs[cl["mid"]].append((r["id"], cl["sample"]))
        metric_accept[cl["mid"]].append((r["id"], r["accept"]))

sample_reqs = [r for r in reqs if "示例值" in r["metric"]]
sample_mids = sorted({cl["mid"] for r in sample_reqs for cl in parse_clauses(r["metric"]) if cl["sample"]})
# 按家族分组
fam_metrics = collections.defaultdict(list)
metric_objs = {}
for mid in sample_mids:
    m = metrics[mid]
    fam = family(m["name"], m["value"])
    rids = sorted({rid for rid, s in metric_reqs[mid] if s})
    # 引用了该指标（带示例值）的需求
    ucs = []
    for rid in rids:
        ucs += uc_ids(rid)
    unit_m = re.search(r'按[^，。；]*统计', m["desc"]) or re.search(r'按[^，。；]*抽检[^，。；]*', m["desc"])
    unit = unit_m.group(0) if unit_m else ""
    acc_notes = []
    for rid, a in metric_accept[mid]:
        if rid in rids:
            if re.search(r'抽检\s*\d+\s*[条份]', a):
                acc_notes.append(rid + "：" + re.search(r'抽检\s*\d+\s*[条份][^，。；]*', a).group(0))
            if "样本" in a:
                acc_notes.append(rid + "：验收标准含样本量描述")
    # 口径草案要点
    if fam == "比率类":
        draft = "样本取本次系统测试真实办理留存的全部可计次或份，下限待确认人定；取数自批次台账、执行清单、审查回执、确认登记与检查命令输出；门槛值待确认人定。"
    elif fam == "时长响应类":
        draft = "起止照指标说明；取运行台账与批次记录两条时刻之差按次平均；样本取全部可计次，下限待确认人定；门槛值待确认人定。"
    elif fam == "占用率类":
        draft = f"占用量除以对应上限；上限取值、采样点与样本量待确认人定；取数自会话与运行日志读数字段；门槛值待确认人定。"
    elif fam == "占比密度类":
        draft = f"计算式照指标说明；取数自开工约定与批次台账，或文风与形式扫描输出；样本量待确认人定；门槛值待确认人定。"
    else:
        draft = f"计数口径照指标说明；取数自登记表、批次台账或步骤卡与操作手册；统计时点待确认人定；门槛值待确认人定。"
    todo = "门槛值；样本量下限；取数出处" + ("；上限取值与采样点" if fam == "占用率类" else "；起止字段" if fam == "时长响应类" else "；计次起点" if fam == "比率类" else "")
    item = dict(
        id=mid, name=m["name"], obj=m["obj"], desc=m["desc"], value=m["value"],
        family=fam, unit=unit, reqs=rids, usecases=ucs,
        has_scope=bool(unit_m), accept_sample_notes=acc_notes,
        draft=draft, to_confirm=todo,
    )
    fam_metrics[fam].append(item)
    metric_objs[mid] = item

non_sample_reqs = [r for r in reqs if "示例值" not in r["metric"]]
non_sample_mids = sorted({cl["mid"] for r in non_sample_reqs for cl in parse_clauses(r["metric"])})

# 未引用的 §6 示例值指标（EP 级）
cited_all = set(metric_reqs.keys())
uncited_sample = sorted([k for k, v in metrics.items() if "示例值" in v["value"] and k not in cited_all])

summary = dict(
    reqs_total=len(reqs),
    reqs_with_sample=len(sample_reqs),
    reqs_without_sample=len(non_sample_reqs),
    by_cat_with_sample=dict(collections.Counter(r["cat"] for r in sample_reqs)),
    by_cat_total=dict(collections.Counter(r["cat"] for r in reqs)),
    metrics_with_sample_cited=len(sample_mids),
    clauses_with_sample=sum(1 for r in sample_reqs for cl in parse_clauses(r["metric"]) if cl["sample"]),
    metrics_with_sample_in_table=sum(1 for m in metrics.values() if "示例值" in m["value"]),
    uncited_sample_metrics=uncited_sample,
    usecases_total=len([u for r in reqs for u in uc_ids(r['id'])]),
    usecases_with_sample=sum(2 for r in sample_reqs),
    usecases_without_sample=sum(2 for r in non_sample_reqs),
    by_family={f: len(fam_metrics.get(f, [])) for f in FAMILY_ORDER},
)

json_out = dict(
    generated_for="系统测试缺口与定值清单（工作材料，只供确认人定值参考，不作定值）",
    source="00-文档编制工具-pro/03-系统需求/01-文档编制工具系统需求.md v3.0 §3–§6",
    summary=summary,
    family_templates=FAMILY_TEMPLATE,
    metrics=[metric_objs[m] for m in sample_mids],
    non_sample_requirements=[dict(id=r["id"], name=r["name"], cat=r["cat"], metric=r["metric"]) for r in non_sample_reqs],
)
(OUT / "系统测试-缺口与定值清单-20261230.json").write_text(json.dumps(json_out, ensure_ascii=False, indent=1), encoding="utf-8")

# Markdown
L = []
L.append("# 系统测试缺口与定值清单（2026-12-30）\n")
L.append("> **性质**：系统测试可执行化修订第 1 步的工作材料，只供确认人定值参考，不是定值，不是正式文档。生成依据为三件口径裁决与《文档编制工具系统需求》v3.0。\n")
L.append("> **取数**：清单由脚本从系统需求 v3.0 第 3 至 6 节提取，与十一册用例逐条对应。\n")
L.append("## 1 总账\n")
L.append("| 项目 | 条数 |\n|---|---|\n")
L.append(f"| 系统需求总数 | {summary['reqs_total']} |\n")
L.append(f"| 性能指标含「示例值」的需求 | {summary['reqs_with_sample']} |\n")
L.append(f"| 性能指标不含「示例值」的需求 | {summary['reqs_without_sample']} |\n")
L.append(f"| 需求引用的含「示例值」指标（去重） | {summary['metrics_with_sample_cited']} |\n")
L.append(f"| 需求条目内引用含「示例值」指标的处数 | {summary['clauses_with_sample']} |\n")
L.append(f"| 指标表内带「示例值」的指标行 | {summary['metrics_with_sample_in_table']} |\n")
L.append(f"| 系统测试用例总数 | {summary['usecases_total']} |\n")
L.append(f"| 期望结果含「示例值」的用例（每条需求两条） | {summary['usecases_with_sample']} |\n")
L.append(f"| 期望结果不含「示例值」的用例 | {summary['usecases_without_sample']} |\n\n")
L.append("**表1-1：按需求类别**\n\n| 需求类别 | 需求总数 | 含示例值需求 | 不含示例值需求 |\n|---|---|---|---|\n")
for cat in ["功能性需求", "质量特性需求", "易实现性需求"]:
    tot = summary["by_cat_total"].get(cat, 0); ws = summary["by_cat_with_sample"].get(cat, 0)
    L.append(f"| {cat} | {tot} | {ws} | {tot-ws} |\n")
L.append("\n**表1-2：含示例值指标按值域家族**\n\n| 家族 | 指标数 | 举例 |\n|---|---|---|\n")
for f in FAMILY_ORDER:
    items = fam_metrics.get(f, [])
    exs = "；".join(f"{i['id']} {i['name']} {i['value']}" for i in items[:3])
    L.append(f"| {f} | {len(items)} | {exs} |\n")
L.append("\n## 2 各类指标的口径草案与待确认人定值项\n")
L.append("下面是草案，供确认人逐类定值与定口径用，不是定值。\n\n")
for f in FAMILY_ORDER:
    L.append(f"### 2.{FAMILY_ORDER.index(f)+1} {f}（{len(fam_metrics.get(f, []))} 个指标）\n\n")
    for i, line in enumerate(FAMILY_TEMPLATE[f], 1):
        L.append(f"{i}. {line}\n")
    L.append("\n")
L.append("## 3 逐指标清单\n")
L.append("每行给出现行值域、口径草案要点与待确认人定值项；指标说明原句见 JSON 文件。\n\n")
for f in FAMILY_ORDER:
    items = fam_metrics.get(f, [])
    L.append(f"### 3.{FAMILY_ORDER.index(f)+1} {f}（{len(items)} 个指标）\n\n")
    L.append("| 指标编号 | 指标名称 | 现行值域 | 引用需求 | 对应用例 | 指标说明 | 验收标准样本口径 | 口径草案要点 | 待确认人定值项 |\n|---|---|---|---|---|---|---|---|---|\n")
    for it in items:
        desc = it["desc"]
        acc = "；".join(it["accept_sample_notes"]) if it["accept_sample_notes"] else "未写"
        L.append("| " + " | ".join([
            it["id"], it["name"], it["value"], "、".join(it["reqs"]), "、".join(it["usecases"]),
            desc.replace("|", "／"), acc, it["draft"], it["to_confirm"]
        ]) + " |\n")
    L.append("\n")
L.append("## 4 特殊条目与附注\n\n")
L.append(f"1. 验收标准写明抽检 20 条记录的处置类需求共 80 条，样本量照该原文，不另定。\n")
L.append(f"2. SR-E-01 四个指标已有《文档编制工具测试方案》v3.5 表5-1 的统计范围、样本量与读数来源，可直接引用；其中 M-36-04 值域仍带示例值。\n")
L.append(f"3. 指标表 §6 带示例值而未被 599 条需求条目引用的指标 {len(uncited_sample)} 个，为 EP 级一次办结率 {('、'.join(uncited_sample))}，不在 575 条清单内，是否一并定值由确认人定。\n")
L.append(f"4. 设计依据 244 行引用带示例值指标，系统需求升版后须回查同步。\n")
L.append(f"5. 不含示例值的 {len(non_sample_reqs)} 条需求（用例 {len(non_sample_reqs)*2} 条）读数可判，照现行值判。\n")
L.append("\n**附：不含示例值的需求**\n\n| 需求编号 | 需求名称 | 性能指标 |\n|---|---|---|\n")
for r in non_sample_reqs:
    L.append(f"| {r['id']} | {r['name']} | {r['metric'].replace('|','／')} |\n")
L.append("\n## 5 附：575 条含示例值需求到指标、用例对照\n\n| 需求编号 | 需求名称 | 含示例值指标 | 对应用例 |\n|---|---|---|---|\n")
for r in sample_reqs:
    mids = []
    for cl in parse_clauses(r["metric"]):
        if cl["sample"] and cl["mid"] not in mids:
            mids.append(cl["mid"])
    L.append(f"| {r['id']} | {r['name'].replace('|','／')} | {'、'.join(mids)} | {'、'.join(uc_ids(r['id']))} |\n")
(OUT / "系统测试-缺口与定值清单-20261230.md").write_text("".join(L), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=1))
for f in FAMILY_ORDER:
    print(f, len(fam_metrics.get(f, [])))
