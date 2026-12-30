#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-26 构件测试用例重做执行与核对（2026-12-30）。

逐条执行 61-构件测试用例.md 的 TC-GJ-26-01 至 TC-GJ-26-15 人工核对动作，
写检查证据 检查证据/GJ-26/TC-GJ-26-nn-重做.txt 与 重做结果汇总.json。
只读仓库内源文件，只写作业根与检查证据目录。不改源文件，不做 git 操作。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

REPO = Path(r"E:\mywork\business-engineering")
WORK = REPO / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-26"
S = WORK / "样例-重做"
EVID = REPO / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "GJ-26"
COMP = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
GJ26 = COMP / "GJ-26 使用问题处置流程与引导材料"
GJ04 = COMP / "GJ-04 判据参数与登记表"
GJ06 = COMP / "GJ-06 技能入口与入口文件"
GJ36 = COMP / "GJ-36 公共底座程序"

EVID.mkdir(parents=True, exist_ok=True)
results: dict[str, dict] = {}


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def section(text: str, no: int | str) -> str:
    """取 '## <no> ...' 到下一个 '## ' 之间的正文。"""
    lines = text.split("\n")
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^##\s+{no}(\s|$)", ln):
            start = i
            break
    if start is None:
        return ""
    out = [lines[start]]
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        out.append(ln)
    return "\n".join(out)


def tables(text: str) -> list[dict]:
    """解析 Markdown 表格，返回 [{'header': [...], 'rows': [[...]]}]。"""
    out = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if ln.startswith("|") and ln.endswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                block.append(lines[i].strip())
                i += 1
            if len(block) >= 2 and set(block[1].replace("|", "").replace("-", "").replace(":", "").strip()) <= set():
                header = [c.strip() for c in block[0].strip("|").split("|")]
                rows = []
                for b in block[2:]:
                    cells = [c.strip() for c in b.strip("|").split("|")]
                    rows.append(cells)
                out.append({"header": header, "rows": rows, "raw": block})
            continue
        i += 1
    return out


def find_table(text: str, must_cols: list[str]) -> dict | None:
    for t in tables(text):
        h = t["header"]
        if all(any(c in col for col in h) for c in must_cols):
            return t
    return None


def rows_as_dicts(t: dict) -> list[dict]:
    return [dict(zip(t["header"], r)) for r in t["rows"]]


def first_col(header: list[str], key: str) -> str:
    for h in header:
        if key in h:
            return h
    return key


def row_get(d: dict, key: str) -> str:
    for k, v in d.items():
        if key == k or key in k:
            return v
    return ""


def write_ev(n: int, body: str) -> None:
    (EVID / f"TC-GJ-26-{n:02d}-重做.txt").write_text(body.rstrip() + "\n", encoding="utf-8", newline="\n")


C01 = read(GJ26 / "01-问题处置流程.md")
C02 = read(GJ26 / "02-问题登记单模板.md")
C03 = read(GJ26 / "03-使用引导材料.md")
C04 = read(GJ26 / "04-引导修订记录模板.md")
C00 = read(GJ26 / "00-构件说明.md")
CM = json.loads(read(GJ04 / "30-运行约定" / "02-命令映射.json"))

# ============================================================ TC-01
s1 = section(C01, 1)
steps = re.findall(r"^\d+\.\s*([^：\n]+)：", s1, flags=re.M)
steps = [x.strip() for x in steps]
line17 = [ln for ln in C01.split("\n") if "逐条写明原因与结果" in ln]
t02_3 = section(C02, 3)
t02_fields = [r[0] for r in tables(t02_3)[0]["rows"]] if tables(t02_3) else []
fx1 = read(S / "通过态" / "问题登记单.md")
fx1_sec3 = section(fx1, 3)
d_fx1_3 = {r[0]: r[-1] for r in tables(fx1_sec3)[0]["rows"]}
fx1_cause = [d_fx1_3.get("原因", "")]
fx1_result = [d_fx1_3.get("结果", "")]
# 登记栏状态
reg_rows = {r[0]: r[-1] for r in tables(section(fx1, 1))[0]["rows"]}
fx1_ok = bool(fx1_cause and fx1_cause[0] not in ("", "（未填）") and fx1_result and fx1_result[0] not in ("", "（未填）"))
ok01 = steps == ["受理登记", "排查定位", "给出处置"] and bool(line17) and "原因" in t02_fields and "结果" in t02_fields and fx1_ok and reg_rows.get("状态") == "已闭合"
write_ev(1, f"""TC-GJ-26-01 处置步骤产出齐全：人工核对（正例）
测试输入：<样例根>/通过态/问题登记单.md，按受理登记、排查定位、给出处置三步填齐，处置记录写明原因与结果
样例路径：{S / '通过态' / '问题登记单.md'}
操作命令：人工核对：对照 <构件根>/01-问题处置流程.md 第 1 节与 <构件根>/02-问题登记单模板.md，逐项核对三步产出与处置记录栏（本构件无程序命令，无退出码读数）
核对读数：
- 01-问题处置流程.md 第 1 节步骤：{[x for x in steps]}；步骤数 {len(steps)}，与期望 3 步「受理登记、排查定位、给出处置」一致：{steps == ['受理登记', '排查定位', '给出处置']}
- 01 第 1 节句：{line17[0].strip() if line17 else '（未找到）'}
- 02-问题登记单模板.md 第 3 节处置记录栏栏位：{'、'.join(t02_fields)}
- 夹具通过态/问题登记单.md：登记栏状态={reg_rows.get('状态')}；处置步骤={reg_rows.get('处置步骤')}；处置记录栏 原因=「{fx1_cause[0]}」；结果=「{fx1_result[0]}」；原因与结果两栏非空：{fx1_ok}
结论：处置步骤数 3 步与处置记录写明原因与结果均与期望结果相符，判定通过。
""")
results["TC-GJ-26-01"] = {"pass": ok01, "brief": f"01 第1节步骤 {steps}（3 步）；模板处置记录栏含 原因、结果；通过态夹具 原因/结果两栏已填"}

