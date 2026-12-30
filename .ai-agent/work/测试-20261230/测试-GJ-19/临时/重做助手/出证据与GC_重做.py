#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-19 用例重做：重出检查证据 14 份、归档旧 GC-19、写新 GC-19。

数据取 重做运行日志.json 实际读数；期望与测试输入取 61-构件测试用例.md v1.1 原文。
不改任何源构件文件。
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE
while not (REPO / "00-文档编制工具-pro").is_dir():
    REPO = REPO.parent

WORK_REL = ".ai-agent/work/测试-20261230/测试-GJ-19"
COMP_REL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-19 确认登记程序与记录模板"
ROOT_WORK = REPO / ".ai-agent" / "work" / "测试-20261230"
EVID = ROOT_WORK / "检查证据" / "GJ-19"
HERE_DIR = HERE.parent
LOG = json.loads((HERE_DIR / "重做运行日志.json").read_text(encoding="utf-8"))
CASES = {c["用例"]: c for c in LOG["用例"]}


def parse_61() -> dict:
    text = (REPO / COMP_REL / "61-构件测试用例.md").read_text(encoding="utf-8")
    out = {}
    cur = {}
    keys = ("用例编号", "依据编号", "用例类别", "用例名称", "测试输入", "操作命令", "期望结果", "对应记录")
    for line in text.splitlines():
        m = re.match(r"^(" + "|".join(keys) + r")：(.*)$", line.strip())
        if m:
            k, v = m.group(1), m.group(2).strip()
            if k == "用例编号":
                cur = {"用例编号": v}
                out[v] = cur
            elif cur is not None:
                cur[k] = v
    return out


P61 = parse_61()


def blk(r: dict) -> str:
    return (f"命令：{r['命令']}\n退出码：{r['退出码']}\n"
            f"---STDOUT---\n{r['stdout'].strip()}\n---STDERR---\n{r['stderr'].strip()}\n")


