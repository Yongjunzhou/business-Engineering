#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-36 公共底座程序测试夹具重备（2026-12-30 重做）。

在 测试-GJ-36/样例-重做/ 下生成：
- 接口清单改动样例/：清单改 1 处调用点、删 1 项接口
- 替换副本/：GJ-36 副本删 公共底座.uses_quality_policy 一项接口，旁配 GJ-04 路径登记表
- 替换桩/：GJ-36 副本把 公共底座.uses_quality_policy 注入替换桩（恒返回 False）
不改任何源构件文件；脚本只读源目录、只写 样例-重做/。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SRC_BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
G36 = SRC_BASE / "GJ-36 公共底座程序"
G04 = SRC_BASE / "GJ-04 判据参数与登记表"
OUT = HERE / "样例-重做"

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cut_function(text: str, name: str) -> str:
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith(f"def {name}("):
            start = i
            break
    if start is None:
        raise SystemExit(f"找不到 def {name}")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        ln = lines[j]
        if ln and not ln[0].isspace() and (ln.startswith("def ") or ln.startswith("class ")
                                          or ln.startswith("@")):
            end = j
            break
    return "".join(lines[:start] + lines[end:])


def replace_function(text: str, name: str, body: str) -> str:
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith(f"def {name}("):
            start = i
            break
    if start is None:
        raise SystemExit(f"找不到 def {name}")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        ln = lines[j]
        if ln and not ln[0].isspace():
            end = j
            break
    return "".join(lines[:start] + [body + "\n\n\n"] + lines[end:])


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    manifest = {"生成时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "夹具": {}}

    d = OUT / "接口清单改动样例"
    d.mkdir()
    raw = (G36 / "01-公共底座组件接口清单.md").read_text(encoding="utf-8")
    lines = raw.splitlines(keepends=True)
    hit = [i for i, ln in enumerate(lines) if ln.startswith("| `find_entry_file(")]
    if len(hit) != 1:
        raise SystemExit("find_entry_file 行定位失败")
    row = lines[hit[0]]
    if row.count("GJ-07/提示词模型.py") != 1:
        raise SystemExit("find_entry_file 行 GJ-07/提示词模型.py 出现次数非 1")
    changed = row.replace("GJ-07/提示词模型.py", "GJ-07/旧调用点.py")
    with (d / "01-公共底座组件接口清单-改动调用点.md").open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(lines[:hit[0]] + [changed] + lines[hit[0] + 1:]))
    hit2 = [i for i, ln in enumerate(lines) if ln.startswith("| `step_list_dir(")]
    if len(hit2) != 1:
        raise SystemExit("step_list_dir 行定位失败")
    with (d / "01-公共底座组件接口清单-删接口.md").open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(lines[:hit2[0]] + lines[hit2[0] + 1:]))
    (d / "改动说明.txt").write_text(
        "01-公共底座组件接口清单-改动调用点.md：把 find_entry_file 行调用点 GJ-07/提示词模型.py 改为 GJ-07/旧调用点.py（1 处）。\n"
        "01-公共底座组件接口清单-删接口.md：删去 step_list_dir 整行（1 项接口）。\n"
        "其余行与源清单 01-公共底座组件接口清单.md 现行版逐字相同（仅上述 1 处）。\n",
        encoding="utf-8")
    manifest["夹具"]["接口清单改动样例"] = {
        "source": str((G36 / "01-公共底座组件接口清单.md").relative_to(ROOT)),
        "source_sha256": sha256(G36 / "01-公共底座组件接口清单.md"),
        "改动调用点": {"line": hit[0] + 1, "from": "GJ-07/提示词模型.py", "to": "GJ-07/旧调用点.py"},
        "删接口": {"line": hit2[0] + 1, "row": lines[hit2[0]].strip()[:120]},
    }

    for name in ("替换副本", "替换桩"):
        tgt = OUT / name
        tgt.mkdir()
        shutil.copytree(G36, tgt / G36.name, ignore=IGNORE)
        shutil.copytree(G04, tgt / G04.name, ignore=IGNORE)
        p = tgt / G36.name / "公共底座.py"
        text = p.read_text(encoding="utf-8")
        if name == "替换副本":
            new = cut_function(text, "uses_quality_policy")
        else:
            new = replace_function(text, "uses_quality_policy",
                                   "def uses_quality_policy(state):\n    return False")
        with p.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(new)
        manifest["夹具"][name] = {
            "path": str(tgt.relative_to(HERE)),
            "公共底座.py_sha256": sha256(p),
            "源公共底座.py_sha256": sha256(G36 / "公共底座.py"),
        }

    (HERE / "夹具清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