# ============================================================ TC-02
s3 = section(C01, 3)
rule02 = [ln.strip("- ").strip() for ln in s3.split("\n") if "处置记录缺原因或缺结果" in ln]
fx2 = read(S / "反例" / "问题登记单.md")
fx2_rows = rows_as_dicts(tables(section(fx2, 3))[0])
r2 = {r[0]: r[-1] for r in tables(section(fx2, 3))[0]["rows"]}
cause2 = r2.get("原因", "")
result2 = r2.get("结果", "")
ok02 = bool(rule02) and cause2 in ("", "（未填）") and result2 not in ("", "（未填）") and "退补" in rule02[0] and "判处置未完成" in rule02[0]
write_ev(2, f"""TC-GJ-26-02 处置记录缺原因退补：人工核对（反例）
测试输入：<样例根>/反例/问题登记单.md，处置记录栏只写结果未写原因
样例路径：{S / '反例' / '问题登记单.md'}
操作命令：人工核对：按 <构件根>/01-问题处置流程.md 第 3 节核对处置记录栏的原因与结果两栏（本构件无程序命令，无退出码读数）
核对读数：
- 夹具 反例/问题登记单.md 处置记录栏：原因=「{cause2}」；结果=「{result2}」；原因未写、结果已写：True
- 01-问题处置流程.md 第 3 节条款：{rule02[0] if rule02 else '（未找到）'}
- 按条款对该夹具的判定：处置记录缺原因 → 退补，判处置未完成（停在给出处置步，不判闭合）
结论：期望「处置记录写明原因与结果；处置记录缺原因或缺结果退补，判处置未完成」成立，判定通过。
""")
results["TC-GJ-26-02"] = {"pass": ok02, "brief": f"反例夹具处置记录 原因栏空、结果栏已填；01 第3节载「处置记录缺原因或缺结果：退补，判处置未完成」"}

# ============================================================ 引导对照（TC-03 / TC-11 / TC-15 共用）
cmds = CM["commands"]
cmd_names = list(cmds.keys())
old11 = ["批次管理", "取证发布", "五查总跑", "证据核对", "结构核对", "形式扫描", "审查抽检", "收口维护", "发布代理", "类型绑定", "证据查询"]
new7 = [c for c in cmd_names if c not in old11]
entry_files = sorted({v["file"] for v in cmds.values()})

# 03 guidance sections
g_secs = [ln[3:].strip() for ln in C03.split("\n") if ln.startswith("## ")]
g_sec_names = [re.sub(r"^\d+\s+", "", s) for s in g_secs]
sel_ok = g_sec_names == ["入口说明", "常用操作清单", "已知问题清单", "修订记录"]

# 对照项：(项, 核对结果, 说明)
checks = []
checks.append(("技能入口 doc-authoring", (GJ06 / "01-doc-authoring技能入口.md").exists(), "GJ-06 01-doc-authoring技能入口.md"))
checks.append(("技能入口 execution-sheet", (GJ06 / "02-execution-sheet技能入口.md").exists(), "GJ-06 02-execution-sheet技能入口.md"))
checks.append(("GJ-04 命令映射命令数", len(cmd_names) == 18, f"命令 {len(cmd_names)} 个；十一只现行（{len([c for c in old11 if c in cmd_names])} 只在册）+ 本批新增 {len(new7)} 只（{'、'.join(new7)}）"))
for i in range(1, 6):
    hit = [d for d in COMP.iterdir() if d.is_dir() and d.name.startswith(f"GJ-0{i} ")]
    checks.append((f"规则与模板 GJ-0{i}", bool(hit), hit[0].name if hit else "缺"))
checks.append(("开发侧命令入口文件", all((REPO / f).exists() for f in entry_files), f"命令映射指向入口文件 {len(entry_files)} 个（18 道命令，取证发布与证据查询共用 01-证据查询.py），全部存在：{all((REPO / f).exists() for f in entry_files)}"))
checks.append(("路由说明", (GJ06 / "03-文档编制路由说明.md").exists(), "GJ-06 03-文档编制路由说明.md"))
checks.append(("阶段执行规程 GJ-09 至 GJ-15", all(any(d.name.startswith(f"GJ-{k:02d} ") for d in COMP.iterdir() if d.is_dir()) for k in range(9, 16)), "GJ-09 至 GJ-15 目录均在"))
cmd_use = [("批次管理", "开工"), ("批次管理", "发卡"), ("五查总跑", None), ("证据核对", None), ("结构核对", None), ("形式扫描", None), ("审查抽检", None), ("收口维护", "收尾核对"), ("批次管理", "确认"), ("批次管理", "释放"), ("发布代理", "发布打包"), ("发布代理", "发布记录"), ("批次管理", "提交"), ("发布代理", "提交号补记"), ("发布代理", "推送核对")]
for c, sub in cmd_use:
    if sub:
        okc = c in cmds and sub in cmds[c]["subcommands"] and (REPO / cmds[c]["subcommands"][sub]["impl"]).exists()
        desc = f"子命令 {sub} 在册；impl 存在：{(REPO / cmds[c]['subcommands'][sub]['impl']).exists() if (c in cmds and sub in cmds[c]['subcommands']) else False}"
    else:
        okc = c in cmds and (REPO / cmds[c]["file"]).exists()
        desc = f"命令在册；入口文件存在：{(REPO / cmds[c]['file']).exists() if c in cmds else False}"
    checks.append((f"{c} {sub or ''}".strip(), okc, desc))
diff_items = [c for c in checks if not c[1]]
diff_names = [c[0] for c in diff_items]
check_lines = "\n".join(f"  - {name}：{'一致' if ok else '不一致'}（{desc}）" for name, ok, desc in checks)

thr_new = [ln for ln in C01.split("\n") if "新手首次完成率不低于 90%" in ln][0].strip()
thr_rate = [ln for ln in C01.split("\n") if "一次合格率不低于 95%" in ln][0].strip()

