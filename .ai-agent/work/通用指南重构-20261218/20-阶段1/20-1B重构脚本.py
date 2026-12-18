# -*- coding: utf-8 -*-
import re, io, sys
from pathlib import Path

GUIDE = Path(r"e:\mywork\business-engineering\00-文档编制工具\00-指南手册\00-文档编制通用指南.md")
text = GUIDE.read_text(encoding="utf-8")
lines = text.splitlines()

# locate chapter 7
start = next(i for i,l in enumerate(lines) if l.startswith("## 7 各阶段判据"))
end = next(i for i,l in enumerate(lines) if l.startswith("## 8 审查与验收"))
ch = lines[start:end]

# parse stages and subsections
intro = []
stages = []
cur_stage = None
cur_sub = None
for l in ch[1:]:
    m = re.match(r"^### (7\.(\d)) (.+)$", l)
    if m:
        cur_stage = {"id": m.group(1), "num": int(m.group(2)), "title": m.group(3), "intro": [], "subs": {}, "order": []}
        stages.append(cur_stage); cur_sub = None; continue
    m = re.match(r"^#### (7\.(\d)\.(\d+)) (.+)$", l)
    if m:
        subid = m.group(1)
        cur_sub = subid
        cur_stage["subs"][subid] = {"title": m.group(4), "body": []}
        cur_stage["order"].append(subid)
        continue
    if cur_stage is None:
        intro.append(l)
    elif cur_sub is None:
        cur_stage["intro"].append(l)
    else:
        cur_stage["subs"][cur_sub]["body"].append(l)

def body(stage, subid):
    return "\n".join(stage["subs"][subid]["body"]).strip("\n")

def clean(s):
    return s.strip("\n")

# extract cases from any subsection body
for st in stages:
    cases = []
    for sid in st["order"]:
        b = body(st, sid)
        m = re.search(r"\n判例：\n", "\n"+b)
        if m:
            idx = m.start() - 1  # relative to b
            # In "\n"+b, idx+1 is start of "\n判例：\n" in b
            real = idx + 1
            if real < 0: real = b.find("判例：")
            case_text = b[real:]
            st["subs"][sid]["body"] = b[:real].rstrip().split("\n")
            cases.append(case_text.strip("\n"))
    st["cases"] = "\n\n".join(cases)

# cross-ref map old -> new label
ref_map = {
 "7.1.1":"阶段 7.1 前置","7.1.2":"步骤 1-1","7.1.3":"步骤 1-2","7.1.4":"步骤 1-3","7.1.5":"步骤 1-4",
 "7.1.6":"步骤 1-5","7.1.7":"步骤 1-6","7.1.8":"步骤 1-7","7.1.9":"步骤 1-8 与 1-9",
 "7.2.1":"步骤 2-1","7.2.2":"步骤 2-1","7.2.3":"步骤 2-1","7.2.4":"步骤 2-2","7.2.5":"步骤 2-3","7.2.6":"步骤 2-4",
 "7.3.1":"步骤 3-1","7.3.2":"步骤 3-2","7.3.3":"步骤 3-3","7.3.4":"步骤 3-4","7.3.5":"步骤 3-5",
 "7.4.1":"步骤 4-1","7.4.2":"步骤 4-2","7.4.3":"步骤 4-3","7.4.4":"步骤 4-3 与 4-4","7.4.5":"步骤 4-5",
 "7.4.6":"步骤 4-6","7.4.7":"步骤 4-7","7.4.8":"步骤 4-8","7.4.9":"步骤 4-3",
 "7.5.1":"步骤 5-2","7.5.2":"步骤 5-3","7.5.3":"步骤 5-4","7.5.4":"步骤 5-5","7.5.5":"步骤 5-5",
 "7.5.6":"步骤 5-6 与 5-8","7.5.7":"步骤 5-1","7.5.8":"步骤 5-7",
 "7.6.1":"步骤 6-1","7.6.2":"步骤 6-2","7.6.3":"步骤 6-3","7.6.4":"步骤 6-4","7.6.5":"步骤 6-4",
 "7.6.6":"步骤 6-4 至 6-6","7.6.7":"步骤 6-7","7.6.8":"步骤 6-8","7.6.9":"步骤 6-9",
 "7.7.1":"步骤 6-7","7.7.2":"步骤 7-1","7.7.3":"步骤 7-2","7.7.4":"步骤 7-3 与 7-4",
}
def fixrefs(s):
    return re.sub(r"7\.\d\.\d+", lambda m: ref_map.get(m.group(0), m.group(0)), s)

