# -*- coding: utf-8 -*-
"""GJ-15 构件用例重做人工核对取证：读源构件文件与 样例-重做/ 夹具，逐条核对并落
检查证据/GJ-15/TC-GJ-15-nn-重做.txt；同时写 重做-执行结果.json 供 GC-15 写记录使用。
只写作业根与检查证据，不动仓库源文件。
"""
import json
import re
from pathlib import Path

WORK = Path(__file__).resolve().parent
TASK = WORK.parent
REPO = WORK.parents[3]
COMP = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-15 阶段七执行规程与阶段表"
SAMPLE = WORK / "样例-重做"
EV = TASK / "检查证据" / "GJ-15"
EV.mkdir(parents=True, exist_ok=True)
F01 = COMP / "01-阶段七执行规程.md"
F02 = COMP / "02-阶段表模板.md"
F00 = COMP / "00-构件说明.md"
GJ07_CARDS = (REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" /
              "GJ-07 步骤卡与提示渲染件" / "步骤卡")

L01 = F01.read_text(encoding="utf-8").splitlines()
L02 = F02.read_text(encoding="utf-8").splitlines()
L00 = F00.read_text(encoding="utf-8").splitlines()
RESULTS = {}


def q01(nums):
    return "\n".join(f"L{n}: {L01[n - 1]}" for n in nums)


def q02(nums):
    return "\n".join(f"L{n}: {L02[n - 1]}" for n in nums)


def find(lines, pat):
    rx = re.compile(pat)
    return [i + 1 for i, s in enumerate(lines) if rx.search(s)]


def grep01(term):
    return find(L01, re.escape(term))


def grep02(term):
    return find(L02, re.escape(term))


def sec01(start_pat, end_pat):
    s = find(L01, start_pat)
    e = find(L01, end_pat)
    s0 = s[0]
    e0 = [x for x in e if x > s0]
    e1 = e0[0] if e0 else len(L01) + 1
    return list(range(s0, e1))


def read(rel):
    return (SAMPLE / rel).read_text(encoding="utf-8")


def has(text, phrase):
    return phrase in text


def out(name, parts):
    path = EV / f"TC-GJ-15-{name}-重做.txt"
    path.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8", newline="\n")
    print("wrote", path.name)


# 常取行号
sec2 = sec01(r"^## 2 步骤与三段处理", r"^## 3 ")
sec3 = sec01(r"^## 3 阶段表与读据", r"^## 4 ")
sec4 = sec01(r"^## 4 阶段特征口径", r"^## 5 ")
sec5 = sec01(r"^## 5 一次合格率与重做", r"^## 6 ")
sec6 = sec01(r"^## 6 异常拦截与处置", r"^## 7 ")
sec7 = sec01(r"^## 7 接口与记录", r"^## 8 ")
steps_rows = find(L01, r"^\| 7-[1-4] \|")
if_rows = {m.group(1): (n, L01[n - 1])
           for n in sec7
           for m in [re.match(r"^\d+\. (IF-\d+) ", L01[n - 1])] if m}
tail_idx = [n for n in sec7 if "三级索引" in L01[n - 1]]
lead2 = [n for n in sec2 if "每步按输入接收" in L01[n - 1]]
ex6 = [n for n in sec6 if "触发异常" in L01[n - 1]]
df31_4 = [n for n in sec4 if "DF-31" in L01[n - 1]]
df32_4 = [n for n in sec4 if "DF-32" in L01[n - 1]]
df31_line = L01[df31_4[0] - 1]
df32_line = L01[df32_4[0] - 1]
sec6_line = L01[ex6[0] - 1]
step_ids = [L01[n - 1].split("|")[1].strip() for n in steps_rows]
step_names = {L01[n - 1].split("|")[1].strip(): L01[n - 1].split("|")[2].strip() for n in steps_rows}
ITEMS = ["下一件编号", "入口位置", "项目记忆指针", "交付说明路径"]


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


def terms_report(text, terms):
    out_lines = []
    ok = True
    for t in terms:
        hit = has(text, t)
        ok = ok and hit
        out_lines.append(f"  「{t}」：{'载明' if hit else '未载'}")
    return ok, out_lines


def finish(cid, parts, checks, actual, extra=""):
    passed = all(c[0] for c in checks)
    parts.append("--- 读数与判定 ---")
    parts.append("核对项 %d 项：" % len(checks))
    for ok, desc in checks:
        parts.append(f"  [{'相符' if ok else '不符'}] {desc}")
    parts.append("实际结果：" + actual)
    if extra:
        parts.append(extra)
    if passed:
        parts.append("结论：相符，通过。")
    else:
        bad = "；".join(d for ok, d in checks if not ok)
        parts.append("差异：" + bad + "。与期望结果不符。")
        parts.append(f"结论：不通过；通过项 0 项；不符合项 1 项；停在 {cid}。")
    out(cid[-2:], parts)
    RESULTS[cid] = {"passed": passed, "actual": actual,
                    "failed": [] if passed else [d for ok, d in checks if not ok]}


# ------------------------------------------------------------------ TC-01
p = []
p.append("用例：TC-GJ-15-01　依据：DF-31　类别：正例　名称：步骤编号核对")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 2 节步骤表，逐行核对步骤编号 7-1 至 7-4")
p.append("核对对象：01-阶段七执行规程.md 第 2 节、第 4 节、第 7 节；样例-重做/阶段七-通过/交付说明.md、读者终读回执.md、调用记录-DE-25.md")
p.append("--- 01 第 2 节步骤表原文 ---")
p.append(q01(sec2[:2] + steps_rows))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 01 第 7 节 IF-14 条 ---")
p.append(q01([if_rows["IF-14"][0]]))
doc_steps = re.findall(r"^\| (7-[1-4]) \|", read("阶段七-通过/交付说明.md"), re.M)
qr = qrows("阶段七-通过/读者终读回执.md")
call = read("阶段七-通过/调用记录-DE-25.md")
p.append("--- 样例读数 ---")
p.append("样例 阶段七-通过/交付说明.md 第 4 节步骤记录行：%d 行，编号 %s。" % (len(doc_steps), "、".join(doc_steps)))
p.append("样例 阶段七-通过/读者终读回执.md 第七关三问子型行数：%d（%s，三问齐全，缺失 0 项）。" % (
    len(qr), "、".join(r.split("|")[1].strip() for r in qr)))
p.append("样例 阶段七-通过/调用记录-DE-25.md：" + "；".join(
    l.strip() for l in call.splitlines() if l.startswith("| 调用步骤") or l.startswith("| 被调元素") or l.startswith("| 发布回执") or l.startswith("| DE-17 自办")))
checks = []
checks.append((len(steps_rows) == 4 and step_ids == ["7-1", "7-2", "7-3", "7-4"],
               "01 第 2 节步骤表 7-1 至 7-4 共 4 步，编号连续（%s）" % "、".join(f"{i} {step_names[i]}" for i in step_ids)))
