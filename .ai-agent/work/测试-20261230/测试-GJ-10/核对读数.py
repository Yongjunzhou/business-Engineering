# -*- coding: utf-8 -*-
"""GJ-10 重做用例：源构件与样例夹具读数辅助脚本（人工核对的读数来源）。"""
import json
import os
import re

ROOT = r"e:\mywork\business-engineering"
SRC = os.path.join(ROOT, "00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-10 阶段二执行规程与阶段表")
FIX = os.path.join(ROOT, ".ai-agent", "work", "测试-20261230", "测试-GJ-10", "样例-重做")

files = {}
for name in ("00-构件说明.md", "01-阶段二执行规程.md", "02-阶段表模板.md", "61-构件测试用例.md", "60-构件测试规程.md"):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        files[name] = f.read()

print("== 版本行 ==")
for name, text in files.items():
    m = re.search(r"版本号\s*(v[\d.]+)", text)
    print(name, "->", m.group(0) if m else None)
    m2 = re.search(r"\*\*起止与版本\*\*：.*", text)
    if m2:
        print("   ", m2.group(0))

s01 = files["01-阶段二执行规程.md"]
s02 = files["02-阶段表模板.md"]
s00 = files["00-构件说明.md"]

print("\n== 01 §2 步骤表 ==")
sec2 = s01.split("## 2 步骤与三段处理")[1].split("## 3 ")[0]
rows = [l for l in sec2.splitlines() if l.startswith("| 2-")]
for r in rows:
    cols = [c.strip() for c in r.strip("|").split("|")]
    print("  步骤编号=%s 名称=%s 输入文档=%s 输出文档=%s" % (cols[0], cols[1], cols[4], cols[5]))
print("  行数 =", len(rows))
m = re.search(r"\| 步骤范围 \| ([^|]+)\|", s01)
print("  §1 步骤范围 =", m.group(1).strip() if m else None)

print("\n== 02 模板 D-5-7 表 ==")
for heading in re.findall(r"^(\S[^\n|]*?)：?$", s02, re.M):
    pass
print("  含：", [k for k in ("点检表", "料单", "回查表", "承重句表") if k in s02])
print("  模板编号 =", re.findall(r"D-5-\d", s02)[:3])

print("\n== 01 §7 接口条文 ==")
sec7 = s01.split("## 7 接口与记录")[1]
for line in sec7.splitlines():
    if re.match(r"^\d\. IF-", line):
        print("  " + line)

print("\n== 关键词出现次数（01-阶段二执行规程.md）==")
kw = [
    # DF-23
    "2-1", "2-2", "2-3", "2-4", "点检表", "料单", "承重句表", "回查表",
    # DF-73
    "≥95%", "一次合格率", "判未通过", "重做",
    # IF-02
    "步骤执行请求", "顺序推进指令", "每步一卡", "按步骤编号顺序推进", "缺步骤卡时停在当前步骤并输出缺项清单",
    # IF-03
    "放行状态", "工作项", "占用回执", "同一文档同一时间只放行一个写者", "拒绝写入", "提示占用者", "记录拒绝事件",
    # IF-04
    "检查读数", "退出码", "检查回执", "0 通过", "1 有命中或拦截", "2 参数或运行错误", "有命中或报错按未通过停在当前步骤", "主笔修复后重试",
    # IF-09
    "写入确认", "存储路径", "按文档、阶段、步骤三级索引存放", "写入失败时停在当前步骤并保留临时文件",
    # IF-10
    "确认记录", "答复状态", "确认人实名与五项字段齐全", "无确认或确认人否决时停在当前关口",
    # 三件合计 word
]
for k in kw:
    print("  %s : %d" % (k, s01.count(k)))
print("  三件合计 同一文档=%d 写者=%d 实名=%d 五项字段=%d 否决=%d 关口=%d 写入失败=%d 临时文件=%d 拒绝写入=%d 提示占用者=%d 拒绝事件=%d" % tuple(
    s00.count(x) + s01.count(x) + s02.count(x)
    for x in ("同一文档", "写者", "实名", "五项字段", "否决", "关口", "写入失败", "临时文件", "拒绝写入", "提示占用者", "拒绝事件")))
