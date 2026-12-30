#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过态夹具生成：造一套能过 03 九组检查的最小步。

用法：
    python 00-夹具生成.py --out <任务根>

生成 D-1-1 至 D-1-6、路由卡、停点动作清单、产出、规则件、取证事件与五查台账。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
TOOL_DIR = REPO / "00-文档编制工具" / "05-实现方案"
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ensure_utf8, process_doc_path, sha8  # noqa: E402


def pj(p) -> str:
    return str(p).replace("\\", "/")


def table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def build(root: Path, step: str = "1.1") -> Path:
    root = Path(root).resolve()
    step_dir = root / step
    step_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now().replace(microsecond=0)
    t0 = now - timedelta(minutes=10)
    d1 = process_doc_path(step_dir, "D-1-1", step)
    d2 = process_doc_path(step_dir, "D-1-2", step)
    d3 = process_doc_path(step_dir, "D-1-3", step)
    d4 = process_doc_path(step_dir, "D-1-4", step)
    d6 = process_doc_path(step_dir, "D-1-6", step)
    d5 = process_doc_path(step_dir, "D-1-5", step)
    out = step_dir / "产出1.md"
    rule = root / "规则.md"
    out.write_text("# 产出\n\n实质产出一行。\n", encoding="utf-8")
    rule.write_text("# 规则与范例\n\n规则原文。\n", encoding="utf-8")
    guide = "00-文档编制工具/02-系统需求/00-文档编制作业指南.md"
    review = "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md"
    style = "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md"
    gpath = TOOL_DIR.parents[1] / guide
    rpath = TOOL_DIR.parents[1] / review
    spath = TOOL_DIR.parents[1] / style
    glines = gpath.read_text(encoding="utf-8").splitlines()
    rlines = rpath.read_text(encoding="utf-8").splitlines()
    review_quote = "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md"
    rqpath = TOOL_DIR.parents[1] / review_quote
    rqlines = rqpath.read_text(encoding="utf-8").splitlines()
    cont_path = "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/04-规则集-内容与边界.md"
    cpath = TOOL_DIR.parents[1] / cont_path
    clines = cpath.read_text(encoding="utf-8").splitlines()
    slines = spath.read_text(encoding="utf-8").splitlines()

    def find_line(lines, needle, startswith=False):
        for i, ln in enumerate(lines, 1):
            if (ln.startswith(needle) if startswith else needle in ln):
                return i
        raise ValueError("夹具定位不到现行句：" + needle)

    def first_body_line(heading_line):
        i = heading_line + 1
        while i <= len(glines):
            ln = glines[i - 1]
            if ln.strip() and not ln.lstrip().startswith("#"):
                return i
            i += 1
        raise ValueError("夹具定位不到节下现行句：" + str(heading_line))

    gline = find_line(glines, "不是把旧稿小修小补")
    h53 = find_line(glines, "### 5.3 真源取证与缺口登记", startswith=True)
    h55 = find_line(glines, "### 5.5 五查签收与放行", startswith=True)
    qline = first_body_line(h53)
    qspan = f"{h53}-{h55 - 1}"
    hr1 = find_line(glines, "### 7.1 机械核对", startswith=True)
    hr_end = find_line(glines, "## 8 异常与记录", startswith=True)
    g81 = first_body_line(hr1)
    gproc = find_line(glines, "第七阶段末文档质量审核不是停点，是最终交付确认或收口前的门")
    h61 = find_line(glines, "### 6.1 目的确立", startswith=True)
    g624 = first_body_line(h61)
    h62 = find_line(glines, "### 6.2 原料选取", startswith=True)
    r3 = find_line(rlines, "## 3 ", startswith=True)
    rpart2 = find_line(rlines, "## 第二部分", startswith=True)
    rq = find_line(rqlines, "阶段审核按等级所需类别起独立子代理")
    r5 = find_line(clines, "## 5 内容与数字", startswith=True)
    r7 = find_line(clines, "## 7 发现与记录", startswith=True)
    r11 = find_line(rqlines, "## 11 审查组织", startswith=True)
    r12end = find_line(rqlines, "## 第二部分", startswith=True)
    def next_body(lines, heading):
        i = heading + 1
        while i <= len(lines):
            ln = lines[i - 1]
            if ln.strip() and not ln.lstrip().startswith("#"):
                return i
            i += 1
        return heading
    r5body = next_body(clines, r5)
    r11body = next_body(rqlines, r11)
    s135 = find_line(slines, "一条一行：左边写原来长什么样，右边写改成什么。")
    s262 = find_line(slines, "本节管词层，要在全篇一次扫净。")

    d1.write_text(f"""# D-1-1 研读记录（{step}）

> 步骤：{step}。批次：夹具。开始 {t0:%Y-%m-%d %H:%M}，结束 {(t0 + timedelta(minutes=3)):%Y-%m-%d %H:%M}。
>
> 质量等级：良好。

## 零 转换单元声明

{table(["项目编号", "单元号", "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
       [["1", "U-001", "判断转换", "规则.md 1-2", "夹具判据", "产出1.md:1", "独立核验记录", "主笔/通过", "—"]])}

## 一 十一项

{table(["项目编号", "十一项名称", "六项分组", "落实位置", "齐备情况"],
       [["1", "题目", "文本", pj(step_dir / "产出1.md"), "齐"]])}

## 二 材料

{table(["项目编号", "材料名称", "文件版本", "文件路径", "读到行号", "阅读深度", "元文件或工作件", "支撑段落", "要求或长相"],
       [["M-01", "规则件", "2026-12-14", pj(rule), "1-2", "全读", "工作件", "全文", "一行"]])}

## 三 依据

{table(["项目编号", "依据条款", "理解起止", "产出起止", "落实位置"],
       [["J-01", "夹具", "10:00-10:01", "10:01-10:02", pj(out)]])}

## 四 例证

{table(["项目编号", "例别类型", "所引位置", "原文摘句", "判读说明"],
       [["L-01", "合例", f"{guide} {g81}", glines[g81 - 1].split("。")[0] + "。", "工具路"],
        ["L-02", "反例", f"{guide} {gproc}", glines[gproc - 1][:60], "断点"]])}

## 五 读据

{table(["项目编号", "文件路径", "读到行号", "指纹前八位", "read_id", "阅读起止", "理解起止", "原文引句"],
       [["R-01", guide, f"{hr1}-{hr_end - 1}", sha8(gpath), "r1", "10:00-10:01", "10:01-10:01",
         glines[g81 - 1]],
        ["R-02", review, f"{r3}-{rpart2 - 1}", sha8(rpath), "r2", "10:00-10:01", "10:01-10:02",
         rlines[r3 - 1]],
        ["R-02b", review_quote, f"{rq}-{rq}", sha8(rqpath), "r6", "10:00-10:01", "10:01-10:02",
         rqlines[rq - 1]],
        ["R-02c", cont_path, f"{r5}-{r7 - 1}", sha8(cpath), "r7", "10:00-10:01", "10:01-10:02",
         clines[r5body - 1]],
        ["R-02d", review_quote, f"{r11}-{r12end - 1}", sha8(rqpath), "r8", "10:00-10:01", "10:01-10:02",
         rqlines[r11body - 1]],
        ["R-03", guide, f"{h61}-{h62 - 1}", sha8(gpath), "r3", "10:00-10:01", "10:01-10:02",
         glines[g624 - 1]],
        ["R-04", style, "107-432", sha8(spath), "r4", "10:00-10:01", "10:01-10:02",
         "句子骨架与风格、词层清理两节合读。"],
        ["R-05", guide, qspan, sha8(gpath), "r5", "10:00-10:01", "10:01-10:02",
         glines[qline - 1]]] )}

## 六 写作提示词

{table(["项目编号", "提示词条目", "依据条款", "read_id", "落实位置"],
       [["W-01", "题目从提示词或上位文档取，抄原题；无题不开工。", "7.1.1", "r3", "§一"],
        ["W-02", "每段只装一件事，段长不超过 200 汉字。", "§3.3", "r4", "全文"],
        ["W-03", "句子能判对错，一口气读懂，一句只推进一件事。", "§3.3", "r4", "全文"],
        ["W-06", "词层写全，单字不悬空。", "§3.5", "r4", "全文"],
        ["W-04", "各等级读同一组审查规则。", "7.1、7.2、7.3、7.7", "r1", "本步审查"],
        ["W-05", "审查按 03 号第 11、12 章与第 3 至 6 章。", "§11、§12、§3 至 §6", "r2", "本步审查"]])}

## 七 审核

{table(["项目编号", "过程文档", "审核依据", "要求内容", "读据位置", "合例说明", "反例说明"],
       [["A-01", "D-1-1", "5.3、5.4", "六项齐", "R-05", "读据在行段", "不以未读充数"],
        ["A-02", "D-1-2", "5.3", "计划在产出前一页", "R-05", "计划列出产出", "计划晚于产出"],
        ["A-03", "D-1-3", "5.4", "结果记录有起止", "R-05", "结果落点可开", "结果无时间"]])}
""", encoding="utf-8")

    d2.write_text(f"""# D-1-2 执行计划（{step}）

## 零 转换单元声明

{table(["文档标识", "转换类型", "单元数", "单元表指针", "项目编号", "单元号", "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
       [[d2.name, "判断转换", "1", "本表", "1", "U-002", "判断转换", "规则.md 1-2", "夹具判据", "D-1-2 计划表", "独立核验记录", "主笔/通过", "—"]])}

## 一 计划

{table(["项目编号", "计划事项", "依据条款", "产出文档", "判据条款", "审查角色"],
       [["P-01", "写产出", "夹具", "产出1.md", "夹具判据", "主笔"]])}

## 二 输入

{table(["项目编号", "输入文档", "起止行", "用途", "read_id"],
       [["I-01", guide, qspan, "本步规则与提示词依据", "r5"],
        ["I-02", style, "107-432", "文风判据", "r4"]])}

## 三 分支

{table(["分支", "代码位置", "用例"],
       [["无代码", "产出1.md:1", "夹具无分支"]])}
""", encoding="utf-8")

    d3.write_text(f"""# D-1-3 执行结果（{step}）

转换单元声明：由工具按 D-0-1 从发布事件与五查台账渲染，不设手填表。

> 步骤：{step}。批次：夹具。开始 {t0:%Y-%m-%d %H:%M}，结束 {(t0 + timedelta(minutes=5)):%Y-%m-%d %H:%M}。

## 一 结果

{table(["实际事项", "产出位置"],
       [["写产出", pj(out)]])}

## 二 偏差

无。
""", encoding="utf-8")

    d6.write_text(f"""# D-1-6 执行记录（{step}）

转换单元声明：由工具按 D-0-1 从发布事件渲染，不设手填表。

{table(["步骤编号", "记录事项"], [[step, "夹具通过态"]])}
""", encoding="utf-8")

    d4.write_text(f"""# D-1-4 过程文档审核记录（{step}）

## 零 转换单元声明

{table(["项目编号", "单元号", "转换类型", "输入", "转换规则或判据", "输出元素与定位", "核验方式与证据", "责任与状态", "组合与理由"],
       [["1", "U-003", "判断转换", d1.name, "5.3、5.4", "D-1-4 审核表", "独立核验记录", "主笔/通过", "—"]])}

## 一 审核

{table(["文档名称", "被审件指纹", "审核判定"],
       [[d1.name, sha8(d1), "齐"],
        [d2.name, sha8(d2), "齐"],
        [d3.name, sha8(d3), "齐"],
        [d6.name, sha8(d6), "齐"],
        ["产出1.md", sha8(out), "齐"]])}
""", encoding="utf-8")

    rows = [
        ["D-1-1 研读", pj(d1), sha8(d1)],
        ["D-1-2 计划", pj(d2), sha8(d2)],
        ["D-1-3 结果", pj(d3), sha8(d3)],
        ["D-1-4 审核", pj(d4), sha8(d4)],
        ["D-1-6 记录", pj(d6), sha8(d6)],
        ["产出", pj(out), sha8(out)],
        ["规则与范例", pj(rule), sha8(rule)],
    ]
    d5.write_text(f"""# D-1-5 分项展示（{step}）

转换单元声明：由工具按 D-0-1 从发布事件渲染，不设手填表。

## 一 展示

{table(["展示项目", "内容落点", "文件指纹"], rows)}
""", encoding="utf-8")

    (step_dir / "路由卡.md").write_text(f"""# 路由卡 {step}

| 栏目 | 内容 |
|---|---|
| 步号 | {step} |
| 名称 | 写 |
| 动作 | 写 |
| 产出 | 产出1 |
| 判据 | 夹具 |
| 停点与授权 | 无 |
| 批次 | 夹具 |
| 工作项 | 夹具-{step} |
""", encoding="utf-8")
    (step_dir / "停点动作清单.md").write_text(
        "# 停点动作清单\n\n| 执行类别 | 动作名称 | 办理状态 | 证据位置 |\n"
        "|---|---|---|---|\n| 机械 | 写产出 | 已办 | 产出1.md |\n", encoding="utf-8")

    manifest = {"kind": "执行清单", "confirmed_by": "夹具",
                "steps": [{"id": step, "name": "写", "action": "写",
                           "inputs": ["规则.md:1-2"], "outputs": ["产出1.md"],
                           "work_dir": step, "monitor": "关", "split": "按特征",
                           "gate": ["python -c \"import sys; sys.exit(0)\""]}]}
    (root / "执行清单.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    state = {
        "active": True, "owner": {"session_id": "fixture", "pid": 0},
        "batch": "夹具", "work_item": f"夹具-{step}", "focus": f"夹具-{step}",
        "mode": "编制型", "profile": "doc-authoring",
        "manifest": str(root / "执行清单.json"), "task_root": str(root),
        "current_step": step, "step_dir": str(step_dir),
        "allowed_outputs": ["产出1.md"], "monitor": "关", "monitor_mode": "",
        "semantic_review_required": False, "split": "按特征", "split_sheet": "",
        "routes": [], "rework_range": [], "stage_exit": "",
        "write_precheck": False, "source_lock": False, "segment_required": False,
        "stop_attempts": 0, "passed": False,
        "issued_at": (t0 - timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M"),
    }
    (root / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "工作项状态.json").write_text(json.dumps({
        "work_items": {f"夹具-{step}": {
            "work_item": f"夹具-{step}", "status": "active", "focus": True,
            "mode": "编制型", "batch": "夹具",
            "execution_session": "fixture"}},
        "focus": f"夹具-{step}"}, ensure_ascii=False), encoding="utf-8")

    def ev(kind, **kw):
        rec = {"event": kind, "step": step, "ts": kw.pop("ts")}
        rec.update(kw)
        return json.dumps(rec, ensure_ascii=False) + "\n"

    def ts(m):
        return (t0 + timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")

    events = [
        ev("read", read_id="r1", file=guide, lines=f"{hr1}-{hr_end - 1}", intent="写作前研读", fp=sha8(gpath), quote=glines[g81 - 1], ts=ts(-5)),
        ev("read", read_id="r2", file=review, lines=f"{r3}-{rpart2 - 1}", intent="写作前研读", fp=sha8(rpath), quote=rlines[r3 - 1], ts=ts(-5)),
        ev("read", read_id="r6", file=review_quote, lines=f"{rq}-{rq}", intent="写作前研读", fp=sha8(rqpath), quote=rqlines[rq - 1], ts=ts(-5)),
        ev("read", read_id="r7", file=cont_path, lines=f"{r5}-{r7 - 1}", intent="写作前研读", fp=sha8(cpath), quote=clines[r5body - 1], ts=ts(-5)),
        ev("read", read_id="r8", file=review_quote, lines=f"{r11}-{r12end - 1}", intent="写作前研读", fp=sha8(rqpath), quote=rqlines[r11body - 1], ts=ts(-5)),
        ev("read", read_id="r3", file=guide, lines=f"{h61}-{h62 - 1}", intent="写作前研读", fp=sha8(gpath), quote=glines[g624 - 1], ts=ts(-5)),
        ev("read", read_id="r4", file=style, lines="107-432", intent="写作前研读", fp=sha8(spath), quote="句子骨架与风格、词层清理两节合读。", ts=ts(-5)),
        ev("read", read_id="r5", file=guide, lines=qspan, intent="写作前研读", fp=sha8(gpath), quote=glines[qline - 1], ts=ts(-5)),
        ev("read", read_id="r6", file=guide, lines=f"{gproc}-{gproc}", intent="写作前研读", fp=sha8(gpath), quote=glines[gproc - 1], ts=ts(-5)),
        ev("publish", out=str(out), fp=sha8(out), stage=2, stage_name="内容", ts=ts(-2),
           read_basis={"d1": d1.name, "fp": sha8(d1),
                       "read_ids": ["r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8"]}),
        ev("publish", out=str(d3), fp=sha8(d3), stage=3, stage_name="结果", ts=ts(-1)),
        ev("publish", out=str(d4), fp=sha8(d4), stage=4, stage_name="审核", ts=ts(6)),
        ev("publish", out=str(d6), fp=sha8(d6), stage=5, stage_name="记录", ts=ts(6)),
        ev("publish", out=str(d5), fp=sha8(d5), stage=6, stage_name="展示", ts=ts(7)),
    ]
    (root / "取证事件.jsonl").write_text("".join(events), encoding="utf-8")
    (root / "五查运行台账.jsonl").write_text(json.dumps({
        "event": "run", "step": step, "run_id": "fixture", "command": "fixture",
        "exit": 0, "role": "writer", "ts": ts(3),
        "steps": {step: {"pass": True}}}, ensure_ascii=False) + "\n",
        encoding="utf-8")

    for p, off in ((d1, -4), (d2, -4), (d3, -1), (d4, 1), (d6, 1),
                   (d5, 2), (out, -2), (rule, -5)):
        t = t0.timestamp() + off * 60
        os.utime(p, (t, t))
    return root


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--step", default="1.1")
    args = ap.parse_args()
    root = build(Path(args.out), args.step)
    print(f"夹具已生成：{root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
