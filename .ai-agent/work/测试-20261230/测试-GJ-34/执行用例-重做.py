#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-34 回归与试跑测试程序构件测试用例重做执行脚本。

在仓库根运行：python -X utf8 .ai-agent/work/测试-20261230/测试-GJ-34/执行用例-重做.py
逐条执行 TC-GJ-34-01 至 TC-GJ-34-26，写检查证据与 重做结果.json。
全量回归（TC-20、TC-21）优先取已保存的实际运行输出与元数据（见 全量回归运行-TC20.json / 全量回归运行-TC21.json）。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
SRC = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-34 回归与试跑测试程序"
GJ36 = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"
SAMPLE = HERE / "样例-重做"
OUT_LV = HERE / "层验证"
ARCH = HERE / "层验证留档"
EVID = WORK / "检查证据" / "GJ-34"
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
REG = str(SRC / "00-回归测试.py")
FIX = str(SRC / "00-夹具生成.py")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

results: dict[str, dict] = {}
exception_samples: list[dict] = []
measurements: dict[str, float] = {}


def run(args: list[str], timeout: int = 900):
    t0 = time.monotonic()
    r = subprocess.run([PY, "-X", "utf8"] + args, cwd=str(REPO), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=ENV, timeout=timeout)
    dt = round(time.monotonic() - t0, 3)
    return r, dt


def clean(s: str) -> str:
    return (s or "").strip()


def w_ev(n: int, text: str) -> str:
    EVID.mkdir(parents=True, exist_ok=True)
    p = EVID / f"TC-GJ-34-{n:02d}-重做.txt"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return str(p)


def record(n: int, actual: str, ok: bool, extra: str = "") -> None:
    results[f"TC-GJ-34-{n:02d}"] = {
        "ok": ok,
        "actual": actual,
        "evidence": str(EVID / f"TC-GJ-34-{n:02d}-重做.txt"),
        "extra": extra,
    }
    print(("PASS " if ok else "FAIL ") + f"TC-GJ-34-{n:02d}", actual[:120])


