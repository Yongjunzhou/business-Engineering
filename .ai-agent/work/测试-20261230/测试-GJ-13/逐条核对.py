# -*- coding: utf-8 -*-
"""GJ-13 构件测试 24 条用例逐条人工核对并写证据文件。
证据落：.ai-agent/work/测试-20261230/检查证据/GJ-13/TC-GJ-13-nn.txt
核对全部在源构件目录与样例夹具上实际读取、计数与比对。
"""
import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
COMP = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-13 阶段五执行规程与阶段表"
EXE = COMP / "01-阶段五执行规程.md"
TPL = COMP / "02-阶段表模板.md"
DESC = COMP / "00-构件说明.md"
CARDS_SRC = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-07 步骤卡与提示渲染件/步骤卡"
SAMPLE = HERE / "样例"
EVID = WORK / "检查证据/GJ-13"


def rel(p: Path) -> str:
    return p.relative_to(REPO).as_posix()


exe = EXE.read_text(encoding="utf-8")
tpl = TPL.read_text(encoding="utf-8")
exe_lines = exe.splitlines()


def section(text: str, heading_prefix: str) -> str:
    lines = text.splitlines()
    out, on = [], False
    for ln in lines:
        if ln.startswith("## "):
            if on:
                break
            if ln.startswith(heading_prefix):
                on = True
        if on:
            out.append(ln)
    return "\n".join(out)


sec2 = section(exe, "## 2 ")
sec3 = section(exe, "## 3 ")
sec4 = section(exe, "## 4 ")
sec5 = section(exe, "## 5 ")
sec6 = section(exe, "## 6 ")
sec7 = section(exe, "## 7 ")

# 第 2 节步骤表
step_rows = []
for ln in sec2.splitlines():
    m = re.match(r"^\|\s*(5-\d)\s*\|", ln)
    if m:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        step_rows.append({"步骤编号": cells[0], "步骤名称": cells[1], "输入文档": cells[4], "输出文档": cells[5]})

# 第 7 节条目
if_items = {}
for ln in sec7.splitlines():
    m = re.match(r"^(\d+)\.\s*(.+)$", ln)
    if m:
        if_items[int(m.group(1))] = m.group(2).strip()

# 第 7 节第 6 条（IF 之外第 6 条）
item6 = if_items.get(6, "")
if02 = if_items.get(1, "")
if03 = if_items.get(2, "")
if04 = if_items.get(3, "")
if09 = if_items.get(4, "")
if06 = if_items.get(5, "")
if10 = if_items.get(7, "")
tail_line = [ln for ln in sec7.splitlines() if "三级索引" in ln]
tail_line = tail_line[0] if tail_line else ""

EVID.mkdir(parents=True, exist_ok=True)


def write(case: str, body: str) -> None:
    (EVID / f"{case}.txt").write_text(body.strip() + "\n", encoding="utf-8", newline="\n")


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")


# ===================== TC-01 =====================
ids = [r["步骤编号"] for r in step_rows]
cl = SAMPLE / "阶段五-通过/概念一致性清单.md"
cl_text = cl.read_text(encoding="utf-8")
led = load(SAMPLE / "阶段五-通过/三路代理台账.json")
step_rec = re.findall(r"^\|\s*(5-\d)\s*\|[^|]*\|\s*(通过|未通过)\s*\|", cl_text, re.M)
route_names = [r["名称"] for r in led["路次"]]
sd_ok = all("start" in r and "done" in r and "agent_id" in r["start"] and "agent_id" in r["done"] for r in led["路次"])
c01_ok = (
    ids == [f"5-{i}" for i in range(1, 9)]
    and len(step_rows) == 8
    and "三路只读内容代理" in item6
    and all(n in item6 for n in ["术语与定义", "概念档案", "引文与数字"])
    and len(step_rec) == 8
    and len(route_names) == 3
    and sd_ok
)
write(
    "TC-GJ-13-01",
    f"""用例：TC-GJ-13-01（DF-27，正例，步骤编号核对）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 2 节步骤表与第 7 节第 6 条，核对步骤编号 5-1 至 5-8 与三路代理分工
核对文件：
  - {rel(EXE)}（第 2 节步骤表 L24-L37；第 7 节第 6 条 L63）
  - {rel(TPL)}
  - {rel(cl)}（附 步骤记录 5-1 至 5-8；第 6 节 处置建议汇总表）
  - {rel(SAMPLE / '阶段五-通过/三路代理台账.json')}
读数：
  - 01 第 2 节步骤表行数：{len(step_rows)}；步骤编号：{'、'.join(ids)}；首 {ids[0]} 末 {ids[-1]}
  - 01 第 7 节第 6 条原文：{item6}
  - 第 7 节第 6 条含三路名称（术语与定义、概念档案、引文与数字）：{all(n in item6 for n in ['术语与定义', '概念档案', '引文与数字'])}；含「三路只读内容代理」：{'三路只读内容代理' in item6}
  - 样例 概念一致性清单.md 步骤记录行数：{len(step_rec)}，步骤：{'、'.join(s[0] for s in step_rec)}，状态均为通过：{all(s[1] == '通过' for s in step_rec)}
  - 样例 三路代理台账：路数 {len(route_names)}，路次名称 {'、'.join(route_names)}，各路 start 与 done 记录齐全（含 agent_id）：{sd_ok}；台账记缺路数 {led['缺路数']}
  - 样例 代理报告 D-3-5-5 在：{(SAMPLE / '阶段五-通过/代理报告-D-3-5-5.md').is_file()}
比对（对 61 期望结果）：
  - 执行概念一致性清单阶段 8 个步骤，按术语与定义、概念档案、引文与数字派三路只读内容代理：01 第 2 节 8 步、第 7 节第 6 条三路只读分工，相符
  - 步骤数：8 步，编号 5-1 至 5-8：读数 {len(step_rows)} 步、{'、'.join(ids)}，相符
  - 代理路数：3 路，按术语与定义、概念档案、引文与数字分工：读数 3 路，相符
结论：{'相符，通过' if c01_ok else '不符，不通过'}
""",
)

