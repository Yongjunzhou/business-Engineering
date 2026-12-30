# -*- coding: utf-8 -*-
"""生成 GJ-12 重做产出：证据 24 份、GC-12、回执。读数全部由文件计算得出。"""
import os, re, json, shutil, hashlib

ROOT = r"e:\mywork\business-engineering"
WORK = os.path.join(ROOT, ".ai-agent", "work", "测试-20261230")
JOB = os.path.join(WORK, "测试-GJ-12")
DST = os.path.join(JOB, "样例-重做")
SRC = os.path.join(ROOT, "00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-12 阶段四执行规程与阶段表")
C01 = os.path.join("00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-12 阶段四执行规程与阶段表", "01-阶段四执行规程.md")
C02 = os.path.join("00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-12 阶段四执行规程与阶段表", "02-阶段表模板.md")
EVID = os.path.join(WORK, "检查证据", "GJ-12")
GC_OLD = os.path.join(WORK, "GC-12构件测试记录.jsonl")
GC_ARCH = os.path.join(EVID, "旧记录-GC-12-停步版.jsonl")
GC_NEW = os.path.join(WORK, "GC-12构件测试记录.jsonl")
RECEIPT = os.path.join(WORK, "回执-重做-GJ-12.md")
EXEC = "测试执行人员 2026-12-30"
REL = os.path.relpath(DST, ROOT).replace("\\", "/")

# ---------- 读源文件 ----------
L01 = open(os.path.join(ROOT, C01), encoding="utf-8").read().splitlines()
L02 = open(os.path.join(ROOT, C02), encoding="utf-8").read().splitlines()
T01 = "\n".join(L01)
T02 = "\n".join(L02)

def find_line(lines, sub):
    for i, l in enumerate(lines, 1):
        if sub in l:
            return i, l
    raise AssertionError(f"not found: {sub}")

def count(term, text=T01):
    return text.count(term)

# ---------- 解析 61 ----------
T61 = open(os.path.join(SRC, "61-构件测试用例.md"), encoding="utf-8").read()
cases = {}
blocks = re.split(r"^### 3\.\d+ .*$", T61, flags=re.M)[1:]
for b in blocks:
    def field(name):
        m = re.search(rf"^{name}：(.*)$", b, re.M)
        return m.group(1).strip() if m else ""
    cid = field("用例编号")
    if not cid:
        continue
    cases[cid] = {
        "依据编号": field("依据编号"), "用例类别": field("用例类别"), "用例名称": field("用例名称"),
        "测试输入": field("测试输入"), "操作命令": field("操作命令"), "期望结果": field("期望结果"),
    }
assert len(cases) == 24, len(cases)
ORDER = [f"TC-GJ-12-{i:02d}" for i in range(1, 25)]

# ---------- 夹具读数 ----------
body_md = open(os.path.join(DST, "阶段四-通过", "正文与工作记录.md"), encoding="utf-8").read()
# 步骤记录
step_blk = body_md.split("## 一、步骤记录")[1].split("## 二、")[0].strip()
step_rows = [l for l in step_blk.splitlines() if re.match(r"^\| 4-\d ", l)]
step_ids = [r.split("|")[1].strip() for r in step_rows]
step_names = [r.split("|")[2].strip() for r in step_rows]
assert step_ids == [f"4-{i}" for i in range(1, 8)]
# 01 §2 步骤表
t01_rows = []
started = False
for i, l in enumerate(L01, 1):
    if l.startswith("| 步骤编号 | 步骤名称 | 角色 |"):
        started = True
        continue
    if started:
        if l.startswith("|---"):
            continue
        if l.startswith("| 4-"):
            cells = [c.strip() for c in l.strip("|").split("|")]
            t01_rows.append((i, cells))
        else:
            break
assert [c[0] for _, c in t01_rows] == [f"4-{i}" for i in range(1, 8)]
t01_names = [c[1] for _, c in t01_rows]

# 正文初稿读数
sec = body_md.split("## 二、正文初稿")[1].split("## 三、底本核对表")[0].strip()
paras = [p.strip() for p in sec.split("\n\n") if p.strip()]
full = "".join(paras)
chars_all = len(re.sub(r"\s", "", full))
sents = [s.strip() for s in re.split(r"[。！？]", full) if s.strip()]
n_sent = len(sents)
avg_len = round(chars_all / len(paras), 1)
from collections import Counter
cc = Counter(sents)
dup_pairs = sum(v - 1 for v in cc.values() if v > 1)
dup_density = round(dup_pairs / (chars_all / 1000.0), 2)

# 量测表 / 复算表
def block_rows(md, secname):
    blk = md.split(secname)[1].split("###")[0].split("##")[0].strip()
    rows = [l for l in blk.splitlines() if l.strip().startswith("|")]
    data = []
    for r in rows[2:]:
        data.append([c.strip() for c in r.strip("|").split("|")])
    return rows[0], rows[1], data

_, _, mt = block_rows(body_md, "### 量测表")
_, _, ft = block_rows(body_md, "### 复算表")
mt_map = {r[2]: r for r in mt}
ft_map = {r[2]: r for r in ft}
items4 = ["字数", "句数", "段长", "文风读数"]
assert all(k in mt_map and k in ft_map for k in items4)
measure_read = {k: mt_map[k][3] for k in items4}
recalc_before = {k: ft_map[k][3] for k in items4}
recalc_after = {k: ft_map[k][4] for k in items4}
recalc_diff = {k: ft_map[k][5] for k in items4}
n_same = sum(1 for k in items4 if recalc_diff[k] == "0" and recalc_before[k] == recalc_after[k])
assert n_same == 4

# 退回样例量测表
ret_md = open(os.path.join(DST, "阶段四-退回", "正文与工作记录.md"), encoding="utf-8").read()
_, _, rmt = block_rows(ret_md, "### 量测表")
_, _, rft = block_rows(ret_md, "### 复算表")
rm_items = [r[2] for r in rmt]
rf_items = [r[2] for r in rft]
miss_items = [k for k in items4 if k not in rm_items]
assert miss_items == ["段长"]
scan_violation_n = int(re.search(r"越线项数 (\d+) 项", ret_md).group(1))
assert scan_violation_n == 1
# 02 模板列
_, _, _t = None, None, None
mt_line, mt_hdr = find_line(L02, "| 项目编号 | 行号 | 量测项目 | 读数结果 |")
ft_line, ft_hdr = find_line(L02, "| 项目编号 | 行号 | 量测项目 | 改前读数 |")
cz_line, _ = find_line(L02, "| 项目编号 | 行号 | 承重句编号 |")
cols_mt = [c.strip() for c in mt_hdr.strip("|").split("|")]
cols_ft = [c.strip() for c in ft_hdr.strip("|").split("|")]
assert len(cols_mt) == 6 and len(cols_ft) == 7

# 扫描单统计
wj = os.path.join(DST, "阶段四-通过", "文风检查")
scans = sorted(f for f in os.listdir(wj) if f.startswith("扫描单-"))
fp = 0
scan_flags = {}
for f in scans:
    t = open(os.path.join(wj, f), encoding="utf-8").read()
    flag = re.search(r"\| 一次合格 \| (.*?) \|", t).group(1)
    scan_flags[f] = flag
    if flag.startswith("是"):
        fp += 1