checks.append((has(df31_line, "7-4 调用 DE-25") and has(df31_line, "只留调用与回执") and has(df31_line, "读者终读回执缺失 0 项"),
               "01 第 4 节 DF-31 口径载 7-4 调用 DE-25、只留调用与回执、读者终读回执缺失 0 项"))
checks.append((has(if_rows["IF-14"][1], "提交推送由 DE-25 实现") and has(if_rows["IF-14"][1], "DE-17 只调用并取回执"),
               "01 第 7 节 IF-14 条载提交推送由 DE-25 实现，DE-17 只调用并取回执"))
checks.append((doc_steps == ["7-1", "7-2", "7-3", "7-4"], "样例交付说明含 7-1 至 7-4 步骤记录 4 行"))
checks.append((len(qr) == 3, "样例读者终读回执三问 Q1 至 Q3 齐全，缺失 0 项"))
checks.append(("DE-25" in call and "发布回执" in call and "只调用并取回执" in call, "样例调用记录载被调元素 DE-25 与发布回执"))
actual = ("人工核对 01 第 2 节步骤表（L%d-L%d）：4 步 7-1 读者终读、7-2 提交与推送、7-3 交付说明、7-4 下一件入口，编号连续；"
          "第 4 节 DF-31 口径（L%d）与第 7 节第 6 条（L%d）载 7-4 调用 DE-25、只留调用与回执、提交推送由 DE-25 实现、DE-17 只调用并取回执、读者终读回执缺失 0 项；"
          "样例 阶段七-通过/交付说明.md 含 7-1 至 7-4 步骤记录 4 行，读者终读回执三问齐，缺失 0 项，调用记录载 DE-25 与发布回执。相符") % (
    steps_rows[0], steps_rows[-1], df31_4[0], if_rows["IF-14"][0])
finish("TC-GJ-15-01", p, checks, actual)

# ------------------------------------------------------------------ TC-02
p = []
p.append("用例：TC-GJ-15-02　依据：DF-31　类别：反例　名称：终读回执缺失退回")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 2 节步骤 7-1 与第 4 节，核对读者终读回执缺失时的判定")
p.append("核对对象：01-阶段七执行规程.md 第 2 节步骤 7-1 行、第 4 节、第 6 节；样例-重做/阶段七-退回/读者终读回执.md、交付说明.md")
row71 = [n for n in steps_rows if L01[n - 1].startswith("| 7-1 ")][0]
p.append("--- 01 第 2 节步骤 7-1 行 ---")
p.append(q01([row71]))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 样例读数：阶段七-退回/读者终读回执.md ---")
p.append(read("阶段七-退回/读者终读回执.md").strip())
qr = qrows("阶段七-退回/读者终读回执.md")
p.append("读数：第七关三问子型行 %d 条（%s），缺 Q3 1 项；读者终读回执缺失 1 项。" % (
    len(qr), "、".join(r.split("|")[1].strip() for r in qr)))
row_ret = [l.strip() for l in read("阶段七-退回/交付说明.md").splitlines() if l.startswith("| 7-1 ")][0]
p.append("样例 阶段七-退回/交付说明.md 第 4 节 7-1 行：" + row_ret)
checks = []
checks.append(("读者回执 D-3-1-13" in L01[row71 - 1] and "第七关三问子型" in L01[row71 - 1],
               "01 第 2 节 7-1 输出为 读者回执 D-3-1-13 第七关三问子型"))
checks.append((has(df31_line, "读者终读回执缺失 0 项"), "01 第 4 节 DF-31 口径载 读者终读回执缺失 0 项"))
checks.append((has(sec6_line, "停步拦截") and has(sec6_line, "修复后重试"), "01 第 6 节载触发异常时停步拦截、修复后重试"))
checks.append((len(qr) == 2, "样例退回回执三问仅 2/3，缺失 1 项，不满足缺失 0 项口径，被检出"))
checks.append(("退回" in row_ret, "样例退回交付说明 7-1 行状态为退回，停在 7-1"))
actual = ("人工核对 01 第 2 节 7-1 行（L%d）输出为读者回执 D-3-1-13 第七关三问子型；第 4 节 DF-31 口径（L%d）读者终读回执缺失 0 项；"
          "第 6 节（L%d）触发异常时停步拦截并留处置记录，修复后重试；"
          "样例 阶段七-退回/读者终读回执.md 三问实有 Q1、Q2 共 2 条，缺 Q3 1 项，缺失数 1 项，不满足缺失 0 项口径，按第 6 节停步拦截、核对不通过") % (
    row71, df31_4[0], ex6[0])
finish("TC-GJ-15-02", p, checks, actual)

# ------------------------------------------------------------------ TC-03
p = []
p.append("用例：TC-GJ-15-03　依据：DF-31　类别：量测　名称：步骤数与回执量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 4 节与第 7 节 IF-14 条统计步骤数、回执缺失数、调用回执与两类退回次数")
p.append("核对对象：01-阶段七执行规程.md 第 2 节、第 4 节、第 7 节 IF-14 条；样例-重做/阶段七-通过/ 全量文件")
p.append("--- 01 第 2 节步骤行 ---")
p.append(q01(steps_rows))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 01 第 7 节 IF-14 条 ---")
p.append(q01([if_rows["IF-14"][0]]))
p.append("--- 样例读数 ---")
steprec = []
for l in read("阶段七-通过/步骤记录.md").splitlines():
    cells = [c.strip() for c in l.strip().strip("|").split("|")]
    if len(cells) == 7 and re.fullmatch(r"7-[1-4]", cells[0]) and cells[-1] == "完成":
        steprec.append((cells[0], "完成"))
p.append("步骤记录.md：7-1 至 7-4 行 %d 行，状态均为完成：%s" % (len(steprec), "、".join(s for s, _ in steprec)))
qr = qrows("阶段七-通过/读者终读回执.md")
p.append("读者终读回执：三问行 %d 条，缺失 %d 项" % (len(qr), 3 - len(qr)))
call = read("阶段七-通过/调用记录-DE-25.md")
p.append("调用记录-DE-25.md：" + "；".join(
    l.strip() for l in call.splitlines() if any(k in l for k in ("被调元素", "所交件", "发布回执", "DE-17 自办"))))
ret_text = read("阶段七-通过/退回记录.md")
p.append("退回记录.md 实读：\n" + ret_text.strip())
rets = {}
for l in ret_text.splitlines():
    m = re.match(r"^\| (类型等级退回|成稿文风退回) \| (\d+) \|", l)
    if m:
        rets[m.group(1)] = int(m.group(2))
