# -*- coding: utf-8 -*-
"""为 GJ-20 构件测试准备样例夹具（按 61-构件测试用例.md 第 2 章）。

样例根：.ai-agent/work/测试-20261230/测试-GJ-20/样例-重做/
任务根：完整、缺字段、步骤记录缺项、篡改、中断、不存在（不建）；
变异样例：变异-审查、变异-确认、变异-发布、变异-授权、变异-运行、变异-文档快照；
副本：副本/（GJ-20 三只程序副本，配合样例根下 GJ-36 公共底座程序副本使用）。
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "样例-重做"
REPO = HERE.parents[3]
SRC = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-20 过程记录格式与台账结构"
GJ36 = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"


def w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def sha8(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def chain_write(path: Path, records: list[dict]) -> None:
    prev = "genesis"
    lines = []
    for r in records:
        rec = dict(r)
        rec["prev"] = prev
        body = json.dumps({k: v for k, v in rec.items() if k != "hash"},
                          ensure_ascii=False, sort_keys=True)
        rec["hash"] = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        prev = rec["hash"]
        lines.append(json.dumps(rec, ensure_ascii=False, sort_keys=True))
    w(path, "\n".join(lines) + "\n")


def step_docs(step: str, read_rows: list[str], out_rel: str, out_name: str,
              receipt_kind: str, with_mutations: bool = True) -> None:
    sd = ROOT_FULL / step
    w(sd / "D-5-1-研读记录.md",
      f"# 研读记录 D-5-1（步骤 {step}）\n\n"
      "| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
      "|---|---|---|---|---|---|\n" + "\n".join(read_rows) + "\n")
    md = (
        f"# 生成说明 D-5-2（步骤 {step}）\n\n"
        "## 生成说明\n\n"
        "| 项 | 内容 |\n|---|---|\n"
        f"| 产出位置 | {out_rel} |\n"
        "| 依据类别 | 规则集 |\n"
        "| 依据来源 | 必读依据/依据-01.md 第 2 行、必读依据/依据-02.md 第 2 行 |\n"
        "| 落实方式 | 逐条把规则写进正文对应节 |\n"
        "| 取舍与未落项 | 无 |\n"
        "| 待确认 | 无 |\n"
    )
    if with_mutations:
        md += (
            "\n## 修改处置表\n\n"
            "| 编号 | 来源路次 | 问题 | 处置 | 证据位置 | 指纹变化 |\n"
            "|---|---|---|---|---|---|\n"
            "| M-01 | 审查路 A | 证据表缺行号 | 补行号列 | 审查台账.jsonl:1 | dddddddd→dddddddd |\n"
        )
    w(sd / "D-5-2-生成说明.md", md)
    if receipt_kind == "D-5-3":
        w(sd / "D-5-3-审查回执.md",
          f"# 审查回执 D-5-3（步骤 {step}）\n\n"
          "| 类别 | 轮次 | 路次 | 被审件指纹 | 结论 | 发现清单 |\n"
          "|---|---|---|---|---|---|\n"
          "| 基于语义的规则复核 | 1 | A | r1a00001 | 通过 | 无 |\n"
          "| 基于脚本的规则复核 | 1 | B | r1b00002 | 通过 | 无 |\n")
    else:
        w(sd / "执行单回执.md",
          f"# 执行单回执（步骤 {step}）\n\n"
          "| 类别 | 轮次 | 路次 | 被审件指纹 | 结论 | 发现清单 |\n"
          "|---|---|---|---|---|---|\n"
          "| 执行单回执 | 1 | A | exec4301 | 通过 | 无 |\n")
    w(sd / out_name,
      f"# 报告（步骤 {step} 产出）\n\n本步骤产出正文节。\n")


def build_complete(root: Path) -> None:
    global ROOT_FULL
    ROOT_FULL = root
    root.mkdir(parents=True, exist_ok=True)

    # 必读依据与清单
    a1 = ("# 依据 01\n"
          "规则一：正本按阶段与步骤组织，步骤目录名即步号。\n"
          "规则二：每步写齐读据、产出、生成说明与回执四项。\n"
          "规则三：记录在事项发生时当场写入，时间戳由程序取。\n")
    a2 = ("# 依据 02\n"
          "规则四：证据位置写成文件与行号。\n"
          "规则五：篡改一行即检出链断。\n"
          "规则六：断点回读给出当前步与最近事件。\n")
    w(root / "必读依据" / "依据-01.md", a1)
    w(root / "必读依据" / "依据-02.md", a2)
    fp1 = sha8(root / "必读依据" / "依据-01.md")
    fp2 = sha8(root / "必读依据" / "依据-02.md")
    w(root / "必读依据清单.md",
      "# 必读依据清单\n\n"
      "| 编号 | 文件 | 行段 |\n|---|---|---|\n"
      "| 依据-01 | 必读依据/依据-01.md | 1-4 |\n"
      "| 依据-02 | 必读依据/依据-02.md | 1-4 |\n")

    # 批次状态与工作项状态
    w(root / "批次状态.json", json.dumps({
        "active": True, "model_version": "4.0", "batch": "B-GJ20-01",
        "work_item": "WI-001", "focus": "WI-001",
        "current_step": "4.2", "step_dir": "4.2", "step_views": [],
    }, ensure_ascii=False, indent=2) + "\n")
    w(root / "工作项状态.json", json.dumps({
        "focus": "WI-001",
        "work_items": {
            "WI-001": {
                "work_item": "WI-001", "document": "报告.md", "mode": "常规",
                "batch": "B-GJ20-01", "status": "active", "focus": True,
                "created_at": "2026-12-29 08:50:00",
                "events": [
                    {"event": "open", "mode": "常规", "session": "S-01", "ts": "2026-12-29 08:50:00"},
                    {"event": "step_start", "step": "4.2", "session": "S-01", "ts": "2026-12-29 09:00:00"},
                ],
            }
        },
    }, ensure_ascii=False, indent=2) + "\n")

    # 步骤目录与过程记录
    step_docs("4.2",
              ["| 依据-01 | 必读依据/依据-01.md | 1-4 | 正本按阶段与步骤组织 | 4.2 节首 | RD-42-01 |",
               "| 依据-02 | 必读依据/依据-02.md | 1-4 | 证据位置写成文件与行号 | 4.2 节证据表 | RD-42-02 |"],
              "4.2/报告-4.2.md", "报告-4.2.md", "D-5-3")
    step_docs("4.3",
              ["| 依据-01 | 必读依据/依据-01.md | 2-4 | 记录当场写入 | 4.3 节首 | RD-43-01 |",
               "| 依据-02 | 必读依据/依据-02.md | 2-4 | 篡改一行即检出链断 | 4.3 节核对表 | RD-43-02 |"],
              "4.3/报告-4.3.md", "报告-4.3.md", "执行单回执", with_mutations=False)

    # 取证事件.jsonl（read + write + publish）
    ev = [
        {"event": "read", "read_id": "RD-42-01", "会话号": "S-01", "session": "S-01",
         "step": "4.2", "file": "必读依据/依据-01.md", "lines": "1-4", "quote_line": 2,
         "quote": "规则一：正本按阶段与步骤组织，步骤目录名即步号。", "fp": fp1,
         "intent": "依据条款引用", "ts": "2026-12-29 09:01:00"},
        {"event": "read", "read_id": "RD-42-02", "会话号": "S-01", "session": "S-01",
         "step": "4.2", "file": "必读依据/依据-02.md", "lines": "1-4", "quote_line": 2,
         "quote": "规则四：证据位置写成文件与行号。", "fp": fp2,
         "intent": "依据条款引用", "ts": "2026-12-29 09:02:00"},
        {"event": "write", "file": "4.2/报告-4.2.md", "fp": "dddddddd", "prev_fp": "",
         "step": "4.2", "会话号": "S-01", "tool": "Write",
         "ts": "2026-12-29 09:10:00", "ts_full": "2026-12-29 09:10:00"},
        {"event": "publish", "file": "4.2/报告-4.2.md", "out": "4.2/报告-4.2.md",
         "fp": "dddddddd", "prev_fp": "", "step": "4.2", "会话号": "S-01",
         "tool": "发布代理", "ts": "2026-12-29 09:11:00", "ts_full": "2026-12-29 09:11:00"},
        {"event": "read", "read_id": "RD-43-01", "会话号": "S-01", "session": "S-01",
         "step": "4.3", "file": "必读依据/依据-01.md", "lines": "2-4", "quote_line": 4,
         "quote": "规则三：记录在事项发生时当场写入，时间戳由程序取。", "fp": fp1,
         "intent": "依据条款引用", "ts": "2026-12-29 09:31:00"},
        {"event": "read", "read_id": "RD-43-02", "会话号": "S-01", "session": "S-01",
         "step": "4.3", "file": "必读依据/依据-02.md", "lines": "2-4", "quote_line": 3,
         "quote": "规则五：篡改一行即检出链断。", "fp": fp2,
         "intent": "依据条款引用", "ts": "2026-12-29 09:32:00"},
        {"event": "write", "file": "4.3/报告-4.3.md", "fp": "ffffffff", "prev_fp": "",
         "step": "4.3", "会话号": "S-01", "tool": "Write",
         "ts": "2026-12-29 09:40:00", "ts_full": "2026-12-29 09:40:00"},
        {"event": "publish", "file": "4.3/报告-4.3.md", "out": "4.3/报告-4.3.md",
         "fp": "ffffffff", "prev_fp": "", "step": "4.3", "会话号": "S-01",
         "tool": "发布代理", "ts": "2026-12-29 09:41:00", "ts_full": "2026-12-29 09:41:00"},
    ]
    chain_write(root / "取证事件.jsonl", ev)

    # 审查台账.jsonl：两条带哈希链记录
    chain_write(root / "审查台账.jsonl", [
        {"event": "review", "step": "4.2", "class": "基于语义的规则复核", "route": "A",
         "round": 1, "receipt": "D-5-3-审查回执.md", "receipt_fp": "r1a00001",
         "document": "报告.md", "stage": "4", "ts": "2026-12-29 09:15:00"},
        {"event": "review", "step": "4.2", "class": "基于脚本的规则复核", "route": "B",
         "round": 1, "receipt": "D-5-3-审查回执.md", "receipt_fp": "r1b00002",
         "document": "报告.md", "stage": "4", "ts": "2026-12-29 09:18:00"},
    ])
    chain_write(root / "子代理台账.jsonl", [
        {"event": "agent_done", "agent_id": "AGT-01", "step": "4.2", "route": "A",
         "ts": "2026-12-29 09:14:30"},
    ])
    chain_write(root / "五查运行台账.jsonl", [
        {"event": "check", "role": "五查", "batch": "B-GJ20-01", "step": "4.2",
         "nonce": "n-01", "ts": "2026-12-29 09:05:00"},
        {"event": "issue_fix", "受理编号": "SL-20261229-01",
         "问题描述": "样例问题：表格列数与表头不符", "排查记录": "定位到 4.2 节表2 第3行",
         "处置原因": "列数漏写", "处置结果": "已改正并复核通过", "step": "4.2",
         "ts": "2026-12-29 09:08:00"},
    ])
    chain_write(root / "构件生成运行台账.jsonl", [
        {"记录编号": "GC-20", "时刻": "2026-12-29T09:00:00", "事项": "GJ-20 样例运行",
         "结果": "通过", "操作角色": "测试执行人员"},
    ])
    chain_write(root / "快照索引.jsonl", [
        {"event": "snapshot", "document": "报告.md", "fp": "snap0001",
         "snapshot": "快照/报告-v0.9.md", "ts": "2026-12-29 08:55:00"},
        {"event": "snapshot", "document": "4.2/报告-4.2.md", "fp": "dddddddd",
         "snapshot": "快照/报告-4.2-v1.0.md", "ts": "2026-12-29 09:12:00"},
    ])
    chain_write(root / "文档登记.jsonl", [
        {"event": "register", "document": "报告.md", "version": "v1.0",
         "manager": "提交文档", "step": "4.2", "ts": "2026-12-29 09:12:30"},
    ])
    chain_write(root / "提交历史.jsonl", [
        {"event": "commit", "op_id": "OP-001", "document": "报告.md", "base": "v0.9",
         "new": "v1.0", "kind": "修订", "ts": "2026-12-29 09:13:00"},
    ])
    chain_write(root / "发布回执.jsonl", [
        {"event": "publish", "document": "4.2/报告-4.2.md", "fp": "dddddddd",
         "版本号": "v1.0", "发布包哈希": "eeeeeeee", "发布人": "发布代理",
         "发布时刻": "2026-12-29 09:11:30", "step": "4.2", "work_item": "WI-001",
         "base": "v0.9", "read_id": "RD-42-01", "stage": "4", "revision": "R1",
         "reason": "步骤 4.2 发布", "session": "S-01", "ts": "2026-12-29 09:11:30"},
        {"event": "publish", "document": "4.3/报告-4.3.md", "fp": "ffffffff",
         "版本号": "v1.0", "发布包哈希": "01010101", "发布人": "发布代理",
         "发布时刻": "2026-12-29 09:41:30", "step": "4.3", "work_item": "WI-001",
         "base": "v0.9", "read_id": "RD-43-01", "stage": "4", "revision": "R1",
         "reason": "步骤 4.3 发布", "session": "S-01", "ts": "2026-12-29 09:41:30"},
    ])
    chain_write(root / "提示词事件.jsonl", [
        {"event": "prompt_inject", "session": "S-01", "step": "4.2", "view": "01",
         "ts": "2026-12-29 09:00:30"},
    ])
    chain_write(root / "确认事件.jsonl", [
        {"event": "veto", "kind": "gate", "step": "4.2", "artifact": "报告-4.2.md",
         "document": "报告.md", "artifact_fp": "dddddddd", "artifact_wfp": "11112222",
         "confirmer": "张确认", "answer": "不同意，需补数据", "source": "对话框",
         "note": "按意见修改后再签", "nonce": "nc-0001", "stop_id": "S-4.2",
         "segment": "SA-0001", "ts": "2026-12-29 09:20:00", "review_opinion": "补数据",
         "padding_count": 0, "template": "10-否决登记.md", "template_fp": "tpl00001"},
        {"event": "grant", "kind": "exemption", "step": "4.2", "artifact": "报告-4.2.md",
         "document": "报告.md", "artifact_fp": "dddddddd", "artifact_wfp": "11112222",
         "confirmer": "张确认", "answer": "同意", "source": "对话框", "note": "授权登记",
         "nonce": "nc-0002", "stop_id": "", "segment": "SA-0001",
         "ts": "2026-12-29 09:21:00", "review_opinion": "无异议", "padding_count": 0,
         "template": "人签件-授权.md", "template_fp": "tpl00002",
         "受理编号": "SQ-20261229-01", "申请人": "李主笔", "事项": "发布豁免",
         "裁定": "同意", "授权范围": "4.2 节发布", "期限": "2026-12-29",
         "确认人": "张确认", "日期": "2026-12-29"},
        {"event": "confirm", "kind": "gate", "step": "4.2", "artifact": "报告-4.2.md",
         "document": "报告.md", "artifact_fp": "dddddddd", "artifact_wfp": "11112222",
         "confirmer": "张确认", "answer": "同意", "source": "对话框",
         "note": "修改后确认通过", "nonce": "nc-0003", "stop_id": "S-4.2",
         "segment": "SA-0001", "ts": "2026-12-29 09:25:00", "review_opinion": "无异议",
         "padding_count": 0, "template": "人签件-4.2.md", "template_fp": "tpl00003"},
        {"event": "confirm", "kind": "gate", "step": "4.3", "artifact": "报告-4.3.md",
         "document": "报告.md", "artifact_fp": "ffffffff", "artifact_wfp": "33334444",
         "confirmer": "张确认", "answer": "同意", "source": "对话框",
         "note": "4.3 确认通过", "nonce": "nc-0004", "stop_id": "S-4.3",
         "segment": "SA-0002", "ts": "2026-12-29 09:55:00", "review_opinion": "无异议",
         "padding_count": 0, "template": "人签件-4.3.md", "template_fp": "tpl00004"},
    ])
    chain_write(root / "停点台账.jsonl", [
        {"event": "stop_veto", "work_item": "WI-001", "step": "4.2", "stop_id": "S-4.2",
         "round": 1, "round_no": 1, "confirmer": "张确认", "answer": "不同意，需补数据",
         "evidence": "nc-0001", "ts": "2026-12-29 09:20:00"},
        {"event": "stop_sign", "work_item": "WI-001", "step": "4.2", "stop_id": "S-4.2",
         "round": 2, "confirmer": "张确认", "ts": "2026-12-29 09:25:00"},
        {"event": "stop_sign", "work_item": "WI-001", "step": "4.3", "stop_id": "S-4.3",
         "round": 1, "confirmer": "张确认", "ts": "2026-12-29 09:55:00"},
    ])
    chain_write(root / "红牌台账.jsonl", [
        {"event": "issue", "card_id": "RC-001", "rule": "01-11", "reason": "段超长",
         "step": "4.2", "ts": "2026-12-29 09:06:00"},
        {"event": "close", "card_id": "RC-001", "step": "4.2", "ts": "2026-12-29 09:09:00"},
    ])

    # 退役归档相关三件（TC-GJ-20-18 输入）
    w(root / "退役清单.md",
      "# 退役清单\n\n| 项 | 归档位置 | 断链核对 |\n|---|---|---|\n"
      "| 报告.md v1.0 | 档案/报告-v1.0/ | 链完整 |\n")
    w(root / "停用决定.md",
      "# 停用决定\n\n停用对象：样例工具；在编批次 0；停用登记：DY-20261229-01。\n")
    w(root / "在编批次清单.md",
      "# 在编批次清单\n\n| 批次 | 状态 |\n|---|---|\n| 无 | 0 |\n")


def mutate_file(path: Path, line_no: int, key: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[line_no - 1])
    del rec[key]
    lines[line_no - 1] = json.dumps(rec, ensure_ascii=False, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    if SAMPLE.exists():
        shutil.rmtree(SAMPLE)
    SAMPLE.mkdir(parents=True)

    # 任务根-完整
    build_complete(SAMPLE / "任务根-完整")

    # 任务根-缺字段：确认事件.jsonl 有一条已链记录，供追加缺字段被拒
    qf = SAMPLE / "任务根-缺字段"
    qf.mkdir(parents=True)
    src_lines = (SAMPLE / "任务根-完整" / "确认事件.jsonl").read_text(encoding="utf-8").splitlines()
    w(qf / "确认事件.jsonl", "\n".join(src_lines[:1]) + "\n")

    # 任务根-步骤记录缺项：4.2 步缺生成说明 D-5-2
    qx = SAMPLE / "任务根-步骤记录缺项"
    build_complete(qx)
    (qx / "4.2" / "D-5-2-生成说明.md").unlink()
    # 该样例只用于缺项核对，去掉多余 4.3 步以外不影响；保留全部其余文件与记录

    # 任务根-篡改：复制完整样例，改确认事件.jsonl 第 2 行字段不改哈希
    qm = SAMPLE / "任务根-篡改"
    shutil.copytree(SAMPLE / "任务根-完整", qm)
    lines = (qm / "确认事件.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["answer"] = "不同意"
    lines[1] = json.dumps(rec, ensure_ascii=False, sort_keys=True)
    w(qm / "确认事件.jsonl", "\n".join(lines) + "\n")

    # 任务根-中断：步骤 4.2 中途终止
    zd = SAMPLE / "任务根-中断"
    build_complete(zd)
    (zd / "4.2" / "D-5-3-审查回执.md").unlink()
    w(zd / "批次状态.json", json.dumps({
        "active": True, "model_version": "4.0", "batch": "B-GJ20-02",
        "work_item": "WI-002", "focus": "WI-002",
        "current_step": "4.2", "step_dir": "4.2", "step_views": [],
    }, ensure_ascii=False, indent=2) + "\n")
    w(zd / "工作项状态.json", json.dumps({
        "focus": "WI-002",
        "work_items": {
            "WI-002": {
                "work_item": "WI-002", "document": "报告.md", "mode": "常规",
                "batch": "B-GJ20-02", "status": "active", "focus": True,
                "created_at": "2026-12-29 10:55:00",
                "events": [
                    {"event": "open", "mode": "常规", "session": "S-02", "ts": "2026-12-29 10:55:00"},
                    {"event": "step_start", "step": "4.2", "session": "S-02", "ts": "2026-12-29 11:00:00"},
                    {"event": "write", "file": "4.2/报告-4.2.md", "session": "S-02", "ts": "2026-12-29 11:04:00"},
                ],
            }
        },
    }, ensure_ascii=False, indent=2) + "\n")

    # 变异样例（六份，均从完整样例复制后改）
    muts = {
        "变异-审查": [("审查台账.jsonl", 1, "round")],
        "变异-确认": [("确认事件.jsonl", 3, "answer")],
        "变异-发布": [("发布回执.jsonl", 1, "发布人"), ("文档登记.jsonl", 1, "version")],
        "变异-授权": [("确认事件.jsonl", 2, "受理编号"), ("红牌台账.jsonl", 1, "card_id")],
        "变异-运行": [("五查运行台账.jsonl", 2, "受理编号"), ("构件生成运行台账.jsonl", 1, "操作角色")],
        "变异-文档快照": [("文档登记.jsonl", 1, "version"), ("快照索引.jsonl", 1, "snapshot")],
    }
    for name, ops in muts.items():
        d = SAMPLE / name
        shutil.copytree(SAMPLE / "任务根-完整", d)
        for fn, ln, key in ops:
            mutate_file(d / fn, ln, key)

    # 副本：GJ-20 三只程序副本；样例根下放 GJ-36 公共底座程序副本（TC-20 执行时移走）
    fb = SAMPLE / "副本"
    fb.mkdir(parents=True)
    for fn in ("台账读写.py", "批次状态.py", "工作项状态.py"):
        shutil.copy2(SRC / fn, fb / fn)
    shutil.copytree(GJ36, SAMPLE / "GJ-36 公共底座程序",
                    ignore=shutil.ignore_patterns("__pycache__"))

    print("夹具已生成：", SAMPLE)
    for p in sorted(SAMPLE.iterdir()):
        print(" -", p.name)


if __name__ == "__main__":
    main()