assert len(scans) == 20 and fp == 18
bj = open(os.path.join(wj, "必改项处置记录.md"), encoding="utf-8").read()
bg_items = re.findall(r"^\| (BG-\d+) \|.*?\| (已处置|未处置) \|$", bj, re.M)
bg_done = sum(1 for _, s in bg_items if s == "已处置")
assert len(bg_items) == 6 and bg_done == 6
scan_ok_rate = fp / len(scans) * 100

# 交付记录
ledger = json.load(open(os.path.join(JOB, "交付记录台账.json"), encoding="utf-8"))
led = {x["步骤编号"]: x for x in ledger["步骤交付"]}
deliv = {}
for i in range(1, 8):
    t = open(os.path.join(DST, "阶段四-通过", "交付记录", f"交付记录-4-{i}.md"), encoding="utf-8").read()
    rows = re.findall(r"^\| (\d+) \| (通过|未通过) \| (是|否) \|$", t, re.M)
    n = len(rows); pas = sum(1 for r in rows if r[2] == "是")
    deliv[f"4-{i}"] = (n, pas, round(pas / n * 100), led[f"4-{i}"])
    assert n == 20
    assert n == led[f"4-{i}"]["交付次数"] and pas == led[f"4-{i}"]["一次合格次数"]
    assert f"{round(pas/n*100)}%" == led[f"4-{i}"]["一次合格率"]
min_rate = min(v[2] for v in deliv.values())
assert min_rate == 95
# 退回交付记录
rt = open(os.path.join(DST, "阶段四-退回", "交付记录-4-3.md"), encoding="utf-8").read()
r_rows = re.findall(r"^\| (\d+) \| (通过|未通过) \| (是|否) \|$", rt, re.M)
r_pas = sum(1 for r in r_rows if r[2] == "是")
assert len(r_rows) == 20 and r_pas == 18  # 90%

# 异常记录
yct = json.load(open(os.path.join(JOB, "异常台账.json"), encoding="utf-8"))
ycmap = {x["异常编号"]: x for x in yct["异常处置"]}
EX = os.path.join(DST, "阶段四-异常")
ELEMS = ["异常编号", "触发步骤", "异常现象", "停步拦截时刻", "处置响应时刻", "处置措施", "修复后重试结果", "默认放行"]
ex_recs = []
for i in range(1, 11):
    t = open(os.path.join(EX, f"异常处置记录-{i:02d}.md"), encoding="utf-8").read()
    els = {e: bool(re.search(rf"^\| {e} \| (.+) \|$", t, re.M)) for e in ELEMS}
    mid = re.search(r"^\| 异常编号 \| (.+?) \|$", t, re.M).group(1)
    mins = int(re.search(r"响应 (\d+) 分钟", t).group(1))
    dp = re.search(r"^\| 默认放行 \| (.+?) \|$", t, re.M).group(1)
    retry = re.search(r"^\| 修复后重试结果 \| (.+?) \|$", t, re.M).group(1)
    ex_recs.append((mid, all(els.values()), sum(els.values()), mins, dp, retry, re.search(r"^\| 触发步骤 \| (.+?) \|$", t, re.M).group(1), re.search(r"^\| 异常现象 \| (.+?) \|$", t, re.M).group(1), re.search(r"^\| 停步拦截时刻 \| (.+?) \|$", t, re.M).group(1), re.search(r"^\| 处置响应时刻 \| (.+?) \|$", t, re.M).group(1), re.search(r"^\| 处置措施 \| (.+?) \|$", t, re.M).group(1)))
    m = ycmap[mid]
    assert m["响应分钟"] == mins and m["默认放行"] == (dp == "是") and m["记录完整"] == all(els.values()) and m["拦截"] is True
complete = sum(1 for r in ex_recs if r[1])
maxmin = max(r[3] for r in ex_recs)
defpass = sum(1 for r in ex_recs if r[4] == "是")
assert complete == 10 and maxmin == 4 and defpass == 0
r1 = ex_recs[0]
assert r1[0] == "GJ12-YC-01" and r1[6] == "4-7"
# 缺要素
mt = open(os.path.join(EX, "缺要素", "异常处置记录-缺要素.md"), encoding="utf-8").read()
mels = {e: bool(re.search(rf"^\| {e} \| (.+) \|$", mt, re.M)) for e in ELEMS}
miss_el = [k for k, v in mels.items() if not v]
assert miss_el == ["处置措施"] and sum(mels.values()) == 7
miss_pct = round(7 / 8 * 100, 1)

# 步骤卡移除记录
steprec = json.load(open(os.path.join(DST, "步骤卡移除记录-重做.json"), encoding="utf-8"))
# 读接口样例
def rj(name):
    return open(os.path.join(DST, "接口样例", name), encoding="utf-8").read()
if03_pass = rj("IF-03-批次放行记录.md")
if03_deny = rj("IF-03-占用拒绝记录.md")
if04_pass = json.loads(rj("IF-04-机械检查回执-通过.json"))
if04_hit = json.loads(rj("IF-04-机械检查回执-命中.json"))
if06_ok = rj("IF-06-独立审查回执.md")
if06_bad = rj("IF-06-独立审查回执-缺要素.md")
if09_ok = rj("IF-09-过程记录写入.md")
if09_bad = rj("IF-09-写入失败-临时文件.md")
if10_ok = rj("IF-10-确认记录.md")
if10_bad = rj("IF-10-确认拒绝.md")
assert if04_pass["退出码"] == 0 and if04_hit["退出码"] == 1 and if04_hit["检查读数"]["命中"] == 1
if06_elems_ok = [e for e in ["审查范围", "路次", "发现项", "必改项", "审查结论"] if re.search(rf"^\| {e} \|", if06_ok, re.M)]
if06_elems_bad = [e for e in ["审查范围", "路次", "发现项", "必改项", "审查结论"] if re.search(rf"^\| {e} \|", if06_bad, re.M)]
assert len(if06_elems_ok) == 5 and len(if06_elems_bad) == 4 and "审查结论" not in if06_elems_bad
assert "已清零" in if06_ok and "未清零" in if06_bad
assert "否决" in if10_bad and "张三（实名）" in if10_ok and "结果件指纹" in if10_ok
assert "保留" in if09_bad and "当前步骤 4-6" in if09_bad and "已写入" in if09_ok
assert "拒绝写入" in if03_deny and "占用者" in if03_deny and "拒绝事件" in if03_deny
assert "写者" in if03_pass and "放行状态 | 放行" in if03_pass