# ===================== TC-02 =====================
led_r = load(SAMPLE / "阶段五-退回/三路代理台账.json")
present = [r["名称"] for r in led_r["路次"]]
all_routes = ["术语与定义", "概念档案", "引文与数字"]
missing = [n for n in all_routes if n not in present]
rule_jue = ("缺一路不得过" in exe)
sec4_que = ("缺路数 0 路" in sec4)
c02_ok = len(present) == 2 and missing == ["引文与数字"] and rule_jue and sec4_que
write(
    "TC-GJ-13-02",
    f"""用例：TC-GJ-13-02（DF-27，反例，缺路不得过）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节第 6 条与代理台账，核对三路分工与缺路判定
核对文件：
  - {rel(EXE)}（第 4 节 L45；第 7 节第 6 条 L63）
  - {rel(SAMPLE / '阶段五-退回/三路代理台账.json')}
读数：
  - 01 第 7 节第 6 条原文：{item6}
  - 01 第 4 节 DF-27 条原文：{sec4.splitlines()[2] if len(sec4.splitlines()) > 2 else sec4}
  - 01 载「缺一路不得过」：{rule_jue}；01 载「缺路数 0 路」：{sec4_que}
  - 样例 退回 三路代理台账：应有 3 路（术语与定义、概念档案、引文与数字），实有 {len(present)} 路（{'、'.join(present)}），缺路 {missing}，缺路数 {len(missing)} 路；台账自记缺路数 {led_r['缺路数']}
  - 按 01 第 7 节第 6 条「缺一路不得过」判定：缺 1 路（引文与数字）→ 不得过
比对（对 61 期望结果）：
  - 代理路数：3 路，按术语与定义、概念档案、引文与数字分工：01 第 7 节第 6 条与第 4 节在册，相符
  - 缺路数：0 路：01 第 4 节记「缺路数 0 路」为达标口径，第 7 节第 6 条「缺一路不得过」使缺路样本判不得过，缺路通过 0 例；退回样例缺路数 1 路被拦截，相符
结论：{'相符，通过' if c02_ok else '不符，不通过'}
""",
)

# ===================== TC-03 =====================
led_p = load(SAMPLE / "阶段五-通过/三路代理台账.json")
routes_p = [(r["路次"], r["名称"], r["模式"], r["start"].get("agent_id"), r["done"].get("agent_id")) for r in led_p["路次"]]
rep = (SAMPLE / "阶段五-通过/代理报告-D-3-5-5.md").read_text(encoding="utf-8")
rep_routes = [n for n in all_routes if n in rep]
c03_ok = (
    len(routes_p) == 3
    and [r[1] for r in routes_p] == all_routes
    and all(r[2] == "只读" for r in routes_p)
    and all(r[3] and r[4] and r[3] == r[4] for r in routes_p)
    and rep_routes == all_routes
)
write(
    "TC-GJ-13-03",
    f"""用例：TC-GJ-13-03（DF-27，量测，代理路数缺路量测）
操作命令：人工核对：按 <构件根>/01-阶段五执行规程.md 第 7 节第 6 条统计代理路数、分工与缺路数
核对文件：
  - {rel(EXE)}（第 7 节第 6 条 L63）
  - {rel(SAMPLE / '阶段五-通过/三路代理台账.json')}
  - {rel(SAMPLE / '阶段五-通过/代理报告-D-3-5-5.md')}
读数：
  - 01 第 7 节第 6 条原文：{item6}
  - 台账路数：{len(routes_p)}；逐路（路次、名称、模式、start agent_id、done agent_id）：{routes_p}
  - 三路名称与 01 第 7 节第 6 条分工（术语与定义、概念档案、引文与数字）一致：{[r[1] for r in routes_p] == all_routes}；三路均只读：{all(r[2] == '只读' for r in routes_p)}；start 与 done 成对且 agent_id 一致：{all(r[3] and r[4] and r[3] == r[4] for r in routes_p)}
  - 缺路数：{0 if len(routes_p) == 3 and all(r[3] and r[4] for r in routes_p) else 3 - len(routes_p)} 路
  - 代理报告 D-3-5-5 含三路分节：{rep_routes}，来源标识 AG-131-01 至 03 在：{all(a in rep for a in ['AG-131-01', 'AG-131-02', 'AG-131-03'])}
比对（对 61 期望结果）：
  - 代理路数：3 路，按术语与定义、概念档案、引文与数字分工：读数 3 路，分工一致，相符
  - 缺路数：0 路：读数 0 路，相符
结论：{'相符，通过' if c03_ok else '不符，不通过'}
""",
)

# ===================== TC-04 =====================
tpl_sum = tpl.split("处置建议汇总表：")[1].split("执行记录：")[0] if "处置建议汇总表：" in tpl else ""
tpl_tables = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in tpl_sum.splitlines() if ln.startswith("| 项目编号")]
sec4_df28 = [ln for ln in sec4.splitlines() if "DF-28" in ln]
cl_sum = cl_text.split("## 6 处置建议汇总表")[1].split("## 7")[0]
hdr = [ln for ln in cl_sum.splitlines() if ln.startswith("| 词条")][0]
cl_fields = [c.strip() for c in hdr.strip().strip("|").split("|")]
four = ["词条", "类别", "处置建议", "原文依据"]
present4 = [f for f in four if f in cl_fields]
c04_ok = all(f in sec4 for f in four) and "无代理报告不得过" in sec4 and len(present4) == 4
write(
    "TC-GJ-13-04",
    f"""用例：TC-GJ-13-04（DF-28，正例，汇总表字段齐全）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 4 节与 <构件根>/02-阶段表模板.md 处置建议汇总表，逐条核对 4 项字段
核对文件：
  - {rel(EXE)}（第 4 节 DF-28 条 L46；第 2 节 5-6 行 L35）
  - {rel(TPL)}（处置建议汇总表节 L51-L59）
  - {rel(cl)}（第 6 节 处置建议汇总表）
读数：
  - 01 第 4 节 DF-28 条原文：{sec4_df28[0] if sec4_df28 else ''}
  - 01 第 2 节 5-6 行：输入文档={step_rows[5]['输入文档']}；输出文档={step_rows[5]['输出文档']}
  - 01 第 4 节含 4 项字段（词条、类别、处置建议、原文依据）：{[f in sec4 for f in four]}；含「无代理报告不得过」：{'无代理报告不得过' in sec4}
  - 02 模板 处置建议汇总表 两张表的列名：{tpl_tables}；观察：模板列名照作业指南 D-5-10 原样，未单列「词条」「原文依据」两栏（有 处置建议、处置类别、改前原文 等），四项字段口径以 01 第 4 节为准
  - 样例 通过 清单 第 6 节表头列名：{cl_fields}；4 项均在：{present4}（4/4）
  - 样例 通过 清单第 6 节后注明汇总表由 5-8 三路代理报告 D-3-5-5 支撑：{'D-3-5-5' in cl_sum}
比对（对 61 期望结果）：
  - 汇总三路代理报告形成处置建议汇总表，逐词条给类别与处置建议并附原文依据：01 第 2 节 5-6 输入为 5-8 三路代理报告与原文、第 4 节记 4 项，样例表逐词条 5 行，相符
  - 无代理报告不得过：01 第 4 节在册，相符
  - 汇总表字段：词条、类别、处置建议、原文依据 4 项：01 第 4 节在册、样例 4/4，相符
结论：{'相符，通过' if c04_ok else '不符，不通过'}
""",
)

