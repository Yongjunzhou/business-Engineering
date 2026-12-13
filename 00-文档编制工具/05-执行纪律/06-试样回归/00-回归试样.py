#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行纪律回归：正样必过，负样必拦。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/00-回归试样.py

退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parent


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable] + args,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
    )


def check_item_sheet() -> bool:
    d = BASE / "01-条目抽检"
    tmp = Path(tempfile.mkdtemp(prefix="item-"))
    shutil.copy2(d / "01-样例文档.md", tmp / "01-样例文档.md")
    out = tmp / "02-抽检名单.md"
    r = run([str(TOOL / "01-工作脚本" / "03-逐步执行" / "09-抽检抽取.py"), "条目",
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
    d = BASE / "04-覆盖核对"
    tool = str(TOOL / "01-工作脚本" / "03-逐步执行" / "16-覆盖核对.py")
    pos = run([tool, "逐段", "--expect", "2", "--table", str(d / "02-逐段齐全.md")])
    neg = run([tool, "判留", "--scan", str(d / "04-扫描-三处.out"),
               "--table", str(d / "01-判留齐全.md")])
    num_pos = run([tool, "数字名", "--expect", "2", "--table", str(d / "03-数字名-齐.md")])
    num_neg = run([tool, "数字名", "--expect", "3", "--table", str(d / "03-数字名-齐.md")])
    return (pos.returncode == 0 and neg.returncode == 1
            and num_pos.returncode == 0 and num_neg.returncode == 1)


def check_subagent() -> bool:
    r = run([str(BASE / "05-子代理闸" / "01-子代理回归.py")])
    return r.returncode == 0


def check_gates() -> bool:
    r = run([str(BASE / "06-门禁回归" / "01-门禁回归.py")])
    return r.returncode == 0


def check_multisession() -> bool:
    r = run([str(BASE / "07-多会话组" / "01-多会话回归.py")])
    return r.returncode == 0


def check_rule_model() -> bool:
    r = run([str(BASE / "08-规则模型" / "00-规则回归.py")])
    return r.returncode == 0


def check_trace() -> bool:
    r = run([str(BASE / "09-追溯" / "00-追溯回归.py")])
    return r.returncode == 0


def check_anchor_freeze() -> bool:
    r = run([str(BASE / "10-锚冻结" / "00-锚冻结回归.py")])
    return r.returncode == 0


def check_process() -> bool:
    r = run([str(BASE / "11-过程件" / "00-过程件回归.py")])
    return r.returncode == 0


def check_gate_hardening() -> bool:
    """新增闸门的负样：未标判断类别、底本无状态来源、临时目录不入发现。"""
    import importlib.util
    tmp = Path(tempfile.mkdtemp(prefix="gate-"))
    step57 = tmp / "1.1"
    step57.mkdir()
    (step57 / "产出.md").write_text(
        "| 项目 | 判断理由 |\n|---|---|\n"
        "| A | 甲 |\n| B | 乙 |\n| C | 丙 |\n| D | 丁 |\n| E | 戊 |\n",
        encoding="utf-8")
    r57 = run([str(TOOL / "01-工作脚本" / "03-逐步执行" / "57-判断分类核对.py"),
               "步", "--task-root", str(tmp), "--step-dir", str(step57)])
    step33 = tmp / "2.3"
    step33.mkdir()
    (step33 / "D-1-1-2.3.md").write_text(
        "| 材料名称 | 路径 | 判定档次 | 判定理由 | 状态来源 |\n"
        "|---|---|---|---|---|\n"
        "| A | 00-文档编制工具/README.md | 底本 | 正本 |  |\n",
        encoding="utf-8")
    r33 = run([str(TOOL / "01-工作脚本" / "03-逐步执行" / "33-承重件核对.py"),
               "--task-root", str(tmp), "--step-dir", str(step33)])
    (tmp / "临时" / "9.9").mkdir(parents=True)
    (tmp / "临时" / "9.9" / "D-1-1-9.9.md").write_text("# x\n", encoding="utf-8")
    (tmp / "9.9").mkdir()
    (tmp / "9.9" / "D-1-1-9.9.md").write_text("# x\n", encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "wc", TOOL / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    steps = [p.name for p in m.discover(tmp, {"steps": {"discover": "D-1-1-*.md"}})]
    return (r57.returncode == 1 and r33.returncode == 1
            and "临时" not in steps and "9.9" in steps)


def main() -> int:
    cases = [
        ("模板核对 正样", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "03-模板核对.py"),
                          str(BASE / "03-模板核对" / "01-正样文件"),
                          "--only", "D-3-1-1,D-3-1-2", "--allow-missing"], 0),
        ("模板核对 负样", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "03-模板核对.py"),
                          str(BASE / "03-模板核对" / "02-负样文件"),
                          "--only", "D-3-1-2", "--allow-missing"], 1),
        ("审查回执 正样", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "01-正样文件"),
                          "--task-root", str(BASE / "02-审查回执" / "01-正样文件")], 0),
        ("审查回执 负样", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "02-负样文件"),
                          "--task-root", str(BASE / "02-审查回执" / "02-负样文件")], 1),
        ("审查回执 拆分负样", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "03-拆分负样"),
                          "--task-root", str(BASE / "02-审查回执" / "03-拆分负样")], 1),
        ("审查回执 无拆分单", [str(TOOL / "01-工作脚本" / "03-逐步执行" / "04-回执核对.py"),
                          str(BASE / "02-审查回执" / "04-无拆分单"),
                          "--task-root", str(BASE / "02-审查回执" / "04-无拆分单"),
                          "--require-split"], 1),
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
        bad += 1
    print("")
    total = len(cases) + 10
    print(f"合计：{total} 项，符合 {total - bad}，不符合 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