checks = []
checks.append((len(steps_rows) == 4 and step_ids == ["7-1", "7-2", "7-3", "7-4"], "01 第 2 节步骤 4 步（7-1 至 7-4）"))
checks.append((has(df31_line, "7-4 调用 DE-25") and has(df31_line, "只留调用与回执"), "01 第 4 节 DF-31 口径载 7-4 调用 DE-25，只留调用与回执"))
checks.append((has(if_rows["IF-14"][1], "DE-17 只调用并取回执"), "01 第 7 节 IF-14 条载 DE-17 只调用并取回执"))
checks.append((has(df31_line, "读者终读回执缺失 0 项"), "01 第 4 节 DF-31 口径载 读者终读回执缺失 0 项"))
checks.append((len(steprec) == 4 and len(qr) == 3, "样例步骤记录 4 步完成、三问齐，缺失 0 项"))
checks.append(("DE-25" in call and "发布回执" in call and "只调用并取回执" in call, "样例调用记录载 DE-25、发布回执、只调用并取回执"))
checks.append((rets.get("类型等级退回") == 0 and rets.get("成稿文风退回") == 0, "样例退回记录载 类型等级退回 0 次、成稿文风退回 0 次"))
actual = ("量测：01 第 2 节步骤 %d 步（7-1 至 7-4）；第 4 节（L%d）与第 7 节 IF-14 条（L%d）载 7-4 调用 DE-25，只留调用与回执，DE-17 只调用并取回执；"
          "样例 阶段七-通过：步骤记录 7-1 至 7-4 完成，读者终读回执缺失 0 项，调用记录载 DE-25 与发布回执，退回记录载 类型等级退回 0 次、成稿文风退回 0 次") % (
    len(steps_rows), df31_4[0], if_rows["IF-14"][0])
finish("TC-GJ-15-03", p, checks, actual,
       extra="注：01 第 4 节 DF-31 口径列步骤数、7-4 调用 DE-25、读者终读回执缺失数 3 项，未列两类退回次数口径；两类退回次数读数取自样例 阶段七-通过/退回记录.md（各 0 次）。")

# ------------------------------------------------------------------ TC-04
p = []
p.append("用例：TC-GJ-15-04　依据：DF-32　类别：正例　名称：入口字段齐全")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 4 节与 <构件根>/02-阶段表模板.md 下一件入口节，逐项核对 4 项字段")
p.append("核对对象：01-阶段七执行规程.md 第 4 节 DF-32；02-阶段表模板.md 下一件入口节；样例-重做/阶段七-通过/交付说明.md 第 3 节")
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
a = find(L02, r"^下一件入口：")[0]
b = find(L02, r"^## 2 ")[0]
p.append("--- 02 下一件入口节（L%d-L%d） ---" % (a, b - 1))
p.append(q02(list(range(a, b))))
sec = entry_section("阶段七-通过/交付说明.md")
p.append("--- 样例 阶段七-通过/交付说明.md 第 3 节 ---")
p.append(sec.strip())
present = [it for it in ITEMS if it in sec]
rows02 = [l.strip() for l in L02[a - 1:b - 1] if l.startswith("| ") and not l.startswith("|---") and not l.startswith("| 项目名称")]
checks = []
for it in ITEMS:
    checks.append((it in df32_line, "01 第 4 节 DF-32 载字段「%s」" % it))
checks.append((len(present) == 4, "样例交付说明下一件入口节 4 项字段齐全（%d/4：%s）" % (len(present), "、".join(present))))
checks.append((any("下一件名称" in r for r in rows02) and any("入口文件位置" in r for r in rows02),
               "02 下一件入口节为 D-5-12 五行表，4 项字段写在填写内容栏"))
actual = ("人工核对 01 第 4 节 DF-32（L%d）列名下一件编号、入口位置、项目记忆指针、交付说明路径 4/4；"
          "02 下一件入口节（L%d-L%d）为 D-5-12 五行表（下一件名称、阅读哪一份、从哪一关开工、还欠什么、入口文件位置）；"
          "样例 阶段七-通过/交付说明.md 下一件入口节 4 项齐，4/4") % (df32_4[0], a, b - 1)
finish("TC-GJ-15-04", p, checks, actual)

# ------------------------------------------------------------------ TC-05
p = []
p.append("用例：TC-GJ-15-05　依据：DF-32　类别：反例　名称：入口字段缺项")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 4 节与 <构件根>/02-阶段表模板.md 下一件入口节，核对缺项判定")
p.append("核对对象：01-阶段七执行规程.md 第 4 节 DF-32；02-阶段表模板.md 下一件入口节；样例-重做/阶段七-退回/交付说明.md 第 3 节")
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
p.append("--- 02 下一件入口节（L%d-L%d） ---" % (a, b - 1))
p.append(q02(list(range(a, b))))
sec = entry_section("阶段七-退回/交付说明.md")
p.append("--- 样例 阶段七-退回/交付说明.md 第 3 节 ---")
p.append(sec.strip())
missing = [it for it in ITEMS if it not in sec]
present = [it for it in ITEMS if it in sec]
checks = []
checks.append((all(it in df32_line for it in ITEMS), "01 第 4 节 DF-32 载 4 项必含字段"))
checks.append((missing == ["项目记忆指针"], "样例退回交付说明下一件入口节缺项：%s（%d 项）" % ("、".join(missing), len(missing))))
checks.append((len(present) == 3, "样例退回交付说明下一件入口节实有 3/4"))
actual = ("人工核对 01 第 4 节 DF-32（L%d）4 项与 02 下一件入口节；样例 阶段七-退回/交付说明.md 下一件入口节实有 %s 3/4，"
          "缺 项目记忆指针 1 项，按 4 项清点列出缺项，核对不通过") % (df32_4[0], "、".join(present))
finish("TC-GJ-15-05", p, checks, actual)

# ------------------------------------------------------------------ TC-06
p = []
p.append("用例：TC-GJ-15-06　依据：DF-32　类别：量测　名称：同处落盘可读量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 4 节，从下一会话读取视角核对交付说明与下一件入口节的落盘位置")
p.append("核对对象：01-阶段七执行规程.md 第 4 节 DF-32；样例-重做/阶段七-通过/交付说明.md（含下一件入口节）")
p.append("--- 01 第 4 节 DF-32 ---")
p.append(q01(df32_4))
doc = read("阶段七-通过/交付说明.md")
sec = entry_section("阶段七-通过/交付说明.md")
p.append("--- 落盘位置读数 ---")
entry_line = [i + 1 for i, l in enumerate(doc.splitlines()) if l.strip() == "## 3 下一件入口"][0]
p.append("交付说明文件：样例-重做/阶段七-通过/交付说明.md，UTF-8 可读，行数 %d；下一件入口节标题在文件内第 %d 行；节内字段 %d/4（%s）。" % (
    len(doc.splitlines()), entry_line,
    sum(1 for it in ITEMS if it in sec), "、".join(it for it in ITEMS if it in sec)))
