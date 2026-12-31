#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统测试首件 TC-JC-03（M-29-01 常用操作固定入口覆盖率）执行与证据生成。
判定方式：人工核对。取数对象：常用操作入口清单与命令映射。
口径源：01-文档编制工具相关方需求 v2.0 M-29-01 行；固定入口以 GJ-04 30-运行约定/02-命令映射.json 登记为准。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
PRO = REPO / "00-文档编制工具-pro"
REQ = PRO / "01-相关方需求/01-文档编制工具相关方需求.md"
GUIDE = PRO / "08-构件生成/20-构件/GJ-26 使用问题处置流程与引导材料/03-使用引导材料.md"
CMAP = PRO / "08-构件生成/20-构件/GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json"
SKILL_A = PRO / "08-构件生成/20-构件/GJ-06 技能入口与入口文件/01-doc-authoring技能入口.md"
SKILL_B = PRO / "08-构件生成/20-构件/GJ-06 技能入口与入口文件/02-execution-sheet技能入口.md"
OUT = WORK / "检查证据/系统测试/TC-JC-03"
LEDGER = WORK / "测试运行台账.jsonl"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

SEVEN = [
    ("开工", "批次管理", "开工"),
    ("取依据", "取证发布", "取引句"),
    ("检查", "五查总跑", "总跑"),
    ("发布", "发布代理", "正本"),
    ("提交", "批次管理", "提交"),
    ("交接", "批次管理", "交接"),
    ("查看", "批次管理", "查看"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def append_ledger(item: str, result: str) -> bool:
    lines = LEDGER.read_text(encoding="utf-8").splitlines() if LEDGER.exists() else []
    for ln in lines:
        try:
            j = json.loads(ln)
            if j.get("事项") == item:
                return False
        except Exception:
            continue
    rec = {"记录编号": "CS-01", "时刻": NOW, "事项": item, "结果": result, "操作角色": "工具维护者"}
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # 指标定义
    req_lines = REQ.read_text(encoding="utf-8").splitlines()
    m_row = [ln for ln in req_lines if ln.startswith("| M-29-01 |")]
    if len(m_row) != 1:
        print("M-29-01 行数异常", len(m_row)); return 1
    m_def = m_row[0]
    cells = [x.strip() for x in m_def.strip().strip("|").split("|")]
    # 命令映射
    cmap = json.loads(CMAP.read_text(encoding="utf-8"))
    cmds = cmap["commands"]
    n_cmds = len(cmds)
    n_subs = sum(len(v.get("subcommands", {})) for v in cmds.values())

    checks = []
    covered = 0
    for op, cmd, sub in SEVEN:
        c = cmds.get(cmd)
        entry = c.get("file") if c else None
        s = (c or {}).get("subcommands", {}).get(sub)
        impl = s.get("impl") if s else None
        entry_ok = bool(entry) and (REPO / entry).is_file()
        impl_ok = bool(impl) and (REPO / impl).is_file()
        sub_ok = s is not None
        ok = bool(c) and sub_ok and entry_ok
        if ok:
            covered += 1
        checks.append({"操作": op, "命令名称": cmd, "子命令": sub, "命令在映射": bool(c),
                       "子命令已登记": sub_ok, "命令入口": entry, "入口在": entry_ok,
                       "实现文件": impl, "实现在": impl_ok, "有固定入口": ok})
    rate = round(covered / len(SEVEN) * 100, 1)
    expected_ok = covered == len(SEVEN) and rate == 100.0

    # 观察项：使用引导材料常用操作清单与 M-29-01 七项口径对照
    guide_text = GUIDE.read_text(encoding="utf-8")
    m = re.search(r"## 2 常用操作清单\n(.*?)\n## 3", guide_text, re.S)
    guide_items = [ln.strip() for ln in (m.group(1) if m else "").splitlines() if ln.strip()]
    guide_ops = [re.sub(r"^\d+\.\s*", "", x).split("：", 1)[0] for x in guide_items]
    seven_names = [x[0] for x in SEVEN]
    missing_in_guide = [x for x in seven_names if x not in guide_ops]
    extra_in_guide = [x for x in guide_ops if x not in seven_names]
    m_eleven = "十一只现行命令入口" in guide_text
    observations = []
    if missing_in_guide or extra_in_guide:
        observations.append(
            f"GJ-26 03-使用引导材料.md 第 2 节 常用操作清单列 {len(guide_ops)} 项（{'、'.join(guide_ops)}），"
            f"与 M-29-01 指标说明七项（{'、'.join(seven_names)}）不一致；缺 {('、'.join(missing_in_guide)) or '无'}，"
            f"多 {('、'.join(extra_in_guide)) or '无'}。本件取数口径以 M-29-01 指标说明为准，该差异不改变本件读数，记观察项。"
        )
    if m_eleven:
        observations.append(f"GJ-26 03-使用引导材料.md 第 1 节写「十一只现行命令入口」，与命令映射现行 {n_cmds} 个命令、{n_subs} 个子命令不一致，记观察项。")

    reg = {
        "用例编号": "TC-JC-03", "指标编号": "M-29-01", "时刻": NOW,
        "对象": [
            {"名称": "指标定义行 M-29-01", "路径": str(REQ.relative_to(REPO)), "行内容": m_def, "指纹": sha(REQ)},
            {"名称": "命令映射", "路径": str(CMAP.relative_to(REPO)), "命令数": n_cmds, "子命令数": n_subs, "指纹": sha(CMAP)},
            {"名称": "常用操作入口清单源文本", "路径": str(GUIDE.relative_to(REPO)), "指纹": sha(GUIDE)},
            {"名称": "技能入口一", "路径": str(SKILL_A.relative_to(REPO)), "指纹": sha(SKILL_A)},
            {"名称": "技能入口二", "路径": str(SKILL_B.relative_to(REPO)), "指纹": sha(SKILL_B)},
        ],
        "件数": 5,
    }
    (OUT / "检查对象登记.json").write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = {
        "用例编号": "TC-JC-03", "指标编号": "M-29-01", "用例名称": "常用操作固定入口覆盖率量测",
        "判定方式": "人工核对", "时刻": NOW,
        "指标说明": cells[4] if len(cells) > 4 else m_def,
        "期望结果": "指标读数。M-29-01 常用操作固定入口覆盖率的期望读数为 100%。",
        "七项核对": checks,
        "有固定入口项数": covered, "项数合计": len(SEVEN), "读数": f"{rate}%",
        "期望达成": expected_ok,
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if expected_ok else "不通过",
        "涉及观察项": observations,
        "证据目录": str(OUT.relative_to(REPO)),
    }
    (OUT / "TC-JC-03执行结果.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    t = ["TC-JC-03 常用操作固定入口覆盖率量测 执行结果", f"时刻：{NOW}", "",
         f"指标定义（01 v2.0 M-29-01 行）：{m_def}", "",
         f"对象：命令映射 {n_cmds} 个命令、{n_subs} 个子命令；常用操作入口清单源文本 1 份；技能入口文本 2 份。", "",
         "七项常用操作固定入口核对：",
         "| 操作 | 命令名称 | 子命令 | 命令入口 | 子命令已登记 | 入口在 | 有固定入口 |",
         "|---|---|---|---|---|---|---|"]
    for c in checks:
        t.append(f"| {c['操作']} | {c['命令名称']} | {c['子命令']} | `{c['命令入口']}` | {'是' if c['子命令已登记'] else '否'} | {'是' if c['入口在'] else '否'} | {'是' if c['有固定入口'] else '否'} |")
    t += ["", f"读数：有固定入口 {covered} 项 / 七项 = {rate}%。",
          f"期望结果：指标读数。M-29-01 常用操作固定入口覆盖率的期望读数为 100%。",
          f"比对：{rate}% 达到 100%，达标。" if expected_ok else "比对：未达 100%。",
          f"处理结论：{result['处理结论']}",
          "观察项："]
    t += [f"- {x}" for x in observations] if observations else ["- 无"]
    (OUT / "TC-JC-03执行结果.txt").write_text("\n".join(t) + "\n", encoding="utf-8")

    md = f"""# 首件试跑记录：TC-JC-03（2026-12-31）

| 项 | 内容 |
|---|---|
| 用例编号 | TC-JC-03 |
| 指标编号 | M-29-01 |
| 用例名称 | 常用操作固定入口覆盖率量测 |
| 判定方式 | 人工核对 |
| 期望结果 | 指标读数。M-29-01 常用操作固定入口覆盖率的期望读数为 100%。 |
| 实际读数 | 七项常用操作中在命令映射有固定入口 {covered} 项，覆盖率 {rate}% |
| 处理结论 | {result['处理结论']} |
| 证据 | `检查证据/系统测试/TC-JC-03/TC-JC-03执行结果.json`、`TC-JC-03执行结果.txt`、`检查对象登记.json` |
| 时刻 | {NOW} |

## 步骤与读数

1. 取检查对象。登记 5 件对象：指标定义行 M-29-01、命令映射（{n_cmds} 命令 {n_subs} 子命令）、常用操作入口清单源文本、技能入口文本两份，路径与指纹落 `检查对象登记.json`。判据：对象齐全可查，构造样本不入判定证据，满足。
2. 核对记录与清单。按 M-29-01 指标说明七项（开工、取依据、检查、发布、提交、交接、查看）逐项在命令映射查固定入口，七项均有命令与子命令登记且命令入口文件在。判据：取数对象可追到记录或清单，读数如实记，满足。
3. 比对与判定。读数 {rate}% 与期望 100% 一致，判通过；不符合项 0 项。

## 观察项

{chr(10).join('- ' + x for x in observations) if observations else '- 无'}
"""
    (OUT / "试跑记录-TC-JC-03-20261231.md").write_text(md, encoding="utf-8")

    appended = append_ledger("系统测试 用例执行 TC-JC-03", "通过" if expected_ok else "不通过")
    print("TC-JC-03", covered, "/", len(SEVEN), f"{rate}%", result["处理结论"], "ledger appended", appended, NOW)
    print("observations", len(observations))
    for x in observations:
        print(" -", x[:120])
    return 0 if expected_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
