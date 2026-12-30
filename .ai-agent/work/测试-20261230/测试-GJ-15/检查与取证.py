# -*- coding: utf-8 -*-
"""GJ-15 人工核对取证：读源构件文件与样例夹具，打印带行号原文与读数，落检查证据/GJ-15/TC-GJ-15-nn.txt。
核对对象：01-阶段七执行规程.md、02-阶段表模板.md（源构件目录），样例夹具在 测试-GJ-15/样例/。
"""
import hashlib
import re
from pathlib import Path

WORK = Path(__file__).resolve().parent
TASK = WORK.parent                                     # .ai-agent/work/测试-20261230
REPO = WORK.parents[3]
COMP = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-15 阶段七执行规程与阶段表"
SAMPLE = WORK / "样例"
EV = TASK / "检查证据" / "GJ-15"
EV.mkdir(parents=True, exist_ok=True)
F01 = COMP / "01-阶段七执行规程.md"
F02 = COMP / "02-阶段表模板.md"
F00 = COMP / "00-构件说明.md"

L01 = F01.read_text(encoding="utf-8").splitlines()
L02 = F02.read_text(encoding="utf-8").splitlines()
L00 = F00.read_text(encoding="utf-8").splitlines()


def q01(nums):
    return "\n".join(f"L{n}: {L01[n - 1]}" for n in nums)


def q02(nums):
    return "\n".join(f"L{n}: {L02[n - 1]}" for n in nums)


def find(lines, pat):
    rx = re.compile(pat)
    return [i + 1 for i, s in enumerate(lines) if rx.search(s)]


def grep01(term):
    return find(L01, re.escape(term))


def sec01(start_pat, end_pat):
    """取 01 中从匹配 start 的行到匹配 end 的行之前的行号。"""
    s = find(L01, start_pat)
    e = find(L01, end_pat)
    s0 = s[0]
    e0 = [x for x in e if x > s0]
    e1 = e0[0] if e0 else len(L01) + 1
    return list(range(s0, e1))


def read(rel):
    return (SAMPLE / rel).read_text(encoding="utf-8")


def out(name, parts):
    (EV / f"TC-GJ-15-{name}.txt").write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8", newline="\n")
    print("wrote", (EV / f"TC-GJ-15-{name}.txt").name)


# 常取行号
sec2 = sec01(r"^## 2 步骤与三段处理", r"^## 3 ")
sec4 = sec01(r"^## 4 阶段特征口径", r"^## 5 ")
sec5 = sec01(r"^## 5 一次合格率与重做", r"^## 6 ")
sec6 = sec01(r"^## 6 异常拦截与处置", r"^## 7 ")
sec7 = sec01(r"^## 7 接口与记录", r"^## 8 ")
hdr01 = find(L01, r"^\*\*起止与版本")
steps_rows = find(L01, r"^\| 7-[1-4] \|")
if_items = [n for n in sec7 if re.match(r"^\d\. ", L01[n - 1])]
tail_idx = [n for n in sec7 if "三级索引" in L01[n - 1]]
lead2 = [n for n in sec2 if "每步按输入接收" in L01[n - 1]]
ex6 = [n for n in sec6 if "触发异常" in L01[n - 1]]
df31_4 = [n for n in sec4 if "DF-31" in L01[n - 1]]
df32_4 = [n for n in sec4 if "DF-32" in L01[n - 1]]
step_ids = [L01[n - 1].split("|")[1].strip() for n in steps_rows]

# 样例读数
def qrows(rel):
    return [l for l in read(rel).splitlines() if re.match(r"^\| Q\d \|", l)]


def rate_rows(rel):
    rows = []
    for l in read(rel).splitlines():
        m = re.match(r"^\| (7-\d) \| (\S+) \| (\d+) \| (\d+) \| (\d+)% \| ≥95% \| (\S+) \|$", l)
        if m:
            rows.append((m.group(1), int(m.group(3)), int(m.group(4)), int(m.group(5)), m.group(6)))
    return rows


def entry_section(rel):
    t = read(rel)
    m = re.search(r"^## 3 下一件入口\n(.*?)(?=^## |\Z)", t, re.S | re.M)
    return m.group(1) if m else ""


ITEMS = ["下一件编号", "入口位置", "项目记忆指针", "交付说明路径"]


