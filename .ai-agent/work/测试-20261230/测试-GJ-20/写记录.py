# -*- coding: utf-8 -*-
"""按 61-构件测试用例.md 原文取八项，汇总实际结果并写出 GC-20 构件测试记录。"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
CASE_FILE = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-20 过程记录格式与台账结构" / "61-构件测试用例.md"
OUT = REPO / ".ai-agent" / "work" / "测试-20261230" / "GC-20构件测试记录.jsonl"

FAIL_CASES = {"TC-GJ-20-02", "TC-GJ-20-06", "TC-GJ-20-10", "TC-GJ-20-12", "TC-GJ-20-15", "TC-GJ-20-22"}

ACTUAL = {
    "TC-GJ-20-01": "命令退出码 0，输出「6 9 True True」；PROCESS_RECORD_CLASSES 6 类（读据、产出、生成说明、回执、修改处置表、确认事件），LEDGER_CLASSES 9 类（审查台账、子代理台账、运行台账、取证事件、快照索引、文档登记、文件指纹登记、钩子记录、授权事件台账），open_state 与 new_work_item 可调用 True/True；人工点件 任务根-完整 六类过程记录落点逐类在册、九类台账 13 只承载文件均存在非空，缺类数 0；相符",
    "TC-GJ-20-02": "命令退出码 1，抛 KeyError: '未知台账类别：确认事件'（台账读写.py 第 66 行 files_of），未进入必备字段校验，未抛 ValueError 报缺必备字段；补充核对以 file_name=确认事件.jsonl 调 append_record 抛 ValueError「确认事件.jsonl 缺必备字段：confirmer、nonce、answer、artifact_fp」，确认事件.jsonl 追加前后 sha8 eca83385、行数 1 未变；差异：类别名「确认事件」不被 files_of 接受；不通过",
    "TC-GJ-20-03": "人工核对 任务根-步骤记录缺项：步骤 4.2 四项 读据有、产出有、生成说明无（缺 D-5-2-生成说明.md）、回执有，缺项 1 处；4.3 四项齐全；read_id RD-42-01、RD-42-02、RD-43-01、RD-43-02 均在取证事件.jsonl 查到 read 事件且引句与源行一致；编造记录 0 处、事后补记 0 处；检出缺项 1 处即判不符合（核对不通过）；与期望相符",
    "TC-GJ-20-04": "人工核对 任务根-完整：应做步骤 4.2、4.3 共 2 步，完成 2 步，应做步骤完成率 2/2=100%；必读依据 依据-01、依据-02 每步均有 read 事件，覆盖 4/4，必读依据读据齐全率 100%；D-5-1 所列 4 个 read_id 均查取证事件且引句与源行一致，编造记录 0 处；read 事件时刻早于本步写入时刻，事后补记记录 0 处；相符",
    "TC-GJ-20-05": "命令退出码 0，追加成功；审查台账.jsonl 由 2 行增至 3 行，第 3 行 receipt_fp=abc12345、prev=49e1c22b11ffc792（第 2 行 hash）、hash=60f3d8b24ade0cfb；verify(任务根-完整, 审查台账) 返回 [] 链完整；前两条 sha8 77685890 追加前后一致，旧记录不变；locate 返回 审查台账.jsonl:1、:2、:3；中断导致进度或证据丢失 0 项；相符",
    "TC-GJ-20-06": "命令退出码 1，抛 KeyError: '未知台账类别：确认事件'（台账读写.py 第 117 行 verify 调 files_of 第 66 行），未返回文件、行号与错型清单；补充核对 verify(任务根-篡改, 授权事件台账) 返回 [('确认事件.jsonl', 2, 'hash')] 检出链断（夹具为确认事件.jsonl 第 2 行 answer 改值不改哈希）；差异：类名「确认事件」不被 files_of 接受；不通过",
    "TC-GJ-20-07": "命令退出码 0，输出 {'current_step': '4.2', 'step_dir': '4.2', 'work_item': 'WI-002', 'status': 'active', 'last_event': 'write', 'last_event_ts': '2026-12-29 11:04:00'}，六项齐全；换工作目录 /tmp 以绝对路径重读同一任务根读数一致；中断样例保留进度与证据，丢失 0 项；相符",
    "TC-GJ-20-08": "命令退出码 0，输出 ['审查台账.jsonl:1', '审查台账.jsonl:2', '审查台账.jsonl:3']，3 条命中记录逐条带 _file=审查台账.jsonl 与 _line=1/2/3，证据定位到文件路径与行段；相符",
    "TC-GJ-20-09": "命令退出码 0，输出「1 ['文档登记.jsonl:1']」；文档登记类按 document=报告、step=4.2 命中 1 条，定位 文档登记.jsonl:1 带 _file 与 _line；记录按文档、阶段（4）、步骤（4.2）三级索引存放；相符",
    "TC-GJ-20-10": "命令退出码 0，未抛异常；执行前 样例/任务根-不存在 不存在，执行后由 Ledger.append 建出目录并写入 审查台账.jsonl 1 行（hash e098e30c040b1107、run_id 20261230T084353-22706d）；期望抛出写入失败异常退出码非零并停在当前步骤，实际写入成功退出码 0；差异：append_record 未核任务根存在，Ledger.append 建父目录成功写入；不通过",
    "TC-GJ-20-11": "命令退出码 0，输出审查台账 3 条（审查台账.jsonl 行 1、2、3），每条带 _file 与 _line；行 1 round=1 route=A、行 2 round=1 route=B（按审查轮次与路次入账），行 3 为 TC-GJ-20-05 按用例命令追加的记录（无 round/route）；相符",
    "TC-GJ-20-12": "命令退出码 1，抛 KeyError: '未知台账类别：确认事件'（台账读写.py 第 95 行 read_class 调 files_of 第 66 行），未输出确认事件入账与存储路径；补充核对以台账类别 授权事件台账 读到 确认事件.jsonl 4 条（event=veto/grant/confirm/confirm，均带 ts 与 document=报告.md），停点台账.jsonl 行 1 有 event=stop_veto（stop_id=S-4.2、round=1、confirmer=张确认、answer=不同意，需补数据、evidence=nc-0001）字段照 GJ-19；差异：类名「确认事件」不在 files_of 接受类别；不通过",
    "TC-GJ-20-13": "命令退出码 0，输出 ['文档登记.jsonl', '提交历史.jsonl'] ['发布回执.jsonl']；发布回执.jsonl 归文件指纹登记、文档登记.jsonl 归文档登记；相符",
    "TC-GJ-20-14": "命令退出码 0，输出 ['审查台账.jsonl:1', '审查台账.jsonl:2']；四项限定 document=报告、stage=4、step=4.2、item=review 命中 2 条，给出文件路径与行段；四项全空时补充核对返回 3 条，不作限制；相符",
    "TC-GJ-20-15": "命令退出码 1，抛 KeyError: '未知台账类别：确认事件'（台账读写.py 第 117 行 verify 调 files_of 第 66 行），未输出文件、行号与错型清单；补充核对 verify(任务根-篡改, 授权事件台账) 返回 [('确认事件.jsonl', 2, 'hash')]，verify(任务根-篡改, 审查台账) 返回 []；差异同 TC-GJ-20-06；不通过",
    "TC-GJ-20-16": "命令退出码 0，输出授权事件台账 9 条（确认事件.jsonl 4、停点台账.jsonl 3、红牌台账.jsonl 2），每条带 _file 与 _line；确认事件.jsonl 行 2 授权记录受理编号 SQ-20261229-01、确认人 张确认实名，未实名 0；相符",
    "TC-GJ-20-17": "命令退出码 0，输出运行台账 3 条（五查运行台账.jsonl 2、构件生成运行台账.jsonl 1），每条带 _file 与 _line；五查运行台账.jsonl 行 2 问题处置记录受理编号 SL-20261229-01、排查记录「定位到 4.2 节表2 第3行」、处置原因「列数漏写」、处置结果「已改正并复核通过」；相符",
    "TC-GJ-20-18": "命令退出码 0，输出 ['文档登记.jsonl', '提交历史.jsonl'] ['快照索引.jsonl']；补充核对 文档登记链 []、快照索引链 []（断链 0），文档登记记录 报告.md v1.0 与快照索引记录 2 条在册；退役清单 1 项逐项核对归档位置与链完整，停用决定在编批次 0、停用登记 DY-20261229-01，在编批次清单 0；相符",
    "TC-GJ-20-19": "命令退出码 0，输出 1.3（公共底座.POLICY_VERSION）；补充核对 批次状态 取 公共底座.POLICY_VERSION、脚本底座 execution_discipline_hash/process_doc_path/sha8 与 规则集视图.step_views 可调用；三只程序只做形式与公共能力并留记录，不判语义、不代确认；相符",
    "TC-GJ-20-20": "命令退出码 1，报 ModuleNotFoundError: No module named '脚本底座'（副本/台账读写.py 第 21 行）；样例根下 GJ-36 公共底座程序已移走；导入报错退出码非零，按未通过处理并留调用记录；相符",
    "TC-GJ-20-21": "命令1（原输入）退出码 0，输出审查台账 3 条（行 1 round=1 route=A、行 2 round=1 route=B，带 _file/_line）；命令2（变异样例 变异-审查）退出码 0 输出 3 条，行 1 缺 round；verify(变异-审查, 审查台账) 返回 [('审查台账.jsonl', 1, 'hash')]，字段核对列出 审查台账.jsonl 行 1 缺必备字段 round；变异样例按未通过处理并列出缺项（round）与不一致（哈希不符）明细；相符",
    "TC-GJ-20-22": "命令1（原输入）退出码 1 抛 KeyError: '未知台账类别：确认事件'，命令2（变异样例 变异-确认）退出码 1 同抛 KeyError，均未输出确认事件入账与存储路径；补充核对 verify(变异-确认, 授权事件台账) 返回 [('确认事件.jsonl', 3, 'hash')]，字段核对列出 确认事件.jsonl 行 3 缺必备字段 answer；正例输出缺失，变异明细可列，差异同 TC-GJ-20-12；不通过",
    "TC-GJ-20-23": "命令（原输入）退出码 0，输出 ['文档登记.jsonl', '提交历史.jsonl'] ['发布回执.jsonl']；变异样例 变异-发布：verify(…, 文件指纹登记) 返回 [('发布回执.jsonl', 1, 'hash')]，verify(…, 文档登记) 返回 [('文档登记.jsonl', 1, 'hash')]，字段核对列出 发布回执.jsonl 行 1 缺必备字段 发布人、文档登记.jsonl 行 1 缺必备字段 version；变异样例按未通过处理并列出缺项与不一致明细；相符",
    "TC-GJ-20-24": "命令（原输入）退出码 0，输出授权事件台账 9 条带 _file/_line（含受理编号 SQ-20261229-01、实名确认人张确认）；变异样例 变异-授权 read_class 仍输出 9 条，verify(…, 授权事件台账) 返回 [('确认事件.jsonl', 2, 'hash'), ('红牌台账.jsonl', 1, 'hash')]，字段核对列出 红牌台账.jsonl 行 1 缺必备字段 card_id，授权八项核对列出 确认事件.jsonl 行 2（event=grant）缺 受理编号；变异样例按未通过处理并列出缺项与不一致明细；相符",
    "TC-GJ-20-25": "命令1（原输入）退出码 0，输出运行台账 3 条带 _file/_line（行 2 含受理编号 SL-20261229-01、处置原因、处置结果）；命令2（变异样例 变异-运行）退出码 0 输出 3 条；verify(…, 运行台账) 返回 [('五查运行台账.jsonl', 2, 'hash'), ('构件生成运行台账.jsonl', 1, 'hash')]，字段核对列出 构件生成运行台账.jsonl 行 1 缺必备字段 操作角色，问题处置栏核对列出 五查运行台账.jsonl 行 2 缺 受理编号；变异样例按未通过处理并列出缺项与不一致明细；相符",
    "TC-GJ-20-26": "命令退出码 0，输出 ['文档登记.jsonl', '提交历史.jsonl'] ['快照索引.jsonl']；变异样例 变异-文档快照：verify(…, 文档登记) 返回 [('文档登记.jsonl', 1, 'hash')]，verify(…, 快照索引) 返回 [('快照索引.jsonl', 1, 'hash')]，字段核对列出 文档登记.jsonl 行 1 缺必备字段 version、快照索引.jsonl 行 1 缺必备字段 snapshot；配合 任务根-完整 退役清单 1 项、停用决定（在编批次 0、停用登记 DY-20261229-01）与在编批次清单（0）核对；变异样例按未通过处理并列出缺项与不一致明细；相符",
}


def parse_cases() -> dict[str, dict]:
    text = CASE_FILE.read_text(encoding="utf-8")
    cases: dict[str, dict] = {}
    cur: dict = {}
    for line in text.splitlines():
        if line.startswith("用例编号："):
            cur = {"用例编号": line.split("：", 1)[1].strip()}
            cases[cur["用例编号"]] = cur
        elif cur and line.startswith("依据编号："):
            cur["依据编号"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("用例类别："):
            cur["用例类别"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("测试输入："):
            cur["测试输入"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("期望结果："):
            cur["期望结果"] = line.split("：", 1)[1].strip()
        elif cur and line.startswith("对应记录："):
            cur = {}
    return cases


def main() -> None:
    cases = parse_cases()
    assert len(cases) == 26, len(cases)
    lines = []
    for i in range(1, 27):
        tid = f"TC-GJ-20-{i:02d}"
        c = cases[tid]
        passed = tid not in FAIL_CASES
        rec = {
            "记录编号": "GC-20",
            "构件编号": "GJ-20",
            "构件版本": "v1.0",
            "用例编号": tid,
            "依据编号": c["依据编号"],
            "用例类别": c["用例类别"],
            "测试输入": c["测试输入"],
            "期望结果": c["期望结果"],
            "实际结果": ACTUAL[tid],
            "处理结论": ("通过；通过项 1 项；不符合项 0 项" if passed
                         else f"不通过；通过项 0 项；不符合项 1 项；停在 {tid}"),
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("写出", OUT, "行数", len(lines))


if __name__ == "__main__":
    main()