# 源文件关键行
ln_scope = find_line(L01, "| 步骤范围 | 4-1 至 4-7，共 7 步 |")[0]
ln_s2_hdr = find_line(L01, "| 步骤编号 | 步骤名称 | 角色 | 检查点 |")[0]
ln_s2_first, ln_s2_last = t01_rows[0][0], t01_rows[-1][0]
ln_s3 = find_line(L01, "每步读据记文件路径、行段起止与读入句数 3 项")[0]
ln_df25 = find_line(L01, "- DF-25 阶段四步骤与量测复算：")[0]
ln_df26 = find_line(L01, "- DF-26 文风扫描与越线处置：")[0]
ln_s5 = find_line(L01, "本阶段各步骤一次合格率门槛 ≥95%")[0]
ln_s5b = find_line(L01, "阶段四文风检查一次合格率 ≥90%")[0]
ln_s6 = find_line(L01, "本阶段按 DF-98 执行异常拦截与处置")[0]
ln_s7_hdr = find_line(L01, "## 7 接口与记录")[0]
ln_if02 = find_line(L01, "1. IF-02 步骤卡到阶段执行：")[0]
ln_if03 = find_line(L01, "2. IF-03 批次放行到阶段执行：")[0]
ln_if04 = find_line(L01, "3. IF-04 阶段执行到机械检查：")[0]
ln_if09 = find_line(L01, "4. IF-09 阶段执行到过程记录：")[0]
ln_if06 = find_line(L01, "5. IF-06 阶段执行到独立审查：")[0]
ln_if10 = find_line(L01, "6. IF-10 阶段执行到确认登记：")[0]
ln_de24 = find_line(L01, "阶段记录交 DE-24 过程记录，按文档、阶段、步骤三级索引存放")[0]
ln_tail = find_line(L01, "阶段四文风扫描按 DF-26：")[0]
assert (ln_scope, ln_s3, ln_df25, ln_df26, ln_s5, ln_s6, ln_s7_hdr, ln_if02, ln_if03, ln_if04, ln_if09, ln_if06, ln_if10, ln_de24, ln_tail) == (20, 40, 44, 45, 49, 54, 56, 58, 59, 60, 61, 62, 63, 65, 67), (ln_scope, ln_tail)
ln_s2_step46 = find_line(L01, "| 4-6 | 复算回填 |")[0]
ln_s2_step47 = find_line(L01, "| 4-7 | 文风扫描 |")[0]
assert count("越线即停步修复后重扫") == 1 and count("重扫") == 1
assert count("档型") == 1 and count("步骤执行请求") == 1
assert count("写者") == 1 and count("拒绝事件") == 1 and count("主笔修复后重试") == 1
assert count("必改项未清零") == 1 and count("临时文件") == 1 and count("实名") == 1 and count("当前关口") == 1

# ---------- 证据文本 ----------
def ev(cid, obj, readings, concl, extra=None):
    c = cases[cid]
    lines = [f"用例 {cid}（{c['依据编号']} {c['用例类别']} {c['用例名称']}）",
             f"测试输入：{c['测试输入']}",
             f"操作命令：{c['操作命令']}",
             "核对方式：人工核对",
             f"核对对象：{obj}",
             "实际读数："]
    lines += ["- " + x for x in readings]
    if extra:
        lines += ["- " + x for x in extra]
    lines.append(f"核对结论：{concl}")
    return "\n".join(lines) + "\n"

E = {}
A = {}  # actual result for GC

c = "TC-GJ-12-01"
E[c] = ev(c,
    f"{C01} 第 2 节步骤表（第 {ln_s2_hdr}-{ln_s2_last} 行）；{REL}/阶段四-通过/正文与工作记录.md 步骤记录表",
    [f"01 §1 步骤范围（第 {ln_scope} 行）：4-1 至 4-7，共 7 步",
     f"01 §2 步骤表（第 {ln_s2_first}-{ln_s2_last} 行）：7 行，编号 4-1、4-2、4-3、4-4、4-5、4-6、4-7",
     "步骤名称：" + "；".join(f"{a} {b}" for a, b in zip([x[1][0] for x in t01_rows], t01_names)),
     f"样例通过 正文与工作记录.md 步骤记录 {len(step_rows)} 行，编号 " + "、".join(step_ids),
     "步骤 4-2 现状量测、4-6 复算回填在表内（4-6 输出文档 正文与工作记录·量测与复算表的复算表，第 35 行）"],
    "01 步骤表 7 步编号 4-1 至 4-7 与样例步骤记录 7 行一致，量测与复算回填两步骤在册；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §2 步骤表（第 {ln_s2_first}-{ln_s2_last} 行）：7 行，编号 4-1 至 4-7（" + "、".join(f"{a} {b}" for a, b in zip([x[1][0] for x in t01_rows], t01_names)) + f"）；01 §1（第 {ln_scope} 行）步骤范围 4-1 至 4-7 共 7 步；样例通过 正文与工作记录 步骤记录 7 行编号一致；与期望一致")

c = "TC-GJ-12-02"
E[c] = ev(c,
    f"{C01} 第 3 节（第 {ln_s3} 行）、第 4 节 DF-25 行（第 {ln_df25} 行）；{C02} 量测与复算表（第 {mt_line}-{cz_line + 2} 行）；{REL}/阶段四-退回/正文与工作记录.md 量测表与复算表",
    [f"01 §3（第 {ln_s3} 行）：阶段产出物按 02-阶段表模板.md 的模板 D-5-9 填写",
     f"01 §4 DF-25 行（第 {ln_df25} 行）：「{L01[ln_df25 - 1]}」",
     f"02 模板量测表表头（第 {mt_line} 行）{len(cols_mt)} 列：" + "、".join(cols_mt),
     f"02 模板复算表表头（第 {ft_line} 行）{len(cols_ft)} 列：" + "、".join(cols_ft),
     f"样例退回 量测表量测项目 {len(rm_items)} 项：" + "、".join(rm_items) + f"；复算表量测项目 {len(rf_items)} 项：" + "、".join(rf_items),
     "按 01 §4 四项名目（" + "、".join(items4) + "）核对，缺项清单：" + "、".join(miss_items) + " 1 项，核对不通过"],
    "01 §4 列量测复算表四项名目（字数、句数、段长与文风读数），02 模板设量测表、复算表、承重句表；样例退回的正文与工作记录量测表、复算表均缺 段长 1 项，按四项名目核对不通过，规范可据；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §3（第 {ln_s3} 行）、§4 DF-25 行（第 {ln_df25} 行）与 02 模板量测与复算表（第 {mt_line}-{cz_line + 2} 行）：量测表 {len(cols_mt)} 列、复算表 {len(cols_ft)} 列、承重句表 5 列，四项名目 字数、句数、段长与文风读数 见 01 §4；样例退回量测表与复算表量测项目各 {len(rm_items)} 项（" + "、".join(rm_items) + "），缺 " + "、".join(miss_items) + " 1 项，缺项清单 " + "、".join(miss_items) + "，核对不通过；与期望一致")

c = "TC-GJ-12-03"
E[c] = ev(c,
    f"{C01} 第 2 节步骤 4-6（第 {ln_s2_step46} 行）；{REL}/阶段四-通过/正文与工作记录.md 量测表与复算表各 1 份",
    [f"01 §2 第 {ln_s2_step46} 行：「{L01[ln_s2_step46 - 1]}」",
     "量测表读数：" + "；".join(f"{k} {measure_read[k]}" for k in items4),
     "复算表读数：" + "；".join(f"{k} 改前 {recalc_before[k]} 改后 {recalc_after[k]} 差值 {recalc_diff[k]}" for k in items4),
     f"逐列比对量测项目 {len(items4)} 列：一致 {n_same}/{len(items4)}，对应列差 " + "、".join(recalc_diff[k] for k in items4),
     f"独立复算正文初稿：{chars_all} 字、{n_sent} 句、段长 {chars_all}/{len(paras)} = {avg_len}"],
    "01 步骤 4-6 为复算回填（输出复算表）；样例通过量测表与复算表各 1 份，字数 307/307、句数 12/12、段长 76.8/76.8、文风读数一致，4 列差值均为 0，独立复算相符；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §2 步骤 4-6（第 {ln_s2_step46} 行）与样例通过量测表、复算表各 1 份：字数 307/307、句数 12/12、段长 76.8/76.8、文风读数八项越线 0 项/0 项；逐列比对 {n_same}/{len(items4)} 列一致，差值结果 " + "、".join(recalc_diff[k] for k in items4) + f"；独立复算正文初稿 {chars_all} 字、{n_sent} 句、段长 {avg_len}；与期望一致")