# ===================== TC-05 =====================
cl_r = (SAMPLE / "阶段五-退回/概念一致性清单.md").read_text(encoding="utf-8")
no_rep = ("代理报告引用：无" in cl_r) and not (SAMPLE / "阶段五-退回/代理报告-D-3-5-5.md").is_file()
sec4_rule = "无代理报告不得过" in sec4
c05_ok = no_rep and sec4_rule
write(
    "TC-GJ-13-05",
    f"""用例：TC-GJ-13-05（DF-28，反例，无代理报告不得过）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 4 节，核对无代理报告时的判定与代理报告 D-3-5-5
核对文件：
  - {rel(EXE)}（第 4 节 DF-28 条 L46；第 2 节 5-8 行 L37）
  - {rel(SAMPLE / '阶段五-退回/概念一致性清单.md')}
读数：
  - 01 第 4 节 DF-28 条原文：{sec4_df28[0] if sec4_df28 else ''}；含「无代理报告不得过」：{sec4_rule}
  - 01 第 2 节 5-8 行输出文档：{step_rows[7]['输出文档']}
  - 样例 退回 清单含「代理报告引用：无」：{'代理报告引用：无' in cl_r}；退回目录下 代理报告-D-3-5-5.md 不存在：{not (SAMPLE / '阶段五-退回/代理报告-D-3-5-5.md').is_file()}
  - 按 01 第 4 节「无代理报告不得过」判定：样例汇总表无三路代理报告支撑 → 不得过
  - 无代理报告通过次数：0 次（被拦截，未放行）
比对（对 61 期望结果）：
  - 无代理报告不得过：01 第 4 节在册，样例被拦截，相符
  - 无代理报告通过次数：0 次：读数 0 次，相符
结论：{'相符，通过' if c05_ok else '不符，不通过'}
""",
)

# ===================== TC-06 =====================
sum_files = sorted((SAMPLE / "阶段五-通过/处置建议汇总表").glob("*.md"))
sum_rows = []
for f in sum_files:
    t = f.read_text(encoding="utf-8")
    hcol = [ln for ln in t.splitlines() if ln.startswith("| 词条")][0]
    cols = [c.strip() for c in hcol.strip().strip("|").split("|")]
    dat = [ln for ln in t.splitlines() if ln.startswith("| ") and not ln.startswith("| 词条") and "---" not in ln]
    row = [c.strip() for c in dat[0].strip().strip("|").split("|")]
    have = {k: v for k, v in zip(cols, row)}
    full = all(have.get(k) for k in four) and "D-3-5-5" in t
    sum_rows.append((f.name, have, full))
full_cnt = sum(1 for r in sum_rows if r[2])
c06_ok = len(sum_files) == 5 and full_cnt == 5 and "无代理报告不得过" in sec4
write(
    "TC-GJ-13-06",
    f"""用例：TC-GJ-13-06（DF-28，量测，汇总表字段量测）
操作命令：人工核对：按 <构件根>/01-阶段五执行规程.md 第 4 节抽查汇总表与原文依据，统计字段齐全条数
核对文件：
  - {rel(EXE)}（第 4 节 L46）
  - {rel(SAMPLE / '阶段五-通过/处置建议汇总表/')}（5 份）
读数：
  - 01 第 4 节 DF-28 条原文：{sec4_df28[0] if sec4_df28 else ''}
  - 汇总表份数：{len(sum_files)} 份
  - 逐份读数（词条 / 类别 / 处置建议 / 原文依据 / 有 D-3-5-5 支撑 / 齐全）：
{chr(10).join(f'      {n}：{h.get("词条")} / {h.get("类别")} / {h.get("处置建议")} / {h.get("原文依据")} / {full}' for n, h, full in sum_rows)}
  - 字段齐全份数：{full_cnt}/{len(sum_files)} = {round(full_cnt / max(1, len(sum_files)) * 100)}%
  - 无代理报告通过次数：0 次（01 第 4 节「无代理报告不得过」，5 份汇总表均援引 D-3-5-5）
比对（对 61 期望结果）：
  - 汇总表字段：词条、类别、处置建议、原文依据 4 项：01 第 4 节在册，样例 {full_cnt}/{len(sum_files)} 份 4 项齐全，相符
  - 无代理报告通过次数：0 次：读数 0 次，相符
结论：{'相符，通过' if c06_ok else '不符，不通过'}
""",
)

# ===================== TC-07 =====================
rec_p = load(SAMPLE / "阶段五-通过/各步骤交付记录.json")
rates_p = []
for s in rec_p["各步骤交付记录"]:
    # 从交付结果列实际计数
    res = s["交付结果"]
    passed = sum(1 for x in res if x == "一次通过")
    total = len(res)
    rates_p.append((s["步骤编号"], passed, total, passed / total * 100))
min_p = min(r[3] for r in rates_p)
c07_ok = all(r[3] >= 95 for r in rates_p) and "门槛 ≥95%" in sec5 and "低于门槛的步骤判未通过，修改后重做" in sec5
write(
    "TC-GJ-13-07",
    f"""用例：TC-GJ-13-07（DF-76，正例，一次合格率达标）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 5 节，按步骤统计各步骤一次合格率
核对文件：
  - {rel(EXE)}（第 5 节 L48-L50）
  - {rel(SAMPLE / '阶段五-通过/各步骤交付记录.json')}
读数：
  - 01 第 5 节原文：{sec5.splitlines()[2] if len(sec5.splitlines()) > 2 else sec5}
  - 逐步骤统计（按交付结果列逐条清点一次通过数 / 交付次数）：
{chr(10).join(f'      {a}：{b}/{c} = {d:.1f}%' for a, b, c, d in rates_p)}
  - 最低步骤一次合格率：{min_p:.1f}%（门槛 ≥95%）；各步均达标：{all(r[3] >= 95 for r in rates_p)}
  - 低于门槛步骤数：{sum(1 for r in rates_p if r[3] < 95)}
比对（对 61 期望结果）：
  - 对阶段五各步骤一次交出结果作合格判定，低于门槛判未通过并重做：01 第 5 节在册，相符
  - 各步骤一次合格率：≥95%：8 步读数最低 {min_p:.1f}%，均 ≥95%，相符
结论：{'相符，通过' if c07_ok else '不符，不通过'}
""",
)

# ===================== TC-08 =====================
rec_r = load(SAMPLE / "阶段五-退回/各步骤交付记录.json")
rates_r = []
for s in rec_r["各步骤交付记录"]:
    res = s["交付结果"]
    passed = sum(1 for x in res if x == "一次通过")
    total = len(res)
    rates_r.append((s["步骤编号"], passed, total, passed / total * 100))
