# -*- coding: utf-8 -*-
"""GJ-27 人工核对类与变异样例的读数脚本（2026-12-30 重做）。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"e:\mywork\business-engineering")
HERE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-27"
S = HERE / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-27 退役归档流程与档案索引"
ENTRY = COMP / "02-退役归档.py"
RAW = HERE / "原始输出"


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


def stats(rows: list[dict], steps: tuple[str, ...], expected: dict[str, int] | None = None) -> dict:
    out = {}
    for step in steps:
        rs = [r for r in rows if r["步骤"] == step]
        ok = sum(1 for r in rs if r["结果"] == "一次合格")
        exp = (expected or {}).get(step)
        if exp is not None:
            # 缺失记录不得计一次合格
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

    # ---- TC-09 至 TC-12 交付记录统计 ----
    STEPS = ("清退归档", "断链核对", "交接交付物", "核对在编", "处置批次", "归档数据", "停用入口", "保留查询")
    r09 = read_jsonl(S / "交付记录" / "达标.jsonl")
    reading["TC-GJ-27-09"] = {"范围": "达标.jsonl 全量 8 步骤 160 条", "样本量": len(r09),
                              "逐步骤": stats(r09, STEPS)}
    r10 = read_jsonl(S / "交付记录" / "低于门槛.jsonl")
    redo10 = read_jsonl(S / "交付记录" / "低于门槛-重做记录.jsonl")
    reading["TC-GJ-27-10"] = {
        "范围": "低于门槛.jsonl 全量 150 条", "样本量": len(r10),
        "逐步骤": stats(r10, STEPS),
        "重做记录": {"步骤": "断链核对", "条数": len(redo10),
                 "一次合格": sum(1 for r in redo10 if r["结果"] == "一次合格")},
    }
    r11 = read_jsonl(S / "交付记录" / "缺记录.jsonl")
    redo11 = read_jsonl(S / "交付记录" / "缺记录-重做记录.jsonl")
    exp11 = {s: 20 for s in STEPS}
    reading["TC-GJ-27-11"] = {
        "范围": "缺记录.jsonl 全量 159 条", "样本量": len(r11),
        "逐步骤": stats(r11, STEPS, exp11),
        "重做记录": {"步骤": "归档数据", "条数": len(redo11),
                 "一次合格": sum(1 for r in redo11 if r["结果"] == "一次合格")},
    }
    r12 = read_jsonl(S / "交付记录" / "试用期全量.jsonl")
    reading["TC-GJ-27-12"] = {"范围": "试用期全量.jsonl 全量 8 步骤 200 条", "样本量": len(r12),
                              "逐步骤": stats(r12, STEPS)}

    # ---- TC-23 变异样例（停用标记与档案索引）----
    # 缺项变异
    d1 = HERE / "停用档案-变异-缺项"
    if d1.exists():
        shutil.rmtree(d1)
    shutil.copytree(HERE / "停用档案", d1)
    m1 = json.loads((d1 / "停用标记.json").read_text(encoding="utf-8"))
    del m1["入口"]
    (d1 / "停用标记.json").write_text(json.dumps(m1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    i1 = json.loads((d1 / "档案索引.json").read_text(encoding="utf-8"))
    del i1["条目"][0]["步骤"]
    (d1 / "档案索引.json").write_text(json.dumps(i1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 不一致变异
    d2 = HERE / "停用档案-变异-不一致"
    if d2.exists():
        shutil.rmtree(d2)
    shutil.copytree(HERE / "停用档案", d2)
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

    # ---- TC-24 变异样例（确认登记）----
    mut = S / "确认登记"
    mq_dir = mut / "变异-缺项"
    mq_dir.mkdir(parents=True, exist_ok=True)
    ans = (mut / "确认人答复.md").read_text(encoding="utf-8")
    ans_missing = "\n".join(l for l in ans.splitlines() if not l.startswith("结果件指纹：")) + "\n"
    (mq_dir / "确认人答复.md").write_text(ans_missing, encoding="utf-8")
    mi_dir = mut / "变异-不一致"
    mi_dir.mkdir(parents=True, exist_ok=True)
    (mi_dir / "停用决定文档.md").write_text((mut / "停用决定文档.md").read_text(encoding="utf-8"), encoding="utf-8")
    (mi_dir / "确认人答复.md").write_text(ans.replace("确认标识：CF-27-01", "确认标识：CF-27-99"), encoding="utf-8")
    q3 = run("TC-GJ-27-24-缺项停用", [
        "停用", "--archive-dir", str(HERE / "停用档案-确认登记-变异-缺项"),
        "--work-root", str(S / "任务根-空"), "--data-dir", str(S / "数据"), "--entry", str(ENTRY)])
    q4 = run("TC-GJ-27-24-不一致停用", [
        "停用", "--archive-dir", str(HERE / "停用档案-确认登记-变异-不一致"),
        "--work-root", str(S / "任务根-空"), "--data-dir", str(S / "数据"), "--entry", str(ENTRY)])
    reading["TC-GJ-27-24"] = {
        "缺项变异": {"变异": "确认人答复 删去 结果件指纹 行", "运行结果": q3,
                 "档案输出": sorted(p.name for p in (HERE / "停用档案-确认登记-变异-缺项").iterdir())},
        "不一致变异": {"变异": "确认人答复 确认标识 CF-27-01 改为 CF-27-99，与停用决定文档不一致", "运行结果": q4,
                  "档案输出": sorted(p.name for p in (HERE / "停用档案-确认登记-变异-不一致").iterdir())},
    }

    # ---- TC-17 / TC-19 读数 ----
    active_sha = sha256(S / "在役" / "在役正本.md")
    reading["TC-GJ-27-17"] = {
        "停用标记": json.loads((HERE / "停用档案" / "停用标记.json").read_text(encoding="utf-8")),
        "档案索引": json.loads((HERE / "停用档案" / "档案索引.json").read_text(encoding="utf-8")),
        "停用档案文件": sorted(p.name for p in (HERE / "停用档案").iterdir()),
        "在役正本sha256": active_sha,
    }
    reading["TC-GJ-27-18"] = {
        "停用档案-确认登记 输出文件": sorted(p.name for p in (HERE / "停用档案-确认登记").iterdir()),
        "停用标记": json.loads((HERE / "停用档案-确认登记" / "停用标记.json").read_text(encoding="utf-8")),
        "停用核对单": json.loads((HERE / "停用档案-确认登记" / "停用核对单.json").read_text(encoding="utf-8")),
        "档案索引": json.loads((HERE / "停用档案-确认登记" / "档案索引.json").read_text(encoding="utf-8")),
    }
    reading["TC-GJ-27-19"] = {
        "退役清单": json.loads((HERE / "档案" / "退役清单.json").read_text(encoding="utf-8")),
        "停用文件": sorted(p.name for p in (HERE / "停用档案").iterdir()),
        "停用标记": json.loads((HERE / "停用档案" / "停用标记.json").read_text(encoding="utf-8")),
        "档案索引": json.loads((HERE / "停用档案" / "档案索引.json").read_text(encoding="utf-8")),
        "停用核对单": json.loads((HERE / "停用档案" / "停用核对单.json").read_text(encoding="utf-8")),
    }

    # ---- TC-16 异常运行统计 ----
    raw = json.loads((HERE / "原始输出-重做.json").read_text(encoding="utf-8"))
    exc = []

    def add_exc(label, rec, category):
        out = rec.get("stdout", "") or ""
        step = ""
        try:
            j = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
            step = j.get("step", "") or ""
            if not step and "命中" in j:
                step = "断链核对（命中列示）"
        except Exception:
            step = ""
        if not step and rec.get("stderr"):
            step = "命令入口参数校验（未进入步骤）"
        exc.append({"用例": label, "类别": category, "退出码": rec["exit"], "秒": rec["seconds"],
                    "拦截": rec["exit"] != 0, "停在哪一步或入口": step})

    add_exc("TC-GJ-27-02", raw["TC-GJ-27-02"], "命中在役正本")
    add_exc("TC-GJ-27-03", raw["TC-GJ-27-03"], "断链命中")
    add_exc("TC-GJ-27-06", raw["TC-GJ-27-06"], "在编非零")
    add_exc("TC-GJ-27-07", raw["TC-GJ-27-07"], "档案索引不存在（查询）")
    for k, v in raw["TC-GJ-27-13"].items():
        add_exc(f"TC-GJ-27-13-{k}", v, k)
    add_exc("TC-GJ-27-14", raw["TC-GJ-27-14"], "在编非零（反例）")
    add_exc("TC-GJ-27-15", raw["TC-GJ-27-15"], "待退役文件不在")
    add_exc("TC-GJ-27-20", raw["TC-GJ-27-20"], "批次未结（在编非零）")
    add_exc("TC-GJ-27-22", raw["TC-GJ-27-22"], "缺参数（断链核对缺 --names）")
    n = len(exc)
    intercepted = sum(1 for e in exc if e["拦截"])
    max_sec = max(e["秒"] for e in exc)
    reading["TC-GJ-27-16"] = {
        "异常运行条数": n, "被拦截条数": intercepted, "拦截率": f"{intercepted}/{n}={intercepted / n * 100:.1f}%",
        "最大响应秒": max_sec, "平均响应秒": round(sum(e["秒"] for e in exc) / n, 4),
        "默认放行次数": sum(1 for e in exc if not e["拦截"]),
        "记录完整条数": sum(1 for e in exc if e["拦截"] and e["停在哪一步或入口"]), "明细": exc,
    }

    # ---- TC-21 文档核对 ----
    iface = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md"
    lines = iface.read_text(encoding="utf-8").splitlines()
    hit_lines = [f"{i + 1}:{l}" for i, l in enumerate(lines) if "GJ-27" in l]
    reading["TC-GJ-27-21"] = {"接口清单": str(iface.relative_to(ROOT)), "版本行": [l for l in lines if "版本号" in l][:1],
                              "GJ-27 行": hit_lines}
    engine_src = (COMP / "03-退役归档引擎.py").read_text(encoding="utf-8")
    reading["TC-GJ-27-21"]["引擎导底座行"] = [f"{i + 1}:{l}" for i, l in enumerate(engine_src.splitlines()) if "脚本底座" in l or "GJ-36" in l]
    reading["TC-GJ-27-21"]["引擎含确认字样行"] = [f"{i + 1}:{l}" for i, l in enumerate(engine_src.splitlines()) if "确认" in l]
    reading["TC-GJ-27-21"]["引擎含台账字样行"] = [f"{i + 1}:{l}" for i, l in enumerate(engine_src.splitlines()) if "台账" in l]
    conv = (COMP / "01-退役停用流程约定.md").read_text(encoding="utf-8")
    reading["TC-GJ-27-09"]["约定第4节"] = [f"{i + 1}:{l}" for i, l in enumerate(conv.splitlines()) if "95%" in l]
    reading["TC-GJ-27-17"]["约定第6节行"] = [f"{i + 1}:{l}" for i, l in enumerate(conv.splitlines()) if i + 1 >= 53]
    compdoc = (COMP / "00-构件说明.md").read_text(encoding="utf-8")
    reading["TC-GJ-27-17"]["构件说明接口节"] = [f"{i + 1}:{l}" for i, l in enumerate(compdoc.splitlines()) if i + 1 >= 37 and i + 1 <= 41]

    (HERE / "补充核对-重做.json").write_text(json.dumps(reading, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: reading[k] for k in ["TC-GJ-27-09", "TC-GJ-27-10", "TC-GJ-27-11", "TC-GJ-27-12"]}, ensure_ascii=False, indent=1))
    print("TC16", {k: v for k, v in reading["TC-GJ-27-16"].items() if k != "明细"})
    print("TC23 q1", q1["exit"], q1["stdout"].strip())
    print("TC23 q2", q2["exit"], q2["stdout"].strip())
    print("TC24 q3", q3["exit"], q3["stdout"].strip(), reading["TC-GJ-27-24"]["缺项变异"]["档案输出"])
    print("TC24 q4", q4["exit"], q4["stdout"].strip(), reading["TC-GJ-27-24"]["不一致变异"]["档案输出"])
    print("TC21", reading["TC-GJ-27-21"])
    print("TC21确认行", reading["TC-GJ-27-21"]["引擎含确认字样行"], "台账行", reading["TC-GJ-27-21"]["引擎含台账字样行"])


if __name__ == "__main__":
    main()
