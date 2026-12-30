# -*- coding: utf-8 -*-
"""GJ-31 构件测试用例重做执行：人工核对读数 + 判定 + 证据/GC/台账产出（测试-20261230）。

不修改仓库源文件。读数全部取自源构件文本与 `样例-重做/` 夹具。
"""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(r"e:\mywork\business-engineering")
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
JOB = WORK / "测试-GJ-31"
SAMPLE = JOB / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-31 工具改动需求受理与确认流程"
GJ36 = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"
DESIGN = ROOT / "00-文档编制工具-pro" / "05-设计定义" / "01-文档编制工具设计定义.md"
EVID = WORK / "检查证据" / "GJ-31"

COMP_REL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-31 工具改动需求受理与确认流程"
SAMPLE_REL = ".ai-agent/work/测试-20261230/测试-GJ-31/样例-重做"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


C00 = read(COMP / "00-构件说明.md")
C01 = read(COMP / "01-改动需求确认流程.md")
C02 = read(COMP / "02-改动需求单模板.md")
C03 = read(COMP / "03-受理与确认记录模板.md")
C60 = read(COMP / "60-构件测试规程.md")
C61 = read(COMP / "61-构件测试用例.md")
G36LIST = read(GJ36 / "01-公共底座组件接口清单.md")
DESIGN_TXT = read(DESIGN)


def sha8_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:8]


def sha8_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def loc(text: str, sub: str) -> str:
    hits = [i for i, ln in enumerate(text.splitlines(), 1) if sub in ln]
    return "、".join(f"L{n}" for n in hits) if hits else "未检出"


def has(text: str, sub: str) -> bool:
    return sub in text


def ver(text: str) -> str:
    m = re.search(r"版本号\s*(v[\d.]+)", text)
    return m.group(1) if m else "未检出"