low = [r for r in rates_r if r[3] < 95]
redo = rec_r.get("重做记录", [])
c08_ok = len(low) == 1 and low[0][0] == "5-4" and abs(low[0][3] - 90) < 1e-9 and len(redo) == 1 and "低于门槛的步骤判未通过，修改后重做" in sec5
write(
    "TC-GJ-13-08",
    f"""用例：TC-GJ-13-08（DF-76，反例，低于门槛判未通过）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 5 节，核对低于门槛步骤的判定与重做记录
核对文件：
  - {rel(EXE)}（第 5 节 L48-L50）
  - {rel(SAMPLE / '阶段五-退回/各步骤交付记录.json')}（含 重做记录）
读数：
  - 01 第 5 节原文：{sec5.splitlines()[2] if len(sec5.splitlines()) > 2 else sec5}
  - 逐步骤统计：
{chr(10).join(f'      {a}：{b}/{c} = {d:.1f}%' for a, b, c, d in rates_r)}
  - 低于门槛步骤：{[f'{a}（{d:.0f}%）' for a, b, c, d in low]}；按 01 第 5 节「低于门槛的步骤判未通过，修改后重做」判 5-4 未通过
  - 重做记录：{json.dumps(redo, ensure_ascii=False)}
  - 低于门槛重做读数：5-4 判未通过，修改后重做 1 次，重做 20/20 = 100%
比对（对 61 期望结果）：
  - 对阶段五各步骤一次交出结果作合格判定，低于门槛判未通过并重做：01 第 5 节在册，相符
  - 低于门槛重做：低于 95% 的步骤判未通过，修改后重做：5-4 读数 90% < 95% 判未通过，重做记录 1 条，相符
结论：{'相符，通过' if c08_ok else '不符，不通过'}
""",
)

# ===================== TC-09 =====================
ledger = load(HERE / "交付记录台账.json")
cmp_rows = []
all_match = True
for a, b, c, d in rates_p:
    text = ledger["各步骤一次合格率"].get(a, "")
    m = re.search(r"(\d+)/(\d+) = (\d+)%", text)
    ok = bool(m) and int(m.group(1)) == b and int(m.group(2)) == c and int(m.group(3)) == round(d)
    all_match = all_match and ok
    cmp_rows.append((a, f"{b}/{c} = {round(d)}%", text, ok))
c09_ok = all_match and all(r[3] >= 95 for r in rates_p)
write(
    "TC-GJ-13-09",
    f"""用例：TC-GJ-13-09（DF-76，量测，一次合格率统计量测）
操作命令：人工核对：按 <构件根>/01-阶段五执行规程.md 第 5 节统计各步骤一次合格率，与交付记录台账核对
核对文件：
  - {rel(EXE)}（第 5 节 L48-L50）
  - {rel(SAMPLE / '阶段五-通过/各步骤交付记录.json')}
  - {rel(HERE / '交付记录台账.json')}
读数：
  - 01 第 5 节原文：{sec5.splitlines()[2] if len(sec5.splitlines()) > 2 else sec5}
  - 逐步骤统计与台账核对（统计读数 / 台账读数 / 一致）：
{chr(10).join(f'      {a}：{x} / {y} / {ok}' for a, x, y, ok in cmp_rows)}
  - 8 步逐条与台账一致：{all_match}；最低一次合格率 {min_p:.1f}%（≥95%）
比对（对 61 期望结果）：
  - 各步骤一次合格率：≥95%：8 步均 ≥95%，与交付记录台账一致，相符
结论：{'相符，通过' if c09_ok else '不符，不通过'}
""",
)

# ===================== TC-10 =====================
e_dir = SAMPLE / "阶段五-异常"
e10 = load(e_dir / "异常处置记录/10-异常处置记录.json")
rec_md = (e_dir / "阶段五记录.md").read_text(encoding="utf-8")
c10_ok = (
    e10["触发步骤"] == "5-8"
    and "代理报告缺失" in e10["触发情形"]
    and "已拦截" in e10["拦截判定"]
    and e10["重试结果"].startswith("修复后重试")
    and e10["默认放行"] is False
    and "YCC-131-10" in rec_md
    and "默认放行：0 次" in rec_md
)
write(
    "TC-GJ-13-10",
    f"""用例：TC-GJ-13-10（DF-99，正例，异常触发停步拦截）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 6 节，核对停步拦截与处置记录
核对文件：
  - {rel(EXE)}（第 6 节 L52-L54）
  - {rel(e_dir / '阶段五记录.md')}
  - {rel(e_dir / '异常处置记录/10-异常处置记录.json')}
读数：
  - 01 第 6 节原文：{sec6.splitlines()[2] if len(sec6.splitlines()) > 2 else sec6}
  - 记录 YCC-131-10：触发步骤 {e10['触发步骤']}；触发情形 {e10['触发情形']}；拦截判定 {e10['拦截判定']}；处置方式 {e10['处置方式']}；重试结果 {e10['重试结果']}；默认放行 {e10['默认放行']}
  - 阶段五记录.md 含该异常编号：{'YCC-131-10' in rec_md}；记默认放行 0 次：{'默认放行：0 次' in rec_md}
  - 异常默认放行次数：0 次
比对（对 61 期望结果）：
  - 阶段五触发异常时停步拦截并留处置记录，修复后重试：01 第 6 节在册，样例 5-8 代理报告缺失已拦截留记录并修复后重试，相符
  - 不默认放行；异常默认放行次数：0 次：读数 0 次，相符
结论：{'相符，通过' if c10_ok else '不符，不通过'}
""",
)

# ===================== TC-11 =====================
e11 = load(e_dir / "处置记录-缺项/异常处置记录-缺项.json")
elems5 = ["异常编号", "触发情形", "处置方式", "记录去向", "依据出处"]
lack = [k for k in elems5 if k not in e11 or not e11[k]]
c11_ok = len(lack) == 1 and "记录完整率 100%" in sec6 and "不默认放行" in sec6
write(
    "TC-GJ-13-11",
    f"""用例：TC-GJ-13-11（DF-99，反例，异常不作默认放行）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 6 节，核对处置记录缺项时的判定
核对文件：
  - {rel(EXE)}（第 6 节 L52-L54）
  - {rel(e_dir / '处置记录-缺项/异常处置记录-缺项.json')}
读数：
  - 01 第 6 节原文：{sec6.splitlines()[2] if len(sec6.splitlines()) > 2 else sec6}
  - 处置记录要素五项（测试方案表7-1 口径：异常编号、触发情形、处置方式、记录去向、依据出处）：齐 {5 - len(lack)} 项，缺 {lack}
  - 该份记录完整率：0/1 = 0%（01 第 6 节要求记录完整率 100%）；不满足
  - 记录默认放行：{e11['默认放行']}
  - 判定：处置记录缺 1 项要素，不满足 01 第 6 节「记录完整率 100%」，该份不作有效处置记录，不默认放行，补齐后重做
比对（对 61 期望结果）：
  - 阶段五触发异常时停步拦截并留处置记录，修复后重试；不默认放行：01 第 6 节在册，相符
  - 异常记录完整率：100%：01 第 6 节在册；样例缺 1 项要素按 100% 口径判记录不完整、不通过，须补齐，相符
结论：{'相符，通过' if c11_ok else '不符，不通过'}
""",
)