for k in ("同一文档", "写者", "实名", "五项字段", "否决", "关口", "写入失败", "临时文件", "拒绝写入", "提示占用者", "拒绝事件"):
    print("  %s : 00=%d 01=%d 02=%d" % (k, s00.count(k), s01.count(k), s02.count(k)))

print("\n== TC-01/02/03 表类与步骤 ==")


def headings(text):
    return [l.strip() for l in text.splitlines() if l.startswith("#")]


out_sample = open(os.path.join(FIX, "产出样例", "原料与承重句.md"), encoding="utf-8").read()
print("产出样例 标题:", headings(out_sample))
print("产出样例 四类表:", {k: (k in out_sample) for k in ("点检表", "料单", "回查表", "承重句表")})

rec_ok = open(os.path.join(FIX, "合规执行记录", "阶段二执行记录.md"), encoding="utf-8").read()
print("合规执行记录 步骤编号:", re.findall(r"^\| \d+ \| (2-\d) \|", rec_ok, re.M))
print("合规执行记录 输出表类:", re.findall(r"\| (点检表|料单|承重句表|回查表) \| 通过 \|", rec_ok))

out_miss = open(os.path.join(FIX, "缺表", "原料与承重句-缺回查表.md"), encoding="utf-8").read()
print("缺表 产出 标题:", headings(out_miss))
print("缺表 产出 四类表:", {k: (k in out_miss) for k in ("点检表", "料单", "回查表", "承重句表")})
rec_miss = open(os.path.join(FIX, "缺表", "阶段二执行记录-缺表跳步.md"), encoding="utf-8").read()
print("缺表 执行记录 步骤编号:", re.findall(r"^\| \d+ \| (2-\d) \|", rec_miss, re.M))
print("缺表 执行记录 输出表类:", re.findall(r"\| (点检表|料单|承重句表|回查表) \| (\S+) \|", rec_miss))
rec_skip = open(os.path.join(FIX, "跳步记录", "阶段二执行记录-跳步.md"), encoding="utf-8").read()
print("跳步记录 步骤编号:", re.findall(r"^\| \d+ \| (2-\d) \|", rec_skip, re.M))

print("\n== TC-04/05/06 交付记录统计 ==")


def stat(rel):
    data = json.load(open(os.path.join(FIX, rel), encoding="utf-8"))
    recs = data["记录"]
    cnt = {}
    for r in recs:
        s = r["步骤编号"]
        cnt.setdefault(s, [0, 0])
        cnt[s][0] += 1
        if r["一次合格"]:
            cnt[s][1] += 1
    print(" ", rel, "总条数=", len(recs), "轮次数=", len(set(r["轮次"] for r in recs)))
    below = []
    for s in sorted(cnt):
        tot, ok = cnt[s]
        rate = ok / tot * 100
        mark = "达标" if rate >= 95 else "低于门槛判未通过重做"
        if rate < 95:
            below.append((s, rate))
        print("    %s: %d/%d=%.1f%% %s" % (s, ok, tot, rate, mark))
    print("    低于门槛步数 =", len(below))
    return len(below)


stat("合规执行记录/试运行交付记录.json")
stat("合格率不足/交付记录.json")
stat("试运行全量/交付记录.json")

print("\n== TC-07/08 步骤卡 ==")
card = open(os.path.join(FIX, "步骤卡用例", "步骤卡", "2-1.md"), encoding="utf-8").read()
for line in card.splitlines():
    if re.match(r"^\| (步骤编号|步骤名称|输入文档|输出文档) \|", line):
        print("  ", line)
print("  档型:", json.load(open(os.path.join(FIX, "步骤卡用例", "档型.json"), encoding="utf-8")))
print("  输入文档:", open(os.path.join(FIX, "步骤卡用例", "当前步骤输入文档.md"), encoding="utf-8").read().strip().replace("\n", " / "))
cards = sorted(os.listdir(os.path.join(FIX, "缺卡", "步骤卡")))
print("  缺卡/步骤卡 实有:", cards, " 缺:", [f"2-{i}.md" for i in range(1, 5) if f"2-{i}.md" not in cards])

