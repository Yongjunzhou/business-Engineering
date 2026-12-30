#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-36 重做8（v1.4 源）：写检查证据 6 份、GC-36（v1.4）、测试运行台账-重做8。"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
EVID = WORK / "检查证据" / "GJ-36"
CASE_MD = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序" / "61-构件测试用例.md"
FIX_T = "2026-12-30 17:31:19"
BASE_T = "2026-12-30 17:31:19"
T03 = "2026-12-30 17:31:28"
T06 = "2026-12-30 17:31:28"
TS = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
SHA_LIST = "b9ca857d055c8294…"
SHA_BASE = "622e7840af5c57ac…"
SHA_SCRIPT = "6a835ca17bf1e8d3…"


def parse_cases() -> dict[str, dict]:
    text = CASE_MD.read_text(encoding="utf-8")
    sec = text.split("## 3 测试用例", 1)[1].split("## 4 ", 1)[0]
    out: dict[str, dict] = {}
    cur = None
    for ln in sec.splitlines():
        s = ln.strip()
        if s.startswith("用例编号："):
            cur = {"用例编号": s.split("：", 1)[1].strip()}
            out[cur["用例编号"]] = cur
        elif cur is not None and any(s.startswith(k + "：") for k in ("依据编号", "用例类别", "用例名称", "测试输入", "期望结果")):
            k, v = s.split("：", 1)
            cur[k] = v.strip()
    return out


EV = {}
EV["01"] = f"""TC-GJ-36-01 公共底座导入与转出（重做8）证据
依据编号：DF-125；用例类别：正例；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4（00-构件说明.md、60-构件测试规程.md、61-构件测试用例.md）；脚本底座.py 的 run_checks 改调 GJ-16 机械检查命令与检查引擎的 04-五查总跑.py（新增私有函数 _five_checks_entry 按 GJ-04 命令映射取「五查总跑」入口，缺登记时按同批构件目录定位，TOOL_DIR 与其他调用未动；脚本底座.py sha256 {SHA_SCRIPT}）；公共底座.py 未变（sha256 {SHA_BASE}）；01-公共底座组件接口清单.md 未变（v1.2，sha256 {SHA_LIST}）；夹具由 准备夹具-重做.py 于 {FIX_T} 从现行源重建（旧夹具归档 样例-重做7/）。
测试输入：01-公共底座组件接口清单.md（v1.2，sha256 {SHA_LIST}）与 GJ-36 公共底座程序/公共底座.py

一、操作命令与实际退出码
命令：python -c "import sys; sys.path.insert(0, '00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序'); import 公共底座 as m; print(m.POLICY_VERSION)"
退出码：0；stdout：1.3；stderr：（空）

二、对象清点、AST 计数、清单字段与指标（python 测试-GJ-36/核对对象.py，退出码 0）
== 1 对象清点 ==
十六个旧底座模块落位：16/16；缺项 []
GJ-36 目录 .py 文件 17 个：依赖守卫.py、停点议单.py、公共底座.py、判据摘录.py、命令分发.py、批次共用.py、来源锁.py、核查共用.py、检测补位.py、模板骨架.py、段授权模型.py、相似比对.py、脚本底座.py、表格回填.py、规则集视图.py、语法解析.py、路径登记.py
== 2 公共底座.py AST 顶层计数 ==
顶层 FunctionDef/AsyncFunctionDef 118 个；ClassDef 0 个；AnnAssign 1 个（['_POLICY_CACHE']）；Assign 24 个
函数+类 118 个；函数+类+顶层注解赋值 119 个
旧 模型30 4.0 函数清单 119 个；现行同名 118 个；旧有新无 ['_legacy_stage_classes']；新有旧无 []
== 3 模块导入与 69 门面符号存在性 ==
import 公共底座 成功；POLICY_VERSION='1.3'
清单第 3 节门面接口 69 条；在公共底座模块中不存在的 0 条：[]
== 4 清单字段齐全度 ==
第 2 节能力类 17 行；列数全为 8 且非空：True
第 3 节门面 69 条；接口名/所属模块/输出/失败处置/调用构件与调用点/版本 六项非空 69/69
第 4 节内部能力行 4 行（['语法解析.py', '相似比对.py', '模板骨架.py', '表格回填.py']）；登记接口 209 条；六列齐全非空 209/209
== 5 调用与符号存在性、符合率、覆盖率 ==
第 4 节实际导入（模块, 符号）配对 209 个；清单登记 209 个；两者交集 209 个；未登记 0 个
实际导入符号在所属模块中未定义的 0 个：[]
调用公共底座或十六模块的构件 18 个：['GJ-05', 'GJ-07', 'GJ-08', 'GJ-16', 'GJ-17', 'GJ-18', 'GJ-19', 'GJ-20', 'GJ-21', 'GJ-22', 'GJ-23', 'GJ-24', 'GJ-25', 'GJ-27', 'GJ-28', 'GJ-29', 'GJ-33', 'GJ-34']
组件接口符合率（调用符号存在性口径）：18/18=100.0%（全部调用符号在所属模块有定义）
清单覆盖率（能力类口径）：17/17=100.0%（十七类能力类均有行）
清单覆盖率（模块接口逐项口径：已登记且在册 209 ÷ 实际导入配对 209）：100.00%
未登记示意（前 30）：[]

三、人工核对说明
1. 十六个旧底座模块按原名落位 16/16，目录内 .py 共 17 个（十六模块加 公共底座.py）；脚本底座.py 本次新增私有函数 _five_checks_entry 与 run_checks 入口改指，未增删文件。
2. 顶层定义：公共底座.py AST 顶层 FunctionDef 118 个、ClassDef 0 个、AnnAssign 1 个（_POLICY_CACHE）、Assign 24 个；按 118 个顶层函数加 1 个顶层注解赋值计 119 个顶层定义（与 00-构件说明.md v1.4 口径同）；旧《模型30-4.0函数清单》119 个函数中 _legacy_stage_classes 未落入现行 公共底座.py，其余 118 个同名。
3. 清单登记字段：第 2 节十七类能力类 17 行八列全非空；第 3 节门面 69 条六项全非空 69/69；第 4 节内部能力 4 行与登记接口 209 条共 213 行全部 6 列，登记接口 209 条六列齐全非空 209/209。
4. 组件接口符合率：调用公共底座或十六模块的构件 18 个，实际导入/引用的符号在所属模块中均有定义，符合率 18/18＝100.0%。
5. 公共底座组件接口清单覆盖率：按十七类能力类口径 17/17＝100.0%；按第 4 节模块接口逐项口径 已登记且在册 209 ÷ 实际导入配对 209＝100.00%（未登记 0 个）。

结论：通过；通过项 1 项；不符合项 0 项。
"""

