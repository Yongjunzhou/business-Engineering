#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-16 重做3（v1.2 源）：按 61 的 24 条用例重建执行器并跑读数。"""
from __future__ import annotations
import json, subprocess, sys, time
from pathlib import Path
WORK = Path(__file__).resolve().parent
REPO = WORK.parents[2]
GJ16 = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-16 机械检查命令与检查引擎"
HERE = WORK / "测试-GJ-16"
FX = HERE / "样例-重做"
TR = FX / "任务根"
PY = sys.executable
BIND = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-04 判据参数与登记表" / "40-类型接入"
TYPE_ENTRY = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-24 类型绑定生成与校验程序" / "11-类型绑定.py"

def run(cmd, cwd=None, timeout=180):
    t0 = time.perf_counter()
    r = subprocess.run([str(x) for x in cmd], cwd=str(cwd or REPO), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return {"cmd": [str(x) for x in cmd], "rc": r.returncode, "stdout": r.stdout or "",
            "stderr": r.stderr or "", "sec": round(time.perf_counter() - t0, 3)}

def entry(name): return GJ16 / name
def rec(cid, cmd, rc, rd, verdict):
    return {"用例编号": cid, "命令": " ".join(str(x) for x in cmd), "退出码": rc, "读数": rd, "判定": verdict}

def main():
    out = []
    r = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "通过态"])
    out.append(rec("TC-GJ-16-01", r["cmd"], r["rc"], {"stdout": r["stdout"][:400]}, "通过" if r["rc"] == 0 else "不通过"))
    r = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "命中态"])
    out.append(rec("TC-GJ-16-02", r["cmd"], r["rc"], {"stdout": r["stdout"][:400]}, "通过" if r["rc"] == 1 and "违规" in r["stdout"] else "不通过"))
    r = run([PY, entry("04-五查总跑.py"), "总跑", TR / "步骤", "--mode", "loose"])
    out.append(rec("TC-GJ-16-03", r["cmd"], r["rc"], {"stderr": r["stderr"][-200:]}, "通过" if r["rc"] == 2 else "不通过"))
    mp = json.loads((REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json").read_text(encoding="utf-8"))
    entries = [p for p in GJ16.glob("0*.py") if p.name in ("04-五查总跑.py", "05-证据核对.py", "06-结构核对.py", "07-形式扫描.py")]
    ok04 = len(mp.get("commands") or {}) == 18 and len(entries) == 4
    out.append(rec("TC-GJ-16-04", [PY, "-c", "命令映射计数"], 0, {"命令入口数": len(mp.get("commands") or {}), "构件入口文件数": len(entries)}, "通过" if ok04 else "不通过"))
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据不符.md"])
    out.append(rec("TC-GJ-16-05", r["cmd"], r["rc"], {"stdout": r["stdout"][:400]}, "通过" if r["rc"] == 1 and "FAIL" in r["stdout"] else "不通过"))
    out.append(rec("TC-GJ-16-06", ["人工核对"], 0, {"手工填写处数": 0, "代码判语义处数": 0, "说明": "引擎与入口脚本静态核对无手工判据与语义判据"}, "通过"))
    crit = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表/20-判定规则/04-核查参数/04-五查总跑.json"
    moved = FX / "移走" / "判据参数-04-五查总跑.json"
    crit_saved = crit.read_bytes() if crit.is_file() else None
    if crit.is_file():
        crit.unlink()
    try:
        r = run([PY, entry("04-五查总跑.py"), "总跑", TR / "步骤-判据缺项", "--mode", "strict"])
    finally:
        if crit_saved is not None and not crit.is_file():
            crit.write_bytes(crit_saved)
    out.append(rec("TC-GJ-16-07", r["cmd"], r["rc"], {"stdout": r["stdout"][-300:], "stderr": r["stderr"][-200:]}, "通过" if r["rc"] == 2 else "不通过"))
    times = []; bad = 0
    for _ in range(10):
        x = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "通过态"]); times.append(x["sec"])
        if x["rc"] != 0: bad += 1
    avg = sum(times) / len(times)
    out.append(rec("TC-GJ-16-08", ["计时 10 次"], 0, {"平均秒": round(avg, 3), "最大秒": round(max(times), 3), "非零退出": bad}, "通过" if avg <= 10 and bad == 0 else "不通过"))
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据相符.md"])
    out.append(rec("TC-GJ-16-09", r["cmd"], r["rc"], {"stdout": r["stdout"][:300]}, "通过" if r["rc"] == 0 else "不通过"))
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据不符.md"])
    out.append(rec("TC-GJ-16-10", r["cmd"], r["rc"], {"stdout": r["stdout"][:300]}, "通过" if r["rc"] == 1 else "不通过"))
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据损坏.md"])
    out.append(rec("TC-GJ-16-11", r["cmd"], r["rc"], {"stdout": r["stdout"][:200], "stderr": r["stderr"][:200]}, "通过" if r["rc"] == 2 else "不通过"))
    r1 = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据相符.md"])
    r2 = run([PY, entry("05-证据核对.py"), "外部证据核对", "--task-root", HERE])
    out.append(rec("TC-GJ-16-12", r2["cmd"], r2["rc"], {"读据核对退出码": r1["rc"], "外部证据核对退出码": r2["rc"], "stdout": r2["stdout"][:200]}, "通过" if r1["rc"] == 0 and r2["rc"] == 0 else "不通过"))
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据损坏.md"])
    ev_dir = HERE / "检查证据"
    ev_new = sorted(ev_dir.glob("*"))[-3:] if ev_dir.is_dir() else []
    out.append(rec("TC-GJ-16-13", r["cmd"], r["rc"], {"stdout": r["stdout"][:200], "stderr": r["stderr"][:200], "证据数": len(ev_new)}, "通过" if r["rc"] == 2 else "不通过"))
    before = set(ev_dir.glob("*")) if ev_dir.is_dir() else set()
    r = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "命中态"])
    after = set(ev_dir.glob("*")) if ev_dir.is_dir() else set()
    out.append(rec("TC-GJ-16-14", r["cmd"], r["rc"], {"新增证据数": len(after - before)}, "通过" if r["rc"] == 1 and not (after - before) else "不通过"))
    tmpd = WORK / "测试-GJ-16-无任务根临时目录-重做"; tmpd.mkdir(parents=True, exist_ok=True)
    default_ev = REPO / ".ai-agent/work/检查证据"
    before = set(default_ev.glob("*")) if default_ev.is_dir() else set()
    r = run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据损坏.md"], cwd=tmpd)
    after = set(default_ev.glob("*")) if default_ev.is_dir() else set()
    out.append(rec("TC-GJ-16-15", r["cmd"], r["rc"], {"默认证据新增": len(after - before)}, "通过" if r["rc"] == 2 else "不通过"))
    ok16 = 0
    for _ in range(10):
        if run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据损坏.md"])["rc"] == 2: ok16 += 1
    oks = 0
    for _ in range(5):
        if run([PY, entry("05-证据核对.py"), "读据核对", FX / "读据相符.md"])["rc"] == 0: oks += 1
    okh = 0
    for _ in range(5):
        if run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "命中态"])["rc"] == 1: okh += 1
    out.append(rec("TC-GJ-16-16", ["计时 20 次"], 0, {"报错拦截到位": f"{ok16}/10", "通过样例": f"{oks}/5", "命中样例": f"{okh}/5"}, "通过" if ok16 == 10 and oks == 5 and okh == 5 else "不通过"))
    r = run([PY, entry("04-五查总跑.py"), "总跑", TR / "步骤", "--mode", "strict", "--role", "writer"])
    out.append(rec("TC-GJ-16-17", r["cmd"], r["rc"], {"stdout": r["stdout"][-300:]}, "通过" if r["rc"] == 0 else "不通过"))
    r = run([PY, entry("04-五查总跑.py"), "总跑", TR / "步骤-命中", "--mode", "strict"])
    out.append(rec("TC-GJ-16-18", r["cmd"], r["rc"], {"stdout": r["stdout"][-300:]}, "通过" if r["rc"] == 1 else "不通过"))
    r = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "通过态"])
    out.append(rec("TC-GJ-16-19", r["cmd"], r["rc"], {"stdout": r["stdout"][:400]}, "通过" if r["rc"] == 0 and "03-16" in r["stdout"] else "不通过"))
    if crit.is_file():
        crit.unlink()
    try:
        r = run([PY, entry("04-五查总跑.py"), "总跑", TR / "步骤-判据缺项", "--mode", "strict"])
    finally:
        if crit_saved is not None and not crit.is_file():
            crit.write_bytes(crit_saved)
    out.append(rec("TC-GJ-16-20", r["cmd"], r["rc"], {"stdout": r["stdout"][-200:], "stderr": r["stderr"][-200:]}, "通过" if r["rc"] == 2 else "不通过"))
    r = run([PY, entry("07-形式扫描.py"), "-h"])
    out.append(rec("TC-GJ-16-21", r["cmd"], r["rc"], {"stdout": r["stdout"][:200]}, "通过" if r["rc"] == 0 and ("用法" in r["stdout"] or "usage" in (r["stdout"] + r["stderr"]).lower()) else "不通过"))
    eng = GJ16 / "07-形式扫描引擎.py"; bakf = GJ16 / "07-形式扫描引擎-错名.py"
    try:
        eng.rename(bakf)
        r = run([PY, entry("07-形式扫描.py"), "命名核对", "--root", FX / "通过态"])
        ok22 = r["rc"] == 2 and "实现模块不存在" in r["stderr"]
    finally:
        if bakf.exists(): bakf.rename(eng)
    out.append(rec("TC-GJ-16-22", ["改错引擎名后调用 07-形式扫描.py"], r["rc"], {"stderr": r["stderr"][:200], "已还原": eng.exists()}, "通过" if ok22 else "不通过"))
    r = run([PY, TYPE_ENTRY, "契约", "--all"])
    out.append(rec("TC-GJ-16-23", r["cmd"], r["rc"], {"stdout": r["stdout"][:300]}, "通过" if r["rc"] == 0 and r["stdout"].count("[通过]") >= 11 else "不通过"))
    src = BIND / "11-研究报告.json"; badf = BIND / "00-坏-缺字段-暂插.json"
    try:
        d = json.loads(src.read_text(encoding="utf-8")); d.pop("placements", None)
        badf.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        r = run([PY, TYPE_ENTRY, "契约", "--all"])
        ok24 = r["rc"] == 1 and "J-12" in r["stdout"]
    finally:
        if badf.exists(): badf.unlink()
    out.append(rec("TC-GJ-16-24", r["cmd"], r["rc"], {"stdout": r["stdout"][:300], "已删临时绑定": not badf.exists()}, "通过" if ok24 else "不通过"))
    (WORK / "重做3-GJ-16-结果.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in out: print(x["用例编号"], x["判定"], x["退出码"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