print("\n== TC-09/10 批次放行与占用 ==")
print("  批次放行:", json.load(open(os.path.join(FIX, "批次放行", "批次占用状态.json"), encoding="utf-8")))
print("  占用中:", json.load(open(os.path.join(FIX, "占用中", "批次占用状态.json"), encoding="utf-8")))
print("  写入请求:", open(os.path.join(FIX, "占用中", "写入请求.md"), encoding="utf-8").read().strip().replace("\n", " / "))

print("\n== TC-12 命中态 ==")
print("  机械检查回执:", json.load(open(os.path.join(FIX, "命中态", "机械检查回执.json"), encoding="utf-8")))
hit = open(os.path.join(FIX, "命中态", "原料与承重句-命中态.md"), encoding="utf-8").read()
print("  点检表 D-01 行:", [l for l in hit.splitlines() if l.startswith("| D-01")])

print("\n== TC-14 写入失败 ==")
print("  ", open(os.path.join(FIX, "写入失败", "写入说明.md"), encoding="utf-8").read().strip().replace("\n", " / "))

print("\n== TC-15 审查与确认齐全 ==")
conf = json.load(open(os.path.join(FIX, "审查与确认", "齐全", "确认记录.json"), encoding="utf-8"))
print("  确认记录:", conf)
print("  字段数 =", len(conf.get("字段", [])), " 确认人 =", conf.get("确认人"), " 答复 =", conf.get("答复"))
print("  单据:", open(os.path.join(FIX, "审查与确认", "齐全", "开工确认单、停点议单、交付确认单.md"), encoding="utf-8").read().strip().replace("\n", " / "))
conf_m = json.load(open(os.path.join(FIX, "审查与确认", "缺项", "确认记录.json"), encoding="utf-8"))
print("  缺项 确认记录: 字段数 =", len(conf_m.get("字段", [])), " 确认人 =", conf_m.get("确认人"))

print("\n== TC-16 无确认 ==")
print("  停点议单:", open(os.path.join(FIX, "无确认", "停点议单.md"), encoding="utf-8").read().strip().replace("\n", " / "))
print("  确认记录-否决:", json.load(open(os.path.join(FIX, "无确认", "确认记录-否决.json"), encoding="utf-8")))

print("\n== 表头结构计数 ==")
for label, path in (("02-阶段表模板", os.path.join(SRC, "02-阶段表模板.md")),
                    ("产出样例", os.path.join(FIX, "产出样例", "原料与承重句.md")),
                    ("缺表产出", os.path.join(FIX, "缺表", "原料与承重句-缺回查表.md")),
                    ("命中态产出", os.path.join(FIX, "命中态", "原料与承重句-命中态.md"))):
    t = open(path, encoding="utf-8").read()
    print("  %s: 点检表表头(%s)=%d 料单表头(%s)=%d 回查表头(%s)=%d 承重句表头(%s)=%d" % (
        label,
        "| 项目编号 | 材料名称", t.count("| 项目编号 | 材料名称"),
        "| 项目编号 | 原料名称", t.count("| 项目编号 | 原料名称"),
        "| 项目编号 | 回查项目", t.count("| 项目编号 | 回查项目"),
        "| 项目编号 | 权威条款", t.count("| 项目编号 | 权威条款")))

print("\n== 61 用例条数与编号 ==")
ids = re.findall(r"^用例编号：(TC-GJ-10-\d+)", files["61-构件测试用例.md"], re.M)
print("  条数 =", len(ids), " 编号 =", ids)
print("  依据编号 =", sorted(set(re.findall(r"^依据编号：(\S+)", files["61-构件测试用例.md"], re.M))))
print("  用例类别 =", re.findall(r"^用例类别：(\S+)", files["61-构件测试用例.md"], re.M))

print("\n== 00 构件说明第 2 节文件清单 ==")
sec = s00.split("## 2 文件清单")[1].split("## 3 ")[0]
names = re.findall(r"`([^`]+)`", sec)
for n in names:
    p = os.path.join(SRC, n)
    print("  %s 存在=%s 非空=%s" % (n, os.path.exists(p), os.path.getsize(p) > 0 if os.path.exists(p) else False))
print("  00 第 3 节设计特征落点:", re.findall(r"\| (DF-\d+) \| ([^|]+) \| ([^|]+) \|", s00))
print("  01 §4:", [l for l in s01.splitlines() if "DF-23" in l])
print("  01 §5:", [l for l in s01.splitlines() if "≥95%" in l])