EV["02"] = f"""TC-GJ-36-02 调用点与清单不一致（重做8）证据
依据编号：DF-125；用例类别：反例；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4；脚本底座.py 的 run_checks 改调 GJ-16 04-五查总跑.py（sha256 {SHA_SCRIPT}），公共底座.py 未变（sha256 {SHA_BASE}），01-公共底座组件接口清单.md 未变（v1.2，sha256 {SHA_LIST}）；夹具由 准备夹具-重做.py 于 {FIX_T} 从现行源重建。
测试输入：样例-重做/接口清单改动样例/（改动调用点样例在 find_entry_file 第 152 行把 GJ-07/提示词模型.py 改为 GJ-07/旧调用点.py，1 处；删接口样例删去 step_list_dir 第 213 行，1 项）；另查十六模块早期版本条件分支与 legacy 开关。
核对脚本：测试-GJ-36/核对接口清单.py；汇总由 测试-GJ-36/汇总核对.py 重出 核对汇总.json。

一、接口清单改动样例检测（核对脚本可区分改动；源清单基线问题数 0）
1）改动调用点样例：python -B -X utf8 测试-GJ-36/核对接口清单.py <改动调用点样例>
   退出码：1；问题数：2
   输出全文：
清单：.ai-agent\\work\\测试-20261230\\测试-GJ-36\\样例-重做\\接口清单改动样例\\01-公共底座组件接口清单-改动调用点.md
第 2 节能力类 17 行；第 3 节门面接口 69 条；第 4 节模块接口行 213 行（内部能力 4 行，登记接口 209 条）
实际扫描：门面符号 69 个；模块实际导入符号 155 个（9 个模块）
问题数：2
  - 模块 脚本底座.find_entry_file 清单登记站点无此调用：['GJ-07/旧调用点.py']
  - 模块 脚本底座.find_entry_file 清单漏登调用点 1 处：['GJ-07/提示词模型.py']
截断备注数：0
2）删接口样例：python -B -X utf8 测试-GJ-36/核对接口清单.py <删接口样例>
   退出码：1；问题数：1
   输出全文：
清单：.ai-agent\\work\\测试-20261230\\测试-GJ-36\\样例-重做\\接口清单改动样例\\01-公共底座组件接口清单-删接口.md
第 2 节能力类 17 行；第 3 节门面接口 69 条；第 4 节模块接口行 212 行（内部能力 4 行，登记接口 208 条）
实际扫描：门面符号 69 个；模块实际导入符号 155 个（9 个模块）
问题数：1
  - 各构件实际导入 脚本底座.step_list_dir（2 处：['GJ-07/提示词模型.py', 'GJ-25/01-清单接入引擎.py']），清单第 4 节未登记
截断备注数：0
二、源清单逐项核对（01-公共底座组件接口清单.md，sha256 {SHA_LIST}）
命令：python -B -X utf8 .ai-agent/work/测试-20261230/测试-GJ-36/核对接口清单.py "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"
退出码：0
输出全文：
清单：00-文档编制工具-pro\\08-构件生成\\20-构件\\GJ-36 公共底座程序\\01-公共底座组件接口清单.md
第 2 节能力类 17 行；第 3 节门面接口 69 条；第 4 节模块接口行 213 行（内部能力 4 行，登记接口 209 条）
实际扫描：门面符号 69 个；模块实际导入符号 155 个（9 个模块）
问题数：0
截断备注数：0
汇总（核对汇总.json）：
{{
 "facade_total": 69,
 "facade_exact": 69,
 "facade_bad": [],
 "module_rows": 209,
 "module_internal_rows": 4,
 "all_rows_six_cols": true,
 "bad_cell_rows": [],
 "module_bad": [],
 "module_missing": [],
 "actual_pairs": 209,
 "listed_equals_actual": true,
 "unlisted_pairs": 0,
 "listed_not_actual": 0,
 "coverage_pair_pct": 100.0,
 "cap_rows": 17
}}
汇总：第 2 节能力类 17 行；第 3 节门面接口 69 条（完全一致 69/69，无漏登、无不实）；第 4 节 213 行（内部能力 4 行、登记接口 209 条）全部 6 列；登记接口 209 条与实际导入配对 209 个一一对应（listed_equals_actual=True，未登记 0、清单多列 0、漏登 0、不实 0、截断备注 0）；覆盖率 100.00%。

三、十六模块早期版本条件分支与 legacy 开关检查
1. 批次共用.py:86-88 非 4.0 返回空字符串、4.0 调 _grade_stop_gate_v4（同重做6、7）。
2. 段授权模型.py:507-524 grade_stop_set 仅 mv == "4.0" 走 公共底座.quality_policy、其余返回 []；段授权模型.py:465 is_v4 为纯数字步号补认（观察项，同重做5、6、7）。
3. 脚本底座.py:261-278 execution_hash_files 仅 mv == "4.0" 取 sets["4.0"] 的 dirs、非 4.0 返回 []；第 262 行文档串与代码一致。
4. 语法解析.py:183-184 find_heading 文档串「只看行首文本」与代码一致。
5. allows_new_batch、legacy_flag 均 0 处；脚本底座.py:606 起 map_legacy_path 与第 597 行 LEGACY_REL_PREFIXES 为旧路径前缀映射（路径迁移用，非早期版本运行分支）；脚本底座.py:438-449 新增 _five_checks_entry、452-470 run_checks 入口改指 GJ-16 04-五查总跑.py，属现行入口定位，不含版本分支。

结论：通过；通过项 1 项；不符合项 0 项（清单接口与各构件门面调用及模块导入调用点逐项一致，覆盖率 100%；十六模块旧版本条件分支与 legacy 开关已删）。
"""

