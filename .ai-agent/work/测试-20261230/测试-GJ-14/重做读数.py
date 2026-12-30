# -*- coding: utf-8 -*-
"""GJ-14 重做：读取源构件 00/01/02 与 样例-重做 夹具，打印读数（只读，不写文件）。"""
import io
import json
import os
import re

ROOT = r"e:/mywork/business-engineering"
SRC = os.path.join(ROOT, "00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-14 阶段六执行规程与阶段表")
GJ07 = os.path.join(ROOT, "00-文档编制工具-pro", "08-构件生成", "20-构件", "GJ-07 步骤卡与提示渲染件")
WORK = os.path.join(ROOT, ".ai-agent", "work", "测试-20261230", "测试-GJ-14")
SAMPLE = os.path.join(WORK, "样例-重做")

FILES = {"00": "00-构件说明.md", "01": "01-阶段六执行规程.md", "02": "02-阶段表模板.md"}
TEXT = {k: io.open(os.path.join(SRC, v), encoding="utf-8").read() for k, v in FILES.items()}


def read(p):
    return io.open(p, encoding="utf-8").read()


def parse_tables(text):
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|---"):
            cols = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            title = lines[j].strip().rstrip("：:") if j >= 0 else ""
            rows = []
            k = i + 2
            while k < len(lines) and lines[k].strip().startswith("|"):
                rows.append([c.strip() for c in lines[k].strip().strip("|").split("|")])
                k += 1
            out.append((title, cols, rows))
            i = k
        else:
            i += 1
    return out


def lines_with(pat):
    return [(n, l.strip()) for n, l in enumerate(TEXT["01"].split("\n"), 1) if pat in l]


def kw(*words):
    return {w: {k: TEXT[k].count(w) for k in ("00", "01", "02")} for w in words}


T01 = parse_tables(TEXT["01"])
STEP = next((c, r) for t, c, r in T01 if c and c[0] == "步骤编号")
T02 = {t: (c, r) for t, c, r in parse_tables(TEXT["02"])}
TP = {t: (c, r) for t, c, r in parse_tables(read(os.path.join(SAMPLE, "阶段六-通过", "定稿与逐段处理表.md")))}
TR = {t: (c, r) for t, c, r in parse_tables(read(os.path.join(SAMPLE, "阶段六-退回", "定稿与逐段处理表.md")))}

out = {}
out["01_steps"] = {"cols": STEP[0], "rows": STEP[1], "ids": [r[0] for r in STEP[1]]}
out["02_tables"] = {t: c for t, (c, r) in T02.items()}
out["01_s7"] = lines_with("IF-")
out["01_s4"] = lines_with("DF-")
out["01_s5_s6"] = lines_with("一次合格率门槛") + lines_with("本阶段按 DF-100")
out["kw_df"] = kw("审查轮次", "路次", "必改项编号", "关闭状态", "必改项未清零", "带未闭必改项交付份数", "必改项未闭数")
out["kw_if02"] = kw("每步一卡", "顺序推进", "步骤执行请求", "档型", "缺步骤卡", "缺卡", "缺项清单")
out["kw_if03"] = kw("同一文档", "只放行一个", "写者", "拒绝写入", "提示占用者", "拒绝事件", "批次被占用")
out["kw_if04"] = kw("有命中或拦截", "参数或运行错误", "按未通过停在当前步骤", "主笔修复后重试", "停在当前步骤")
out["kw_if09"] = kw("三级索引", "按文档、阶段、步骤", "写入失败", "临时文件", "保留临时文件")
out["kw_if06"] = kw("回执五要素齐全", "作者不参与审查", "缺回执", "必改项未清零时停在当前步骤", "停在 6-8", "不得交出定稿")
out["kw_if10"] = kw("确认人实名", "五项字段", "无确认", "否决", "停在当前关口")
out["kw_df29"] = kw("断点检查", "改动前文", "改动后文", "断点清单", "段号", "处理动作")
out["pass_tables"] = {t: (c, r) for t, (c, r) in TP.items()}
out["ret_tables"] = {t: (c, r) for t, (c, r) in TR.items()}
out["pass_readlog"] = parse_tables(read(os.path.join(SAMPLE, "阶段六-通过", "读据记录表.md")))
out["pass_delivery"] = json.load(io.open(os.path.join(SAMPLE, "阶段六-通过", "交付记录.json"), encoding="utf-8"))
out["ret_delivery"] = json.load(io.open(os.path.join(SAMPLE, "阶段六-退回", "交付记录.json"), encoding="utf-8"))
out["ret_redo"] = read(os.path.join(SAMPLE, "阶段六-退回", "重做记录.md"))

# 交付记录台账 / 异常台账
led = [json.loads(l) for l in io.open(os.path.join(WORK, "交付记录台账.jsonl"), encoding="utf-8") if l.strip()]
al = [json.loads(l) for l in io.open(os.path.join(WORK, "异常台账.jsonl"), encoding="utf-8") if l.strip()]
out["delivery_ledger_rows"] = len(led)
out["abn_ledger_rows"] = len(al)

# 异常记录
recs = []
for n in range(1, 11):
    t = read(os.path.join(SAMPLE, "阶段六-异常", f"异常处置记录-{n:02d}.md"))
    d = {}
    for l in t.split("\n"):
        if l.startswith("|") and "---" not in l:
            c = [x.strip() for x in l.strip("|").split("|")]
            if len(c) == 2 and c[0] not in ("项",):
                d[c[0]] = c[1]
    recs.append(d)
lack = read(os.path.join(SAMPLE, "阶段六-异常", "缺项", "异常处置记录-缺项.md"))
lack_d = {}
for l in lack.split("\n"):
    if l.startswith("|") and "---" not in l:
        c = [x.strip() for x in l.strip("|").split("|")]
        if len(c) == 2 and c[0] != "项":
            lack_d[c[0]] = c[1]
out["abn_rec01"] = recs[0]
out["abn_std_keys"] = list(recs[0].keys())
out["abn_lack_keys"] = list(lack_d.keys())
out["abn_missing"] = [k for k in recs[0].keys() if k not in lack_d]

# 步骤卡
gj07_cards = sorted(f for f in os.listdir(os.path.join(GJ07, "步骤卡")) if f.startswith("6-"))
sample_cards = sorted(os.listdir(os.path.join(SAMPLE, "步骤卡")))
out["gj07_cards"] = gj07_cards
out["sample_cards"] = sample_cards

# 审查与确认
J = lambda p: json.load(io.open(os.path.join(SAMPLE, p), encoding="utf-8"))
out["receipt_full"] = J("审查与确认/齐全/独立审查回执.json")
out["receipt_lack"] = J("审查与确认/缺项/独立审查回执-缺一项.json")
out["confirm_full"] = J("审查与确认/齐全/确认记录.json")
out["confirm_veto"] = J("审查与确认/无确认/确认记录-否决.json")
out["mech_pass"] = J("机械检查/通过态-回执.json")
out["mech_hit"] = J("机械检查/命中态-回执.json")
out["proc_ok"] = J("过程记录/写入成功-存储路径.json")
out["batch_ok"] = J("批次放行/批次占用状态.json")

print(json.dumps(out, ensure_ascii=False, indent=1))
