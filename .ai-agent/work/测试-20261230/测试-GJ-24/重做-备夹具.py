#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-24 重做夹具准备：在 <作业根>/样例-重做/ 下重备 61 第 2 章所列夹具。

夹具根：.ai-agent/work/测试-20261230/测试-GJ-24/样例-重做/
- 手册-绑定齐.md：50-书稿手册概要设计 正本副本，binding_id 置 01-新类型
- 手册-缺绑定号.md：同上副本，绑定身份表 binding_id 留空
- 手册-无绑定章.md：正本删去「## 类型绑定」整节（第 11 至 108 行）
- 类型概要设计-样例.md：50-书稿手册概要设计 正本逐字节副本，可作 --binding-source
- binding/01-新类型.json、坏-指纹不符.json、坏-缺字段.json、坏-非JSON.json
- 人工核对用样例：路由登记表、接入记录、公共过程改动记录、交付记录、低合格率记录、
  记录缺失记录、异常用例运行记录
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OLD = HERE / "样例"
OUT = HERE / "样例-重做"
SRC_MANUAL = ROOT / "00-文档编制工具" / "04-概要设计" / "50-书稿手册概要设计.md"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "binding").mkdir(parents=True, exist_ok=True)

    src = SRC_MANUAL.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    old_row = "| binding_id | `50-书稿手册` |"
    assert src.count(old_row) == 1, "binding_id 行出现次数不为 1"
    old_tail = "绑定身份 `binding_id` 为 `50-书稿手册` 且与文件名一致"
    assert src.count(old_tail) == 1, "验收行 binding_id 文字出现次数不为 1"

    bind_ok = src.replace(old_row, "| binding_id | `01-新类型` |").replace(
        old_tail, "绑定身份 `binding_id` 为 `01-新类型` 且与文件名一致")
    write(OUT / "手册-绑定齐.md", bind_ok)

    bind_missing = bind_ok.replace("| binding_id | `01-新类型` |", "| binding_id |  |")
    write(OUT / "手册-缺绑定号.md", bind_missing)

    # 无绑定章：删去「## 类型绑定」节（第 11 行起至第 108 行，即下一节 ## 三 之前）
    start = next(i for i, l in enumerate(lines, 1) if l.startswith("## 类型绑定"))
    end = next(i for i, l in enumerate(lines, 1) if i > start and l.startswith("## 三 "))
    no_sec = "".join(lines[:start - 1] + lines[end - 1:])
    write(OUT / "手册-无绑定章.md", no_sec)

    # 类型概要设计样例：正本逐字节副本
    shutil.copyfile(SRC_MANUAL, OUT / "类型概要设计-样例.md")

    # binding/ 四份：合规、指纹不符、缺顶层字段、非 JSON（沿用已验内容）
    for name in ("01-新类型.json", "坏-指纹不符.json", "坏-缺字段.json", "坏-非JSON.json"):
        shutil.copyfile(OLD / "binding" / name, OUT / "binding" / name)

    # 人工核对用样例
    route_rows = []
    for i, (no, nm) in enumerate((("17", "样例类型甲"), ("18", "样例类型乙"), ("19", "样例类型丙")), 1):
        route_rows.append(
            f"| {no} | {nm} | `GJ-02/{no}-样例规定.md` | `GJ-05/05-类型模板/{no}-样例模板.md` | "
            f"`GJ-02/{no}-样例规定.md` §2 | 工具维护者 |")
    route = ("# 路由登记表（样例，3 个新类型）\n\n"
             "| 类型编号 | 类型名称 | 规定路径 | 模板路径 | 判据路径 | 责任人 |\n"
             "|---|---|---|---|---|---|\n" + "\n".join(route_rows) + "\n")
    write(OUT / "路由登记表-3类型.md", route)

    acc_rows = ["| 17 | 通过 | 通过 | 通过 | 通过 | 是 | 2 |",
                "| 18 | 通过 | 通过 | 通过 | 通过 | 是 | 3 |",
                "| 19 | 通过 | 通过 | 通过 | 通过 | 是 | 4 |"]
    acc = ("# 类型接入记录（样例，3 个新类型）\n\n"
           "| 类型编号 | 步骤1 路由登记 | 步骤2 类型绑定 | 步骤3 试编核对 | 绑定校验 | 配套件齐全 | 接入周期工作日 |\n"
           "|---|---|---|---|---|---|---|\n" + "\n".join(acc_rows) + "\n")
    write(OUT / "接入记录-3类型.md", acc)

    write(OUT / "公共过程改动记录.md",
          "# 公共过程改动记录（样例）\n\n"
          "3 个新类型接入前后公共过程文件清单差异 0 行；通用过程改动处数 0 处。\n")

    steps = ("步骤 路由登记", "步骤 类型绑定", "步骤 试编核对")
    rows = []
    for i in range(1, 21):
        rows.append(f"| {i:02d} | {steps[(i - 1) % 3]} | 是 | 0 |")
    rec20 = ("# 逐步骤交付记录 20 条（样例）\n\n"
             "| 序号 | 步骤 | 一次通过 | 重做次数 |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
    write(OUT / "交付记录-20条.md", rec20)

    rows = []
    for i in range(1, 21):
        ok = "是" if i <= 18 else "否（重做后通过）"
        redo = 0 if i <= 18 else 1
        rows.append(f"| {i:02d} | 类型绑定 | {ok} | {redo} |")
    low = ("# 某步骤交付记录 20 条（样例，18 次一次通过）\n\n"
           "| 序号 | 步骤 | 一次通过 | 重做次数 |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
    write(OUT / "低合格率交付记录-20条.md", low)

    rows = [f"| {i:02d} | 试编核对 | 是 | 0 |" for i in range(1, 18)]
    miss = ("# 某步骤交付记录（样例，应 20 条实有 17 条，缺 3 条）\n\n"
            "| 序号 | 步骤 | 一次通过 | 重做次数 |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
    write(OUT / "记录缺失-某步骤17条.md", miss)

    cats = ("缺参数", "坏 JSON", "指纹不符", "缺顶层字段", "必读条目失锚")
    rows = []
    n = 0
    for idx, cat in enumerate(cats, 1):
        for k in range(1, 5):
            n += 1
            rows.append(f"| {n:02d} | {cat} | 第 {k} 次 | 是 | 12 | 是 | 否 |")
    exc = ("# 异常用例 20 次运行记录（样例，五类各 4 次）\n\n"
           "| 序号 | 异常类别 | 次数 | 被拦截 | 处置响应秒 | 记录完整 | 默认放行 |\n"
           "|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    write(OUT / "异常用例-20次记录.md", exc)

    print("夹具根：", OUT)
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(OUT).as_posix():40s} {p.stat().st_size:7d}  sha8 {sha256(p)[:8]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