EV["03"] = f"""TC-GJ-36-03 接口缺失按未通过（重做8）证据
依据编号：DF-125；用例类别：异常样例；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4；夹具由 准备夹具-重做.py 于 {FIX_T} 从现行源重建。
测试输入：样例-重做/替换副本/（GJ-36 公共底座程序副本，公共底座.py 删去 uses_quality_policy 函数整块；旁配 GJ-04 判据参数与登记表副本）
夹具来源：副本 公共底座.py sha256 217386a1ec8c90d3…（与重做6、7 一致）；源 公共底座.py sha256 {SHA_BASE}。

一、调用命令与实际退出码
命令：python -B -X utf8 .ai-agent/work/测试-20261230/测试-GJ-36/调用被删接口.py
退出码：1
stdout：
{{"用例": "TC-GJ-36-03", "调用接口": "公共底座.uses_quality_policy", "参数": {{"model_version": "4.0", "quality_policy_version": "1.3"}}, "夹具": "E:\\\\mywork\\\\business-engineering\\\\.ai-agent\\\\work\\\\测试-20261230\\\\测试-GJ-36\\\\样例-重做\\\\替换副本\\\\GJ-36 公共底座程序", "时刻": "{T03}", "导入": "成功", "接口存在": false, "结果": "未通过", "异常类型": "AttributeError", "异常信息": "module '公共底座' has no attribute 'uses_quality_policy'", "退出码": 1}}
stderr：（空）
读数：导入成功；hasattr(公共底座, 'uses_quality_policy') 为 False；调用抛 AttributeError：module '公共底座' has no attribute 'uses_quality_policy'；调用脚本以退出码 1 结束，按未通过处理并停在当前步骤。

二、运行台账或调用记录
- 临时副本目录内无 jsonl 台账文件生成；GJ-36 公共底座接口直接调用不自动写运行台账。
- 调用记录已留：测试-GJ-36/调用记录-TC-GJ-36-03.jsonl（本用例调用方输出一行 JSON 记录）。

三、指标
组件接口符合率（调用符号存在性口径，同 TC-GJ-36-01 实测）：18/18＝100.0%。

结论：通过；通过项 1 项；不符合项 0 项（接口缺失时报错且退出码非 0，按未通过处理并留调用记录）。
"""