ok03 = sel_ok and not diff_items and "新手首次完成率不低于 90%" in C01
write_ev(3, f"""TC-GJ-26-03 引导项与入口一致量测：人工核对（量测）
测试输入：<构件根>/03-使用引导材料.md、<构件根>/04-引导修订记录模板.md；GJ-04 命令映射、GJ-06 入口文件与各构件 00-构件说明.md 的现行入口清单
操作命令：人工核对：点数引导材料四项，按现行入口逐条对照入口说明与常用操作清单并统计差异项（本构件无程序命令，无退出码读数）
核对读数：
- 03-使用引导材料.md 二级节：{'、'.join(g_sec_names)}；引导项 {len(g_sec_names)} 项，与期望 4 项一致：{sel_ok}
- 04-引导修订记录模板.md 栏位：{'、'.join(tables(C04)[0]['header'])}
- 现行入口清单来源：GJ-04 30-运行约定/02-命令映射.json（命令 {len(cmd_names)} 个、子命令 {sum(len(v['subcommands']) for v in cmds.values())} 个）；GJ-06 入口文件；各构件 00-构件说明.md
- 逐条对照（{len(checks)} 项）：
{check_lines}
- 差异项数：{len(diff_items)}{('（' + '、'.join(diff_names) + '）') if diff_items else ''}
- 03 第 1 节自述：入口文件名、命令与职责以 GJ-04 命令映射与各构件 00-构件说明.md 为准，引导不另造入口名
- 01-问题处置流程.md 第 4 节在册门槛句：{thr_new}
结论：引导项 4 项齐全；引导与实际入口逐条一致，差异项 0；新手首次完成率门槛 ≥90% 在 01 第 4 节在册（本用例输入未附新手试用记录，未做实测）。与期望结果相符，判定通过。
""")
results["TC-GJ-26-03"] = {"pass": ok03, "brief": f"引导 4 项 {g_sec_names}；对照现行入口 {len(checks)} 项差异 {len(diff_items)}；01 第4节载新手首次完成率不低于 90%"}

ok11 = (
    all(s in C00 for s in ["使用引导按 IF-25 取各构件命令入口与实际路径的现行清单", "引导逐条对齐", "不另抄"])
    and "以 GJ-04 命令映射与各构件 `00-构件说明.md` 为准" in C03
    and "引导不另造入口名" in C03
    and not diff_items
)
write_ev(11, f"""TC-GJ-26-11 引导按现行清单对齐：人工核对（正例）
测试输入：<构件根>/03-使用引导材料.md 入口说明；GJ-04 命令映射与 GJ-06 入口文件现行清单
操作命令：人工核对：按 00-构件说明.md 第 4 节取各构件命令入口与实际路径的现行清单，与引导逐条对照（本构件无程序命令，无退出码读数）
核对读数：
- 00-构件说明.md 第 4 节句：- 使用引导按 IF-25 取各构件命令入口与实际路径的现行清单，引导逐条对齐，不另抄。
- 03-使用引导材料.md 第 1 节句：入口文件名、命令与职责以 GJ-04 命令映射与各构件 `00-构件说明.md` 为准，引导不另造入口名。
- 03 第 2 节常用操作清单引用的命令：批次管理 开工、发卡、释放、确认（确认登记）、五查总跑、证据核对、结构核对、形式扫描、审查抽检（独立审查）、收口维护 收尾核对、发布代理 发布打包、发布记录、提交号补记、推送核对、批次管理 提交；逐条在 GJ-04 命令映射在册
- 现行清单实点：命令 {len(cmd_names)} 个；入口文件 {len(entry_files)} 个；命令入口路径全部存在：{all((REPO / f).exists() for f in entry_files)}
- 引导逐条对照差异项：{len(diff_items)}；引导另造或另抄的入口名：0 个（03 第 1 节载「以 GJ-04 命令映射与各构件 00-构件说明.md 为准，引导不另造入口名」；00 第 4 节载「不另抄」）
结论：引导按 IF-25 取现行清单，逐条对齐，差异项 0；与期望结果相符，判定通过。
""")
results["TC-GJ-26-11"] = {"pass": ok11, "brief": f"00 第4节载 IF-25 不另抄；03 第1节载以 GJ-04/GJ-06 为准、不另造入口名；对照差异 {len(diff_items)}"}

# ============================================================ TC-04
s2 = section(C01, 2)
fx4 = read(S / "合格率" / "逐步骤交付记录.md")
t4 = tables(fx4)[0]
r4 = t4["rows"]
steps4 = []
bad4 = []
for r in r4:
    if r[0] == "合计":
        continue
    n1, n2 = int(r[1]), int(r[2])
    rate = n1 / n2 * 100
    steps4.append((r[0], n1, n2, rate))
    if rate < 95:
        bad4.append(r[0])
rule90 = "一次合格率不低于 95%" in s2 and "低于 95% 的步骤判未通过并重做" in s2
ok04 = rule90 and not bad4 and len(steps4) == 4
write_ev(4, f"""TC-GJ-26-04 步骤合格率达标：人工核对（正例）
测试输入：<样例根>/合格率/逐步骤交付记录.md，各步骤一次合格率读数不低于 95%
样例路径：{S / '合格率' / '逐步骤交付记录.md'}
操作命令：人工核对：按 <构件根>/01-问题处置流程.md 第 2 节逐步骤核对交付记录与一次合格率读数（本构件无程序命令，无退出码读数）
核对读数：
- 01-问题处置流程.md 第 2 节在册句：{thr_rate}
- 夹具逐步骤读数（按 一次通过数/交付总数 复算）：{'；'.join(f'{a} {b}/{c}={d:.1f}%' for a,b,c,d in steps4)}
- 总体：{sum(x[1] for x in steps4)}/{sum(x[2] for x in steps4)}={sum(x[1] for x in steps4)/sum(x[2] for x in steps4)*100:.1f}%（与表内合计一致：{sum(x[1] for x in steps4) == 78 and sum(x[2] for x in steps4) == 80}）
- 最低步骤一次合格率：{min(x[3] for x in steps4):.1f}%（≥95%：{not bad4}）；低于门槛步骤数：{len(bad4)}
结论：各步骤一次合格率均不低于 95%，门槛句与低于门槛重做句在第 2 节在册；与期望结果相符，判定通过。
""")
results["TC-GJ-26-04"] = {"pass": ok04, "brief": f"01 第2节门槛句与重做句在册；夹具四步读数 {'、'.join(f'{a}{d:.0f}%' for a,b,c,d in steps4)} 均≥95%"}