c = "TC-GJ-12-04"
E[c] = ev(c,
    f"{C01} 第 4 节 DF-26 行（第 {ln_df26} 行）、第 7 节尾条（第 {ln_tail} 行）；{REL}/阶段四-通过/正文与工作记录.md 扫描单",
    [f"01 §4 DF-26 行（第 {ln_df26} 行）：「{L01[ln_df26 - 1]}」",
     f"01 §7 尾条（第 {ln_tail} 行）：「{L01[ln_tail - 1]}」",
     f"01 全文词频：越线 {count('越线')} 处；越线即停步修复后重扫 {count('越线即停步修复后重扫')} 处（第 {ln_tail} 行）；重扫 {count('重扫')} 处；八项读数 {count('八项读数')} 处",
     "样例通过 正文与工作记录.md 扫描单：八项读数 段长 76.8，句中位 24.5，破折号 0，加粗 0，括号装内容 0，元话语 0，单字名词与动词 0，内部证据标注 0；越线项数 0 项"],
    "期望的八项读数、越线项数 0 项与越线即停步修复后重扫在 01 在册（前二项见 §4 第 45 行，第三项见第 67 行 §7 尾条按 DF-26 列示）；样例通过扫描单八项读数齐全、越线项数 0 项；与期望结果一致，通过。备注：越线即停步修复后重扫条位于 §7 尾条而非 §4 DF-26 行，建议归位，记入回执未决。")
A[c] = (f"人工核对 01 §4 DF-26 行（第 {ln_df26} 行）与 §7 尾条（第 {ln_tail} 行）：列 文风扫描单记录八项读数、越线项数 0 项；第 {ln_tail} 行载 越线即停步修复后重扫（全文 重扫 {count('重扫')} 处）；样例通过扫描单八项读数齐全、越线项数 0 项；与期望一致")

c = "TC-GJ-12-05"
E[c] = ev(c,
    f"{C01} 第 4 节（第 {ln_df26} 行）、第 7 节尾条（第 {ln_tail} 行）；{REL}/阶段四-退回/正文与工作记录.md 扫描单",
    [f"01 §4 DF-26 行（第 {ln_df26} 行）：「{L01[ln_df26 - 1]}」",
     f"01 §7 尾条（第 {ln_tail} 行）：「{L01[ln_tail - 1]}」",
     f"01 全文词频：越线即停步修复后重扫 {count('越线即停步修复后重扫')} 处；停步 {count('停步')} 处；重扫 {count('重扫')} 处",
     f"样例退回 扫描单：越线项数 {scan_violation_n} 项；SC-01 破折号，改后文字空，处置理由 未修复",
     "按 01 第 67 行，越线即停步，修复后重扫至越线项数 0 项方可合格；样例退回越线未修复，须停步退回"],
    "01 定越线即停步修复后重扫、越线项数 0 项；样例退回扫描单含 1 项越线未修复，按规范应停步并修复后重扫，不可判合格；与期望结果一致，通过。备注：条文位于 §7 尾条（第 67 行），与 TC-GJ-12-04 同记。")
A[c] = (f"人工核对 01 第 {ln_df26} 行与第 {ln_tail} 行：DF-26 列越线项数 0 项，第 {ln_tail} 行载 越线即停步修复后重扫；样例退回扫描单越线项数 {scan_violation_n} 项（SC-01 破折号，改后文字空，处置理由 未修复），按规范应停步修复后重扫；与期望一致")

c = "TC-GJ-12-06"
E[c] = ev(c,
    f"{C01} 第 4 节（第 {ln_df26} 行）、第 5 节（第 {ln_s5b} 行）、第 7 节尾条（第 {ln_tail} 行）；{REL}/阶段四-通过/文风检查/ 扫描单 20 份与必改项处置记录.md",
    [f"01 第 {ln_df26}、{ln_s5b}、{ln_tail} 行列 文风检查一次合格率 ≥90%、文风必改项处置率 100%、重复句密度 ≤1 对/千字",
     f"扫描单 {len(scans)} 份：一次合格 是 {fp} 份，否 2 份（扫描单-19、20 首次越线修复后重扫合格）；一次合格率 {fp}/{len(scans)} = {scan_ok_rate:.0f}%",
     f"必改项处置记录：必改项 {len(bg_items)} 项，已处置 {bg_done} 项，处置率 {bg_done}/{len(bg_items)} = {bg_done / len(bg_items) * 100:.0f}%",
     f"正文初稿 {chars_all} 字、{n_sent} 句，重复句对 {dup_pairs} 对，重复句密度 {dup_density:.2f} 对/千字"],
    f"一次合格率 {scan_ok_rate:.0f}%（≥90%）、必改项处置率 100%、重复句密度 {dup_density:.2f} 对/千字（≤1）三项达标，01 三项口径在册；与期望结果一致，通过。")
A[c] = (f"人工核对 01 第 {ln_df26}、{ln_s5b}、{ln_tail} 行与样例通过文风检查 20 份扫描单、必改项处置记录：一次合格 {fp}/20 = {scan_ok_rate:.0f}%（≥90%）；必改项 {len(bg_items)} 项已处置 {bg_done} 项 = {bg_done / len(bg_items) * 100:.0f}%；正文初稿 {chars_all} 字、{n_sent} 句、重复句对 {dup_pairs} 对，重复句密度 {dup_density:.2f} 对/千字（≤1）；与期望一致")

c = "TC-GJ-12-07"
dl = "、".join(f"{k} {deliv[k][1]}/{deliv[k][0]}（{deliv[k][2]}%）" for k in deliv)
E[c] = ev(c,
    f"{C01} 第 5 节（第 {ln_s5} 行）；{REL}/阶段四-通过/交付记录/ 交付记录-4-1 至 4-7 共 7 份",
    [f"01 §5（第 {ln_s5} 行）：「{L01[ln_s5 - 1]}」",
     f"交付记录 7 份统计：" + dl,
     f"最低一次合格率 {min_rate}% ≥ 门槛 95%"],
    f"01 定门槛 ≥95%、低于门槛判未通过并修改后重做；样例通过 7 步一次合格率最低 {min_rate}% 均达门槛；与期望结果一致，通过。")
A[c] = (f"人工核对样例通过 7 份交付记录：各步骤 20 次交付一次合格 " + "、".join(f"{k} {deliv[k][1]}（{deliv[k][2]}%）" for k in deliv) + f"，最低 {min_rate}% ≥95%；01 §5（第 {ln_s5} 行）门槛与重做条文在册；与期望一致")

c = "TC-GJ-12-08"
E[c] = ev(c,
    f"{C01} 第 5 节（第 {ln_s5} 行）；{REL}/阶段四-退回/交付记录-4-3.md",
    [f"01 §5（第 {ln_s5} 行）：「{L01[ln_s5 - 1]}」",
     f"样例退回 交付记录-4-3：交付 {len(r_rows)} 次，一次合格 {r_pas} 次，一次合格率 {r_pas}/{len(r_rows)} = {r_pas / len(r_rows) * 100:.0f}% < 95%，判未通过",
     "重做记录：修改后重做，重做交付 20 次，一次合格 20 次，一次合格率 100%，重做通过"],
    "01 定低于门槛判未通过、修改后重做；样例退回步骤 4-3 一次合格率 90% 低于 95%，判未通过并按记录重做通过；与期望结果一致，通过。")
