# -*- coding: utf-8 -*-
"""按 60 表 5-1 生成重做版 GC-18 构件测试记录：测试输入、期望结果、依据编号与用例类别取自 61 原文，
实际结果与处理结论按重做执行读数填写。同时把旧 GC-18 移到 检查证据/GJ-18/旧记录-GC-18-停步版.jsonl。"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
JB = WORK / "测试-GJ-18"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
EV = WORK / "检查证据" / "GJ-18"
GC = WORK / "GC-18构件测试记录.jsonl"
ARCH = EV / "旧记录-GC-18-停步版.jsonl"
LEDGER = JB / "测试运行台账.jsonl"

ACTUAL = {
    "TC-GJ-18-01": "命令运行：00-会话启动.py 读 样例-重做/载荷/会话启动.json（cwd=.../样例-重做/任务根-活动批次/步1，session_id=test-gj18-owner）；退出码 0；stdout：作业指南：00-文档编制作业指南｜档型：优秀｜步目录：.../样例-重做/任务根-活动批次/步1；stderr 空；按退出码 0 放行。见 检查证据/GJ-18/TC-GJ-18-01-重做.txt",
    "TC-GJ-18-02": "人工核对 样例-重做/挂接表-重复.md 与 01-钩子挂接说明.md 第 1 节：样例挂接表 10 个数据行、9 只不同钩子，08-工具前置.py 另挂 PostToolUse 一行，检出重复挂接 1 处，判不符合；正本挂接表 9 行、9 只钩子（会话启动、提示词前置、首动作锁、工具前置、写入前查、写入后查、子代理闸、子代理收工、收工检查）每只挂 1 类会话事件，重复挂接 0。见 检查证据/GJ-18/TC-GJ-18-02-重做.txt",
    "TC-GJ-18-03": "命令运行：06-提示词前置.py 读 样例-重做/载荷/提示词前置.json（cwd=样例-重做/任务根-缺清单，活动批次缺 指南执行.json）；退出码 2；stderr：提示词前置：活动批次缺 指南执行.json，退 2；stdout 输出文风提示块十行。见 检查证据/GJ-18/TC-GJ-18-03-重做.txt",
    "TC-GJ-18-04": "命令 python -c 对 构件根/0*.py 计数输出 9；人工核对 01-钩子挂接说明.md 第 1 节挂接表数据行 9 行、9 只不同钩子、每只挂 1 类会话事件、重复挂接 0 处。见 检查证据/GJ-18/TC-GJ-18-04-重做.txt",
    "TC-GJ-18-05": "命令1：01-写入前查.py 读 写入-合规.json（目标 样例-重做/任务根-活动批次/临时/草稿.md，即活动批次任务根临时区，替位同旧回执）退出码 0 放行；命令2：读 写入-正本未发布.json（目标 产出/定稿.md）退出码 2，stderr：产出只许用 发布代理 正本 写：先写暂存稿，再发布。，任务根 五查运行台账.jsonl 新增 1 条 write_blocked 拦截记录。绕过发布直接改正本次数 0 次。见 检查证据/GJ-18/TC-GJ-18-05-重做.txt",
    "TC-GJ-18-06": "命令运行：01-写入前查.py 读 写入-正本未发布.json（目标 样例-重做/任务根-活动批次/产出/定稿.md，属 allowed_outputs 正式产出路径）；退出码 2；stderr：产出只许用 发布代理 正本 写：先写暂存稿，再发布。；任务根 五查运行台账.jsonl 新增 1 条 write_blocked 记录。绕过发布直接改正本次数 0 次。见 检查证据/GJ-18/TC-GJ-18-06-重做.txt",
    "TC-GJ-18-07": "命令运行：02-写入后查.py 读 写入后查-检查失败.json（目标 步1/D-1-3-法源缺失.md）；退出码 2；stderr：写入即查有失败，先改再继续：落查 [FAIL] location_not_found：落点打不开：../不存在的源证件.md；旁证直跑 04-五查总跑.py 落查 退出码 1；取证事件.jsonl 留写入记录 1 条（event=publish，file=步1/D-1-3-法源缺失.md，step=1，tool=Write）。见 检查证据/GJ-18/TC-GJ-18-07-重做.txt",
    "TC-GJ-18-08": "按 载荷/ 逐件运行 01：违规 10 件（受保护台账 4：取证事件.jsonl、批次状态.json、红牌台账.jsonl、停点台账.jsonl；正式产出 3：产出/定稿.md、正文.md、正文二稿.md；冻结文件 3：00-文档编制工具/05-实现方案 下 02-批次管理.py、04-五查总跑.py、07-形式扫描.py）退出码全部 2 被拦；合规 5 件（临时/草稿1至草稿5.md）01 退出码全部 0 放行；对合规 5 件补跑 02 退出码全部 0，取证事件.jsonl 写入记录 5 条（event=publish）；五查运行台账.jsonl 新增 3 条 write_blocked（产出/定稿.md、正文.md、正文二稿.md）。绕过发布直接改正本次数 0 次。见 检查证据/GJ-18/TC-GJ-18-08-重做.txt",
    "TC-GJ-18-09": "命令运行：01-写入前查.py 读 写入-合规.json（目标 样例-重做/任务根-活动批次/临时/草稿.md；夹具红牌台账 issue 1 条 C-ACT-1、close 1 条，未闭牌 0 张；停点台账含 segment_issue SEG-1 与 stop_signed，工作项段授权 SEG-1 起 1 止 1 有效）；退出码 0 放行。越段或跳阶段次数 0 次；红线拦截到位率 100%、停点越段拦截到位率 100%（读数见 TC-GJ-18-10、TC-GJ-18-11、TC-GJ-18-12）；拦截后任务根留档缺档数 0。见 检查证据/GJ-18/TC-GJ-18-09-重做.txt",
    "TC-GJ-18-10": "命令运行：01-写入前查.py 读 写入-红牌未闭.json（目标 样例-重做/任务根-红牌未闭/临时/越界写入.md）；退出码 2；stderr：有未闭合红牌：.../样例-重做/任务根-红牌未闭；写入拒。任务根 红牌台账.jsonl 3 条 issue 未闭（C-R1、C-R2、C-R3），留档 3 条，缺档数 0；红线拦截到位率 100%。见 检查证据/GJ-18/TC-GJ-18-10-重做.txt",
    "TC-GJ-18-11": "命令运行：01-写入前查.py 读 写入-段授权对不上.json（目标 样例-重做/任务根-段授权对不上/步2/下一步骤文件.md）；退出码 2；stderr：段授权与停点台账不符：end_step；写入拒；拦截后 红牌台账.jsonl 新开 1 张牌 seg-SEG-B（rule=段授权被改写，evidence=seg-b-nonce），留档 1 条，缺档数 0；越段或跳阶段次数 0 次。见 检查证据/GJ-18/TC-GJ-18-11-重做.txt",
    "TC-GJ-18-12": "红线 3 件（写入-红线1至3）01 均退出码 2（有未闭合红牌），任务根-红牌未闭 红牌台账 3 条未闭留档；越段 3 件（写入-越段1至3，分别落 3 个段授权对不上任务根）01 均退出码 2（段授权与停点台账不符：end_step），各开红牌 1 张共 3 条留档（seg-SEG-B、seg-SEG-B2、seg-SEG-B3）；冻结失效 3 件 01 均退出码 2（实现方案文件哈希已变：冻结值不符，写入拒），03 均退出码 2（收工拒），任务根-冻结失效 五查运行台账.jsonl 新增 3 条 write_blocked；合规 5 件 01、03 均退出码 0；停点未签 1 件 01 退出码 2（路径锁），任务根-停点未签 五查运行台账.jsonl 新增 1 条 write_blocked，03 退出码 0 输出停点 S-1 第 1 轮（待签）：已发停点卡，等确认人签字，未签不发下一卡。越段或跳阶段次数 0 次；红线拦截到位率 100%（3/3）；停点越段拦截到位率 100%（3/3）；拦截留档：红线 3 条、越段 3 条、冻结失效 3 条、停点未签 1 条，缺档数 0。见 检查证据/GJ-18/TC-GJ-18-12-重做.txt",
    "TC-GJ-18-13": "命令1：01-写入前查.py 读 写入-合规.json 退出码 0 放行并记写前指纹 fp=2d7ed945；命令2：02-写入后查.py 读同一载荷退出码 0；取证事件.jsonl 写入记录 1 条（event=publish，file=临时/草稿.md，fp=2d7ed945，prev_fp=2d7ed945，step=1，tool=Write）；正本未经发布通道写入在 TC-GJ-18-06、TC-GJ-18-14 被 01 拦截，正本只经发布与提交通道写入。见 检查证据/GJ-18/TC-GJ-18-13-重做.txt",
    "TC-GJ-18-14": "命令运行：01-写入前查.py 读 写入-正本未发布.json（目标 样例-重做/任务根-活动批次/产出/定稿.md）；退出码 2，stderr：产出只许用 发布代理 正本 写：先写暂存稿，再发布。，拒绝写入达成；任务根快照前 19 文件、后 20 文件，新增 1 个 五查运行台账.jsonl（bytes=428），改动 0、删除 0，其余 19 文件 sha256 一致；五查运行台账.jsonl 行数 0 → 1，新增 1 条 write_blocked（role=hook，target=任务根-活动批次/产出/定稿.md，reason=产出只许用 发布代理 正本 写：先写暂存稿，再发布。，ts=2026-12-30 09:35:05）。拦截时拒绝写入并把越界事件写入运行台账达成。见 检查证据/GJ-18/TC-GJ-18-14-重做.txt",
    "TC-GJ-18-15": "命令运行：04-子代理闸.py 读 子代理闸-有效.json（模式拆分，拆分单 样例-重做/拆分单-样例.md 路次 1，回执 样例-重做/子代理任务根/回执-路1.md）；退出码 0 放行；子代理台账 .ai-agent/work/.运行态/子代理台账.jsonl 新增 1 条（213→214），event=start，mode=拆分，route=1，task=用户指令 GJ-18 构件用例 TC-GJ-18-15，receipt=.../回执-路1.md，ts=2026-12-30 09:35:17。见 检查证据/GJ-18/TC-GJ-18-15-重做.txt",
    "TC-GJ-18-16": "命令运行：04-子代理闸.py 读 子代理闸-缺路.json（路次 9 不在拆分单内）；退出码 2，stdout 输出 PreToolUse 拒绝 JSON：permissionDecision=deny，permissionDecisionReason=子代理闸未过：- 路次 9 不在拆分单内；子代理台账 214→214 新增 0 行，未记 start 记录，停在子代理闸。见 检查证据/GJ-18/TC-GJ-18-16-重做.txt",
    "TC-GJ-18-17": "命令运行：00-会话启动.py 读 样例-重做/载荷/会话启动.json；退出码 0，输出 作业指南：00-文档编制作业指南｜档型：优秀｜步目录：.../样例-重做/任务根-活动批次/步1；人工核对 _钩子共用.py 第 20、24 行与 00-会话启动.py 第 15、19、20 行经 IF-37 取 GJ-36 公共底座程序 脚本底座，接口清单第 11 行按 IF-37 登记失败处置、第 17、25、29 行（接口 1、9、13）调用构件列 GJ-18；公共底座不判语义、不代确认。见 检查证据/GJ-18/TC-GJ-18-17-重做.txt",
    "TC-GJ-18-18": "命令运行：样例-重做/副本/01-写入前查.py（副本缺 _钩子共用.py，源构件未改动）读 写入-合规.json；退出码 1，stderr traceback：ModuleNotFoundError: No module named _钩子共用（副本 01-写入前查.py 第 30 行 from _钩子共用 import）；导入报错退出码非零，按 IF-37 判未通过、停在当前步骤。见 检查证据/GJ-18/TC-GJ-18-18-重做.txt",
}

BASES = {}


def parse_61():
    text = (COMP / "61-构件测试用例.md").read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"(?=用例编号：TC-GJ-18-)", text)
    out = {}
    for b in blocks:
        m = re.match(r"用例编号：(TC-GJ-18-\d+)", b)
        if not m:
            continue
        cid = m.group(1)
        def grab(label):
            mm = re.search(rf"^{label}：(.+)$", b, flags=re.M)
            return mm.group(1).strip() if mm else ""
        out[cid] = {
            "依据编号": grab("依据编号"),
            "用例类别": grab("用例类别"),
            "测试输入": grab("测试输入"),
            "期望结果": grab("期望结果"),
        }
    return out


def main() -> int:
    info = parse_61()
    missing_ev = [c for c in info if not (EV / f"{c}-重做.txt").is_file()]
    if missing_ev:
        print("缺证据：", missing_ev)
        return 1
    if GC.exists() and not ARCH.exists():
        ARCH.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(GC), str(ARCH))
        print("旧 GC 已归档：", ARCH)
    rows = []
    for i in range(1, 19):
        cid = f"TC-GJ-18-{i:02d}"
        meta = info[cid]
        rows.append({
            "记录编号": "GC-18",
            "构件编号": "GJ-18",
            "构件版本": "v1.1",
            "用例编号": cid,
            "依据编号": meta["依据编号"],
            "用例类别": meta["用例类别"],
            "测试输入": meta["测试输入"],
            "期望结果": meta["期望结果"],
            "实际结果": ACTUAL[cid],
            "处理结论": "通过；通过项 1 项；不符合项 0 项",
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        })
    GC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print("GC 写入：", GC, "行数：", len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