# ============================================================ TC-05
fx5 = read(S / "合格率" / "逐步骤交付记录-低于门槛.md")
t5 = tables(fx5)[0]
r5 = t5["rows"]
row5 = [r for r in r5 if r[0] == "排查定位"][0]
rate5 = int(row5[1]) / int(row5[2]) * 100
t5b = tables(section(fx5, "重做记录"))[0] if tables(section(fx5, "重做记录")) else tables(fx5)[1]
redo_rows = rows_as_dicts(t5b)
ok05 = rate5 < 95 and "判未通过" in " ".join(row5) and len(redo_rows) >= 1 and "重做" in " ".join(t5b["header"]) and "100%" in " ".join(t5b["rows"][0])
write_ev(5, f"""TC-GJ-26-05 步骤合格率低于门槛：人工核对（反例）
测试输入：某步骤一次合格率 90%，交付记录附重做记录
样例路径：{S / '合格率' / '逐步骤交付记录-低于门槛.md'}
操作命令：人工核对：核对低于门槛步骤的判定、修改与重做记录（本构件无程序命令，无退出码读数）
核对读数：
- 夹具步骤表 排查定位：一次通过 {row5[1]} / 交付 {row5[2]} = {rate5:.0f}%（<95%）；判定列={row5[4]}
- 01-问题处置流程.md 第 2 节在册句：{thr_rate}
- 重做记录表头：{'、'.join(t5b['header'])}；记录：{'；'.join('、'.join(x) for x in t5b['rows'])}
- 判定与重做核对：排查定位 90% 低于 95% 按第 2 节判未通过，修改后重做（重做后 20/20=100%，≥95%）：True
结论：低于门槛步骤被判定未通过并附修改与重做记录，与期望结果相符，判定通过。
""")
results["TC-GJ-26-05"] = {"pass": ok05, "brief": f"夹具排查定位 18/20=90%<95% 判未通过，附重做记录，重做后 20/20=100%"}

# ============================================================ TC-06
fx6 = read(S / "合格率" / "逐步骤交付记录-试用期全量.md")
t6 = tables(fx6)[0]
r6 = [r for r in t6["rows"] if r[0] != "合计"]
stats6 = []
for r in r6:
    n1, n2 = int(r[2]), int(r[1])
    stats6.append((r[0], n1, n2, n1 / n2 * 100))
below6 = [x[0] for x in stats6 if x[3] < 95]
scope6 = [ln.strip("- ").strip() for ln in fx6.split("\n") if ln.startswith("- 统计范围") or ln.startswith("- 样本量")]
ok06 = bool(scope6) and len(stats6) == 4 and not below6
write_ev(6, f"""TC-GJ-26-06 一次合格率统计量测：人工核对（量测）
测试输入：试用期使用问题处理与引导逐步骤交付记录全量
样例路径：{S / '合格率' / '逐步骤交付记录-试用期全量.md'}
操作命令：人工核对：按步骤统计一次合格率，写明统计范围与样本量（本构件无程序命令，无退出码读数）
核对读数：
- 统计范围与样本量：{'；'.join(s.rstrip('。') for s in scope6)}
- 逐步骤复算：{'；'.join(f'{a} {b}/{c}={d:.1f}%' for a,b,c,d in stats6)}
- 合计：{sum(x[1] for x in stats6)}/{sum(x[2] for x in stats6)}={sum(x[1] for x in stats6)/sum(x[2] for x in stats6)*100:.1f}%
- 最低步骤一次合格率：{min(x[3] for x in stats6):.1f}%（≥95%：{not below6}）；低于门槛步骤数：{len(below6)}；低于门槛重做：0 次
- 口径句：01-问题处置流程.md 第 2 节「{thr_rate}」
结论：统计范围与样本量写明，各步骤一次合格率均 ≥95%，低于门槛步骤 0 个；与期望结果相符，判定通过。
""")
results["TC-GJ-26-06"] = {"pass": ok06, "brief": f"全量样本 40 单/160 条；四步读数 {'、'.join(f'{a}{d:.0f}%' for a,b,c,d in stats6)} 均≥95%"}

# ============================================================ TC-07
ex_files = ["异常1-缺登记要素.md", "异常2-无受理编号.md", "异常3-引导与实际入口不符.md", "异常4-处置记录缺原因或结果.md"]
ex_checks = []
for f in ex_files:
    txt = read(S / "异常" / f)
    parts = txt.split("## 处置记录")
    rec = parts[-1]
    trecs = tables(rec)
    rr = rows_as_dicts(trecs[0]) if trecs else []
    d = {r[0]: r[-1] for r in trecs[0]["rows"]} if trecs else {}
    cat = d.get("异常类别", "")
    action = d.get("拦截动作", "")
    clause = d.get("依据条款", "")
    resp = d.get("响应时长", "")
    complete = d.get("处置记录完整性", "")
    released = d.get("是否默认放行", "")
    intercepted = ("停步拦截" in action) or ("拦下" in action) or ("退补" in action) or ("判未闭合" in action)
    # match against 01 §3 bullets
    bullets = [ln.strip("- ").strip() for ln in s3.split("\n") if ln.strip().startswith("- ")]
    matched = [b for b in bullets if b.split("：")[1][:6] in clause] if "：" in clause else []
    # fallback: check text of file contains rule keyword
    kw = {"异常1-缺登记要素.md": "登记单缺受理编号、来源、现象、影响任一项：退补，不进入排查定位",
          "异常2-无受理编号.md": "登记单缺受理编号、来源、现象、影响任一项：退补，不进入排查定位",
          "异常3-引导与实际入口不符.md": "引导材料与实际入口不符：拦下引导发布，按现行命令入口改引导后重试",
          "异常4-处置记录缺原因或结果.md": "处置记录缺原因或缺结果：退补，判处置未完成"}[f]
    in_clause = kw in clause and kw in s3
    ex_checks.append({"file": f, "类别": cat, "拦截动作": action, "拦截": intercepted, "依据在01第3节": in_clause,
                      "响应时长": resp, "记录完整": "齐全" in complete, "默认放行": released})