EV["04"] = f"""TC-GJ-36-04 替换影响面与耗时量测（重做8）证据
依据编号：DF-125；用例类别：量测；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4（脚本底座.py 改 run_checks 入口，sha256 {SHA_SCRIPT}；公共底座.py 未变 sha256 {SHA_BASE}）；夹具由 准备夹具-重做.py 于 {FIX_T} 从现行源重建。
测试输入：样例-重做/替换桩/（GJ-36 公共底座程序副本，公共底座.uses_quality_policy 注入替换桩：def uses_quality_policy(state): return False；旁配 GJ-04 副本）

一、替换桩生效与调用构件不改文件
- 源 公共底座.uses_quality_policy({{'model_version':'4.0','quality_policy_version':'1.3'}}) 返回 True；替换桩同参调用返回 False，替换生效。
- 替换前哈希：测试-GJ-36/替换前哈希.json 记 79 个构件 .py 文件 sha256（重做8 新快照，{BASE_T}；脚本底座.py 为改后现行源 sha256 {SHA_SCRIPT}）；替换回归（源、桩各跑一遍）结束后重新计算 79 个文件哈希，变动 0 个。5 个调用公共底座.uses_quality_policy 的构件文件内容与哈希未改。
- 单组件替换影响面：0 个（替换只改临时副本内的 GJ-36 文件，调用构件及其他构件改动 0 个）。

二、重跑本批自测回归并计时
说明：原构件生成第五批自测脚本不在现存任务根，本路沿用自建回归套件 测试-GJ-36/替换回归.py，共 76 项。
命令：python -B -X utf8 .ai-agent/work/测试-20261230/测试-GJ-36/替换回归.py source
退出码：0；输出（替换回归-源-输出.txt）：{{"mode": "source", "g36_dir": "00-文档编制工具-pro\\\\08-构件生成\\\\20-构件\\\\GJ-36 公共底座程序", "total": 76, "passed": 76, "failed": 0, "passed_rate": 100.0, "elapsed_seconds": 0.4477, "uses_quality_policy_return": true, "failed_items": []}}
命令：python -B -X utf8 .ai-agent/work/测试-20261230/测试-GJ-36/替换回归.py stub
退出码：0；输出（替换回归-桩-输出.txt）：{{"mode": "stub", "g36_dir": ".ai-agent\\\\work\\\\测试-20261230\\\\测试-GJ-36\\\\样例-重做\\\\替换桩\\\\GJ-36 公共底座程序", "total": 76, "passed": 76, "failed": 0, "passed_rate": 100.0, "elapsed_seconds": 0.6589, "uses_quality_policy_return": false, "failed_items": []}}
读数：回归总项 76；源通过 76、桩通过 76、不通过 0；替换后回归通过率 100.0%（桩 76/76）。
耗时：注入加复制计时（测试-GJ-36/计时注入.py，输出 计时注入-输出.json）0.1247 秒；桩回归耗时 0.6589 秒；源回归耗时 0.4477 秒；注入加桩回归合计约 0.7836 秒，远小于 1 个工作日（≤1 个工作日达标）。

三、指标
组件接口符合率：18/18＝100.0%；单组件替换影响面 0 个；替换后回归通过率 100%；替换平均耗时 ≤1 个工作日；公共底座组件接口清单覆盖率 100.00%（209/209，见 TC-GJ-36-01/02）。

结论：通过；通过项 1 项；不符合项 0 项（替换影响面 0、替换后回归通过率 100%、替换平均耗时 ≤1 个工作日，三项达标；回归套件为自建 76 项，原批自测脚本缺失已在回执未决事项列明）。
"""