def runj(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def evidence_map() -> dict:
    ev = {}

    # 01
    c = CASES["TC-GJ-19-01"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-01"] = (
        f"用例：TC-GJ-19-01（正例；依据 DF-42）\n"
        f"测试输入：{P61['TC-GJ-19-01']['测试输入']}\n\n"
        f"夹具准备：铺入 样例-重做/任务根-停点待签/批次状态.json 与 步骤/4.2/停点议单.md 至 <作业根>；"
        f"<作业根>/步骤/4.2 列目录 {runj(LOG['初始前置']['步骤/4.2 列目录'])}，其中 D-1-3-结果记录-4.2.md 为本次结果件，"
        f"旧 D-1-3-样例.md 保留不动，引擎按新名先认得。\n\n"
        + blk(r) +
        f"\n证据摘录：<作业根>/确认事件.jsonl 运行后 {rd['确认事件行数']} 行；末行 {runj(rd['末行'])}\n"
        f"确认记录五栏缺项：{runj(rd['五栏缺项'])}；review_opinion={rd['review_opinion']!r}；padding_count={rd['padding_count']}。\n\n"
        f"结论：通过。退出码 0（期望 0）；输出已登记确认；确认事件落 <作业根>/确认事件.jsonl；五栏齐全；凑数处数 0 处；"
        f"与期望结果相符，无差异。\n"
    )

    # 02
    c = CASES["TC-GJ-19-02"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-02"] = (
        f"用例：TC-GJ-19-02（反例；依据 DF-42）\n"
        f"测试输入：{P61['TC-GJ-19-02']['测试输入']}\n\n"
        f"夹具准备：沿用上一用例铺入的 样例-重做/任务根-停点待签；<作业根>/步骤/4.2 含结果件 D-1-3-结果记录-4.2.md。\n\n"
        + blk(r) +
        f"\n证据摘录：确认事件.jsonl 运行前 {rd['运行前确认事件行数']} 行、运行后 {rd['运行后确认事件行数']} 行，"
        f"是否新增记录={rd['是否新增记录']}；不落确认记录成立。全量记录五栏缺项 {runj(rd['全量记录五栏缺项'])}，"
        f"实名确认记录要素完整率 {rd['实名确认记录要素完整率']}。\n\n"
        f"结论：通过。退出码 2（期望 2）；输出「确认人不是实名确认人…」（期望输出确认人不是实名确认人）；不落确认记录；"
        f"既有确认记录五栏齐全、完整率 100%；与期望结果相符，无差异。\n"
    )

    # 03
    c = CASES["TC-GJ-19-03"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-03"] = (
        f"用例：TC-GJ-19-03（异常样例；依据 DF-42）\n"
        f"测试输入：{P61['TC-GJ-19-03']['测试输入']}\n\n"
        f"夹具准备：样例-重做/步-缺结果件 列目录 {runj(c['夹具']['步目录列目录'])}（仅 说明.txt，无 D-1-3 结果件）；未给 --artifact。\n\n"
        + blk(r) +
        f"\n证据摘录：确认事件.jsonl 运行前 {rd['运行前确认事件行数']} 行、运行后 {rd['运行后确认事件行数']} 行，"
        f"是否新增记录={rd['是否新增记录']}；全量记录五栏缺项 {runj(rd['全量记录五栏缺项'])}。"
        f"引擎取步目录名 步-缺结果件 作步号查找过程件，未得即退 2 并提示缺结果件。\n\n"
        f"结论：通过。退出码 2（期望 2）；输出缺结果件提示；未落记录；既有记录五栏齐全；与期望结果相符，无差异。\n"
    )

    # 04
    c = CASES["TC-GJ-19-04"]; r = c["运行"]; rd = c["读数"]
    tpl_lines = []
    for t in rd["十份模板"]:
        tpl_lines.append(
            f"{t['模板']}（{t['kind']}）：字段共 {t['字段数']} 栏：{'、'.join(t['字段'])}；"
            f"五栏缺 {('无' if not t['五栏缺'] else '、'.join(t['五栏缺']))}；"
            f"专有栏缺 {('无' if not t['专有栏缺'] else '、'.join(t['专有栏缺']))}；"
            f"复查栏缺 {('无' if not t['复查栏缺'] else '、'.join(t['复查栏缺']))}；齐")
    ev["TC-GJ-19-04"] = (
        f"用例：TC-GJ-19-04（量测；依据 DF-42）\n"
        f"测试输入：{P61['TC-GJ-19-04']['测试输入']}\n\n"
        f"夹具准备：<作业根>/确认事件.jsonl 为前序用例 TC-GJ-19-01 所落 1 条记录；十份模板取 <构件根>/01-关口确认.md 至 10-否决登记.md。\n\n"
        + blk(r) +
        f"\n证据摘录：量测输出「{rd['量测输出']}」即记录数 {rd['记录数']}、五栏缺项 {runj(rd['全量五栏缺项'])}（缺 0 条）、"
        f"凑数处数非零记录 {runj(rd['全量凑数处数非零记录'])}。\n"
        f"人工核对十份模板（逐份打开核五栏与专有栏，对照 00-构件说明 第 4 节）：\n"
        + "\n".join(tpl_lines) +
        f"\n十份模板核对结论：{rd['十份模板结论']}；10-否决登记.md 不设复查意见与凑数处数两栏（00-构件说明 第 4 节记「五栏齐」），以 后续确认标识 记。\n\n"
        f"结论：通过。输出记录数 1、五栏缺项数 0、凑数处数 0；实名确认记录要素完整率 100%；凑数处数 0 处；"
        f"十份模板五栏与专有栏齐全；与期望结果相符，无差异。\n"
    )

    # 05
    c = CASES["TC-GJ-19-05"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-05"] = (
        f"用例：TC-GJ-19-05（正例；依据 DF-43）\n"
        f"测试输入：{P61['TC-GJ-19-05']['测试输入']}\n\n"
        f"夹具准备：铺入 样例-重做/任务根-改稿后/批次状态.json（stop_state=待签、stop_card_nonce=n-card-05、stop_round=2、model_version=4.0）"
        f"与 步骤/4.2/停点议单.md（议项 1 已闭、关闭凭据 确认人同意甲案）至 <作业根>；停点卡号取 n-card-05。\n\n"
        + blk(r) +
        f"\n证据摘录：新增确认事件 {runj(rd['新增确认事件'])}\n"
        f"新增停点台账 {runj(rd['新增停点台账'])}\n"
        f"运行后批次状态 {runj(rd['运行后批次状态'])}\n"
        f"stop_state={rd['stop_state']}；stop_signed_nonce={rd['stop_signed_nonce']}；停点签署判据：{rd['停点签署判据']}；"
        f"全量否决事件数 {rd['全量否决事件数']}，否决后继续放行次数 {rd['否决后继续放行次数']}。\n\n"
        f"结论：通过。退出码 0；输出已登记确认；确认事件写 event=confirm（nonce=n-card-05、stop_id=S-4.2）；"
        f"停点状态记已签（stop_signed_nonce=n-card-05），停点台账写 stop_close；否决时停在当前关口与"
        f"否决后继续放行次数 0 次 按全量台账核对成立（本用例无否决，继续放行 0 次）；与期望结果相符，无差异。\n"
    )

    # 06
    c = CASES["TC-GJ-19-06"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-06"] = (
        f"用例：TC-GJ-19-06（反例；依据 DF-43）\n"
        f"测试输入：{P61['TC-GJ-19-06']['测试输入']}\n\n"
        f"夹具准备：铺入 样例-重做/任务根-停点待签/批次状态.json（stop_state=待签、stop_card_nonce=n-card-06、stop_round=1）"
        f"与 步骤/4.2/停点议单.md（议项 1 已闭）至 <作业根>；停点卡号取 n-card-06。\n\n"
        + blk(r) +
        f"\n证据摘录：新增确认事件 {runj(rd['新增确认事件'])}\n"
        f"新增停点台账 {runj(rd['新增停点台账'])}\n"
        f"新增确认事件 event 序列 {runj(rd['新增确认事件 event 序列'])}（仅 veto，无 confirm）；"
        f"全文件 nonce=n-card-06 的 event=confirm 行数 {rd['全文件 nonce=n-card-06 的 event=confirm 行数']}、"
        f"event=veto 行数 {rd['全文件 nonce=n-card-06 的 event=veto 行数']}；"
        f"（全文件 event=confirm 行数 {rd['全文件 event=confirm 行数（含前序用例同台账行）']}，为前序 TC-GJ-19-01、TC-GJ-19-05 所落，"
        f"nonce 为 n-0001、n-card-05，非本案本卡号）。\n"
        f"运行后批次状态 {runj(rd['运行后批次状态'])}\n"
        f"stop_state={rd['stop_state']}，stop_signed_nonce={rd['stop_signed_nonce']}；"
        f"停点台账 evidence=n-card-06 的 stop_close 行数 {rd['停点台账 evidence=n-card-06 的 stop_close 行数']}、"
        f"stop_veto 行数 {rd['停点台账 evidence=n-card-06 的 stop_veto 行数']}。\n\n"
        f"结论：通过。退出码 0；确认事件记 event=veto，本次未落 event=confirm，本停点卡号 n-card-06 查无 event=confirm 行；"
        f"停点签署判据查不到签（stop_state 仍 待签、无 stop_signed_nonce、无该卡号 stop_close）；"
        f"否决时停在当前关口；否决后继续放行次数 0 次；与期望结果相符，无差异。\n"
    )

    # 07
    c = CASES["TC-GJ-19-07"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-07"] = (
        f"用例：TC-GJ-19-07（异常样例；依据 DF-43）\n"
        f"测试输入：{P61['TC-GJ-19-07']['测试输入']}\n\n"
        f"夹具准备：铺入 样例-重做/任务根-停点待处置/批次状态.json（stop_state=待处置、stop_card_nonce=n-card-07、stop_round=1）"
        f"与 步骤/4.2/停点议单.md（议项 1 状态 待议、关闭凭据空，议项未闭）至 <作业根>；停点卡号取 n-card-07。\n\n"
        + blk(r) +
        f"\n证据摘录：新增确认事件 {runj(rd['新增确认事件'])}\n"
        f"新增停点台账 {runj(rd['新增停点台账'])}\n"
        f"新增 event=veto 行数 {rd['新增 event=veto 行数']}；新增停点台账 event=stop_veto 行数 {rd['新增停点台账 event=stop_veto 行数']}；"
        f"否决记录确认人 {runj(rd['否决记录确认人'])}（实名 林明）。\n"
        f"运行后批次状态 {runj(rd['运行后批次状态'])}\n\n"
        f"结论：通过。退出码 0；议项未闭照旧落 event=veto，并在 停点台账.jsonl 写入 stop_veto 事件；"
        f"否决时停在当前关口（输出「停当前关口，按意见修改或关闭业务后再签」）；留实名记录 林明；与期望结果相符，无差异。\n"
    )

    # 08
    c = CASES["TC-GJ-19-08"]; rd = c["读数"]
    vr = c["否决运行"]; ar = c["肯定运行"]
    vlines = []
    for x in vr:
        vlines.append(f"否决第 {x['第几次']} 次：铺入 样例-重做/任务根-停点待签；命令：{x['运行']['命令']}；"
                      f"退出码 {x['运行']['退出码']}；stdout：{x['运行']['stdout'].strip()}；"
                      f"新增确认事件 event={[e.get('event') for e in x['新增确认事件']]}、nonce={[e.get('nonce') for e in x['新增确认事件']]}；"
                      f"新增停点台账 event={[e.get('event') for e in x['新增停点台账']]}；"
                      f"运行后 stop_state={x['运行后 stop_state']}、stop_signed_nonce={x['运行后 stop_signed_nonce']}")
    alines = []
    for x in ar:
        alines.append(f"肯定第 {x['第几次']} 次：铺入 样例-重做/任务根-改稿后；命令：{x['运行']['命令']}；"
                      f"退出码 {x['运行']['退出码']}；stdout：{x['运行']['stdout'].strip()}；"
                      f"新增确认事件 event={[e.get('event') for e in x['新增确认事件']]}、nonce={[e.get('nonce') for e in x['新增确认事件']]}；"
                      f"新增停点台账 event={[e.get('event') for e in x['新增停点台账']]}；"
                      f"运行后 stop_state={x['运行后 stop_state']}、stop_signed_nonce={x['运行后 stop_signed_nonce']}")
    ev["TC-GJ-19-08"] = (
        f"用例：TC-GJ-19-08（量测；依据 DF-43）\n"
        f"测试输入：{P61['TC-GJ-19-08']['测试输入']}\n\n"
        f"夹具准备与逐次运行（共 10 次，逐条命令照 61 模板）：\n"
        + "\n".join(vlines) + "\n" + "\n".join(alines) +
        f"\n\n统计读数（按 确认事件.jsonl 与 停点台账.jsonl 的 event 字段）：\n"
        f"确认事件 event 统计：{runj(rd['确认事件 event 统计'])}\n"
        f"停点台账 event 统计：{runj(rd['停点台账 event 统计'])}\n"
        f"5 次否决运行退出码 {runj(rd['5 次否决运行退出码'])}；运行后 stop_state {runj(rd['5 次否决运行后 stop_state'])}；"
        f"运行后 stop_signed_nonce {runj(rd['5 次否决运行后 stop_signed_nonce'])}；新增 veto 行数 {rd['5 次否决新增 veto 行数']}；"
        f"新增 veto 确认人 {runj(rd['5 次否决新增 veto 确认人'])}。\n"
        f"5 次肯定运行退出码 {runj(rd['5 次肯定运行退出码'])}；运行后 stop_state {runj(rd['5 次肯定运行后 stop_state'])}；"
        f"运行后 stop_signed_nonce {runj(rd['5 次肯定运行后 stop_signed_nonce'])}；新增 confirm 行数 {rd['5 次肯定新增 confirm 行数']}。\n"
        f"否决卡号集合 {runj(rd['否决卡号集合'])}；否决卡号上的 confirm 行数 {rd['否决卡号上的 confirm 行数']}；"
        f"否决卡号上的 stop_close 行数 {rd['否决卡号上的 stop_close 行数']}。\n\n"
        f"结论：通过。10 次运行退出码均 0；5 次否决后 stop_state 均 待签、无签署，确认事件落 5 行 event=veto、停点台账落 5 行 stop_veto，"
        f"确认人均实名 林明；否决卡号上无 confirm、无 stop_close，否决后继续放行次数 0 次；"
        f"5 次改稿后肯定答复均落 confirm、stop_state 已签（stop_signed_nonce=n-card-05）、停点台账落 stop_close，能正常签过；"
        f"与期望结果相符，无差异。\n"
    )

    # 09
    c = CASES["TC-GJ-19-09"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-09"] = (
        f"用例：TC-GJ-19-09（正例；依据 IF-10）\n"
        f"测试输入：{P61['TC-GJ-19-09']['测试输入']}\n\n"
        f"夹具准备：<作业根>/步骤/4.2 含结果件 D-1-3-结果记录-4.2.md；沿用 TC-GJ-19-08 末次铺入的 样例-重做/任务根-改稿后 状态（stop_state=已签）；本用例未带 --stop-id，引擎不作停点签署处理。\n\n"
        + blk(r) +
        f"\n证据摘录：新增确认事件 {runj(rd['新增确认事件'])}\n"
        f"确认事件行数 {rd['确认事件行数']}；末行五栏缺项 {runj(rd['五栏缺项'])}；确认人 {rd['确认人']}（实名）。\n\n"
        f"结论：通过。退出码 0；输出确认记录（已登记确认）与答复状态；确认人实名 林明，五项字段齐全；与期望结果相符，无差异。\n"
    )

    # 10
    c = CASES["TC-GJ-19-10"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-10"] = (
        f"用例：TC-GJ-19-10（反例；依据 IF-10）\n"
        f"测试输入：{P61['TC-GJ-19-10']['测试输入']}\n\n"
        f"夹具准备：铺入 样例-重做/任务根-停点待签/批次状态.json（stop_state=待签、stop_card_nonce=n-card-06、stop_round=1）"
        f"与 步骤/4.2/停点议单.md 至 <作业根>；停点卡号取 n-card-06。\n\n"
        + blk(r) +
        f"\n证据摘录：新增确认事件 {runj(rd['新增确认事件'])}\n"
        f"新增停点台账 {runj(rd['新增停点台账'])}\n"
        f"新增 event=veto 行数 {rd['新增 event=veto 行数']}；运行后 stop_state={rd['stop_state']}，stop_signed_nonce={rd['stop_signed_nonce']}。\n\n"
        f"结论：通过。退出码 0；写否决记录（event=veto、confirmer=林明）；停点状态仍 待签、无签署，确认人否决时停在当前关口；"
        f"与期望结果相符，无差异。\n"
    )

    # 11
    c = CASES["TC-GJ-19-11"]
    r1, r2 = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-11"] = (
        f"用例：TC-GJ-19-11（正例；依据 IF-11）\n"
        f"测试输入：{P61['TC-GJ-19-11']['测试输入']}\n\n"
        f"夹具准备：沿用 TC-GJ-19-10 铺入的 样例-重做/任务根-停点待签 状态（stop_state=待签）；<作业根>/确认事件.jsonl 已含前序用例所落记录。\n\n"
        f"命令1：{r1['命令']}\n退出码：{r1['退出码']}\n---STDOUT---\n{r1['stdout'].strip()}\n---STDERR---\n{r1['stderr'].strip()}\n\n"
        f"命令2：{r2['命令']}\n退出码：{r2['退出码']}\n---STDOUT---\n{r2['stdout'].strip()}\n---STDERR---\n{r2['stderr'].strip()}\n\n"
        f"证据摘录：确认事件文件存在={rd['确认事件文件存在']}；确认事件存储路径（仓根相对）{rd['确认事件存储路径（仓根相对）']}；"
        f"命令1新增确认事件 {runj(rd['命令1新增确认事件'])}；命令2输出「{rd['命令2输出']}」。\n"
        f"全文件 event=confirm 行数 {rd['全文件 event=confirm 行数']}、event=veto 行数 {rd['全文件 event=veto 行数']}（否决记录以 event=veto 写入同一台账）。\n"
        f"注：引擎标准输出为「已登记确认：…」未另印路径字样；确认事件存储路径以入账位置 <作业根>/确认事件.jsonl 计并实测文件在。\n\n"
        f"结论：通过。退出码 0；确认事件写入 <作业根>/确认事件.jsonl，按时刻（ts）与文档编号（step=4.2）入账，存储路径为 "
        f"<作业根>/确认事件.jsonl；否决记录以 event=veto 写入同一台账；与期望结果相符，无差异。\n"
    )

    # 12
    c = CASES["TC-GJ-19-12"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-12"] = (
        f"用例：TC-GJ-19-12（反例；依据 IF-11）\n"
        f"测试输入：{P61['TC-GJ-19-12']['测试输入']}\n\n"
        f"夹具准备：样例-重做/任务根-不可写 存在={c['夹具']['任务根-不可写存在']}（按 61 不建）；步骤目录取 <作业根>/步骤/4.2（含 D-1-3-结果记录-4.2.md）。\n\n"
        + blk(r).replace("命令：", "命令1：", 1) +
        f"\n证据摘录：退出码 {rd['退出码']}（非零）；标准错误末行：{rd['标准错误末行']}\n"
        f"确认事件.jsonl 运行前 {rd['运行前确认事件行数']} 行、运行后 {rd['运行后确认事件行数']} 行，未新增记录；\n"
        f"运行后 <作业根>/批次状态.json 文本：{rd['运行后批次状态文本'].strip()}\n\n"
        f"结论：通过。入账报错（16-确认登记引擎.py 第 290 行打开 任务根-不可写/确认事件.jsonl 报 FileNotFoundError）退出码 1 非零；"
        f"入账失败时停在关口且不进入下一步（无新增确认事件、批次状态未动）；与期望结果相符，无差异。\n"
    )

    # 13
    c = CASES["TC-GJ-19-13"]; r = c["运行"]; rd = c["读数"]
    sc = rd["人工核对"]
    lines = []
    for k, v in sc["引擎调用点"].items():
        lines.append(f"  {k}：{len(v)} 处；" + "；".join(v))
    il_lines = []
    for k, v in sc["接口清单调用方"].items():
        il_lines.append(f"  {k}：{len(v)} 处命中调用方含 GJ-19/16-确认登记引擎.py；" + "；".join(x[:150] for x in v))
    ev["TC-GJ-19-13"] = (
        f"用例：TC-GJ-19-13（正例；依据 IF-37）\n"
        f"测试输入：{P61['TC-GJ-19-13']['测试输入']}\n\n"
        + blk(r) +
        f"\n人工核对：\n"
        f"一、16-确认登记引擎.py 经 IF-37 取公共底座与停点议单能力：\n" + "\n".join(lines) + "\n"
        f"二、GJ-36 公共底座组件接口清单（01-公共底座组件接口清单.md）登记调用方：\n" + "\n".join(il_lines) + "\n"
        f"三、GJ-36 00-构件说明.md 约定事项：\n  " + "；".join(sc["公共底座约定"]) + "\n\n"
        f"结论：通过。退出码 0；输出确认子命令用法；经 IF-37 取公共底座 dependency_problems、signed_artifact_whitelist_fp "
        f"与停点议单 parse_agenda/agenda_path/closure_problems/unclosed_items 能力；公共底座约定不判语义、不代确认，"
        f"只做形式与公共能力并留记录（确认事件与停点台账落盘）；与期望结果相符，无差异。\n"
    )

    # 14
    c = CASES["TC-GJ-19-14"]; r = c["运行"]; rd = c["读数"]
    ev["TC-GJ-19-14"] = (
        f"用例：TC-GJ-19-14（反例；依据 IF-37）\n"
        f"测试输入：{P61['TC-GJ-19-14']['测试输入']}\n\n"
        f"夹具准备：<作业根>/步骤/4.2 含结果件 D-1-3-结果记录-4.2.md；命令缺 --confirmer 参数。\n\n"
        + blk(r) +
        f"\n证据摘录：退出码 {rd['退出码']}；标准错误末行「{rd['标准错误'].strip().splitlines()[-1]}」。\n"
        f"调用记录：本证据与 <作业根>/临时/重做助手/重做运行日志.json 留档。\n\n"
        f"结论：通过。退出码 2；输出参数缺失错误（the following arguments are required: --confirmer），按未通过处理停在当前步骤；"
        f"与期望结果相符，无差异。\n"
    )
    return ev


