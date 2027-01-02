#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归与试跑测试：逐层装配体验证、全量回归，正样必过，负样必拦。

用法：
    python 00-回归测试.py
    python 00-回归测试.py 全量回归 --batch <批次号> --rules <规则文件清单> [--json] [--log <日志路径>]
    python 00-回归测试.py 层验证 --layer <层节点编号> --assembly <装配体目录> --out <回执路径>

退出码：0 全部符合预期；1 有不符合或层验证退回；2 参数不合。
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[4]
ROOT30 = REPO / "00-文档编制工具" / "05-实现方案" / "30-回归测试"
SAMPLES = ROOT30 / "02-回归样本"
GROUPS = ROOT30 / "03-回归脚本"
TOOL = REPO / "00-文档编制工具" / "05-实现方案"
# 子进程与 importlib 载入的模块都按 UTF-8 跑，免得 Windows 控制台默认 cp936 误报。
os.environ["PYTHONIOENCODING"] = "utf-8"
CHILD_ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _load_gj36_registry():
    """按独立模块名载入 GJ-36 路径登记，避免占用「路径登记」名遮蔽旧脚本同名的模块。"""
    import importlib.util
    p = _SIB / "GJ-36 公共底座程序" / "路径登记.py"
    spec = importlib.util.spec_from_file_location("gj36路径登记", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PATHS = _load_gj36_registry()
path_of, rel_path, tool_rel = _PATHS.path_of, _PATHS.rel_path, _PATHS.tool_rel


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable] + args,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=CHILD_ENV, timeout=120,
    )


def check_item_sheet() -> bool:
    d = SAMPLES / "01-条目抽检"
    tmp = Path(tempfile.mkdtemp(prefix="item-"))
    shutil.copy2(d / "01-样例文档.md", tmp / "01-样例文档.md")
    out = tmp / "02-抽检名单.md"
    r = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"), "抽检", "条目",
             "--file", str(tmp / "01-样例文档.md"), "--out", str(out), "--seed", "reg"])
    if r.returncode != 0:
        return False
    lines = out.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            width = block[0].strip().strip("|").count("|") + 1
            for t in block[1:]:
                if t.strip().strip("|").count("|") + 1 != width:
                    return False
            i = j
        else:
            i += 1
    return True


def check_coverage() -> bool:
    d = SAMPLES / "04-覆盖核对"
    tool = str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py")
    pos = run([tool, "覆盖核对", "逐段", "--expect", "2", "--table", str(d / "02-逐段齐全.md")])
    neg = run([tool, "覆盖核对", "判留", "--scan", str(d / "04-扫描-三处.out"),
               "--table", str(d / "01-判留齐全.md")])
    num_pos = run([tool, "覆盖核对", "数字名", "--expect", "2", "--table", str(d / "03-数字名-齐.md")])
    num_neg = run([tool, "覆盖核对", "数字名", "--expect", "3", "--table", str(d / "03-数字名-齐.md")])
    return (pos.returncode == 0 and neg.returncode == 1
            and num_pos.returncode == 0 and num_neg.returncode == 1)


def check_subagent() -> bool:
    r = run([str(GROUPS / "01-子代理闸" / "01-子代理回归.py")])
    return r.returncode == 0


def check_direct_commands() -> bool:
    r = run([str(GROUPS / "15-命令直调" / "01-命令直调回归.py")])
    return r.returncode == 0


def check_model_4() -> bool:
    r = run([str(GROUPS / "16-模型4.0回归" / "01-模型4.0回归.py")])
    return r.returncode == 0


def check_gates() -> bool:
    r = run([str(GROUPS / "02-门禁回归" / "01-门禁回归.py")])
    return r.returncode == 0


def check_multisession() -> bool:
    r = run([str(GROUPS / "03-多会话组" / "01-多会话回归.py")])
    return r.returncode == 0


def check_rule_model() -> bool:
    r = run([str(GROUPS / "04-规则模型" / "00-规则回归.py")])
    return r.returncode == 0


def check_trace() -> bool:
    r = run([str(GROUPS / "05-追溯边表" / "00-追溯回归.py")])
    return r.returncode == 0


def check_anchor_freeze() -> bool:
    r = run([str(GROUPS / "06-节点锚冻结" / "00-锚冻结回归.py")])
    return r.returncode == 0


def check_process() -> bool:
    r = run([str(GROUPS / "07-过程件机制" / "00-过程件回归.py")])
    return r.returncode == 0


def check_continuity() -> bool:
    r = run([str(GROUPS / "08-连续性组" / "01-连续性回归.py")])
    return r.returncode == 0


def check_leak_plug() -> bool:
    r = run([str(GROUPS / "09-堵漏回归" / "01-堵漏回归.py")])
    return r.returncode == 0


def check_write_precheck() -> bool:
    r = run([str(GROUPS / "10-写入前置组" / "01-写入前置回归.py")])
    return r.returncode == 0


def check_source_finish() -> bool:
    r = run([str(GROUPS / "11-依据收尾组" / "01-依据收尾回归.py")])
    return r.returncode == 0


def check_passing_fixture() -> bool:
    r = run([str(GROUPS / "12-通过态回归" / "01-通过态回归.py")])
    return r.returncode == 0


def check_gate_hardening() -> bool:
    """新增闸门的负样：未标判断类别、底本无状态来源、临时目录不入发现。"""
    import importlib.util
    tmp = Path(tempfile.mkdtemp(prefix="gate-"))
    step33 = tmp / "2.3"
    step33.mkdir()
    (step33 / "点检表.md").write_text(
        "| 材料名称 | 文件路径 | 判定档次 | 判定理由 | 状态来源 |\n"
        "|---|---|---|---|---|\n"
        "| A | 00-文档编制工具/README.md | 底本 | 正本 |  |\n",
        encoding="utf-8")
    r33 = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "承重件核对",
               "--task-root", str(tmp), "--step-dir", str(step33)])
    (tmp / "临时" / "9.9").mkdir(parents=True)
    (tmp / "临时" / "9.9" / "D-1-1-研读记录-9.9.md").write_text("# x\n", encoding="utf-8")
    (tmp / "9.9").mkdir()
    (tmp / "9.9" / "D-1-1-研读记录-9.9.md").write_text("# x\n", encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "wc", TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "04-五查总跑引擎.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    steps = [p.name for p in m.discover(tmp, {"steps": {"discover": "D-1-1-*.md"}})]
    return (r33.returncode == 1
            and "临时" not in steps and "9.9" in steps)


def check_rework_timeline() -> bool:
    """返工段与回执声明：重发批次不截断旧事件；起止不得晚于首行；回执不得代沉默、指纹须对现行件。"""
    import hashlib
    import json
    import os
    tmp = Path(tempfile.mkdtemp(prefix="rework-"))
    (tmp / "批次状态.json").write_text(json.dumps({
        "issued_at": "2026-12-13 15:59", "rework_range": ["3.5"],
    }, ensure_ascii=False), encoding="utf-8")
    step = tmp / "3.5"
    step.mkdir()
    d1 = step / "D-1-1-研读记录-3.5.md"
    d1.write_text("# 源\n", encoding="utf-8")
    d3 = step / "D-1-3-结果记录-3.5.md"
    d3.write_text(
        "| 序号 | 事项 | 起止时间 |\n|---|---|---|\n"
        "| 1 | 读 8.4 | 15:21:31–15:22:00 |\n\n"
        "开始 2026-12-13 15:21:31，结束 2026-12-13 15:22:00。\n",
        encoding="utf-8")
    d4 = step / "D-1-4-审核记录-3.5.md"
    d4.write_text("# 审核\n", encoding="utf-8")
    for p, t in ((d1, 1765610491), (d3, 1765610520), (d4, 1765610530)):
        os.utime(p, (t, t))
    (tmp / "取证事件.jsonl").write_text(
        json.dumps({"event": "read", "step": "3.5", "ts": "2026-12-13 15:21:31",
                    "read_id": "r1", "intent": "读"}, ensure_ascii=False) + "\n"
        + json.dumps({"event": "publish", "step": "3.5", "ts": "2026-12-13 15:22:00",
                      "out": str(d3)}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    r_ok = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"), "时间核对",
                "--task-root", str(tmp), "--step-dir", str(step)])
    d3.write_text(
        "| 序号 | 事项 | 起止时间 |\n|---|---|---|\n"
        "| 1 | 读 8.4 | 15:21:31–15:22:00 |\n\n"
        "开始 2026-12-13 15:59:40，结束 2026-12-13 16:00:00。\n",
        encoding="utf-8")
    r_bad = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"), "时间核对",
                 "--task-root", str(tmp), "--step-dir", str(step)])
    rec = step / "读者回执.md"
    rec.write_text(
        "| 项目编号 | 材料名称 | 文件版本 | 页码位置 |\n|---|---|---|---|\n"
        "| 1 | 3.4 标题清单 | 改后 deadbeef（34 题） | 35 |\n\n"
        "| 项目编号 | 读到位置 | 卡点类型 | 回执数目 | 处置类别 | 处置位置 |\n"
        "|---|---|---|---|---|---|\n"
        "| R-01 | 块题 | 无卡点 | 0 | 不改 | — |\n",
        encoding="utf-8")
    fp = hashlib.sha256(rec.read_bytes()).hexdigest()[:8]
    (step / "D-1-4-审核记录-3.5.md").write_text(
        "| 序号 | 文档名称 | 被审件指纹 |\n|---|---|---|\n"
        f"| 1 | 读者回执.md | {fp} |\n", encoding="utf-8")
    r_rec = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "过程件核对",
                 "--task-root", str(tmp), "--step-dir", str(step)])
    return (r_ok.returncode == 0 and r_bad.returncode == 1
            and "开始晚于首行起" in (r_bad.stdout or "")
            and r_rec.returncode == 1
            and "无卡点" in (r_rec.stdout or "")
            and "不对应现行件" in (r_rec.stdout or ""))