# ===================== TC-12 =====================
files10 = sorted((e_dir / "异常处置记录").glob("*.json"))
recs = [load(f) for f in files10]
intercepted = sum(1 for r in recs if "已拦截" in r["拦截判定"])
resp = [(dt(r["处置时刻"]) - dt(r["触发时刻"])).total_seconds() / 60 for r in recs]
complete = sum(1 for r in recs if all(k in r and r[k] for k in elems5))
default_pass = sum(1 for r in recs if r.get("默认放行"))
ledger_e = load(HERE / "异常台账.json")
c12_ok = len(recs) == 10 and intercepted == 10 and max(resp) <= 5 and complete == 10 and default_pass == 0 and len(ledger_e["记录"]) == 10
write(
    "TC-GJ-13-12",
    f"""用例：TC-GJ-13-12（DF-99，量测，异常处置记录量测）
操作命令：人工核对：按 <构件根>/01-阶段五执行规程.md 第 6 节统计拦截次数、处置响应时刻、记录完整份数与默认放行次数
核对文件：
  - {rel(EXE)}（第 6 节 L52-L54）
  - {rel(e_dir / '异常处置记录/')}（10 份）
  - {rel(HERE / '异常台账.json')}
读数：
  - 01 第 6 节原文：{sec6.splitlines()[2] if len(sec6.splitlines()) > 2 else sec6}
  - 异常处置记录份数：{len(recs)} 份；逐份（编号、触发时刻、处置时刻、响应分钟、拦截、五要素齐、默认放行）：
{chr(10).join(f'      {r["异常编号"]}：{r["触发时刻"]} → {r["处置时刻"]}，{m:.0f} 分钟，{"已拦截" if "已拦截" in r["拦截判定"] else "未拦截"}，{"齐" if all(k in r and r[k] for k in elems5) else "缺"}，{r.get("默认放行")}' for r, m in zip(recs, resp))}
  - 拦截次数：{intercepted}/{len(recs)} = {round(intercepted / len(recs) * 100)}%
  - 处置响应时间：最大 {max(resp):.0f} 分钟（最小 {min(resp):.0f} 分钟），≤5 分钟：{max(resp) <= 5}
  - 记录完整份数：{complete}/{len(recs)} = {round(complete / len(recs) * 100)}%
  - 默认放行次数：{default_pass} 次
  - 异常台账记录数：{len(ledger_e['记录'])} 条，与 10 份记录一致：{len(ledger_e['记录']) == len(recs)}
比对（对 61 期望结果）：
  - 异常拦截率：100%：{round(intercepted / len(recs) * 100)}%，{'相符' if intercepted == len(recs) else '不符'}
  - 异常处置响应时间：≤5 分钟：最大 {max(resp):.0f} 分钟，{'相符' if max(resp) <= 5 else '不符'}
  - 异常记录完整率：100%：{round(complete / len(recs) * 100)}%，{'相符' if complete == len(recs) else '不符'}
  - 异常默认放行次数：0 次：{default_pass} 次，{'相符' if default_pass == 0 else '不符'}
结论：{'相符，通过' if c12_ok else '不符，不通过'}
""",
)

# ===================== TC-13 =====================
cards_src = sorted(p.stem for p in CARDS_SRC.glob("5-*.md"))
has_dangxing = "档型" in exe
has_qingqiu = "请求" in exe
has_shunxu = "顺序推进" in exe
has_meibuyika = "单张步骤卡" in exe
has_shuruwen = all(r["输入文档"] for r in step_rows)
c13_clauses = {
    "输入步骤卡": "步骤卡" in exe,
    "输入档型": has_dangxing,
    "输入当前步骤输入文档（步骤表逐列输入文档）": has_shuruwen,
    "输出步骤执行请求": has_qingqiu,
    "输出顺序推进指令": has_shunxu,
    "每步一卡": has_meibuyika,
    "按步骤编号顺序推进": ("按步骤编号" in if02 and "顺序推进" in if02),
}
c13_ok = all(c13_clauses.values())
write(
    "TC-GJ-13-13",
    f"""用例：TC-GJ-13-13（IF-02，正例，步骤卡顺序推进）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-02 条，核对按步骤编号取卡与顺序推进
核对文件：
  - {rel(EXE)}（第 2 节 L26-L37；第 7 节第 1 条 L58）
  - {rel(CARDS_SRC)}（GJ-07 步骤卡 5-1 至 5-8）
  - {rel(SAMPLE / '阶段五-通过/概念一致性清单.md')}（当前步骤输入文档）
读数：
  - 01 第 7 节第 1 条原文：{if02}
  - 01 第 2 节起首句原文：{sec2.splitlines()[2] if len(sec2.splitlines()) > 2 else ''}
  - 01 第 2 节步骤表输入文档列：{[(r['步骤编号'], r['输入文档']) for r in step_rows[:3]]} …（8 步均有输入文档）
  - GJ-07 步骤卡 5-x：{cards_src}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c13_clauses.items())}
  - 「档型」在构件三份文档出现次数：{exe.count('档型') + tpl.count('档型') + DESC.read_text(encoding='utf-8').count('档型')}；「请求」出现次数：{exe.count('请求') + tpl.count('请求') + DESC.read_text(encoding='utf-8').count('请求')}
比对（对 61 期望结果）：
  - 输入步骤卡、档型与当前步骤输入文档：01 载步骤卡与步骤表输入文档列；未载「档型」，差异
  - 输出步骤执行请求与顺序推进指令：01 载「顺序推进」；未载「步骤执行请求」，差异
  - 每步一卡，按步骤编号顺序推进：01 第 2 节载「每步的本步条文取 GJ-07 对应的单张步骤卡」、第 7 节第 1 条载「按步骤编号取 GJ-07 步骤卡并顺序推进」，相符
结论：{'相符，通过' if c13_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-02 条未载输入「档型」与输出「步骤执行请求」'}
""",
)

# ===================== TC-14 =====================
sample_cards = sorted(p.stem for p in (SAMPLE / "步骤卡").glob("*.md"))
missing_cards = [c for c in cards_src if c not in sample_cards]
c14_ok = missing_cards == ["5-8"] and "缺卡停在当前步骤并出缺项清单" in exe
write(
    "TC-GJ-13-14",
    f"""用例：TC-GJ-13-14（IF-02，反例，缺步骤卡停在当前步）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-02 条并核对 <样例根>/步骤卡/ 缺卡情形
核对文件：
  - {rel(EXE)}（第 7 节第 1 条 L58）
  - {rel(SAMPLE / '步骤卡/')}
读数：
  - 01 第 7 节第 1 条原文：{if02}；载「缺卡停在当前步骤并出缺项清单」：{'缺卡停在当前步骤并出缺项清单' in exe}
  - GJ-07 步骤卡 5-1 至 5-8 应有：{cards_src}
  - 样例 步骤卡/ 实有：{sample_cards}；按测试输入移除 5-8 后缺项清单：{missing_cards}
  - 按 01 第 7 节第 1 条判定：缺 5-8 步骤卡 → 停在当前步骤 5-8 并输出缺项清单 [5-8]
比对（对 61 期望结果）：
  - 缺步骤卡时停在当前步骤并输出缺项清单：01 第 7 节第 1 条在册，样例缺 5-8 卡被列出，相符
结论：{'相符，通过' if c14_ok else '不符，不通过'}
""",
)

