#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 4.0 回归：三层颗粒度、47 步来源清单、六类步骤与旧批隔离。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/22-模型4.0回归/01-模型4.0回归.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
REPO = TOOL.parents[1]
PARSE13 = TOOL / "01-工作脚本" / "01-命令入口" / "01-清单接入.py"
GUIDE = REPO / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md"
SRC4 = TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单-模型4.0.json"
SRC3 = TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单-模型3.0.json"
SRC2 = TOOL / "04-步骤清单" / "00-通用清单.json"


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def case_source_list() -> tuple[bool, str]:
    if not SRC4.is_file():
        return False, "缺 01-来源清单-模型4.0.json"
    d = json.loads(SRC4.read_text(encoding="utf-8"))
    steps = d.get("steps") or []
    subs = [s for st in steps for s in (st.get("substeps") or [])]
    cps = [cp for st in steps for cp in (st.get("checkpoints") or [])]
    ok = (d.get("model_version") == "4.0" and d.get("count") == 7
          and len(steps) == 7 and len(subs) == 47 and len(cps) == 22)
    per = [len(st.get("substeps") or []) for st in steps]
    ok = ok and per == [9, 4, 5, 8, 8, 9, 4]
    return ok, f"mv={d.get('model_version')} steps={len(steps)} subs={len(subs)} cps={len(cps)} per={per}"


def case_parse_47() -> tuple[bool, str]:
    r = run([PARSE13, "解析", "--guide", GUIDE, "--profile", "doc-authoring"])
    out = r.stdout or ""
    ok = r.returncode == 0 and "步数 7" in out and "1A 题旨与框架" in out
    return ok, f"rc={r.returncode}"


def case_one_output_and_role() -> tuple[bool, str]:
    d = json.loads(SRC4.read_text(encoding="utf-8"))
    subs = [s for st in d.get("steps", []) for s in (st.get("substeps") or [])]
    bad = [s.get("id") for s in subs
           if not s.get("name") or not s.get("role") or not s.get("outputs")]
    return not bad, f"缺字段={bad[:5]}"


def case_six_step_types() -> tuple[bool, str]:
    text = GUIDE.read_text(encoding="utf-8")
    need = ("内容生成", "过程审查", "文档审查", "规则复核", "决策确认", "机械核对", "待读依据", "独立部分")
    miss = [x for x in need if x not in text]
    return not miss, f"缺={miss}"


def case_old_lists_kept() -> tuple[bool, str]:
    ok = True
    detail = []
    for p, want in ((SRC3, "3.0"), (SRC2, "2.0")):
        if not p.is_file():
            ok = False; detail.append(f"缺 {p.name}"); continue
        d = json.loads(p.read_text(encoding="utf-8"))
        detail.append(f"{p.name}:{d.get('model_version')}")
        if want == "3.0" and str(d.get("model_version") or "") not in ("3.0", "2.0"):
            ok = False
    return ok, "; ".join(detail)


def case_audit_admission() -> tuple[bool, str]:
    r1 = run([PARSE13, "审计"])
    ok1 = r1.returncode == 0 and "待办 0" in (r1.stdout or "")
    return ok1, f"审计 rc={r1.returncode}"


def main() -> int:
    cases = [
        ("1 来源清单 7 阶段 47 步 22 检查点", case_source_list),
        ("2 解析表C-1 产出 7 阶段", case_parse_47),
        ("3 47 步字段齐且各有角色与产出", case_one_output_and_role),
        ("4 六类步骤与独立部分定义在正本", case_six_step_types),
        ("5 旧 3.0 与 2.0 清单保留", case_old_lists_kept),
        ("6 清单审计零待办", case_audit_admission),
    ]
    bad = 0
    for name, fn in cases:
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, f"异常 {exc}"
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok:
            print("      " + str(detail)[:300])
            bad += 1
    print(f"合计 {len(cases)} 项，通过 {len(cases) - bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