def check_rule_settings() -> bool:
    """设置命令：接管后写 clause_check 并记台账；无接管、坏键、坏值均拦。"""
    import json
    tmp = Path(tempfile.mkdtemp(prefix="settings-"))
    state = tmp / "批次状态.json"
    base = {
        "active": True, "batch": "b", "current_step": "4.4",
        "owner": {"session_id": "other", "pid": 1,
                  "started_at": "2026-01-01 00:00"},
    }
    state.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
    r_ok = run([str(tool), "设置", "--task-root", str(tmp),
                "--key", "clause_check", "--value", "warn",
                "--confirmer", "reg", "--reason", "reg", "--takeover"])
    d = json.loads(state.read_text(encoding="utf-8"))
    ledger = tmp / "开关台账.jsonl"
    records = []
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    ok = (r_ok.returncode == 0 and d.get("clause_check") == "warn"
          and any(x.get("key") == "clause_check" and x.get("value") == "warn"
                  for x in records))
    state.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    r_no = run([str(tool), "设置", "--task-root", str(tmp),
                "--key", "clause_check", "--value", "warn",
                "--confirmer", "reg", "--reason", "reg"])
    r_bad_key = run([str(tool), "设置", "--task-root", str(tmp),
                     "--key", "x", "--value", "y",
                     "--confirmer", "reg", "--reason", "reg", "--takeover"])
    r_bad_val = run([str(tool), "设置", "--task-root", str(tmp),
                     "--key", "clause_check", "--value", "x",
                     "--confirmer", "reg", "--reason", "reg", "--takeover"])
    return (ok and r_no.returncode == 2
            and r_bad_key.returncode == 2 and r_bad_val.returncode == 2)