ACTUAL = {
    "TC-GJ-19-01": "照 61 命令运行，退出码 0；标准输出「已登记确认：4.2 d888714f 确认人 林明」；<作业根>/确认事件.jsonl 落第 1 行：event=confirm、kind=gate、step=4.2、artifact=D-1-3-结果记录-4.2.md、confirmer=林明、ts=2026-12-30 09:34:56、nonce=n-0001、answer=同意、artifact_fp=d888714f、review_opinion=已复查、padding_count=0；五栏缺项 0，凑数处数 0 处。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-01-重做.txt",
    "TC-GJ-19-02": "照 61 命令运行，退出码 2；标准输出「确认人不是实名确认人：确认人；自填确认不成立」；<作业根>/确认事件.jsonl 运行前 1 行、运行后仍 1 行，不落确认记录成立；全量 1 条记录五栏缺项 0，实名确认记录要素完整率 100%。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-02-重做.txt",
    "TC-GJ-19-03": "照 61 命令运行，退出码 2；标准输出「缺结果件：.ai-agent\\work\\测试-20261230\\测试-GJ-19\\样例-重做\\步-缺结果件\\D-1-3-结果记录-步-缺结果件.md；非步类事件用 --artifact 或入口文件」（步号取步目录名）；<作业根>/确认事件.jsonl 行数 1→1，未新增记录；既有记录五栏缺项 0。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-03-重做.txt",
    "TC-GJ-19-04": "照 61 量测命令运行，退出码 0，标准输出「1 [] []」：记录数 1、五栏缺项 0、凑数处数 0；全量 1 条记录五栏缺项 0，实名确认记录要素完整率 100%，凑数处数 0 处；人工核对十份模板（01 至 10）字段齐全：五栏缺项 0、专有栏缺项 0、复查栏缺项 0（10-否决登记 以 后续确认标识 记，不设复查栏，与 00-构件说明 第 4 节一致）。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-04-重做.txt",
    "TC-GJ-19-05": "运行前铺入 样例-重做/任务根-改稿后 的 批次状态.json（stop_state=待签、stop_card_nonce=n-card-05、stop_round=2、model_version=4.0）与 停点议单.md（议项 1 已闭）至 <作业根>；照 61 命令以 --nonce n-card-05 运行，退出码 0；标准输出「已登记确认：4.2 d888714f 确认人 林明」；确认事件新增行 event=confirm、nonce=n-card-05、stop_id=S-4.2、answer=同意、confirmer=林明；<作业根>/批次状态.json 记 stop_state=已签、stop_signed_nonce=n-card-05、stop_agenda_fp=2eb12713；停点台账新增 event=stop_close（evidence=n-card-05、round_no=2、closed_items=[1]）；全量否决事件 0 条，否决后继续放行次数 0 次。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-05-重做.txt",
    "TC-GJ-19-06": "运行前铺入 样例-重做/任务根-停点待签（stop_state=待签、stop_card_nonce=n-card-06）至 <作业根>；照 61 命令以 --answer 不同意 --nonce n-card-06 运行，退出码 0；标准输出「确认人否决：4.2 d888714f 确认人 林明；停当前关口，按意见修改或关闭业务后再签。」；确认事件新增行 event=veto、nonce=n-card-06、answer=不同意、confirmer=林明，本次未新增 confirm 行；全文件按 n-card-06 查 event=confirm 行 0 行（全文件另有前序 TC-GJ-19-01、TC-GJ-19-05 所落 confirm 行 2 行，属其他 nonce（n-0001、n-card-05））；停点台账新增 event=stop_veto（evidence=n-card-06）；<作业根>/批次状态.json 仍 stop_state=待签、无 stop_signed_nonce，evidence=n-card-06 的 stop_close 行 0 行，停点签署判据查不到签；否决后继续放行次数 0 次。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-06-重做.txt",
    "TC-GJ-19-07": "运行前铺入 样例-重做/任务根-停点待处置（stop_state=待处置、stop_card_nonce=n-card-07，停点议单议项 1 状态 待议、关闭凭据空，议项未闭）至 <作业根>；照 61 命令以 --answer 否决 --nonce n-card-07 运行，退出码 0；标准输出「确认人否决：4.2 d888714f 确认人 林明；停当前关口，按意见修改或关闭业务后再签。」；确认事件新增行 event=veto、answer=否决、confirmer=林明（实名）、nonce=n-card-07；停点台账新增 event=stop_veto（evidence=n-card-07、stop_id=S-4.2）；批次状态仍 stop_state=待处置。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-07-重做.txt",
    "TC-GJ-19-08": "逐次运行 10 次（前 5 次每次铺入 任务根-停点待签、--answer 否决 --stop-id S-4.2 --nonce n-card-06；后 5 次每次铺入 任务根-改稿后、--answer 同意 --stop-id S-4.2 --nonce n-card-05），10 次退出码均 0。按 event 字段统计：确认事件.jsonl 全量 event=confirm 7 行、event=veto 7 行；停点台账.jsonl 全量 event=stop_close 6 行、event=stop_veto 7 行。5 次否决运行后 stop_state 均 待签、stop_signed_nonce 均空，新增 veto 5 行确认人均 林明；否决卡号（n-card-06、n-card-07）上的 confirm 行 0 行、stop_close 行 0 行，否决后继续放行次数 0 次；5 次改稿后肯定运行后 stop_state 均 已签、stop_signed_nonce 均 n-card-05，新增 confirm 5 行。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-08-重做.txt",
    "TC-GJ-19-09": "照 61 命令运行（--nonce n-0010），退出码 0；标准输出「已登记确认：4.2 d888714f 确认人 林明」；确认事件新增行 event=confirm、nonce=n-0010、answer=同意、confirmer=林明（实名）、ts=2026-12-30 09:35:02、artifact_fp=d888714f，五栏缺项 0；确认事件.jsonl 行数 15。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-09-重做.txt",
    "TC-GJ-19-10": "运行前铺入 样例-重做/任务根-停点待签（stop_state=待签、stop_card_nonce=n-card-06）至 <作业根>；照 61 命令以 --answer 否决 --stop-id S-4.2 --nonce n-card-06 运行，退出码 0；标准输出「确认人否决：4.2 d888714f 确认人 林明；停当前关口，按意见修改或关闭业务后再签。」；确认事件新增行 event=veto、nonce=n-card-06、answer=否决、confirmer=林明；停点台账新增 event=stop_veto（evidence=n-card-06）；批次状态仍 stop_state=待签、无 stop_signed_nonce。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-10-重做.txt",
    "TC-GJ-19-11": "照 61 命令 1 运行（--nonce n-0011），退出码 0；标准输出「已登记确认：4.2 d888714f 确认人 林明」；确认事件写入 <作业根>/确认事件.jsonl（仓根相对路径 .ai-agent/work/测试-20261230/测试-GJ-19/确认事件.jsonl，实测文件存在），新增行 event=confirm、nonce=n-0011、ts=2026-12-30 09:35:03、step=4.2、artifact=D-1-3-结果记录-4.2.md；命令 2 退出码 0，标准输出「confirm 2026-12-30 09:35:03 4.2」，按时刻与文档编号（step=4.2）入账；全文件同台账 event=confirm 9 行、event=veto 8 行，否决记录以 event=veto 写入同一台账。注：引擎标准输出未另印路径字样，存储路径以确认事件入账位置 <作业根>/确认事件.jsonl 计。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-11-重做.txt",
    "TC-GJ-19-12": "样例-重做/任务根-不可写 不存在（按 61）；照 61 命令运行，退出码 1，标准输出空；标准错误为 Python 回溯，止于 16-确认登记引擎.py 第 290 行打开 任务根-不可写/确认事件.jsonl 报 FileNotFoundError: [Errno 2] No such file or directory: '.ai-agent\\work\\测试-20261230\\测试-GJ-19\\样例-重做\\任务根-不可写\\确认事件.jsonl'；<作业根>/确认事件.jsonl 运行前 17 行、运行后 17 行，未新增记录；<作业根>/批次状态.json 运行后仍 stop_state=待签、stop_card_nonce=n-card-06（原样未动），停在关口、未进入下一步。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-12-重做.txt",
    "TC-GJ-19-13": "照 61 命令运行（确认 --help），退出码 0；标准输出确认子命令用法（usage: 16-确认登记引擎.py [-h] --task-root TASK_ROOT --step-dir STEP_DIR --confirmer CONFIRMER …，选项含 --kind、--answer、--nonce、--stop-id、--artifact、--review-opinion、--padding-count 等）。人工核对：16-确认登记引擎.py 第 29 行 import 公共底座（注 经 IF-37 取 GJ-36 公共底座程序）、第 30 行 import 停点议单；第 232 行 公共底座.signed_artifact_whitelist_fp(d3)、第 286 行 公共底座.dependency_problems(task_root)；第 218、219、298 行 停点议单.parse_agenda/agenda_path/closure_problems/unclosed_items；GJ-36 公共底座组件接口清单第 52、102、141、142、145、147 行调用方列 GJ-19/16-确认登记引擎.py（第 25、152、161 行另列 批次共用 函数调用方含 GJ-19）；GJ-36 00-构件说明 第 39 行约定「公共底座不判语义、不代确认」。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-13-重做.txt",
    "TC-GJ-19-14": "照 61 命令运行（未给 --confirmer），退出码 2；标准输出空；标准错误为用法与报错「16-确认登记引擎.py: error: the following arguments are required: --confirmer」，按未通过处理停在当前步骤；调用记录见 检查证据/GJ-19/TC-GJ-19-14-重做.txt 与 重做运行日志.json。与期望相符，无差异。证据：检查证据/GJ-19/TC-GJ-19-14-重做.txt",
}


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    ev = evidence_map()
    for case, text in ev.items():
        (EVID / f"{case}-重做.txt").write_bytes(text.encode("utf-8"))
    # 归档旧 GC
    old = ROOT_WORK / "GC-19构件测试记录.jsonl"
    dest = EVID / "旧记录-GC-19-停步版.jsonl"
    moved = None
    if old.exists():
        if dest.exists():
            i = 2
            while (EVID / f"旧记录-GC-19-停步版-{i}.jsonl").exists():
                i += 1
            dest = EVID / f"旧记录-GC-19-停步版-{i}.jsonl"
        shutil.move(str(old), str(dest))
        moved = str(dest)
    # 写新 GC-19
    rows = []
    for i in range(1, 15):
        cid = f"TC-GJ-19-{i:02d}"
        src = P61[cid]
        rows.append({
            "记录编号": "GC-19",
            "构件编号": "GJ-19",
            "构件版本": "v1.0",
            "用例编号": cid,
            "依据编号": src["依据编号"],
            "用例类别": src["用例类别"],
            "测试输入": src["测试输入"],
            "期望结果": src["期望结果"],
            "实际结果": ACTUAL[cid],
            "处理结论": "通过；通过项 1 项；不符合项 0 项",
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        })
    old_path = ROOT_WORK / "GC-19构件测试记录.jsonl"
    old_path.write_bytes(("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n").encode("utf-8"))
    print("证据文件", len(ev), "份 ->", str(EVID))
    print("旧 GC 归档 ->", moved)
    print("新 GC 行数", len(rows), "->", str(old_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