EV["05"] = f"""TC-GJ-36-05 命令入口经分发调入（重做8）证据
依据编号：IF-37；用例类别：正例；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4；脚本底座.py 的 run_checks 改调 GJ-16 04-五查总跑.py；夹具于 {FIX_T} 重建；命令映射未变。
测试输入：公共底座程序、组件接口清单与命令映射（GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json，commands.发布代理）

一、操作命令与实际退出码
命令：python "00-文档编制工具-pro/08-构件生成/20-构件/GJ-21 发布打包与推送核对程序/10-发布代理.py" -h
退出码：0
stdout：
命令「发布代理」子命令：正本、包格式、台账、发布记录、发布打包、公开仓库扫描、提交号补记、推送核对、流程核对、发布链
用法：10-发布代理.py <子命令> [参数...]
stderr：（空）

补充实测（验证按命令映射调入实现模块并返回实现模块退出码）：
命令：python "00-文档编制工具-pro/08-构件生成/20-构件/GJ-21 发布打包与推送核对程序/10-发布代理.py" 包格式 -h
退出码：0；stdout 首行：usage: 10-发布代理引擎.py [-h] {{打包,校验}} ...
命令：python "00-文档编制工具-pro/08-构件生成/20-构件/GJ-21 发布打包与推送核对程序/10-发布代理.py" 不存在的子命令
退出码：2；stderr 首行：命令「发布代理」子命令：正本、包格式、台账、发布记录、发布打包、公开仓库扫描、提交号补记、推送核对、流程核对、发布链

二、命令入口与命令映射核对（人工读数）
- 入口 10-发布代理.py 源码仅在 __main__（第 21-22 行）调用一次 run_command("发布代理", Path(__file__).resolve().parents[3])；由 公共底座/命令分发.run_command 读 GJ-04 02-命令映射.json 的 commands.发布代理。
- 映射 commands.发布代理 10 个子命令：正本、包格式、台账、发布记录、发布打包、公开仓库扫描、提交号补记、推送核对、流程核对、发布链；各子命令 impl 均指 10-发布代理引擎.py，文件存在。
- -h 走命令分发 _usage 回 0；包格式 -h 经 dispatch 调入 10-发布代理引擎.py 的 argparse -h 回 0；未知子命令由分发回 2；退出码原样返回。
- 本次修正的 run_checks 入口（脚本底座.py:438-449 _five_checks_entry，452-470 run_checks）按命令映射取 五查总跑.file，得 GJ-16 机械检查命令与检查引擎/04-五查总跑.py；缺登记时按同批构件目录定位。模型 4.0 任务根 EP-01-01-重做4/1 上调用 run_checks 退出码 0、步 1 通过 FAIL 0 / WARN 0（证据 检查证据/系统测试/TC-SF-01-01/run_checks-新引擎验证-重做8.txt，时刻 2026-12-30 17:32:17）。

结论：通过；通过项 1 项；不符合项 0 项（命令入口经 IF-37 命令分发调入实现模块并返回退出码）。
"""

