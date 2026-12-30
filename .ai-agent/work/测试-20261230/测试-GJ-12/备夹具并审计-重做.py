# -*- coding: utf-8 -*-
"""备夹具（样例-重做）并审计读数。作业根内辅助脚本，不改仓库源文件。"""
import os, re, shutil, hashlib, json

ROOT = r"e:\mywork\business-engineering"
WORK = os.path.join(ROOT, ".ai-agent", "work", "测试-20261230")
JOB = os.path.join(WORK, "测试-GJ-12")
SRC_OLD = os.path.join(JOB, "样例")
DST = os.path.join(JOB, "样例-重做")
GJ07 = os.path.join(ROOT, "00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-07 步骤卡与提示渲染件", "步骤卡")

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()

if not os.path.isdir(DST):
    shutil.copytree(SRC_OLD, DST)
    for fn in os.listdir(os.path.join(DST, "步骤卡")):
        os.remove(os.path.join(DST, "步骤卡", fn))
    for i in range(1, 8):
        s = os.path.join(GJ07, f"4-{i}.md")
        shutil.copyfile(s, os.path.join(DST, "步骤卡", f"4-{i}.md"))
    print("[build] 样例-重做 已建（非步骤卡夹具自旧样例复制，步骤卡取自 GJ-07 源卡 4-1 至 4-7）")
else:
    print("[build] 样例-重做 已存在，不重建")

print("\n== 步骤卡 7 份 sha256 与 GJ-07 源卡比对 ==")
for i in range(1, 8):
    a = os.path.join(GJ07, f"4-{i}.md")
    b = os.path.join(DST, "步骤卡", f"4-{i}.md")
    ha, hb = sha(a), sha(b)
    print(f"4-{i}.md  源 {ha[:16]}  夹具 {hb[:16]}  一致={ha == hb}")
print("步骤卡目录文件数:", len(os.listdir(os.path.join(DST, "步骤卡"))))

body_md = open(os.path.join(DST, "阶段四-通过", "正文与工作记录.md"), encoding="utf-8").read()
sec = body_md.split("## 二、正文初稿")[1].split("## 三、底本核对表")[0].strip()
paras = [p.strip() for p in sec.split("\n\n") if p.strip()]
full = "".join(paras)
print("\n== 通过样例 正文初稿读数 ==")
print("段数:", len(paras))
for i, p in enumerate(paras, 1):
    print(f"  段{i}: 字符数(含标点) {len(p)}  句数 {len(re.findall(r'[。！？]', p))}")
chars_all = len(re.sub(r"\s", "", full))
chars_nopunct = len(re.sub(r"[\s，。；：、！？—（）“”‘’《》·]", "", full))
chars_nows = len(full)
sents = [s.strip() for s in re.split(r"[。！？]", full) if s.strip()]
print("全文字符数(含标点,不含空白):", chars_all, " 字符数(去标点):", chars_nopunct, " 含标点原长:", chars_nows)
print("句数:", len(sents), " 段长:", round(chars_all / len(paras), 1), round(chars_nows / len(paras), 1), round(chars_nopunct / len(paras), 1))
from collections import Counter
c = Counter(sents)
dups = [(k, v) for k, v in c.items() if v > 1]
print("重复句:", dups, " 重复句对:", sum(v - 1 for k, v in dups))
print("重复句密度(对/千字):", round(sum(v - 1 for k, v in dups) / (chars_nows / 1000.0), 2), "以", chars_nows, "字计; 以", chars_all, "字计:", round(sum(v - 1 for k, v in dups) / (chars_all / 1000.0), 2))

print("\n== 通过样例 量测表 / 复算表 / 承重句表 ==")
for secname in ["### 量测表", "### 复算表", "### 承重句表"]:
    blk = body_md.split(secname)[1].split("###")[0].split("##")[0].strip()
    rows = [l for l in blk.splitlines() if l.strip().startswith("|")]
    print(" " + secname)
    for r in rows:
        print("  ", r)

print("\n== 通过样例 文风检查 扫描单 20 份 ==")
wj = os.path.join(DST, "阶段四-通过", "文风检查")
scans = sorted(f for f in os.listdir(wj) if f.startswith("扫描单-"))
first_pass = 0
for f in scans:
    t = open(os.path.join(wj, f), encoding="utf-8").read()
    m = re.search(r"\| 一次合格 \| (.*?) \|", t)
    flag = m.group(1) if m else "?"
    if flag.startswith("是"):
        first_pass += 1
    ym = re.search(r"\| 越线项数 \| (.*?) \|", t)
    print(f"  {f}: 一次合格={flag}  越线项数={ym.group(1) if ym else '?'}")