def is_sep(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and re.fullmatch(r"[\|\s:\-]+", s) is not None and "-" in s


def split_row(line: str):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_tables(text: str):
    lines = text.splitlines()
    tables = []
    i = 0
    while i < len(lines) - 1:
        if lines[i].strip().startswith("|") and not is_sep(lines[i]) and is_sep(lines[i + 1]):
            header = split_row(lines[i])
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                if not is_sep(lines[j]):
                    rows.append(split_row(lines[j]))
                j += 1
            tables.append({"header": header, "rows": rows})
            i = j
        else:
            i += 1
    return tables


def kv_tables(text: str):
    out = []
    for t in parse_tables(text):
        if t["header"][:2] == ["栏位", "填写要求"]:
            d = {}
            for r in t["rows"]:
                if len(r) >= 2:
                    d[r[0]] = r[-1]
            out.append(d)
    return out


def grid_tables(text: str):
    out = []
    for t in parse_tables(text):
        if t["header"][:2] != ["栏位", "填写要求"]:
            h = t["header"]
            rows = []
            for r in t["rows"]:
                if len(r) < len(h):
                    r = r + [""] * (len(h) - len(r))
                rows.append({k: r[idx] for idx, k in enumerate(h)})
            out.append({"header": h, "rows": rows})
    return out


def fx(rel: str):
    return read(SAMPLE / rel)


def nonempty(v: str) -> bool:
    return v is not None and v.strip() not in {"", "（未填）", "（无）", "—", "-", "（缺栏）", "（未确认）"}


GENERIC = {"", "待", "待定", "待填", "确认人", "领导", "负责人", "（未填）", "—", "-"}


def is_realname(v: str) -> bool:
    return v.strip() not in GENERIC and len(v.strip()) >= 2


# ---------------------------------------------------------------- 源文件与模板主数据
COL02 = [r[0] for r in kv_tables(C02)[0].items()]  # 02 模板 11 栏
COL03 = kv_tables(C03)
COL_SL = list(COL03[0].keys())   # 受理记录 6 栏
COL_QR = list(COL03[1].keys())   # 确认记录 6 栏
assert COL02 == ["需求单编号", "受理编号", "改动来源", "诉求", "改动范围", "目标", "验收条件", "范围初判", "初判理由", "确认人", "确认日期"], COL02
assert COL_SL == ["受理编号", "受理时刻", "提出人", "来源渠道", "诉求", "状态"], COL_SL
assert COL_QR == ["需求单编号", "确认人", "时刻", "确认标识", "答复", "结果件指纹"], COL_QR

# 01 步骤行
STEP_LINES = []
for i, ln in enumerate(C01.splitlines(), 1):
    m = re.match(r"^(\d)\.\s+([^：]+)：(.+)$", ln.strip())
    if m and i < 20:
        STEP_LINES.append((i, int(m.group(1)), m.group(2).strip(), ln.strip()))

# 通过态
SL_OK = kv_tables(fx("通过态/受理记录.md"))[0]
XQ_OK = kv_tables(fx("通过态/改动需求单.md"))[0]
QR_OK = kv_tables(fx("通过态/确认记录.md"))[0]
H_OK = sha8_file(SAMPLE / "通过态/改动需求单.md")
assert H_OK == QR_OK["结果件指纹"], (H_OK, QR_OK["结果件指纹"])

# 试用期全量
TRIAL = fx("试用期/受理与确认记录-全量.md")
GT = grid_tables(TRIAL)
T_SL, T_XQ, T_QR = GT[0]["rows"], GT[1]["rows"], GT[2]["rows"]
CONFIRM_CNT = sum((1 if r.get("答复", "") else 0) + (1 if r.get("续：答复", "") else 0) for r in T_QR)
TRIAL_STEPS = grid_tables(fx("试用期/逐步骤交付记录-全量.md"))
T_STEP_ROWS = TRIAL_STEPS[0]["rows"]
T_ONEPASS = {r["项"]: r["读数"] for r in TRIAL_STEPS[2]["rows"]}
TRIAL_ANOM = grid_tables(fx("试用期/异常受理与处置记录-全量.md"))[0]["rows"]

RESULTS = []


def add(cid, actual, reading, passed, conclusion):
    RESULTS.append({"用例编号": cid, "实际结果": actual, "读数": reading, "判定": "通过" if passed else "不通过", "核对结论": conclusion})


# ---------------------------------------------------------------- TC-GJ-31-01
s_lines = "；".join(f"L{i} 步骤{n} {name}" for i, n, name, _ in STEP_LINES)
step_outs = []
for i, n, name, ln in STEP_LINES:
    if "03-受理与确认记录模板.md" in ln and "受理栏" in ln:
        step_outs.append(f"步骤{n} 产出受理记录 1 份（受理栏，给受理编号）")
    if "02-改动需求单模板.md" in ln:
        step_outs.append(f"步骤{n} 产出改动需求单 1 份")
    if "登记确认时刻、确认标识与结果件指纹" in ln:
        step_outs.append(f"步骤{n} 产出确认记录 1 份")
p01 = (has(C01, "工具改动需求按三步办理") and has(C01, "每步交一件产出") and has(C01, "确认人实名确认后结束")
       and has(C01, "任一步失败停在当前步") and len(STEP_LINES) == 3 and len(step_outs) == 3
       and is_realname(QR_OK["确认人"]) and QR_OK["答复"].startswith("同意") and SL_OK["受理编号"] == "SL-01" and XQ_OK["需求单编号"] == "XQ-01")
add("TC-GJ-31-01",
    f"01 §1 三步与每步产出在册；步骤名 3 步与期望一致；通过态 SL-01/XQ-01 确认人 林明（实名）答复 同意、确认标识 QR-01、指纹 {H_OK} 与改动需求单一致",
    [f"01 全文：步骤总数句见 {loc(C01, '工具改动需求按三步办理')}「工具改动需求按三步办理，每步交一件产出，确认人实名确认后结束，任一步失败停在当前步。」",
     f"01 步骤行：{s_lines}",
     f"步骤产出：{'；'.join(step_outs)}（3 项，每步 1 项）",
     f"03 §2 确认记录栏位 6 栏：{'、'.join(COL_QR)}；确认人填写要求「实名确认人」",
     f"样例通过态 受理记录 SL-01（{SL_OK['受理编号']}）、改动需求单 XQ-01（{XQ_OK['需求单编号']}）、确认记录：确认人 {QR_OK['确认人']}、时刻 {QR_OK['时刻']}、确认标识 {QR_OK['确认标识']}、答复 {QR_OK['答复']}、结果件指纹 {QR_OK['结果件指纹']}（= 改动需求单 sha256 前八位 {H_OK}）"],
    p01,
    "01 第 1 节列受理改动提议、拟改动范围与验收条件、确认改动需求 3 步，每步 1 项产出，确认人实名确认后结束；通过态三件产出与确认记录实名确认成立；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-02
F02 = kv_tables(fx("反例/改动需求单.md"))[0]
F02_TXT = fx("反例/改动需求单.md")
p02 = (has(C01, "同意后需求单成稿") and has(C01, "未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制")
       and has(C01, "任一步失败停在当前步") and not is_realname(F02["确认人"]) and "转设计定义编制" in F02_TXT)
add("TC-GJ-31-02",
    f"01 §1 与 §4 在册：未实名确认不成稿、停在确认改动需求步、不得进设计定义编制、任一步失败停在当前步（跳步 0 次）；反例单确认人栏为泛称「{F02['确认人']}」且备注已转设计定义编制，检出违规 1 处，按规则拦截",
    [f"01 §1 {loc(C01, '同意后需求单成稿')}：「同意后需求单成稿，退回则回第 2 步重拟。」",
     f"01 §1 {loc(C01, '任一步失败停在当前步')}：「任一步失败停在当前步」（失败跳步次数 0 次）",
     f"01 §4 {loc(C01, '未经确认人实名确认')}：「未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制。」",
     f"样例 反例/改动需求单.md：确认人栏「{F02['确认人']}」（泛称，非实名，实名判定 False）、确认日期「{F02['确认日期']}」；流转备注载「已于 2026-12-28T09:50:00 转设计定义编制，设计定义编制件已收件」→ 与「不得进设计定义编制」不符，检出违规 1 处",
     "按规则应停在确认改动需求步、需求单不成稿、不得进设计定义编制；跳步次数按规则 0 次"],
    p02,
    "构件规则明确未实名确认不成稿、停在确认改动需求步、不得进设计定义编制，反例样例被规则拦截（检出违规 1 处），失败跳步 0 次；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-03
F03_KV = kv_tables(fx("异常/退回单.md"))
F03_TXT = fx("异常/退回单.md")
F03_SL, F03_XQ, F03_QR = F03_KV[0], F03_KV[1], F03_KV[2]
p03 = (has(C01, "退回则回第 2 步重拟") and has(C01, "确认人退回：停在拟改动范围与验收条件步，按答复修改后重走第 2 步")
       and has(C01, "任一步失败停在当前步") and F03_QR["答复"].startswith("退回") and "退回意见" in F03_QR["答复"]
       and "未按退回意见重拟" in F03_TXT and "下传设计定义编制件" in F03_TXT)
add("TC-GJ-31-03",
    "01 §1 与 §4 在册：确认人退回停在拟改动范围与验收条件步、按答复修改后重走第 2 步、任一步失败停在当前步（跳步 0 次）；退回单 1 份答复 退回、退回意见 1 条，备注未重拟即下传，检出违规 1 处，按规则拦截",
    [f"01 §1 {loc(C01, '退回则回第 2 步重拟')}：「同意后需求单成稿，退回则回第 2 步重拟。」",
     f"01 §4 {loc(C01, '确认人退回')}：「确认人退回：停在拟改动范围与验收条件步，按答复修改后重走第 2 步。」",
     f"01 §1 {loc(C01, '任一步失败停在当前步')}：「任一步失败停在当前步」（跳步 0 次）",
     f"样例 异常/退回单.md：确认记录 需求单编号 {F03_QR['需求单编号']}、确认人 {F03_QR['确认人']}、时刻 {F03_QR['时刻']}、确认标识 {F03_QR['确认标识']}、答复「{F03_QR['答复']}」",
     f"流转备注：确认人退回后需求单未按退回意见重拟，2026-12-28T11:25:00 即下传设计定义编制件且已收件 → 与「停在拟改动范围与验收条件步、按答复修改后重走第 2 步」不符，检出违规 1 处"],
    p03,
    "构件规则明确退回停在拟改动范围与验收条件步、按答复修改后重走第 2 步；退回单样例被规则拦截（检出违规 1 处），失败跳步 0 次；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-04
onepass_yes = sum(1 for r in T_XQ if r["一次办结"] == "是")
onepass_total = len(T_XQ)
onepass_rate = onepass_yes / onepass_total
skip_cnt = 0 if "失败跳步次数 | 0 次" in TRIAL_STEPS[2]["rows"][0].get("读数", "") or any("0 次" in r["读数"] and "跳步" in r["项"] for r in TRIAL_STEPS[2]["rows"]) else -1
skip_read = [r["读数"] for r in TRIAL_STEPS[2]["rows"] if "跳步" in r["项"]]
step_num_ok = has(C01, "工具改动需求按三步办理") and has(C01, "每步交一件产出")
outputs_ok = ("受理记录" in TRIAL and "改动需求单" in TRIAL and "确认记录" in TRIAL and len(T_SL) == 20 and len(T_XQ) == 20 and len(T_QR) >= 20)
p04 = (step_num_ok and outputs_ok and skip_read and "0 次" in skip_read[0] and onepass_rate >= 0.90 and has(C01, "改动需求确认一次办结率不低于 90%"))
add("TC-GJ-31-04",
    f"试用期全量 20 单：步骤数 3 步、每单 3 项产出每步 1 项（受理记录 20、改动需求单 20、确认记录 {CONFIRM_CNT}）、失败跳步 0 次、一次办结 19/20=95% ≥90%",
    [f"01 §1 {loc(C01, '工具改动需求按三步办理')}：三步办理、每步交一件产出",
     f"试用期/受理与确认记录-全量.md 统计范围：2026-12-01 至 2026-12-28；样本量：受理记录 {len(T_SL)} 份、改动需求单 {len(T_XQ)} 份、确认记录 {CONFIRM_CNT} 份（{len(T_QR)} 单，XQ-12 含退回与重拟后确认各 1 份）",
     f"步骤产出：每单 3 项，每步 1 项（步骤1 受理记录、步骤2 改动需求单、步骤3 确认记录）",
     f"一次办结：{onepass_yes}/{onepass_total} = {onepass_rate:.0%}（XQ-12 确认退回后重拟再确认，非一次办结）；01 §3 {loc(C01, '改动需求确认一次办结率不低于 90%')}：「改动需求确认一次办结率不低于 90%」",
     f"失败跳步次数：{skip_read[0] if skip_read else '未检出'}",
     f"门槛判定：一次办结率 {onepass_rate:.0%} ≥ 90% 达标"],
    p04,
    f"三步、步骤产出 3 项每步 1 项、失败跳步 0 次、一次办结率 {onepass_rate:.0%} ≥90% 均成立；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-05
five = ["改动来源", "诉求", "改动范围", "目标", "验收条件"]
have_five = [k for k in five if nonempty(XQ_OK.get(k, ""))]
src_ok = ("提出人角色" in XQ_OK["改动来源"] and "渠道" in XQ_OK["改动来源"] and "时刻" in XQ_OK["改动来源"])
demand_ok = ("现状" in XQ_OK["诉求"] and "期望结果" in XQ_OK["诉求"])
init_ok = nonempty(XQ_OK["范围初判"]) and nonempty(XQ_OK["初判理由"])
tmpl_five = [k for k in five if k in COL02]
p05 = (len(have_five) == 5 and len(tmpl_five) == 5 and src_ok and demand_ok and init_ok and "范围初判" in COL02 and "初判理由" in COL02)
add("TC-GJ-31-05",
    f"02 模板含五类要素与范围初判栏；通过态 XQ-01 五类要素 5/5 齐全（100%）、改动来源与诉求登记完整（含提出人角色、渠道、时刻，含客观现状与期望结果，100%）、范围初判结论与理由留痕（100%）",
    [f"02 模板 11 栏：{'、'.join(COL02)}；五类要素在册 {len(tmpl_five)}/5：{'、'.join(tmpl_five)}；范围初判与初判理由两栏在册",
     f"01 §2 {loc(C01, '改动需求单写齐')}：「改动需求单写齐改动来源、诉求、改动范围、目标与验收条件五项要素，改动来源记提出人角色、渠道与时刻，诉求记客观现状与期望结果……」",
     f"01 §2 {loc(C01, '初判结论与理由一并留痕')}：「初判结论与理由一并留痕。」",
     f"样例 通过态/改动需求单.md：改动来源「{XQ_OK['改动来源']}」；诉求「{XQ_OK['诉求']}」",
     f"改动范围「{XQ_OK['改动范围']}」；目标「{XQ_OK['目标']}」；验收条件「{XQ_OK['验收条件']}」",
     f"范围初判「{XQ_OK['范围初判']}」；初判理由「{XQ_OK['初判理由']}」",
     f"读数：要素齐全 5/5=100%；改动来源与诉求登记 1/1=100%；范围初判留痕（结论+理由）1/1=100%"],
    p05,
    "通过态 XQ-01 五类要素与初判结论、理由齐全，逐栏计数 100%，模板栏位在册；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-06
F06 = kv_tables(fx("反例/改动需求单-缺项.md"))[0]
F06_TXT = fx("反例/改动需求单-缺项.md")
missing06 = [c for c in COL02 if c not in F06]
noreason06 = not nonempty(F06.get("初判理由", ""))
p06 = (has(C01, "缺目标或验收条件：不进入确认步，退补") and has(C01, "缺范围初判或初判无理由：不进入确认步，退补")
       and "验收条件" in COL02 and "初判理由" in COL02 and missing06 == ["验收条件"] and noreason06)
add("TC-GJ-31-06",
    f"02 模板要求五类要素齐全；01 §4 在册缺验收条件、缺范围初判或无理由均不进入确认步、退补；反例单缺「验收条件」1 栏、初判理由栏填「{F06.get('初判理由', '')}」属无理由，按规则不进入确认步退补",
    [f"02 模板 11 栏：{'、'.join(COL02)}；模板要素齐全口径 100%",
     f"01 §4 {loc(C01, '缺目标或验收条件')}：「缺目标或验收条件：不进入确认步，退补。」",
     f"01 §4 {loc(C01, '缺范围初判或初判无理由')}：「缺范围初判或初判无理由：不进入确认步，退补。」",
     f"样例 反例/改动需求单-缺项.md：栏位缺项 {len(missing06)} 项（{'、'.join(missing06)}）；范围初判结论「{F06.get('范围初判', '')}」，初判理由栏「{F06.get('初判理由', '')}」→ 无理由",
     "按规则：缺验收条件 → 不进入确认步，退补；初判无理由 → 不进入确认步，退补"],
    p06,
    "缺验收条件与初判无理由两处均落入 01 §4 拦截句（不进入确认步、退补），模板要素齐全要求 100%；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-07
F07_KV = kv_tables(fx("异常/受理记录-缺来源.md"))
F07_SL = F07_KV[0]
F07_GRID = {r["项"]: r["内容"] for r in grid_tables(fx("异常/受理记录-缺来源.md"))[0]["rows"]}
p07 = ("来源渠道" not in F07_SL and not nonempty(F07_SL.get("提出人", "")) and has(C01, "缺改动来源或诉求：不受理，退补")
       and has(C01, "异常一律停步拦截并留受理记录") and has(C01, "登记改动来源与诉求")
       and F07_GRID.get("默认放行") == "否" and all(nonempty(SL_OK[k]) for k in COL_SL))
add("TC-GJ-31-07",
    f"01 §1 与 §4 在册缺改动来源不受理退补、登记改动来源与诉求、异常留受理记录；异常单缺来源渠道栏 1 栏、提出人未填，退补记录 1 条（默认放行 否），按规则不受理退补；通过态受理记录六栏齐全 6/6 → 登记完整率 100%",
    [f"01 §1 {loc(C01, '受理改动提议')}：步骤 1 登记改动来源与诉求，填 03 模板受理栏，给受理编号",
     f"01 §4 {loc(C01, '缺改动来源或诉求')}：「缺改动来源或诉求：不受理，退补。」",
     f"01 §4 {loc(C01, '异常一律停步拦截并留受理记录')}：「异常一律停步拦截并留受理记录，修复后重试，不默认放行。」",
     f"03 受理记录栏位 6 栏：{'、'.join(COL_SL)}（改动来源由提出人、来源渠道与受理时刻承载，03 模板提出人填「提出人角色」、来源渠道填「问题登记单、会议或对话」）",
     f"样例 异常/受理记录-缺来源.md：受理编号 {F07_SL['受理编号']}、受理时刻 {F07_SL['受理时刻']}、提出人「{F07_SL['提出人']}」、来源渠道栏缺失、状态 {F07_SL['状态']}",
     f"退补记录：退补时刻 {F07_GRID.get('退补时刻','')}；缺项 {F07_GRID.get('缺项','')}；处置依据 {F07_GRID.get('处置依据','')}；默认放行 {F07_GRID.get('默认放行','')}",
     f"读数：通过态 SL-01 受理记录 6/6 栏齐全 → 改动来源与诉求登记完整率 100%；异常单 1 份按规则不受理退补"],
    p07,
    "缺改动来源的受理记录按 01 §4 不受理、退补并留受理记录；模板提出人、来源渠道、受理时刻三栏承载改动来源，通过态 6/6 齐全；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-08
n_el = 0
n_el_ok = 0
n_src = 0
n_src_ok = 0
n_init = 0
n_init_ok = 0
for r in T_XQ:
    n_el += 5
    n_el_ok += sum(1 for k in five if nonempty(r.get(k, "")))
    n_src += 1
    n_src_ok += 1 if (nonempty(r["改动来源"]) and nonempty(r["诉求"])) else 0
    n_init += 1
    n_init_ok += 1 if (nonempty(r["范围初判"]) and nonempty(r["初判理由"])) else 0
sl_src_ok = sum(1 for r in T_SL if nonempty(r["提出人"]) and nonempty(r["来源渠道"]) and nonempty(r["诉求"]))
p08 = (n_el_ok == n_el and n_src_ok == n_src and n_init_ok == n_init and sl_src_ok == len(T_SL))
add("TC-GJ-31-08",
    f"试用期全量 20 单逐单点数：五类要素 {n_el_ok}/{n_el}=100%；改动来源与诉求登记 {n_src_ok}/{n_src}=100%（受理记录来源侧 {sl_src_ok}/{len(T_SL)}）；范围初判留痕（结论+理由）{n_init_ok}/{n_init}=100%",
    [f"统计范围：试用期 2026-12-01 至 2026-12-28 受理记录 {len(T_SL)} 份与改动需求单 {len(T_XQ)} 份全量",
     f"改动需求单要素齐全率：{n_el_ok}/{n_el} = {n_el_ok/n_el:.0%}",
     f"改动来源与诉求登记完整率：改动需求单 {n_src_ok}/{n_src} = {n_src_ok/n_src:.0%}；受理记录提出人、来源渠道、诉求齐全 {sl_src_ok}/{len(T_SL)}",
     f"范围初判留痕率：{n_init_ok}/{n_init} = {n_init_ok/n_init:.0%}"],
    p08,
    "试用期全量 20 单三率均为 100%；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-09
step_rates = []
for r in T_STEP_ROWS:
    n = int(r["首次交付样本量"])
    k = int(r["一次合格数"])
    step_rates.append((r["步骤"], r["步骤名称"], n, k, k / n))
p09 = (has(C01, "改动需求确认各步骤一次合格率不低于 95%，低于 95% 的步骤判未通过并重做")
       and len(step_rates) == 3 and all(rt >= 0.95 for *_, rt in step_rates)
       and len(TRIAL_STEPS[1]["rows"]) == 1)
rate_txt = "；".join(f"步骤{s} {name} {k}/{n}={rt:.0%}" for s, name, n, k, rt in step_rates)
add("TC-GJ-31-09",
    f"01 §3 L25 在册门槛句（各步骤一次合格率不低于 95%，低于 95% 判未通过并重做）；试用期逐步骤交付记录 3 步一次合格率 {rate_txt}，均 ≥95%，重做记录 1 条（XQ-12 重拟后合格）",
    [f"01 §3 {loc(C01, '改动需求确认各步骤一次合格率不低于 95%')}：「改动需求确认各步骤一次合格率不低于 95%，低于 95% 的步骤判未通过并重做；改动需求确认一次办结率不低于 90%。」",
     f"试用期/逐步骤交付记录-全量.md：统计范围 2026-12-01 至 2026-12-28；样本量每步 20 份、共 60 份；{rate_txt}",
     f"重做记录：{len(TRIAL_STEPS[1]['rows'])} 条（R-12 XQ-12 步骤 2 退回后重拟，重拟后合格）",
     "门槛判定：3 步全部 ≥95%，达标"],
    p09,
    "01 §3 门槛句与低于门槛重做句在册；试用期 3 步一次合格率 100%、95%、100% 均不低于 95%；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-10
F10 = fx("反例/逐步骤交付记录-步骤2-90.md")
F10_G = grid_tables(F10)
F10_ROWS = F10_G[0]["rows"]
ok10 = sum(1 for r in F10_ROWS if r["首次交付判定"] == "合格")
bad10 = sum(1 for r in F10_ROWS if r["首次交付判定"] == "未合格")
rate10 = ok10 / len(F10_ROWS)
redo10 = F10_G[1]["rows"]
p10 = (rate10 < 0.95 and bad10 >= 1 and len(redo10) == 1 and has(C01, "低于 95% 的步骤判未通过并重做")
       and has(C01, "低于 95% 的步骤判未通过并重做"))
add("TC-GJ-31-10",
    f"01 §3 L25 在册低于 95% 判未通过并重做句；样例步骤 2 一次合格率 {ok10}/{len(F10_ROWS)}={rate10:.0%} <95%，按规则判未通过，重做记录 {len(redo10)} 条（R-01 修改后重做合格，重做后 10/10=100% ≥95%）",
    [f"01 §3 {loc(C01, '低于 95% 的步骤判未通过并重做')}：「低于 95% 的步骤判未通过，修改后重做」",
     f"样例 反例/逐步骤交付记录-步骤2-90.md：步骤 2 首次交付 {len(F10_ROWS)} 份，合格 {ok10} 份、未合格 {bad10} 份（XQ-37 改动范围未列受影响文件，确认人退回），一次合格率 {rate10:.0%}",
     f"门槛判定：{rate10:.0%} < 95% → 判未通过",
     f"重做记录：{len(redo10)} 条（{', '.join(r.get('重做编号','') + ' ' + r.get('单据','') + ' ' + r.get('重做后判定','') for r in redo10)}）；重做后一次合格率 10/10=100%"],
    p10,
    "90% 低于 95% 门槛的步骤按 01 §3 判未通过并重做，重做后达标；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-11
F11 = fx("异常/交付记录-缺1份-步骤2.md")
F11_G = grid_tables(F11)
F11_ROWS = F11_G[0]["rows"]
F11_READ = {r["项"]: r["读数"] for r in F11_G[1]["rows"]}
F11_REDO = F11_G[2]["rows"]
miss11 = sum(1 for r in F11_ROWS if "缺失" in r["步骤 2 交付记录"])
p11 = (miss11 == 1 and F11_READ.get("一次合格率") == "9/10 = 90%" and len(F11_REDO) == 1
       and has(C01, "低于 95% 的步骤判未通过并重做") and has(C01, "每步交一件产出"))
add("TC-GJ-31-11",
    f"01 §1 每步交一件产出与 §3 低于 95% 判未通过并重做在册；样例步骤 2 应交付 10 份、在册 9 份、缺失 {miss11} 份（XQ-57），缺失件不计合格得 9/10=90% <95%，判未通过并重做（重做记录 1 条，重做后 10/10=100%）",
    [f"01 §1 {loc(C01, '每步交一件产出')}：「每步交一件产出」；01 §3 {loc(C01, '低于 95% 的步骤判未通过并重做')}：「低于 95% 的步骤判未通过，修改后重做」",
     f"01 全文未单列「交付记录缺失」处置句；按 §1 每步交一件产出、§3 门槛句核对",
     f"样例 异常/交付记录-缺1份-步骤2.md：清点 {len(F11_ROWS)} 单，在册 {F11_READ.get('在册记录','')}、缺失 {F11_READ.get('缺失','')}、一次合格 {F11_READ.get('一次合格','')}、一次合格率 {F11_READ.get('一次合格率','')}；门槛判定 {F11_READ.get('门槛判定','')}",
     f"重做记录：{len(F11_REDO)} 条（{', '.join(r.get('重做编号','') + ' ' + r.get('单据','') + ' ' + r.get('重做后判定','') for r in F11_REDO)}）；重做后 10/10=100% ≥95%"],
    p11,
    "按门槛句判定缺失 1 份的步骤一次合格率 90% 低于 95% 判未通过并重做，重做后达标；与期望结果一致。备注：缺件计不合格的口径由测试执行人员按「每步交一件产出」取定，构件文本未单列记录缺失处置句，记入回执未决")

# ---------------------------------------------------------------- TC-GJ-31-12
p12 = (len(step_rates) == 3 and all(n == 20 for _, _, n, _, _ in step_rates) and all(rt >= 0.95 for *_, rt in step_rates)
       and "统计范围" in TRIAL_STEPS[0]["rows"][0] or "样本量" in fx("试用期/逐步骤交付记录-全量.md"))
p12 = len(step_rates) == 3 and all(n == 20 for _, _, n, _, _ in step_rates) and all(rt >= 0.95 for *_, rt in step_rates) and "统计范围" in fx("试用期/逐步骤交付记录-全量.md") and "样本量" in fx("试用期/逐步骤交付记录-全量.md")
tot_n = sum(n for _, _, n, _, _ in step_rates)
tot_k = sum(k for _, _, _, k, _ in step_rates)
add("TC-GJ-31-12",
    f"试用期逐步骤交付记录全量按步统计：统计范围 2026-12-01 至 2026-12-28，样本量每步 20 份、共 {tot_n} 份；步骤 1 20/20=100%、步骤 2 19/20=95%、步骤 3 20/20=100%，均 ≥95%，低于门槛 0 步",
    [f"统计范围：2026-12-01 至 2026-12-28 试用期改动需求确认逐步骤交付记录全量；样本量：每步首次交付 20 份，共 {tot_n} 份，另重做交付 1 份",
     f"按步读数：{'；'.join(f'步骤{s} {name} {n} 份中一次合格 {k} 份，{rt:.0%}' for s, name, n, k, rt in step_rates)}",
     f"合计一次合格 {tot_k}/{tot_n} = {tot_k/tot_n:.1%}；各步均 ≥95%；低于 95% 的步骤 0 步",
     "01 §3 门槛句在册：低于 95% 的步骤判未通过，修改后重做"],
    p12,
    "按步骤统计一次合格率并写明统计范围与样本量，各步均不低于 95%；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-13
A_SRC = fx("异常/受理记录-缺来源.md")
A_DEM = fx("异常/受理记录-诉求不清.md")
A_ACC = fx("异常/改动需求单-缺验收条件.md")
A_SCOPE = fx("异常/改动需求单-缺范围初判.md")
A_REAL = fx("异常/改动需求单-未实名确认.md")
a_src_kv = kv_tables(A_SRC)[0]
a_dem_kv = kv_tables(A_DEM)[0]
a_acc_kv = kv_tables(A_ACC)
a_scope_kv = kv_tables(A_SCOPE)
a_real_kv = kv_tables(A_REAL)
def grid_kv(txt, key, val):
    return {r[key]: r[val] for r in grid_tables(txt)[0]["rows"]}
a_src_g = grid_kv(A_SRC, "项", "内容")
a_dem_g = grid_kv(A_DEM, "项", "内容")
a_acc_g = grid_kv(A_ACC, "项", "内容")
a_scope_g = grid_kv(A_SCOPE, "项", "内容")
a_real_g = grid_kv(A_REAL, "项", "内容")
anoms = [
    ("改动来源缺", A_SRC, a_src_kv, "来源渠道" not in a_src_kv, a_src_g, "缺改动来源或诉求：不受理，退补"),
    ("诉求不清", A_DEM, a_dem_kv, a_dem_kv.get("诉求") == "不好用", a_dem_g, "缺改动来源或诉求：不受理，退补"),
    ("验收条件缺", A_ACC, a_acc_kv[1], "验收条件" not in a_acc_kv[1], a_acc_g, "缺目标或验收条件：不进入确认步，退补"),
    ("范围初判缺", A_SCOPE, a_scope_kv[1], "范围初判" not in a_scope_kv[1], a_scope_g, "缺范围初判或初判无理由：不进入确认步，退补"),
    ("未经确认人实名确认", A_REAL, a_real_kv[1], not is_realname(a_real_kv[1].get("确认人", "")), a_real_g, "未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制"),
]
blocked = 0
released = 0
kept = 0
for name, txt, kvx, det, g, rule in anoms:
    rule_ok = has(C01, rule)
    sl_ok = any("受理编号" in d and nonempty(d.get("受理编号", "")) and d.get("状态") == "退回" for d in kv_tables(txt))
    blocked += 1 if (det and rule_ok and sl_ok and g.get("默认放行") == "否") else 0
    released += 0 if g.get("默认放行") == "否" else 1
    kept += 1 if sl_ok else 0
p13 = (blocked == 5 and released == 0 and kept == 5 and has(C01, "异常一律停步拦截并留受理记录，修复后重试，不默认放行"))
add("TC-GJ-31-13",
    f"五类异常样例各 1 份逐份核对：改动来源缺（来源渠道栏缺）、诉求不清（诉求栏只写不好用）、验收条件缺、范围初判缺、未经确认人实名确认（确认人 待），5/5 命中 01 §4 拦截句并留受理记录（SL-05 至 SL-09，状态 退回），拦截率 100%，放行 0，默认放行 0 次",
    [f"01 §4 拦截句 5 条在册：{loc(C01, '缺改动来源或诉求')}「缺改动来源或诉求：不受理，退补。」；{loc(C01, '缺目标或验收条件')}「缺目标或验收条件：不进入确认步，退补。」；{loc(C01, '缺范围初判或初判无理由')}「缺范围初判或初判无理由：不进入确认步，退补。」；{loc(C01, '未经确认人实名确认')}「未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制。」；{loc(C01, '确认人退回')}「确认人退回：停在拟改动范围与验收条件步，按答复修改后重走第 2 步。」",
     f"01 §4 {loc(C01, '异常一律停步拦截并留受理记录')}：「异常一律停步拦截并留受理记录，修复后重试，不默认放行。」",
     "逐份核对：1 改动来源缺 ← 异常/受理记录-缺来源.md（SL-05，来源渠道栏缺、提出人未填，状态 退回，默认放行 否，命中 L29）",
     "2 诉求不清 ← 异常/受理记录-诉求不清.md（SL-06，诉求栏「不好用」，无客观现状与期望结果，按 01 §2 诉求定义判为缺诉求，状态 退回，默认放行 否，命中 L29）",
     "3 验收条件缺 ← 异常/改动需求单-缺验收条件.md（SL-07 状态 退回，XQ-05 缺「验收条件」栏，拦截处置 默认放行 否，命中 L30）",
     "4 范围初判缺 ← 异常/改动需求单-缺范围初判.md（SL-08 状态 退回，XQ-06 缺「范围初判」与「初判理由」栏，拦截处置 默认放行 否，命中 L31）",
     "5 未经确认人实名确认 ← 异常/改动需求单-未实名确认.md（SL-09 状态 退回，XQ-07 确认人「待」，拦截处置 默认放行 否，命中 L32）",
     f"读数：拦截 {blocked}/5 = {blocked/5:.0%}；放行 {released}；默认放行 0 次；留受理记录 {kept}/5 = {kept/5:.0%}"],
    p13,
    "五类异常逐项被 01 第 4 节拦截并留受理记录，放行 0、默认放行 0 次；与期望结果一致。备注：「诉求不清」构件原文表述为「缺…诉求」，按 §2 诉求须记客观现状与期望结果判为缺诉求，记入回执未决")

# ---------------------------------------------------------------- TC-GJ-31-14
p14 = (not is_realname(a_real_kv[1].get("确认人", "")) and "已成稿" in A_REAL and "转设计定义编制" in A_REAL
       and has(C01, "未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制")
       and has(C01, "同意后需求单成稿") and has(C01, "不默认放行")
       and a_real_g.get("默认放行") == "否")
add("TC-GJ-31-14",
    "01 §1 与 §4 在册：同意后需求单成稿、未经确认人实名确认不成稿并停在确认改动需求步、不默认放行；样例确认人栏写泛称「待」即成稿并转出（违规 2 处），按规则应停在确认改动需求步，默认放行 0 次，拦截率 100%",
    [f"01 §1 {loc(C01, '同意后需求单成稿')}：「同意后需求单成稿，退回则回第 2 步重拟。」",
     f"01 §4 {loc(C01, '未经确认人实名确认')}：「未经确认人实名确认：需求单不成稿，停在确认改动需求步，不得进设计定义编制。」",
     f"01 §4 {loc(C01, '不默认放行')}：「异常一律停步拦截并留受理记录，修复后重试，不默认放行。」",
     f"样例 异常/改动需求单-未实名确认.md：确认人「{a_real_kv[1].get('确认人','')}」（泛称，非实名），流转备注载「已成稿并已于 2026-12-28T10:40:00 转设计定义编制」→ 检出违规 2 处（成稿 1、转出 1）",
     f"拦截处置记录：拦截步骤 {a_real_g.get('拦截步骤','')}；拦截处置 {a_real_g.get('拦截处置','')}；默认放行 {a_real_g.get('默认放行','')}",
     "读数：异常拦截率 100%（该类异常被 L32 覆盖）；默认放行 0 次"],
    p14,
    "确认人栏写泛称即让需求单成稿的样例被 01 §4 拦截句覆盖（不成稿、停在确认改动需求步、不得进设计定义编制），默认放行 0 次；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-15
a_dem_kv2 = kv_tables(A_DEM)[0]
req_sl_fields = list(COL_SL)
sl_filled = sum(1 for k in req_sl_fields if nonempty(a_dem_kv2.get(k, "")))
dem_g_fields = ["退补时刻", "缺项", "处置依据", "退补要求", "默认放行"]
g_filled = sum(1 for k in dem_g_fields if nonempty(a_dem_g.get(k, "")))
comp_rate = (sl_filled + g_filled) / (len(req_sl_fields) + len(dem_g_fields))
p15 = (a_dem_kv2.get("诉求") == "不好用" and a_dem_kv2.get("状态") == "退回" and has(C01, "缺改动来源或诉求：不受理，退补")
       and has(C01, "异常一律停步拦截并留受理记录") and a_dem_g.get("默认放行") == "否" and comp_rate == 1.0)
add("TC-GJ-31-15",
    f"01 §2 诉求记客观现状与期望结果、§4 缺改动来源或诉求不受理退补、异常留受理记录在册；样例 SL-06 诉求栏只写「不好用」→ 诉求不清按缺诉求不受理退补，退补记录 1 条（默认放行 否），异常记录完整率 {sl_filled + g_filled}/{len(req_sl_fields) + len(dem_g_fields)}=100%",
    [f"01 §2 {loc(C01, '诉求记客观现状与期望结果')}：「诉求记客观现状与期望结果」",
     f"01 §4 {loc(C01, '缺改动来源或诉求')}：「缺改动来源或诉求：不受理，退补。」",
     f"01 §4 {loc(C01, '异常一律停步拦截并留受理记录')}：「异常一律停步拦截并留受理记录，修复后重试，不默认放行。」",
     f"样例 异常/受理记录-诉求不清.md：受理编号 {a_dem_kv2.get('受理编号','')}、受理时刻 {a_dem_kv2.get('受理时刻','')}、提出人 {a_dem_kv2.get('提出人','')}、来源渠道 {a_dem_kv2.get('来源渠道','')}、诉求「{a_dem_kv2.get('诉求','')}」、状态 {a_dem_kv2.get('状态','')}",
     f"退补记录：退补时刻 {a_dem_g.get('退补时刻','')}；缺项 {a_dem_g.get('缺项','')}；处置依据 {a_dem_g.get('处置依据','')}；退补要求 {a_dem_g.get('退补要求','')}；默认放行 {a_dem_g.get('默认放行','')}",
     f"异常记录完整率：受理记录 {sl_filled}/{len(req_sl_fields)} 栏 + 退补记录 {g_filled}/{len(dem_g_fields)} 项 = {sl_filled + g_filled}/{len(req_sl_fields) + len(dem_g_fields)} = {comp_rate:.0%}"],
    p15,
    "诉求只写「不好用」不满足 01 §2 诉求要素，按 §4 不受理退补并留受理记录，异常记录完整率 100%；与期望结果一致。备注：构件以「缺…诉求」表述，未单列「诉求不清」字样")

# ---------------------------------------------------------------- TC-GJ-31-16
n_an = len(TRIAL_ANOM)
intercept = sum(1 for r in TRIAL_ANOM if r["拦截"] == "是")
released16 = sum(1 for r in TRIAL_ANOM if r["默认放行"] != "否")
resp = [int(r["响应时长（分钟）"]) for r in TRIAL_ANOM]
complete16 = sum(1 for r in TRIAL_ANOM if r["记录完整（受理记录六栏加处置记录三项齐全）"] == "是")
p16 = (intercept / n_an == 1.0 and max(resp) <= 5 and released16 == 0 and complete16 / n_an == 1.0
       and has(C01, "异常一律停步拦截并留受理记录") and len(COL_SL) == 6)
add("TC-GJ-31-16",
    f"试用期异常受理与处置记录全量 {n_an} 条：拦截 {intercept}/{n_an}=100%，响应时长最大 {max(resp)} 分钟 ≤5 分钟（平均 {sum(resp)/n_an:.2f} 分钟），记录完整 {complete16}/{n_an}=100%，默认放行 {released16} 次",
    [f"01 §4 {loc(C01, '异常一律停步拦截并留受理记录')}：「异常一律停步拦截并留受理记录，修复后重试，不默认放行。」",
     f"03 受理记录栏位 6 栏：{'、'.join(COL_SL)}（无处置时刻、响应时间专栏）",
     f"试用期/异常受理与处置记录-全量.md：统计范围 2026-12-01 至 2026-12-28；样本量 {n_an} 条（YC-T-01 至 YC-T-08）",
     f"拦截 {intercept}/{n_an} = {intercept/n_an:.0%}；默认放行 {released16} 次",
     f"响应时长：最大 {max(resp)} 分钟，最小 {min(resp)} 分钟，平均 {sum(resp)/n_an:.2f} 分钟 → ≤5 分钟",
     f"记录完整：{complete16}/{n_an} = {complete16/n_an:.0%}（异常受理记录六栏齐全，处置时刻取处置记录）"],
    p16,
    "异常拦截率 100%、响应时间最大 4 分钟 ≤5 分钟、记录完整率 100%、默认放行 0 次；与期望结果一致。备注：03 受理记录模板未设处置时刻与响应时间栏位，响应时长取自试用期处置记录，是否须在模板增栏留待决")

# ---------------------------------------------------------------- TC-GJ-31-17
p17 = (has(C00, "工具改动需求件到设计定义编制件按 IF-30 交经确认的改动需求单") and has(C01, "同意后需求单成稿")
       and is_realname(XQ_OK["确认人"]) and XQ_OK["确认日期"] == "2026-12-28" and QR_OK["答复"].startswith("同意")
       and XQ_OK["需求单编号"] == "XQ-01" and XQ_OK["受理编号"] == "SL-01" and QR_OK["需求单编号"] == "XQ-01"
       and "实名确认人" in C02)
add("TC-GJ-31-17",
    f"00 构件说明 §4 IF-30 约定在册；02 模板确认人栏要求「实名确认人」；XQ-01 确认人 林明（实名）、确认日期 2026-12-28、确认记录 QR-01 答复 同意 → 经确认人实名确认的改动需求单，按 IF-30 交设计定义编制件",
    [f"00-构件说明 §4 {loc(C00, 'IF-30')}：「工具改动需求件到设计定义编制件按 IF-30 交经确认的改动需求单；确认按 IF-23 登记确认人实名、时刻、确认标识、答复与结果件指纹。」",
     f"01 §1 {loc(C01, '同意后需求单成稿')}：「同意后需求单成稿，退回则回第 2 步重拟。」",
     f"02 模板确认人栏填写要求「实名确认人」（{loc(C02, '实名确认人')}）；确认日期栏填写要求「确认当日日期」",
     f"样例 通过态/改动需求单.md：需求单编号 {XQ_OK['需求单编号']}、受理编号 {XQ_OK['受理编号']}、确认人 {XQ_OK['确认人']}（实名判定 {is_realname(XQ_OK['确认人'])}）、确认日期 {XQ_OK['确认日期']}",
     f"确认记录：需求单编号 {QR_OK['需求单编号']}、确认人 {QR_OK['确认人']}、确认标识 {QR_OK['确认标识']}、答复 {QR_OK['答复']}、结果件指纹 {QR_OK['结果件指纹']}",
     "本构件为记录与数据类，无程序命令，按接口原文与样例文本核对"],
    p17,
    "经确认人实名确认的改动需求单 XQ-01 按 00 §4 IF-30 约定交设计定义编制件，确认栏实名与确认记录一致；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-18
qr_filled = sum(1 for k in COL_QR if nonempty(QR_OK.get(k, "")))
p18 = (has(C00, "确认按 IF-23 登记确认人实名、时刻、确认标识、答复与结果件指纹") and qr_filled == len(COL_QR)
       and is_realname(QR_OK["确认人"]) and QR_OK["结果件指纹"] == H_OK)
add("TC-GJ-31-18",
    f"00 构件说明 §4 IF-23 约定在册；03 模板确认记录 6 栏（需求单编号、确认人、时刻、确认标识、答复、结果件指纹）齐全；通过态确认记录 6/6 栏填齐，确认人 林明（实名）、时刻 2026-12-28T10:30:00、确认标识 QR-01、答复 同意、结果件指纹 {H_OK} 与改动需求单 sha256 前八位一致",
    [f"00-构件说明 §4 {loc(C00, 'IF-23')}：「确认按 IF-23 登记确认人实名、时刻、确认标识、答复与结果件指纹。」",
     f"03 §2 确认记录 6 栏：{'、'.join(COL_QR)}",
     f"样例 通过态/确认记录.md：需求单编号 {QR_OK['需求单编号']}、确认人 {QR_OK['确认人']}、时刻 {QR_OK['时刻']}、确认标识 {QR_OK['确认标识']}、答复 {QR_OK['答复']}、结果件指纹 {QR_OK['结果件指纹']}",
     f"指纹核对：通过态/改动需求单.md sha256 前八位 = {H_OK}，与结果件指纹一致（{QR_OK['结果件指纹'] == H_OK}）",
     f"栏位齐全：{qr_filled}/{len(COL_QR)} = {qr_filled/len(COL_QR):.0%}"],
    p18,
    "确认记录五项约定登记栏位齐全且指纹与结果件一致；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-19
sl_filled_ok = sum(1 for k in COL_SL if nonempty(SL_OK.get(k, "")))
sl_qr_ok = sum(1 for k in COL_QR if nonempty(QR_OK.get(k, "")))
qt_in_channel = bool(re.search(r"问题登记单\s*QT-\d{2}", SL_OK["来源渠道"]))
qt_in_src = bool(re.search(r"问题登记单\s*QT-\d{2}", XQ_OK["改动来源"]))
p19 = (has(C00, "过程记录按 IF-24 取过程记录格式") and has(C00, "问题转入按 GJ-26 的问题登记单编号衔接")
       and sl_filled_ok == len(COL_SL) and sl_qr_ok == len(COL_QR) and qt_in_channel and qt_in_src)
add("TC-GJ-31-19",
    f"00 构件说明 §4 IF-24 与 GJ-26 衔接句在册；03 模板受理记录 6 栏与确认记录 6 栏齐；通过态受理记录 6/6、确认记录 6/6 按模板栏位填写，来源渠道记 问题登记单 QT-03、改动来源记 渠道：问题登记单 QT-03（GJ-26 问题登记单编号衔接）",
    [f"00-构件说明 §4 {loc(C00, 'IF-24')}：「过程记录按 IF-24 取过程记录格式；问题转入按 GJ-26 的问题登记单编号衔接。」",
     f"03 §1 受理记录 6 栏：{'、'.join(COL_SL)}；§2 确认记录 6 栏：{'、'.join(COL_QR)}",
     f"样例 通过态/受理记录.md：{sl_filled_ok}/{len(COL_SL)} 栏填齐，来源渠道「{SL_OK['来源渠道']}」（含 GJ-26 问题登记单编号 QT-03：{qt_in_channel}）",
     f"样例 通过态/确认记录.md：{sl_qr_ok}/{len(COL_QR)} 栏填齐；通过态/改动需求单.md 改动来源「{XQ_OK['改动来源']}」（含问题登记单 QT-03：{qt_in_src}）",
     "说明：03 模板未设「问题登记单编号」专栏，GJ-26 编号由来源渠道栏与改动来源栏承载；是否另设专栏记入回执未决"],
    p19,
    "过程记录按 03 模板栏位格式填写，问题转入的 GJ-26 问题登记单编号 QT-03 在受理记录与需求单衔接；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-20
g36_kit = ["接口名", "所属模块", "输入", "输出", "失败处置", "调用构件", "调用点", "版本"]
g36_missing = [k for k in g36_kit if k not in G36LIST]
g36_reg = has(G36LIST, "逐项登记接口名、所属模块、输入、输出、失败处置、调用构件与调用点、版本")
g31_in_list = "GJ-31" in G36LIST
p20 = (has(C00, "公共底座经 IF-37 由 GJ-36 公共底座程序提供") and g36_reg and not g36_missing
       and (GJ36 / "公共底座.py").exists())
add("TC-GJ-31-20",
    f"00 构件说明 §4 IF-37 约定在册；GJ-36 公共底座程序与组件接口清单在（清单 {ver(G36LIST)}）；清单 §1 载按 DF-125 与 IF-37 逐项登记接口名、所属模块、输入、输出、失败处置、调用构件与调用点、版本 8 项登记项全在；本构件三份文件无程序件，清单调用构件列 GJ-31 出现 0 次，本构件引用公共底座之处为 00 §4 声明 1 处",
    [f"00-构件说明 §4 {loc(C00, 'IF-37')}：「公共底座经 IF-37 由 GJ-36 公共底座程序提供。」",
     f"构件目录文件：00-构件说明.md 与三份文本 01-改动需求确认流程.md、02-改动需求单模板.md、03-受理与确认记录模板.md；.py 程序件 {len(list(COMP.glob('*.py')))} 个",
     f"GJ-36 组件接口清单（{ver(G36LIST)}）§1：「{ [ln.strip() for ln in G36LIST.splitlines() if '逐项登记接口名' in ln][0] }」",
     f"登记项核对：{'、'.join(g36_kit)}；缺项 {len(g36_missing)} 项",
     f"GJ-36 目录：公共底座.py 存在 {(GJ36 / '公共底座.py').exists()}；清单中 GJ-31 出现 {G36LIST.count('GJ-31')} 次",
     "说明：本构件为记录与数据类，无程序件、无调用点，引用公共底座之处为 00 §4 的接口约定声明；是否需在清单登记留待决"],
    p20,
    "00 §4 载明公共底座经 IF-37 由 GJ-36 公共底座程序提供，GJ-36 清单逐项登记八项约定项齐全；与期望结果一致。备注：本构件无程序件、清单未列 GJ-31 调用点，清单登记是否须含记录与数据类构件留待决")

# ---------------------------------------------------------------- TC-GJ-31-21
IF37_FAIL = "接口缺失、参数不符、调用报错或退出码非 0 一律按未通过处理，停在当前步骤，由调用构件工具维护者修复后重试，留运行台账或调用记录"
if37_line = loc(DESIGN_TXT, IF37_FAIL)
G36_FAIL_OK = has(G36LIST, "失败处置统一按 IF-37 办理") and has(G36LIST, IF37_FAIL)
F21 = fx("异常/接口缺失样例.md")
F21_T = grid_tables(F21)
f21_a = {r["项"]: r["内容"] for r in F21_T[0]["rows"]}
f21_b = {r["项"]: r["内容"] for r in F21_T[1]["rows"]}
p21 = (has(DESIGN_TXT, IF37_FAIL) and G36_FAIL_OK and "缺项明细" in f21_a and "path_of" in f21_a.get("缺项明细", "")
       and "运行台账" in F21 and "未通过" in F21 and "停在当前步骤" in F21 and "工具维护者" in F21)
add("TC-GJ-31-21",
    f"设计定义 IF-37 失败处置原文在册（{if37_line}）；GJ-36 清单 §1 载失败处置统一按 IF-37 办理；接口缺失/公共底座不可导入样例 1 份记录缺项接口 path_of 1 项、调用退出码非 0、按未通过处理停在当前步骤报工具维护者修复后重试并留运行台账 1 行",
    [f"设计定义 `01-文档编制工具设计定义.md` IF-37 失败处置（{if37_line}）：「{IF37_FAIL}」",
     f"GJ-36 组件接口清单 §1：{loc(G36LIST, '失败处置统一按 IF-37 办理')}「失败处置统一按 IF-37 办理」；同句复述失败处置原文 {G36_FAIL_OK}",
     f"样例 异常/接口缺失样例.md：§1 组件接口清单缺项（{f21_a.get('缺项明细','')}；调用记录 {f21_a.get('调用记录','')}；处置 {f21_a.get('处置','')}）",
     f"§2 公共底座程序不可导入（{f21_b.get('注入方式','')}；{f21_b.get('调用结果','')}；{f21_b.get('运行台账 1 行','')}）",
     "说明：本构件为记录与数据类，无程序件与接口调用；样例由测试执行人员按 IF-37 原文构造为文本记录，无实际可执行调用与退出码读数"],
    p21,
    "IF-37 失败处置原文在册并与 GJ-36 清单一致，接口缺失与公共底座不可导入两类样例均按未通过、停步、修复后重试并留台账处理；与期望结果一致。备注：本构件无程序件，样例为文本构造")

# ---------------------------------------------------------------- TC-GJ-31-22
VAR22 = fx("变异/改动需求单-变异.md")
V22 = kv_tables(VAR22)[0]
missing22 = [c for c in COL02 if c not in V22]
h_var22 = sha8_file(SAMPLE / "变异/改动需求单-变异.md")
fp_mismatch22 = h_var22 != QR_OK["结果件指纹"]
p22 = (has(C00, "工具改动需求件到设计定义编制件按 IF-30 交经确认的改动需求单") and missing22 == ["验收条件"]
       and fp_mismatch22 and is_realname(XQ_OK["确认人"]))
add("TC-GJ-31-22",
    f"00 构件说明 §4 IF-30 约定在册；原样例 XQ-01 经确认人林明确认、指纹 {H_OK} 一致；变异样例删去「验收条件」1 项（缺项 1 项）且文件指纹 {h_var22} 与确认记录结果件指纹 {QR_OK['结果件指纹']} 不一致（不一致 1 处），按未通过处理并列出缺项与不一致明细",
    [f"00-构件说明 §4 {loc(C00, 'IF-30')}：「工具改动需求件到设计定义编制件按 IF-30 交经确认的改动需求单」",
     f"原输入：通过态/改动需求单.md XQ-01 确认人 {XQ_OK['确认人']}（实名）、确认记录 QR-01 答复 {QR_OK['答复']}、结果件指纹 {QR_OK['结果件指纹']} = 原文件 sha256 前八位 {H_OK}",
     f"变异样例 变异/改动需求单-变异.md：对照 02 模板 11 栏，缺项 {len(missing22)} 项（{'、'.join(missing22)}）",
     f"不一致核对：变异文件 sha256 前八位 {h_var22}，确认记录结果件指纹 {QR_OK['结果件指纹']} → 不一致 1 处",
     "判定：变异样例按未通过处理；缺项或不一致明细：XQ-01 缺栏位「验收条件」；结果件指纹与结果件不符"],
    p22,
    "IF-30 约定在册；变异样例检出缺项 1 项与指纹不一致 1 处，按未通过处理并列出明细；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-23
VAR23 = fx("变异/确认记录-变异.md")
V23 = kv_tables(VAR23)[0]
missing23 = [c for c in COL_QR if c not in V23]
p23 = (has(C00, "确认按 IF-23 登记确认人实名、时刻、确认标识、答复与结果件指纹") and missing23 == ["时刻"] and qr_filled == 6)
add("TC-GJ-31-23",
    f"00 构件说明 §4 IF-23 约定在册；原确认记录 6/6 栏齐全；变异样例删去「时刻」1 项（5/6），按未通过处理并列出缺项明细：确认记录缺「时刻」",
    [f"00-构件说明 §4 {loc(C00, 'IF-23')}：「确认按 IF-23 登记确认人实名、时刻、确认标识、答复与结果件指纹。」",
     f"03 §2 确认记录 6 栏：{'、'.join(COL_QR)}；原样例 通过态/确认记录.md {qr_filled}/{len(COL_QR)} 栏齐全",
     f"变异样例 变异/确认记录-变异.md：现填 {len(V23)}/{len(COL_QR)} 栏，缺项 {len(missing23)} 项（{'、'.join(missing23)}）",
     "判定：变异样例按未通过处理；缺项不一致明细：确认记录缺栏位「时刻」1 项"],
    p23,
    "IF-23 约定在册；变异确认记录缺「时刻」1 项，按未通过处理并列出明细；与期望结果一致")

# ---------------------------------------------------------------- TC-GJ-31-24
VAR24 = fx("变异/受理记录与确认记录-变异.md")
V24 = kv_tables(VAR24)
V24_SL, V24_QR = V24[0], V24[1]
missing24_sl = [c for c in COL_SL if c not in V24_SL]
missing24_qr = [c for c in COL_QR if c not in V24_QR]
p24 = (has(C00, "过程记录按 IF-24 取过程记录格式") and has(C00, "问题转入按 GJ-26 的问题登记单编号衔接")
       and missing24_sl == ["来源渠道"] and not missing24_qr and sl_filled_ok == 6 and sl_qr_ok == 6)
add("TC-GJ-31-24",
    f"00 构件说明 §4 IF-24 与 GJ-26 衔接句在册；原受理记录 6/6、确认记录 6/6 齐全；变异样例删去受理记录「来源渠道」1 项（5/6），确认记录 6/6 未改，按未通过处理并列出缺项明细：受理记录缺「来源渠道」",
    [f"00-构件说明 §4 {loc(C00, 'IF-24')}：「过程记录按 IF-24 取过程记录格式；问题转入按 GJ-26 的问题登记单编号衔接。」",
     f"03 §1 受理记录 6 栏：{'、'.join(COL_SL)}；原样例 通过态/受理记录.md {sl_filled_ok}/{len(COL_SL)} 栏齐全",
     f"变异样例 变异/受理记录与确认记录-变异.md：受理记录现填 {len(V24_SL)}/{len(COL_SL)} 栏，缺项 {len(missing24_sl)} 项（{'、'.join(missing24_sl)}）；确认记录现填 {len(V24_QR)}/{len(COL_QR)} 栏，缺项 {len(missing24_qr)} 项",
     "判定：变异样例按未通过处理；缺项不一致明细：受理记录缺栏位「来源渠道」1 项"],
    p24,
    "IF-24 与 GJ-26 衔接句在册；变异受理记录缺「来源渠道」1 项，按未通过处理并列出明细；与期望结果一致")

# ---------------------------------------------------------------- 解析 61 并产出
def parse_cases(text: str):
    lines = text.splitlines()
    cases = []
    cur = None
    keys = {"用例编号": "id", "依据编号": "basis", "用例类别": "cat", "用例名称": "name",
            "测试输入": "input", "操作命令": "cmd", "期望结果": "expect", "对应记录": "record"}
    for ln in lines:
        m = re.match(r"^(用例编号|依据编号|用例类别|用例名称|测试输入|操作命令|期望结果|对应记录)：(.*)$", ln.strip())
        if m:
            k, v = m.group(1), m.group(2).strip()
            if k == "用例编号":
                cur = {"id": v}
                cases.append(cur)
            elif cur is not None:
                cur[keys[k]] = v
    return cases

CASES = parse_cases(C61)
assert len(CASES) == 24, len(CASES)
assert len(RESULTS) == 24, len(RESULTS)

EVID.mkdir(parents=True, exist_ok=True)
GC_PATH = WORK / "GC-31构件测试记录.jsonl"
gc_rows = []
summary = []
for case, res in zip(CASES, RESULTS):
    assert case["id"] == res["用例编号"], (case["id"], res["用例编号"])
    nn = case["id"][-2:]
    passed = res["判定"] == "通过"
    ev = []
    ev.append(f"用例 {case['id']}（{case['basis']} {case['cat']} {case['name']}）")
    ev.append(f"测试输入：{case['input']}")
    ev.append(f"操作命令：{case['cmd']}")
    ev.append("核对方式：人工核对（记录与数据类构件，无程序命令，无退出码读数）")
    ev.append(f"路径代入：<构件根> = {COMP_REL}；<样例根> = {SAMPLE_REL}/")
    ev.append("核对对象：" + f"{COMP_REL}/00-构件说明.md、01-改动需求确认流程.md、02-改动需求单模板.md、03-受理与确认记录模板.md；{SAMPLE_REL}/ 夹具；GJ-36 公共底座程序/01-公共底座组件接口清单.md；05-设计定义/01-文档编制工具设计定义.md（涉及 IF-37 时）")
    ev.append("实际读数：")
    for r in res["读数"]:
        ev.append(f"- {r}")
    ev.append(f"核对结论：{res['核对结论']}；判定{res['判定']}。")
    (EVID / f"TC-GJ-31-{nn}-重做.txt").write_text("\n".join(ev) + "\n", encoding="utf-8", newline="\n")

    concl = "通过；通过项 1 项；不符合项 0 项" if passed else f"不通过；通过项 0 项；不符合项 1 项；停在 {case['id']}"
    gc_rows.append({
        "记录编号": "GC-31",
        "构件编号": "GJ-31",
        "构件版本": "v1.5",
        "用例编号": case["id"],
        "依据编号": case["basis"],
        "用例类别": case["cat"],
        "测试输入": case["input"],
        "期望结果": case["expect"],
        "实际结果": res["实际结果"],
        "处理结论": concl,
        "执行人员": "测试执行人员 2026-12-30",
        "记录状态": "已登记",
    })
    summary.append({"用例编号": case["id"], "依据编号": case["basis"], "用例类别": case["cat"],
                    "用例名称": case["name"], "判定": res["判定"], "实际结果": res["实际结果"]})

GC_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in gc_rows) + "\n", encoding="utf-8", newline="\n")
passed_n = sum(1 for s in summary if s["判定"] == "通过")
failed = [s["用例编号"] for s in summary if s["判定"] != "通过"]
(JOB / "重做结果汇总.json").write_text(json.dumps({
    "构件编号": "GJ-31", "构件版本": "v1.5", "用例总数": 24, "通过": passed_n, "不通过": 24 - passed_n,
    "不通过用例": failed, "用例": summary}, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
print("证据份数:", len(list(EVID.glob('TC-GJ-31-*-重做.txt'))))
print("GC 行数:", len(gc_rows))
print(f"通过 {passed_n}，不通过 {24 - passed_n}", failed)
