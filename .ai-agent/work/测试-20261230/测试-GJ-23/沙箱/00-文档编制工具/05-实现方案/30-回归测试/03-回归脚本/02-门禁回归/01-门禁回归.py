#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写入门与收工闸回归：无运行态、活动态、Bash、入口、阶段出口、未开工提醒。"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
HOOK00 = TOOL / "10-运行程序" / "03-钩子脚本" / "00-会话启动.py"
HOOK01 = TOOL / "10-运行程序" / "03-钩子脚本" / "01-写入前查.py"
HOOK03 = TOOL / "10-运行程序" / "03-钩子脚本" / "03-收工检查.py"
HOOK07 = TOOL / "10-运行程序" / "03-钩子脚本" / "07-首动作锁.py"
EXEMPT_PATH = REPO / "闸门豁免.json"
PROMPT_LEDGER = REPO / ".ai-agent" / "work" / ".运行态" / "提示词事件.jsonl"
CONFIRM_LEDGER = REPO / ".ai-agent" / "work" / "_回归豁免" / "确认事件.jsonl"


def make_root(active: bool = False) -> Path:
    root = Path(tempfile.mkdtemp(prefix="_gate-")).resolve()
    (root / "10-入口").mkdir(parents=True)
    (root / "10-入口" / "00-入口文件.md").write_text("# 入口\n", encoding="utf-8")
    (root / "4.4").mkdir()
    (root / "临时").mkdir()
    if active:
        manifest = {"kind": "执行清单", "steps": [
            {"id": "4.4", "monitor": "关",
             "gate": ["python -c \"print('gate ok')\""]}
        ]}
        (root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        state = {
            "active": True, "batch": "gate-test", "profile": "doc-authoring",
            "task_root": str(root), "manifest": str(root / "manifest.json"),
            "current_step": "4.4", "step_dir": str(root / "4.4"),
            "monitor": "关", "monitor_mode": "",
            "semantic_review_required": False,
            "split": "按特征", "split_sheet": "",
            "stop_attempts": 0, "passed": False,
        }
        (root / "批次状态.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        step = root / "4.4"
        d1 = step / "D-1-1-研读记录-4.4.md"
        guide_path = REPO / "00-文档编制工具/02-系统需求/00-文档编制作业指南.md"
        guide_text = guide_path.read_text(encoding="utf-8")
        glines = guide_text.splitlines()
        gline = next(i for i, ln in enumerate(glines, 1)
                     if "不是把旧稿小修小补" in ln)
        h53 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 5.3 真源取证与缺口登记"))
        h55 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 5.5 五查签收与放行"))
        qline = next(i for i in range(h53 + 1, h55)
                     if glines[i - 1].strip() and not glines[i - 1].lstrip().startswith("#"))
        gline_text = glines[gline - 1]
        qline_text = glines[qline - 1]
        qspan = f"{h53}-{h55 - 1}"
        gfp = hashlib.sha256(guide_path.read_bytes()).hexdigest()[:8]
        wpath = REPO / "00-文档编制工具" / "05-实现方案/20-判据资料/03-规则集" / "01-规则集-文风与表达.md"
        wfp = hashlib.sha256(wpath.read_bytes()).hexdigest()[:8]
        wlines = wpath.read_text(encoding="utf-8").splitlines()
        w134 = next(i for i, ln in enumerate(wlines, 1)
                    if "一条一行：左边写原来长什么样，右边写改成什么。" in ln)
        w261 = next(i for i, ln in enumerate(wlines, 1)
                    if "本节管词层，要在全篇一次扫净。" in ln)
        h81 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 7.1 机械核对"))
        h88 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("## 8 异常与记录"))
        rpath = REPO / "00-文档编制工具" / "05-实现方案/20-判据资料/03-规则集" / "03-规则集-过程与依据.md"
        rlines = rpath.read_text(encoding="utf-8").splitlines()
        rfp = hashlib.sha256(rpath.read_bytes()).hexdigest()[:8]
        r3 = next(i for i, ln in enumerate(rlines, 1) if ln.startswith("## 3 "))
        rpart2 = next(i for i, ln in enumerate(rlines, 1) if ln.startswith("## 第二部分"))
        q81 = glines[h81 - 1].strip()
        q03 = rlines[r3 - 1].strip()
        cont_path = REPO / "00-文档编制工具" / "05-实现方案/20-判据资料/03-规则集" / "04-规则集-内容与边界.md"
        clines = cont_path.read_text(encoding="utf-8").splitlines()
        cfp = hashlib.sha256(cont_path.read_bytes()).hexdigest()[:8]
        c5 = next(i for i, ln in enumerate(clines, 1) if ln.startswith("## 5 内容与数字"))
        c7 = next(i for i, ln in enumerate(clines, 1) if ln.startswith("## 7 发现与记录"))
        c5body = next(clines[i].strip() for i in range(c5, len(clines)) if clines[i].strip() and not clines[i].lstrip().startswith("#"))
        det_path = REPO / "00-文档编制工具" / "05-实现方案/20-判据资料/03-规则集" / "05-规则集-检测与组织.md"
        dlines = det_path.read_text(encoding="utf-8").splitlines()
        dfp = hashlib.sha256(det_path.read_bytes()).hexdigest()[:8]
        d11 = next(i for i, ln in enumerate(dlines, 1) if ln.startswith("## 11 审查组织"))
        d12end = next(i for i, ln in enumerate(dlines, 1) if ln.startswith("## 第二部分"))
        d11body = next(dlines[i].strip() for i in range(d11, len(dlines)) if dlines[i].strip() and not dlines[i].lstrip().startswith("#"))
        d1.write_text(
            "# 研读记录\n\n> 质量等级：一般\n\n"
            "| 项目编号 | 十一项名称 | 六项分组 | 落实位置 | 齐备情况 |\n"
            "|---|---|---|---|---|\n"
            "| 1 | 材料名称与规则 | 材料与规则 | 本件 §二 | 齐备 |\n"
            "| 2 | 文件路径 | 路径与行号 | 本件 §三 | 齐备 |\n"
            "| 3 | 读到行号 | 路径与行号 | 本件 §三 | 齐备 |\n"
            "| 4 | 文件版本 | 文件版本 | 本件 §二 | 齐备 |\n"
            "| 5 | 阅读深度 | 阅读深度 | 本件 §二 | 齐备 |\n"
            "| 6 | 元文件或工作件 | 材料与规则 | 本件 §二 | 齐备 |\n"
            "| 7 | 支撑段落 | 支撑段落 | 本件 §二 | 齐备 |\n"
            "| 8 | 要求或长相 | 支撑段落 | 本件 §二 | 齐备 |\n"
            "| 9 | 落实位置 | 落实与例 | 本件 §四 | 齐备 |\n"
            "| 10 | 合例说明 | 落实与例 | 本件 §四 | 齐备 |\n"
            "| 11 | 反例说明 | 落实与例 | 本件 §四 | 齐备 |\n\n"
            "| 项目编号 | 材料名称 | 文件版本 | 文件路径 | 读到行号 | 阅读深度 | 元文件或工作件 | 支撑段落 | 要求或长相 |\n"
            "|---|---|---|---|---|---|---|---|---|\n"
            f"| R-01 | 作业指南 | v1 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {gline} | 逐字 | 元文件 | 7.4.4 | 整篇重做 |\n\n"
            "| 项目编号 | 依据条款 | 理解起止 | 产出起止 | 落实位置 |\n"
            "|---|---|---|---|---|\n"
            "| U-01 | 7.4.4 | 10:00 | 10:01 | 本件 §四 |\n\n"
            "| 项目编号 | 例别类型 | 所引位置 | 原文摘句 | 判读说明 |\n"
            "|---|---|---|---|---|\n"
            "| E-01 | 合例 | Q-01 | 目的写一句概括。 | 合例 |\n"
            "| E-02 | 反例 | Q-02 | 目的写成口号。 | 反例 |\n\n"
            "| 项目编号 | 提示词条目 | 依据条款 | read_id | 落实位置 |\n"
            "|---|---|---|---|---|\n"
            "| W-01 | 整篇重做对着最新底本。 | 7.4.4 | r1 | 全文 |\n"
            "| W-02 | 每段只装一件事。 | §3.3 | r2 | 全文 |\n"
            "| W-03 | 句子能判对错。 | §3.3 | r2 | 全文 |\n"
            "| W-04 | 词层写全。 | §3.5 | r3 | 全文 |\n"
            "| W-05 | 审查规则 00 号 7.1、7.2、7.3、7.7。 | 7.1、7.2、7.3、7.7 | r4 | 本步审查 |\n"
            "| W-06 | 审查按 03 号 §3 至 §6、§11、§12。 | §11、§12、§3 至 §6 | r4 | 本步审查 |\n\n"
            "| 项目编号 | 过程文档 | 审核依据 | 要求内容 | 读据位置 | 合例说明 | 反例说明 |\n"
            "|---|---|---|---|---|---|---|\n"
            "| P-01 | D-1-1 | 5.3、5.4 | 六项齐 | Q-04 | 读据在行段 | 只列书名不列行号 |\n"
            "| P-02 | D-1-2 | 5.3 | 计划在产出前 | Q-04 | 计划列出产出 | 计划晚于产出 |\n"
            "| P-03 | D-1-3 | 5.4 | 结果有起止 | Q-04 | 结果落点可开 | 结果无时间 |\n\n"
            "| 项目编号 | 文件路径 | 读到行号 | 指纹前八位 | read_id | 阅读起止 | 理解起止 | 原文引句 |\n"
            "|---|---|---|---|---|---|---|---|\n"
            f"| Q-01 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {gline} | "
            f"{gfp} | r1 | 10:00 | 10:00 | {gline_text} |\n"
            f"| Q-02 | 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md | {w134} | {wfp} | "
            "r2 | 10:00 | 10:00 | 一条一行：左边写原来长什么样，右边写改成什么。 |\n"
            f"| Q-03 | 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md | {w261} | {wfp} | "
            "r3 | 10:00 | 10:00 | 本节管词层，要在全篇一次扫净。 |\n"
            f"| Q-04 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {qspan} | "
            f"{gfp} | r4 | 10:00 | 10:00 | {qline_text} |\n"
            f"| Q-05 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {h81}-{h88 - 1} | "
            f"{gfp} | r5 | 10:00 | 10:00 | {q81} |\n"
            f"| Q-06 | 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md | {r3}-{rpart2 - 1} | "
            f"{rfp} | r6 | 10:00 | 10:00 | {q03} |\n"
            f"| Q-07 | 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/04-规则集-内容与边界.md | {c5}-{c7 - 1} | "
            f"{cfp} | r7 | 10:00 | 10:00 | {c5body} |\n"
            f"| Q-08 | 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md | {d11}-{d12end - 1} | "
            f"{dfp} | r8 | 10:00 | 10:00 | {d11body} |\n",
            encoding="utf-8")
        (step / "D-1-2-计划清单-4.4.md").write_text(
            "# 执行计划\n\n"
            "| 项目编号 | 计划事项 | 依据条款 | 产出文档 | 判据条款 | 审查角色 |\n"
            "|---|---|---|---|---|---|\n"
            "| A-01 | 重做正文 | 7.4.4 | 正文初稿 | 7.4.4 | 主笔 |\n\n"
            "| 项目编号 | 输入文档 | 起止行 | 用途 | read_id |\n"
            "|---|---|---|---|---|\n"
            f"| I-01 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {gline} | "
            "本步判据 | r1 |\n",
            encoding="utf-8")
        d3 = step / "D-1-3-结果记录-4.4.md"
        d3.write_text(
            "# 执行结果\n\n开始 2026-01-01 10:00:00 结束 2026-01-01 10:00:03\n",
            encoding="utf-8")
        fp3 = hashlib.sha256(d3.read_bytes()).hexdigest()[:8]
        fp1 = hashlib.sha256(d1.read_bytes()).hexdigest()[:8]
        (step / "D-1-4-审核记录-4.4.md").write_text(
            "# 审核\n\n| 文档名称 | 被审件指纹 | 判定 |\n|---|---|---|\n"
            f"| D-1-1-研读记录-4.4.md | {fp1} | 通过 |\n", encoding="utf-8")
        (step / "D-1-6-展示记录-4.4.md").write_text("# 展示记录\n", encoding="utf-8")
        (root / "五查运行台账.jsonl").write_text(
            json.dumps({"run_id": "gate-run", "command": "gate test",
                        "exit": 0, "ts": "2026-01-01 10:00", "role": "writer",
                        "summary": {}}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        fp2 = hashlib.sha256((step / "D-1-2-计划清单-4.4.md").read_bytes()).hexdigest()[:8]
        fp4 = hashlib.sha256((step / "D-1-4-审核记录-4.4.md").read_bytes()).hexdigest()[:8]
        fp6 = hashlib.sha256((step / "D-1-6-展示记录-4.4.md").read_bytes()).hexdigest()[:8]
        fp_guide = hashlib.sha256(
            (REPO / "00-文档编制工具/02-系统需求/00-文档编制作业指南.md").read_bytes()
        ).hexdigest()[:8]
        d5 = step / "D-1-5-分项展示-4.4.md"
        d5.write_text(
            "| 序号 | 展示项目 | 内容落点 | 文件指纹 |\n"
            "|---|---|---|---|\n"
            f"| 1 | D-1-1 | D-1-1-研读记录-4.4.md | {fp1} |\n"
            f"| 2 | D-1-2 | D-1-2-计划清单-4.4.md | {fp2} |\n"
            f"| 3 | D-1-3 | D-1-3-结果记录-4.4.md | {fp3} |\n"
            f"| 4 | D-1-4 | D-1-4-审核记录-4.4.md | {fp4} |\n"
            f"| 5 | D-1-6 | D-1-6-展示记录-4.4.md | {fp6} |\n"
            f"| 6 | 约束本件的规则与范例 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {fp_guide} |\n",
            encoding="utf-8")
        ev = [
            ("D-1-2-计划清单-4.4.md", 0, "计划", "09:59:59"),
            ("D-1-1-研读记录-4.4.md", 1, "源", "10:00:00"),
            ("D-1-3-结果记录-4.4.md", 3, "结果", "10:00:02"),
            ("D-1-4-审核记录-4.4.md", 4, "审核", "10:00:03"),
            ("D-1-6-展示记录-4.4.md", 5, "记录", "10:00:04"),
            ("D-1-5-分项展示-4.4.md", 6, "展示", "10:00:05"),
        ]
        reads = [
            {"event": "read", "step": "4.4", "read_id": "r1",
             "file": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
             "lines": str(gline), "intent": "写作前研读", "fp": gfp,
             "quote": gline_text,
             "ts": "2026-01-01 09:58:00"},
            {"event": "read", "step": "4.4", "read_id": "r2",
             "file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md",
             "lines": str(w134), "intent": "写作前研读", "fp": wfp,
             "quote": "一条一行：左边写原来长什么样，右边写改成什么。",
             "ts": "2026-01-01 09:58:01"},
            {"event": "read", "step": "4.4", "read_id": "r3",
             "file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md",
             "lines": str(w261), "intent": "写作前研读", "fp": wfp,
             "quote": "本节管词层，要在全篇一次扫净。",
             "ts": "2026-01-01 09:58:02"},
            {"event": "read", "step": "4.4", "read_id": "r4",
             "file": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
             "lines": qspan, "intent": "写作前研读", "fp": gfp,
             "quote": qline_text,
             "ts": "2026-01-01 09:58:03"},
            {"event": "read", "step": "4.4", "read_id": "r5",
             "file": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
             "lines": f"{h81}-{h88 - 1}", "intent": "写作前研读", "fp": gfp,
             "quote": q81, "ts": "2026-01-01 09:58:04"},
            {"event": "read", "step": "4.4", "read_id": "r6",
             "file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md",
             "lines": f"{r3}-{rpart2 - 1}", "intent": "写作前研读", "fp": rfp,
             "quote": q03, "ts": "2026-01-01 09:58:05"},
            {"event": "read", "step": "4.4", "read_id": "r7",
             "file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/04-规则集-内容与边界.md",
             "lines": f"{c5}-{c7 - 1}", "intent": "写作前研读", "fp": cfp,
             "quote": c5body, "ts": "2026-01-01 09:58:06"},
            {"event": "read", "step": "4.4", "read_id": "r8",
             "file": "00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md",
             "lines": f"{d11}-{d12end - 1}", "intent": "写作前研读", "fp": dfp,
             "quote": d11body, "ts": "2026-01-01 09:58:07"},
        ]
        pubs = [{
            "event": "publish", "step": "4.4", "out": str(step / n),
            "document": str(step / n), "stage": st, "stage_name": sn,
            "ts": f"2026-01-01 {t}", "revision": False,
        } for n, st, sn, t in ev]
        (root / "取证事件.jsonl").write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in reads + pubs) + "\n",
            encoding="utf-8")
    return root


def make_exempt_root() -> tuple[Path, dict]:
    parent = REPO / ".ai-agent" / "work" / "通用指南v3.7-优化试跑"
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=parent, prefix="_gate-exempt-")).resolve()
    (root / "10-入口").mkdir(parents=True)
    (root / "10-入口" / "00-入口文件.md").write_text("# 入口\n", encoding="utf-8")
    old = add_grant({"target": str(root), "gate": "03-收工检查",
                     "blocked": "未开工", "answer": "同意",
                     "expires": "2027-12-31T00:00:00"})
    return root, old