print("一次合格份数:", first_pass, "/", len(scans), "=", round(first_pass / len(scans) * 100, 1), "%")
bj = open(os.path.join(wj, "必改项处置记录.md"), encoding="utf-8").read()
items = re.findall(r"^\| (BG-\d+) \|.*?\| (已处置|未处置) \|$", bj, re.M)
print("必改项:", len(items), "已处置:", sum(1 for _, s in items if s == "已处置"), "处置率:", round(sum(1 for _, s in items if s == "已处置") / max(len(items), 1) * 100, 1), "%")

print("\n== 通过样例 交付记录 7 份 与 交付记录台账.json ==")
ledger = json.load(open(os.path.join(JOB, "交付记录台账.json"), encoding="utf-8"))
led = {x["步骤编号"]: x for x in ledger["步骤交付"]}
ok = True
for i in range(1, 8):
    p = os.path.join(DST, "阶段四-通过", "交付记录", f"交付记录-4-{i}.md")
    t = open(p, encoding="utf-8").read()
    rows = re.findall(r"^\| (\d+) \| (通过|未通过) \| (是|否) \|$", t, re.M)
    n = len(rows); pas = sum(1 for r in rows if r[2] == "是")
    exp = led[f"4-{i}"]
    match = (n == exp["交付次数"] and pas == exp["一次合格次数"])
    ok = ok and match
    print(f"  4-{i}: 交付 {n} 一次合格 {pas} 率 {round(pas / n * 100)}% | 台账 {exp['交付次数']}/{exp['一次合格次数']}/{exp['一次合格率']} 一致={match}")
print("全部一致:", ok)

print("\n== 异常处置记录 10 份 与 异常台账.json ==")
yct = json.load(open(os.path.join(JOB, "异常台账.json"), encoding="utf-8"))
ycmap = {x["异常编号"]: x for x in yct["异常处置"]}
EX = os.path.join(DST, "阶段四-异常")
ELEMS = ["异常编号", "触发步骤", "异常现象", "停步拦截时刻", "处置响应时刻", "处置措施", "修复后重试结果", "默认放行"]
complete = 0; maxmin = 0; defpass = 0; ok2 = True
for i in range(1, 11):
    t = open(os.path.join(EX, f"异常处置记录-{i:02d}.md"), encoding="utf-8").read()
    els = {e: bool(re.search(rf"^\| {e} \| (.+) \|$", t, re.M)) for e in ELEMS}
    allok = all(els.values())
    complete += 1 if allok else 0
    mid = re.search(r"^\| 异常编号 \| (.+?) \|$", t, re.M).group(1)
    mins = int(re.search(r"响应 (\d+) 分钟", t).group(1))
    dp = re.search(r"^\| 默认放行 \| (.+?) \|$", t, re.M).group(1)
    if dp == "是":
        defpass += 1
    maxmin = max(maxmin, mins)
    m = ycmap.get(mid)
    match = bool(m) and m["响应分钟"] == mins and m["默认放行"] == (dp == "是") and m["记录完整"] == allok
    ok2 = ok2 and match
    print(f"  记录-{i:02d}: {mid} 要素 {sum(els.values())}/8 响应 {mins} 分 默认放行 {dp} 台账一致={match}")
print("记录完整:", complete, "/10 =", complete * 10, "%  最大响应分钟:", maxmin, " 默认放行次数:", defpass, " 台账一致:", ok2)
print("台账响应分钟:", [x["响应分钟"] for x in yct["异常处置"]], " 拦截:", sum(1 for x in yct["异常处置"] if x["拦截"]), "/", len(yct["异常处置"]), " 台账默认放行:", sum(1 for x in yct["异常处置"] if x["默认放行"]))

t = open(os.path.join(EX, "缺要素", "异常处置记录-缺要素.md"), encoding="utf-8").read()
els = {e: bool(re.search(rf"^\| {e} \| (.+) \|$", t, re.M)) for e in ELEMS}
print("\n== 缺要素样例 ==")
print("缺要素:", [k for k, v in els.items() if not v], " 实有", sum(els.values()), "/8 =", round(sum(els.values()) / 8 * 100, 1), "%")

print("\n== 退回样例 ==")
t = open(os.path.join(DST, "阶段四-退回", "正文与工作记录.md"), encoding="utf-8").read()
print("量测表列: 字数", "| 字数 |" in t, " 句数", "| 句数 |" in t, " 段长", "段长" in t, " 文风读数", "文风读数" in t)
print("扫描单越线项:", re.search(r"越线项数 (\d+) 项", t).group(0), " SC-01 未修复:", "| 本句——含破折号越线 |  | 破折号 | 未修复 |" in t)
t = open(os.path.join(DST, "阶段四-退回", "交付记录-4-3.md"), encoding="utf-8").read()
print("交付记录-4-3 统计行:", [l for l in t.splitlines() if l.startswith("统计")])
print("判定与重做:", [l for l in t.splitlines() if l.startswith("| 判定") or l.startswith("| 重做")])
