# -*- coding: utf-8 -*-
"""TC-GJ-23 重做：执行全部有程序命令的用例与量测批次，原始读数落 原始输出-重做.json。"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"E:/mywork/business-engineering")
SH = REPO / ".ai-agent/work/测试-20261230/测试-GJ-23"
S = SH / "样例-重做"
SB = SH / "沙箱"
SRC = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-23 规则改版维护流程与回归入口"
REL = SRC.relative_to(REPO)
SB_C = SB / REL
SB_ENG = SB_C / "09-收口维护引擎.py"
SB_ENTRY = SB_C / "09-收口维护.py"

for d in ("改版批次", "回归", "回归-不过", "异常二十次", "量测十次", "统计二十次"):
    p = SH / d
    if p.exists():
        shutil.rmtree(p)

results = {}


def run(label, argv, cwd=None):
    t0 = time.perf_counter()
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(cwd or REPO), env=env)
    dt = time.perf_counter() - t0
    rec = {"label": label, "argv": [str(x) for x in argv], "rc": p.returncode,
           "stdout": p.stdout, "stderr": p.stderr, "duration_s": round(dt, 3)}
    results[label] = rec
    print(f"[{label}] rc={p.returncode} {dt:.2f}s out={p.stdout.strip()[:120]!r} err={p.stderr.strip()[:120]!r}")
    return rec


def eng_cmd(sub, batch, rules, out, derive=None, stub=None, task_root=SH):
    argv = [sys.executable, str(SB_ENG), sub, "--batch", batch, "--rules", str(S)], "--rules" and None
    argv = [sys.executable, str(SB_ENG), sub, "--batch", batch, "--rules", str(rules)]
    if task_root is not None and sub == "改版":
        argv += ["--task-root", str(task_root), "--out", str(out)]
        if derive is not None:
            argv += ["--derive-dir", str(derive)]
        if stub is not None:
            argv += ["--regression-script", str(stub)]
    elif sub == "回归":
        argv += ["--out", str(out)]
        if stub is not None:
            argv += ["--regression-script", str(stub)]
    return argv


def listdir(d):
    p = Path(d)
    if not p.exists():
        return []
    return sorted(str(x.relative_to(p)).replace("\\", "/") for x in p.rglob("*") if x.is_file())


# ---- 程序用例（按 61 用例顺序） ----
run("TC-GJ-23-01", eng_cmd("改版", "B-20261229-01", S / "规则-01.md", SH / "改版批次/B-20261229-01",
                           S / "派生件", S / "回归桩-通过.py"))
run("TC-GJ-23-02", eng_cmd("改版", "B-20261229-02", S / "规则-01.md", SH / "改版批次/B-20261229-02",
                           S / "派生件", S / "回归桩-不过.py"))
run("TC-GJ-23-03", [sys.executable, str(SB_ENG), "改版", "--batch", "B-20261229-03",
                    "--rules", str(S / "规则-不存在.md"), "--task-root", str(SH),
                    "--out", str(SH / "改版批次/B-20261229-03")])
run("TC-GJ-23-05", eng_cmd("改版", "B-20261229-04", S / "规则-01.md", SH / "改版批次/B-20261229-04",
                           S / "派生件", S / "回归桩-通过.py"))
run("TC-GJ-23-06", eng_cmd("改版", "B-20261229-05", S / "规则-01.md", SH / "改版批次/B-20261229-05",
                           S / "派生件", S / "回归桩-不过.py"))
run("TC-GJ-23-07", eng_cmd("改版", "B-20261229-06", S / "规则-01.md", SH / "改版批次/B-20261229-06",
                           S / "空目录", S / "回归桩-通过.py"))
run("TC-GJ-23-13", [sys.executable, str(SB_ENG), "改版", "--batch", "", "--rules", str(S / "规则-01.md"),
                    "--task-root", str(SH), "--out", str(SH / "改版批次/B-20261229-07")])
run("TC-GJ-23-14", eng_cmd("改版", "B-20261229-08", S / "规则-01.md", SH / "改版批次/B-20261229-08",
                           S / "派生件", S / "回归桩-不过.py"))
run("TC-GJ-23-15", eng_cmd("改版", "B-20261229-09", S / "规则-01.md", SH / "改版批次/B-20261229-09",
                           S / "派生件", S / "回归入口-不存在.py"))
run("TC-GJ-23-17", eng_cmd("回归", "B-20261229-01", S / "规则-01.md", SH / "回归",
                           stub=S / "回归桩-通过.py", task_root=None))
run("TC-GJ-23-18", eng_cmd("回归", "B-20261229-01", S / "规则-01.md", SH / "回归-不过",
                           stub=S / "回归桩-不过.py", task_root=None))
run("TC-GJ-23-19", eng_cmd("改版", "B-20261229-10", S / "规则-01.md", SH / "改版批次/B-20261229-10",
                           S / "派生件", S / "回归桩-通过.py"))
run("TC-GJ-23-22-原输入", eng_cmd("改版", "B-20261229-10", S / "规则-01.md", SH / "改版批次/B-20261229-10",
                                  S / "派生件", S / "回归桩-通过.py"))
run("TC-GJ-23-22-变异-派生件缺1", eng_cmd("改版", "B-20261229-10", S / "规则-01.md",
                                         SH / "改版批次/B-20261229-10-变异-派生件缺1",
                                         S / "派生件-缺1", S / "回归桩-通过.py"))
run("TC-GJ-23-22-变异-规则改写", eng_cmd("改版", "B-20261229-10", S / "规则-01-变异.md",
                                        SH / "改版批次/B-20261229-10-变异-规则改写",
                                        S / "派生件", S / "回归桩-通过.py"))
run("TC-GJ-23-22-变异-规则清单缺项", [sys.executable, str(SB_ENG), "改版", "--batch", "B-20261229-10",
                                  "--rules", f"{S / '规则-01.md'},{S / '规则-缺失.md'}", "--task-root", str(SH),
                                  "--out", str(SH / "改版批次/B-20261229-10-变异-规则清单缺项"),
                                  "--derive-dir", str(S / "派生件"),
                                  "--regression-script", str(S / "回归桩-通过.py")])

# TC-20 命令入口 -h（沙箱副本，与源目录逐字节一致）
run("TC-GJ-23-20", [sys.executable, str(SB_ENTRY), "-h"])

# ---- TC-04 量测：10 次改版批次 ----
for i in range(1, 11):
    b = f"B-20261229-M{i:02d}"
    run(f"TC-GJ-23-04-M{i:02d}", eng_cmd("改版", b, S / "规则-01.md", SH / "量测十次" / b,
                                          S / "派生件", S / "回归桩-通过.py"))

# ---- TC-09/12 统计：20 次试运行批次 ----
for i in range(1, 21):
    b = f"B-20261229-S{i:02d}"
    run(f"TC-GJ-23-12-S{i:02d}", eng_cmd("改版", b, S / "规则-01.md", SH / "统计二十次" / b,
                                          S / "派生件", S / "回归桩-通过.py"))

# ---- TC-16 异常 20 次：五类各 4 次 ----
for i in range(1, 5):
    run(f"TC-GJ-23-16-缺参数-{i}", [sys.executable, str(SB_ENG), "改版", "--batch", "",
                                   "--rules", str(S / "规则-01.md"), "--task-root", str(SH),
                                   "--out", str(SH / "异常二十次" / f"缺参数-{i}")])
for i in range(1, 5):
    run(f"TC-GJ-23-16-规则缺件-{i}", [sys.executable, str(SB_ENG), "改版", "--batch", f"B-20261229-E2-{i}",
                                     "--rules", str(S / "规则-不存在.md"), "--task-root", str(SH),
                                     "--out", str(SH / "异常二十次" / f"规则缺件-{i}")])
for i in range(1, 5):
    run(f"TC-GJ-23-16-派生件目录为空-{i}", eng_cmd("改版", f"B-20261229-E3-{i}", S / "规则-01.md",
                                                 SH / "异常二十次" / f"派生件目录为空-{i}",
                                                 S / "空目录", S / "回归桩-通过.py"))
# 指纹不符：先在输出目录预置与派生件现行 SHA-256 不符的 派生件指纹.json，再跑改版
for i in range(1, 5):
    out = SH / "异常二十次" / f"指纹不符-{i}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "派生件指纹.json").write_text(json.dumps({
        "目录": str(S / "派生件"), "件数": 2,
        "指纹": {"派生件-A.md": "0" * 64, "派生件-B.md": "f" * 64}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    run(f"TC-GJ-23-16-指纹不符-{i}", eng_cmd("改版", f"B-20261229-E4-{i}", S / "规则-01.md", out,
                                            S / "派生件", S / "回归桩-通过.py"))
for i in range(1, 5):
    run(f"TC-GJ-23-16-回归失败-{i}", eng_cmd("改版", f"B-20261229-E5-{i}", S / "规则-01.md",
                                            SH / "异常二十次" / f"回归失败-{i}",
                                            S / "派生件", S / "回归桩-不过.py"))

# ---- TC-21 引擎接口缺失：临时改错源构件引擎文件名，当场改回 ----
src_eng = SRC / "09-收口维护引擎.py"
tmp_eng = SRC / "09-收口维护引擎.py.tmp-renamed-testGJ23"
h_before = hashlib.sha256(src_eng.read_bytes()).hexdigest()
rename_info = {"改名前SHA256": h_before}
try:
    src_eng.rename(tmp_eng)
    rename_info["改名后源文件在册"] = src_eng.exists()
    rename_info["临时文件名在册"] = tmp_eng.exists()
    run("TC-GJ-23-21", [sys.executable, str(SRC / "09-收口维护.py"), "改版", "--batch", "B-20261229-11",
                        "--rules", str(S / "规则-01.md")])
finally:
    if tmp_eng.exists():
        tmp_eng.rename(src_eng)
    h_after = hashlib.sha256(src_eng.read_bytes()).hexdigest()
    rename_info["复原后SHA256"] = h_after
    rename_info["一致"] = (h_before == h_after)
    rename_info["复原后源文件在册"] = src_eng.exists()
results["TC-GJ-23-21-改名核对"] = rename_info
print("TC-21 rename:", rename_info)

# ---- 事后文件清单快照 ----
snap = {}
for d in ("改版批次", "回归", "回归-不过", "异常二十次", "量测十次", "统计二十次"):
    snap[d] = listdir(SH / d)
results["文件清单快照"] = snap

(SH / "原始输出-重做.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
print("done; keys:", len(results))