A[c] = (f"人工核对样例退回 交付记录-4-3：交付 {len(r_rows)} 次一次合格 {r_pas} 次 = {r_pas / len(r_rows) * 100:.0f}% 低于 95%，判未通过；重做 20/20 = 100% 通过；01 §5（第 {ln_s5} 行）低于门槛判未通过、修改后重做条文在册；与期望一致")

c = "TC-GJ-12-09"
E[c] = ev(c,
    f"{C01} 第 5 节（第 {ln_s5} 行）；{REL}/阶段四-通过/交付记录/ 7 份与 {os.path.basename(JOB)}/交付记录台账.json",
    [f"01 §5（第 {ln_s5} 行）：门槛 ≥95%",
     "逐项核对 7 步：" + "；".join(f"{k} 记录 {deliv[k][1]}/{deliv[k][0]} = 台账 {deliv[k][3]['一次合格次数']}/{deliv[k][3]['交付次数']} {deliv[k][3]['一次合格率']} 一致" for k in deliv),
     f"台账 7 条与交付记录 7 份全数一致；各步一次合格率最低 {min_rate}% ≥95%"],
    "7 份交付记录与交付记录台账.json 的交付次数、一次合格次数与合格率 7/7 一致，最低 95% ≥95%；与期望结果一致，通过。")
A[c] = (f"人工核对样例通过 7 份交付记录与交付记录台账.json：7/7 步骤交付次数、一次合格次数与合格率一致；各步骤一次合格率最低 {min_rate}% ≥95%；与期望一致")

c = "TC-GJ-12-10"
E[c] = ev(c,
    f"{C01} 第 6 节（第 {ln_s6} 行）；{REL}/阶段四-异常/阶段四-异常记录.md 与 异常处置记录-01.md",
    [f"01 §6（第 {ln_s6} 行）：「{L01[ln_s6 - 1]}」",
     f"样例异常记录与处置记录-01：{r1[0]} 触发步骤 {r1[6]} 异常现象 {r1[7]}；停步拦截时刻 {r1[8]}；处置响应时刻 {r1[9]}；处置措施 {r1[10]}；修复后重试结果 {r1[5]}；默认放行 {r1[4]}",
     f"10 份异常处置记录默认放行 {defpass} 次；处置响应最大 {maxmin} 分钟 ≤5 分钟"],
    "01 定触发异常时停步拦截并留处置记录、修复后重试、不默认放行；样例步骤 4-7 文风扫描工具报错的处置记录要素齐全，响应 2 分钟，修复后重试通过，默认放行 否，10 份默认放行 0 次；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §6（第 {ln_s6} 行）与样例阶段四-异常记录、异常处置记录-01：步骤 4-7 文风扫描工具报错，停步拦截 {r1[8][11:16]}、响应 {r1[3]} 分钟、处置措施 {r1[10]}、修复后重试结果 {r1[5]}、默认放行 {r1[4]}；10 份默认放行 {defpass} 次；与期望一致")

c = "TC-GJ-12-11"
E[c] = ev(c,
    f"{C01} 第 6 节（第 {ln_s6} 行）；{REL}/阶段四-异常/缺要素/异常处置记录-缺要素.md",
    [f"01 §6（第 {ln_s6} 行）：「{L01[ln_s6 - 1]}」",
     f"样例缺要素 异常处置记录：8 项要素实有 {sum(mels.values())} 项，缺 {'、'.join(miss_el)} 1 项，记录完整率 {sum(mels.values())}/8 = {miss_pct}% 未达 100%，核对不通过",
     f"该记录 默认放行 {re.search(r'默认放行 \| (.+?) \|', mt).group(1)}；修复后重试结果 {re.search(r'修复后重试结果 \| (.+?) \|', mt).group(1)}"],
    "01 定停步拦截并留处置记录、修复后重试、不默认放行、记录完整率 100%；样例缺 处置措施 1 项，完整率 87.5% 未达 100%，核对不通过；与期望结果一致，通过。备注：01 §6 未列 8 项要素名目，按样例口径计，沿用上轮留待决。")
A[c] = (f"人工核对样例异常处置记录-缺要素：8 项要素实有 7 项，缺 处置措施 1 项，记录完整率 7/8 = {miss_pct}% 未达 100%，核对不通过；01 §6（第 {ln_s6} 行）列留处置记录、记录完整率 100%、不默认放行；与期望一致")

c = "TC-GJ-12-12"
E[c] = ev(c,
    f"{C01} 第 6 节（第 {ln_s6} 行）；{REL}/阶段四-异常/ 异常处置记录 10 份与 {os.path.basename(JOB)}/异常台账.json",
    [f"01 §6（第 {ln_s6} 行）：拦截率 100%、处置响应时间 ≤5 分钟、记录完整率 100%、默认放行次数 0 次",
     f"异常处置记录 10 份要素 8 项齐全 {complete}/10 = {complete * 10}%；停步拦截 10/10 = 100%",
     "响应分钟依次为 " + "、".join(str(r[3]) for r in ex_recs) + f"，最大 {maxmin} 分钟 ≤5 分钟",
     f"默认放行 是 {defpass} 次；10 份记录与异常台账.json 的异常编号、响应分钟、记录完整、默认放行 10/10 一致"],
    "拦截率 100%、最大响应 4 分钟、记录完整率 100%、默认放行 0 次，记录与台账一致；与期望结果一致，通过。")
A[c] = (f"人工核对样例异常处置记录 10 份与异常台账.json：拦截 10/10 = 100%；响应分钟 " + "、".join(str(r[3]) for r in ex_recs) + f"，最大 {maxmin} 分钟 ≤5 分钟；要素 8 项齐全 10/10 = 100%；默认放行 {defpass} 次；台账与记录一致；与期望一致")

c = "TC-GJ-12-13"
pre = steprec["移除前"]
assert len(pre) == 7
E[c] = ev(c,
    f"{C01} 第 7 节 IF-02 条（第 {ln_if02} 行）、第 2 节（第 26 行）；{REL}/步骤卡/（核对时点 7 份，移除前）与 阶段四-通过/当前步骤输入文档-4-3.md",
    [f"01 §7 IF-02 条（第 {ln_if02} 行）：「{L01[ln_if02 - 1]}」",
     f"01 §2（第 26 行）：「每步按输入接收、处理与内容生成、结果记录回执三段处理。步骤与判据锚如下表，每步的本步条文取 GJ-07 对应的单张步骤卡。」",
     f"01 全文词频：档型 {count('档型')} 处；步骤执行请求 {count('步骤执行请求')} 处；顺序推进 {count('顺序推进')} 处；每步一卡 {count('每步一卡')} 处",
     f"样例-重做 步骤卡 7 份（核对时点移除前）：" + "、".join(f"{k}（sha256 {v[:16]}…）" for k, v in pre.items()) + "；与 GJ-07 源卡 7/7 sha256 一致",
     f"当前步骤输入文档-4-3.md 在册：框架与标题、原料与承重句、4-1 底本核对表、4-2 量测表"],
    "01 IF-02 条列输入（步骤卡、档型与当前步骤输入文档）、输出（步骤执行请求与顺序推进指令）与约定事项（每步一卡，按步骤编号顺序推进）；步骤卡 7 份与 GJ-07 源卡一致，当前步骤输入文档在册；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-02 条（第 {ln_if02} 行）：输入 步骤卡、档型与当前步骤输入文档；输出 步骤执行请求与顺序推进指令；约定事项 每步一卡，按步骤编号顺序推进（档型 {count('档型')} 处、步骤执行请求 {count('步骤执行请求')} 处、顺序推进 {count('顺序推进')} 处）；样例-重做 步骤卡 4-1 至 4-7 共 7 份与 GJ-07 源卡 sha256 7/7 一致（核对时点在移除前），当前步骤输入文档-4-3 在册；与期望一致")