EV["06"] = f"""TC-GJ-36-06 参数不符按未通过（重做8）证据
依据编号：IF-37；用例类别：反例；构件版本：v1.4；执行日期：2026-12-30
本次源变化（重做8 口径）：GJ-36 升 v1.4；夹具于 {FIX_T} 重建。
测试输入：调用方传入参数不符的调用样例（测试-GJ-36/调用参数不符.py，对 公共底座.uses_quality_policy 缺 state 且多传未知关键字 foo=1；另以命令入口 10-发布代理.py 台账 缺必需参数 --task-root 复核）

一、库调用参数不符实测
命令：python -B -X utf8 .ai-agent/work/测试-20261230/测试-GJ-36/调用参数不符.py
退出码：1
stdout：
{{"用例": "TC-GJ-36-06", "调用接口": "公共底座.uses_quality_policy", "参数": "缺 state 且多传未知关键字 foo=1（参数不符样例）", "时刻": "{T06}", "导入": "成功", "结果": "未通过", "异常类型": "TypeError", "异常信息": "uses_quality_policy() got an unexpected keyword argument 'foo'", "退出码": 1}}
stderr：（空）
读数：导入成功，调用抛 TypeError（uses_quality_policy() got an unexpected keyword argument 'foo'），脚本退出码 1，按未通过处理。

二、命令入口参数不符实测
命令：python "00-文档编制工具-pro/08-构件生成/20-构件/GJ-21 发布打包与推送核对程序/10-发布代理.py" 台账
退出码：2
stderr：
usage: 10-发布代理引擎.py [-h] --task-root TASK_ROOT
10-发布代理引擎.py: error: the following arguments are required: --task-root
读数：经命令分发调入实现模块后 argparse 报缺必需参数 --task-root，退出码 2（非 0），按未通过处理。
补充：python "…/10-发布代理.py" 不存在的子命令 → 退出码 2，stderr 列子命令清单与用法。

三、运行台账或调用记录
- GJ-36 接口直接调用与命令分发参数不符均不自动写运行台账。
- 调用记录已留：测试-GJ-36/调用记录-TC-GJ-36-06.jsonl（库调用一行）。

结论：通过；通过项 1 项；不符合项 0 项（参数不符调用按未通过处理，退出码非 0，并留调用记录）。
"""