def _snapshot(p: Path) -> tuple[bool, bytes]:
    return (p.is_file(), p.read_bytes() if p.is_file() else b"")


def _restore(p: Path, snap: tuple[bool, bytes]) -> None:
    existed, data = snap
    if existed:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    elif p.is_file():
        p.unlink()
        try:
            p.parent.rmdir()
        except OSError:
            pass


def add_grant(grant: dict) -> dict:
    old = {
        "exempt": _snapshot(EXEMPT_PATH),
        "prompt": _snapshot(PROMPT_LEDGER),
        "confirm": _snapshot(CONFIRM_LEDGER),
    }
    d = json.loads(EXEMPT_PATH.read_text(encoding="utf-8"))
    g = dict(grant)
    nonce = uuid.uuid4().hex[:8]
    pnonce = uuid.uuid4().hex[:8]
    confirmer = g.get("confirmer") or "确认人"
    answer = g.get("answer") or "同意"
    g["confirmer"] = confirmer
    g["nonce"] = nonce
    g["prompt_nonce"] = pnonce
    d.setdefault("grants", []).append(g)
    d.setdefault("confirmer", confirmer)
    d.setdefault("reason", "回归测试豁免")
    # 顶层过期会让整份豁免作废，按次授予随之失效；试样期把顶层一起续到 2027。
    d["expires"] = "2027-12-31"
    EXEMPT_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    PROMPT_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with PROMPT_LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "prompt", "nonce": pnonce,
                             "exemption_requested": True}, ensure_ascii=False) + "\n")
    CONFIRM_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with CONFIRM_LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "confirm", "kind": "exemption",
                             "nonce": nonce, "confirmer": confirmer,
                             "answer": answer}, ensure_ascii=False) + "\n")
    return old


