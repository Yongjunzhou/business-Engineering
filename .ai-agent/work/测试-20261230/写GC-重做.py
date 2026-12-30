#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 GC-07（重做4，v1.2 源）与 GC-08（重做2，v1.2 源）构件测试记录。"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
WORK = REPO / ".ai-agent" / "work" / "测试-20261230"
COMP = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
GJ07 = COMP / "GJ-07 步骤卡与提示渲染件" / "61-构件测试用例.md"
GJ08 = COMP / "GJ-08 开工与批次管理程序" / "61-构件测试用例.md"
GJ08_RES = WORK / "测试-GJ-08" / "重做结果"
EXECUTOR = "测试执行人员 2026-12-30"


def parse_cases(md: Path) -> dict[str, dict]:
    text = md.read_text(encoding="utf-8")
    sec = text.split("## 3 测试用例", 1)[1].split("## 4 ", 1)[0]
    out: dict[str, dict] = {}
    cur = None
    for ln in sec.splitlines():
        s = ln.strip()
        if s.startswith("用例编号："):
            cur = {"用例编号": s.split("：", 1)[1].strip()}
            out[cur["用例编号"]] = cur
        elif cur is not None and any(s.startswith(k + "：") for k in ("依据编号", "用例类别", "用例名称", "测试输入", "期望结果")):
            k, v = s.split("：", 1)
            cur[k] = v.strip()
    return out


GJ07_ACTUAL = {
    "TC-GJ-07-01": ("重做4（v1.2 源）：人工核对 样例-重做/步骤卡/1-1.md（与源卡逐字节一致，sha d47bb4a7…c5d5）字段表 7 行 7/7 齐全，缺失 []；本步条文非空（854 字符）；步骤卡渲染.py 1-1 退出码 0，输出 7 项字段表、本步条文、运行信息（档型 doc-authoring，发卡 2026-12-30 16:40）与审查预告节。相符。", True),
    "TC-GJ-07-02": ("重做4（v1.2 源）：源渲染器 check_fields(缺字段复制件)=['停点标记']，缺 1 项判不符合；复制件 sha 2b214c10…301d，含停点标记行 False。相符。", True),
    "TC-GJ-07-03": ("重做4（v1.2 源）：46 张卡 1-1 至 7-4 连续且与期望一致；索引 count=46、steps=46 与卡文件一致，card_sha256 46/46 实算一致；逐卡 7 项字段 46/46、本步条文非空 46/46；抽查 1-1、4-7、7-1 字段齐全；步骤卡生成.py --check 退出码 0「通过；步骤卡 46 张与索引一致」；运行期读取处 L32 索引、L40 档型配置、L154 单张卡、L158 单卡指纹，「通用步骤表」「判据摘录」字样仅在模块说明 L5、L6。相符。", True),
    "TC-GJ-07-04": ("重做4（v1.2 源）：单步执行记录人工操作项 5 项≤5 项；步骤卡副本与源一致；判据 3 条；返工记录无，提示不清导致返工 0 次。相符。", True),
    "TC-GJ-07-05": ("重做4（v1.2 源）：超限步骤样例本步条文编号项 6 项>5 项（四层：输入 1、处理 3、输出 1、判据 1），提示词块载「本步人工操作项：6 项」；检出并判不符合。相符。", True),
    "TC-GJ-07-06": ("重做4（v1.2 源）：20 步总耗时 419 分钟，平均 20.95 分钟≤30；一次完成 19/20=95.0%≥95%；返工 1 次（内容缺项非提示不清），提示不清导致返工 0 次。相符。", True),
    "TC-GJ-07-07": ("重做4（v1.2 源）：入口名固定（GJ-06 01-doc-authoring、02-execution-sheet；步骤卡渲染.py ENTRIES=('/doc-authoring','/execution-sheet')）；档型枚举 01-档型配置.json name=doc-authoring；索引 1-1 行 card_sha256 d47bb4a7…c5d5 与实算一致 True；提示词块 5 占位符填满无残留；入口模板 03-入口模板.md 存在（73 行，13 占位符）；命令 步骤卡渲染.py 1-1 --entry /doc-authoring --profile doc-authoring 退出码 0，含 7 项字段、本步条文、运行信息与审查预告节；重做读数.py 07b 退出码 0 输出入口工具渲染开始块。相符。", True),
    "TC-GJ-07-08": ("重做4（v1.2 源）：3 次实跑均退出码 2、停入口、未出卡、列可用入口 /doc-authoring、/execution-sheet 与可用档型 doc-authoring（档型无匹配 no-such-profile；入口无匹配 /nonexistent-skill；缺步骤编号）；样例-重做/入口无匹配/五查运行台账.jsonl 3 行（profile_no_match run_id 20261230T164000-944e15 hash f4bea732ff401a04；entry_no_match 20261230T164004-5b0d86 hash cb4b577cc50c8ea2；entry_no_match 20261230T164007-bb07e4 hash deed5046c8d4f2b3）。相符。", True),
    "TC-GJ-07-09": ("重做4（v1.2 源）：索引 46 步 1-1 至 7-4 有序；逐张 render_step_card 46/46 成功。相符。", True),
    "TC-GJ-07-10": ("重做4（v1.2 源）：命令1 重做调用10.py（源模块加载缺卡夹具取 1-2）退出码 1，输出 [Errno 2] No such file or directory: …缺卡\\步骤卡\\1-2.md，未输出正文，停在 1-2 并指出缺失路径；命令2 步骤卡渲染.py 7-5 退出码 1「缺步骤卡：7-5；按 IF-02 停在当前步骤并列出缺项清单」（缺省运行台账追加 1 行 run_id 20261230T164028-c97db9）。两种情形均停步并指出缺项；移走已登记卡时输出系统报错文案照实记。相符。", True),
    "TC-GJ-07-11": ("重做4（v1.2 源）对照 GJ-36 清单 v1.1：原 14 行（Ledger、path_of、atomic_write_text、parse_tables、find_entry_file、manifest_path_for_binding、run_checks、step_list_dir、read_text、sha8、rel_path、default_guide_rel、manual_catalog_records、read_progress）一致；四模块导入成功；无命令入口脚本，命令分发 0 处与清单一致。但不一致：步骤卡渲染.py v1.2 新增 公共底座 门面调用（L91 import 公共底座；L95 公共底座.POLICY_VERSION；L97 公共底座.stage_review_classes；L98 公共底座.script_review_required）与 规则集视图 调用（L197 import 规则集视图；L199 规则集视图.render_prompt_block）。清单第 3 节 POLICY_VERSION（L43）调用点未列 GJ-07/步骤卡渲染.py，script_review_required（L101）未列，stage_review_classes（L103）未列；第 4 节无 render_prompt_block 行，未登记该接口与调用点 GJ-07/步骤卡渲染.py。核对脚本 核对接口清单.py 对源清单问题数 5，其中 4 项属本件（3 行门面调用点漏登、render_prompt_block 未登记；另 1 项公共底座.required_readings 未登记为 GJ-08/02-批次管理引擎.py 调用）。差异位置：GJ-36 01-公共底座组件接口清单.md 第 3 节三行与第 4 节。", False),
    "TC-GJ-07-12": ("重做4（v1.2 源）：4 次错误调用均退出码非 0、未出卡——命令1 缺步骤编号退 2「缺步骤编号；按 IF-01 停在入口并列出可用入口…」；命令2 接口名不符 render_step_card_v2 退 1「ValueError: 接口名不符：render_step_card_v2；停在当前步骤；由调用构件工具维护者修复后重试」；命令3 参数名不符 nonexistent_arg 退 1；命令4 空步骤编号退 1 缺步骤编号。样例-重做/接口缺失/五查运行台账.jsonl 3 行（run_id 20261230T164038-1e4b10 hash 5fb9178f6bf832e3；20261230T164045-ddf447 hash c08e5920d97c6413；20261230T164048-114545 hash 99aeb318cbd13b60）；缺省运行台账 11→13 行，新增 2 行（7-5 run_id 20261230T164028-c97db9 为 TC-10；命令2 run_id 20261230T164041-438eae hash 3fe348183e7995e5）。相符。", True),
}


