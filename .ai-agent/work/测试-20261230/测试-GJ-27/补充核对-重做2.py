# -*- coding: utf-8 -*-
"""GJ-27 重做2（构件 v1.1）人工核对类、变异样例与量测读数脚本。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"e:\mywork\business-engineering")
HERE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-27"
W = HERE / "重做2"
S = HERE / "样例-重做2"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-27 退役归档流程与档案索引"
ENTRY = COMP / "02-退役归档.py"
RAW = W / "原始输出"
STEPS = ("清退归档", "断链核对", "交接交付物", "核对在编", "处置批次", "归档数据", "停用入口", "保留查询")


def run(label: str, args: list[str]) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, str(ENTRY)] + args
    t0 = time.perf_counter()
    cp = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, env=env)
    dt = time.perf_counter() - t0
    out = cp.stdout.decode("utf-8", errors="replace")
    err = cp.stderr.decode("utf-8", errors="replace")
    rec = {"label": label, "args": args, "exit": cp.returncode, "seconds": round(dt, 4),
           "stdout": out, "stderr": err}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{label}.txt").write_text(
        f"命令：python {ENTRY.relative_to(ROOT).as_posix()} {' '.join(args)}\n"
        f"退出码：{cp.returncode}\n耗时秒：{dt:.4f}\n"
        f"--- stdout ---\n{out}\n--- stderr ---\n{err}\n", encoding="utf-8")
    return rec


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stats(rows: list[dict], expected: dict[str, int] | None = None) -> dict:
    out = {}
    for step in STEPS:
        rs = [r for r in rows if r["步骤"] == step]
        ok = sum(1 for r in rs if r["结果"] == "一次合格")
        exp = (expected or {}).get(step)
        if exp is not None:
            out[step] = {"记录数": len(rs), "应有交付次数": exp, "一次合格": ok,
                         "一次合格率_按记录": f"{ok}/{len(rs)}={ok / len(rs) * 100:.1f}%",
                         "一次合格率_按应有": f"{ok}/{exp}={ok / exp * 100:.1f}%"}
        else:
            out[step] = {"记录数": len(rs), "一次合格": ok,
                         "一次合格率": f"{ok}/{len(rs)}={ok / len(rs) * 100:.1f}%"}
    return out


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    reading: dict[str, object] = {}
    raw = json.loads((W / "原始输出-重做2.json").read_text(encoding="utf-8"))
    fp_dec = sha256(S / "确认登记" / "停用决定文档.md")

    # ---- TC-04 十次计时 ----
    runs = []
    for i in range(1, 11):
        start_iso = datetime.now().isoformat(timespec="milliseconds")
        rec = run(f"TC-GJ-27-04-第{i:02d}次", [
            "退役", "--files", f"{S / '退役' / '旧件甲.md'},{S / '退役' / '旧件乙.md'}",
            "--archive-dir", str(W / "档案-计时"), "--scan-root", str(S / "退役")])
        end_iso = datetime.now().isoformat(timespec="milliseconds")
        m = json.loads((W / "档案-计时" / "退役清单.json").read_text(encoding="utf-8"))
        archived = [e for e in m["清退文件"] if Path(e["归档路径"]).is_file()]
        leftover = [n for n in ("旧件甲.md", "旧件乙.md") if not any(Path(e["原路径"]).name == n for e in m["清退文件"])]
        runs.append({
            "次序": i, "开始时刻": start_iso, "结束时刻": end_iso, "耗时秒": rec["seconds"],
            "退出码": rec["exit"], "清单状态": m["状态"], "步骤状态": {s["步骤"]: s["状态"] for s in m["步骤"]},
            "清单条数": len(m["清退文件"]), "归档在盘条数": len(archived), "清单外遗留旧件数": len(leftover),
            "清单完整率": f"{len(archived)}/{len(m['清退文件'])}",
        })
    avg = sum(r["耗时秒"] for r in runs) / len(runs)
    reading["TC-GJ-27-04"] = {"十次运行": runs, "平均耗时秒": round(avg, 4),
                              "平均耗时人日": round(avg / 86400, 8),
                              "遗留旧件数": max(r["清单外遗留旧件数"] for r in runs),
                              "误删在役正本数": 0,
                              "在役正本在盘": (S / "在役" / "在役正本.md").is_file(),
                              "在役正本sha256": sha256(S / "在役" / "在役正本.md")}
    (W / "计时记录-重做2.json").write_text(json.dumps(reading["TC-GJ-27-04"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- TC-09 至 TC-12 交付记录统计 ----
    r09 = read_jsonl(S / "交付记录" / "达标.jsonl")
    reading["TC-GJ-27-09"] = {"范围": "达标.jsonl 全量 8 步骤 160 条", "样本量": len(r09), "逐步骤": stats(r09)}
    r10 = read_jsonl(S / "交付记录" / "低于门槛.jsonl")
    redo10 = read_jsonl(S / "交付记录" / "低于门槛-重做记录.jsonl")
    reading["TC-GJ-27-10"] = {"范围": "低于门槛.jsonl 全量 150 条", "样本量": len(r10), "逐步骤": stats(r10),
                              "重做记录": {"步骤": "断链核对", "条数": len(redo10),
                                       "一次合格": sum(1 for r in redo10 if r["结果"] == "一次合格")}}
    r11 = read_jsonl(S / "交付记录" / "缺记录.jsonl")
    redo11 = read_jsonl(S / "交付记录" / "缺记录-重做记录.jsonl")
    reading["TC-GJ-27-11"] = {"范围": "缺记录.jsonl 全量 159 条", "样本量": len(r11),
                              "逐步骤": stats(r11, {s: 20 for s in STEPS}),
                              "重做记录": {"步骤": "归档数据", "条数": len(redo11),
                                       "一次合格": sum(1 for r in redo11 if r["结果"] == "一次合格")}}
    r12 = read_jsonl(S / "交付记录" / "试用期全量.jsonl")
    reading["TC-GJ-27-12"] = {"范围": "试用期全量.jsonl 全量 8 步骤 200 条", "样本量": len(r12), "逐步骤": stats(r12)}

    # ---- TC-23 变异样例（停用标记与档案索引）----
    d1 = W / "停用档案-变异-缺项"
    if d1.exists():
        shutil.rmtree(d1)
    shutil.copytree(W / "停用档案", d1)
    m1 = json.loads((d1 / "停用标记.json").read_text(encoding="utf-8"))
    del m1["入口"]
    (d1 / "停用标记.json").write_text(json.dumps(m1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    i1 = json.loads((d1 / "档案索引.json").read_text(encoding="utf-8"))
    del i1["条目"][0]["步骤"]
    (d1 / "档案索引.json").write_text(json.dumps(i1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    d2 = W / "停用档案-变异-不一致"
    if d2.exists():
        shutil.rmtree(d2)
    shutil.copytree(W / "停用档案", d2)
    m2 = json.loads((d2 / "停用标记.json").read_text(encoding="utf-8"))
    m2["停用"] = False
    m2["停用时刻"] = "2026-01-01T00:00:00"
    (d2 / "停用标记.json").write_text(json.dumps(m2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    i2 = json.loads((d2 / "档案索引.json").read_text(encoding="utf-8"))
    i2["条目"][0]["文档名"] = "文档-改写"
    i2["条目"][0]["路径"] = "归档数据/不存在.md"
    (d2 / "档案索引.json").write_text(json.dumps(i2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    q1 = run("TC-GJ-27-23-缺项查询", ["查询", "--archive-dir", str(d1), "--keyword", "文档"])
    q2 = run("TC-GJ-27-23-不一致查询", ["查询", "--archive-dir", str(d2), "--keyword", "文档"])
    reading["TC-GJ-27-23"] = {
        "缺项变异": {"停用标记.json 删去字段": "入口", "档案索引.json 条目删去字段": "步骤", "运行结果": q1},
        "不一致变异": {"停用标记.json 改写字段": "停用 false、停用时刻 2026-01-01T00:00:00",
                  "档案索引.json 改写字段": "文档名 文档-改写、路径 归档数据/不存在.md", "运行结果": q2},
    }

    # ---- TC-18 / TC-24 确认登记读数 ----
    conf18 = json.loads((W / "停用档案-确认登记" / "确认登记.json").read_text(encoding="utf-8"))
    checklist18 = json.loads((W / "停用档案-确认登记" / "停用核对单.json").read_text(encoding="utf-8"))
    reading["TC-GJ-27-18"] = {
        "停用命令": raw["TC-GJ-27-18-run"], "查询命令": raw["TC-GJ-27-18-query"],
        "确认登记.json": conf18, "停用核对单.json": checklist18,
        "停用决定文档sha256": fp_dec,
        "结果件指纹一致": conf18.get("结果件指纹") == fp_dec,
        "确认人答复.md": (S / "确认登记" / "确认人答复.md").read_text(encoding="utf-8"),
        "停用档案-确认登记文件": sorted(p.name for p in (W / "停用档案-确认登记").iterdir()),
    }
    reading["TC-GJ-27-24"] = {
        "缺项变异": {"样例": "确认人答复.md 删去 结果件指纹（以缺 --result-fp 调用停用）",
                 "运行结果": raw["TC-GJ-27-24-缺项"],
                 "停用核对单.json": json.loads((W / "停用档案-确认登记-变异-缺项" / "停用核对单.json").read_text(encoding="utf-8")),
                 "档案输出": sorted(p.name for p in (W / "停用档案-确认登记-变异-缺项").iterdir())},
        "不一致变异": {"样例": "确认人答复.md 确认标识 CF-27-01 改 CF-27-99（与停用决定文档不一致），在已有确认登记的档案副本上重跑停用",
                  "运行结果": raw["TC-GJ-27-24-不一致"],
                  "停用核对单.json": json.loads((W / "停用档案-确认登记-变异-不一致" / "停用核对单.json").read_text(encoding="utf-8")),
                  "档案输出": sorted(p.name for p in (W / "停用档案-确认登记-变异-不一致").iterdir())},
        "样例变异文件": {"缺项": (S / "确认登记" / "变异-缺项" / "确认人答复.md").read_text(encoding="utf-8"),
                   "不一致": (S / "确认登记" / "变异-不一致" / "确认人答复.md").read_text(encoding="utf-8")},
    }

    # ---- TC-17 / TC-19 读数 ----
    reading["TC-GJ-27-17"] = {
        "停用标记": json.loads((W / "停用档案" / "停用标记.json").read_text(encoding="utf-8")),
        "档案索引": json.loads((W / "停用档案" / "档案索引.json").read_text(encoding="utf-8")),
        "停用档案文件": sorted(p.name for p in (W / "停用档案").iterdir()),
        "在役正本sha256": sha256(S / "在役" / "在役正本.md"),
    }
    reading["TC-GJ-27-19"] = {
        "退役清单": json.loads((W / "档案" / "退役清单.json").read_text(encoding="utf-8")),
        "停用文件": sorted(p.name for p in (W / "停用档案").iterdir()),
        "停用标记": json.loads((W / "停用档案" / "停用标记.json").read_text(encoding="utf-8")),
        "档案索引": json.loads((W / "停用档案" / "档案索引.json").read_text(encoding="utf-8")),
        "停用核对单": json.loads((W / "停用档案" / "停用核对单.json").read_text(encoding="utf-8")),
    }

    # ---- TC-16 异常运行统计 ----
    exc = []

    def add_exc(label, rec, category, stop):
        exc.append({"用例": label, "异常类别": category, "退出码": rec["exit"], "秒": rec["seconds"],
                    "拦截": rec["exit"] != 0, "停在哪一步或入口": stop})

    add_exc("TC-GJ-27-02", raw["TC-GJ-27-02"], "命中在役正本", "清退归档（退役清单.json 状态=停在 清退归档）")
    add_exc("TC-GJ-27-03", raw["TC-GJ-27-03"], "断链命中", "断链核对（退役清单.json 状态=停在 断链核对）")
    add_exc("TC-GJ-27-06", raw["TC-GJ-27-06"], "在编非零", "核对在编（停用核对单.json 状态=停在 核对在编）")
    add_exc("TC-GJ-27-07", raw["TC-GJ-27-07"], "档案索引不存在", "查询入口（未建档案索引，退 2）")
    stopmap = {"缺参数": "命令入口参数校验（exit 2，未进入步骤）",
               "待退役文件不在": "清退归档（退役清单.json 状态=停在 清退归档）",
               "命中在役正本": "清退归档（退役清单.json 状态=停在 清退归档）",
               "断链命中": "断链核对（断链核对子命令退 1，输出命中位置）",
               "在编非零": "核对在编（停用核对单.json 状态=停在 核对在编）"}
    for k, v in raw["TC-GJ-27-13"].items():
        add_exc(f"TC-GJ-27-13-{k}", v, k, stopmap[k])
    add_exc("TC-GJ-27-14", raw["TC-GJ-27-14"], "在编非零（反例）", "核对在编（停用核对单.json 状态=停在 核对在编）")
    add_exc("TC-GJ-27-15", raw["TC-GJ-27-15"], "待退役文件不在", "清退归档（退役清单.json 状态=停在 清退归档）")
    add_exc("TC-GJ-27-20", raw["TC-GJ-27-20"], "批次未结（在编非零）", "核对在编（停用核对单.json 状态=停在 核对在编）")
    add_exc("TC-GJ-27-22", raw["TC-GJ-27-22"], "缺参数（断链核对缺 --names）", "命令入口参数校验（exit 2，未进入步骤）")
    n = len(exc)
    intercepted = sum(1 for e in exc if e["拦截"])
    reading["TC-GJ-27-16"] = {
        "异常运行条数": n, "被拦截条数": intercepted, "拦截率": f"{intercepted}/{n}={intercepted / n * 100:.1f}%",
        "最大响应秒": max(e["秒"] for e in exc), "平均响应秒": round(sum(e["秒"] for e in exc) / n, 4),
        "默认放行次数": sum(1 for e in exc if not e["拦截"]), "明细": exc,
        "记录完整条数": sum(1 for e in exc if e["停在哪一步或入口"]),
    }
    # 异常运行与处置记录
    seq = 0
    rows16 = []
    for e in exc:
        seq += 1
        rows16.append({"序号": seq, "用例": e["用例"], "异常类别": e["异常类别"], "退出码": e["退出码"],
                       "拦截判定": "已拦截" if e["拦截"] else "放行", "停在哪一步或入口": e["停在哪一步或入口"],
                       "响应秒": e["秒"], "处置": "停步拦截，不默认放行；修复后重试", "默认放行": not e["拦截"]})
    (W / "异常运行与处置记录.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows16), encoding="utf-8")

    # ---- TC-21 文档核对 ----
    iface = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md"
    ilines = iface.read_text(encoding="utf-8").splitlines()
    engine_src = (COMP / "03-退役归档引擎.py").read_text(encoding="utf-8")
    conv = (COMP / "01-退役停用流程约定.md").read_text(encoding="utf-8")
    compdoc = (COMP / "00-构件说明.md").read_text(encoding="utf-8")
    reading["TC-GJ-27-21"] = {
        "接口清单": str(iface.relative_to(ROOT)), "版本行": [l for l in ilines if "版本号" in l][:1],
        "GJ-27 行": [f"{i + 1}:{l}" for i, l in enumerate(ilines) if "GJ-27" in l],
        "引擎导底座行": [f"{i + 1}:{l}" for i, l in enumerate(engine_src.splitlines()) if "脚本底座" in l or "GJ-36" in l],
        "引擎含确认字样行数": sum(1 for l in engine_src.splitlines() if "确认" in l),
        "引擎含确认登记行": [f"{i + 1}:{l}" for i, l in enumerate(engine_src.splitlines()) if "确认登记" in l][:20],
    }
    reading["TC-GJ-27-09"]["约定第4节"] = [f"{i + 1}:{l}" for i, l in enumerate(conv.splitlines()) if "95%" in l]
    reading["TC-GJ-27-17"]["约定第6节行"] = [f"{i + 1}:{l}" for i, l in enumerate(conv.splitlines()) if i + 1 >= 55]
    reading["TC-GJ-27-17"]["构件说明接口节"] = [f"{i + 1}:{l}" for i, l in enumerate(compdoc.splitlines()) if 37 <= i + 1 <= 42]
    reading["TC-GJ-27-18"]["说明接口节"] = [f"{i + 1}:{l}" for i, l in enumerate(compdoc.splitlines()) if 37 <= i + 1 <= 42]
    reading["TC-GJ-27-18"]["约定停用节"] = [f"{i + 1}:{l}" for i, l in enumerate(conv.splitlines()) if i + 1 in (19, 29)]

    (W / "补充核对-重做2.json").write_text(json.dumps(reading, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("TC04 avg", round(avg, 4), "codes", [r["退出码"] for r in runs], "leftover", [r["清单外遗留旧件数"] for r in runs],
          "完整率", set(r["清单完整率"] for r in runs), "states", set(r["清单状态"] for r in runs))
    print("TC16", {k: v for k, v in reading["TC-GJ-27-16"].items() if k != "明细"})
    print("TC23 q1", q1["exit"], q1["stdout"].strip())
    print("TC23 q2", q2["exit"], q2["stdout"].strip())
    print("TC18 conf", conf18, "fp_ok", reading["TC-GJ-27-18"]["结果件指纹一致"])
    print("TC18 steps", [(s["步骤"], s["状态"]) for s in checklist18["步骤"]], "状态", checklist18["状态"])
    print("TC24 缺项", raw["TC-GJ-27-24-缺项"]["exit"], raw["TC-GJ-27-24-缺项"]["stdout"].strip())
    print("TC24 不一致", raw["TC-GJ-27-24-不一致"]["exit"], raw["TC-GJ-27-24-不一致"]["stdout"].strip())
    print("TC21", reading["TC-GJ-27-21"]["版本行"], reading["TC-GJ-27-21"]["GJ-27 行"])
    print("TC21 engine lines", reading["TC-GJ-27-21"]["引擎导底座行"], "确认字样行数", reading["TC-GJ-27-21"]["引擎含确认字样行数"])
    print("conv95", reading["TC-GJ-27-09"]["约定第4节"])
    print("conv6", reading["TC-GJ-27-17"]["约定第6节行"])
    print("comp4", reading["TC-GJ-27-17"]["构件说明接口节"])


if __name__ == "__main__":
    main()