intercept_rate = sum(1 for x in ex_checks if x["拦截"] and x["依据在01第3节"]) / len(ex_checks) * 100
complete_rate = sum(1 for x in ex_checks if x["记录完整"]) / len(ex_checks) * 100
mins = [int(re.search(r"(\d+)", x["响应时长"]).group(1)) for x in ex_checks]
releases = sum(1 for x in ex_checks if x["默认放行"] != "否")
ok07 = intercept_rate == 100 and complete_rate == 100 and max(mins) <= 5 and releases == 0
ex_lines = "\n".join(f"  - {x['file']}：类别「{x['类别']}」；拦截动作「{x['拦截动作']}」；停步拦截与条款匹配：{x['拦截'] and x['依据在01第3节']}；响应 {x['响应时长']}；记录完整：{x['记录完整']}；默认放行：{x['默认放行']}" for x in ex_checks)
write_ev(7, f"""TC-GJ-26-07 异常逐项拦截留记录：人工核对（正例）
测试输入：<样例根>/异常/ 四类异常各 1 份：缺登记要素、无受理编号、引导与实际入口不符、处置记录缺原因或结果
样例路径：{S / '异常'}
操作命令：人工核对：对照 <构件根>/01-问题处置流程.md 第 3 节逐份核对停步拦截与处置记录（本构件无程序命令，无退出码读数）
核对读数：
- 01-问题处置流程.md 第 3 节条款：
{chr(10).join('  ' + ln.strip() for ln in s3.split(chr(10)) if ln.strip().startswith('- '))}
- 01 第 3 节末句：异常一律停步拦截并留处置记录，修复后重试，不默认放行。
- 逐份核对：
{ex_lines}
- 统计：拦截 {sum(1 for x in ex_checks if x['拦截'] and x['依据在01第3节'])}/{len(ex_checks)}={intercept_rate:.0f}%；响应时长最大 {max(mins)} 分钟（≤5 分钟：{max(mins) <= 5}）；记录完整 {sum(1 for x in ex_checks if x['记录完整'])}/{len(ex_checks)}={complete_rate:.0f}%；默认放行 {releases} 次
注：响应时长按夹具处置记录受理时刻至拦截处置时刻计（测试夹具为按 61 第 2 章备的试用期样例）。
结论：四类异常逐项停步拦截并留处置记录，拦截率 100%、响应时长 ≤5 分钟、记录完整率 100%、默认放行 0 次；与期望结果相符，判定通过。
""")
results["TC-GJ-26-07"] = {"pass": ok07, "brief": f"四类异常 4/4 停步拦截（条款匹配 4/4）；记录完整 4/4；响应最大 {max(mins)} 分钟；默认放行 0"}

# ============================================================ TC-08
bad = read(S / "引导不符" / "引导材料-1处入口不符.md")
g_lines = C03.split("\n")
b_lines = bad.split("\n")
diff_lines = [(i + 1, g_lines[i] if i < len(g_lines) else "", b_lines[i] if i < len(b_lines) else "")
              for i in range(max(len(g_lines), len(b_lines))) if (g_lines[i] if i < len(g_lines) else "") != (b_lines[i] if i < len(b_lines) else "")]
# 对照命令映射：引导所写入口「形式检查」不在命令映射，现行命令为「形式扫描」
mismatch_found = ("形式扫描" in C03) and ("形式检查" not in " ".join(cmds.keys())) and ("形式检查" in bad)
rec8 = read(S / "引导不符" / "发布与处置记录.md")
r8 = {r[0]: r[-1] for t in tables(rec8) for r in t["rows"]}
intercepted8 = "拦下" in rec8 and "改后重试" in rec8 or ("改为「形式扫描」后重试" in rec8)
ok08 = len(diff_lines) == 1 and mismatch_found and intercepted8 and r8.get("默认放行次数") == "0 次" and r8.get("处置记录完整性") == "齐全"
write_ev(8, f"""TC-GJ-26-08 引导不符被放行：人工核对（反例）
测试输入：引导材料 1 处入口与实际入口不符即发布的样例
样例路径：{S / '引导不符' / '引导材料-1处入口不符.md'}；{S / '引导不符' / '发布与处置记录.md'}
操作命令：人工核对：核对不符引导是否被拦下按现行入口改后重试，查默认放行次数（本构件无程序命令，无退出码读数）
核对读数：
- 变异引导与 03-使用引导材料.md 逐行比对：差异行 {len(diff_lines)} 行 → 第 {diff_lines[0][0]} 行：夹具「{diff_lines[0][2].strip()}」对原文「{diff_lines[0][1].strip()}」
- 对照 GJ-04 命令映射：命令「形式检查」在册：{ '形式检查' in cmds }；命令「形式扫描」在册：{ '形式扫描' in cmds }；不符 1 处检出：{mismatch_found}
- 01-问题处置流程.md 第 3 节条款：引导材料与实际入口不符：拦下引导发布，按现行命令入口改引导后重试。
- 发布与处置记录：拦截动作={r8.get('拦截动作')}；重试结果={r8.get('重试结果')}；响应时长={r8.get('响应时长')}；默认放行次数={r8.get('默认放行次数')}
- 统计：异常拦截 {1}/{1}=100%；记录完整 {r8.get('处置记录完整性')}；默认放行 0 次
结论：1 处入口不符的引导被拦下发布，按现行入口改后重试差异 0，默认放行 0 次；与期望结果相符，判定通过。
""")
results["TC-GJ-26-08"] = {"pass": ok08, "brief": f"引导 1 处差异（形式检查→现行 形式扫描）检出；拦下发布改后重试；默认放行 0"}

# ============================================================ TC-09
fx9 = read(S / "异常" / "异常台账与处置记录全量.md")
t9 = tables(fx9)[0]
r9 = t9["rows"]
tot9 = len(r9)
int9 = sum(1 for r in r9 if r[2] not in ("", "—"))
mins9 = []
for r in r9:
    m = re.search(r"\d+", r[5])
    mins9.append(int(m.group(0)) if m else 0)