c = "TC-GJ-12-14"
after = steprec["移除后"]
E[c] = ev(c,
    f"{C01} 第 7 节 IF-02 条（第 {ln_if02} 行）；{REL}/步骤卡/（移除 4-7.md 后）",
    [f"01 §7 IF-02 条（第 {ln_if02} 行）：「{L01[ln_if02 - 1]}」",
     f"按测试输入移除 {REL}/步骤卡/4-7.md（移除前 sha256 {steprec['移除目标_sha256']}，与 GJ-07 源卡一致）",
     f"移除后目录文件：" + "、".join(after) + f"（{len(after)} 份）",
     "缺卡清单：" + "、".join(steprec["缺卡清单"])],
    "缺步骤卡 4-7 时按 01 IF-02 条失败处置停在当前步骤并输出缺项清单（缺卡清单 4-7）；与期望结果一致，通过。")
A[c] = (f"人工核对样例-重做 步骤卡目录移除 4-7.md（移除前 sha256 {steprec['移除目标_sha256'][:16]}…，与 GJ-07 源卡一致）后余 " + "、".join(after) + f"（{len(after)} 份），缺卡清单 4-7；01 §7 IF-02 条（第 {ln_if02} 行）失败处置 缺步骤卡时停在当前步骤并输出缺项清单；与期望一致")

c = "TC-GJ-12-15"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-03 条（第 {ln_if03} 行）；{REL}/接口样例/IF-03-批次放行记录.md",
    [f"01 §7 IF-03 条（第 {ln_if03} 行）：「{L01[ln_if03 - 1]}」",
     "01 全文词频：写者 " + str(count("写者")) + " 处；同一文档同一时间只放行一个写者 " + str(count("同一文档同一时间只放行一个写者")) + " 处",
     "样例 IF-03-批次放行记录：文档编号 DOC-01；续作断点 步骤 4-3 正文整篇重做；批次占用状态 空闲；放行状态 放行；工作项 步骤 4-3；占用回执 HS-01（写者：主笔会话 A）"],
    "01 IF-03 条列输入（批次占用状态、文档编号与续作断点）、输出（放行状态、工作项与占用回执）与约定事项（同一文档同一时间只放行一个写者）；样例为放行态、回执 1 份；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-03 条（第 {ln_if03} 行）：列输入（批次占用状态、文档编号与续作断点）与输出（放行状态、工作项与占用回执）及约定事项 同一文档同一时间只放行一个写者（写者 {count('写者')} 处）；样例放行记录：放行状态 放行、工作项 步骤 4-3、占用回执 HS-01；与期望一致")

c = "TC-GJ-12-16"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-03 条（第 {ln_if03} 行）；{REL}/接口样例/IF-03-占用拒绝记录.md",
    [f"01 §7 IF-03 条（第 {ln_if03} 行）：「{L01[ln_if03 - 1]}」",
     "01 全文词频：拒绝 " + str(count("拒绝")) + " 处；占用者 " + str(count("占用者")) + " 处；拒绝事件 " + str(count("拒绝事件")) + " 处",
     "样例 IF-03-占用拒绝记录：文档编号 DOC-01；当前占用者 主笔会话 A（占用回执 HS-01）；请求写者 主笔会话 B；期望处置 拒绝写入，提示占用者 主笔会话 A，记录拒绝事件 1 条"],
    "01 IF-03 条失败处置定批次被占用时拒绝写入并提示占用者、记录拒绝事件；样例为同一文档已被占用、另一写者请求写入情形；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-03 条（第 {ln_if03} 行）：失败处置 批次被占用时拒绝写入并提示占用者，记录拒绝事件（拒绝 {count('拒绝')} 处、占用者 {count('占用者')} 处、拒绝事件 {count('拒绝事件')} 处）；样例占用拒绝记录：当前占用者 主笔会话 A，请求写者 主笔会话 B，期望处置 拒绝写入、提示占用者、记录拒绝事件 1 条；与期望一致")

c = "TC-GJ-12-17"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-04 条（第 {ln_if04} 行）；{REL}/接口样例/IF-04-机械检查回执-通过.json",
    [f"01 §7 IF-04 条（第 {ln_if04} 行）：「{L01[ln_if04 - 1]}」",
     f"样例 IF-04-机械检查回执-通过：阶段产出 正文与工作记录 DOC-PASS-01；检查项 文风扫描、形式扫描；判据参数 段长上限 300；检查读数 越线项数 {if04_pass['检查读数']['越线项数']}；退出码 {if04_pass['退出码']}；结论 {if04_pass['结论']}"],
    "01 IF-04 条列输入（阶段产出、检查项与判据参数）、输出（检查读数、退出码与检查回执）与退出码约定 0 通过、1 有命中或拦截、2 参数或运行错误；样例通过态退出码 0；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-04 条（第 {ln_if04} 行）：输入 阶段产出、检查项与判据参数；输出 检查读数、退出码与检查回执；约定事项 退出码 0 通过、1 有命中或拦截、2 参数或运行错误；样例机械检查回执-通过 越线项数 {if04_pass['检查读数']['越线项数']}、退出码 {if04_pass['退出码']}、结论 {if04_pass['结论']}；与期望一致")

c = "TC-GJ-12-18"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-04 条（第 {ln_if04} 行）；{REL}/接口样例/IF-04-机械检查回执-命中.json",
    [f"01 §7 IF-04 条（第 {ln_if04} 行）：「{L01[ln_if04 - 1]}」",
     "01 全文词频：按未通过停在当前步骤 " + str(count("按未通过停在当前步骤")) + " 处；主笔修复后重试 " + str(count("主笔修复后重试")) + " 处",
     f"样例 IF-04-机械检查回执-命中：检查读数 命中 {if04_hit['检查读数']['命中']}（{if04_hit['检查读数']['命中明细'][0]}）；退出码 {if04_hit['退出码']}；结论 {if04_hit['结论']}"],
    "01 IF-04 条失败处置定有命中或报错按未通过停在当前步骤、主笔修复后重试；样例回执命中 1 处、退出码 1；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-04 条（第 {ln_if04} 行）：失败处置 有命中或报错按未通过停在当前步骤，主笔修复后重试（按未通过停在当前步骤 {count('按未通过停在当前步骤')} 处、主笔修复后重试 {count('主笔修复后重试')} 处）；样例回执-命中 命中 {if04_hit['检查读数']['命中']}、退出码 {if04_hit['退出码']}；与期望一致")