totals = {
1:"主笔，以用户提示词、上位文档、前序文档与材料库为输入，依据本节各步骤判据与 D-5-6 节表模板，生成《题旨与依据》，并交研读记录与生成说明。",
2:"主笔，以题旨与依据、材料库与相关规范为输入，依据本节各步骤判据与 D-5-7 节表模板，生成《原料与承重句》，并交研读记录与生成说明。",
3:"主笔，以题旨与依据、原料与承重句为输入，依据本节各步骤判据与 D-5-8 节表模板，生成《框架与标题》，并交读者回执与生成说明。",
4:"主笔，以框架与标题、原料与承重句为输入，依据本节各步骤判据与 D-5-9 节表模板，生成《正文与工作记录》，并交读者回执与生成说明。",
5:"主笔，以正文与工作记录、术语清单、正本与代理报告为输入，依据本节各步骤判据与 D-5-10 节表模板，生成《概念一致性清单》与代理报告，并交研读记录与生成说明。",
6:"主笔，以正文与工作记录、框架与标题为输入，依据本节各步骤判据与 D-5-11 节表模板，生成《定稿与逐段处理表》，并交正文定稿与生成说明。",
7:"主笔，以定稿、记录包与入口文件为输入，依据本节各步骤判据与 D-5-12 节表模板，生成《交付说明》，并交读者回执与生成说明。",
}
review = "良好每阶段由规则核对者做规则复核一轮；优秀与优加每阶段做规则复核、过程质量审核、文档质量审核各一轮；合格与一般没有阶段审查。审核回执按 D-5-3、D-5-13、D-5-14。"
def confirm(n):
    return f"确认人在第 {n} 关关口与等级停点签字，留下实名记录；过程末文档质量审核在各阶段审核之外另按等级执行。"

def heading_step(sid, title):
    return f"#### 步骤 {sid} {title}"

out = []
out.append("## 7 各阶段判据")
out.append("")
out.append("全章按七阶段分七节。各阶段判据写在每节内。每一节先写阶段头，交代边界、想清什么、交出什么、判据条款与按等级的审核和停点；再写阶段总句；再写按等级的审查句与确认句；随后逐个写编制步骤块。步骤块按 6.1.2 的六类步骤与一步一产出写。步骤号与步骤表见附录 C 的表C-1；过程件的写法见第 6 章，不在本节重复。内容件的栏目按附录 D 的模板填写；本章写每一件要想清什么。本章判据与附录 D 模板不一致时，以本章判据为准，模板同批改正。")
out.append("")