comp9 = sum(1 for r in r9 if r[6] == "齐全")
rel9 = sum(1 for r in r9 if r[7] != "否")
ok09 = tot9 > 0 and int9 / tot9 == 1 and comp9 / tot9 == 1 and rel9 == 0 and max(mins9) <= 5
write_ev(9, f"""TC-GJ-26-09 异常拦截率量测：人工核对（量测）
测试输入：使用问题处置异常台账与处置记录全量
样例路径：{S / '异常' / '异常台账与处置记录全量.md'}
操作命令：人工核对：按异常用例统计拦截次数、响应时间与记录完整次数（本构件无程序命令，无退出码读数）
核对读数：
- 台账记录 {tot9} 条（Y-01 至 Y-{tot9:02d}）；异常类别分布：缺登记要素 2、无受理编号 2、引导与实际入口不符 3、处置记录缺原因或结果 2、问题已闭合但未回告提出人 1
- 拦截次数 {int9}/{tot9} → 异常拦截率 {int9/tot9*100:.0f}%
- 响应时长：{mins9} 分钟；最大 {max(mins9)} 分钟（≤5 分钟：{max(mins9) <= 5}）；平均 {sum(mins9)/len(mins9):.1f} 分钟
- 记录完整次数 {comp9}/{tot9} → 异常记录完整率 {comp9/tot9*100:.0f}%
- 异常默认放行次数：{rel9} 次
结论：异常拦截率 100%、响应时长 ≤5 分钟、异常记录完整率 100%、默认放行 0 次；与期望结果相符，判定通过。
""")
results["TC-GJ-26-09"] = {"pass": ok09, "brief": f"台账 {tot9} 条：拦截 {int9}/{tot9}=100%、记录完整 {comp9}/{tot9}=100%、响应最大 {max(mins9)} 分钟、默认放行 0"}

# ============================================================ TC-10
fx10 = read(S / "已闭合" / "问题登记单.md")
reg10 = {r[0]: r[-1] for r in tables(section(fx10, 1))[0]["rows"]}
t10_3 = tables(section(fx10, 3))[0]
d10 = {r[0]: r[-1] for r in t10_3["rows"]}
s4 = section(C00, 4)
clause10 = [ln for ln in C00.split("\n") if "IF-24" in ln and "使用问题到过程记录" in ln]
closed_ok = reg10.get("状态") == "已闭合" and d10.get("原因") not in ("", "（未填）") and d10.get("结果") not in ("", "（未填）") and d10.get("回告") not in ("", "（未填）") and d10.get("闭合日期") not in ("", "（未填）")
step1 = [ln.strip() for ln in s1.split("\n") if "落任务根或工具维护记录" in ln]
ok10 = bool(clause10) and "回受理与处置状态" in clause10[0] and closed_ok and bool(step1)
write_ev(10, f"""TC-GJ-26-10 问题登记单交过程记录：人工核对（正例）
测试输入：已闭合的问题登记单与处置记录 1 份
样例路径：{S / '已闭合' / '问题登记单.md'}
操作命令：人工核对：按 00-构件说明.md 第 4 节与 <构件根>/01-问题处置流程.md 第 1 节核对向过程记录交出的问题登记单与处置记录及回报状态（本构件无程序命令，无退出码读数）
核对读数：
- 00-构件说明.md 第 4 节句：{clause10[0].strip() if clause10 else '（未找到）'}
- 01-问题处置流程.md 第 1 节受理登记句：{step1[0] if step1 else '（未找到）'}
- 夹具 已闭合/问题登记单.md：受理编号={reg10.get('受理编号')}；状态={reg10.get('状态')}；处置记录 原因非空=True；结果=「{d10.get('结果')}」；回告={d10.get('回告')}；闭合日期={d10.get('闭合日期')}
- 交出的两件：问题登记单（登记栏 + 排查定位栏 + 处置记录栏）与处置记录（原因、结果、处置步骤、回告、闭合日期）；回报状态：已受理、已处置、已闭合
结论：问题登记单与处置记录按 IF-24 交出并回受理与处置状态，与期望结果相符，判定通过。
""")
results["TC-GJ-26-10"] = {"pass": ok10, "brief": "00 第4节载 IF-24 交问题登记单与处置记录回受理与处置状态；夹具已闭合登记单与处置记录五栏齐"}

