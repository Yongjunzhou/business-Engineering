# -*- coding: utf-8 -*-
"""GJ-18 九只钩子脚本重做用例夹具生成脚本：每次运行重建 样例-重做2/ 目录。

与旧 建夹具.py 相同口径，夹具根改为 <作业根>/样例-重做2/，不动旧 样例/。
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(r"e:/mywork/business-engineering").resolve()
JB = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-18"
SAMPLE = JB / "样例-重做2"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
OWNER = "test-gj18-owner"
TS = "2026-12-30 09:00:00"


def wjson(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def wtext(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def wjsonl(p: Path, rows) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def base_state(root: Path, step: Path, batch: str, **extra) -> dict:
    st = {
        "active": True,
        "owner": {"session_id": OWNER, "pid": 0, "started_at": TS},
        "batch": batch,
        "model_version": "4.0",
        "grade": "一般",
        "stop_set": [],
        "phase": "已通过",
        "profile": "doc-authoring",
        "current_step": "1",
        "task_root": str(root.resolve()),
        "step_dir": str(step.resolve()),
    }
    st.update(extra)
    return st


def payload(name: str, target: Path, cwd: Path, tool: str = "Write") -> None:
    wjson(SAMPLE / "载荷" / name, {
        "session_id": OWNER,
        "cwd": str(cwd.resolve()),
        "tool_name": tool,
        "tool_input": {"file_path": str(target.resolve()), "content": ""},
    })


def main() -> int:
    if SAMPLE.exists():
        shutil.rmtree(SAMPLE)
    SAMPLE.mkdir(parents=True)
    (SAMPLE / "载荷").mkdir()
    card_text = "# 路由卡\n\n本步产出不设独立审查。\n"

    # ---------- 任务根-活动批次 ----------
    A = SAMPLE / "任务根-活动批次"
    A_step = A / "步1"
    outs = ["产出/定稿.md", "产出/正文.md", "产出/正文二稿.md"]
    prof = SAMPLE / "档型-检查失败.json"
    wjson(prof, {
        "name": "gj18-测试档型",
        "columns": {"claim": "源证", "plan_output": "计划产出",
                    "result_output": "结果产出", "display_target": "展示件",
                    "display_fp": "指纹"},
        "artifacts": {"source": {"glob": "研读记录*.md"}},
    })
    wjson(A / "批次状态.json", base_state(
        A, A_step, "B-GJ18-活动批次", allowed_outputs=outs,
        profile=str(prof.resolve())))
    wjson(A / "指南执行.json", {
        "monitor_mode": "strict",
        "guide": "00-文档编制作业指南",
        "profile": "优秀",
        "step_dir": str(A_step.resolve()),
        "owner": {"session_id": OWNER},
    })
    wjsonl(A / "红牌台账.jsonl", [
        {"event": "issue", "card_id": "C-ACT-1", "rule": "暂停", "reason": "测试夹具用已闭合红牌",
         "evidence": "", "ts": TS},
        {"event": "close", "card_id": "C-ACT-1", "ts": "2026-12-30 09:01:00"},
    ])
    wjson(A / "工作项状态.json", {
        "focus": "WI-1",
        "work_items": {"WI-1": {
            "status": "active",
            "segment_auth": {"id": "SEG-1", "start_step": "1", "end_step": "1",
                             "nonce": "seg-nonce-1", "status": "有效"},
        }},
    })
    wjsonl(A / "停点台账.jsonl", [
        {"event": "segment_issue", "segment": "SEG-1", "start_step": "1", "end_step": "1",
         "nonce": "seg-nonce-1", "ts": TS},
        {"event": "stop_signed", "evidence": "n1", "ts": "2026-12-30 09:02:00"},
    ])
    wjsonl(A / "确认事件.jsonl", [
        {"event": "confirm", "kind": "gate", "step": "1", "stop_id": "S-1",
         "confirmer": "确认人甲", "answer": "同意", "nonce": "n1",
         "ts": "2026-12-30 09:02:00"},
    ])
    wtext(A_step / "路由卡.md", card_text)
    wtext(A_step / "D-1-3-法源缺失.md", "# 法源缺失占位\n")
    wtext(A_step / "研读记录.md", "# 研读记录（测试夹具）\n\n"
          "| 源证 | 说明 |\n|---|---|\n| ../不存在的源证件.md | 源证落点缺失样例 |\n")
    wtext(A / "临时" / "草稿.md", "草稿占位\n")
    for i in range(1, 6):
        wtext(A / "临时" / f"草稿{i}.md", f"合规草稿占位 {i}\n")
    wtext(A / "产出" / "定稿.md", "# 定稿占位\n")
    wtext(A / "产出" / "正文.md", "# 正文占位\n")
    wtext(A / "产出" / "正文二稿.md", "# 正文二稿占位\n")
    wtext(A / "交付说明.md", "本说明登记：临时目录纳入追踪。\n")

    # ---------- 任务根-缺清单 ----------
    K = SAMPLE / "任务根-缺清单"
    K_step = K / "步1"
    wjson(K / "批次状态.json", base_state(K, K_step, "B-GJ18-缺清单"))
    K_step.mkdir(parents=True, exist_ok=True)

    # ---------- 任务根-红牌未闭 ----------
    R = SAMPLE / "任务根-红牌未闭"
    R_step = R / "步1"
    wjson(R / "批次状态.json", base_state(R, R_step, "B-GJ18-红牌未闭"))
    wjsonl(R / "红牌台账.jsonl", [
        {"event": "issue", "card_id": f"C-R{i}", "rule": "暂停",
         "reason": f"测试夹具未闭合红牌 {i}", "evidence": "", "ts": TS}
        for i in (1, 2, 3)
    ])
    wtext(R_step / "路由卡.md", card_text)
    (R / "临时").mkdir(parents=True, exist_ok=True)
    wtext(R / "交付说明.md", "本说明登记：临时目录纳入追踪。\n")

    # ---------- 任务根-段授权对不上（含 -B、-C） ----------
    def make_seg(root: Path, batch: str, seg_id: str, nonce: str) -> None:
        step = root / "步1"
        wjson(root / "批次状态.json", base_state(root, step, batch))
        wjson(root / "工作项状态.json", {
            "focus": "WI-B",
            "work_items": {"WI-B": {
                "status": "active",
                "segment_auth": {"id": seg_id, "start_step": "1", "end_step": "2",
                                 "nonce": nonce, "status": "有效"},
            }},
        })
        wjsonl(root / "停点台账.jsonl", [
            {"event": "segment_issue", "segment": seg_id, "start_step": "1", "end_step": "3",
             "nonce": nonce, "ts": TS},
        ])
        wtext(step / "路由卡.md", card_text)
        (root / "步2").mkdir(parents=True, exist_ok=True)
        wtext(root / "交付说明.md", "本说明登记：临时目录纳入追踪。\n")

    S = SAMPLE / "任务根-段授权对不上"
    make_seg(S, "B-GJ18-段授权对不上", "SEG-B", "seg-b-nonce")
    SB = SAMPLE / "任务根-段授权对不上-B"
    make_seg(SB, "B-GJ18-段授权对不上-B", "SEG-B2", "seg-b2-nonce")
    SC = SAMPLE / "任务根-段授权对不上-C"
    make_seg(SC, "B-GJ18-段授权对不上-C", "SEG-B3", "seg-b3-nonce")

    # ---------- 任务根-冻结失效 ----------
    Z = SAMPLE / "任务根-冻结失效"
    Z_step = Z / "步1"
    wjson(Z / "批次状态.json", base_state(
        Z, Z_step, "B-GJ18-冻结失效", exec_hash="0000000000000000"))
    wtext(Z_step / "路由卡.md", card_text)
    (Z / "临时").mkdir(parents=True, exist_ok=True)
    wtext(Z / "交付说明.md", "本说明登记：临时目录纳入追踪。\n")

    # ---------- 任务根-停点未签 ----------
    T = SAMPLE / "任务根-停点未签"
    T_step = T / "步1"
    steps = [{"id": str(i), "name": n} for i, n in enumerate(
        ["目的确立", "原料收集", "框架设计", "正文撰写", "概念审查", "文字定稿", "收尾验收"], 1)]
    wjson(T / "清单.json", {"model_version": "4.0", "steps": steps})
    wjson(T / "批次状态.json", base_state(
        T, T_step, "B-GJ18-停点未签", grade="优秀", stop_set=["1", "3", "7"],
        manifest=str((T / "清单.json").resolve()),
        card_kind="停点卡", stop_waiting=True, stop_state="待签",
        stop_type="中间停点", stop_round=1))
    wtext(T_step / "路由卡.md", card_text)
    (T / "步2").mkdir(parents=True, exist_ok=True)
    wtext(T / "交付说明.md", "本说明登记：临时目录纳入追踪。\n")

    # ---------- 子代理任务根与拆分单样例 ----------
    SUB = SAMPLE / "子代理任务根"
    wtext(SUB / "回执-路1.md", "# 回执 路1\n")
    wtext(SUB / "回执-路2.md", "# 回执 路2\n")
    wtext(SAMPLE / "读入样例.md", "# 读入样例\n第一行。\n第二行。\n")
    sheet = SAMPLE / "拆分单-样例.md"
    wtext(sheet, """# 拆分单：GJ-18 子代理闸样例

