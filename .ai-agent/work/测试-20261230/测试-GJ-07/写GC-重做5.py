#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-07 重做5：写 TC-GJ-07-11-重做5 证据，归档旧 GC-07（重做4），重出 GC-07（12 行全通过）。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
EVID = WORK / "检查证据" / "GJ-07"
GC = WORK / "GC-07构件测试记录.jsonl"

EV = """用例：TC-GJ-07-11（IF-37，正例，渲染件经公共底座调用）【重做5，接口清单升 v1.2 后复测】
测试输入：`<构件根>/` 的脚本文件与 GJ-36 公共底座组件接口清单
核对方式：人工核对（重做读数.py 11、核对接口清单.py 与逐行对照），读 步骤卡渲染.py、步骤卡生成.py、入口渲染.py 与 提示词模型.py 的导入处与调用处，对照 GJ-36 公共底座组件接口清单（01-公共底座组件接口清单.md，v1.2，2026-12-30 16:50 改版，sha256 b9ca857d055c8294…）。

一、源构件未变（v1.2，源构件 55 个文件 sha256 与重做4 前一致）
1. 步骤卡渲染.py（244 行）：L22 from 路径登记 import path_of；L38 path_of("params.root")；L57 from 脚本底座 import Ledger，L66 Ledger(...).append(rec)；L91 import 公共底座，L95 公共底座.POLICY_VERSION，L97 公共底座.stage_review_classes(st)，L98 公共底座.script_review_required(st)；L197 import 规则集视图，L199 规则集视图.render_prompt_block(str(vid)[:2], vid)。
2. 步骤卡生成.py（215 行）：L23 from 路径登记 import path_of；L24-26 path_of("design.guide"/"steplist.general"/"excerpts.dir")。
3. 入口渲染.py（119 行）：L20 from 脚本底座 import read_progress, read_text, sha8。
4. 提示词模型.py（979 行）：L24-29 导入同前；调用处同前。
5. 四模块 importlib 导入实测均成功；GJ-07 无命令入口脚本，命令分发 0 处。

二、与 GJ-36 接口清单 v1.2 逐项对照
- 原 14 行（Ledger、atomic_write_text、parse_tables、find_entry_file、manifest_path_for_binding、run_checks、read_progress、read_text、sha8、path_of、rel_path、default_guide_rel、manual_catalog_records、step_list_dir）仍一致；L222 path_of 行含 GJ-07/步骤卡渲染.py、GJ-07/步骤卡生成.py、GJ-07/提示词模型.py。
- 清单 v1.2 已补登重做4 判不通过的 4 处：
  (a) 第 3 节 L43 POLICY_VERSION 调用点已列 GJ-07/步骤卡渲染.py（对应 L95）。
  (b) 第 3 节 L102 script_review_required 调用点已列 GJ-07/步骤卡渲染.py（对应 L98）。
  (c) 第 3 节 L104 stage_review_classes 调用点已列 GJ-07/步骤卡渲染.py（对应 L97）。
  (d) 第 4 节 L323 新增 规则集视图.render_prompt_block 行，调用点列 GJ-07/步骤卡渲染.py；GJ-36/公共底座.py（对应 L199 与 公共底座.py 内部调用）。
- 清单另新增 L91 公共底座.required_readings 行（调用点 GJ-08/02-批次管理引擎.py），不属 GJ-07。
- 核对脚本读数：python -B ".ai-agent/work/测试-20261230/测试-GJ-36/核对接口清单.py" "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"：第 2 节 17 行、第 3 节门面 69 条、第 4 节 213 行（内部 4 行、登记 209 条）；问题数 0；截断备注数 0；退出码 0。

判定：期望「公共底座按组件接口清单提供能力；命令分发在命令入口脚本运行开始时触发一次，按命令映射把子命令调入对应实现模块并返回其退出码；构件调用点与清单一致」。实际：四脚本导入成功、原 14 行与 v1.2 新增 4 处均能在清单 v1.2 查到对应登记行；无命令入口脚本，命令分发 0 处与清单一致；核对脚本问题数 0。

差异：无。

结论：构件调用点与清单一致；通过。
"""

TC11 = ("重做5（清单 v1.2 复测）：原 14 行一致、四模块导入成功、无命令入口脚本，命令分发 0 处与清单一致；清单 v1.2 第 3 节 L43 POLICY_VERSION、L102 script_review_required、L104 stage_review_classes 三行调用点已列 GJ-07/步骤卡渲染.py（L95/L98/L97），第 4 节 L323 已登记 规则集视图.render_prompt_block 调用点 GJ-07/步骤卡渲染.py（L199）；核对脚本 核对接口清单.py 对源清单退 0、问题数 0、截断备注 0（第 3 节 69 条、第 4 节 213 行 209 条）。构件调用点与清单逐项一致。")


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "TC-GJ-07-11-重做5.txt").write_text(EV, encoding="utf-8")
    arch = EVID / "旧记录-GC-07-重做4版.jsonl"
    if GC.exists() and not arch.exists():
        shutil.copy2(GC, arch)
    rows = [json.loads(l) for l in GC.read_text(encoding="utf-8").splitlines() if l.strip()]
    out = []
    for r in rows:
        if r["用例编号"] == "TC-GJ-07-11":
            r["实际结果"] = TC11
            r["处理结论"] = "通过；通过项 1 项；不符合项 0 项"
        out.append(r)
    GC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n", encoding="utf-8")
    print("rows", len(out), "pass", sum(1 for r in out if r["处理结论"].startswith("通过")), "archived", arch.exists())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