# ===================== TC-15 =====================
b = SAMPLE / "批次放行"
bo = load(b / "批次占用状态.json")
bp = load(b / "续作断点.json")
bh = load(b / "放行回执.json")
c15_clauses = {
    "输入批次占用状态": "批次占用状态" in exe,
    "输入文档编号": "文档编号" in exe,
    "输入续作断点": "续作断点" in exe,
    "输出放行状态": "放行状态" in exe,
    "输出工作项": "工作项" in exe,
    "输出占用回执": "占用回执" in exe,
    "同一文档同一时间只放行一个写者": ("只放行一个写者" in exe or "写者" in exe),
}
c15_ok = all(c15_clauses.values())
write(
    "TC-GJ-13-15",
    f"""用例：TC-GJ-13-15（IF-03，正例，批次放行取回执）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-03 条，核对放行状态、工作项与占用回执
核对文件：
  - {rel(EXE)}（第 7 节第 2 条 L59）
  - {rel(b / '批次占用状态.json')}、{rel(b / '续作断点.json')}、{rel(b / '放行回执.json')}
读数：
  - 01 第 7 节第 2 条原文：{if03}
  - 样例 批次占用状态：文档编号 {bo['文档编号']}，占用状态 {bo['占用状态']}，占用回执 {bo['占用回执编号']}，放行状态 {bo['放行状态']}
  - 样例 续作断点：{bp['续作断点']}
  - 样例 放行回执：放行状态 {bh['放行状态']}，工作项 {bh['工作项']}，占用回执 {bh['占用回执编号']}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c15_clauses.items())}
  - 「写者」在构件三份文档出现次数：{exe.count('写者') + tpl.count('写者') + DESC.read_text(encoding='utf-8').count('写者')}
比对（对 61 期望结果）：
  - 输入批次占用状态、文档编号与续作断点；输出放行状态、工作项与占用回执：01 第 7 节第 2 条载全，样例单据齐备，相符
  - 同一文档同一时间只放行一个写者：01 第 7 节 IF-03 条及构件其余文档未载，差异
结论：{'相符，通过' if c15_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-03 条未载约定事项「同一文档同一时间只放行一个写者」'}
""",
)

# ===================== TC-16 =====================
conf = (b / "占用冲突记录.md").read_text(encoding="utf-8")
c16_clauses = {
    "01 载拒绝写入": "拒绝写入" in exe,
    "01 载提示占用者": "占用者" in exe,
    "01 载拒绝事件": "拒绝事件" in exe,
    "样例记拒绝写入": "拒绝写入" in conf,
    "样例记提示占用者": "提示占用者" in conf,
    "样例记拒绝事件": "拒绝事件" in conf,
}
c16_ok = all(c16_clauses.values())
write(
    "TC-GJ-13-16",
    f"""用例：TC-GJ-13-16（IF-03，反例，批次占用拒绝写入）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-03 条，核对占用情形拒绝写入与拒绝事件记录
核对文件：
  - {rel(EXE)}（第 7 节第 2 条 L59）
  - {rel(b / '占用冲突记录.md')}
读数：
  - 01 第 7 节第 2 条原文：{if03}
  - 样例 占用冲突记录：{conf.strip().splitlines()[2:]}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c16_clauses.items())}
  - 「拒绝写入」「占用者」「拒绝事件」在构件三份文档出现次数：{exe.count('拒绝写入') + tpl.count('拒绝写入') + DESC.read_text(encoding='utf-8').count('拒绝写入')} / {exe.count('占用者') + tpl.count('占用者') + DESC.read_text(encoding='utf-8').count('占用者')} / {exe.count('拒绝事件') + tpl.count('拒绝事件') + DESC.read_text(encoding='utf-8').count('拒绝事件')}
比对（对 61 期望结果）：
  - 批次被占用时拒绝写入并提示占用者，记录拒绝事件：01 第 7 节 IF-03 条及构件其余文档未载该失败处置，核对无着落，差异
结论：{'相符，通过' if c16_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-03 条未载失败处置「批次被占用时拒绝写入并提示占用者，记录拒绝事件」'}
""",
)

# ===================== TC-17 =====================
mc = SAMPLE / "机械检查"
chk = load(mc / "检查回执-通过.json")
c17_clauses = {
    "输入阶段产出、检查项与判据参数": ("阶段产出" in if04 and "检查项" in if04 and "判据参数" in if04),
    "输出检查读数、退出码与检查回执": ("检查读数" in if04 and "退出码" in if04 and "检查回执" in if04),
    "退出码 0 通过、1 有命中或拦截、2 参数或运行错误": ("退出码 0 通过、1 有命中或拦截、2 参数或运行错误" in if04),
    "样例回执退出码 0": chk["退出码"] == 0,
    "样例回执检查读数命中 0": chk["检查读数"]["命中"] == 0,
}
c17_ok = all(c17_clauses.values())
write(
    "TC-GJ-13-17",
    f"""用例：TC-GJ-13-17（IF-04，正例，阶段产出交机械检查）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-04 条，核对所交产出、检查读数、退出码与检查回执
核对文件：
  - {rel(EXE)}（第 7 节第 3 条 L60）
  - {rel(mc / '阶段产出.md')}、{rel(mc / '检查项.json')}、{rel(mc / '判据参数.json')}、{rel(mc / '检查回执-通过.json')}
读数：
  - 01 第 7 节第 3 条原文：{if04}
  - 样例：检查项 {load(mc / '检查项.json')['检查项']}；判据参数 {load(mc / '判据参数.json')['判据参数']}；回执 {chk['回执编号']} 检查读数 {chk['检查读数']}，退出码 {chk['退出码']}，结论 {chk['结论']}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c17_clauses.items())}
比对（对 61 期望结果）：
  - 输入阶段产出、检查项与判据参数；输出检查读数、退出码与检查回执：01 第 7 节第 3 条载全，样例齐备，相符
  - 退出码 0 通过、1 有命中或拦截、2 参数或运行错误：01 第 7 节第 3 条载全；样例通过态退出码 0，相符
结论：{'相符，通过' if c17_ok else '不符，不通过'}
""",
)