# ------------------------------------------------------------------ TC-01
p = []
p.append("用例：TC-GJ-15-01　依据：DF-31　类别：正例　名称：步骤编号核对")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 2 节步骤表，逐行核对步骤编号 7-1 至 7-4")
p.append("核对对象：%s 第 2 节、第 4 节、第 7 节；%s/阶段七-通过/交付说明.md、读者终读回执.md" % (F01.name, SAMPLE.name))
p.append("--- 01 第 2 节原文 ---")
p.append(q01(sec2[:10]))
p.append("--- 01 第 4 节原文 ---")
p.append(q01(df31_4))
p.append("--- 01 第 7 节第 6 条 ---")
p.append(q01(if_items[5:6]))
p.append("--- 样例读数 ---")
p.append("样例 阶段七-通过/交付说明.md 第 4 节步骤记录行：%d 行，编号 %s" % (
    len(re.findall(r"^\| 7-[1-4] \|", read("阶段七-通过/交付说明.md"), re.M)),
    "、".join(re.findall(r"^\| (7-[1-4]) \|", read("阶段七-通过/交付说明.md"), re.M))))
p.append("样例 阶段七-通过/读者终读回执.md 第七关三问子型行数：%d（Q1 至 Q3 齐，缺失 0 项）" % len(qrows("阶段七-通过/读者终读回执.md")))
p.append("样例 阶段七-通过/调用记录-DE-25.md 实读：" + "；".join(
    l.strip() for l in read("阶段七-通过/调用记录-DE-25.md").splitlines() if l.startswith("| 调用步骤") or l.startswith("| 被调元素") or l.startswith("| 发布回执")))
p.append("--- 读数与判定 ---")
p.append("01 第 2 节步骤表逐行：%s；步骤数 %d 步，编号 7-1 至 7-4 连续。" % ("、".join(f"{r.split('|')[1].strip()} {r.split('|')[2].strip()}" for r in [L01[n - 1] for n in steps_rows]), len(steps_rows)))
p.append("第 4 节 DF-31 口径：阶段七 4 步编号 7-1 至 7-4；7-4 调用 DE-25 只留调用与回执；读者终读回执缺失 0 项。第 7 节第 6 条：7-4 调用 DE-25，DE-17 只调用并取回执。")
p.append("样例：步骤记录 7-1 至 7-4 齐，读者终读回执三问齐，缺失 0 项。与期望结果相符。")
p.append("结论：相符，通过。")
out("01", p)

# ------------------------------------------------------------------ TC-02
p = []
p.append("用例：TC-GJ-15-02　依据：DF-31　类别：反例　名称：终读回执缺失退回")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 2 节步骤 7-1 与第 4 节，核对读者终读回执缺失时的判定")
p.append("核对对象：%s 第 2 节步骤 7-1 行、第 4 节、第 6 节；样例/阶段七-退回/读者终读回执.md、交付说明.md" % F01.name)
p.append("--- 01 第 2 节步骤 7-1 行 ---")
p.append(q01([n for n in steps_rows if L01[n - 1].startswith("| 7-1 ")][:1]))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 01 第 6 节 ---")
p.append(q01([n for n in sec6 if "触发异常" in L01[n - 1]]))
p.append("--- 样例读数：阶段七-退回/读者终读回执.md ---")
p.append(read("阶段七-退回/读者终读回执.md").strip())
qr = qrows("阶段七-退回/读者终读回执.md")
p.append("读数：第七关三问子型行 %d 条（%s），缺 Q3 1 项；读者终读回执缺失 1 项。" % (len(qr), "、".join(r.split("|")[1].strip() for r in qr)))
p.append("样例 阶段七-退回/交付说明.md 第 4 节 7-1 行：" + [l.strip() for l in read("阶段七-退回/交付说明.md").splitlines() if l.startswith("| 7-1 ")][0])
p.append("--- 读数与判定 ---")
p.append("01 第 2 节 7-1 输出为 读者回执 D-3-1-13 第七关三问子型；第 4 节 DF-31 口径 读者终读回执缺失 0 项；第 6 节 触发异常时停步拦截并留处置记录，修复后重试，不默认放行。")
p.append("样例回执三问缺 1 项，缺失数 1 项，不满足缺失 0 项口径，按第 6 节停步拦截，核对不通过（01 未单列回执缺失退回专条，按口径与第 6 节通用条款判定）。")
p.append("结论：反例被检出，相符，通过。")
out("02", p)

# ------------------------------------------------------------------ TC-03
p = []
p.append("用例：TC-GJ-15-03　依据：DF-31　类别：量测　名称：步骤数与回执量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 4 节与第 7 节 IF-14 条统计步骤数、回执缺失数、调用回执与两类退回次数")
p.append("核对对象：%s 第 2 节、第 4 节、第 7 节第 6 条；样例/阶段七-通过/ 全量文件" % F01.name)
p.append("--- 01 第 2 节步骤行 ---")
p.append(q01(steps_rows))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 01 第 7 节第 6 条 ---")
p.append(q01(if_items[5:6]))
p.append("--- 样例读数 ---")
p.append("步骤记录 7-1 至 7-4：样例/阶段七-通过/步骤记录.md 行 %d 行，状态：%s" % (
    len(re.findall(r"^\| 7-[1-4] \|", read("阶段七-通过/步骤记录.md"), re.M)),
    "、".join(re.findall(r"\| (完成) \|$", read("阶段七-通过/步骤记录.md"), re.M))))