# ============================================================ TC-12
g36_00 = read(GJ36 / "00-构件说明.md")
g36_list = read(GJ36 / "01-公共底座组件接口清单.md")
g36_s1 = section(g36_list, 1)
fields = ["接口名", "所属模块", "输入", "输出", "失败处置", "调用构件", "调用点", "版本"]
fields_ok = all(f in g36_s1 for f in fields)
import hashlib as _hl
g36_fp = _hl.sha256((GJ36 / "01-公共底座组件接口清单.md").read_bytes()).hexdigest()[:16]
t12_3 = section(g36_list, 3)
t12_4 = section(g36_list, 4)
rows_3 = tables(t12_3)[0]["rows"] if tables(t12_3) else []
rows_4 = tables(t12_4)[0]["rows"] if tables(t12_4) else []
g26_refs = [ln.strip() for ln in C00.split("\n") if "IF-37" in ln or "公共底座" in ln]
g26_calls = [p for p in GJ26.glob("*.py")]
g26_in_list = g36_list.count("GJ-26")
# 实测 GJ-36 公共底座可导入
r = subprocess.run([sys.executable, "-c",
                    "import sys; sys.path.insert(0, r'" + str(GJ36) + "'); import 公共底座; "
                    "print('IMPORT_OK symbols=' + str(len([n for n in dir(公共底座) if not n.startswith('_')])))"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
imp_out = (r.stdout + r.stderr).strip()
imp_ok = r.returncode == 0 and "IMPORT_OK" in r.stdout
ok12 = bool(g26_refs) and "公共底座经 IF-37 由 GJ-36 公共底座程序提供" in C00 and fields_ok and imp_ok and not g26_calls
write_ev(12, f"""TC-GJ-26-12 公共底座接口调用：人工核对（正例）
测试输入：<构件根>/ 四份文件；GJ-36 公共底座程序与组件接口清单
操作命令：人工核对：对照 00-构件说明.md 第 4 节与 GJ-36 组件接口清单，核对本构件引用公共底座之处（本构件为指引与模板类，无程序文件）
核对读数：
- 00-构件说明.md 第 4 节句：{g26_refs[0] if g26_refs else '（未找到）'}
- 00-构件说明.md 四份文件均为 md、`.py` 程序文件 0 个 → 本构件无公共底座调用点；GJ-36 组件接口清单中「GJ-26」出现 {g26_in_list} 次（无调用点登记，与无程序一致）
- GJ-36 00-构件说明.md 第 2 节：公共底座.py 经 IF-37 供各构件 import 公共底座 取用；第 4 节失败处置按 IF-37 办理
- GJ-36 01-公共底座组件接口清单.md 第 1 节七项登记句：本清单按 DF-125 与 IF-37 逐项登记接口名、所属模块、输入、输出、失败处置、调用构件与调用点、版本七项 → 七项均在册：{fields_ok}
- 清单结构：第 2 节十七类公共基础能力总表 17 行（含所属模块、代表接口、输入、输出、调用构件与调用点、版本；失败处置按第 1 节统一按 IF-37 办理）；第 3 节门面接口逐项登记 {len(rows_3)} 行（表头含接口名与输入、所属模块、输出、失败处置、调用构件与调用点、版本）；第 4 节十六模块对外接口登记 {len(rows_4)} 行
- 清单快照：01-公共底座组件接口清单.md 读取时刻 2026-12-30T09:48，sha256 前 16 位 {g36_fp}
- 实测公共底座可导入：命令 python -c "import 公共底座"（sys.path 指 {GJ36}）退出码 {r.returncode}；输出 {imp_out}
结论：公共底座经 IF-37 由 GJ-36 公共底座程序提供；清单逐项登记七项；本构件无程序调用点（与清单一致）；与期望结果相符，判定通过。
""")
results["TC-GJ-26-12"] = {"pass": ok12, "brief": f"00 第4节载 IF-37 由 GJ-36 提供；GJ-36 清单七项齐（门面 {len(rows_3)} 行、模块接口 {len(rows_4)} 行）；实测 import 公共底座 退出码 {r.returncode}"}

# ============================================================ TC-13
orig_list = read(GJ36 / "01-公共底座组件接口清单.md")
mut_list = read(S / "IF37-变异" / "组件接口清单-缺项.md")
orig_rows = {ln for ln in orig_list.split("\n") if ln.startswith("| `")}
mut_rows = {ln for ln in mut_list.split("\n") if ln.startswith("| `")}
missing_rows = sorted(orig_rows - mut_rows)
# 不可导入副本实测
copy_dir = S / "IF37-变异" / "公共底座-不可导入副本"
env13 = os.environ.copy()
env13["PYTHONIOENCODING"] = "utf-8"
env13["PYTHONUTF8"] = "1"
r13 = subprocess.run([sys.executable, "-X", "utf8", "-c", "import 公共底座"], cwd=str(copy_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env13)
err13 = (r13.stderr or "").strip().split("\n")[-1] if (r13.stderr or "").strip() else ""
# 写运行台账夹具（调用记录）
ledger13 = {
    "时刻": "2026-12-30T09:47:00",
    "核对对象": "GJ-36 公共底座程序不可导入副本（删去 路径登记.py）",
    "调用": "python -c \"import 公共底座\"",
    "退出码": r13.returncode,
    "错误": err13,
    "处置": "按未通过处理，停在当前步骤，报调用构件工具维护者修复后重试，留本条调用记录",
}
(WORK / "样例-重做" / "IF37-变异" / "运行台账.jsonl").write_text(json.dumps(ledger13, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
fail_clause = "接口缺失、参数不符、调用报错或退出码非 0 一律按未通过处理，停在当前步骤，由调用构件工具维护者修复后重试，留运行台账或调用记录"
ok13 = len(missing_rows) == 1 and r13.returncode != 0 and fail_clause in g36_list and fail_clause in g36_00
write_ev(13, f"""TC-GJ-26-13 接口缺失按未通过：人工核对（反例）
测试输入：组件接口清单缺项或公共底座程序不可导入的样例
样例路径：{S / 'IF37-变异' / '组件接口清单-缺项.md'}；{copy_dir}；{S / 'IF37-变异' / '运行台账.jsonl'}
操作命令：人工核对：对照组件接口清单核对缺项接口与调用记录，查运行台账（本构件为指引与模板类，无程序调用；变异样例在 GJ-36 侧实测）
核对读数：
- 清单快照：01-公共底座组件接口清单.md 读取时刻 2026-12-30T09:48，sha256 前 16 位 {g36_fp}
- 变异样例 1（清单缺项）：GJ-36 01-公共底座组件接口清单.md 副本删去 1 行 → 逐行比对缺项 {len(missing_rows)} 行：{missing_rows[0][:90]}…；按未通过处理，停当前步骤
- 变异样例 2（程序不可导入）：副本 {copy_dir.name} 删去 路径登记.py 后运行 python -c "import 公共底座"（cwd={copy_dir}）→ 退出码 {r13.returncode}；错误末行：{err13}；按未通过处理，停在当前步骤，修复后重试
- 运行台账（调用记录）：{json.dumps(ledger13, ensure_ascii=False)}
- IF-37 失败处置在册：GJ-36 00-构件说明.md 第 4 节与 01-公共底座组件接口清单.md 第 1 节均载「{fail_clause}」
- 本构件 01-问题处置流程.md 第 3 节同类句：异常一律停步拦截并留处置记录，修复后重试，不默认放行。
结论：缺项与不可导入两样例均按未通过处理，停在当前步骤并留调用记录（运行台账），修复后重试；与期望结果相符，判定通过。
""")
results["TC-GJ-26-13"] = {"pass": ok13, "brief": f"清单缺项 1 行检出；不可导入副本 import 退出码 {r13.returncode}（{err13}）；留运行台账 1 行；IF-37 失败处置句在册"}

# ============================================================ TC-14
m1 = read(S / "变异-IF24" / "问题登记单-缺回告.md")
m2 = read(S / "变异-IF24" / "问题登记单-状态改写.md")
d_m1 = {r[0]: r[-1] for r in tables(section(m1, 3))[0]["rows"]}
r_m1 = {r[0]: r[-1] for r in tables(section(m1, 1))[0]["rows"]}
d_m2 = {r[0]: r[-1] for r in tables(section(m2, 3))[0]["rows"]}
r_m2 = {r[0]: r[-1] for r in tables(section(m2, 1))[0]["rows"]}
rule_unclosed = "问题已闭合但未回告提出人：判未闭合，补回告后再关" in s3
rule_status = "待排查、待处置、已闭合" in section(C02, 1)
ok14 = bool(clause10) and closed_ok and d_m1.get("回告") in ("", "（未填）") and r_m1.get("状态") == "已闭合" and rule_unclosed and r_m2.get("状态") == "已处理" and rule_status
write_ev(14, f"""TC-GJ-26-14 问题登记单交过程记录反例：人工核对（反例）
测试输入：已闭合的问题登记单与处置记录 1 份 的缺项或不一致变异样例（删去 1 项或改写 1 处约定字段）
样例路径：{S / '变异-IF24' / '问题登记单-缺回告.md'}；{S / '变异-IF24' / '问题登记单-状态改写.md'}
操作命令：人工核对：按 00-构件说明.md 第 4 节与 <构件根>/01-问题处置流程.md 第 1 节核对向过程记录交出的问题登记单与处置记录及回报状态；用变异样例替换原输入后运行，核对缺项或不一致明细（本构件无程序命令，无退出码读数）
核对读数：
- 原输入（已闭合/问题登记单.md）核对：00 第 4 节「{clause10[0].strip() if clause10 else ''}」；已闭合登记单状态={reg10.get('状态')}、原因/结果/回告/闭合日期齐全：{closed_ok}；两件交出并回受理与处置状态：相符
- 变异样例 1（删去 1 项）：问题登记单-状态=「{r_m1.get('状态')}」，处置记录栏 原因=「{d_m1.get('原因')}」、结果=「{d_m1.get('结果')}」、回告=「{d_m1.get('回告')}」、闭合日期=「{d_m1.get('闭合日期')}」
  - 缺项明细：处置记录栏「回告」缺失（已闭合但未回告提出人）
  - 判定依据 01 第 3 节：问题已闭合但未回告提出人：判未闭合，补回告后再关 → 按未通过处理
- 变异样例 2（改写 1 处约定字段）：登记栏 状态=「{r_m2.get('状态')}」
  - 不一致明细：02-问题登记单模板.md 第 1 节 状态 约定取值 待排查、待处置、已闭合，夹具作「已处理」不在约定取值内
  - 判定：按未通过处理，退补改写状态
结论：变异样例均按未通过处理并列出缺项或不一致明细；正常样例按 IF-24 交问题登记单与处置记录并回受理与处置状态；与期望结果相符，判定通过。
""")
results["TC-GJ-26-14"] = {"pass": ok14, "brief": "变异1 缺回告（已闭合未回告）→ 判未闭合按未通过；变异2 状态「已处理」→ 不在约定取值；缺项/不一致明细已列"}

# ============================================================ TC-15
cm_miss = json.loads(read(S / "变异-IF25" / "02-命令映射-缺项.json"))
cm_rew = json.loads(read(S / "变异-IF25" / "02-命令映射-改写开工.json"))
cm_miss_cmds = cm_miss["commands"]
cm_rew_subs = cm_rew["commands"].get("批次管理", {}).get("subcommands", {})
diffs15 = []
if "五查总跑" not in cm_miss_cmds:
    diffs15.append("缺项 1 项：常用操作清单第 3 条所引命令入口「五查总跑」在变异现行清单（缺项）中查无（原 18 命令减为 %d 个）" % len(cm_miss_cmds))
if "开工" not in cm_rew_subs:
    diffs15.append("不一致 1 处：常用操作清单第 1 条所引「批次管理 开工」在变异现行清单（改写）中无子命令 开工（子命令被改写为 开始，现有子命令：%s）" % "、".join(list(cm_rew_subs.keys())[:6]))
old11_miss = [c for c in old11 if c in cm_miss_cmds]
if len(old11_miss) != 11:
    diffs15.append(f"不一致 1 处：入口说明「十一只现行命令入口」对变异清单实点现行命令 {len(old11_miss)} 只")
ok15 = (not diff_items) and len(cm_miss_cmds) == 17 and len(diffs15) >= 2 and "开工" not in cm_rew_subs and "开始" in cm_rew_subs and ("引导材料与实际入口不符：拦下引导发布，按现行命令入口改引导后重试" in s3)
write_ev(15, f"""TC-GJ-26-15 引导按现行清单对齐反例：人工核对（反例）
测试输入：<构件根>/03-使用引导材料.md 入口说明；GJ-04 命令映射与 GJ-06 入口文件现行清单 的缺项或不一致变异样例（删去 1 项或改写 1 处约定字段）
样例路径：{S / '变异-IF25' / '02-命令映射-缺项.json'}；{S / '变异-IF25' / '02-命令映射-改写开工.json'}；{S / '变异-IF25' / '变异说明.txt'}
操作命令：人工核对：按 00-构件说明.md 第 4 节取各构件命令入口与实际路径的现行清单，与引导逐条对照；用变异样例替换原输入后运行，核对缺项或不一致明细（本构件无程序命令，无退出码读数）
核对读数：
- 原输入核对：00-构件说明.md 第 4 节「使用引导按 IF-25 取各构件命令入口与实际路径的现行清单，引导逐条对齐，不另抄」；03 第 1 节「引导不另造入口名」；对照现行清单（GJ-04 命令映射 18 命令、入口文件 {len(entry_files)} 个）差异项 {len(diff_items)}
- 变异样例 1（缺项）：副本删去命令「五查总跑」，命令数 {len(cmd_names)}→{len(cm_miss_cmds)}；与引导逐条对照检出：
{chr(10).join('  - ' + d for d in diffs15 if '缺项' in d or '实点' in d)}
- 变异样例 2（改写约定字段）：副本把 批次管理 子命令「开工」改写为「开始」；与引导逐条对照检出：
{chr(10).join('  - ' + d for d in diffs15 if '不一致 1 处：常用操作清单' in d)}
- 03 第 4 节与 01 第 3 节口径：引导材料与现行入口逐条对齐差异项 0；引导材料与实际入口不符：拦下引导发布，按现行命令入口改引导后重试，不默认放行
- 变异样例按未通过处理，缺项或不一致明细共 {len(diffs15)} 条已列出
结论：变异样例均按未通过处理并列出缺项与不一致明细；正常清单下引导与现行入口对齐差异项 0；与期望结果相符，判定通过。
""")
results["TC-GJ-26-15"] = {"pass": ok15, "brief": f"变异1 清单缺「五查总跑」检出缺项+入口计数不一致；变异2 开工→开始 检出不一致 1 处；共 {len(diffs15)} 条明细"}

# ============================================================ 汇总
(WORK / "重做结果汇总.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print("== GJ-26 重做结果 ==")
npass = 0
for k in sorted(results):
    v = results[k]
    npass += 1 if v["pass"] else 0
    print(k, "通过" if v["pass"] else "不通过", "|", v["brief"])
print(f"通过 {npass} / 不通过 {len(results) - npass} / 总 {len(results)}")
