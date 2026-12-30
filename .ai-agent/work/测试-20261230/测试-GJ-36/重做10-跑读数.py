#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-36 重做10（v1.6 源）读数执行：归档重做9 读数与旧 GC，重建夹具，逐条跑读数并存证据。"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PY = sys.executable
ARCH = HERE / "重做9"
OLD_READINGS = [
    "夹具清单.json", "扫描基线.json", "替换前哈希.json",
    "核对-删接口样例-输出.txt", "核对-改动调用点样例-输出.txt", "核对对象-输出.txt",
    "核对汇总.json", "核对源清单-输出.txt", "计时注入-输出.json",
    "调用记录-TC-GJ-36-03.jsonl", "调用记录-TC-GJ-36-06.jsonl",
    "测试运行台账-重做7.jsonl",
]
G36 = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"
FIX1 = str(HERE / "样例-重做" / "接口清单改动样例" / "01-公共底座组件接口清单-改动调用点.md")
FIX2 = str(HERE / "样例-重做" / "接口清单改动样例" / "01-公共底座组件接口清单-删接口.md")


def run(cmd: list[str], out_file: str = "") -> tuple[dict, str]:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    dt = round(time.perf_counter() - t0, 4)
    if out_file:
        (HERE / out_file).write_text(r.stdout, encoding="utf-8")
    return ({"cmd": cmd, "ts": ts, "rc": r.returncode, "elapsed": dt,
             "stdout_len": len(r.stdout), "stderr": r.stderr[:500]}, r.stdout)


def main() -> int:
    log = {"steps": []}
    # 1 归档重做7 读数与夹具
    ARCH.mkdir(exist_ok=True)
    for name in OLD_READINGS:
        src = HERE / name
        if src.is_file():
            shutil.copy2(src, ARCH / name)
    fix_old = HERE / "样例-重做7"
    if (HERE / "样例-重做").is_dir() and not fix_old.exists():
        shutil.copytree(HERE / "样例-重做", fix_old)
    gc_old = HERE.parent / "检查证据" / "GJ-36" / "旧记录-GC-36-重做9版.jsonl"
    gc_cur = HERE.parent / "GC-36构件测试记录.jsonl"
    if gc_cur.is_file() and not gc_old.exists():
        shutil.copy2(gc_cur, gc_old)
    log["steps"].append({"step": "归档重做9 读数与旧 GC", "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})

    # 2 重建夹具
    info, _ = run([PY, "-B", "-X", "utf8", str(HERE / "准备夹具-重做.py")])
    log["steps"].append({"step": "准备夹具-重做.py", **info})
    log["fixture_at"] = json.loads((HERE / "夹具清单.json").read_text(encoding="utf-8"))["生成时刻"]

    # 3 基线
    info, _ = run([PY, "-B", "-X", "utf8", str(HERE / "写基线-重做8.py")])
    log["steps"].append({"step": "写基线-重做8.py", **info})
    log["baseline_at"] = json.loads((HERE / "扫描基线.json").read_text(encoding="utf-8"))["时刻"]

    # 4 读数
    for label, cmd, out in [
        ("核对对象.py", [PY, "-B", "-X", "utf8", str(HERE / "核对对象.py")], "核对对象-输出.txt"),
        ("核对接口清单-改动调用点样例", [PY, "-B", "-X", "utf8", str(HERE / "核对接口清单.py"), FIX1], "核对-改动调用点样例-输出.txt"),
        ("核对接口清单-删接口样例", [PY, "-B", "-X", "utf8", str(HERE / "核对接口清单.py"), FIX2], "核对-删接口样例-输出.txt"),
        ("核对接口清单-源清单", [PY, "-B", "-X", "utf8", str(HERE / "核对接口清单.py"), G36], "核对源清单-输出.txt"),
        ("汇总核对.py", [PY, "-B", "-X", "utf8", str(HERE / "汇总核对.py")], ""),
    ]:
        info, _ = run(cmd, out)
        log["steps"].append({"step": label, **info})
    info, out3 = run([PY, "-B", "-X", "utf8", str(HERE / "调用被删接口.py")])
    (HERE / "调用记录-TC-GJ-36-03.jsonl").write_text(out3, encoding="utf-8")
    log["steps"].append({"step": "调用被删接口.py", **info})
    info, out6 = run([PY, "-B", "-X", "utf8", str(HERE / "调用参数不符.py")])
    (HERE / "调用记录-TC-GJ-36-06.jsonl").write_text(out6, encoding="utf-8")
    log["steps"].append({"step": "调用参数不符.py", **info})
    for label, cmd, out in [
        ("计时注入.py", [PY, "-B", "-X", "utf8", str(HERE / "计时注入.py")], ""),
        ("替换回归 source", [PY, "-B", "-X", "utf8", str(HERE / "替换回归.py"), "source"], "替换回归-源-输出.txt"),
        ("替换回归 stub", [PY, "-B", "-X", "utf8", str(HERE / "替换回归.py"), "stub"], "替换回归-桩-输出.txt"),
    ]:
        info, _ = run(cmd, out)
        log["steps"].append({"step": label, **info})

    (HERE / "重做10-运行记录.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(log, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