for st in stages:
    n = st["num"]; stid = st["id"]
    intro_text = " ".join(x.strip() for x in st["intro"] if x.strip())
    intro_text = fixrefs(intro_text)
    out.append(f"### {stid} {st['title']}")
    out.append("")
    out.append("阶段头：" + intro_text)
    out.append("")
    out.append("阶段总句：" + totals[n])
    out.append("")
    out.append("阶段审查：" + review)
    out.append("")
    out.append("确认：" + confirm(n))
    out.append("")

    def add_step(sid, title, content):
        out.append(heading_step(sid, title))
        out.append("")
        if content.strip():
            out.append(fixrefs(content.strip("\n")))
            out.append("")

    def add_sub(content, sub_title):
        out.append(f"##### {sub_title}")
        out.append("")
        out.append(fixrefs(content.strip("\n")))
        out.append("")

    if n == 1:
        # 7.1.1 as pre-block
        out.append("#### 前置 题目确定与原料阅读")
        out.append("")
        out.append(fixrefs(body(st,"7.1.1")))
        out.append("")
        step_map = [("1-1","内涵与道理","7.1.2"),("1-2","目的与目标","7.1.3"),("1-3","主线与气脉","7.1.4"),
                    ("1-4","内容概要与读者问题","7.1.5"),("1-5","架构所指与架构清单","7.1.6"),
                    ("1-6","术语定义与清单","7.1.7"),("1-7","推演与覆盖","7.1.8")]
        for sid,title,src in step_map:
            add_step(sid,title,body(st,src))
        # split 7.1.9
        b19 = body(st,"7.1.9")
        a = b19.find("自检后请读者试读")
        d = b19.find("展示件是", a)
        selfcheck = b19[:a] + "\n\n" + b19[d:].strip()
        reader = b19[a:d].strip()
        add_step("1-8","自检与展示", selfcheck)
        add_step("1-9","读者试读", reader)

    elif n == 2:
        # 2-1 merge 7.2.1,7.2.2,7.2.3
        out.append(heading_step("2-1","点检表")); out.append("")
        for sid,t in [("7.2.1","取料步骤"),("7.2.2","判定档次"),("7.2.3","点检表")]:
            add_sub(body(st,sid), t)
        add_step("2-2","料单",body(st,"7.2.4"))
        add_step("2-3","承重句表",body(st,"7.2.5"))
        add_step("2-4","料单核对",body(st,"7.2.6"))

    elif n == 3:
        for i,(sid,title,src) in enumerate([("3-1","框架条目","7.3.1"),("3-2","标题规则理解","7.3.2"),
            ("3-3","标题形式关","7.3.3"),("3-4","标题清单","7.3.4"),("3-5","读者试读","7.3.5")]):
            add_step(sid,title,body(st,src))

    elif n == 4:
        add_step("4-1","底本核对",body(st,"7.4.1"))
        add_step("4-2","现状量测",body(st,"7.4.2"))
        b44 = body(st,"7.4.4")
        k = b44.find("重复处置只办一件事")
        first44 = b44[:k].strip()
        rest44 = b44[k:].strip()
        c43 = body(st,"7.4.3") + "\n\n" + first44 + "\n\n" + body(st,"7.4.9")
        add_step("4-3","正文整篇重做", c43)
        add_step("4-4","改动记录与重复处置", rest44)
        add_step("4-5","研读与表理解",body(st,"7.4.5"))
        add_step("4-6","关口通读",body(st,"7.4.6"))
        add_step("4-7","复算回填",body(st,"7.4.7"))
        add_step("4-8","文风扫描",body(st,"7.4.8"))

    elif n == 5:
        add_step("5-1","状态与口径",body(st,"7.5.7"))
        add_step("5-2","概念清单",body(st,"7.5.1"))
        add_step("5-3","权威定义与判据汇编",body(st,"7.5.2"))
        add_step("5-4","不一致清单",body(st,"7.5.3"))
        add_step("5-5","术语分级与同词同义", body(st,"7.5.4") + "\n\n" + body(st,"7.5.5"))
        b56 = body(st,"7.5.6")
        paras = [p for p in b56.split("\n\n") if p.strip()]
        # first para proxies, rest main writer
        proxy = paras[0]
        mainw = "\n\n".join(paras[1:])
        add_step("5-6","处置建议汇总表", mainw)
        add_step("5-7","执行记录",body(st,"7.5.8"))
        add_step("5-8","代理报告", proxy)

    elif n == 6:
        add_step("6-1","名实检查",body(st,"7.6.1"))
        add_step("6-2","数字与喻体",body(st,"7.6.2"))
        add_step("6-3","全库引用",body(st,"7.6.3"))
        b66 = body(st,"7.6.6")
        paras = [p for p in b66.split("\n\n") if p.strip()]
        p1 = paras[0]
        p2 = next((p for p in paras if p.startswith("第四步")), "")
        p3 = next((p for p in paras if p.startswith("第五步")), "")
        p4 = next((p for p in paras if p.startswith("全篇交一张")), "")
        c64 = "\n\n".join([body(st,"7.6.4"), body(st,"7.6.5"), p1, p4])
        add_step("6-4","逐段处理", c64)
        add_step("6-5","单字与量词指代", p2)
        add_step("6-6","正文定稿", p3)
        add_step("6-7","整篇通读", body(st,"7.6.7"))
        add_step("6-8","代理规程",body(st,"7.6.8"))
        add_step("6-9","与范本比对读数",body(st,"7.6.9"))

    elif n == 7:
        # 7.7.1 gets appended into 6-7 of previous stage later; handle by storing in a variable read from stages[6]
        add_step("7-1","读者终读",body(st,"7.7.2"))
        add_step("7-2","提交与推送",body(st,"7.7.3"))
        b774 = body(st,"7.7.4")
        paras = [p for p in b774.split("\n\n") if p.strip()]
        p0 = paras[0].replace("；下一件入口写在下一件入口节，五栏写全", "")
        last = paras[-1] if paras[-1].startswith("收工之后还有交接") else ""
        mid = [p for p in paras[1:-1] if p != last] if last else paras[1:]
        c73 = "\n\n".join([p0] + mid)
        c74 = "下一件入口写在交付说明 D-5-12 的下一件入口节，五栏写全。\n\n" + last
        add_step("7-3","交付说明", c73)
        add_step("7-4","下一件入口", c74)

    if st.get("cases"):
        out.append("判例：")
        out.append("")
        out.append(fixrefs(st["cases"]))
        out.append("")

# append 7.7.1 content to 6-7 in output: find heading "#### 步骤 6-7 整篇通读" and insert before next heading or 判例
newchap = "\n".join(out)
# get 7.7.1 body
s7 = stages[6]
b771 = fixrefs(body(s7, "7.7.1"))
marker = "#### 步骤 6-7 整篇通读"
pos = newchap.find(marker)
if pos != -1 and b771:
    # find end of 6-7 block: next "\n#### 步骤 6-8"
    nxt = newchap.find("#### 步骤 6-8", pos)
    block = newchap[pos:nxt]
    addition = "\n##### 读者视角通读\n\n" + b771 + "\n\n"
    newchap = newchap[:nxt] + addition + newchap[nxt:]

new_lines = lines[:start] + newchap.splitlines() + [""] + lines[end:]
GUIDE.write_text("\n".join(new_lines) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
print("rewrote chapter 7; lines before/after:", len(lines), len(new_lines))