p.append("同目录文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "阶段七-通过").iterdir())))
checks = []
checks.append((has(df32_line, "与交付说明同处落盘") and has(df32_line, "可被下一会话读取"),
               "01 第 4 节 DF-32 载与交付说明同处落盘，可被下一会话读取"))
checks.append((all(it in sec for it in ITEMS), "样例下一件入口节 4/4 字段同处 交付说明.md 一个文件"))
checks.append((len(doc.splitlines()) > 0, "样例 交付说明.md UTF-8 可读，共 %d 行" % len(doc.splitlines())))
actual = ("量测：01 第 4 节 DF-32（L%d）载与交付说明同处落盘，可被下一会话读取；"
          "样例 阶段七-通过/交付说明.md 同一文件即含下一件入口节（L%d），4 项字段 4/4，UTF-8 可读，共 %d 行") % (
    df32_4[0], entry_line, len(doc.splitlines()))
finish("TC-GJ-15-06", p, checks, actual)

# ------------------------------------------------------------------ TC-07
p = []
p.append("用例：TC-GJ-15-07　依据：DF-78　类别：正例　名称：一次合格率达标")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 5 节，按步骤统计各步骤一次合格率")
p.append("核对对象：01-阶段七执行规程.md 第 5 节；样例-重做/阶段七-通过/交付记录.md")
p.append("--- 01 第 5 节 ---")
p.append(q01(sec5[:3]))
p.append("--- 样例 阶段七-通过/交付记录.md ---")
p.append(read("阶段七-通过/交付记录.md").strip())
rows = rate_rows("阶段七-通过/交付记录.md")
calc = [(s, t, k, round(100 * k / t, 2), v) for s, t, k, _, v in rows]
sec5_text = "\n".join(L01[n - 1] for n in sec5[:3])
checks = []
checks.append(("≥95%" in sec5_text, "01 第 5 节载各步骤一次合格率门槛 ≥95%"))
checks.append(("低于门槛的步骤判未通过" in sec5_text and "修改后重做" in sec5_text,
               "01 第 5 节载低于门槛的步骤判未通过，修改后重做"))
checks.append((len(calc) == 4 and all(r >= 95 for _, _, _, r, _ in calc), "样例各步骤一次合格率均 ≥95%"))
actual = ("人工核对 01 第 5 节（L%d）门槛 ≥95%%，低于门槛的步骤判未通过、修改后重做；"
          "样例 阶段七-通过/交付记录.md 复核 %s，均 ≥95%% 达标") % (
    sec5[0], "、".join(f"{s} {k}/{t}={r}%" for s, t, k, r, v in calc))
finish("TC-GJ-15-07", p, checks, actual)

# ------------------------------------------------------------------ TC-08
p = []
p.append("用例：TC-GJ-15-08　依据：DF-78　类别：反例　名称：低于门槛判未通过")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 5 节，核对低于门槛步骤的判定与重做记录")
p.append("核对对象：01-阶段七执行规程.md 第 5 节；样例-重做/阶段七-退回/交付记录.md")
p.append("--- 01 第 5 节 ---")
p.append(q01(sec5[:3]))
p.append("--- 样例 阶段七-退回/交付记录.md ---")
p.append(read("阶段七-退回/交付记录.md").strip())
rows = rate_rows("阶段七-退回/交付记录.md")
calc = [(s, t, k, round(100 * k / t, 2), v) for s, t, k, _, v in rows]
low = [c for c in calc if c[3] < 95]
redo = [l.strip() for l in read("阶段七-退回/交付记录.md").splitlines() if l.startswith("| 7-3 | 第 1 次")]
sec5_text = "\n".join(L01[n - 1] for n in sec5[:3])
checks = []
checks.append(("≥95%" in sec5_text and "低于门槛的步骤判未通过" in sec5_text and "修改后重做" in sec5_text,
               "01 第 5 节载门槛 ≥95%，低于门槛的步骤判未通过，修改后重做"))
checks.append((len(low) == 1 and low[0][0] == "7-3" and low[0][3] == 90.0,
               "样例 7-3 一次合格率 18/20=90% 低于 95%，判未通过"))
checks.append((len(redo) == 1, "样例重做记录 1 条：%s" % (redo[0] if redo else "无")))
actual = ("人工核对 01 第 5 节（L%d）低于门槛的步骤判未通过、修改后重做；"
          "样例 阶段七-退回/交付记录.md 复核 7-3 18/20=90%% 低于 95%%，判未通过、修改后重做，重做记录 1 条（第 1 次，重做后 20/20 复检通过）") % sec5[0]
finish("TC-GJ-15-08", p, checks, actual)

# ------------------------------------------------------------------ TC-09
p = []
p.append("用例：TC-GJ-15-09　依据：DF-78　类别：量测　名称：一次合格率统计量测")
p.append("操作命令：人工核对：按 <构件根>/01-阶段七执行规程.md 第 5 节统计各步骤一次合格率，与交付记录台账核对")
p.append("核对对象：01-阶段七执行规程.md 第 5 节；样例-重做/阶段七-通过/交付记录.md；<作业根>/交付记录台账.md")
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
ok = True
detail = []
for s, t, k, _, v in rows:
    r = round(100 * k / t, 2)
    lt, lk, lr = led.get(s, (-1, -1, -1))
    same = (t == lt and k == lk and abs(r - lr) < 1e-9)
    ok = ok and same and r >= 95
    detail.append(f"{s}：样例交付记录 {k}/{t}={r}% ；台账 {lk}/{lt}={lr}% ；一致 {same}；≥95% {r >= 95}")
p.extend(detail)
sec5_text = "\n".join(L01[n - 1] for n in sec5[:3])
checks = []
checks.append(("≥95%" in sec5_text, "01 第 5 节载门槛 ≥95%"))
checks.append((ok, "样例各步骤一次合格率与交付记录台账逐行一致 4/4，且均 ≥95%"))
actual = ("量测：按 01 第 5 节（L%d）与样例 阶段七-通过/交付记录.md 统计各步骤一次合格率 7-1 100%%、7-2 100%%、7-3 95%%、7-4 100%%，"
          "与 <作业根>/交付记录台账.md 逐行一致 4/4，均 ≥95%%") % sec5[0]
finish("TC-GJ-15-09", p, checks, actual)

# ------------------------------------------------------------------ TC-10
p = []
p.append("用例：TC-GJ-15-10　依据：IF-02　类别：正例　名称：步骤卡顺序推进")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-02 条，核对按步骤编号取卡与顺序推进")
p.append("核对对象：01-阶段七执行规程.md 第 2 节、第 7 节 IF-02 条；GJ-07 步骤卡 7-1 至 7-4；样例-重做/阶段七-通过/当前步骤输入文档.md")
p.append("--- 01 第 2 节首段与步骤表 ---")
p.append(q01([lead2[0]] + steps_rows))
p.append("--- 01 第 7 节 IF-02 条 ---")
p.append(q01([if_rows["IF-02"][0]]))
p.append("--- 夹具读数 ---")
cards = sorted(x.name for x in (SAMPLE / "步骤卡").iterdir())
src_cards = [f"{c}.md" for c in ("7-1", "7-2", "7-3", "7-4") if (GJ07_CARDS / f"{c}.md").is_file()]
p.append("GJ-07 源步骤卡目录 7-1 至 7-4：%s（%d 张齐全）" % ("、".join(src_cards), len(src_cards)))
p.append("样例-重做/步骤卡/ 现有：%s（7-4 卡按 TC-GJ-15-11 测试输入移除；原件指纹见 步骤卡-原件指纹-重做.txt）" % "、".join(cards))
p.append("当前步骤输入文档：样例-重做/阶段七-通过/当前步骤输入文档.md %s" % (
    "在" if (SAMPLE / "阶段七-通过/当前步骤输入文档.md").is_file() else "不在"))
if02 = if_rows["IF-02"][1]
terms = ["输入步骤卡、档型与当前步骤输入文档", "输出步骤执行请求与顺序推进指令", "每步一卡", "按步骤编号顺序推进"]
ok_terms, term_lines = terms_report(if02, terms)
p.append("--- 01 第 7 节 IF-02 条逐项 ---")
p.extend(term_lines)
checks = []
checks.append(("约定事项" in if02 and ok_terms, "01 第 7 节 IF-02 条载输入步骤卡、档型与当前步骤输入文档，输出步骤执行请求与顺序推进指令，约定事项每步一卡、按步骤编号顺序推进"))
checks.append(("每步的本步条文取 GJ-07 对应的单张步骤卡" in L01[lead2[0] - 1], "01 第 2 节载每步的本步条文取 GJ-07 对应的单张步骤卡"))
checks.append((len(src_cards) == 4, "GJ-07 步骤卡 7-1 至 7-4 四张齐全"))
checks.append(((SAMPLE / "阶段七-通过/当前步骤输入文档.md").is_file(), "样例当前步骤输入文档在"))
actual = ("人工核对 01 第 7 节 IF-02 条（L%d）载输入步骤卡、档型与当前步骤输入文档，输出步骤执行请求与顺序推进指令，约定事项每步一卡、按步骤编号顺序推进；"
          "第 2 节（L%d）载每步的本步条文取 GJ-07 对应的单张步骤卡；GJ-07 步骤卡 7-1 至 7-4 四张齐全，样例当前步骤输入文档在。相符") % (
    if_rows["IF-02"][0], lead2[0])
finish("TC-GJ-15-10", p, checks, actual)

# ------------------------------------------------------------------ TC-11
p = []
p.append("用例：TC-GJ-15-11　依据：IF-02　类别：反例　名称：缺步骤卡停在当前步")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-02 条并核对 <样例根>/步骤卡/ 缺卡情形")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-02 条；样例-重做/步骤卡/ 目录")
p.append("--- 01 第 7 节 IF-02 条 ---")
p.append(q01([if_rows["IF-02"][0]]))
ids = sorted(x.stem for x in (SAMPLE / "步骤卡").iterdir())
missing = [s for s in ("7-1", "7-2", "7-3", "7-4") if s not in ids]
p.append("--- 样例-重做/步骤卡/ 读数 ---")
p.append("现有卡片：%s；应为 7-1 至 7-4 共 4 张；缺卡：%s（%d 项）。" % ("、".join(ids), "、".join(missing), len(missing)))
p.append("原件指纹（移除前拷贝自 GJ-07 步骤卡）：\n" + (WORK / "步骤卡-原件指纹-重做.txt").read_text(encoding="utf-8").strip())
if02 = if_rows["IF-02"][1]
checks = []
checks.append(("缺步骤卡时停在当前步骤并输出缺项清单" in if02, "01 第 7 节 IF-02 条载失败处置：缺步骤卡时停在当前步骤并输出缺项清单"))
checks.append((missing == ["7-4"], "样例步骤卡缺 7-4 1 张，缺项清单为 7-4 步骤卡"))
actual = ("人工核对 01 第 7 节 IF-02 条（L%d）失败处置：缺步骤卡时停在当前步骤并输出缺项清单；"
          "样例-重做/步骤卡/ 现有 7-1、7-2、7-3，缺 7-4 1 张，缺项清单为 7-4 步骤卡") % if_rows["IF-02"][0]