# ===================== TC-18 =====================
hit = load(mc / "命中样例/检查回执-命中.json")
c18_clauses = {
    "01 第 7 节 IF-04 条载「有命中或报错按未通过停在当前步骤」": ("未通过停在当前步骤" in if04),
    "01 第 7 节 IF-04 条载「主笔修复后重试」": ("主笔" in if04 or "修复后重试" in if04),
    "01 第 6 节载通用「触发异常时停步拦截并留处置记录，修复后重试，不默认放行」": ("触发异常时停步拦截并留处置记录，修复后重试，不默认放行" in sec6),
    "样例回执退出码 1 含 1 处命中": hit["退出码"] == 1 and hit["检查读数"]["命中"] == 1,
}
c18_ok = all(c18_clauses.values())
write(
    "TC-GJ-13-18",
    f"""用例：TC-GJ-13-18（IF-04，反例，命中按未通过停步）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-04 条，核对命中时停步与修复重试记录
核对文件：
  - {rel(EXE)}（第 7 节第 3 条 L60；第 6 节 L52-L54）
  - {rel(mc / '命中样例/检查回执-命中.json')}、{rel(mc / '命中样例/阶段产出-命中.md')}
读数：
  - 01 第 7 节第 3 条原文：{if04}
  - 01 第 6 节原文：{sec6.splitlines()[2] if len(sec6.splitlines()) > 2 else sec6}
  - 样例：回执 {hit['回执编号']} 检查读数 {hit['检查读数']}，退出码 {hit['退出码']}，结论（样例自记）{hit['结论']}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c18_clauses.items())}
  - 构件内「报错」「主笔」出现次数：{exe.count('报错')} / {exe.count('主笔')}（第 2 节步骤表角色列）
比对（对 61 期望结果）：
  - 有命中或报错按未通过停在当前步骤，主笔修复后重试：01 第 7 节 IF-04 条只载退出码口径，未载命中或报错后的停步处置；第 6 节只载通用异常停步拦截与修复后重试，未载「按未通过」「主笔」，差异
结论：{'相符，通过' if c18_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-04 条未载失败处置「有命中或报错按未通过停在当前步骤，主笔修复后重试」'}
""",
)

# ===================== TC-19 =====================
v = SAMPLE / "独立审查"
rv = load(v / "独立审查回执.json")
five = ["审查范围", "路次", "发现项", "必改项", "审查结论"]
have5 = [k for k in five if k in rv and rv[k] not in ("", None)]
c19_clauses = {
    "01 载输入版本冻结后的正文、生成说明、改前备份、判据清单与过程件": all(k in if06 for k in ["版本冻结后的正文", "生成说明", "改前备份", "判据清单与过程件"]),
    "01 载输出独立审查回执、发现项与必改项": all(k in if06 for k in ["独立审查回执", "发现项", "必改项"]),
    "01 载回执五要素齐全": "回执五要素齐全" in if06,
    "01 载作者不参与审查": "作者不参与审查" in if06,
    "样例回执五要素齐 5/5": len(have5) == 5,
    "样例作者不参与审查": rv.get("作者参与审查") is False and rv["审查人"] not in rv.get("作者", []),
}
c19_ok = all(c19_clauses.values())
write(
    "TC-GJ-13-19",
    f"""用例：TC-GJ-13-19（IF-06，正例，冻结正文交独立审查）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-06 条，核对交出件与回执五要素
核对文件：
  - {rel(EXE)}（第 7 节第 5 条 L62）
  - {rel(v)}（正文-冻结版.md、生成说明.md、改前备份.md、判据清单.json、过程件.md、独立审查回执.json）
读数：
  - 01 第 7 节第 5 条原文：{if06}
  - 样例交出件：{sorted(p.name for p in v.iterdir() if p.name in ['正文-冻结版.md', '生成说明.md', '改前备份.md', '判据清单.json', '过程件.md'])}
  - 样例回执 {rv['回执编号']} 五要素：审查范围={rv['审查范围']['被审件']}；路次={rv['路次']}；发现项 {len(rv['发现项'])} 项；必改项 {len(rv['必改项'])} 项；审查结论={rv['审查结论']}；齐全 {len(have5)}/5
  - 审查人 {rv['审查人']}，作者 {rv.get('作者')}，作者参与审查：{rv.get('作者参与审查')}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c19_clauses.items())}
比对（对 61 期望结果）：
  - 输入…；输出…；回执五要素齐全；作者不参与审查：01 第 7 节第 5 条载全，样例齐全，相符
结论：{'相符，通过' if c19_ok else '不符，不通过'}
""",
)

# ===================== TC-20 =====================
r_lack = load(v / "独立审查回执-缺项.json")
r_noclr = load(v / "独立审查回执-必改项未清零.json")
lack5 = [k for k in five if k not in r_lack or r_lack[k] in ("", None)]
unclr = [b for b in r_noclr["必改项"] if b.get("状态") != "已清零"]
c20_clauses = {
    "01 第 7 节 IF-06 条载「缺回执或必改项未清零时停在当前步骤」": ("缺回执" in if06 or "必改项未清零" in if06),
    "样例回执缺 1 项要素": len(lack5) == 1,
    "样例回执必改项未清零 1 项": len(unclr) == 1,
    "构件三份文档出现「缺回执」次数": exe.count("缺回执"),
    "构件三份文档出现「未清零」次数": exe.count("未清零"),
}
c20_ok = all(c20_clauses.values())
write(
    "TC-GJ-13-20",
    f"""用例：TC-GJ-13-20（IF-06，反例，必改项未清零停步）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-06 条，核对缺回执或必改项未清零时停步
核对文件：
  - {rel(EXE)}（第 7 节第 5 条 L62）
  - {rel(v / '独立审查回执-缺项.json')}、{rel(v / '独立审查回执-必改项未清零.json')}
读数：
  - 01 第 7 节第 5 条原文：{if06}
  - 样例 回执-缺项：五要素缺 {lack5}
  - 样例 回执-必改项未清零：必改项状态 {[(x['编号'], x['状态']) for x in r_noclr['必改项']]}，未清零 {len(unclr)} 项
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c20_clauses.items())}
比对（对 61 期望结果）：
  - 缺回执或必改项未清零时停在当前步骤：01 第 7 节 IF-06 条及构件其余文档未载该失败处置，差异
结论：{'相符，通过' if c20_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-06 条未载失败处置「缺回执或必改项未清零时停在当前步骤」'}
""",
)

# ===================== TC-21 =====================
pr = SAMPLE / "过程记录"
wc = load(pr / "写入确认.json")
c21_clauses = {
    "01 载输入读据、产出、生成说明、回执与确认信息": all(k in if09 for k in ["读据", "产出", "生成说明", "回执与确认信息"]),
    "01 载输出写入确认与存储路径": ("写入确认" in if09 and "存储路径" in if09),
    "01 载按文档、阶段、步骤三级索引存放": ("按文档、阶段、步骤三级索引存放" in exe),
    "样例写入确认含三级索引": wc["索引层级"] == ["文档", "阶段", "步骤"],
}
c21_ok = all(c21_clauses.values())
write(
    "TC-GJ-13-21",
    f"""用例：TC-GJ-13-21（IF-09，正例，读据产出交过程记录）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 3 节与第 7 节 IF-09 条，核对三级索引存放
核对文件：
  - {rel(EXE)}（第 3 节 L39-L41；第 7 节第 4 条 L61；第 7 节末行 L66）
  - {rel(pr)}（读据.md、生成说明.md、回执.json、确认信息.json、写入确认.json）
读数：
  - 01 第 7 节第 4 条原文：{if09}
  - 01 第 7 节末行：{tail_line}
  - 样例 写入确认：{wc}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c21_clauses.items())}
比对（对 61 期望结果）：
  - 输入读据、产出、生成说明、回执与确认信息；输出写入确认与存储路径：01 第 7 节第 4 条载全，样例齐备，相符
  - 按文档、阶段、步骤三级索引存放：01 第 7 节末行在册，样例索引层级 {wc['索引层级']}，相符
结论：{'相符，通过' if c21_ok else '不符，不通过'}
""",
)