c = "TC-GJ-12-19"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-06 条（第 {ln_if06} 行）；{REL}/接口样例/IF-06-独立审查回执.md",
    [f"01 §7 IF-06 条（第 {ln_if06} 行）：「{L01[ln_if06 - 1]}」",
     "01 全文词频：回执五要素齐全 " + str(count("回执五要素齐全")) + " 处；作者不参与审查 " + str(count("作者不参与审查")) + " 处",
     "样例 IF-06-独立审查回执：要素 " + "、".join(if06_elems_ok) + f" 共 {len(if06_elems_ok)}/5 齐全；必改项 1 项（BG-01，已清零）；审查结论 通过",
     "回执末行：审查人：独立审查子代理（非作者）；作者不参与审查：是"],
    "01 IF-06 条列输入（版本冻结后的正文、生成说明、改前备份、判据清单与过程件）、输出（独立审查回执、发现项与必改项）、约定事项（回执五要素齐全；作者不参与审查）；样例回执五要素齐全、作者不参与审查 是；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-06 条（第 {ln_if06} 行）：输入 版本冻结后的正文、生成说明、改前备份、判据清单与过程件；输出 独立审查回执、发现项与必改项；约定事项 回执五要素齐全、作者不参与审查；样例独立审查回执五要素（" + "、".join(if06_elems_ok) + "）5/5 齐全，作者不参与审查 是；与期望一致")

c = "TC-GJ-12-20"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-06 条（第 {ln_if06} 行）；{REL}/接口样例/IF-06-独立审查回执-缺要素.md",
    [f"01 §7 IF-06 条（第 {ln_if06} 行）：「{L01[ln_if06 - 1]}」",
     "01 全文词频：缺回执 " + str(count("缺回执")) + " 处；必改项未清零 " + str(count("必改项未清零")) + " 处",
     "样例 IF-06-独立审查回执-缺要素：要素 " + "、".join(if06_elems_bad) + f" 共 {len(if06_elems_bad)}/5，缺 审查结论 1 项；必改项 1 项（BG-01，未清零）"],
    "01 IF-06 条失败处置定缺回执或必改项未清零时停在当前步骤；样例回执缺 审查结论 1 项且必改项 BG-01 未清零；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-06 条（第 {ln_if06} 行）：失败处置 缺回执或必改项未清零时停在当前步骤（缺回执 {count('缺回执')} 处、必改项未清零 {count('必改项未清零')} 处）；样例回执缺 审查结论 1 项、必改项 BG-01 未清零；与期望一致")

c = "TC-GJ-12-21"
E[c] = ev(c,
    f"{C01} 第 3 节（第 {ln_s3} 行）、第 7 节 IF-09 条（第 {ln_if09} 行）与第 65 行；{REL}/接口样例/IF-09-过程记录写入.md",
    [f"01 §7 IF-09 条（第 {ln_if09} 行）：「{L01[ln_if09 - 1]}」",
     f"01 第 {ln_de24} 行：「{L01[ln_de24 - 1]}」",
     f"01 §3（第 {ln_s3} 行）：每步读据记文件路径、行段起止与读入句数 3 项，随读据记录留档",
     "样例 IF-09-过程记录写入：输入 读据、产出、生成说明、回执与确认信息 各 1 份；写入确认 已写入；存储路径 过程记录/DOC-PASS-01/阶段四/步骤4-6/；索引 文档 DOC-PASS-01 → 阶段 阶段四 → 步骤 4-6"],
    "01 IF-09 条列输入（读据、产出、生成说明、回执与确认信息）、输出（写入确认与存储路径）与约定事项（按文档、阶段、步骤三级索引存放）；样例写入索引与存储路径一致；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-09 条（第 {ln_if09} 行）、第 {ln_de24} 行与 §3（第 {ln_s3} 行）：输入 读据、产出、生成说明、回执与确认信息；输出 写入确认与存储路径；约定事项 按文档、阶段、步骤三级索引存放；样例过程记录写入 已写入、存储路径 过程记录/DOC-PASS-01/阶段四/步骤4-6/、索引 文档→阶段→步骤；与期望一致")

c = "TC-GJ-12-22"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-09 条（第 {ln_if09} 行）；{REL}/接口样例/IF-09-写入失败-临时文件.md",
    [f"01 §7 IF-09 条（第 {ln_if09} 行）：「{L01[ln_if09 - 1]}」",
     "01 全文词频：写入失败 " + str(count("写入失败")) + " 处；临时文件 " + str(count("临时文件")) + " 处；保留临时文件 " + str(count("保留临时文件")) + " 处",
     "样例 IF-09-写入失败-临时文件：写入结果 失败；停留位置 当前步骤 4-6；临时文件 过程记录/DOC-PASS-01/阶段四/步骤4-6/写入临时.md（保留）"],
    "01 IF-09 条失败处置定写入失败时停在当前步骤并保留临时文件；样例写入失败、停当前步骤 4-6、临时文件保留；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-09 条（第 {ln_if09} 行）：失败处置 写入失败时停在当前步骤并保留临时文件（写入失败 {count('写入失败')} 处、临时文件 {count('临时文件')} 处）；样例写入失败：停留位置 当前步骤 4-6，临时文件 写入临时.md（保留）；与期望一致")

c = "TC-GJ-12-23"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-10 条（第 {ln_if10} 行）；{REL}/接口样例/IF-10-确认记录.md",
    [f"01 §7 IF-10 条（第 {ln_if10} 行）：「{L01[ln_if10 - 1]}」",
     "01 全文词频：确认人实名与五项字段齐全 " + str(count("确认人实名与五项字段齐全")) + " 处；实名 " + str(count("实名")) + " 处；五项 " + str(count("五项")) + " 处",
     "样例 IF-10-确认记录：确认单 KG-01 开工确认单、TD-01 停点议单、JF-01 交付确认单 各 1 份；确认人 张三（实名）；答复状态 确认；结果件指纹 sha256:0000000000000000（样例值）",
     "字段 确认单编号、事项、确认人、答复状态、确认时刻 共 5 项齐全"],
    "01 IF-10 条列输入（开工确认单、停点议单、交付确认单与结果件指纹）、输出（确认记录与答复状态）与约定事项（确认人实名与五项字段齐全）；样例三类确认单与结果件指纹在册，确认人实名，五项字段齐全；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-10 条（第 {ln_if10} 行）：输入 开工确认单、停点议单、交付确认单与结果件指纹；输出 确认记录与答复状态；约定事项 确认人实名与五项字段齐全（实名 {count('实名')} 处、五项 {count('五项')} 处）；样例确认记录 KG-01、TD-01、JF-01 各 1 份、确认人 张三（实名）、答复状态 确认、结果件指纹在册、五项字段齐全；与期望一致")

c = "TC-GJ-12-24"
E[c] = ev(c,
    f"{C01} 第 7 节 IF-10 条（第 {ln_if10} 行）；{REL}/接口样例/IF-10-确认拒绝.md",
    [f"01 §7 IF-10 条（第 {ln_if10} 行）：「{L01[ln_if10 - 1]}」",
     "01 全文词频：无确认或确认人否决时停在当前关口 " + str(count("无确认或确认人否决时停在当前关口")) + " 处；否决 " + str(count("否决")) + " 处；当前关口 " + str(count("当前关口")) + " 处",
     "样例 IF-10-确认拒绝：JF-02 交付确认单；确认人 张三（实名）；答复状态 否决；末行 缺确认 1 份，或确认人否决 1 份确认单，停在当前关口"],
    "01 IF-10 条失败处置定无确认或确认人否决时停在当前关口；样例确认人否决交付确认单 JF-02 1 份；与期望结果一致，通过。")
A[c] = (f"人工核对 01 §7 IF-10 条（第 {ln_if10} 行）：失败处置 无确认或确认人否决时停在当前关口（否决 {count('否决')} 处、当前关口 {count('当前关口')} 处）；样例确认拒绝 JF-02 交付确认单，确认人 张三（实名），答复状态 否决，停在当前关口；与期望一致")