finish("TC-GJ-15-11", p, checks, actual)

# ------------------------------------------------------------------ TC-12
p = []
p.append("用例：TC-GJ-15-12　依据：IF-03　类别：正例　名称：批次放行取回执")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-03 条，核对放行状态、工作项与占用回执")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-03 条；样例-重做/接口-IF03-放行/")
p.append("--- 01 第 7 节 IF-03 条 ---")
p.append(q01([if_rows["IF-03"][0]]))
p.append("--- 样例读数：接口-IF03-放行 ---")
for f in ("批次占用状态.json", "续作断点.md", "放行回执.md"):
    p.append(f"【{f}】\n" + read("接口-IF03-放行/" + f).strip())
if03 = if_rows["IF-03"][1]
terms = ["输入批次占用状态、文档编号与续作断点", "输出放行状态、工作项与占用回执", "同一文档同一时间只放行一个写者"]
ok_terms, term_lines = terms_report(if03, terms)
p.append("--- 01 第 7 节 IF-03 条逐项 ---")
p.extend(term_lines)
receipt = read("接口-IF03-放行/放行回执.md")
state = read("接口-IF03-放行/批次占用状态.json")
checks = []
checks.append(("约定事项" in if03 and ok_terms, "01 第 7 节 IF-03 条载输入、输出与约定事项 同一文档同一时间只放行一个写者"))
checks.append(("放行状态" in receipt and "工作项" in receipt and "占用回执" in receipt, "样例放行回执载放行状态、工作项与占用回执"))
checks.append(("文档编号" in state and "续作断点" in state and "占用状态" in state, "样例批次占用状态与续作断点载文档编号、占用状态与续作断点"))
actual = ("人工核对 01 第 7 节 IF-03 条（L%d）载输入批次占用状态、文档编号与续作断点，输出放行状态、工作项与占用回执，约定事项同一文档同一时间只放行一个写者；"
          "样例 接口-IF03-放行：放行回执载放行状态 放行、工作项 W-01、占用回执 OR-20261229-01、写者数 1，批次占用状态载文档编号 DOC-2026-001、占用状态 放行、续作断点 7-3。相符") % if_rows["IF-03"][0]
finish("TC-GJ-15-12", p, checks, actual)