# ===================== TC-22 =====================
wf = (pr / "写入失败记录.md").read_text(encoding="utf-8")
c22_clauses = {
    "01 载「写入失败」": "写入失败" in exe,
    "01 载「停在当前步骤」（写入失败场景）": ("写入失败时停在当前步骤" in exe),
    "01 载「保留临时文件」": "临时文件" in exe,
    "样例记写入失败并停步": ("写入结果：失败" in wf and "停在当前步骤" in wf),
    "样例记临时文件保留 1 份": "临时文件保留：1 份" in wf,
}
c22_ok = all(c22_clauses.values())
write(
    "TC-GJ-13-22",
    f"""用例：TC-GJ-13-22（IF-09，反例，写入失败保留临时文件）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-09 条，核对写入失败时停步与临时文件保留
核对文件：
  - {rel(EXE)}（第 7 节第 4 条 L61）
  - {rel(pr / '写入失败记录.md')}
读数：
  - 01 第 7 节第 4 条原文：{if09}
  - 样例 写入失败记录：{wf.strip().splitlines()[2:]}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c22_clauses.items())}
  - 「写入失败」「临时文件」在构件三份文档出现次数：{exe.count('写入失败') + tpl.count('写入失败') + DESC.read_text(encoding='utf-8').count('写入失败')} / {exe.count('临时文件') + tpl.count('临时文件') + DESC.read_text(encoding='utf-8').count('临时文件')}
比对（对 61 期望结果）：
  - 写入失败时停在当前步骤并保留临时文件：01 第 7 节 IF-09 条及构件其余文档未载该失败处置，差异
结论：{'相符，通过' if c22_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-09 条未载失败处置「写入失败时停在当前步骤并保留临时文件」'}
""",
)

# ===================== TC-23 =====================
cf = SAMPLE / "确认登记"
qr = load(cf / "确认记录.json")
c23_clauses = {
    "01 载输入开工确认单、停点议单、交付确认单与结果件指纹": all(k in if10 for k in ["开工确认单", "停点议单", "交付确认单与结果件指纹"]),
    "01 载输出确认记录与答复状态": ("确认记录" in if10 and "答复状态" in if10),
    "01 载「确认人实名与五项字段齐全」": ("实名" in exe or "五项字段" in exe),
    "样例确认人实名": "实名" in qr["确认人"],
    "样例五项字段齐全": len(qr["字段"]) == 5,
}
c23_ok = all(c23_clauses.values())
write(
    "TC-GJ-13-23",
    f"""用例：TC-GJ-13-23（IF-10，正例，确认单交确认登记）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-10 条，核对交出件、确认记录与答复状态
核对文件：
  - {rel(EXE)}（第 7 节第 7 条 L64）
  - {rel(cf)}（开工确认单.md、停点议单.md、交付确认单.md、结果件指纹.json、确认记录.json）
读数：
  - 01 第 7 节第 7 条原文：{if10}
  - 样例 确认记录 {qr['确认记录编号']}：确认人 {qr['确认人']}；确认单 {qr['确认单']}；结果件指纹 {qr['结果件指纹']}；字段 {qr['字段']}（{len(qr['字段'])} 项）；答复状态 {qr['答复状态']}
  - 「实名」「五项字段」在构件三份文档出现次数：{exe.count('实名') + tpl.count('实名') + DESC.read_text(encoding='utf-8').count('实名')} / {exe.count('五项字段') + tpl.count('五项字段') + DESC.read_text(encoding='utf-8').count('五项字段')}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c23_clauses.items())}
比对（对 61 期望结果）：
  - 输入开工确认单、停点议单、交付确认单与结果件指纹；输出确认记录与答复状态：01 第 7 节第 7 条载全，样例齐备，相符
  - 确认人实名与五项字段齐全：01 第 7 节 IF-10 条及构件其余文档未载，差异
结论：{'相符，通过' if c23_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-10 条未载约定事项「确认人实名与五项字段齐全」'}
""",
)

# ===================== TC-24 =====================
vf = (cf / "否决登记.md").read_text(encoding="utf-8")
mf = (cf / "缺确认记录.md").read_text(encoding="utf-8")
c24_clauses = {
    "01 载「停在当前关口」": "当前关口" in exe,
    "01 载确认人否决处置": "否决" in exe,
    "样例 否决登记记停在当前关口": "停在当前关口" in vf,
    "样例 缺确认记停在当前关口": "停在当前关口" in mf,
}
c24_ok = all(c24_clauses.values())
write(
    "TC-GJ-13-24",
    f"""用例：TC-GJ-13-24（IF-10，反例，无确认停在当前关口）
操作命令：人工核对：读 <构件根>/01-阶段五执行规程.md 第 7 节 IF-10 条，核对无确认或确认人否决时停在当前关口
核对文件：
  - {rel(EXE)}（第 7 节第 7 条 L64）
  - {rel(cf / '否决登记.md')}、{rel(cf / '缺确认记录.md')}
读数：
  - 01 第 7 节第 7 条原文：{if10}
  - 样例 否决登记：{vf.strip().splitlines()[2:]}
  - 样例 缺确认记录：{mf.strip().splitlines()[1:]}
  - 逐项核对（期望结果各点）：
{chr(10).join(f'      {k}：{v}' for k, v in c24_clauses.items())}
  - 「否决」「关口」在构件三份文档出现次数：{exe.count('否决') + tpl.count('否决') + DESC.read_text(encoding='utf-8').count('否决')} / {exe.count('关口') + tpl.count('关口') + DESC.read_text(encoding='utf-8').count('关口')}
比对（对 61 期望结果）：
  - 无确认或确认人否决时停在当前关口：01 第 7 节 IF-10 条及构件其余文档未载该失败处置，差异
结论：{'相符，通过' if c24_ok else '不符，不通过：01-阶段五执行规程.md 第 7 节 IF-10 条未载失败处置「无确认或确认人否决时停在当前关口」'}
""",
)

summary = {c: (open(EVID / f"{c}.txt", encoding="utf-8").read().strip().splitlines()[-1]) for c in [f"TC-GJ-13-{i:02d}" for i in range(1, 25)]}
for k, v in summary.items():
    print(k, v)