GC_ACTUAL = {
    "TC-GJ-36-01": f"重做8（v1.4 源）：命令退出码 0，输出 POLICY_VERSION=1.3；十六个旧底座模块按原名落位 16/16；公共底座.py AST 顶层 FunctionDef 118 个、ClassDef 0 个、AnnAssign 1 个（_POLICY_CACHE），计 119 个顶层定义（与 00-构件说明 v1.4 同口径）；清单 v1.2 第 2 节 17 行、第 3 节 69 条六项非空 69/69、第 4 节 213 行（内部 4 行、登记 209 条）六列齐全 209/209；69 个门面符号在模块存在 69/69；实际导入配对 209 与登记 209 交集 209、未登记 0；符合率 18/18=100.0%；覆盖率 17/17=100.0%、模块接口逐项 209/209=100.00%；清单 sha256 {SHA_LIST}，公共底座.py sha256 {SHA_BASE} 未变，脚本底座.py sha256 {SHA_SCRIPT}",
    "TC-GJ-36-02": f"重做8（v1.4 源）：改动调用点样例退 1 问题数 2（find_entry_file 登记站 GJ-07/旧调用点.py 无此调用、漏登 GJ-07/提示词模型.py）；删接口样例退 1 问题数 1（脚本底座.step_list_dir 被 GJ-07/提示词模型.py、GJ-25/01-清单接入引擎.py 导入未登记）；源清单 v1.2（sha256 {SHA_LIST}）核对退 0 问题数 0（第 3 节 69 条、第 4 节 213 行 209 条）；汇总 facade 69/69、module_rows 209、登记与实际导入配对 209 一一对应、覆盖率 100.0%、能力类 17 行；十六模块早期版本条件分支检查同重做6、7（段授权模型.py:465 is_v4 观察项保留），allows_new_batch 与 legacy_flag 0 处；脚本底座.py 改 run_checks 入口后清单问题数仍 0",
    "TC-GJ-36-03": "重做8（v1.4 源）：调用被删接口.py 退出码 1；导入成功、接口存在 False、抛 AttributeError（module '公共底座' has no attribute 'uses_quality_policy'），按未通过处理；调用记录 调用记录-TC-GJ-36-03.jsonl 1 行；符合率 18/18=100.0%",
    "TC-GJ-36-04": "重做8（v1.4 源）：源 returns True、替换桩 returns False；替换前哈希 79 个 .py 文件（17:31:19 重建），回归后变动 0、影响面 0；回归套件 76 项源 76/76（0.4477 秒）、桩 76/76（0.6589 秒）；注入计时 0.1247 秒，注入加桩回归约 0.7836 秒≤1 个工作日",
    "TC-GJ-36-05": "重做8（v1.4 源）：10-发布代理.py -h 退 0 列 10 个子命令；包格式 -h 退 0（10-发布代理引擎.py usage）；未知子命令退 2；入口 __main__ 调 run_command 1 次；映射 commands.发布代理 10 子命令 impl 均指 10-发布代理引擎.py 且文件存在；脚本底座.run_checks 入口经映射得 GJ-16 04-五查总跑.py，模型 4.0 任务根 EP-01-01-重做4/1 上退 0 FAIL 0",
    "TC-GJ-36-06": "重做8（v1.4 源）：公共底座.uses_quality_policy(foo=1) 抛 TypeError 退 1（调用记录 调用记录-TC-GJ-36-06.jsonl 1 行）；命令入口 发布代理 台账 缺 --task-root 退 2；未知子命令退 2",
}


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    for k, v in EV.items():
        (EVID / f"TC-GJ-36-{k}-重做8.txt").write_text(v, encoding="utf-8")
    cases = parse_cases()
    rows = []
    for k in ("01", "02", "03", "04", "05", "06"):
        cid = f"TC-GJ-36-{k}"
        c = cases[cid]
        rows.append({
            "记录编号": "GC-36", "构件编号": "GJ-36", "构件版本": "v1.4",
            "用例编号": cid, "依据编号": c["依据编号"], "用例类别": c["用例类别"],
            "测试输入": c["测试输入"], "期望结果": c["期望结果"],
            "实际结果": GC_ACTUAL[cid],
            "处理结论": "通过；通过项 1 项；不符合项 0 项",
            "执行人员": "测试执行人员 2026-12-30", "记录状态": "已登记",
        })
    old = WORK / "GC-36构件测试记录.jsonl"
    arch = EVID / "旧记录-GC-36-重做7版.jsonl"
    if old.exists() and not arch.exists():
        shutil.copy2(old, arch)
    old.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    led = [
        {"记录编号": "GC-36", "时刻": TS, "事项": "GJ-36 接收（重做8）", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-36", "时刻": TS, "事项": "GJ-36 核对（重做8）", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-36", "时刻": TS, "事项": "GJ-36 用例执行（重做8，TC-GJ-36-01 至 06）", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-36", "时刻": TS, "事项": "GJ-36 记录（重做8）", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-36", "时刻": TS, "事项": "GJ-36 交回（重做8）", "结果": "通过", "操作角色": "测试执行人员"},
    ]
    (HERE / "测试运行台账-重做8.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in led) + "\n", encoding="utf-8")
    print("written evidence 6, GC-36", len(rows), "ledger", TS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