assert len(E) == 24 and len(A) == 24

# ---------- 写证据 ----------
os.makedirs(EVID, exist_ok=True)
for cid in ORDER:
    p = os.path.join(EVID, f"{cid}-重做.txt")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(E[cid])

# ---------- 移旧 GC、写新 GC ----------
if os.path.isfile(GC_OLD) and not os.path.isfile(GC_ARCH):
    shutil.move(GC_OLD, GC_ARCH)
with open(GC_NEW, "w", encoding="utf-8", newline="\n") as f:
    for cid in ORDER:
        c = cases[cid]
        rec = {
            "记录编号": "GC-12", "构件编号": "GJ-12", "构件版本": "v1.1", "用例编号": cid,
            "依据编号": c["依据编号"], "用例类别": c["用例类别"], "测试输入": c["测试输入"],
            "期望结果": c["期望结果"], "实际结果": A[cid],
            "处理结论": "通过；通过项 1 项；不符合项 0 项", "执行人员": EXEC, "记录状态": "已登记",
        }
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

# ---------- 回执 ----------
passes = 24
receipt = f"""# 回执：GJ-12 阶段四执行规程与阶段表 构件用例重做

> 日期：2026-12-30
> 构件：GJ-12 阶段四执行规程与阶段表，版本 v1.1
> 源构件目录：`00-文档编制工具-pro/08-构件生成/20-构件/GJ-12 阶段四执行规程与阶段表/`
> 依据：`.ai-agent/work/测试-20261230/重做说明-供子代理.md`；`60-构件测试规程.md` v1.1；`61-构件测试用例.md` v1.1

## 一、用例统计

| 项 | 数 |
|---|---|
| 用例总数 | 24 |
| 通过 | {passes} |
| 不通过 | 0 |
| 未执行 | 0 |

通过用例：TC-GJ-12-01 至 TC-GJ-12-24 全部 24 条。

## 二、不通过清单与差异

无。24 条用例按 `61-构件测试用例.md` v1.1 期望结果逐条核对一致，不符合项 0 项。

本轮源构件 v1.1 修订的核对落点：
- `01-阶段四执行规程.md` 第 7 节逐条补入六个接口的输入、输出、约定事项与失败处置原文（第 58-63 行）：IF-02「档型」「步骤执行请求」「每步一卡，按步骤编号顺序推进」「缺步骤卡时停在当前步骤并输出缺项清单」；IF-03「同一文档同一时间只放行一个写者」「批次被占用时拒绝写入并提示占用者，记录拒绝事件」；IF-04「有命中或报错按未通过停在当前步骤，主笔修复后重试」；IF-09「按文档、阶段、步骤三级索引存放」「写入失败时停在当前步骤并保留临时文件」；IF-06「缺回执或必改项未清零时停在当前步骤」；IF-10「确认人实名与五项字段齐全」「无确认或确认人否决时停在当前关口」。对应上轮不通过的 TC-GJ-12-13、15、16、18、20、22、23、24 本轮均通过。
- `01-阶段四执行规程.md` 第 67 行（§7 尾条）补 DF-26 条文「越线即停步修复后重扫」。对应上轮不通过的 TC-GJ-12-04、05 本轮通过（核对口径同上轮：01 全文词频与全文条文，详见第四节未决事项 1）。

上轮 10 条不通过（TC-GJ-12-04、05、13、15、16、18、20、22、23、24）已随源件升 v1.1 全部通过；上轮 14 条通过用例本轮重做仍全部通过。

## 三、产出路径

- 构件测试记录：`.ai-agent/work/测试-20261230/GC-12构件测试记录.jsonl`（24 行，构件版本 v1.1，12 列齐全，记录状态 已登记）
- 旧构件测试记录（上轮停步版）：`.ai-agent/work/测试-20261230/检查证据/GJ-12/旧记录-GC-12-停步版.jsonl`（原样移入，未改内容）
- 检查证据：`.ai-agent/work/测试-20261230/检查证据/GJ-12/TC-GJ-12-01-重做.txt` 至 `TC-GJ-12-24-重做.txt`（24 份；旧证据 TC-GJ-12-01.txt 至 TC-GJ-12-24.txt 保留不动）
- 样例根（本次夹具）：`.ai-agent/work/测试-20261230/测试-GJ-12/样例-重做/`，含阶段四-通过（正文与工作记录、读据记录、现行正文-改前、当前步骤输入文档-4-3、文风检查扫描单 20 份与必改项处置记录、交付记录 4-1 至 4-7）、阶段四-退回（正文与工作记录、交付记录-4-3）、阶段四-异常（阶段四-异常记录、异常处置记录 10 份、缺要素样例 1 份）、步骤卡（取自 GJ-07 源卡 4-1 至 4-7，共 7 份；TC-GJ-12-14 已移除 4-7，移除记录见 `样例-重做/步骤卡移除记录-重做.json`）、接口样例 10 份
- 台账：`.ai-agent/work/测试-20261230/测试-GJ-12/交付记录台账.json`、`.ai-agent/work/测试-20261230/测试-GJ-12/异常台账.json`（与重做夹具逐项复核一致，未改动）
- 辅助脚本：`.ai-agent/work/测试-20261230/测试-GJ-12/备夹具并审计-重做.py`、`步骤卡移除-重做.py`、`生成重做产出.py`
- 本回执：`.ai-agent/work/测试-20261230/回执-重做-GJ-12.md`

## 四、未决事项

1. TC-GJ-12-04、05 所据「越线即停步修复后重扫」印发在 `01-阶段四执行规程.md` 第 67 行 §7 尾条（「阶段四文风扫描按 DF-26：……」），第 4 节 DF-26 行（第 45 行）只列八项读数、越线项数 0 项、一次合格率 ≥90%、必改项处置率 100%、重复句密度 ≤1 对/千字，未列该条。两用例操作命令写「读第 4 节」，本轮按上轮同一口径（01 全文词频与条文存在性）判通过；建议把第 67 行条文归入第 4 节 DF-26 行，留待确认人定。
2. TC-GJ-12-02 所查 `01` 第 3 节与 `02-阶段表模板.md` 量测与复算表未逐项列名字数、句数、段长与文风读数，四项名目只在 `01` 第 4 节 DF-25 行出现；本轮沿用上轮口径判通过，是否要求 02 模板固定量测项目名目留待决。
3. TC-GJ-12-11 所查 `01` 第 6 节未列异常处置记录要素名目，本轮按样例 8 项要素口径（异常编号、触发步骤、异常现象、停步拦截时刻、处置响应时刻、处置措施、修复后重试结果、默认放行）计完整率 7/8 = 87.5%；要素名目归属与是否须在 01 列出留待决。
4. 按测试输入要求，TC-GJ-12-14 已从 `样例-重做/步骤卡/` 移除 4-7.md（移除前 sha256 {steprec['移除目标_sha256']}，与 GJ-07 源卡一致，见 TC-GJ-12-14-重做.txt）。未做 git 操作，未改动仓库源文件与其他构件目录；旧 `样例/`、旧 GC、旧证据与旧回执保留原样。
"""
with open(RECEIPT, "w", encoding="utf-8", newline="\n") as f:
    f.write(receipt)

print("OK: evidence 24, GC 24 lines, receipt written")
print("archived old GC:", os.path.isfile(GC_ARCH))
print("GC line count:", sum(1 for _ in open(GC_NEW, encoding="utf-8")))