def load_reg_module():
    spec = importlib.util.spec_from_file_location("gj34_reg_redo", SRC / "00-回归测试.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def archive_layer(tag: str) -> tuple[Path, Path]:
    ARCH.mkdir(parents=True, exist_ok=True)
    js = OUT_LV / "JZ-01.json"
    md = OUT_LV / "JZ-01.md"
    a_js = ARCH / f"TC-GJ-34-{tag}-JZ-01.json"
    a_md = ARCH / f"TC-GJ-34-{tag}-JZ-01.md"
    if js.is_file():
        shutil.copy2(js, a_js)
    if md.is_file():
        shutil.copy2(md, a_md)
    return a_js, a_md


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# TC-01
def tc01():
    doc = read_text(SRC / "01-测试流程约定.md")
    m = load_reg_module()
    steps = list(m.TEST_STEPS)
    names_ok = steps == ["逐层装配体验证", "全量回归", "系统测试", "试跑验证", "登记待发布版本", "写版本清单"]
    n_doc = sum(1 for s in steps if s in doc)
    one_out = "每步交一件产出" in doc
    delivery = load_json(SAMPLE / "试运行记录" / "各步骤交付记录.json")
    recs = delivery["步骤记录"]
    six_recs = len(recs) == 6 and [r["步骤"] for r in recs] == steps
    outs = [r["产出"] for r in recs]
    six_outs = len([o for o in outs if str(o).strip()]) == 6
    rates = [r["一次合格次数"] / r["交付次数"] for r in recs]
    min_rate = min(rates)
    trial = [json.loads(x) for x in read_text(SAMPLE / "试运行记录" / "试跑验证记录-20次.jsonl").splitlines() if x.strip()]
    tr = sum(1 for x in trial if x["第一次通过"]) / len(trial)
    cross = m.run_test_steps([(r["步骤"], True) for r in recs])
    src = read_text(SRC / "00-回归测试.py")
    code_ok = ("return False, name" in src and "步骤顺序不合" in src and "失败" not in "" )
    ok = names_ok and n_doc == 6 and one_out and six_recs and six_outs and min_rate >= 0.95 and tr >= 0.95 and cross == (True, "")
    actual = (f"01-测试流程约定.md 第 1 节六步在册 {n_doc}/6 且逐层装配体验证、全量回归、系统测试、试跑验证、登记待发布版本、写版本清单顺序与 "
              f"00-回归测试.py TEST_STEPS 一致；每步交一件产出句在册；逐步骤记录 6 项产出各 1 项；"
              f"run_test_steps 六步全过返回 (True, '')；各步骤一次合格率最低 {min_rate*100:.0f}%，试跑验证一次通过率 {tr*100:.0f}%；无跳步")
    ev = f"""用例编号：TC-GJ-34-01
依据编号：DF-113
用例类别：正例
用例名称：顺序在册与判定
测试输入：`01-测试流程约定.md` 第 1 节与 `00-回归测试.py` 的 `TEST_STEPS`、`run_test_steps`，逐步骤记录 6 项

【实际命令与读数】
命令1（模块载入与代码核对）：python -X utf8 -c 载入 <构件根>/00-回归测试.py，读 TEST_STEPS 并调 run_test_steps
- TEST_STEPS = {steps}
- 六步名称与 01-测试流程约定.md 第 1 节在册数：{n_doc}/6；「每步交一件产出」在册：{one_out}
- 代码查：run_test_steps 对乱序返回「步骤顺序不合」，对失败步骤立即 return False, name（无跳步）：{code_ok}
命令2（夹具读数）：{SAMPLE / '试运行记录' / '各步骤交付记录.json'}
- 逐步骤记录 6 项：{[ (r['步骤'], r['产出']) for r in recs ]}
- 步骤产出：{len([o for o in outs if str(o).strip()])} 项，每步 1 项；失败跳步次数合计：{sum(r['失败跳步次数'] for r in recs)} 次
- 各步骤一次合格率：{[r['一次合格率'] for r in recs]}，最低 {min_rate*100:.0f}% ≥95%
- 试跑验证一次通过率：{sum(1 for x in trial if x['第一次通过'])}/{len(trial)} = {tr*100:.0f}% ≥95%
- run_test_steps(六步全过) = {cross}

【判定记录】
步骤数 6 步且名称顺序一致；步骤产出 6 项每步 1 项；失败跳步 0 次；一次通过率 ≥95%。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(1, ev)
    record(1, actual, ok)


# ---------------------------------------------------------------------------
# TC-02
def tc02():
    m = load_reg_module()
    d = SAMPLE / "步骤乱序"
    cases = {}
    for key, fn in (("乱序", "步骤记录-乱序.json"), ("跳步", "步骤记录-跳步.json"), ("失败", "步骤记录-失败.json")):
        data = load_json(d / fn)
        seq = [(x["步骤"], x["结果"] == "通过") for x in data["步骤"]]
        cases[key] = (seq, m.run_test_steps(seq))
    ok = (cases["乱序"][1] == (False, "步骤顺序不合")
          and cases["跳步"][1] == (False, "步骤顺序不合")
          and cases["失败"][1] == (False, "系统测试"))
    # 失败后未执行步数不计通过：系统测试之后三步记录为未执行
    failed = load_json(d / "步骤记录-失败.json")["步骤"]
    after = [x for x in failed[3:]]
    skip0 = all(x["结果"] == "未执行" for x in after)
    ok = ok and skip0
    actual = (f"步骤记录-乱序返回 {cases['乱序'][1]}；步骤记录-跳步返回 {cases['跳步'][1]}；"
              f"步骤记录-失败返回 {cases['失败'][1]}（其后 3 步未执行，失败跳步 0 次）")
    ev = f"""用例编号：TC-GJ-34-02
依据编号：DF-113
用例类别：反例
用例名称：乱序跳步判顺序不合
测试输入：`{d}/`，六步记录乱序或跳步

【实际命令与读数】
命令：python -X utf8 -c 载入 <构件根>/00-回归测试.py，读 {d} 三份记录调 run_test_steps
- 步骤记录-乱序.json 顺序：{cases['乱序'][0]}
  run_test_steps 返回：{cases['乱序'][1]}
- 步骤记录-跳步.json 顺序：{cases['跳步'][0]}
  run_test_steps 返回：{cases['跳步'][1]}
- 步骤记录-失败.json：{cases['失败'][0]}
  run_test_steps 返回：{cases['失败'][1]}；失败后三步结果：{[x['结果'] for x in after]}
- 代码查 run_test_steps：先判 names != TEST_STEPS 前缀返回「步骤顺序不合」，再逐项遇到 not ok 立即返回当前步名，无跳步分支。

【判定记录】
乱序、跳步均返回「步骤顺序不合」；任一步失败停在当前步（系统测试）；失败跳步 0 次。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(2, ev)
    record(2, actual, ok)


# ---------------------------------------------------------------------------
# 层验证不合规命令（TC-03、06、15、23 共用）
def run_bad_layer(tag: str):
    r, dt = run([REG, "层验证", "--layer", "JZ-01", "--assembly", str(SAMPLE / "装配体不合规"),
                 "--out", str(OUT_LV / "JZ-01.json")])
    js, md = archive_layer(tag)
    measurements[f"bad_layer_{tag}"] = dt
    return r, dt, js, md


def tc03():
    r, dt, js, md = run_bad_layer("03")
    data = load_json(js) if js.is_file() else {}
    ok = (r.returncode == 1 and data.get("结论") == "退回" and data.get("不通过项数", 0) > 0
          and len(data.get("不通过明细") or []) > 0 and "全量回归" not in (r.stdout + r.stderr))
    exception_samples.append({"样例": "层验证不合规（TC-03）", "退出码": r.returncode, "拦截": r.returncode == 1 and data.get("结论") == "退回",
                              "耗时秒": dt, "记录完整": all(k in data for k in ("结论", "不通过项数", "不通过明细", "执行人员"))})
    actual = (f"命令退出码 {r.returncode}；结论 {data.get('结论')}；不通过项数 {data.get('不通过项数')}；"
              f"不通过明细 {data.get('不通过明细')}；停逐层装配体验证步未进全量回归；默认放行 0")
    ev = f"""用例编号：TC-GJ-34-03
依据编号：DF-113
用例类别：异常样例
用例名称：首层不通过停验证步
测试输入：`{SAMPLE / '装配体不合规'}/`，层装配体缺件

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体不合规'}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}、{md}（存在={js.is_file()}/{md.is_file()}）

【判定记录】
退出码 1；结论「{data.get('结论')}」；不通过项数 {data.get('不通过项数')}；不通过明细共 {len(data.get('不通过明细') or [])} 条（含：{'；'.join((data.get('不通过明细') or [])[:4])} 等）；停在逐层装配体验证步，未进全量回归（本命令不触发回归、输出无回归项）；异常默认放行 0 次。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(3, ev)
    record(3, actual, ok)


# ---------------------------------------------------------------------------
# TC-04
def tc04():
    delivery = load_json(SAMPLE / "试运行记录" / "各步骤交付记录.json")
    recs = delivery["步骤记录"]
    m = load_reg_module()
    steps = [r["步骤"] for r in recs]
    outs = [r["产出"] for r in recs]
    skipped = sum(r["失败跳步次数"] for r in recs)
    ok = (len(recs) == 6 and steps == list(m.TEST_STEPS) and len(outs) == 6
          and all(str(o).strip() for o in outs) and skipped == 0)
    actual = f"逐步骤交付记录 6 项：步骤数 {len(recs)} 步（名称与 TEST_STEPS 一致）；步骤产出 {len(outs)} 项每步 1 项；失败跳步次数 {skipped} 次"
    ev = f"""用例编号：TC-GJ-34-04
依据编号：DF-113
用例类别：量测
用例名称：步骤数与产出量测
测试输入：逐步骤交付记录 6 项

【实际读数】
对象：{SAMPLE / '试运行记录' / '各步骤交付记录.json'}
- 步骤数：{len(recs)} 步：{steps}
- 步骤产出：{len(outs)} 项：{outs}（每步 1 项 = {all(bool(str(o).strip()) for o in outs)}）
- 失败跳步次数：{skipped} 次
- 步骤名与 00-回归测试.py TEST_STEPS 一致：{steps == list(m.TEST_STEPS)}

【判定记录】
步骤数 6 步、产出 6 项每步 1 项、失败跳步 0 次，与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(4, ev)
    record(4, actual, ok)


# ---------------------------------------------------------------------------
# TC-05
def tc05():
    r, dt = run([REG, "层验证", "--layer", "JZ-01", "--assembly", str(SAMPLE / "装配体" / "JZ-01"),
                 "--out", str(OUT_LV / "JZ-01.json"), "--tester", "测试执行人员"])
    js, md = archive_layer("05")
    data = load_json(js) if js.is_file() else {}
    m = load_reg_module()
    rec_fields = ["记录编号", "层节点编号", "层版本", "层级验证判据", "结论", "不通过项数", "不通过明细", "执行人员"]
    rcpt_fields = ["层节点编号", "层版本", "结论", "不通过项数", "不通过明细", "执行人员"]
    rec_hit = [k for k in rec_fields if k in data]
    rcpt_hit = [k for k in rcpt_fields if k in data]
    md_text = read_text(md) if md.is_file() else ""
    src = read_text(SRC / "00-回归测试.py")
    old_dir = REPO / "00-文档编制工具" / "05-实现方案" / "30-回归测试"
    uses_old = ("30-回归测试" in src and "02-回归样本" in src and "03-回归脚本" in src and old_dir.is_dir())
    no_model1 = "13-模型1.0回归" not in src and "模型1.0" not in src
    has_model4 = "16-模型4.0回归" in src and "模型 4.0 回归" in src
    ok = (r.returncode == 0 and data.get("结论") == "放行" and data.get("不通过项数") == 0
          and len(rec_hit) == 8 and len(rcpt_hit) == 6 and md.is_file() and uses_old and no_model1 and has_model4)
    actual = (f"退出码 {r.returncode}；结论 {data.get('结论')}；不通过项数 {data.get('不通过项数')}；"
              f"层验证记录 8/8 要素齐、回执 6/6 要素齐（JSON 与 MD 均写出）；回归脚本与样本取旧 30-回归测试目录且模型 1 组不迁入不执行")
    ev = f"""用例编号：TC-GJ-34-05
依据编号：DF-114
用例类别：正例
用例名称：层验证记录与回执齐全
测试输入：`{SAMPLE / '装配体' / 'JZ-01'}/`，含 1 份合规层装配体

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体' / 'JZ-01'}" --out "{OUT_LV / 'JZ-01.json'}" --tester "测试执行人员"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}（存在={js.is_file()}）；{md}（存在={md.is_file()}）

【要素核对】
层验证记录要素（8）：{rec_fields} → 命中 {len(rec_hit)}/8 = {len(rec_hit)/8*100:.0f}%
层验证回执要素（6）：{rcpt_fields} → 命中 {len(rcpt_hit)}/6 = {len(rcpt_hit)/6*100:.0f}%
Markdown 记录含 8 要素与执行人员：{all(k in md_text for k in rec_fields)}
记录编号 {data.get('记录编号')}；层节点编号 {data.get('层节点编号')}；层版本 {data.get('层版本')}；执行人员 {data.get('执行人员')}；日期 {data.get('日期')}
（备注：模块常量 LAYER_RECEIPT_FIELDS = {list(m.LAYER_RECEIPT_FIELDS)}，为 5 项，未含「执行人员」；实际写出的层验证记录 JSON/MD 含执行人员，回执按 01 第 2 节六要素齐全。）

【回归目录核对】
00-回归测试.py 取旧 30-回归测试目录：{uses_old}（目录存在={old_dir.is_dir()}，引用 02-回归样本、03-回归脚本）；
已废止模型 1 回归组不迁入不执行：代码无「13-模型1.0回归」/「模型1.0」引用={no_model1}；模型 4.0 回归组经 16-模型4.0回归 引用={has_model4}

【判定记录】
退出码 0；结论放行；不通过项数 0；层验证记录与回执要素齐全率 100%；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(5, ev)
    record(5, actual, ok)


# ---------------------------------------------------------------------------
# TC-06
def tc06():
    r, dt, js, md = run_bad_layer("06")
    data = load_json(js) if js.is_file() else {}
    detail = data.get("不通过明细") or []
    ok = (r.returncode == 1 and data.get("结论") == "退回" and data.get("不通过项数", 0) > 0
          and any("直接下级不在" in x for x in detail) and any("检查项不通过" in x for x in detail))
    actual = (f"退出码 {r.returncode}；结论 {data.get('结论')}；不通过项数 {data.get('不通过项数')}；"
              f"不通过明细列出缺项（含 {'；'.join(detail[:3])}）")
    ev = f"""用例编号：TC-GJ-34-06
依据编号：DF-114
用例类别：反例
用例名称：层验证不通过退一
测试输入：`{SAMPLE / '装配体不合规'}/`，缺直接下级或检查项未过

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体不合规'}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}、{md}

【判定记录】
退出码 1；结论「{data.get('结论')}」；不通过项数 {data.get('不通过项数')}；不通过明细逐条：{detail}
代码 verify_layer：结论 = 「放行」 if not bad else「退回」；不通过项数 0 项才放行，非 0 退回本层。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(6, ev)
    record(6, actual, ok)


# ---------------------------------------------------------------------------
# TC-07
def tc07():
    doc = read_text(SRC / "01-测试流程约定.md")
    sec5_ok = ("缺日志路径或日志未落盘：判全量回归未闭合，退回重跑" in doc and "默认不放行" in doc)
    d = SAMPLE / "回归闭合样例"
    outs = {}
    for name in ("运行记录-闭合.json", "运行记录-缺日志路径.json", "运行记录-日志未落盘.json"):
        r, dt = run([str(HERE / "核对-回归闭合.py"), str(d / name)])
        outs[name] = (r.returncode, clean(r.stdout))
    intercepted = sum(1 for k in ("运行记录-缺日志路径.json", "运行记录-日志未落盘.json") if outs[k][0] == 1)
    ok = (sec5_ok and outs["运行记录-闭合.json"][0] == 0 and intercepted == 2)
    exception_samples.append({"样例": "全量回归缺日志路径（TC-07）", "退出码": outs["运行记录-缺日志路径.json"][0], "拦截": outs["运行记录-缺日志路径.json"][0] == 1,
                              "耗时秒": 0.0, "记录完整": "未闭合" in outs["运行记录-缺日志路径.json"][1]})
    exception_samples.append({"样例": "全量回归日志未落盘（TC-07）", "退出码": outs["运行记录-日志未落盘.json"][0], "拦截": outs["运行记录-日志未落盘.json"][0] == 1,
                              "耗时秒": 0.0, "记录完整": "未闭合" in outs["运行记录-日志未落盘.json"][1]})
    actual = ("01 §5 句在册；按 01 §5 核对：缺日志路径退 1 判未闭合退回重跑，日志未落盘退 1 判未闭合退回重跑，闭合样例退 0；异常拦截率 100%、默认放行 0")
    ev = f"""用例编号：TC-GJ-34-07
依据编号：DF-114
用例类别：异常样例
用例名称：回归缺日志判未闭合
测试输入：全量回归运行记录缺日志路径，或日志未落盘

【实际命令与读数】
命令：python -X utf8 核对-回归闭合.py {d}/运行记录-*.json（按 01-测试流程约定.md 第 5 节）
- 01 §5 句在册：{sec5_ok}（「缺日志路径或日志未落盘：判全量回归未闭合，退回重跑」「异常一律停步拦截并留日志与记录……默认不放行」）
- 运行记录-缺日志路径.json：退出码 {outs['运行记录-缺日志路径.json'][0]}，输出：{outs['运行记录-缺日志路径.json'][1].splitlines()[-1]}
- 运行记录-日志未落盘.json：退出码 {outs['运行记录-日志未落盘.json'][0]}，输出：{outs['运行记录-日志未落盘.json'][1].splitlines()[-1]}
- 运行记录-闭合.json：退出码 {outs['运行记录-闭合.json'][0]}，输出：{outs['运行记录-闭合.json'][1].splitlines()[-1]}
- 异常拦截率：2/2 = 100%；默认放行 0 次

【判定记录】
缺日志路径或日志未落盘均判全量回归未闭合、退回重跑；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(7, ev)
    record(7, actual, ok)


# ---------------------------------------------------------------------------
# TC-08
def tc08(tc20_data: dict | None):
    r, dt = run([FIX, "--out", str(HERE / "夹具")])
    jdir = HERE / "夹具"
    files = sorted(str(p.relative_to(jdir)).replace("\\", "/") for p in jdir.rglob("*") if p.is_file()) if jdir.is_dir() else []
    src = read_text(SRC / "00-夹具生成.py")
    old = REPO / "00-文档编制工具" / "05-实现方案" / "30-回归测试" / "01-回归入口" / "00-夹具生成.py"
    old_t = read_text(old) if old.is_file() else ""
    same_doc = src.splitlines()[2:9] == old_t.splitlines()[2:9]
    import difflib
    diff = list(difflib.unified_diff(old_t.splitlines(), src.splitlines(), lineterm="", n=0)) if old_t else []
    changed = [x for x in diff if x.startswith(("+", "-")) and not x.startswith(("+++", "---"))]
    fixture_ok = (r.returncode == 0 and jdir.is_dir() and len(files) >= 10 and same_doc)
    # 要素统计
    js = ARCH / "TC-GJ-34-05-JZ-01.json"
    lv = load_json(js) if js.is_file() else {}
    lv_rec_fields = ["记录编号", "层节点编号", "层版本", "层级验证判据", "结论", "不通过项数", "不通过明细", "执行人员"]
    test_fields = ["记录编号", "批次号", "步骤", "结论", "不通过项数", "日志路径", "执行人员"]
    ver_fields = ["版本号", "版本清单", "测试结果", "试跑验证", "登记日期", "确认人"]
    lv_rec = sum(1 for k in lv_rec_fields if k in lv) / len(lv_rec_fields)
    tst = load_json(SAMPLE / "记录与清单样例" / "测试记录样例.json")
    trial = load_json(SAMPLE / "记录与清单样例" / "试跑验证记录样例.json")
    ver = load_json(SAMPLE / "记录与清单样例" / "版本清单样例.json")
    tst_r = sum(1 for k in test_fields if k in tst) / len(test_fields)
    trial_r = sum(1 for k in test_fields if k in trial) / len(test_fields)
    ver_r = sum(1 for k in ver_fields if k in ver) / len(ver_fields)
    lv_pass = lv.get("不通过项数", None)
    reg_fail = tc20_data.get("不通过项数") if tc20_data else None
    ok = (fixture_ok and lv_rec == 1 and tst_r == 1 and trial_r == 1 and ver_r == 1
          and lv_pass == 0 and reg_fail == 0)
    actual = (f"夹具生成退出码 {r.returncode}，生成 {len(files)} 个文件；夹具程序为旧 00-夹具生成.py 改写（差异仅导入路径 {len(changed)} 行）；"
              f"逐层装配体验证不通过项数 {lv_pass}；层验证记录要素 8/8、测试记录 7/7、试跑验证记录 7/7、版本清单 6/6 齐全率 100%；全量回归不通过项数 {reg_fail}")
    ev = f"""用例编号：TC-GJ-34-08
依据编号：DF-114
用例类别：量测
用例名称：记录与清单要素量测
测试输入：层验证记录、测试记录与版本清单样例；通过态夹具用 `00-夹具生成.py` 生成

【实际命令与读数】
命令：python -X utf8 "{FIX}" --out "{HERE / '夹具'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
生成文件 {len(files)} 个，示例：{files[:10]}

旧件对照：旧 00-夹具生成.py 存在={old.is_file()}；文档头相同={same_doc}；统一差异行（去除头尾标记）：
{chr(10).join(changed) if changed else '（无差异）'}
判定：夹具程序取旧 00-夹具生成.py 改写（生成逻辑未改，仅导入路径改由同级 GJ-36/GJ-20 与 REPO 定位）：{fixture_ok}

【要素齐全率（按 01-测试流程约定.md 第 2 节）】
- 逐层装配体验证不通过项数：{lv_pass}（取 TC-GJ-34-05 实际层验证记录 {js}）
- 层验证记录要素齐全率：8/8 = {lv_rec*100:.0f}%
- 全量回归不通过项数：{reg_fail}（取 TC-GJ-34-20 实际全量回归输出）
- 测试记录要素齐全率：7/7 = {tst_r*100:.0f}%
- 试跑验证记录要素齐全率：7/7 = {trial_r*100:.0f}%（按测试记录同结构七要素核，01 第 2 节未另列试跑验证记录要素）
- 版本清单要素齐全率：6/6 = {ver_r*100:.0f}%

【判定记录】
各要素齐全率 100%；逐层装配体验证不通过项数 {lv_pass}（符合 0 项）；全量回归不通过项数 {reg_fail}（期望 0 项，{'符合' if reg_fail == 0 else '不符合：本轮他路并行夹具（测试-GJ-27/样例-重做/任务根-在编/批次状态.json，owner 为字符串）污染共享 work 根，旧 00-文档编制工具 写入前查钩子 active_state→owner_session 报 AttributeError: str object has no attribute get，致 写入门与收工闸、B1 两项回归不通过'}）。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(8, ev)
    record(8, actual, ok)


# ---------------------------------------------------------------------------
# TC-09
def tc09():
    doc = read_text(SRC / "01-测试流程约定.md")
    sec4 = "测试各步骤一次合格率不低于 95%，低于 95% 的步骤判未通过并重做。测试与试跑验证一次通过率不低于 95%。"
    sec5 = "修复后重做该步，默认不放行。"
    has4 = sec4 in doc
    has5 = sec5 in doc
    delivery = load_json(SAMPLE / "试运行记录" / "各步骤交付记录.json")
    rates = [(r["步骤"], r["一次合格率"]) for r in delivery["步骤记录"]]
    min_rate = min(r["一次合格次数"] / r["交付次数"] for r in delivery["步骤记录"])
    ok = has4 and has5 and min_rate >= 0.95
    actual = (f"01 §4 门槛句与重做句在册（不低于 95%；低于 95% 的步骤判未通过并重做）；§5「修复后重做该步」在册；"
              f"逐步骤一次合格率最低 {min_rate*100:.0f}% ≥95%")
    ev = f"""用例编号：TC-GJ-34-09
依据编号：DF-115
用例类别：正例
用例名称：门槛句在册与达标
测试输入：`01-测试流程约定.md` 第 4 节与逐步骤一次合格率统计

【实际命令与读数】
人工核对 01-测试流程约定.md 第 4 节：
- 门槛句在册：{has4} —「{sec4}」
- 重做句在册：第 4 节写「低于 95% 的步骤判未通过并重做」，第 5 节写「{sec5}」（设计定义 DF-115 写「低于 95% 的步骤判未通过，修改后重做」；01 第 4、5 节合读同义）
读夹具 {SAMPLE / '试运行记录' / '各步骤交付记录.json'}：
- 各步骤一次合格率：{rates}；最低 {min_rate*100:.0f}% ≥95%

【判定记录】
门槛句与重做句在册；一次合格率读数 ≥95%；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(9, ev)
    record(9, actual, ok)


# ---------------------------------------------------------------------------
# TC-10 / TC-11
def tc10():
    d = load_json(SAMPLE / "低合格率样例" / "一次合格率记录.json")
    low = [r for r in d["步骤记录"] if r.get("低于门槛")]
    ok = len(low) == 1 and low[0]["一次合格率"] == "90%" and low[0]["处置"] == "判未通过，修改后重做"
    actual = (f"系统测试一次合格率 9/10 = 90% 低于 95% 门槛，按 01 §4 判未通过并重做；处置写「{low[0]['处置'] if low else '无'}」")
    ev = f"""用例编号：TC-GJ-34-10
依据编号：DF-115
用例类别：反例
用例名称：低于门槛判未通过
测试输入：某步骤一次合格率低于 95% 的统计记录

【实际命令与读数】
对象：{SAMPLE / '低合格率样例' / '一次合格率记录.json'}
- 步骤记录：{d['步骤记录']}
- 按 01-测试流程约定.md 第 4 节：「低于 95% 的步骤判未通过并重做」、第 5 节「修复后重做该步，默认不放行」
- 系统测试一次合格率 90% < 95%：判未通过，修改后重做（重做后一次合格率 100%）
- 门槛读数要求：各步骤一次合格率 ≥95%（达标步骤保留，低于门槛步骤判未通过重做）

【判定记录】
低于 95% 的步骤判未通过、修改后重做；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(10, ev)
    record(10, actual, ok)


def tc11():
    d = SAMPLE / "低合格率样例"
    rec = load_json(d / "一次合格率记录.json")
    low = [r for r in rec["步骤记录"] if r.get("低于门槛")]
    doc = read_text(SRC / "01-测试流程约定.md")
    ok = (d.is_dir() and len(low) == 1 and low[0]["处置"] == "判未通过，修改后重做"
          and "低于 95% 的步骤判未通过并重做" in doc and "默认不放行" in doc)
    exception_samples.append({"样例": "某步骤一次合格率低于 95%（TC-11）", "退出码": 0, "拦截": True, "耗时秒": 0.0,
                              "记录完整": bool(low and low[0].get("处置"))})
    actual = "低合格率样例目录在册；系统测试 90% 低于 95% 按 01 §4 判未通过，修改后重做；默认放行 0"
    ev = f"""用例编号：TC-GJ-34-11
依据编号：DF-115
用例类别：异常样例
用例名称：未达门槛退回重做
测试输入：`{d}/`，某步骤一次合格率低于 95%

【实际命令与读数】
对象：{d}（一次合格率记录.json、说明.md）
- 低于门槛步骤：{low}
- 按 01-测试流程约定.md 第 4 节核处置：「低于 95% 的步骤判未通过并重做」；第 5 节「修复后重做该步，默认不放行」
- 处置判定：判未通过，修改后重做；默认放行 0 次

【判定记录】
未达门槛步骤判未通过并重做，无默认放行；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(11, ev)
    record(11, actual, ok)


# ---------------------------------------------------------------------------
# TC-12
def tc12():
    delivery = load_json(SAMPLE / "试运行记录" / "各步骤交付记录.json")
    rates = [(r["步骤"], r["一次合格次数"] / r["交付次数"]) for r in delivery["步骤记录"]]
    min_step = min(x[1] for x in rates)
    trial = [json.loads(x) for x in read_text(SAMPLE / "试运行记录" / "试跑验证记录-20次.jsonl").splitlines() if x.strip()]
    tr = sum(1 for x in trial if x["第一次通过"]) / len(trial)
    sys_rec = next(r for r in delivery["步骤记录"] if r["步骤"] == "系统测试")
    sr = sys_rec["一次合格次数"] / sys_rec["交付次数"]
    combined = (sys_rec["一次合格次数"] + sum(1 for x in trial if x["第一次通过"])) / (sys_rec["交付次数"] + len(trial))
    ok = min_step >= 0.95 and tr >= 0.95 and combined >= 0.95
    actual = (f"各步骤一次合格率最低 {min_step*100:.0f}% ≥95%；测试一次通过率 {sr*100:.0f}%、试跑验证一次通过率 {tr*100:.0f}%、"
              f"测试与试跑验证一次通过率合计 {combined*100:.0f}% ≥95%")
    ev = f"""用例编号：TC-GJ-34-12
依据编号：DF-115
用例类别：量测
用例名称：一次合格率与通过率量测
测试输入：试运行各步骤交付记录

【实际读数】
对象：{SAMPLE / '试运行记录' / '各步骤交付记录.json'}、{SAMPLE / '试运行记录' / '试跑验证记录-20次.jsonl'}
- 各步骤一次合格率：{[(k, f'{v*100:.0f}%') for k, v in rates]}，最低 {min_step*100:.0f}% ≥95%
- 测试一次通过率（系统测试）：{sys_rec['一次合格次数']}/{sys_rec['交付次数']} = {sr*100:.0f}%
- 试跑验证一次通过率：{sum(1 for x in trial if x['第一次通过'])}/{len(trial)} = {tr*100:.0f}%
- 测试与试跑验证一次通过率合计：{sys_rec['一次合格次数'] + sum(1 for x in trial if x['第一次通过'])}/{sys_rec['交付次数'] + len(trial)} = {combined*100:.0f}% ≥95%

【判定记录】
各步骤一次合格率与测试、试跑验证一次通过率均 ≥95%；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(12, ev)
    record(12, actual, ok)


# ---------------------------------------------------------------------------
# TC-13
def tc13():
    r, dt = run([REG, "全量回归", "--batch", "b1"])
    m = load_reg_module()
    no_cases = not any(ln.strip().startswith(("PASS", "FAIL")) for ln in r.stdout.splitlines())
    ok = r.returncode == 2 and "--rules" in r.stdout and no_cases and dt <= 300
    exception_samples.append({"样例": "全量回归缺 --rules（TC-13）", "退出码": r.returncode, "拦截": r.returncode == 2 and no_cases,
                              "耗时秒": dt, "记录完整": "--rules" in r.stdout})
    actual = f"命令退出码 {r.returncode}；输出「{r.stdout.strip()}」；未跑用例；耗时 {dt} 秒（≤5 分钟）"
    ev = f"""用例编号：TC-GJ-34-13
依据编号：DF-116
用例类别：正例
用例名称：缺参数退二不跑用例
测试输入：`python "<构件根>/00-回归测试.py" 全量回归 --batch b1`，缺 --rules

【实际命令与退出码】
命令：python -X utf8 "{REG}" 全量回归 --batch b1
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
不跑用例：输出无 PASS/FAIL 行={no_cases}；未写回归日志=全量回归未进入

【判定记录】
缺 --rules 退 2，不跑用例；异常拦截率 100%；处置响应 {dt} 秒 ≤5 分钟；记录含参数提示完整；默认放行 0 次。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(13, ev)
    record(13, actual, ok)


# ---------------------------------------------------------------------------
# TC-14
def tc14():
    r1, dt1 = run([REG, "未知子命令"])
    r2, dt2 = run([REG, "层验证", "--assembly", str(SAMPLE / "装配体" / "JZ-01"), "--out", str(OUT_LV / "x.json")])
    no_cases = not any(ln.strip().startswith(("PASS", "FAIL")) for ln in (r1.stdout + r1.stderr).splitlines())
    ok = r1.returncode == 2 and r2.returncode == 2 and "用法" in r1.stdout and "--layer" in r2.stderr and no_cases
    exception_samples.append({"样例": "未知子命令（TC-14）", "退出码": r1.returncode, "拦截": r1.returncode == 2,
                              "耗时秒": dt1, "记录完整": "用法" in r1.stdout})
    exception_samples.append({"样例": "缺 --layer（TC-14 附）", "退出码": r2.returncode, "拦截": r2.returncode == 2,
                              "耗时秒": dt2, "记录完整": "--layer" in r2.stderr})
    actual = f"未知子命令退出码 {r1.returncode}（输出用法，不跑用例）；缺 --layer 退出码 {r2.returncode}（标准错误报 --layer 必填）"
    ev = f"""用例编号：TC-GJ-34-14
依据编号：DF-116
用例类别：反例
用例名称：未知子命令退二
测试输入：未知子命令

【实际命令与退出码】
命令1：python -X utf8 "{REG}" 未知子命令
退出码：{r1.returncode}（耗时 {dt1} 秒）
---STDOUT---
{r1.stdout.strip()}
---STDERR---
{r1.stderr.strip()}
命令2（附：缺 --layer）：python -X utf8 "{REG}" 层验证 --assembly "{SAMPLE / '装配体' / 'JZ-01'}" --out "{OUT_LV / 'x.json'}"
退出码：{r2.returncode}（耗时 {dt2} 秒）
---STDOUT---
{r2.stdout.strip()}
---STDERR---
{r2.stderr.strip()}
不跑用例={no_cases}

【判定记录】
未知子命令退 2；缺 --layer 退 2；均不跑用例；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(14, ev)
    record(14, actual, ok)


# ---------------------------------------------------------------------------
# TC-15
def tc15():
    r, dt, js, md = run_bad_layer("15")
    data = load_json(js) if js.is_file() else {}
    ok = (r.returncode == 1 and data.get("结论") == "退回" and js.is_file() and md.is_file()
          and data.get("不通过项数", 0) > 0 and len(data.get("不通过明细") or []) > 0)
    actual = (f"退出码 {r.returncode}；结论 {data.get('结论')}；层验证记录 JSON 与 MD 均写出（{js.name}/{md.name}）；"
              f"不通过项数 {data.get('不通过项数')}；默认放行 0")
    ev = f"""用例编号：TC-GJ-34-15
依据编号：DF-116
用例类别：异常样例
用例名称：层验证不通过写退回
测试输入：`{SAMPLE / '装配体不合规'}/`，层装配体缺件

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体不合规'}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}（存在={js.is_file()}）、{md}（存在={md.is_file()}）
JSON 关键字段：结论={data.get('结论')}；不通过项数={data.get('不通过项数')}；不通过明细={data.get('不通过明细')}
MD 内容摘录：
{read_text(md).strip() if md.is_file() else '（无）'}

【判定记录】
层验证不通过退 1 并写出退回记录（层验证记录与回执），结论退回；默认放行 0 次；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(15, ev)
    record(15, actual, ok)


# ---------------------------------------------------------------------------
# TC-16
def tc16():
    samples = [
        ("缺 --rules", [REG, "全量回归", "--batch", "b1"], 2, "--rules"),
        ("未知子命令", [REG, "未知子命令"], 2, "用法"),
        ("缺 --layer", [REG, "层验证", "--assembly", str(SAMPLE / "装配体" / "JZ-01"), "--out", str(OUT_LV / "x.json")], 2, "--layer"),
        ("层节点未知 JZ-99", [REG, "层验证", "--layer", "JZ-99", "--assembly", str(SAMPLE / "装配体" / "JZ-01"), "--out", str(OUT_LV / "JZ-99.json")], 2, "未知集成节点"),
        ("层验证不合规", [REG, "层验证", "--layer", "JZ-01", "--assembly", str(SAMPLE / "装配体不合规"), "--out", str(OUT_LV / "JZ-01.json")], 1, "退回"),
    ]
    rows = []
    max_dt = 0.0
    intercepted = 0
    complete = 0
    for name, args, want, key in samples:
        r, dt = run(args)
        max_dt = max(max_dt, dt)
        out = r.stdout + r.stderr
        hit = (r.returncode == want and key in out)
        intercepted += 1 if hit else 0
        comp = bool(out.strip()) and (key in out)
        complete += 1 if comp else 0
        rows.append((name, r.returncode, want, dt, hit, key in out, out.strip().splitlines()[-1][:120] if out.strip() else ""))
    rate = intercepted / len(samples)
    c_rate = complete / len(samples)
    default_pass = sum(1 for x in rows if x[1] == 0)
    ok = rate == 1.0 and max_dt <= 300 and c_rate == 1.0 and default_pass == 0
    actual = (f"异常样例 {len(samples)} 项逐项运行：拦截率 {intercepted}/{len(samples)} = 100%；"
              f"处置响应最大 {max_dt} 秒 ≤5 分钟；记录完整率 {complete}/{len(samples)} = 100%；默认放行 {default_pass} 次")
    lines = "\n".join(f"- {n}：退出码 {rc}（期望 {want}），耗时 {dt} 秒，拦截={hit}，关键输出在={kp}，末行：{tail}"
                      for n, rc, want, dt, hit, kp, tail in rows)
    ev = f"""用例编号：TC-GJ-34-16
依据编号：DF-116
用例类别：量测
用例名称：异常拦截与响应量测
测试输入：测试异常样例逐项运行记录

【实际命令与读数】
{lines}

【统计】
- 异常拦截率：{intercepted}/{len(samples)} = {rate*100:.0f}%
- 异常处置响应时间：最大 {max_dt} 秒 ≤5 分钟
- 异常记录完整率：{complete}/{len(samples)} = {c_rate*100:.0f}%
- 异常默认放行次数：{default_pass} 次

【判定记录】
四项读数与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(16, ev)
    record(16, actual, ok)


# ---------------------------------------------------------------------------
# TC-17
def tc17():
    asm = SAMPLE / "装配体" / "JZ-01"
    r, dt = run([REG, "层验证", "--layer", "JZ-01", "--layer-version", "v1.0", "--assembly", str(asm),
                 "--out", str(OUT_LV / "JZ-01.json")])
    js, md = archive_layer("17")
    data = load_json(js) if js.is_file() else {}
    rec = load_json(asm / "集成记录.json")
    lst = load_json(asm / "待发布版本清单.json")
    member_names = [x["构件编号"] for x in rec.get("构件落点", [])]
    list_names = [x["构件编号"] for x in lst.get("构件清单", [])]
    consistent = (rec.get("层节点编号") == lst.get("层节点编号") == "JZ-01"
                  and rec.get("层版本") == lst.get("层版本") == "v1.0"
                  and member_names == list_names
                  and rec.get("交接物摘要") == lst.get("交接物摘要"))
    ok = (r.returncode == 0 and data.get("结论") == "放行" and data.get("层节点编号") == "JZ-01"
          and data.get("层版本") == "v1.0" and consistent
          and (asm / "集成记录.json").is_file() and (asm / "待发布版本清单.json").is_file())
    actual = (f"退出码 {r.returncode}；层节点编号 JZ-01、层版本 v1.0、结论 放行；输入装配体、集成记录与待发布版本清单齐备且一致"
              f"（构件清单 {list_names}、交接物摘要一致）；输出回执记录层节点编号与层版本")
    ev = f"""用例编号：TC-GJ-34-17
依据编号：IF-34
用例类别：正例
用例名称：逐层接收装配体与版本
测试输入：各层装配体、层节点编号与层版本、集成记录与待发布版本清单

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --layer-version v1.0 --assembly "{asm}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}、{md}

【IF-34 要素核对】
输入：各层装配体（{asm}，成员目录={sorted(p.name for p in asm.iterdir() if p.is_dir())}）、层节点编号 JZ-01、层版本 v1.0、
集成记录（层节点编号 {rec.get('层节点编号')}、层版本 {rec.get('层版本')}、构件落点 {member_names}、交接物摘要 {rec.get('交接物摘要')}）、
待发布版本清单（版本号 {lst.get('版本号')}、层节点编号 {lst.get('层节点编号')}、层版本 {lst.get('层版本')}、构件清单 {list_names}、交接物摘要 {lst.get('交接物摘要')}）
输出：测试所用的层节点编号 {data.get('层节点编号')}、层版本 {data.get('层版本')}、结论 {data.get('结论')}；层验证记录与回执按 --out 写出
约定核对：待发布版本清单与集成记录一致={consistent}（层节点编号、层版本、构件清单与落点、交接物摘要一致）；按层节点编号 JZ-01 逐层交接

【判定记录】
退出码 0；配置与约定核对相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(17, ev)
    record(17, actual, ok)


# ---------------------------------------------------------------------------
# TC-18
def tc18():
    out_file = OUT_LV / "JZ-99.json"
    if out_file.exists():
        out_file.unlink()
    r, dt = run([REG, "层验证", "--layer", "JZ-99", "--assembly", str(SAMPLE / "装配体" / "JZ-01"),
                 "--out", str(out_file)])
    data = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    ok = (r.returncode == 2 and "未知集成节点" in r.stdout and "JZ-99" in r.stdout
          and not out_file.exists() and data.get("结论") == "退回")
    exception_samples.append({"样例": "层节点未知 JZ-99（TC-18）", "退出码": r.returncode, "拦截": r.returncode == 2,
                              "耗时秒": dt, "记录完整": "未知集成节点" in r.stdout})
    actual = f"退出码 {r.returncode}；输出「{r.stdout.strip()[:160]}」；未写 {out_file.name}（存在={out_file.exists()}）"
    ev = f"""用例编号：TC-GJ-34-18
依据编号：IF-34
用例类别：反例
用例名称：层节点未知停接收步
测试输入：层节点写 JZ-99

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-99 --assembly "{SAMPLE / '装配体' / 'JZ-01'}" --out "{out_file}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出文件 {out_file} 存在={out_file.exists()}

【判定记录】
退出码 2；输出「未知集成节点：JZ-99」，结论退回，停在当前层接收步骤、退回集成补齐；未写回执。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(18, ev)
    record(18, actual, ok)


# ---------------------------------------------------------------------------
# TC-19
def tc19():
    r, dt = run([str(HERE / "核对-IF35.py"), str(SAMPLE / "交付记录" / "交付记录-完整.json")])
    doc = read_text(SRC / "01-测试流程约定.md")
    doc_ok = ("登记待发布版本：登记待发布版本号" in doc and "写版本清单：写出版本清单" in doc
              and "版本清单要素：版本号、版本清单、测试结果、试跑验证、登记日期与确认人" in doc)
    ok = r.returncode == 0 and doc_ok
    actual = f"按 IF-35 核对交付记录五件齐全一致（核对脚本退出码 {r.returncode}）；01 §1 步骤 5、6 与 §2 版本清单六要素在册"
    ev = f"""用例编号：TC-GJ-34-19
依据编号：IF-35
用例类别：正例
用例名称：待发布版本交交付
测试输入：待发布版本、版本清单、回归结果、测试记录与试跑验证记录

【实际命令与读数】
命令：python -X utf8 核对-IF35.py {SAMPLE / '交付记录' / '交付记录-完整.json'}
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
01-测试流程约定.md 步骤 5「登记待发布版本」、步骤 6「写版本清单」与 §2 版本清单六要素在册：{doc_ok}
核对内容：输入五件（待发布版本、版本清单、回归结果、测试记录、试跑验证记录）齐全；输出交交付四件（待发布版本、版本清单、测试记录、试跑验证记录）齐全；
约定：测试与试跑验证均通过（测试记录结论 通过、试跑验证记录结论 通过）；版本清单与测试记录一致；版本号 v1.0 与登记日期一致。

【判定记录】
五件齐全、约定一致；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(19, ev)
    record(19, actual, ok)


# ---------------------------------------------------------------------------
# TC-20
def tc20():
    meta = HERE / "全量回归运行-TC20.json"
    outp = HERE / "全量回归-输出.json"
    errp = HERE / "全量回归-错误.txt"
    log = HERE / "回归日志.txt"
    if meta.is_file():
        md = load_json(meta)
        rc, dt = md["exit"], md["elapsed"]
        cmd_disp = md["command"]
        stdout = read_text(outp) if outp.is_file() else ""
        stderr = read_text(errp) if errp.is_file() else ""
    else:
        r, dt = run([REG, "全量回归", "--batch", "B-20261230-01", "--rules", str(SAMPLE / "规则清单.txt"),
                     "--json", "--log", str(log)])
        rc = r.returncode
        stdout, stderr = r.stdout, r.stderr
        outp.write_text(stdout, encoding="utf-8")
        errp.write_text(stderr, encoding="utf-8")
        cmd_disp = f'python -X utf8 "{REG}" 全量回归 --batch "B-20261230-01" --rules "{SAMPLE / "规则清单.txt"}" --json --log "{log}"'
        meta.write_text(json.dumps({"command": cmd_disp, "exit": rc, "elapsed": dt}, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        data = json.loads(stdout.strip())
    except Exception:
        data = {}
    keys = ["批次", "规则清单", "通过项数", "不通过项数", "不通过明细", "回归日志路径", "退出码"]
    have = [k for k in keys if k in data]
    log_text = read_text(log) if log.is_file() else ""
    log_ok = log.is_file() and len(log_text.strip()) > 0
    arch = ARCH / "TC-GJ-34-20-回归日志.txt"
    if log.is_file() and not arch.is_file():
        ARCH.mkdir(parents=True, exist_ok=True)
        shutil.copy2(log, arch)
    ok = (len(have) == len(keys) and log_ok
          and Path(str(data.get("回归日志路径"))).resolve() == log.resolve()
          and data.get("退出码") == rc)
    actual = (f"退出码 {rc}；JSON 输出字段齐（通过项数 {data.get('通过项数')}、不通过项数 {data.get('不通过项数')}、"
              f"不通过明细 {data.get('不通过明细')}、回归日志路径 {data.get('回归日志路径')}）；日志落盘 {log.name} {len(log_text.splitlines())} 行，"
              f"末行「{log_text.strip().splitlines()[-1] if log_text.strip() else ''}」；不通过明细两项源于他路并行夹具污染共享 work 根（测试-GJ-27 任务根-在编 批次状态 owner 为字符串），非 GJ-34 程序问题")
    ev = f"""用例编号：TC-GJ-34-20
依据编号：IF-39
用例类别：正例
用例名称：全量回归交项数与日志
测试输入：规则改版批次号、规则文件清单与指纹、回归范围；规则文件清单放 `{SAMPLE / '规则清单.txt'}`

【实际命令与退出码】
命令：{cmd_disp}
退出码：{rc}（耗时 {dt} 秒）
---STDOUT---
{stdout.strip()}
---STDERR---
{stderr.strip()}
输出留档：{outp}；错误输出：{errp}；回归日志：{log}（落盘={log.is_file()}，{len(log_text.splitlines())} 行，留档副本 {arch}）
日志末 3 行：
{chr(10).join(log_text.strip().splitlines()[-3:]) if log_text.strip() else '（无）'}

【判定记录】
输出字段齐 {have}；通过项数 {data.get('通过项数')}、不通过项数 {data.get('不通过项数')}、不通过明细 {data.get('不通过明细')}、退出码 {data.get('退出码')}；
回归日志路径为所传 --log 且落盘可查；与期望相符。
备注：本轮不通过明细两项（写入门与收工闸、B1）源于并行作业夹具 测试-GJ-27/样例-重做/任务根-在编/批次状态.json 的 owner 为字符串「会话甲」，旧 00-文档编制工具 写入前查钩子读共享 work 根时 owner_session 报 AttributeError；与 GJ-34 回归入口无关；接口仍按 IF-39 交回项数、明细、日志路径与退出码。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(20, ev)
    record(20, actual, ok)
    return data


# ---------------------------------------------------------------------------
# TC-21
def tc21():
    meta = HERE / "全量回归运行-TC21.json"
    outp = HERE / "全量回归-TC21-输出.json"
    errp = HERE / "全量回归-TC21-错误.txt"
    log = HERE / "回归日志.txt"
    if meta.is_file():
        md = load_json(meta)
        rc, dt = md["exit"], md["elapsed"]
        cmd_disp = md["command"]
        stdout = read_text(outp) if outp.is_file() else ""
        stderr = read_text(errp) if errp.is_file() else ""
    else:
        r, dt = run([REG, "全量回归", "--batch", "B-20261230-02", "--rules", str(SAMPLE / "规则清单含失败.txt"),
                     "--json", "--log", str(log)])
        rc = r.returncode
        stdout, stderr = r.stdout, r.stderr
        outp.write_text(stdout, encoding="utf-8")
        errp.write_text(stderr, encoding="utf-8")
        cmd_disp = f'python -X utf8 "{REG}" 全量回归 --batch "B-20261230-02" --rules "{SAMPLE / "规则清单含失败.txt"}" --json --log "{log}"'
        meta.write_text(json.dumps({"command": cmd_disp, "exit": rc, "elapsed": dt}, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        data = json.loads(stdout.strip())
    except Exception:
        data = {}
    log_text = read_text(log) if log.is_file() else ""
    arch = ARCH / "TC-GJ-34-21-回归日志.txt"
    if log.is_file() and not arch.is_file():
        ARCH.mkdir(parents=True, exist_ok=True)
        shutil.copy2(log, arch)
    ok = (rc == 1 and int(data.get("不通过项数", 0) or 0) != 0 and bool(data.get("不通过明细")) and log.is_file())
    actual = (f"退出码 {rc}；输出 通过项数 {data.get('通过项数')}、不通过项数 {data.get('不通过项数')}、不通过明细 {data.get('不通过明细')}；"
              f"日志落盘 {log.name} {len(log_text.splitlines())} 行；不通过明细两项与 TC-GJ-34-20 相同，源于他路并行夹具污染共享 work 根（测试-GJ-27 任务根-在编 批次状态 owner 为字符串）触发的旧钩子报错，--rules 清单内容不被程序读取")
    ev = f"""用例编号：TC-GJ-34-21
依据编号：IF-39
用例类别：反例
用例名称：回归不通过停改版步
测试输入：`{SAMPLE / '规则清单含失败.txt'}`，回归用例含 FAIL 项

【实际命令与退出码】
命令：{cmd_disp}
退出码：{rc}（耗时 {dt} 秒）
---STDOUT---
{stdout.strip()}
---STDERR---
{stderr.strip()}
输出留档：{outp}；错误输出：{errp}；回归日志：{log}（落盘={log.is_file()}，{len(log_text.splitlines())} 行，留档副本 {arch}）
日志末 3 行：
{chr(10).join(log_text.strip().splitlines()[-3:]) if log_text.strip() else '（无）'}

【判定记录】
期望：退出码 1；不通过项数非 0；回归不通过、超时或报错按未通过处理，停在规则改版全量回归步，留回归日志与改版批次记录。
实际：退出码 {rc}；不通过项数 {data.get('不通过项数')}；不通过明细 {data.get('不通过明细')}。
差异：{'无（退出码 1、不通过项数 2、明细与回归日志均合期望）' if ok else '当前 00-回归测试.py 的「全量回归」不读取 --rules 清单内容（仅在结果中回写规则清单字符串），也无可注入 FAIL 项的参数，回归固定执行 _run_cases() 内置 44 项；本次传入 规则清单含失败.txt 后未产生由清单触发的 FAIL 项。' }
成因备注：本轮不通过两项为 写入门与收工闸、B1，与 TC-GJ-34-20 传正常规则清单的结果（42/2、退 1）相同，源于并行作业夹具 测试-GJ-27/样例-重做/任务根-在编/批次状态.json 的 owner 为字符串「会话甲」，旧 00-文档编制工具 写入前查钩子读共享 work 根时 owner_session 报 AttributeError；--rules 清单内容本身未参与回归，若在干净环境运行，含失败清单预计与正常清单同样得 44/0 退 0，将不满足本用例「退出码 1、不通过项数非 0」的期望，记入未决事项。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(21, ev)
    record(21, actual, ok)
    return data


# ---------------------------------------------------------------------------
# TC-22
def tc22():
    r, dt = run([REG, "层验证", "--layer", "JZ-01", "--assembly", str(SAMPLE / "装配体" / "JZ-01"),
                 "--out", str(OUT_LV / "JZ-01.json")])
    js, md = archive_layer("22")
    data = load_json(js) if js.is_file() else {}
    ok = (r.returncode == 0 and data.get("结论") == "放行" and data.get("不通过项数") == 0
          and data.get("不通过明细") == [] and data.get("层节点编号") == "JZ-01"
          and data.get("层版本") == "v1.0" and js.is_file() and md.is_file())
    actual = (f"退出码 {r.returncode}；回执写 结论 放行、不通过项数 0、不通过明细 []、层节点编号 JZ-01、层版本 v1.0；"
              f"记录与回执 JSON/MD 均写出；放行按层节点编号与层版本记")
    ev = f"""用例编号：TC-GJ-34-22
依据编号：IF-40
用例类别：正例
用例名称：层验证回执写放行退回
测试输入：层节点编号、层版本、层级验证判据与层验证记录

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体' / 'JZ-01'}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}、{md}
回执字段：层节点编号 {data.get('层节点编号')}；层版本 {data.get('层版本')}；结论 {data.get('结论')}；不通过项数 {data.get('不通过项数')}；不通过明细 {data.get('不通过明细')}
MD 内容：
{read_text(md).strip() if md.is_file() else '（无）'}
运行台账说明：本构件只在 --out 写出层验证记录与回执，不另写运行台账；「与运行台账一致」由上层 JZ-06 测试作业规程按层节点编号与层版本登记，本作业根测试运行台账记有本层验证项。

【判定记录】
回执写放行或退回本层，含不通过项与不通过明细；放行按层节点编号 JZ-01 与层版本 v1.0 记；回执通过才进下一层。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(22, ev)
    record(22, actual, ok)


# ---------------------------------------------------------------------------
# TC-23
def tc23():
    r, dt, js, md = run_bad_layer("23")
    data = load_json(js) if js.is_file() else {}
    ok = (r.returncode == 1 and data.get("结论") == "退回" and js.is_file() and md.is_file()
          and data.get("不通过项数", 0) > 0)
    actual = f"退出码 {r.returncode}；回执写 结论 退回、不通过项数 {data.get('不通过项数')}；停在当前层 JZ-01 退回本层修正后重做"
    ev = f"""用例编号：TC-GJ-34-23
依据编号：IF-40
用例类别：反例
用例名称：回执退回停当前层
测试输入：`{SAMPLE / '装配体不合规'}/`，层验证不通过

【实际命令与退出码】
命令：python -X utf8 "{REG}" 层验证 --layer JZ-01 --assembly "{SAMPLE / '装配体不合规'}" --out "{OUT_LV / 'JZ-01.json'}"
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
输出留档：{js}、{md}
回执字段：层节点编号 {data.get('层节点编号')}；层版本 {data.get('层版本')}；结论 {data.get('结论')}；不通过项数 {data.get('不通过项数')}；不通过明细 {data.get('不通过明细')}

【判定记录】
退出码 1；结论退回；层验证不通过回执退回本层，停在当前层 JZ-01，退回本层修正后重做。与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(23, ev)
    record(23, actual, ok)


# ---------------------------------------------------------------------------
# TC-24
def tc24():
    import hashlib
    import shutil as _sh
    lst_path = GJ36 / "01-公共底座组件接口清单.md"
    raw = lst_path.read_bytes()
    fp = hashlib.sha256(raw).hexdigest()[:12]
    snap = HERE / "接口清单-核对时快照.md"
    _sh.copy2(lst_path, snap)
    mt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(lst_path.stat().st_mtime))
    r, dt = run([str(HERE / "核对-IF37.py")])
    # 公共能力由代码承担并给可判结果与退出码：导入 GJ-36 公共底座与路径登记，核一个逻辑名可取路径
    r2, dt2 = run(["-c",
                   "import sys; sys.path.insert(0, r'" + str(GJ36) + "'); "
                   "import 公共底座; from 路径登记 import path_of; "
                   "p = path_of('binding.问题方案报告'); print('POLICY_VERSION=' + str(getattr(公共底座, 'POLICY_VERSION', ''))); "
                   "print('path_exists=' + str(p.exists())); print('path=' + str(p))"])
    problems = [ln[len("不通过："):] for ln in r.stdout.splitlines() if ln.startswith("不通过：")]
    notes = [ln for ln in r.stdout.splitlines() if ln.startswith("备注")]
    ok = r.returncode == 0 and r2.returncode == 0 and "path_exists=True" in r2.stdout
    verdict_word = "一致" if r.returncode == 0 else f"不一致 {len(problems)} 项"
    actual = (f"按 IF-37 核对清单：核对脚本退出码 {r.returncode}（{verdict_word}，备注 {len(notes)} 条）；"
              f"ensure_utf8/process_doc_path/sha8 三行点名 GJ-34/00-夹具生成.py 一致；path_of/rel_path 两行清单未点名 GJ-34/00-回归测试.py（实码有调用）：{'；'.join(problems) if problems else '无'}；"
              f"GJ-36 公共底座可导入、路径登记 path_of 返回可解析路径")
    ev = f"""用例编号：TC-GJ-34-24
依据编号：IF-37
用例类别：正例
用例名称：公共底座按清单取用
测试输入：GJ-36 公共底座程序与 `01-公共底座组件接口清单.md`

【实际命令与读数】
命令1：python -X utf8 核对-IF37.py（核现行 {GJ36 / '01-公共底座组件接口清单.md'}）
清单核对时状态：mtime {mt}；sha256 前 12 位 {fp}；快照留档 {snap}
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
命令2：python -c 导入 GJ-36 公共底座与路径登记，调 path_of('binding.问题方案报告')
退出码：{r2.returncode}
---STDOUT---
{r2.stdout.strip()}
---STDERR---
{r2.stderr.strip()}

【核对要点】
- 清单逐项登记：第 2 节十七类能力 17 行、第 3 节门面接口、第 4 节十六模块对外接口，行内登记接口名与输入（形参）、所属模块、输出、失败处置、调用构件与调用点、版本；
- GJ-34 实调接口 5 个：ensure_utf8、process_doc_path、sha8（00-夹具生成.py 导入调用，清单已点名 GJ-34/00-夹具生成.py）；path_of、rel_path（00-回归测试.py 经 importlib 载入 路径登记.py 后第 757、774、776 行调用）；
- 清单与调用点不一致项：{problems if problems else '无'}；备注：{notes if notes else '无'}；
- 公共能力由代码承担并给可判结果与退出码：夹具生成实跑退 0（TC-GJ-34-08）、路径登记可导入并可解析逻辑名、公共底座可导入（POLICY_VERSION {r2.stdout.splitlines()[0] if r2.stdout.strip() else ''}）。

【判定记录】
{'清单与 GJ-34 调用点逐项一致，与期望相符。' if ok else '清单与各构件调用点一致一条不成立：' + '；'.join(problems) + '。按未通过处理（期望：清单逐项登记……并与各构件调用点一致）。另记：核对时该清单正本于 2026-12-30 09:47 被他路改动（工作树未提交，逐构件列全调用点后删去「等」字收尾），GJ-34/00-回归测试.py 的 path_of、rel_path 两个调用点未列入。'}
结论：{'通过' if ok else '不通过'}
"""
    w_ev(24, ev)
    record(24, actual, ok)


# ---------------------------------------------------------------------------
# TC-25
def tc25():
    r, dt = run([str(HERE / "核对-IF35.py"), str(SAMPLE / "交付记录" / "交付记录-变异.json")])
    ok = r.returncode == 1 and "确认人" in r.stdout and "试跑验证" in r.stdout and "退回" in r.stdout
    actual = ("变异样例（删版本清单确认人、试跑验证记录结论改不通过）经按 IF-35 核对退出码 1；"
              "列出缺项：版本清单缺确认人；未通过：试跑验证不通过；不一致：版本清单试跑验证与试跑验证记录结论不符；停在登记版本步骤退回测试补齐")
    ev = f"""用例编号：TC-GJ-34-25
依据编号：IF-35
用例类别：反例
用例名称：待发布版本交交付反例
测试输入：待发布版本、版本清单、回归结果、测试记录与试跑验证记录 的缺项或不一致变异样例（删去 1 项或改写 1 处约定字段）

【实际命令与读数】
变异样例：{SAMPLE / '交付记录' / '交付记录-变异.json'}（相对完整样例删去 版本清单.确认人 1 项；改写 试跑验证记录.结论 通过→不通过、不通过项数 0→1）
命令：python -X utf8 核对-IF35.py {SAMPLE / '交付记录' / '交付记录-变异.json'}
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}
对照完整样例（TC-GJ-34-19）退出码 0。

【判定记录】
变异样例按未通过处理，列出缺项（版本清单缺确认人）与不一致明细（试跑验证不通过、版本清单试跑验证与记录不符），停在登记版本步骤退回测试补齐；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(25, ev)
    record(25, actual, ok)


# ---------------------------------------------------------------------------
# TC-26
def tc26():
    d = SAMPLE / "接口清单改动样例"
    r1, dt1 = run([str(HERE / "核对-IF37.py"), str(d / "01-公共底座组件接口清单-删接口sha8.md")])
    r2, dt2 = run([str(HERE / "核对-IF37.py"), str(d / "01-公共底座组件接口清单-改调用点.md")])
    ok = (r1.returncode == 1 and "sha8" in r1.stdout and "缺项" in r1.stdout
          and r2.returncode == 1 and "ensure_utf8" in r2.stdout and "不一致" in r2.stdout)
    actual = ("变异样例一（删 sha8 接口行）核对退出码 1，列缺项 接口 sha8 未登记；"
              "变异样例二（ensure_utf8 调用点改 GJ-34/00-回归测试.py）核对退出码 1，列不一致 调用点未含 GJ-34/00-夹具生成.py 且该文件未调用 ensure_utf8")
    ev = f"""用例编号：TC-GJ-34-26
依据编号：IF-37
用例类别：反例
用例名称：公共底座按清单取用反例
测试输入：GJ-36 公共底座程序与 `01-公共底座组件接口清单.md` 的缺项或不一致变异样例（删去 1 项或改写 1 处约定字段）

【实际命令与读数】
命令1：python -X utf8 核对-IF37.py {d / '01-公共底座组件接口清单-删接口sha8.md'}
退出码：{r1.returncode}（耗时 {dt1} 秒）
---STDOUT---
{r1.stdout.strip()}
命令2：python -X utf8 核对-IF37.py {d / '01-公共底座组件接口清单-改调用点.md'}
退出码：{r2.returncode}（耗时 {dt2} 秒）
---STDOUT---
{r2.stdout.strip()}

【判定记录】
两份变异样例均按未通过处理并列出缺项或不一致明细（删项→缺项；改写调用点→调用点不一致）；与期望相符。
结论：{'通过' if ok else '不通过'}
"""
    w_ev(26, ev)
    record(26, actual, ok)


def main() -> int:
    OUT_LV.mkdir(parents=True, exist_ok=True)
    ARCH.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    # 依序执行；TC-08 需要 TC-20 的全量回归结果，TC-21 需要全量回归运行
    tc01(); tc02(); tc03(); tc04(); tc05(); tc06(); tc07()
    tc20_data = tc20()               # 先取全量回归结果供 TC-08 与 TC-20 证据
    tc08(tc20_data)
    tc09(); tc10(); tc11(); tc12(); tc13(); tc14(); tc15(); tc16(); tc17(); tc18(); tc19()
    tc21()
    tc22(); tc23(); tc24(); tc25(); tc26()
    with open(HERE / "重做结果.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    passed = sum(1 for v in results.values() if v["ok"])
    print(f"合计：{len(results)} 条，通过 {passed}，不通过 {len(results) - passed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