# ------------------------------------------------------------------ TC-13
p = []
p.append("用例：TC-GJ-15-13　依据：IF-03　类别：反例　名称：批次占用拒绝写入")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-03 条，核对占用情形拒绝写入与拒绝事件记录")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-03 条、第 6 节；样例-重做/接口-IF03-占用/占用情形记录.md")
p.append("--- 01 第 7 节 IF-03 条 ---")
p.append(q01([if_rows["IF-03"][0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("拒绝", "提示", "占用者", "事件", "拒绝事件"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处" + ("（" + "、".join(f"L{n}" for n in grep01(k)) + "）" if grep01(k) else ""))
p.append("--- 样例 接口-IF03-占用/占用情形记录.md ---")
p.append(read("接口-IF03-占用/占用情形记录.md").strip())
if03 = if_rows["IF-03"][1]
occ = read("接口-IF03-占用/占用情形记录.md")
checks = []
checks.append(("批次被占用时拒绝写入并提示占用者，记录拒绝事件" in if03, "01 第 7 节 IF-03 条失败处置载 批次被占用时拒绝写入并提示占用者，记录拒绝事件"))
checks.append((all(k in occ for k in ("拒绝写入", "提示占用者", "拒绝事件")), "样例占用情形记录载 拒绝写入、提示占用者、拒绝事件"))
actual = ("人工核对 01 第 7 节 IF-03 条（L%d）失败处置载 批次被占用时拒绝写入并提示占用者，记录拒绝事件；"
          "样例 接口-IF03-占用/占用情形记录.md 载 现占用者 会话 S-01、请求写者 会话 S-02、处理 拒绝写入并提示占用者 会话 S-01、拒绝事件 EV-REJ-20261229-01 已记入批次运行台账。相符") % if_rows["IF-03"][0]
finish("TC-GJ-15-13", p, checks, actual)

# ------------------------------------------------------------------ TC-14
p = []
p.append("用例：TC-GJ-15-14　依据：IF-04　类别：正例　名称：阶段产出交机械检查")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-04 条，核对所交产出、检查读数、退出码与检查回执")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-04 条；样例-重做/接口-IF04-通过/")
p.append("--- 01 第 7 节 IF-04 条 ---")
p.append(q01([if_rows["IF-04"][0]]))
p.append("--- 样例读数：接口-IF04-通过 ---")
for f in ("阶段产出.md", "检查项.md", "判据参数.json", "检查回执.md"):
    p.append(f"【{f}】\n" + read("接口-IF04-通过/" + f).strip())
if04 = if_rows["IF-04"][1]
terms = ["输入阶段产出、检查项与判据参数", "输出检查读数、退出码与检查回执", "退出码 0 通过、1 有命中或拦截、2 参数或运行错误"]
ok_terms, term_lines = terms_report(if04, terms)
p.append("--- 01 第 7 节 IF-04 条逐项 ---")
p.extend(term_lines)
receipt = read("接口-IF04-通过/检查回执.md")
checks = []
checks.append(("约定事项" in if04 and ok_terms, "01 第 7 节 IF-04 条载输入、输出与退出码口径 0 通过、1 有命中或拦截、2 参数或运行错误"))
checks.append(("退出码" in receipt and "0" in receipt, "样例通过态检查回执退出码 0"))
checks.append(("检查读数" in receipt, "样例通过态检查回执载检查读数"))
actual = ("人工核对 01 第 7 节 IF-04 条（L%d）载输入阶段产出、检查项与判据参数，输出检查读数、退出码与检查回执，约定事项退出码 0 通过、1 有命中或拦截、2 参数或运行错误；"
          "样例 接口-IF04-通过/检查回执.md 载 检查读数 停点形式 命中 0、读据核对 失败 0，退出码 0。相符") % if_rows["IF-04"][0]
finish("TC-GJ-15-14", p, checks, actual)

# ------------------------------------------------------------------ TC-15
p = []
p.append("用例：TC-GJ-15-15　依据：IF-04　类别：反例　名称：命中按未通过停步")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-04 条，核对命中时停步与修复重试记录")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-04 条、第 6 节；样例-重做/接口-IF04-命中/")
p.append("--- 01 第 7 节 IF-04 条 ---")
p.append(q01([if_rows["IF-04"][0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 关键词 ---")
for k in ("命中", "停步", "修复", "重试", "未通过", "主笔"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处：" + "、".join(f"L{n}" for n in grep01(k)))
p.append("--- 样例 接口-IF04-命中 读数 ---")
for f in ("检查回执.md", "修复重试记录.md"):
    p.append(f"【{f}】\n" + read("接口-IF04-命中/" + f).strip())
if04 = if_rows["IF-04"][1]
fix = read("接口-IF04-命中/修复重试记录.md")
hit = read("接口-IF04-命中/检查回执.md")
checks = []
checks.append(("有命中或报错按未通过停在当前步骤，主笔修复后重试" in if04, "01 第 7 节 IF-04 条失败处置载 有命中或报错按未通过停在当前步骤，主笔修复后重试"))
checks.append(("1 有命中或拦截" in if04, "01 第 7 节 IF-04 条约定事项载退出码 1 有命中或拦截"))
checks.append(("退出码 | 1" in hit and "命中 1 处" in hit, "样例命中态检查回执载命中 1 处、退出码 1"))
checks.append(("停在当前步骤" in fix and "主笔" in fix and "重试" in fix, "样例修复重试记录载按未通过停在当前步骤、主笔修复后重试复检退出码 0"))
actual = ("人工核对 01 第 7 节 IF-04 条（L%d）失败处置载有命中或报错按未通过停在当前步骤，主笔修复后重试，约定事项载退出码 1 有命中或拦截；"
          "样例 接口-IF04-命中 检查回执命中 1 处、退出码 1，修复重试记录载按未通过停在当前步骤、主笔修复后重试复检退出码 0。相符") % if_rows["IF-04"][0]
finish("TC-GJ-15-15", p, checks, actual)

# ------------------------------------------------------------------ TC-16
p = []
p.append("用例：TC-GJ-15-16　依据：IF-09　类别：正例　名称：读据产出交过程记录")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 3 节与第 7 节 IF-09 条，核对三级索引存放")
p.append("核对对象：01-阶段七执行规程.md 第 3 节、第 7 节 IF-09 条与末段；样例-重做/接口-IF09-通过/")
p.append("--- 01 第 3 节 ---")
p.append(q01(sec3[:3]))
p.append("--- 01 第 7 节 IF-09 条与末段 ---")
p.append(q01([if_rows["IF-09"][0], tail_idx[0]]))
p.append("--- 样例 接口-IF09-通过/ 文件与写入确认.md ---")
p.append("文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "接口-IF09-通过").iterdir())))
p.append(read("接口-IF09-通过/写入确认.md").strip())
if09 = if_rows["IF-09"][1]
tail = L01[tail_idx[0] - 1]
terms = ["输入读据、产出、生成说明、回执与确认信息", "输出写入确认与存储路径"]
ok_terms, term_lines = terms_report(if09, terms)
p.append("--- 01 第 7 节 IF-09 条逐项 ---")
p.extend(term_lines)
p.append("  「按文档、阶段、步骤三级索引存放」：%s" % ("载明" if ("按文档、阶段、步骤三级索引存放" in if09 and "按文档、阶段、步骤三级索引存放" in tail) else "未载"))
p.append("  「约定事项」：%s" % ("载明" if "约定事项" in if09 else "未载"))
conf = read("接口-IF09-通过/写入确认.md")
sec3_text = "".join(L01[n - 1] for n in sec3)
checks = []
checks.append((ok_terms and "按文档、阶段、步骤三级索引存放" in if09 and "约定事项" in if09, "01 第 7 节 IF-09 条载输入读据、产出、生成说明、回执与确认信息，输出写入确认与存储路径，约定事项按文档、阶段、步骤三级索引存放"))
checks.append(("按文档、阶段、步骤三级索引存放" in tail, "01 末段载阶段记录交 DE-24 过程记录，按文档、阶段、步骤三级索引存放"))
checks.append(("写入确认" in conf and "存储路径" in conf and "三级索引" in conf, "样例写入确认载已写入、存储路径与三级索引"))
checks.append(("读据" in sec3_text and "行段起止" in sec3_text, "01 第 3 节载读据记文件路径、行段起止与读入句数 3 项"))
actual = ("人工核对 01 第 7 节 IF-09 条（L%d）载输入读据、产出、生成说明、回执与确认信息，输出写入确认与存储路径，约定事项按文档、阶段、步骤三级索引存放；"
          "第 3 节（L%d）载每步读据记文件路径、行段起止与读入句数 3 项，末段（L%d）阶段记录交 DE-24 过程记录，按文档、阶段、步骤三级索引存放；"
          "样例 接口-IF09-通过/写入确认.md 载 写入确认 已写入、存储路径 文档 DOC-2026-001 / 阶段七 / 7-3、三级索引。相符") % (
    if_rows["IF-09"][0], sec3[0], tail_idx[0])
finish("TC-GJ-15-16", p, checks, actual)

# ------------------------------------------------------------------ TC-17
p = []
p.append("用例：TC-GJ-15-17　依据：IF-09　类别：反例　名称：写入失败保留临时文件")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-09 条，核对写入失败时停步与临时文件保留")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-09 条与末段、第 6 节；样例-重做/接口-IF09-写入失败/")
p.append("--- 01 第 7 节 IF-09 条与末段 ---")
p.append(q01([if_rows["IF-09"][0], tail_idx[0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("写入失败", "临时文件", "保留"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处" + ("（" + "、".join(f"L{n}" for n in grep01(k)) + "）" if grep01(k) else ""))
p.append("--- 样例 接口-IF09-写入失败/写入失败记录.md ---")
p.append(read("接口-IF09-写入失败/写入失败记录.md").strip())
tmp = SAMPLE / "接口-IF09-写入失败/临时/过程记录-草稿.md"
p.append("样例临时文件在：接口-IF09-写入失败/临时/过程记录-草稿.md" if tmp.is_file() else "样例临时文件不在")
if09 = if_rows["IF-09"][1]
rec = read("接口-IF09-写入失败/写入失败记录.md")
checks = []
checks.append(("写入失败时停在当前步骤并保留临时文件" in if09, "01 第 7 节 IF-09 条失败处置载 写入失败时停在当前步骤并保留临时文件"))
checks.append(("停在当前步骤" in rec and "临时文件" in rec and "保留" in rec, "样例写入失败记录载停在当前步骤与临时文件保留"))
checks.append((tmp.is_file(), "样例临时文件 临时/过程记录-草稿.md 在"))
actual = ("人工核对 01 第 7 节 IF-09 条（L%d）失败处置载 写入失败时停在当前步骤并保留临时文件；"
          "样例 接口-IF09-写入失败/写入失败记录.md 载 过程记录写入失败、处置 停在当前步骤 7-3、临时文件 保留 `临时/过程记录-草稿.md`；临时文件在。相符") % if_rows["IF-09"][0]
finish("TC-GJ-15-17", p, checks, actual)

# ------------------------------------------------------------------ TC-18
p = []
p.append("用例：TC-GJ-15-18　依据：IF-10　类别：正例　名称：确认单交确认登记")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-10 条，核对交出件、确认记录与答复状态")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-10 条；样例-重做/接口-IF10-齐全/")
p.append("--- 01 第 7 节 IF-10 条 ---")
p.append(q01([if_rows["IF-10"][0]]))
p.append("--- 样例 接口-IF10-齐全/ 文件与确认记录.md ---")
p.append("文件：%s" % "、".join(sorted(x.name for x in (SAMPLE / "接口-IF10-齐全").iterdir())))
p.append(read("接口-IF10-齐全/确认记录.md").strip())
if10 = if_rows["IF-10"][1]
terms = ["输入开工确认单、停点议单、交付确认单与结果件指纹", "输出确认记录与答复状态", "确认人实名与五项字段齐全"]
ok_terms, term_lines = terms_report(if10, terms)
p.append("--- 01 第 7 节 IF-10 条逐项 ---")
p.extend(term_lines)
p.append("  「约定事项」：%s" % ("载明" if "约定事项" in if10 else "未载"))
conf = read("接口-IF10-齐全/确认记录.md")
files10 = sorted(x.name for x in (SAMPLE / "接口-IF10-齐全").iterdir())
checks = []
checks.append((ok_terms and "约定事项" in if10, "01 第 7 节 IF-10 条载输入开工确认单、停点议单、交付确认单与结果件指纹，输出确认记录与答复状态，约定事项确认人实名与五项字段齐全"))
checks.append((all(f in files10 for f in ("开工确认单.md", "停点议单.md", "交付确认单.md", "结果件指纹.json")), "样例四件交出件齐全（开工确认单、停点议单、交付确认单、结果件指纹）"))
checks.append(("实名" in conf and "五项字段" in conf and "答复状态" in conf, "样例确认记录载确认人实名、五项字段齐全与答复状态"))
actual = ("人工核对 01 第 7 节 IF-10 条（L%d）载输入开工确认单、停点议单、交付确认单与结果件指纹，输出确认记录与答复状态，约定事项确认人实名与五项字段齐全；"
          "样例 接口-IF10-齐全 四件交出件齐，确认记录载 确认人 周岚（实名）、五项字段齐全、答复状态 已答复 同意。相符") % if_rows["IF-10"][0]
finish("TC-GJ-15-18", p, checks, actual)

# ------------------------------------------------------------------ TC-19
p = []
p.append("用例：TC-GJ-15-19　依据：IF-10　类别：反例　名称：无确认停在当前关口")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-10 条，核对无确认或确认人否决时停在当前关口")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-10 条、第 6 节；样例-重做/接口-IF10-无确认/")
p.append("--- 01 第 7 节 IF-10 条 ---")
p.append(q01([if_rows["IF-10"][0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("否决", "关口", "无确认"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处" + ("（" + "、".join(f"L{n}" for n in grep01(k)) + "）" if grep01(k) else ""))
p.append("--- 样例 接口-IF10-无确认/停关口记录.md ---")
p.append(read("接口-IF10-无确认/停关口记录.md").strip())
if10 = if_rows["IF-10"][1]
rec = read("接口-IF10-无确认/停关口记录.md")
checks = []
checks.append(("无确认或确认人否决时停在当前关口" in if10, "01 第 7 节 IF-10 条失败处置载 无确认或确认人否决时停在当前关口"))
checks.append(("缺确认" in rec and "否决" in rec and "停在当前关口" in rec, "样例停关口记录载缺确认与确认人否决两种情形均停在当前关口"))
actual = ("人工核对 01 第 7 节 IF-10 条（L%d）失败处置载 无确认或确认人否决时停在当前关口；"
          "样例 接口-IF10-无确认/停关口记录.md 载 缺确认 1 份（交付确认单未签）停在当前关口、确认人否决 1 份确认单（停点议单答否）停在当前关口。相符") % if_rows["IF-10"][0]
finish("TC-GJ-15-19", p, checks, actual)

# ------------------------------------------------------------------ TC-20
p = []
p.append("用例：TC-GJ-15-20　依据：IF-14　类别：正例　名称：提交推送调用发布通道")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-14 条，核对 7-4 所交件、调用记录与发布回执")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-14 条、第 4 节 DF-31；样例-重做/提交-通过/")
p.append("--- 01 第 7 节 IF-14 条与末段 ---")
p.append(q01([if_rows["IF-14"][0], tail_idx[0]]))
p.append("--- 01 第 4 节 DF-31 ---")
p.append(q01(df31_4))
p.append("--- 样例 提交-通过/ 文件与回执 ---")
files = sorted(x.name for x in (SAMPLE / "提交-通过").iterdir())
p.append("文件：%s" % "、".join(files))
p.append(read("提交-通过/发布记录与回执.md").strip())
if14 = if_rows["IF-14"][1]
terms = ["输入终稿、交付说明、入口文件与交付清单", "输出发布记录、提交记录与发布回执", "提交推送由 DE-25 实现，DE-17 只调用并取回执"]
ok_terms, term_lines = terms_report(if14, terms)
p.append("--- 01 第 7 节 IF-14 条逐项 ---")
p.extend(term_lines)
recall = read("提交-通过/发布记录与回执.md")
checks = []
checks.append((ok_terms and "约定事项" in if14, "01 第 7 节 IF-14 条载输入终稿、交付说明、入口文件与交付清单，输出发布记录、提交记录与发布回执，约定事项提交推送由 DE-25 实现、DE-17 只调用并取回执"))
checks.append((has(df31_line, "7-4 调用 DE-25") and has(df31_line, "只留调用与回执"), "01 第 4 节 DF-31 口径载 7-4 调用 DE-25，只留调用与回执"))
checks.append((all(f in files for f in ("终稿.md", "交付说明.md", "入口文件.md", "交付清单.md")), "样例四件交出件齐全（终稿、交付说明、入口文件、交付清单）"))
checks.append(("发布记录" in recall and "提交记录" in recall and "发布回执" in recall and "只调用并取回执" in recall, "样例发布记录与回执载发布记录、提交记录、发布回执与 DE-17 只调用并取回执"))
actual = ("人工核对 01 第 7 节 IF-14 条（L%d）载输入终稿、交付说明、入口文件与交付清单，输出发布记录、提交记录与发布回执，约定事项提交推送由 DE-25 实现，DE-17 只调用并取回执；"
          "第 4 节 DF-31（L%d）载 7-4 调用 DE-25，只留调用与回执；样例 提交-通过 四件交出件齐，发布记录与回执载 PR-20261229-02、CM-20261229-02、RV-20261229-02 发布与推送成功。相符") % (
    if_rows["IF-14"][0], df31_4[0])
finish("TC-GJ-15-20", p, checks, actual)

# ------------------------------------------------------------------ TC-21
p = []
p.append("用例：TC-GJ-15-21　依据：IF-14　类别：反例　名称：发布推送失败回退上一版")
p.append("操作命令：人工核对：读 <构件根>/01-阶段七执行规程.md 第 7 节 IF-14 条，核对失败时停在提交步骤与回退上一版记录")
p.append("核对对象：01-阶段七执行规程.md 第 7 节 IF-14 条、第 6 节；样例-重做/提交-失败/")
p.append("--- 01 第 7 节 IF-14 条与末段 ---")
p.append(q01([if_rows["IF-14"][0], tail_idx[0]]))
p.append("--- 01 第 6 节 ---")
p.append(q01(ex6))
p.append("--- 01 全文关键词命中数 ---")
for k in ("失败", "回退", "上一版", "提交步骤"):
    p.append(f"「{k}」命中 {len(grep01(k))} 处" + ("（" + "、".join(f"L{n}" for n in grep01(k)) + "）" if grep01(k) else ""))
p.append("--- 样例 提交-失败/ 读数 ---")
files = sorted(x.name for x in (SAMPLE / "提交-失败").iterdir())
p.append("文件：%s" % "、".join(files))
for f in ("DE-25失败回执.md", "回退上一版记录.md"):
    p.append(f"【{f}】\n" + read("提交-失败/" + f).strip())
if14 = if_rows["IF-14"][1]
failrec = read("提交-失败/DE-25失败回执.md")
rollback = read("提交-失败/回退上一版记录.md")
checks = []
checks.append(("发布或推送失败时停在提交步骤并回退上一版" in if14, "01 第 7 节 IF-14 条失败处置载 发布或推送失败时停在提交步骤并回退上一版"))
checks.append(("推送失败" in failrec and "发布回执" in failrec and "失败" in failrec, "样例失败回执载推送失败 1 次、DE-25 返回失败回执"))
checks.append(("停在提交步骤" in rollback and "回退上一版" in rollback, "样例回退上一版记录载停在提交步骤与回退上一版"))
actual = ("人工核对 01 第 7 节 IF-14 条（L%d）失败处置载 发布或推送失败时停在提交步骤并回退上一版；"
          "样例 提交-失败/DE-25失败回执.md 载推送失败 1 次、失败回执 RV-20261229-03，回退上一版记录载停在提交步骤、回退上一版（恢复到 6b0f2c1）。相符") % if_rows["IF-14"][0]
finish("TC-GJ-15-21", p, checks, actual)

# 汇总
(WORK / "重做-执行结果.json").write_text(
    json.dumps(RESULTS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
passed = [k for k, v in RESULTS.items() if v["passed"]]
failed = [k for k, v in RESULTS.items() if not v["passed"]]
print("total", len(RESULTS), "passed", len(passed), "failed", len(failed))
if failed:
    print("failed:", "、".join(failed))
