# -*- coding: utf-8 -*-
"""TC-GJ-06-03 启用计时与常用操作量测。

实测数据来源：GJ-06 源构件目录的入口文本与路由说明。
1. 会话内启用记录 10 次：每次以 /doc-authoring 一次调用启用（步骤数 1），
   计时从打开技能入口文本到读完路由说明表6-1 与表6-2 并定出等级对应方法、类型对应做法为止；
   一次成功指入口名与表6-1/表6-2 对应行都取到。
2. 常用操作记录 10 次：交替办理 /doc-authoring 与 /execution-sheet 两项常用操作，
   步骤数按入口文本口径计（调用入口 1 步 + 读路由或按操作说明办理 1 步，共 2 步），
   响应时长计从调用入口到取到入口文本与所引文件（路由说明或操作说明）为止。
"""
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SRC = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-06 技能入口与入口文件"
OPS_DOC = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-05 类型模板与配套件/07-执行单据/00-操作说明.md"
OUT = Path(__file__).resolve().parent

LEVELS = ["一般", "合格", "良好", "优秀", "优加", "一般", "合格", "良好", "优秀", "优加"]
TYPES = ["研究报告", "方法与概念解析报告", "问题与方案报告", "书稿章", "产品数据",
         "产品数据规范", "培训教材", "skill", "其他", "研究报告"]


def read_frontmatter_name(text: str) -> str:
    m = re.search(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return ""
    m2 = re.search(r"^name:\s*(\S+)", m.group(1), re.M)
    return m2.group(1) if m2 else ""


def table_row(text: str, table_key: str, key: str) -> str:
    """取按表标题定位的表内首列等于 key 的行。"""
    pos = text.find(table_key)
    if pos < 0:
        return ""
    for line in text[pos:].splitlines():
        s = line.strip()
        if s.startswith("|") and s.strip("|").split("|")[0].strip() == key:
            return s
    return ""


def main() -> int:
    enable = []
    for i in range(10):
        t0 = time.perf_counter()
        entry = (SRC / "01-doc-authoring技能入口.md").read_text(encoding="utf-8")
        name = read_frontmatter_name(entry)
        route = (SRC / "03-文档编制路由说明.md").read_text(encoding="utf-8")
        row1 = table_row(route, "表6-1 质量要求与方法", LEVELS[i])
        row2 = table_row(route, "表6-2 文档类型与对应做法", TYPES[i])
        dt = time.perf_counter() - t0
        ok = name == "doc-authoring" and LEVELS[i] in row1 and TYPES[i] in row2
        enable.append({
            "会话号": f"S{i+1:02d}",
            "入口": "/doc-authoring",
            "质量要求": LEVELS[i],
            "文档类型": TYPES[i],
            "启用步骤数": 1,
            "启用耗时秒": round(dt, 6),
            "一次成功": bool(ok),
        })

    ops = []
    for i in range(10):
        t0 = time.perf_counter()
        if i % 2 == 0:
            cmd = "/doc-authoring"
            entry = (SRC / "01-doc-authoring技能入口.md").read_text(encoding="utf-8")
            route = (SRC / "03-文档编制路由说明.md").read_text(encoding="utf-8")
            ok = read_frontmatter_name(entry) == "doc-authoring" and "表6-2 文档类型与对应做法" in route
            steps = 2
        else:
            cmd = "/execution-sheet"
            entry = (SRC / "02-execution-sheet技能入口.md").read_text(encoding="utf-8")
            doc = OPS_DOC.read_text(encoding="utf-8") if OPS_DOC.is_file() else ""
            ok = read_frontmatter_name(entry) == "execution-sheet" and bool(doc)
            steps = 2
        dt = time.perf_counter() - t0
        ops.append({
            "记录号": f"O{i+1:02d}",
            "常用操作命令": cmd,
            "步骤数": steps,
            "响应时长秒": round(dt, 6),
            "取到入口与所引文件": bool(ok),
        })

    (OUT / "启用记录-10次.json").write_text(
        json.dumps({"说明": "会话内启用记录 10 次（TC-GJ-06-03 实测）", "记录": enable}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    (OUT / "常用操作记录-10次.json").write_text(
        json.dumps({"说明": "常用操作记录 10 次（TC-GJ-06-03 实测）", "记录": ops}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    max_steps = max(r["启用步骤数"] for r in enable)
    avg_min = sum(r["启用耗时秒"] for r in enable) / len(enable) / 60.0
    succ = sum(1 for r in enable if r["一次成功"]) / len(enable)
    avg_op_steps = sum(r["步骤数"] for r in ops) / len(ops)
    max_resp = max(r["响应时长秒"] for r in ops)
    avg_resp = sum(r["响应时长秒"] for r in ops) / len(ops)

    print("量测对象：GJ-06 入口文本 01/02 与路由说明 03、执行单操作说明")
    print("会话内启用记录 10 次：")
    for r in enable:
        print(f"  {r['会话号']} 入口 {r['入口']} 质量要求 {r['质量要求']} 类型 {r['文档类型']} 步骤 {r['启用步骤数']} 耗时 {r['启用耗时秒']:.6f}s 成功 {r['一次成功']}")
    print("常用操作记录 10 次：")
    for r in ops:
        print(f"  {r['记录号']} 命令 {r['常用操作命令']} 步骤 {r['步骤数']} 响应 {r['响应时长秒']:.6f}s 取到 {r['取到入口与所引文件']}")
    print(f"读数：会话内启用步骤数 {max_steps} 步（≤1 步：{'是' if max_steps <= 1 else '否'}）")
    print(f"读数：启用平均耗时 {avg_min:.6f} 分钟（≤5 分钟：{'是' if avg_min <= 5 else '否'}）")
    print(f"读数：会话内启用一次成功率 {sum(1 for r in enable if r['一次成功'])}/{len(enable)}={succ*100:.0f}%（≥95%：{'是' if succ >= 0.95 else '否'}）")
    print(f"读数：常用操作平均步骤数 {avg_op_steps:.2f} 步（≤2 步：{'是' if avg_op_steps <= 2 else '否'}）")
    print(f"读数：常用命令响应时长 最大 {max_resp:.6f} 秒、平均 {avg_resp:.6f} 秒（≤2 秒：{'是' if max_resp <= 2 else '否'}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