def restore_exemption(old: dict) -> None:
    _restore(EXEMPT_PATH, old["exempt"])
    _restore(PROMPT_LEDGER, old["prompt"])
    _restore(CONFIRM_LEDGER, old["confirm"])


def run_hook(hook: Path, payload: dict, root: Path):
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(REPO)
    return subprocess.run(
        [sys.executable, str(hook)], input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(root), timeout=60,
    )


def file_payload(root: Path, path: Path) -> dict:
    return {"session_id": "test", "cwd": str(root),
            "hook_event_name": "PreToolUse", "tool_name": "Write",
            "tool_input": {"file_path": str(path)}}


def bash_payload(root: Path, cmd: str) -> dict:
    return {"session_id": "test", "cwd": str(root),
            "hook_event_name": "PreToolUse", "tool_name": "Bash",
            "tool_input": {"command": cmd}}


def stop_payload(root: Path) -> dict:
    return {"session_id": "test", "cwd": str(root),
            "hook_event_name": "Stop"}


def read_payload(root: Path, path: Path) -> dict:
    return {"session_id": "test", "cwd": str(root),
            "hook_event_name": "PreToolUse", "tool_name": "Read",
            "tool_input": {"file_path": str(path)}}


_TOTAL = 0


def case(name: str, want: int, root: Path, hook: Path, payload: dict,
         check_out: str = "") -> int:
    global _TOTAL
    _TOTAL += 1
    try:
        r = run_hook(hook, payload, root)
        ok = r.returncode == want and (not check_out or check_out in (r.stdout or ""))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            print((r.stderr or r.stdout or "").strip()[:400])
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    bad = 0
    root = make_root()
    bad += case("01 无运行态-步产出", 2, root, HOOK01,
                file_payload(root, root / "4.4" / "out.md"))
    root = make_root()
    bad += case("01 无运行态-入口文件", 0, root, HOOK01,
                file_payload(root, root / "10-入口" / "00-入口文件.md"))
    root = make_root()
    bad += case("01 无运行态-临时", 0, root, HOOK01,
                file_payload(root, root / "临时" / "x.md"))
    root = make_root()
    bad += case("01 无运行态-Bash 步产出", 2, root, HOOK01,
                bash_payload(root, "echo x > 4.4/out.md"))
    root = make_root()
    bad += case("01 无运行态-Bash 入口", 0, root, HOOK01,
                bash_payload(root, "echo x > 10-入口/00-入口文件.md"))
    root = make_root(active=True)
    bad += case("01 活动-步目录", 0, root, HOOK01,
                file_payload(root, root / "4.4" / "out.md"))
    root = make_root(active=True)
    bad += case("01 活动-目录外", 2, root, HOOK01,
                file_payload(root, root / "other.md"))
    root = make_root(active=True)
    bad += case("01 活动-记忆目录放行", 0, root, HOOK01,
                file_payload(root, REPO / ".claude" / "memory" / "x-test.md"))
    root = make_root(active=True)
    bad += case("07 活动-读设计正本拒", 2, root, HOOK07,
                read_payload(root, REPO / "00-文档编制工具" / "02-系统需求" / "00-文档编制作业指南.md"))
    root = make_root(active=True)
    bad += case("07 活动-读路由说明放行", 0, root, HOOK07,
                read_payload(root, REPO / "00-文档编制工具" / "01-相关方需求" / "01-文档编制路由说明.md"))
    root = make_root(active=True)
    bad += case("07 活动-读实现方案放行", 0, root, HOOK07,
                read_payload(root, REPO / "00-文档编制工具" / "05-实现方案" / "00-说明文档.md"))
    root = make_root()
    bad += case("07 无活动-读设计正本放行", 0, root, HOOK07,
                read_payload(root, REPO / "00-文档编制工具" / "02-系统需求" / "00-文档编制作业指南.md"))
    root = make_root(active=True)
    bad += case("01 活动-状态文件", 2, root, HOOK01,
                file_payload(root, root / "批次状态.json"))
    root = make_root()
    bad += case("03 无运行态-入口", 2, root, HOOK03, stop_payload(root))
    root = make_root()
    bad += case("00 未开工提醒", 0, root, HOOK00,
                {"cwd": str(root)}, check_out="未开工")
    root = make_root()
    bad += case("01 未启用机制-工具目录", 0, root, HOOK01,
                file_payload(root, REPO / "00-文档编制工具" / "05-实现方案" / "00-说明文档.md"))
    root = make_root()
    mech = REPO / ".ai-agent" / "work" / ".运行态" / "机制启用.json"
    appr = REPO / ".ai-agent" / "work" / ".运行态" / "批准清单.json"
    old_mech = mech.read_bytes() if mech.is_file() else None
    old_appr = appr.read_bytes() if appr.is_file() else None
    try:
        mech.parent.mkdir(parents=True, exist_ok=True)
        mech.write_text(json.dumps({"session_id": "test", "expires_at": 9999999999},
                                   ensure_ascii=False), encoding="utf-8")
        appr.unlink(missing_ok=True)
        bad += case("01 启用机制-未申请仓库文件", 2, root, HOOK01,
                    file_payload(root, REPO / "00-文档编制工具" / "05-实现方案" / "00-说明文档.md"))
    finally:
        if old_mech is None:
            mech.unlink(missing_ok=True)
        else:
            mech.write_bytes(old_mech)
        if old_appr is None:
            appr.unlink(missing_ok=True)
        else:
            appr.write_bytes(old_appr)
    root = make_root()
    bad += case("01 豁免-/dev/null", 0, root, HOOK01,
                bash_payload(root, "echo x >/dev/null"))
    root = make_root(active=True)
    bad += case("01 活动-/dev/null 豁免", 0, root, HOOK01,
                bash_payload(root, "echo x >/dev/null 2>&1"))
    root, old = make_exempt_root()
    try:
        bad += case("03 豁免-任务根", 0, root, HOOK03, stop_payload(root))
    finally:
        restore_exemption(old)
    root, old = make_exempt_root()
    try:
        bad += case("00 豁免-任务根", 0, root, HOOK00,
                    {"cwd": str(root)}, check_out="开发豁免")
    finally:
        restore_exemption(old)
    root = make_root()
    old = add_grant({"target": str(root / "4.4" / "out.md"), "gate": "01-写入前查",
                     "blocked": "未开工", "answer": "同意",
                     "expires": "2027-12-31T00:00:00"})
    try:
        bad += case("01 按次-同意", 0, root, HOOK01,
                    file_payload(root, root / "4.4" / "out.md"))
    finally:
        restore_exemption(old)
    root = make_root()
    old = add_grant({"target": str(root / "4.4" / "out.md"), "gate": "01-写入前查",
                     "blocked": "未开工", "answer": "不同意",
                     "expires": "2026-12-10T00:00:00"})
    try:
        bad += case("01 按次-不同意", 2, root, HOOK01,
                    file_payload(root, root / "4.4" / "out.md"))
    finally:
        restore_exemption(old)
    root = make_root()
    old = add_grant({"target": str(root / "4.4" / "out.md"), "gate": "01-写入前查",
                     "blocked": "未开工", "answer": "同意",
                     "expires": "2026-12-09T00:00:00"})
    try:
        bad += case("01 按次-过期", 2, root, HOOK01,
                    file_payload(root, root / "4.4" / "out.md"))
    finally:
        restore_exemption(old)
    root = make_root()
    old = add_grant({"dirs": [str(root)], "gate": "03-收工检查",
                     "blocked": "未开工", "answer": "同意",
                     "expires": "2027-12-31T00:00:00"})
    try:
        bad += case("03 按次-同意", 0, root, HOOK03, stop_payload(root))
    finally:
        restore_exemption(old)
    for word in ("好", "OK", "继续"):
        root = make_root()
        old = add_grant({"target": str(root / "4.4" / "out.md"),
                         "gate": "01-写入前查", "blocked": "未开工",
                         "answer": word, "expires": "2027-12-31T00:00:00"})
        try:
            bad += case(f"01 按次-{word}", 0, root, HOOK01,
                        file_payload(root, root / "4.4" / "out.md"))
        finally:
            restore_exemption(old)
    print("")
    total = _TOTAL
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