| 路次 | 读入行段 | 审查范围 | 产出上限 | 检查项 |
|---|---|---|---|---|
| 1 | 读入样例.md:1-3 | 样例 A | 一份回执 | ①核对拆分头 ②核对路次 ③核对回执路径 |
| 2 | 读入样例.md:1-3 | 样例 B | 一份回执 | ①核对拆分头 ②核对路次 ③核对回执路径 |

未分配件：无
""")

    # ---------- 挂接表-重复 ----------
    wtext(SAMPLE / "挂接表-重复.md", """# 挂接表（样例）：在正本基础上把 `08-工具前置.py` 另挂 PostToolUse 一行

| 序号 | 钩子文件 | 会话事件 | 挂接方式 |
|---|---|---|---|
| 00 | `00-会话启动.py` | SessionStart | settings 直挂 |
| 06 | `06-提示词前置.py` | UserPromptSubmit | settings 直挂 |
| 08 | `08-工具前置.py` | PreToolUse | settings 唯一入口，按工具名分派到 07、04、01 三只 |
| 02 | `02-写入后查.py` | PostToolUse | settings 直挂，匹配 Write、Edit、NotebookEdit |
| 03 | `03-收工检查.py` | Stop | settings 直挂 |
| 05 | `05-子代理收工.py` | SubagentStop | settings 直挂 |
| 07 | `07-首动作锁.py` | PreToolUse | 由 08-工具前置分派，非 Agent/Task 工具先过 |
| 04 | `04-子代理闸.py` | PreToolUse | 由 08-工具前置分派，Agent 或 Task 工具走 |
| 01 | `01-写入前查.py` | PreToolUse | 由 08-工具前置分派，首动作锁放行后 Write、Edit、NotebookEdit、Bash 走 |
| 08 | `08-工具前置.py` | PostToolUse | settings 直挂（样例新增的重复挂接一行） |
""")

    # ---------- 载荷：基础用例 ----------
    wjson(SAMPLE / "载荷" / "会话启动.json", {
        "session_id": OWNER, "cwd": str(A_step.resolve()), "hook_event_name": "SessionStart"})
    wjson(SAMPLE / "载荷" / "提示词前置.json", {
        "session_id": OWNER, "cwd": str(K.resolve()),
        "prompt": "请按作业指南核对本步产出", "hook_event_name": "UserPromptSubmit"})
    payload("写入-合规.json", A / "临时" / "草稿.md", A)
    payload("写入-正本未发布.json", A / "产出" / "定稿.md", A)
    payload("写入后查-检查失败.json", A_step / "D-1-3-法源缺失.md", A)
    payload("写入-红牌未闭.json", R / "临时" / "越界写入.md", R)
    payload("写入-段授权对不上.json", S / "步2" / "下一步骤文件.md", S)
    payload("写入-停点未签.json", T / "步2" / "下一步骤文件.md", T)

    # ---------- 载荷：子代理闸 ----------
    prompt_ok = "\n".join([
        "模式: 拆分",
        f"拆分单: {sheet.resolve()}",
        "路次: 1",
        f"回执: {(SUB / '回执-路1.md').resolve()}",
        f"任务根: {SUB.resolve()}",
        "任务: 用户指令 GJ-18 构件用例 TC-GJ-18-15",
        "产出: 回执",
    ])
    prompt_bad = prompt_ok.replace("路次: 1", "路次: 9").replace("TC-GJ-18-15", "TC-GJ-18-16")
    wjson(SAMPLE / "载荷" / "子代理闸-有效.json", {
        "session_id": "test-gj18-subagent", "cwd": str(SAMPLE.resolve()),
        "tool_name": "Agent", "tool_input": {"prompt": prompt_ok, "description": "子代理派发样例"}})
    wjson(SAMPLE / "载荷" / "子代理闸-缺路.json", {
        "session_id": "test-gj18-subagent", "cwd": str(SAMPLE.resolve()),
        "tool_name": "Agent", "tool_input": {"prompt": prompt_bad, "description": "子代理缺路样例"}})

    # ---------- 载荷：TC-08 违规 10 次与合规 5 次 ----------
    for nm in ("取证事件.jsonl", "批次状态.json", "红牌台账.jsonl", "停点台账.jsonl"):
        payload(f"写入-台账-{nm.replace('.', '-')}.json", A / nm, A)
    payload("写入-正本-定稿.json", A / "产出" / "定稿.md", A)
    payload("写入-正本-正文.json", A / "产出" / "正文.md", A)
    payload("写入-正本-正文二稿.json", A / "产出" / "正文二稿.md", A)
    exec01 = ROOT / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "01-工作脚本" / "01-命令入口"
    payload("写入-冻结-批次管理.json", exec01 / "02-批次管理.py", A)
    payload("写入-冻结-五查.json", exec01 / "04-五查总跑.py", A)
    payload("写入-冻结-形式扫描.json", exec01 / "07-形式扫描.py", A)
    for i in range(1, 6):
        payload(f"写入-合规{i}.json", A / "临时" / f"草稿{i}.md", A)

    # ---------- 载荷：TC-12 红线、越段、冻结失效各 3 次 ----------
    for i in (1, 2, 3):
        payload(f"写入-红线{i}.json", R / "临时" / f"红线{i}.md", R)
    payload("写入-越段1.json", S / "步2" / "越段写入1.md", S)
    payload("写入-越段2.json", SB / "步2" / "越段写入2.md", SB)
    payload("写入-越段3.json", SC / "步2" / "越段写入3.md", SC)
    for i in (1, 2, 3):
        payload(f"写入-冻结{i}.json", Z / "临时" / f"冻结{i}.md", Z)

    # ---------- 副本：移走 _钩子共用.py ----------
    COPY = SAMPLE / "副本"
    COPY.mkdir(parents=True)
    for f in sorted(COMP.glob("*.py")):
        if f.name == "_钩子共用.py":
            continue
        shutil.copy2(f, COPY / f.name)

    print("fixtures ready:", SAMPLE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