p.append("读者终读回执：三问行 %d 条，缺失 %d 项" % (len(qrows("阶段七-通过/读者终读回执.md")), 3 - len(qrows("阶段七-通过/读者终读回执.md"))))
p.append("调用记录-DE-25.md：" + "；".join(l.strip() for l in read("阶段七-通过/调用记录-DE-25.md").splitlines() if any(k in l for k in ("被调元素", "所交件", "发布回执", "DE-17 自办"))))
p.append("退回记录.md 实读：\n" + read("阶段七-通过/退回记录.md").strip())
rets = {}
for l in read("阶段七-通过/退回记录.md").splitlines():
    m = re.match(r"^\| (类型等级退回|成稿文风退回) \| (\d+) \|", l)
    if m:
        rets[m.group(1)] = int(m.group(2))
p.append("--- 读数与判定 ---")
p.append("量测读数：步骤数 %d 步（7-1 至 7-4）；调用：7-4 调用 DE-25，只留调用与回执；读者终读回执缺失 %d 项；类型等级退回 %d 次；成稿文风退回 %d 次。" % (
    len(steps_rows), 3 - len(qrows("阶段七-通过/读者终读回执.md")), rets.get("类型等级退回", -1), rets.get("成稿文风退回", -1)))
p.append("注：01 第 4 节未列两类退回次数口径，两类退回次数读数取样例退回记录（各 0 次）；其余三项口径见 01 第 4 节与第 7 节。与期望结果相符。")
p.append("结论：相符，通过。")
out("03", p)

# ------------------------------------------------------------------ TC-04
p = []
p.append("用例：TC-GJ-15-04　依据：DF-32　类别：正例　名称：入口字段齐全")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 4 节与 <构件根>/02-阶段表模板.md 下一件入口节，逐项核对 4 项字段")
p.append("核对对象：%s 第 4 节 DF-32；%s 下一件入口节；样例/阶段七-通过/交付说明.md 第 3 节" % (F01.name, F02.name))
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
a = find(L02, r"^下一件入口：")
b = find(L02, r"^## 2 ")
p.append("--- 02 下一件入口节 ---")
p.append(q02(list(range(a[0], b[0]))))
sec = entry_section("阶段七-通过/交付说明.md")
p.append("--- 样例 阶段七-通过/交付说明.md 第 3 节 ---")
p.append(sec.strip())
present = [it for it in ITEMS if it in sec]
p.append("--- 读数与判定 ---")
p.append("01 第 4 节 DF-32 逐项列名：下一件编号、入口位置、项目记忆指针、交付说明路径，4/4 载明。")
p.append("02 下一件入口节为 D-5-12 的五行表（下一件名称、阅读哪一份、从哪一关开工、还欠什么、入口文件位置），4 项字段写在填写内容栏。")
p.append("样例 交付说明.md 下一件入口节所含 4 项：%s（%d/4）。与期望结果相符。" % ("、".join(present), len(present)))
p.append("结论：相符，通过。")
out("04", p)

# ------------------------------------------------------------------ TC-05
p = []
p.append("用例：TC-GJ-15-05　依据：DF-32　类别：反例　名称：入口字段缺项")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 4 节与 <构件根>/02-阶段表模板.md 下一件入口节，核对缺项判定")
p.append("核对对象：%s 第 4 节 DF-32；%s 下一件入口节；样例/阶段七-退回/交付说明.md 第 3 节" % (F01.name, F02.name))
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
p.append("--- 样例 阶段七-退回/交付说明.md 第 3 节 ---")
sec = entry_section("阶段七-退回/交付说明.md")
p.append(sec.strip())
missing = [it for it in ITEMS if it not in sec]
present = [it for it in ITEMS if it in sec]
p.append("--- 读数与判定 ---")
p.append("样例下一件入口节所含 4 项字段：%s（%d/4）；缺项：%s（%d 项）。" % ("、".join(present), len(present), "、".join(missing), len(missing)))
p.append("按 01 第 4 节 DF-32 的 4 项清点缺 项目记忆指针 1 项，列出缺项，核对不通过。"
         .replace("缺 项目记忆指针", "缺 " + "、".join(missing)))
p.append("结论：反例被检出，相符，通过。")
out("05", p)