def build07() -> None:
    cases = parse_cases(GJ07)
    rows = []
    for nn in range(1, 13):
        cid = f"TC-GJ-07-{nn:02d}"
        c = cases[cid]
        actual, ok = GJ07_ACTUAL[cid]
        rows.append({
            "记录编号": "GC-07", "构件编号": "GJ-07", "构件版本": "v1.2",
            "用例编号": cid, "依据编号": c["依据编号"], "用例类别": c["用例类别"],
            "测试输入": c["测试输入"], "期望结果": c["期望结果"],
            "实际结果": actual,
            "处理结论": ("通过；通过项 1 项；不符合项 0 项" if ok
                         else "不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-07-11"),
            "执行人员": EXECUTOR, "记录状态": "已登记",
        })
    p = WORK / "GC-07构件测试记录.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print("GC-07 rows", len(rows), "pass", sum(1 for r in rows if r["处理结论"].startswith("通过")))


def build08() -> None:
    cases = parse_cases(GJ08)
    rows = []
    for nn in range(1, 23):
        cid = f"TC-GJ-08-{nn:02d}"
        c = cases[cid]
        d = json.loads((GJ08_RES / f"{cid}.json").read_text(encoding="utf-8"))
        ok = d.get("判定") == "通过"
        actual = "重做2（v1.2 源）：" + "；".join(str(x) for x in (d.get("人工核对") or []))
        rows.append({
            "记录编号": "GC-08", "构件编号": "GJ-08", "构件版本": "v1.2",
            "用例编号": cid, "依据编号": c["依据编号"], "用例类别": c["用例类别"],
            "测试输入": c["测试输入"], "期望结果": c["期望结果"],
            "实际结果": actual,
            "处理结论": ("通过；通过项 1 项；不符合项 0 项" if ok
                         else f"不通过；通过项 0 项；不符合项 1 项；停在 {cid}"),
            "执行人员": EXECUTOR, "记录状态": "已登记",
        })
    p = WORK / "GC-08构件测试记录.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print("GC-08 rows", len(rows), "pass", sum(1 for r in rows if r["处理结论"].startswith("通过")))


if __name__ == "__main__":
    build07()
    build08()