def check_publish_stages() -> bool:
    """发布阶段表与回退文案：计划 0 在源 1 前；回退文案按阶段号说先后。"""
    import importlib.util
    p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "10-发布代理引擎.py"
    spec = importlib.util.spec_from_file_location("broker", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ok_map = (m.stage_of(Path("D-1-2-x.md")) == (0, "计划")
              and m.stage_of(Path("D-1-1-x.md")) == (1, "源")
              and m.stage_of(Path("D-1-5-x.md")) == (6, "展示"))
    msg = m.stage_order_message(1, 0, "源", "计划")
    ok_msg = ("应先 计划（0）后 源（1）" in msg
              and "计划 0、源 1" in msg
              and "应先 源" not in msg)
    order = m.publish_stages()["order"] if hasattr(m, "publish_stages") else []
    ok_order = order[:2] == ["D-1-2", "D-1-1"]
    return ok_map and ok_msg and ok_order


def check_publish_chain() -> bool:
    """整链发布：dry-run 按计划先于源；缺件不发；回退须 revision+chain。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "broker", TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "10-发布代理引擎.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ok_rule = (not m.stage_regress_ok(0, 1, False, False)
               and not m.stage_regress_ok(0, 1, True, False)
               and not m.stage_regress_ok(0, 1, False, True)
               and m.stage_regress_ok(0, 1, True, True))
    tmp = Path(tempfile.mkdtemp(prefix="chain-"))
    stage = tmp / "4.4" / "临时"
    stage.mkdir(parents=True)
    for n in ("D-1-2-计划清单-4.4.md", "D-1-1-研读记录-4.4.md", "D-1-3-结果记录-4.4.md",
              "D-1-4-审核记录-4.4.md", "D-1-6-展示记录-4.4.md", "D-1-5-分项展示-4.4.md", "概念清单.md"):
        (stage / n).write_text("# x\n", encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
    r_ok = run([str(tool), "发布链", "--step", "4.4", "--stage-dir", str(stage),
                "--task-root", str(tmp), "--dry-run"])
    order_ok = False
    if r_ok.returncode == 0:
        lines = [l for l in (r_ok.stdout or "").splitlines() if "\t" in l]
        keys = [l.split("\t")[0] for l in lines]
        order_ok = keys[:3] == ["D-1-2", "D-1-1", "content"]
    (stage / "D-1-3-结果记录-4.4.md").unlink()
    r_bad = run([str(tool), "发布链", "--step", "4.4", "--stage-dir", str(stage),
                 "--task-root", str(tmp), "--dry-run"])
    return ok_rule and order_ok and r_bad.returncode == 2 and "缺 D-1-3-结果记录-4.4.md" in (r_bad.stdout or "")


def check_idle_ratio() -> bool:
    """空转检出：同理由满表必拦，分散表过；6.7 断点少于 6.8 冷读必拦。"""
    tmp = Path(tempfile.mkdtemp(prefix="idle-"))
    step = tmp / "6.2"
    step.mkdir()
    head = "| 行号 | 候选 | 上下文 | 处置 |\n|---|---|---|---|\n"
    rows = "".join(f"| {i} | 一 | x | 留：非数字名 |\n" for i in range(1, 11))
    (step / "数字与喻体清单.md").write_text(head + rows, encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    r_bad = run([str(tool), "空转检出", str(step)])
    varied = "".join(f"| {i} | 一 | x | 留：类{i % 5} |\n" for i in range(1, 11))
    (step / "数字与喻体清单.md").write_text(head + varied, encoding="utf-8")
    r_ok = run([str(tool), "空转检出", str(step)])
    s67 = tmp / "6.7"
    s67.mkdir()
    s68 = tmp / "6.8"
    s68.mkdir()
    (s67 / "断点清单.md").write_text(
        "| 序号 | 位置 | 断点 |\n|---|---|---|\n", encoding="utf-8")
    (s68 / "冷读回执.md").write_text(
        "| 序号 | 位置 | 断点 |\n|---|---|---|\n| 1 | 1 | 卡住 |\n| 2 | 2 | 重读 |\n",
        encoding="utf-8")
    r_cross = run([str(tool), "空转检出", str(s67)])
    return (r_bad.returncode == 1 and r_ok.returncode == 0
            and r_cross.returncode == 1)


def check_snapshot_fp() -> bool:
    """冻结快照：记录指纹与现行件不符但快照同指纹时，真查放行；无快照拦。"""
    import hashlib
    tmp = Path(tempfile.mkdtemp(prefix="snap-"))
    step = tmp / "4.4"
    (step / "读据快照").mkdir(parents=True)
    src = step / "src.md"
    old = "# 源\n\n第一句。\n第二句。\n"
    # 按字节写，不用 write_text：Windows 上 write_text 会把换行转成 CRLF，指纹就算不上。
    src.write_bytes(old.encode("utf-8"))
    old_fp = hashlib.sha256(old.encode("utf-8")).hexdigest()[:8]
    snap = step / "读据快照" / f"src-{old_fp}.md"
    snap.write_bytes(old.encode("utf-8"))
    src.write_bytes("# 源\n\n改过的第一句。\n第二句。\n".encode("utf-8"))
    (step / "D-1-1-研读记录-4.4.md").write_text(
        "| 文件路径 | 读到行号 | 指纹 | read_id | 原文引句 |\n"
        "|---|---|---|---|---|\n"
        f"| src.md | 3 | {old_fp} | r1 | 第一句。 |\n",
        encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "04-五查总跑.py"
    r_ok = run([str(tool), "真查", str(step), "--profile", "doc-authoring"])
    snap.unlink()
    r_bad = run([str(tool), "真查", str(step), "--profile", "doc-authoring"])
    return (r_ok.returncode == 0
            and r_bad.returncode == 1
            and "fp_mismatch" in (r_bad.stdout or ""))


def check_routing_workitem() -> bool:
    """发卡只认工作项号：strict 档给 --step 即拒。"""
    tmp = Path(tempfile.mkdtemp(prefix="route-"))
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
    base = [str(tool), "发卡", "--task-root", str(tmp), "--batch", "b1",
            "--step", "1.3", "--name", "n", "--action", "a",
            "--output", "o", "--criteria", "c"]
    strict = run(base + ["--mode", "strict"])
    return strict.returncode == 2 and "只认工作项号" in (strict.stdout or "")


def check_watchman() -> bool:
    """守望：与最近发布事件一致放行；改过与缺件都拦。"""
    import hashlib
    import json
    tmp = Path(tempfile.mkdtemp(prefix="watch-"))
    step = tmp / "1.1"
    step.mkdir()
    doc = step / "产出.md"
    body = "# 稿\n\n一句。\n".encode("utf-8")
    doc.write_bytes(body)
    fp = hashlib.sha256(body).hexdigest()[:8]
    (tmp / "入口文件.md").write_text("# 入口\n", encoding="utf-8")
    (tmp / "取证事件.jsonl").write_text(
        json.dumps({"event": "publish", "step": "1.1",
                    "out": str(doc), "fp": fp}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"
    ok = run([str(tool), "守望核对", "--task-root", str(tmp)])
    doc.write_bytes(body + "  改过。\n".encode("utf-8"))
    changed = run([str(tool), "守望核对", "--task-root", str(tmp)])
    doc.unlink()
    missing = run([str(tool), "守望核对", "--task-root", str(tmp)])
    return (ok.returncode == 0
            and changed.returncode == 1
            and missing.returncode == 1)


def check_claim_table() -> bool:
    """断言核对：表合法放行；格式错、重号、缺 read_id 与缺节都拦。"""
    tmp = Path(tempfile.mkdtemp(prefix="claim-"))
    ledger = tmp / "取证事件.jsonl"
    ledger.write_text(
        '{"event": "read", "read_id": "r1"}\n{"event": "read", "read_id": "r2"}\n',
        encoding="utf-8")
    good = tmp / "好稿.md"
    good.write_text(
        "# 正文\n\n## 断言与引句\n\n"
        "| claim | 断言 | read_id |\n|---|---|---|\n"
        "| 4.2-C01 | 第一句判断 | r1 |\n| 4.3-C02 | 第二句判断 | r2 |\n",
        encoding="utf-8")
    bad = tmp / "坏稿.md"
    bad.write_text(
        "# 正文\n\n## 断言与引句\n\n"
        "| claim | 断言 | read_id |\n|---|---|---|\n"
        "| 4.2-1 | 格式不对 | r1 |\n| 4.2-C02 | 重复 | r1 |\n"
        "| 4.2-C02 | 缺 read_id |  |\n",
        encoding="utf-8")
    empty = tmp / "无节.md"
    empty.write_text("# 正文\n\n没有这一节。\n", encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
    r_ok = run([str(tool), "断言核对", str(good), "--ledger", str(ledger)])
    r_bad = run([str(tool), "断言核对", str(bad), "--ledger", str(ledger)])
    r_none = run([str(tool), "断言核对", str(empty), "--ledger", str(ledger)])
    return (r_ok.returncode == 0 and r_bad.returncode == 1
            and r_none.returncode == 1)


def check_render() -> bool:
    """渲染：读据行按 read_id 生成；缺 id 拦；偏差从台账与事件取，不靠作者填。"""
    import json
    tmp = Path(tempfile.mkdtemp(prefix="render-"))
    (tmp / "入口文件.md").write_text("# 入口\n", encoding="utf-8")
    (tmp / "取证事件.jsonl").write_text("\n".join([
        json.dumps({"event": "read", "read_id": "r1", "step": "1.2",
                    "file": "源.md", "lines": [3, 5], "fp": "abcd1234",
                    "quote": "第一句引句。"}, ensure_ascii=False),
        json.dumps({"event": "publish", "step": "1.2", "out": "产出.md",
                    "fp": "ffff0000", "stage": 2, "revision": True},
                   ensure_ascii=False),
    ]) + "\n", encoding="utf-8")
    (tmp / "五查运行台账.jsonl").write_text(
        json.dumps({"run_id": "x", "role": "writer", "ts": "2026-12-14 10:00:00",
                    "exit": 1,
                    "steps": {"1.2": {"pass": False, "fail": 2, "warn": 0}}},
                   ensure_ascii=False) + "\n", encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
    rows = run([str(tool), "读据行", "--task-root", str(tmp), "--read-id", "r1"])
    miss = run([str(tool), "读据行", "--task-root", str(tmp), "--read-id", "r9"])
    dev = run([str(tool), "偏差", "--task-root", str(tmp), "--step", "1.2"])
    return (rows.returncode == 0 and "源.md" in (rows.stdout or "")
            and "abcd1234" in (rows.stdout or "")
            and miss.returncode == 1
            and dev.returncode == 0 and "偏差：无" not in (dev.stdout or ""))


def check_admission() -> bool:
    """准入：八条齐放行；缺签、缺清单都拦。"""
    import hashlib
    import json
    tmp = Path(tempfile.mkdtemp(prefix="admit-"))
    guide = tmp / "指南.md"
    guide.write_text("# 指南\n\n| 步号 | 动作 |\n|---|---|\n| 1.1 | 写 |\n", encoding="utf-8")
    fp = hashlib.sha256(guide.read_bytes()).hexdigest()[:8]
    manifest = tmp / "清单.json"
    manifest.write_text(json.dumps({
        "guide": {"fp": fp}, "confirmed_by": "确认人",
        "steps": [{"id": "1.1", "action": "写", "outputs": ["产出"],
                   "criteria": {"clause": "7.1"}}],
    }, ensure_ascii=False), encoding="utf-8")
    rows = [{"no": n, "name": str(n), "verdict": "符合", "judge": "确认人", "note": "核过"}
            for n in (2, 3, 4, 5, 6, 8)]
    good = tmp / "好.json"
    good.write_text(json.dumps({"items": rows}, ensure_ascii=False), encoding="utf-8")
    bad = tmp / "坏.json"
    bad.write_text(json.dumps({"items": rows[:-1]}, ensure_ascii=False), encoding="utf-8")
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "01-清单接入.py"
    r_ok = run([str(tool), "准入", "--guide", str(guide), "--manifest", str(manifest),
                "--checklist", str(good)])
    r_bad = run([str(tool), "准入", "--guide", str(guide), "--manifest", str(manifest),
                 "--checklist", str(bad)])
    r_none = run([str(tool), "准入", "--guide", str(guide), "--manifest", str(manifest),
                  "--checklist", str(tmp / "没有.json")])
    return (r_ok.returncode == 0 and r_bad.returncode == 1
            and r_none.returncode == 1)


def check_semantic_key() -> bool:
    """语义毒样凭证：三处类型与承诺哈希，记出题会话，不含原句与行号。"""
    import json
    tmp = Path(tempfile.mkdtemp(prefix="semkey-"))
    clean = tmp / "clean.md"
    clean.write_text(
        "# 稿\n\n苹果，指一种水果。\n\n苹果，可食。\n\n本件共三项：甲、乙、丙。\n\n"
        "| 编号 | 项 | 引句 |\n|---|---|---|\n"
        "| 1 | 甲 | 这是一条足够长的引句用于埋点测试。 |\n", encoding="utf-8")
    key = tmp / "key.json"
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    r = run([str(tool), "毒样", "语义", "--clean", str(clean),
             "--out-dir", str(tmp / "out"), "--key", str(key)])
    if r.returncode != 0 or not key.is_file():
        return False
    d = json.loads(key.read_text(encoding="utf-8"))
    defs = d.get("defects") or []
    if len(defs) != 3 or not str(d.get("issuer") or "").strip():
        return False
    for x in defs:
        if not x.get("type") or not x.get("commit"):
            return False
        if "original" in x or "line" in x:
            return False
    return True


def check_restore() -> bool:
    """守望回退：有快照按指纹恢复并记 restore；无此指纹即拒。"""
    import hashlib
    import json
    tmp = Path(tempfile.mkdtemp(prefix="restore-"))
    (tmp / "快照").mkdir()
    (tmp / "入口文件.md").write_text("# 入口\n", encoding="utf-8")
    doc = tmp / "产出.md"
    old = "# 稿\n\n第一版。\n".encode("utf-8")
    doc.write_bytes("# 稿\n\n被人改过。\n".encode("utf-8"))
    snap = tmp / "快照" / "产出-aaaa1111-20261214-100000.md"
    snap.write_bytes(old)
    fp_old = hashlib.sha256(old).hexdigest()[:8]
    (tmp / "快照索引.jsonl").write_text(json.dumps({
        "event": "snapshot", "document": str(doc), "fp": fp_old,
        "snapshot": str(snap), "ts": "2026-12-14 10:00:00"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    broker = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "10-发布代理.py"

    def call(fp):
        payload = {"mode": "restore", "out": str(doc), "task_root": str(tmp), "fp": fp}
        return subprocess.run([sys.executable, str(broker), "正本"],
                              input=json.dumps(payload, ensure_ascii=False),
                              capture_output=True, text=True, encoding="utf-8")

    r_ok = call(fp_old)
    now_fp = hashlib.sha256(doc.read_bytes()).hexdigest()[:8]
    watch = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"), "守望核对",
                 "--task-root", str(tmp)])
    r_bad = call("deadbeef")
    return (r_ok.returncode == 0 and now_fp == fp_old
            and watch.returncode == 0 and r_bad.returncode == 2)


def check_rule_coverage() -> bool:
    """必读规则集：D-1-1 缺规则件读据，33 报未读；补上即过。"""
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="rules-"))
    step = tmp / "4.4"
    step.mkdir()
    d1 = step / "D-1-1-研读记录-4.4.md"
    decl = ("| 项目编号 | 单元号 | 转换类型 | 输入 | 转换规则或判据 | 输出元素与定位 | 核验方式与证据 | 责任与状态 | 组合与理由 |\n"
            "|---|---|---|---|---|---|---|---|---|\n"
            "| 1 | U-001 | 判断转换 | 规则.md 1-2 | 夹具 | 研读记录 | 独立核验记录 | 主笔/通过 | — |\n\n")
    audit = ("> 质量等级：一般\n\n" + decl +
             "| 项目编号 | 提示词条目 | 依据条款 | read_id | 落实位置 |\n"
             "|---|---|---|---|---|\n"
             "| W-01 | 整篇重做对着最新底本。 | 7.4.4 | r1 | 全文 |\n"
             "| W-02 | 每段只装一件事。 | §3.3 | r2 | 全文 |\n"
             "| W-03 | 词层写全。 | §3.5 | r3 | 全文 |\n"
             "| W-04 | 审查规则 00 号 7.1、7.2、7.3、7.7。 | 7.1、7.2、7.3、7.7 | r1 | 本步审查 |\n"
             "| W-05 | 审查按 03 号 §3 至 §6、§11、§12。 | §11、§12、§3 至 §6 | r2 | 本步审查 |\n\n"
             "| 项目编号 | 过程文档 | 审核依据 | 要求内容 | 读据位置 | 合例说明 | 反例说明 |\n"
             "|---|---|---|---|---|---|---|\n"
             "| P-01 | D-1-1 | 5.3、5.4 | 六项齐 | r4 | 本文 §二 | 只列书名不列行号 |\n"
             "| P-02 | D-1-2 | 5.3 | 计划在产出前 | r4 | 计划列出产出 | 计划晚于产出 |\n"
             "| P-03 | D-1-3 | 5.4 | 结果有起止 | r4 | 结果落点可开 | 结果无时间 |\n\n")
    head = ("| 文件路径 | 读到行号 | 指纹 | read_id | 原文引句 |\n"
            "|---|---|---|---|---|\n")
    import hashlib
    gpath = TOOL.parent / "02-系统需求" / "00-文档编制作业指南.md"
    gtext = gpath.read_text(encoding="utf-8")
    glines = gtext.splitlines()
    gline = next(i for i, ln in enumerate(glines, 1)
                 if "不是把旧稿小修小补" in ln)
    h53 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 5.3 真源取证与缺口登记"))
    h55 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 5.5 五查签收与放行"))
    qline = next(i for i in range(h53 + 1, h55)
                 if glines[i - 1].strip() and not glines[i - 1].lstrip().startswith("#"))
    qspan = f"{h53}-{h55 - 1}"
    gfp = hashlib.sha256(gpath.read_bytes()).hexdigest()[:8]
    guide = (f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {gline} | "
             f"{gfp} | r1 | {glines[gline - 1]} |\n"
             f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {qspan} | "
             f"{gfp} | r4 | {glines[qline - 1]} |\n")
    hr1 = next(i for i, ln in enumerate(glines, 1) if ln.startswith("### 7.1 机械核对"))
    hr_end = next(i for i, ln in enumerate(glines, 1) if ln.startswith("## 8 异常与记录"))
    rpath = TOOL / "20-判据资料" / "03-规则集" / "03-规则集-过程与依据.md"
    rlines = rpath.read_text(encoding="utf-8").splitlines()
    r3 = next(i for i, ln in enumerate(rlines, 1) if ln.startswith("## 3 "))
    rpart2 = next(i for i, ln in enumerate(rlines, 1) if ln.startswith("## 第二部分"))
    rfp = hashlib.sha256(rpath.read_bytes()).hexdigest()[:8]
    review = (f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {hr1}-{hr_end - 1} | "
              f"{gfp} | r4 | 审查规则 7.1 至 7.3、7.7 读据。 |\n"
              f"| 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/03-规则集-过程与依据.md | {r3}-{rpart2 - 1} | "
              f"{rfp} | r4 | 审查规则 03 号 §3 至 §6、§11、§12 读据。 |\n")
    d1.write_text(audit + head + guide + review, encoding="utf-8")
    (step / "D-1-2-计划清单-4.4.md").write_text(
        decl +
        "| 项目编号 | 计划事项 | 依据条款 | 产出文档 | 判据条款 | 审查角色 |\n"
        "|---|---|---|---|---|---|\n"
        "| P-01 | 写产出 | 7.4.4 | 产出.md | 7.4.4 | 主笔 |\n\n"
        "| 项目编号 | 输入文档 | 起止行 | 用途 | read_id |\n"
        "|---|---|---|---|---|\n"
        f"| I-01 | 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | {gline} | "
        "本步判据 | r1 |\n", encoding="utf-8")
    r_bad = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "承重件核对",
                 "--task-root", str(tmp), "--step-dir", str(step)])
    spath = TOOL / "20-判据资料" / "03-规则集" / "01-规则集-文风与表达.md"
    sfp = hashlib.sha256(spath.read_bytes()).hexdigest()[:8]
    style = (f"| 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md | 122 | {sfp} | "
             "r2 | 一条一行：左边写原来长什么样，右边写改成什么。 |\n"
             f"| 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/01-规则集-文风与表达.md | 211 | {sfp} | "
             "r3 | 本节管词层，要在全篇一次扫净。 |\n")
    cpath = TOOL / "20-判据资料" / "03-规则集" / "04-规则集-内容与边界.md"
    cl = cpath.read_text(encoding="utf-8").splitlines()
    cfp = hashlib.sha256(cpath.read_bytes()).hexdigest()[:8]
    c5 = next(i for i, ln in enumerate(cl, 1) if ln.startswith("## 5 内容与数字"))
    c7 = next(i for i, ln in enumerate(cl, 1) if ln.startswith("## 7 发现与记录"))
    dpath = TOOL / "20-判据资料" / "03-规则集" / "05-规则集-检测与组织.md"
    dl = dpath.read_text(encoding="utf-8").splitlines()
    dfp = hashlib.sha256(dpath.read_bytes()).hexdigest()[:8]
    d11 = next(i for i, ln in enumerate(dl, 1) if ln.startswith("## 11 审查组织"))
    d12 = next(i for i, ln in enumerate(dl, 1) if ln.startswith("## 第二部分"))
    extra = (f"| 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/04-规则集-内容与边界.md | {c5}-{c7 - 1} | {cfp} | r5 | {cl[c5 - 1]} |\n"
             f"| 00-文档编制工具/05-实现方案/20-判据资料/03-规则集/05-规则集-检测与组织.md | {d11}-{d12 - 1} | {dfp} | r6 | {dl[d11 - 1]} |\n")
    d1.write_text(audit + head + guide + review + style + extra, encoding="utf-8")
    r_ok = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "承重件核对",
                "--task-root", str(tmp), "--step-dir", str(step)])
    return (r_bad.returncode == 1 and "规则件未读" in (r_bad.stdout or "")
            and r_ok.returncode == 0)


def check_read_before_write() -> bool:
    """读前于写：D-1-1 齐时发内容放行；抽掉写作提示词或输入表即拒。"""
    import importlib.util
    gate_path = GROUPS / "02-门禁回归" / "01-门禁回归.py"
    spec = importlib.util.spec_from_file_location("gate_fixture", gate_path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    broker_path = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "10-发布代理引擎.py"
    bspec = importlib.util.spec_from_file_location("broker", broker_path)
    m = importlib.util.module_from_spec(bspec)
    bspec.loader.exec_module(m)
    root = gate.make_root(active=True)
    step = root / "4.4"
    ok, _ = m.coverage_fail("4.4", root, step)
    d1 = step / "D-1-1-研读记录-4.4.md"
    kept = [ln for ln in d1.read_text(encoding="utf-8").splitlines()
            if not ln.startswith("| W-")
            and "| 项目编号 | 提示词条目" not in ln]
    d1.write_text("\n".join(kept) + "\n", encoding="utf-8")
    prompt_bad, prompt_why = m.coverage_fail("4.4", root, step)
    root2 = gate.make_root(active=True)
    step2 = root2 / "4.4"
    d2 = step2 / "D-1-2-计划清单-4.4.md"
    kept2 = [ln for ln in d2.read_text(encoding="utf-8").splitlines()
             if not ln.startswith("| I-")
             and "| 项目编号 | 输入文档" not in ln]
    d2.write_text("\n".join(kept2) + "\n", encoding="utf-8")
    input_bad, input_why = m.coverage_fail("4.4", root2, step2)
    return (not ok and prompt_bad and "写作提示词" in prompt_why
            and input_bad and "输入表" in input_why)


def check_kit_prep() -> bool:
    """开工备料：正样一次生成入口文件与读件单；占位未填被七件核报缺；已有入口不覆盖；有批次根拒写；错等级与坏绑定拒。"""
    import json
    import importlib.util
    tool = str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py")
    root = Path(tempfile.mkdtemp(prefix="prep-ok-"))
    base = [tool, "备料", "--type", "15-问题方案报告", "--level", "良好",
            "--doc", "12-健康工程/01-研究报告/回归备料-试.md", "--task-root", str(root),
            "--prompt", "测试原话"]
    r = run(base)
    entry = root / "入口文件.md"
    text = entry.read_text(encoding="utf-8") if entry.is_file() else ""
    ok = (r.returncode == 0 and entry.is_file()
          and "开工读件单" in (r.stdout or "")
          and "七件缺项：等级登记、风险登记" in (r.stdout or "")
          and "## 七样参数" in text and "## 步骤清单冻结回执" in text)
    # 已有入口不覆盖
    before = entry.read_bytes() if entry.is_file() else b""
    r2 = run(base)
    ok = ok and r2.returncode == 0 and entry.is_file() and entry.read_bytes() == before \
        and "不覆盖" in (r2.stdout or "")
    # 缺字段负样：删掉一节再读
    root_miss = Path(tempfile.mkdtemp(prefix="prep-miss-"))
    (root_miss / "入口文件.md").write_text(
        "## 表A-1 入口页\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 所写文档 | x.md |\n", encoding="utf-8")
    r3 = run(base[:-4] + ["--task-root", str(root_miss), "--prompt", "测试原话"])
    ok = ok and r3.returncode == 0 and "七样参数" in (r3.stdout or "")
    # 已有批次根拒写
    root_batch = Path(tempfile.mkdtemp(prefix="prep-batch-"))
    (root_batch / "批次状态.json").write_text("{}", encoding="utf-8")
    r4 = run(base[:-4] + ["--task-root", str(root_batch), "--prompt", "测试原话"])
    ok = ok and r4.returncode == 1 and "已有批次" in (r4.stdout or "") \
        and not (root_batch / "入口文件.md").exists()
    # 错等级与坏类型
    r5 = run([tool, "备料", "--type", "15-问题方案报告", "--level", "草稿",
              "--doc", "12-健康工程/01-研究报告/回归备料-试.md", "--task-root", str(root)])
    r6 = run([tool, "备料", "--type", "不存在的类型", "--level", "良好",
              "--doc", "12-健康工程/01-研究报告/回归备料-试.md", "--task-root", str(root)])
    ok = ok and r5.returncode == 2 and r6.returncode == 2
    # 绑定指纹与清单过期负样：核验函数直调
    spec = importlib.util.spec_from_file_location(
        "prep_engine", TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "18-开工备料.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bpath = path_of("binding.问题方案报告")
    bdata = json.loads(bpath.read_text(encoding="utf-8"))
    mpath = TOOL / "20-判据资料" / "02-步骤清单" / "15-问题方案报告" / "03-执行清单.json"
    man = json.loads(mpath.read_text(encoding="utf-8"))
    tmpman = Path(tempfile.mkdtemp(prefix="prep-man-")) / "03-执行清单.json"
    man_bad = json.loads(json.dumps(man, ensure_ascii=False))
    man_bad["guide"]["fp"] = "00000000"
    tmpman.write_text(json.dumps(man_bad, ensure_ascii=False), encoding="utf-8")
    m1, why1 = mod._validate(tmpman, bdata, bpath)
    man_bad = json.loads(json.dumps(man, ensure_ascii=False))
    man_bad["type_binding"]["binding_fp"] = "00000000"
    tmpman.write_text(json.dumps(man_bad, ensure_ascii=False), encoding="utf-8")
    m2, why2 = mod._validate(tmpman, bdata, bpath)
    ok = ok and m1 is None and "主指南指纹" in why1 and m2 is None and "类型绑定指纹" in why2
    # 取引句批读：按执行清单本步 required_reading 一次取全并记读事件
    rd = Path(tempfile.mkdtemp(prefix="prep-read-"))
    man_read = {"steps": [{"id": "1", "required_reading": [
        {"path": rel_path("excerpts.guide_6_1"),
         "start": 13, "end": 129, "purpose": "第 1 阶段判据"},
        {"path": rel_path("excerpts.overview_3_2"),
         "start": 13, "end": 34, "purpose": "每步五阶段"}]}]}
    mp_read = rd / "m.json"
    mp_read.write_text(json.dumps(man_read, ensure_ascii=False), encoding="utf-8")
    (rd / "批次状态.json").write_text(json.dumps({"manifest": str(mp_read)}, ensure_ascii=False),
                                  encoding="utf-8")
    read_tool = str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py")
    r7 = run([read_tool, "取引句", "--step", "1", "--all-required", "--task-root", str(rd)])
    led = rd / "取证事件.jsonl"
    ok = ok and r7.returncode == 0 and "批读完成" in (r7.stdout or "") \
        and led.is_file() and len(led.read_text(encoding="utf-8").splitlines()) == 2
    # 停点议单骨架
    spec2 = importlib.util.spec_from_file_location(
        "tskel", TOOL / "10-运行程序" / "02-脚本底座" / "模板骨架.py")
    ts = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(ts)
    agdir = Path(tempfile.mkdtemp(prefix="prep-agenda-"))
    agp = ts.write_agenda_skeleton(agdir)
    ok = ok and agp is not None and agp.name == "停点议单.md" \
        and "项号" in agp.read_text(encoding="utf-8")
    for d in (root, root_miss, root_batch, tmpman.parent, rd, agdir):
        shutil.rmtree(d, ignore_errors=True)
    return ok


def _run_cases() -> int:
    cases = [
        ("模板核对 正样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"), "模板核对",
                          str(SAMPLES / "03-模板核对" / "01-正样文件"),
                          "--only", "D-5-6", "--allow-missing"], 0),
        ("模板核对 负样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"), "模板核对",
                          str(SAMPLES / "03-模板核对" / "02-负样文件"),
                          "--only", "D-5-6", "--allow-missing"], 1),
        ("模板核对 架构列负样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"), "模板核对",
                          str(SAMPLES / "03-模板核对" / "03-架构表列负样"),
                          "--only", "D-5-6", "--allow-missing"], 1),
        ("审查回执 正样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"), "回执核对",
                          str(SAMPLES / "02-审查回执" / "01-正样文件"),
                          "--task-root", str(SAMPLES / "02-审查回执" / "01-正样文件")], 0),
        ("审查回执 负样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"), "回执核对",
                          str(SAMPLES / "02-审查回执" / "02-负样文件"),
                          "--task-root", str(SAMPLES / "02-审查回执" / "02-负样文件")], 1),
        ("审查回执 拆分负样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"), "回执核对",
                          str(SAMPLES / "02-审查回执" / "03-拆分负样"),
                          "--task-root", str(SAMPLES / "02-审查回执" / "03-拆分负样")], 1),
        ("审查回执 无拆分单", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"), "回执核对",
                          str(SAMPLES / "02-审查回执" / "04-无拆分单"),
                          "--task-root", str(SAMPLES / "02-审查回执" / "04-无拆分单"),
                          "--require-split"], 1),
        ("范例类型 正样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "范例类型核对",
                          "--task-root", str(SAMPLES / "05-范例类型" / "01-正样"),
                          "--step-dir", str(SAMPLES / "05-范例类型" / "01-正样"),
                          "--strict"], 0),
        ("范例类型 负样", [str(TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"), "范例类型核对",
                          "--task-root", str(SAMPLES / "05-范例类型" / "02-负样"),
                          "--step-dir", str(SAMPLES / "05-范例类型" / "02-负样"),
                          "--strict"], 1),
        ("运行期封闭 正负样", [str(GROUPS / "17-运行期封闭" / "01-运行期封闭回归.py")], 0),
        ("写入闸 Bash 分档 正负样", [str(GROUPS / "18-写入闸与发布通道" / "01-写入闸与发布通道回归.py")], 0),
    ]
    bad = 0
    for name, args, want in cases:
        r = run(args)
        ok = r.returncode == want
        print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
        if not ok:
            bad += 1
            for line in (r.stdout or "").splitlines()[-8:]:
                print("    " + line)
    if check_item_sheet():
        print("PASS  条目抽检 列齐  期望 0，实际 0")
    else:
        print("FAIL  条目抽检 列齐  期望 0，实际 1")
        bad += 1
    if check_coverage():
        print("PASS  覆盖核对 正负样  期望 0/1，实际 0/1")
    else:
        print("FAIL  覆盖核对 正负样  期望 0/1，实际不符")
        bad += 1
    if check_subagent():
        print("PASS  子代理闸 正负样  期望 0，实际 0")
    else:
        print("FAIL  子代理闸 正负样  期望 0，实际 1")
        bad += 1
    if check_gates():
        print("PASS  写入门与收工闸 正负样  期望 0，实际 0")
    else:
        print("FAIL  写入门与收工闸 正负样  期望 0，实际 1")
        bad += 1
    if check_multisession():
        print("PASS  多会话占用与隔离开  期望 0，实际 0")
    else:
        print("FAIL  多会话占用与隔离  期望 0，实际 1")
        bad += 1
    if check_rule_model():
        print("PASS  规则模型 正负样  期望 0，实际 0")
    else:
        print("FAIL  规则模型 正负样  期望 0，实际 1")
        bad += 1
    if check_trace():
        print("PASS  追溯边表 正负样  期望 0，实际 0")
    else:
        print("FAIL  追溯边表 正负样  期望 0，实际 1")
        bad += 1
    if check_anchor_freeze():
        print("PASS  节点锚冻结 正负样  期望 0，实际 0")
    else:
        print("FAIL  节点锚冻结 正负样  期望 0，实际 1")
        bad += 1
    if check_process():
        print("PASS  过程件机制 正负样  期望 0，实际 0")
    else:
        print("FAIL  过程件机制 正负样  期望 0，实际 1")
        bad += 1
    if check_gate_hardening():
        print("PASS  新增闸门 负样  期望 1/1/不入发现，实际符合")
    else:
        print("FAIL  新增闸门 负样  期望 1/1/不入发现，实际不符")
    if check_rework_timeline():
        print("PASS  返工时间线与回执声明  期望 0/1/1，实际符合")
    else:
        print("FAIL  返工时间线与回执声明  期望 0/1/1，实际不符")
    if check_rule_coverage():
        print("PASS  必读规则集覆盖  期望 1/0，实际符合")
    else:
        print("FAIL  必读规则集覆盖  期望 1/0，实际不符")
        bad += 1
    if check_read_before_write():
        print("PASS  读前于写  期望 0/1，实际符合")
    else:
        print("FAIL  读前于写  期望 0/1，实际不符")
        bad += 1
    if check_rule_settings():
        print("PASS  工作项设置  期望 0/2，实际符合")
    else:
        print("FAIL  工作项设置  期望 0/2，实际不符")
        bad += 1
    if check_snapshot_fp():
        print("PASS  冻结快照指纹  期望 0/1，实际符合")
    else:
        print("FAIL  冻结快照指纹  期望 0/1，实际不符")
        bad += 1
    if check_publish_stages():
        print("PASS  发布阶段次序  期望 0，实际 0")
    else:
        print("FAIL  发布阶段次序  期望 0，实际 1")
        bad += 1
    if check_publish_chain():
        print("PASS  整链发布  期望 0/2，实际符合")
    else:
        print("FAIL  整链发布  期望 0/2，实际不符")
        bad += 1
    if check_idle_ratio():
        print("PASS  空转检出  期望 1/0/1，实际符合")
    else:
        print("FAIL  空转检出  期望 1/0/1，实际不符")
        bad += 1
    if check_routing_workitem():
        print("PASS  发卡只认工作项号  期望 2/0，实际符合")
    else:
        print("FAIL  发卡只认工作项号  期望 2/0，实际不符")
        bad += 1
    if check_watchman():
        print("PASS  守望核对  期望 0/1/1，实际符合")
    else:
        print("FAIL  守望核对  期望 0/1/1，实际不符")
        bad += 1
    if check_claim_table():
        print("PASS  断言与引句  期望 0/1/1，实际符合")
    else:
        print("FAIL  断言与引句  期望 0/1/1，实际不符")
        bad += 1
    if check_render():
        print("PASS  读据行与偏差渲染  期望 0/1/非无，实际符合")
    else:
        print("FAIL  读据行与偏差渲染  期望 0/1/非无，实际不符")
        bad += 1
    if check_admission():
        print("PASS  八条准入  期望 0/1/1，实际符合")
    else:
        print("FAIL  八条准入  期望 0/1/1，实际不符")
        bad += 1
    if check_semantic_key():
        print("PASS  语义毒样凭证  期望 三处承诺哈希与 issuer，实际符合")
    else:
        print("FAIL  语义毒样凭证  期望 三处承诺哈希与 issuer，实际不符")
        bad += 1
    if check_restore():
        print("PASS  守望回退  期望 0/0/2，实际符合")
    else:
        print("FAIL  守望回退  期望 0/0/2，实际不符")
        bad += 1
    if check_continuity():
        print("PASS  第五问连续性  期望 一正三负全过，实际 4/4")
    else:
        print("FAIL  第五问连续性  期望 一正三负全过，实际不符")
        bad += 1
    if check_leak_plug():
        print("PASS  B0 堵漏  期望 修订核、重开、偏差三过，实际 3/3")
    else:
        print("FAIL  B0 堵漏  期望 修订核、重开、偏差三过，实际不符")
        bad += 1
    if check_write_precheck():
        print("PASS  B1 写入前置  期望 九过，实际 9/9")
    else:
        print("FAIL  B1 写入前置  期望 九过，实际不符")
        bad += 1
    if check_source_finish():
        print("PASS  B3 依据与收尾  期望 四过，实际 4/4")
    else:
        print("FAIL  B3 依据与收尾  期望 四过，实际不符")
        bad += 1
    if check_passing_fixture():
        print("PASS  通过态 03 端到端  期望 0，实际 0")
    else:
        print("FAIL  通过态 03 端到端  期望 0，实际不符")
        bad += 1
    if check_direct_commands():
        print("PASS  十一命令直调  期望全过，实际全过")
    else:
        print("FAIL  十一命令直调  期望全过，实际不符")
        bad += 1
    if check_model_4():
        print("PASS  模型 4.0 回归  期望全过，实际全过")
    else:
        print("FAIL  模型 4.0 回归  期望全过，实际不符")
        bad += 1
    if check_kit_prep():
        print("PASS  开工备料  期望 正样生成、占位报缺、已有不覆盖、坏输入拒")
    else:
        print("FAIL  开工备料  期望 正样生成、占位报缺、已有不覆盖、坏输入拒")
        bad += 1
    print("")
    total = len(cases) + 33
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


TEST_STEPS = ("逐层装配体验证", "全量回归", "系统测试", "试跑验证", "登记待发布版本", "写版本清单")
TEST_RECORD_FIELDS = ("记录编号", "批次号", "步骤", "结论", "不通过项数", "日志路径", "执行人员")
VERSION_LIST_FIELDS = ("版本号", "版本清单", "测试结果", "试跑验证", "登记日期", "确认人")
LAYER_RECORD_FIELDS = ("记录编号", "层节点编号", "层版本", "层级验证判据", "结论",
                       "不通过项数", "不通过明细", "执行人员")
LAYER_RECEIPT_FIELDS = ("层节点编号", "层版本", "结论", "不通过项数", "不通过明细")
LAYER_RECEIPT_EXTRA = ("构件逐件指纹", "层间接口指纹")
RELEASE_LIST_ELEMENTS = ("版本号", "层节点编号", "层版本", "构件清单", "接口核对结论",
                         "文件落点", "登记日期", "确认人")

LAYER_ORDER = ("JZ-01", "JZ-02", "JZ-03", "JZ-04", "JZ-05", "JZ-06", "JZ-07")

LAYERS = {
    "JZ-01": {"名称": "基础装配体", "直接下级": ["GJ-04", "GJ-30", "GJ-36"], "层版本号": "v1.0"},
    "JZ-02": {"名称": "规则与类型装配体",
              "直接下级": ["GJ-01", "GJ-02", "GJ-03", "GJ-05", "GJ-24"], "层版本号": "v1.0"},
    "JZ-03": {"名称": "台账与通道装配体",
              "直接下级": ["GJ-20", "GJ-21", "GJ-22"], "层版本号": "v1.0"},
    "JZ-04": {"名称": "编制执行装配体",
              "直接下级": ["GJ-06", "GJ-07", "GJ-08", "GJ-09", "GJ-10", "GJ-11", "GJ-12",
                          "GJ-13", "GJ-14", "GJ-15"], "层版本号": "v1.0"},
    "JZ-05": {"名称": "检查审查装配体",
              "直接下级": ["GJ-16", "GJ-17", "GJ-18", "GJ-19"], "层版本号": "v1.0"},
    "JZ-06": {"名称": "维护保障装配体",
              "直接下级": ["GJ-23", "GJ-25", "GJ-26", "GJ-27", "GJ-28", "GJ-29", "GJ-31",
                          "GJ-32", "GJ-33", "GJ-34", "GJ-35"], "层版本号": "v1.0"},
    "JZ-07": {"名称": "文档编制工具一版",
              "直接下级": ["JZ-01", "JZ-02", "JZ-03", "JZ-04", "JZ-05", "JZ-06"], "层版本号": "v1.0"},
}

LAYER_CRITERIA = {
    "JZ-01": "公共底座可导入且接口清单一致；登记表与命令映射结构完整；路径登记可解析",
    "JZ-02": "7 阶段 46 步与通用步骤表逐条对应；规则集与内容规定契约逐条对应；模板齐；类型绑定生成与校验正反例",
    "JZ-03": "台账读写、哈希链与断点回读；证据查询正反例；发布打包与公开仓库扫描干跑",
    "JZ-04": "技能入口与错误提示模板齐；46 步步骤卡可渲染且步骤编号一致；批次四类命令通；七套阶段规程与阶段表一致",
    "JZ-05": "四只检查命令退出码 0、1、2；契约校验连实接口；审查、钩子、确认与否决按样例拦截放行",
    "JZ-06": "各构件正反例与异常样例；IF-37 命令分发、IF-39 实接口；部署升级与升级回退干跑",
    "JZ-07": "全量回归、系统测试与试跑验证",
}

# 每层检查项：(名称, 相对装配体目录的路径, 必需片段)。片段为空时只核文件存在且非空。
LAYER_CHECKS = {
    "JZ-01": (
        ("公共底座可导入", "GJ-36 公共底座程序/公共底座.py", "def "),
        ("接口清单一致", "GJ-36 公共底座程序/01-公共底座组件接口清单.md", "|"),
        ("登记表结构完整", "GJ-04 判据参数与登记表/00-路径登记表.json", '"paths"'),
        ("路径解析可用", "GJ-36 公共底座程序/路径登记.py", "def path_of"),
    ),
    "JZ-02": (
        ("四十六步在册", "GJ-01 作业指南文本/01-作业指南文本.md", "46 个通用步骤"),
        ("契约对号在册", "GJ-02 文档内容规定文本/08-文档内容规定契约.md", "J-01"),
        ("模板配套在册", "GJ-05 类型模板与配套件/05-类型模板/09-文档模板-通用文档.md", "文档模板"),
        ("类型绑定引擎在册", "GJ-24 类型绑定生成与校验程序/13-类型绑定引擎.py", "def validate_binding"),
    ),
    "JZ-03": (
        ("台账读写引擎在册", "GJ-20 过程记录格式与台账结构/台账读写.py", "def "),
        ("证据查询引擎在册", "GJ-22 证据查询命令与结果单模板/02-证据查询引擎.py", "def "),
        ("发布打包干跑在册", "GJ-21 发布打包与推送核对程序/10-发布代理引擎.py", "公开"),
    ),
    "JZ-04": (
        ("技能入口在册", "GJ-06 技能入口与入口文件/01-doc-authoring技能入口.md", "doc-authoring"),
        ("四十六张步骤卡在册", "GJ-07 步骤卡与提示渲染件/步骤卡索引.json", '"count": 46'),
        ("批次四类命令在册", "GJ-08 开工与批次管理程序/02-批次管理引擎.py", "开工"),
        ("阶段规程在册", "GJ-09 阶段一执行规程与阶段表/02-阶段表模板.md", ""),
    ),
    "JZ-05": (
        ("检查引擎在册", "GJ-16 机械检查命令与检查引擎/04-五查总跑.py", ""),
        ("契约校验引擎在册", "GJ-16 机械检查命令与检查引擎/14-契约校验引擎.py", "def "),
        ("审查子代理在册", "GJ-17 独立审查子代理提示与规程/08-审查抽检.py", ""),
        ("钩子脚本在册", "GJ-18 九只钩子脚本/00-会话启动.py", ""),
        ("确认登记在册", "GJ-19 确认登记程序与记录模板/16-确认登记引擎.py", ""),
    ),
    "JZ-06": (
        ("维护保障构件在册", "GJ-23 规则改版维护流程与回归入口/00-构件说明.md", "DF-53"),
        ("命令分发实接口在册", "GJ-35 版本发布与交付流程/00-构件说明.md", "IF-37"),
        ("全量回归实接口在册", "GJ-23 规则改版维护流程与回归入口/00-构件说明.md", "IF-39"),
    ),
    "JZ-07": (
        ("基础装配体在册", "JZ-01", ""),
        ("规则与类型装配体在册", "JZ-02", ""),
        ("台账与通道装配体在册", "JZ-03", ""),
        ("编制执行装配体在册", "JZ-04", ""),
        ("检查审查装配体在册", "JZ-05", ""),
        ("维护保障装配体在册", "JZ-06", ""),
        ("全量回归入口在册", "JZ-06/GJ-34 回归与试跑测试程序/00-回归测试.py", "全量回归"),
        ("试跑夹具在册", "JZ-06/GJ-34 回归与试跑测试程序/00-夹具生成.py", ""),
        ("测试流程约定在册", "JZ-06/GJ-34 回归与试跑测试程序/01-测试流程约定.md", "六步"),
    ),
}


def run_test_steps(step_results: list[tuple[str, bool]]) -> tuple[bool, str]:
    """按测试六步顺序逐项判；任一步失败停在当前步。返回 (是否全过, 停步名或空串)。"""
    names = [n for n, _ in step_results]
    if names != list(TEST_STEPS[:len(names)]):
        return False, "步骤顺序不合"
    for name, ok in step_results:
        if not ok:
            return False, name
    return len(step_results) == len(TEST_STEPS), "" if len(step_results) == len(TEST_STEPS) else "步骤不全"


def _find_member_dir(assembly: Path, member: str) -> Path | None:
    if not assembly.is_dir():
        return None
    for p in assembly.iterdir():
        if p.is_dir() and (p.name == member or p.name.startswith(member + " ")):
            return p
    return None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def verify_layer(layer: str, assembly: str, layer_version: str = "",
                 record: str = "", tester: str = "") -> dict:
    """按层节点编号做层级验证，返回层验证记录与层验证回执要素。"""
    out = {
        "ok": False,
        "记录编号": str(record or "").strip() or f"ZC-{layer}",
        "层节点编号": layer,
        "层版本": str(layer_version or "").strip() or str(LAYERS.get(layer, {}).get("层版本号", "")),
        "层级验证判据": LAYER_CRITERIA.get(layer, ""),
        "结论": "退回",
        "不通过项数": 0,
        "不通过明细": [],
        "执行人员": str(tester or "").strip() or "测试件工具",
        "日期": date.today().isoformat(),
        "检查项": [],
    }
    if layer not in LAYERS:
        out["code"] = "layer"
        out["error"] = f"未知集成节点：{layer}"
        out["结论"] = "退回"
        out["不通过项数"] = 1
        out["不通过明细"] = [f"未知集成节点：{layer}"]
        return out
    base = Path(assembly)
    expected = str(LAYERS[layer]["层版本号"])
    bad: list[str] = []
    if str(layer_version or "").strip() and str(layer_version).strip() != expected:
        bad.append(f"层版本不符：给出 {layer_version} 应为 {expected}")
    if not base.is_dir():
        bad.append(f"层装配体目录不在：{base}")
    else:
        rec = _read_json(base / "集成记录.json")
        if not isinstance(rec, dict):
            bad.append("集成记录不在或不是合法 JSON")
        else:
            if rec.get("层节点编号") != layer:
                bad.append(f"集成记录层节点编号不符：{rec.get('层节点编号')}")
            if rec.get("层版本") != expected:
                bad.append(f"集成记录层版本不符：{rec.get('层版本')}")
            if not str(rec.get("交接物摘要") or "").strip():
                bad.append("集成记录缺交接物摘要")
            if isinstance(rec.get("构件逐件指纹"), dict):
                out["构件逐件指纹"] = rec["构件逐件指纹"]
            if rec.get("层间接口指纹"):
                out["层间接口指纹"] = rec["层间接口指纹"]
        lst = _read_json(base / "待发布版本清单.json")
        if not isinstance(lst, dict):
            bad.append("待发布版本清单不在或不是合法 JSON")
        else:
            miss = [k for k in RELEASE_LIST_ELEMENTS if k not in lst]
            if miss:
                bad.append("待发布版本清单缺要素：" + "、".join(miss))
            if lst.get("层节点编号") != layer:
                bad.append(f"待发布版本清单层节点编号不符：{lst.get('层节点编号')}")
            if lst.get("层版本") != expected:
                bad.append(f"待发布版本清单层版本不符：{lst.get('层版本')}")
        for member in LAYERS[layer]["直接下级"]:
            mdir = _find_member_dir(base, member)
            if mdir is None:
                bad.append(f"直接下级不在：{member}")
            elif not any(p.is_file() for p in mdir.rglob("*")):
                bad.append(f"直接下级目录为空：{member}")
        checks = []
        for name, rel, marker in LAYER_CHECKS[layer]:
            p = base / rel
            if p.is_dir():
                hit = any(x.is_file() for x in p.rglob("*"))
            elif not p.is_file() or p.stat().st_size == 0:
                hit = False
            elif marker:
                hit = marker in p.read_text(encoding="utf-8", errors="ignore")
            else:
                hit = True
            checks.append({"检查项": name, "结果": "通过" if hit else "不通过"})
            if not hit:
                bad.append(f"检查项不通过：{name}（{rel}）")
        out["检查项"] = checks
    out["不通过明细"] = bad
    out["不通过项数"] = len(bad)
    out["结论"] = "放行" if not bad else "退回"
    out["ok"] = not bad
    return out


def write_layer_record(res: dict, out_raw: str) -> str:
    """写出层验证记录与层验证回执，JSON 与 Markdown 两份；返回 JSON 路径。"""
    p = Path(out_raw)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 层验证记录与回执", "", "| 栏目 | 内容 |", "|---|---|"]
    for key in ("记录编号", "层节点编号", "层版本", "层级验证判据", "结论",
                "不通过项数", "不通过明细", "执行人员", "日期"):
        val = res.get(key, "")
        if isinstance(val, list):
            val = "；".join(str(x) for x in val) if val else "无"
        lines.append(f"| {key} | {val} |")
    p.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def cmd_layer_verify(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="00-回归测试.py 层验证")
    ap.add_argument("--layer", required=True)
    ap.add_argument("--layer-version", default="")
    ap.add_argument("--assembly", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--record", default="")
    ap.add_argument("--tester", default="")
    args = ap.parse_args(argv)
    res = verify_layer(args.layer, args.assembly, args.layer_version, args.record, args.tester)
    if res.get("code") == "layer":
        print(json.dumps(res, ensure_ascii=False))
        return 2
    write_layer_record(res, args.out)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] else 1


def summarize_outcomes(batch: str, rules: str, log_path: str, outcomes: list[tuple[str, bool]]) -> dict:
    """按 IF-39 交全量回归结果：项数、不通过明细、日志路径与退出码。"""
    passed = sum(1 for _, ok in outcomes if ok)
    failed = [name for name, ok in outcomes if not ok]
    return {
        "批次": batch,
        "规则清单": [x.strip() for x in str(rules or "").split(",") if x.strip()],
        "通过项数": passed,
        "不通过项数": len(failed),
        "不通过明细": failed,
        "回归日志路径": str(log_path or ""),
        "退出码": 0 if not failed else 1,
    }


def 命令入口耗时() -> tuple[list[str], dict]:
    """回归运行 18 个命令入口并记录逐条耗时，供回归日志与 M-36-04 读数取用。"""
    import time as _time
    mp = path_of("mapping.commands")
    try:
        cmds = json.loads(Path(mp).read_text(encoding="utf-8")).get("commands") or {}
    except Exception:
        return [], {}
    rows: list[dict] = []
    for name, spec in cmds.items():
        entry = Path(str((spec or {}).get("file") or ""))
        if not entry.is_absolute():
            entry = REPO / entry
        call = [sys.executable, str(entry), "--help"]
        t0 = _time.perf_counter()
        rc = -1
        if entry.is_file():
            try:
                r = subprocess.run(call, capture_output=True, timeout=60, env=CHILD_ENV)
                rc = r.returncode
            except Exception:
                rc = -1
        sec = round(_time.perf_counter() - t0, 3)
        rows.append({"命令入口": name, "入口文件": str(entry), "耗时秒": sec, "退出码": rc})
    lines = ["", "# 命令入口耗时（全量回归运行 18 个命令入口并记录耗时）", "",
             "| 命令入口 | 入口文件 | 耗时秒 | 退出码 |", "|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['命令入口']} | {r['入口文件']} | {r['耗时秒']:.3f} | {r['退出码']} |")
    total = sum(r["耗时秒"] for r in rows)
    avg = round(total / len(rows), 3) if rows else 0.0
    lines += ["", f"命令入口 {len(rows)} 个；逐条耗时合计 {total:.3f} 秒；平均 {avg:.3f} 秒。"]
    info = {"入口数": len(rows), "逐条": rows, "合计秒": round(total, 3), "平均秒": avg}
    return lines, info


def 回归触发判定(覆盖清单: dict) -> dict:
    """回归触发按被回归覆盖文件指纹变化判：覆盖文件现行指纹与登记不同才触发，文本指针同步不触发。"""
    from 事件核公共 import file_fp_v1
    entries = []
    if isinstance(覆盖清单, dict):
        for k in ("覆盖文件", "files", "覆盖"):
            if isinstance(覆盖清单.get(k), list):
                entries = 覆盖清单[k]
                break
        else:
            if 覆盖清单 and all(isinstance(v, str) for v in 覆盖清单.values()):
                entries = [{"路径": k, "指纹": v} for k, v in 覆盖清单.items()]
    changed, same, missing = [], [], []
    for it in entries:
        if not isinstance(it, dict):
            continue
        rel = str(it.get("路径") or it.get("path") or "").strip()
        fp0 = str(it.get("指纹") or it.get("fp") or "").strip()
        if not rel:
            continue
        q = Path(rel)
        if not q.is_absolute():
            q = REPO / rel
        if not q.is_file():
            missing.append(rel)
            changed.append(rel)
            continue
        if file_fp_v1(q) != fp0:
            changed.append(rel)
        else:
            same.append(rel)
    return {"触发": bool(changed), "变化文件": changed, "未变文件数": len(same),
            "缺失文件": missing, "覆盖文件数": len(entries),
            "原因": "被回归覆盖文件指纹变化" if changed else "被回归覆盖文件指纹未变，文本指针同步不触发"}


def 全量回归(batch: str, rules: str, log_path: str = "", 覆盖清单: dict | None = None) -> dict:
    """执行全量回归并收项数、不通过明细与日志路径；兼顾 --json 与非 --json 调用。"""
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        code = _run_cases()
    finally:
        sys.stdout = old
    text = buf.getvalue()
    timing_lines, timing_info = 命令入口耗时()
    text = text + "\n".join(timing_lines) + "\n"
    outcomes = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("PASS"):
            outcomes.append((s[4:].strip().split()[0] if len(s) > 4 else s, True))
        elif s.startswith("FAIL"):
            outcomes.append((s[4:].strip().split()[0] if len(s) > 4 else s, False))
    if log_path:
        p = Path(log_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    res = summarize_outcomes(batch, rules, log_path, outcomes)
    res["命令入口耗时"] = timing_info
    if isinstance(覆盖清单, dict):
        from 事件核公共 import file_fp_v1
        entries = 覆盖清单.get("覆盖文件") or 覆盖清单.get("files") or []
        fps = {}
        for it in entries:
            if not isinstance(it, dict):
                continue
            rel = str(it.get("路径") or it.get("path") or "").strip()
            if not rel:
                continue
            q = Path(rel) if Path(rel).is_absolute() else REPO / rel
            fps[rel] = file_fp_v1(q) if q.is_file() else ""
        res["回归批次"] = batch
        res["覆盖文件指纹"] = fps
    if code != 0 and res["退出码"] == 0:
        res["退出码"] = code
    return res


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return _run_cases()
    if argv[0] == "层验证":
        return cmd_layer_verify(argv[1:])
    if argv[0] == "回归触发":
        ap2 = argparse.ArgumentParser(prog="00-回归测试.py 回归触发")
        ap2.add_argument("--覆盖清单", required=True)
        a2 = ap2.parse_args(argv[1:])
        try:
            cl = json.loads(Path(a2.覆盖清单).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"覆盖清单不可读：{exc}")
            return 2
        r2 = 回归触发判定(cl)
        print(json.dumps(r2, ensure_ascii=False))
        return 0 if r2["触发"] else 1
    if argv[0] != "全量回归":
        print("用法：00-回归测试.py [全量回归 --batch <批次号> --rules <清单> [--json] [--log <路径>] [--覆盖清单 <json>] | 层验证 --layer <层节点编号> --assembly <装配体目录> --out <回执路径> | 回归触发 --覆盖清单 <json>]")
        return 2
    ap = argparse.ArgumentParser(prog="00-回归测试.py 全量回归")
    ap.add_argument("--batch", default="")
    ap.add_argument("--rules", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--log", default="")
    ap.add_argument("--覆盖清单", default="")
    args = ap.parse_args(argv[1:])
    if not args.rules.strip():
        print("全量回归须 --rules 规则文件清单")
        return 2
    cov = None
    if args.覆盖清单:
        try:
            cov = json.loads(Path(args.覆盖清单).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"覆盖清单不可读：{exc}")
            return 2
    res = 全量回归(args.batch.strip() or "未命名", args.rules, args.log, cov)
    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(f"全量回归：通过 {res['通过项数']} 项，不通过 {res['不通过项数']} 项；日志 {res['回归日志路径']}")
    return int(res["退出码"])


def _批五预分派(argv):
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in sys.path:
        sys.path.insert(0, str(_p39))
    try:
        from 薄封装 import 入口预分派
        return 入口预分派("回归", argv)
    except Exception:
        return None


def _批五后登记(argv, rc):
    _p39 = Path(__file__).resolve().parents[1] / "GJ-39 统一命令入口程序"
    if str(_p39) not in sys.path:
        sys.path.insert(0, str(_p39))
    try:
        from 薄封装 import 后登记
        return 后登记("回归", argv, rc)
    except Exception:
        return rc


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    _pre = _批五预分派(_argv)
    if _pre is not None:
        sys.exit(_pre)
    _rc = main()
    sys.exit(_批五后登记(_argv, _rc))
# F5 注册第五问连续性组：2026-12-14 定稿