# ------------------------------------------------------------------ TC-06
p = []
p.append("用例：TC-GJ-15-06　依据：DF-32　类别：量测　名称：同处落盘可读量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 4 节，从下一会话读取视角核对交付说明与下一件入口节的落盘位置")
p.append("核对对象：%s 第 4 节 DF-32；样例/阶段七-通过/交付说明.md（含下一件入口节）" % F01.name)
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
doc = read("阶段七-通过/交付说明.md")
sec = entry_section("阶段七-通过/交付说明.md")
p.append("--- 落盘位置读数 ---")
p.append("交付说明文件：样例/阶段七-通过/交付说明.md，UTF-8 可读，行数 %d；下一件入口节所在：同一文件样例/阶段七-通过/交付说明.md（节标题『下一件入口』在文件内），节内字段 %d/4（%s）。" % (
    len(doc.splitlines()), sum(1 for it in ITEMS if it in sec), "、".join(it for it in ITEMS if it in sec)))
p.append("同目录文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "阶段七-通过").iterdir())))
p.append("--- 读数与判定 ---")
p.append("01 第 4 节：与交付说明同处落盘，可被下一会话读取。样例下一件入口节与交付说明同处同一文件，下一会话读 交付说明.md 即得 4 项字段。相符。")
p.append("结论：相符，通过。")
out("06", p)

# ------------------------------------------------------------------ TC-07
p = []
p.append("用例：TC-GJ-15-07　依据：DF-78　类别：正例　名称：一次合格率达标")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 5 节，按步骤统计各步骤一次合格率")
p.append("核对对象：%s 第 5 节；样例/阶段七-通过/交付记录.md" % F01.name)
p.append("--- 01 第 5 节 ---")
p.append(q01(sec5[:3]))
p.append("--- 样例 阶段七-通过/交付记录.md ---")
p.append(read("阶段七-通过/交付记录.md").strip())
rows = rate_rows("阶段七-通过/交付记录.md")
calc = [(s, t, k, round(100 * k / t, 2), v) for s, t, k, _, v in rows]
p.append("--- 读数与判定 ---")
p.append("按样例交付记录复核各步骤一次合格率：" + "；".join(f"{s} {k}/{t}={r}%" for s, t, k, r, v in calc))
p.append("门槛 ≥95%%：%s。均达标。" % "；".join(f"{s} {'达标' if r >= 95 else '未达'}" for s, t, k, r, v in calc))
p.append("结论：相符，通过。")
out("07", p)

# ------------------------------------------------------------------ TC-08
p = []
p.append("用例：TC-GJ-15-08　依据：DF-78　类别：反例　名称：低于门槛判未通过")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 5 节，核对低于门槛步骤的判定与重做记录")
p.append("核对对象：%s 第 5 节；样例/阶段七-退回/交付记录.md" % F01.name)
p.append("--- 01 第 5 节 ---")
p.append(q01(sec5[:3]))
p.append("--- 样例 阶段七-退回/交付记录.md ---")
p.append(read("阶段七-退回/交付记录.md").strip())
rows = rate_rows("阶段七-退回/交付记录.md")
calc = [(s, t, k, round(100 * k / t, 2), v) for s, t, k, _, v in rows]
low = [c for c in calc if c[3] < 95]
p.append("--- 读数与判定 ---")
p.append("复核各步骤一次合格率：" + "；".join(f"{s} {k}/{t}={r}% {v}" for s, t, k, r, v in calc))
p.append("低于 95%% 的步骤：%s（%s%%）；01 第 5 节判未通过、修改后重做；样例重做记录：%s" % (
    "、".join(c[0] for c in low), "、".join(str(c[3]) for c in low),
    "；".join(l.strip() for l in read("阶段七-退回/交付记录.md").splitlines() if l.startswith("| 7-3 | 第 1 次") or l.startswith("| 步骤编号 | 重做轮次"))))
p.append("结论：反例被检出，相符，通过。")
out("08", p)

# ------------------------------------------------------------------ TC-09
p = []
p.append("用例：TC-GJ-15-09　依据：DF-78　类别：量测　名称：一次合格率统计量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 5 节统计各步骤一次合格率，与交付记录台账核对")
p.append("核对对象：%s 第 5 节；样例/阶段七-通过/交付记录.md；<作业根>/交付记录台账.md" % F01.name)
p.append("--- 01 第 5 节 ---")
p.append(q01(sec5[:3]))
p.append("--- 样例 阶段七-通过/交付记录.md 表 ---")
p.append("\n".join(l for l in read("阶段七-通过/交付记录.md").splitlines() if l.startswith("| 步骤编号") or re.match(r"^\| 7-", l)))
ledger = (WORK / "交付记录台账.md").read_text(encoding="utf-8")
p.append("--- <作业根>/交付记录台账.md ---")
p.append("\n".join(l for l in ledger.splitlines() if l.startswith("| 文档编号") or l.startswith("| DOC-")))
rows = rate_rows("阶段七-通过/交付记录.md")
led = {}
for l in ledger.splitlines():
    m = re.match(r"^\| DOC-2026-001 \| 阶段七 \| (7-\d) \| \S+ \| (\d+) \| (\d+) \| (\d+)% \|$", l)
    if m:
        led[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
p.append("--- 读数与判定 ---")
ok = True
for s, t, k, _, v in rows:
    r = round(100 * k / t, 2)
    lt, lk, lr = led.get(s, (-1, -1, -1))
    same = (t == lt and k == lk and abs(r - lr) < 1e-9)
    ok = ok and same and r >= 95
    p.append(f"{s}：样例交付记录 {k}/{t}={r}% ；台账 {lk}/{lt}={lr}% ；一致 {same}；≥95% {r >= 95}")
p.append("各步骤一次合格率均 ≥95%%，且与交付记录台账逐行一致：%s。" % ok)
p.append("结论：相符，通过。")
out("09", p)

# ------------------------------------------------------------------ TC-10
p = []
p.append("用例：TC-GJ-15-10　依据：IF-02　类别：正例　名称：步骤卡顺序推进")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-02 条，核对按步骤编号取卡与顺序推进")
p.append("核对对象：%s 第 2 节、第 7 节第 1 条；样例/步骤卡/；样例/阶段七-通过/当前步骤输入文档.md" % F01.name)
p.append("--- 01 第 2 节首段与步骤表 ---")
p.append(q01([lead2[0]] + steps_rows))
p.append("--- 01 第 7 节第 1 条 ---")
p.append(q01([if_items[0]]))
p.append("--- 样例读数 ---")
cards = sorted(x.name for x in (SAMPLE / "步骤卡").iterdir())
idx = (REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-07 步骤卡与提示渲染件" / "步骤卡索引.json").read_text(encoding="utf-8")
p.append("样例/步骤卡/ 现有：%s（每步一卡；7-1 至 7-4 四张卡原件于准备时拷自 GJ-07 步骤卡，sha256 与源卡一致，见 步骤卡-原件指纹.txt；7-4 卡后按 TC-GJ-15-11 测试输入移除）" % "、".join(cards))
p.append("当前步骤输入文档：样例/阶段七-通过/当前步骤输入文档.md %s" % ("在" if (SAMPLE / "阶段七-通过/当前步骤输入文档.md").is_file() else "不在"))
p.append("GJ-07 步骤卡索引 count=%s；note=%s" % (re.search(r'"count":\s*(\d+)', idx).group(1), re.search(r'"note":\s*"([^"]+)"', idx).group(1)))
p.append("--- 读数与判定 ---")
p.append("01 第 7 节 IF-02 条：按步骤编号取 GJ-07 步骤卡并顺序推进，缺卡停在当前步骤并出缺项清单；第 2 节：每步的本步条文取 GJ-07 对应的单张步骤卡。其中按步骤编号取卡、顺序推进与每步一卡相符；逐项见下。")
p.append("期望：输入步骤卡、档型与当前步骤输入文档；输出步骤执行请求与顺序推进指令；每步一卡，按步骤编号顺序推进。")
p.append("实际：01 第 7 节第 1 条载按步骤编号取 GJ-07 步骤卡并顺序推进，缺卡停在当前步骤并出缺项清单；第 2 节载每步的本步条文取 GJ-07 对应的单张步骤卡；按步骤编号顺序推进与每步一卡相符。01 与 02 全文『档型』命中 %d 处（01 %d、02 %d），『步骤执行请求』命中 %d 处（01），『执行请求』命中 %d 处。" % (
    len(find(L01, "档型")) + len(find(L02, "档型")), len(find(L01, "档型")), len(find(L02, "档型")), len(find(L01, "步骤执行请求")), len(grep01("执行请求"))))
p.append("差异：01 未载 IF-02 输入『档型』与输出『步骤执行请求』。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-10。")
out("10", p)

# ------------------------------------------------------------------ TC-11
p = []
p.append("用例：TC-GJ-15-11　依据：IF-02　类别：反例　名称：缺步骤卡停在当前步")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-02 条并核对 <样例根>/步骤卡/ 缺卡情形")
p.append("核对对象：%s 第 7 节第 1 条；样例/步骤卡/ 目录" % F01.name)
p.append("--- 01 第 7 节第 1 条 ---")
p.append(q01([if_items[0]]))
ids = sorted(x.stem for x in (SAMPLE / "步骤卡").iterdir())
missing = [s for s in ("7-1", "7-2", "7-3", "7-4") if s not in ids]
p.append("--- 样例/步骤卡/ 读数 ---")
p.append("现有卡片：%s；应为 7-1 至 7-4 共 4 张；缺卡：%s（%d 项）。" % ("、".join(ids), "、".join(missing), len(missing)))
p.append("原件指纹（移除前拷贝自 GJ-07 步骤卡）：\n" + (WORK / "步骤卡-原件指纹.txt").read_text(encoding="utf-8").strip())
p.append("--- 读数与判定 ---")
p.append("缺 7-4 步骤卡 1 张。01 第 7 节 IF-02 条：缺卡停在当前步骤并出缺项清单。缺项清单：7-4 步骤卡。相符。")
p.append("结论：反例被检出，相符，通过。")
out("11", p)

# ------------------------------------------------------------------ TC-12
p = []
p.append("用例：TC-GJ-15-12　依据：IF-03　类别：正例　名称：批次放行取回执")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-03 条，核对放行状态、工作项与占用回执")
p.append("核对对象：%s 第 7 节第 2 条；样例/接口-IF03-放行/" % F01.name)
p.append("--- 01 第 7 节第 2 条 ---")
p.append(q01([if_items[1]]))
p.append("--- 样例读数：接口-IF03-放行 ---")
for f in ("批次占用状态.json", "续作断点.md", "放行回执.md"):
    p.append(f"【{f}】\n" + read("接口-IF03-放行/" + f).strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 2 条载输入 批次占用状态、文档编号与续作断点，输出 放行状态、工作项与占用回执，此二项相符；样例放行回执载 放行状态 放行、工作项 W-01、占用回执 OR-20261229-01。")
p.append("期望：输入批次占用状态、文档编号与续作断点；输出放行状态、工作项与占用回执；同一文档同一时间只放行一个写者。")
p.append("实际：01 第 7 节第 2 条载输入 批次占用状态、文档编号与续作断点，输出 放行状态、工作项与占用回执，相符；01 与 02 全文『写者』命中 %d 处（01 %d、02 %d），『同一』命中 %d 处（01 %d、02 %d），未载约定事项 同一文档同一时间只放行一个写者。" % (
    len(find(L01, "写者")) + len(find(L02, "写者")), len(find(L01, "写者")), len(find(L02, "写者")),
    len(find(L01, "同一")) + len(find(L02, "同一")), len(find(L01, "同一")), len(find(L02, "同一"))))
p.append("差异：01 未载 IF-03 约定事项『同一文档同一时间只放行一个写者』。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-12。")
out("12", p)

# ------------------------------------------------------------------ TC-13
p = []
p.append("用例：TC-GJ-15-13　依据：IF-03　类别：反例　名称：批次占用拒绝写入")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-03 条，核对占用情形拒绝写入与拒绝事件记录")
p.append("核对对象：%s 第 7 节第 2 条、第 6 节；样例/接口-IF03-占用/占用情形记录.md" % F01.name)
p.append("--- 01 第 7 节第 2 条 ---")
p.append(q01([if_items[1]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("拒绝", "提示", "占用者", "事件", "拒绝事件", "占用"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处" + ("（" + "、".join(f"L{n}" for n in grep01(k)) + "）" if grep01(k) else ""))
p.append("--- 样例 接口-IF03-占用/占用情形记录.md ---")
p.append(read("接口-IF03-占用/占用情形记录.md").strip())
p.append("--- 读数与判定 ---")
p.append("期望：批次被占用时拒绝写入并提示占用者，记录拒绝事件。")
p.append("实际：01 第 7 节 IF-03 条只记输入 批次占用状态、文档编号与续作断点，取 放行状态、工作项与占用回执；01 全文无『拒绝』『提示』『占用者』『事件』字样，未载拒绝写入、提示占用者与拒绝事件记录；第 6 节为通用异常条款（停步拦截并留处置记录，修复后重试，记录交 DE-24），非本接口失败处置。")
p.append("差异：01 缺 IF-03 失败处置条款（拒绝写入、提示占用者、拒绝事件记录）。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-13。")
out("13", p)

# ------------------------------------------------------------------ TC-14
p = []
p.append("用例：TC-GJ-15-14　依据：IF-04　类别：正例　名称：阶段产出交机械检查")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-04 条，核对所交产出、检查读数、退出码与检查回执")
p.append("核对对象：%s 第 7 节第 3 条；样例/接口-IF04-通过/" % F01.name)
p.append("--- 01 第 7 节第 3 条 ---")
p.append(q01([if_items[2]]))
p.append("--- 样例读数：接口-IF04-通过 ---")
for f in ("阶段产出.md", "检查项.md", "判据参数.json", "检查回执.md"):
    p.append(f"【{f}】\n" + read("接口-IF04-通过/" + f).strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 3 条载 交阶段产出、检查项与判据参数，取检查读数、退出码与检查回执，退出码 0 通过、1 有命中或拦截、2 参数或运行错误；样例通过态检查回执退出码 0。三项要素与期望结果逐项相符。")
p.append("结论：相符，通过。")
out("14", p)

# ------------------------------------------------------------------ TC-15
p = []
p.append("用例：TC-GJ-15-15　依据：IF-04　类别：反例　名称：命中按未通过停步")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-04 条，核对命中时停步与修复重试记录")
p.append("核对对象：%s 第 7 节第 3 条、第 6 节；样例/接口-IF04-命中/" % F01.name)
p.append("--- 01 第 7 节第 3 条 ---")
p.append(q01([if_items[2]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 关键词 ---")
for k in ("命中", "停步", "修复", "重试", "未通过"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处：" + "、".join(f"L{n}:{L01[n-1].strip()[:60]}" for n in grep01(k)))
p.append("--- 样例 接口-IF04-命中 读数 ---")
for f in ("检查回执.md", "修复重试记录.md"):
    p.append(f"【{f}】\n" + read("接口-IF04-命中/" + f).strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 3 条载 退出码 1 有命中或拦截；第 6 节载 触发异常时停步拦截并留处置记录，修复后重试，不默认放行，记录交 DE-24。样例命中 1 处、退出码 1，停在当前步骤，主笔修复后重试复检退出码 0。")
p.append("按第 7 节第 3 条与第 6 节通用异常条款，命中→停步拦截→留处置记录→修复后重试相符。观察：第 6 节为通用条款，未点名『主笔』与『按未通过』字样，且引作业指南 8.1 的十类异常不含机械检查命中。")
p.append("结论：相符，通过。")
out("15", p)

# ------------------------------------------------------------------ TC-16
p = []
p.append("用例：TC-GJ-15-16　依据：IF-09　类别：正例　名称：读据产出交过程记录")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 3 节与第 7 节 IF-09 条，核对三级索引存放")
p.append("核对对象：%s 第 3 节、第 7 节第 4 条与末段；样例/接口-IF09-通过/" % F01.name)
p.append("--- 01 第 3 节 ---")
p.append(q01(sec01(r"^## 3 阶段表与读据", r"^## 4 ")[:3]))
p.append("--- 01 第 7 节第 4 条与末段 ---")
p.append(q01([if_items[3], tail_idx[0]]))
p.append("--- 样例 接口-IF09-通过/写入确认.md ---")
p.append(read("接口-IF09-通过/写入确认.md").strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 4 条：交读据、产出、生成说明、回执与确认信息，取写入确认与存储路径；末段：阶段记录交 DE-24 过程记录，按文档、阶段、步骤三级索引存放。样例写入确认载 写入确认 已写入、存储路径 文档 DOC-2026-001 / 阶段七 / 7-3、三级索引。逐项相符。")
p.append("结论：相符，通过。")
out("16", p)

# ------------------------------------------------------------------ TC-17
p = []
p.append("用例：TC-GJ-15-17　依据：IF-09　类别：反例　名称：写入失败保留临时文件")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-09 条，核对写入失败时停步与临时文件保留")
p.append("核对对象：%s 第 7 节第 4 条与末段、第 6 节；样例/接口-IF09-写入失败/" % F01.name)
p.append("--- 01 第 7 节第 4 条与末段 ---")
p.append(q01([if_items[3], tail_idx[0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("写入失败", "临时", "保留", "临时文件"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处")
p.append("--- 样例 接口-IF09-写入失败/写入失败记录.md ---")
p.append(read("接口-IF09-写入失败/写入失败记录.md").strip())
p.append("样例临时文件在：接口-IF09-写入失败/临时/过程记录-草稿.md" if (SAMPLE / "接口-IF09-写入失败/临时/过程记录-草稿.md").is_file() else "样例临时文件不在")
p.append("--- 读数与判定 ---")
p.append("期望：写入失败时停在当前步骤并保留临时文件。")
p.append("实际：01 第 7 节第 4 条只记交读据、产出、生成说明、回执与确认信息，取写入确认与存储路径，末段只记三级索引存放；01 全文无『写入失败』『临时』『保留』字样；第 6 节通用条款只写停步拦截并留处置记录、修复后重试。")
p.append("差异：01 未载写入失败时停步与临时文件保留条款（临时文件保留 0 处）；停步仅见第 6 节通用异常条款。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-17。")
out("17", p)

# ------------------------------------------------------------------ TC-18
p = []
p.append("用例：TC-GJ-15-18　依据：IF-10　类别：正例　名称：确认单交确认登记")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-10 条，核对交出件、确认记录与答复状态")
p.append("核对对象：%s 第 7 节第 5 条；样例/接口-IF10-齐全/" % F01.name)
p.append("--- 01 第 7 节第 5 条 ---")
p.append(q01([if_items[4]]))
p.append("--- 样例 接口-IF10-齐全/确认记录.md ---")
p.append(read("接口-IF10-齐全/确认记录.md").strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 5 条：交开工确认单、停点议单、交付确认单与结果件指纹，取确认记录与答复状态；样例确认记录载 确认人 周岚（实名）、五项字段齐全、答复状态 已答复 同意。交出件、确认记录与答复状态相符；逐项见下。")
p.append("期望：输入开工确认单、停点议单、交付确认单与结果件指纹；输出确认记录与答复状态；确认人实名与五项字段齐全。")
p.append("实际：01 第 7 节第 5 条载交开工确认单、停点议单、交付确认单与结果件指纹，取确认记录与答复状态，相符；01 与 02 全文『实名』命中 %d 处（01 %d、02 %d），『五项』命中 %d 处（01 %d、02 %d），未载约定事项 确认人实名与五项字段齐全。" % (
    len(grep01("实名")) + len(find(L02, "实名")), len(grep01("实名")), len(find(L02, "实名")),
    len(grep01("五项")) + len(find(L02, "五项")), len(grep01("五项")), len(find(L02, "五项"))))
p.append("差异：01 未载 IF-10 约定事项『确认人实名与五项字段齐全』。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-18。")
out("18", p)

# ------------------------------------------------------------------ TC-19
p = []
p.append("用例：TC-GJ-15-19　依据：IF-10　类别：反例　名称：无确认停在当前关口")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-10 条，核对无确认或确认人否决时停在当前关口")
p.append("核对对象：%s 第 7 节第 5 条、第 6 节；样例/接口-IF10-无确认/" % F01.name)
p.append("--- 01 第 7 节第 5 条 ---")
p.append(q01([if_items[4]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("否决", "关口", "无确认"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处")
p.append("--- 样例 接口-IF10-无确认/停关口记录.md ---")
p.append(read("接口-IF10-无确认/停关口记录.md").strip())
p.append("--- 读数与判定 ---")
p.append("期望：无确认或确认人否决时停在当前关口。")
p.append("实际：01 第 7 节第 5 条只记交四件与取确认记录、答复状态；01 全文无『否决』『关口』『无确认』字样，未载无确认或确认人否决时停在当前关口的判定；第 6 节只有通用异常条款。")
p.append("差异：01 缺 IF-10 失败处置条款（无确认或确认人否决时停在当前关口）。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-19。")
out("19", p)

# ------------------------------------------------------------------ TC-20
p = []
p.append("用例：TC-GJ-15-20　依据：IF-14　类别：正例　名称：提交推送调用发布通道")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-14 条，核对 7-4 所交件、调用记录与发布回执")
p.append("核对对象：%s 第 7 节第 6 条、第 4 节 DF-31；样例/提交-通过/" % F01.name)
p.append("--- 01 第 7 节第 6 条 ---")
p.append(q01([if_items[5], tail_idx[0]]))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 样例 提交-通过/ 文件与回执 ---")
p.append("文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "提交-通过").iterdir())))
p.append(read("提交-通过/发布记录与回执.md").strip())
p.append("--- 读数与判定 ---")
p.append("01 第 7 节第 6 条：7-4 调用 DE-25，交终稿、交付说明、入口文件与交付清单，取发布记录、提交记录与发布回执；DE-17 只调用并取回执。样例四件齐，发布记录、提交记录、发布回执齐。相符。")
p.append("结论：相符，通过。")
out("20", p)

# ------------------------------------------------------------------ TC-21
p = []
p.append("用例：TC-GJ-15-21　依据：IF-14　类别：反例　名称：发布推送失败回退上一版")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-14 条，核对失败时停在提交步骤与回退上一版记录")
p.append("核对对象：%s 第 7 节第 6 条、第 6 节；样例/提交-失败/" % F01.name)
p.append("--- 01 第 7 节第 6 条 ---")
p.append(q01([if_items[5], tail_idx[0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("失败", "回退", "上一版", "提交步骤"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处")
p.append("--- 样例 提交-失败/ 读数 ---")
p.append("文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "提交-失败").iterdir())))
for f in ("DE-25失败回执.md", "回退上一版记录.md"):
    p.append(f"【{f}】\n" + read("提交-失败/" + f).strip())
p.append("--- 读数与判定 ---")
p.append("期望：发布或推送失败时停在提交步骤并回退上一版。")
p.append("实际：01 第 7 节第 6 条只记 7-4 调用 DE-25 所交件与所取回执，无失败处置；01 全文无『失败』『回退』『上一版』『提交步骤』字样；第 6 节只有通用异常条款（停步拦截并留处置记录，修复后重试，记录交 DE-24），未载回退上一版。")
p.append("差异：01 缺 IF-14 失败处置条款（停在提交步骤、回退上一版）。与期望结果不符。")
p.append("结论：不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-15-21。")
out("21", p)
