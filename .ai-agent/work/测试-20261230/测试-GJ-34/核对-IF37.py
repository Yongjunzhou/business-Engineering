#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 IF-37 核对 GJ-34 对 GJ-36 公共底座的调用点与组件接口清单是否一致。

用法：python 核对-IF37.py [接口清单.md 路径]
默认核对源构件旁 GJ-36 公共底座程序的 01-公共底座组件接口清单.md 正本。
退出码：0 一致；1 有缺项或不一致。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SRC = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-34 回归与试跑测试程序"
DEFAULT = (REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" /
           "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md")

# GJ-34 实际调用点：接口名 → (调用点文件, 所属模块)
EXPECT = {
    "ensure_utf8": ("GJ-34/00-夹具生成.py", "脚本底座.py"),
    "process_doc_path": ("GJ-34/00-夹具生成.py", "脚本底座.py"),
    "sha8": ("GJ-34/00-夹具生成.py", "脚本底座.py"),
    "path_of": ("GJ-34/00-回归测试.py", "路径登记.py"),
    "rel_path": ("GJ-34/00-回归测试.py", "路径登记.py"),
}


def actual_usage() -> dict[str, set[str]]:
    """从 GJ-34 源程序读实际调用：返回 接口名 → 实际调用文件集合。"""
    usage: dict[str, set[str]] = {}
    fix = (SRC / "00-夹具生成.py").read_text(encoding="utf-8")
    m = re.search(r"from 脚本底座 import ([^\n#]+)", fix)
    if m:
        for name in [x.strip() for x in m.group(1).split(",")]:
            usage.setdefault(name, set()).add("GJ-34/00-夹具生成.py")
    reg = (SRC / "00-回归测试.py").read_text(encoding="utf-8")
    for name in ("path_of", "rel_path", "tool_rel"):
        if re.search(rf"\b{name}\(", reg):
            usage.setdefault(name, set()).add("GJ-34/00-回归测试.py")
    return usage


def parse_rows(text: str) -> dict[str, tuple[int, list[str]]]:
    rows = {}
    for i, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if not s.startswith("| `"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        m = re.match(r"`([A-Za-z_][A-Za-z0-9_]*)", cells[0])
        if not m:
            continue
        name = m.group(1)
        if len(cells) >= 6:
            rows[name] = (i, cells)
    return rows


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print("核对对象：", path)
    if not path.is_file():
        print("清单不在：", path)
        return 1
    text = path.read_text(encoding="utf-8")
    rows = parse_rows(text)
    usage = actual_usage()
    print("GJ-34 实际调用：")
    for name in sorted(usage):
        print(f"  {name}: {sorted(usage[name])}")
    problems = []
    notes = []
    for name, (call_point, module) in EXPECT.items():
        if name not in rows:
            if name in usage:
                problems.append(f"缺项：接口 {name} 未在接口清单登记（GJ-34 实际调用点 {call_point}）")
            continue
        line_no, cells = rows[name]
        if len(cells) < 6 or any(not c for c in cells[:6]):
            problems.append(f"缺项：接口 {name} 第 {line_no} 行七项登记有空格")
            continue
        name_input, mod, out, fail, callers, ver = cells[:6]
        if mod.strip("` ") != module:
            problems.append(f"不一致：接口 {name} 所属模块写 {mod}，应为 {module}")
        if "按 IF-37" not in fail:
            problems.append(f"不一致：接口 {name} 失败处置未按 IF-37 写")
        if ver != "v1.0":
            problems.append(f"不一致：接口 {name} 版本写 {ver}")
        if call_point not in callers:
            if name in ("path_of", "rel_path") and "等" in callers:
                notes.append(f"备注：接口 {name} 第 {line_no} 行调用点列以「等」收尾，未点名 {call_point}（实码有调用）")
            else:
                problems.append(f"不一致：接口 {name} 调用点列未含 {call_point}")
        # 反向核：该行写到的每个 GJ-34 调用点须真调用此接口
        for tok in re.findall(r"GJ-34/[^；|\s]+\.py", callers):
            tok = tok.strip()
            if tok not in usage.get(name, set()):
                problems.append(f"不一致：接口 {name} 调用点列写 {tok}，但该文件未调用 {name}")
        print(f"  {name}: 第 {line_no} 行 模块={mod} 版本={ver} 调用点含 {call_point}={call_point in callers}")
    for n in notes:
        print(n)
    for p in problems:
        print("不通过：" + p)
    if problems:
        print(f"核对结论：不一致 {len(problems)} 项；按未通过处理，停在当前步骤，由工具维护者修复后重试")
        return 1
    print(f"核对结论：一致；缺项 0 项；备注 {len(notes)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
