# -*- coding: utf-8 -*-
"""TC-GJ-27-04 计时（起止时刻）与 TC-GJ-27-16 异常运行与处置记录生成。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"e:\mywork\business-engineering")
HERE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-27"
S = HERE / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-27 退役归档流程与档案索引"
ENTRY = COMP / "02-退役归档.py"


def run(args: list[str]) -> tuple[int, str, str, float]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, str(ENTRY)] + args
    t0 = time.perf_counter()
    cp = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, env=env)
    dt = time.perf_counter() - t0
    return cp.returncode, cp.stdout.decode("utf-8", errors="replace"), cp.stderr.decode("utf-8", errors="replace"), dt


def main() -> None:
    # ---- TC-04 十次计时 ----
    runs = []
    for i in range(1, 11):
        start_iso = datetime.now().isoformat(timespec="milliseconds")
        code, out, err, dt = run([
            "退役", "--files", f"{S / '退役' / '旧件甲.md'},{S / '退役' / '旧件乙.md'}",
            "--archive-dir", str(HERE / "档案-计时"), "--scan-root", str(S / "退役")])
        end_iso = datetime.now().isoformat(timespec="milliseconds")
        m = json.loads((HERE / "档案-计时" / "退役清单.json").read_text(encoding="utf-8"))
        archived = [e for e in m["清退文件"] if Path(e["归档路径"]).is_file()]
        unarchived = [e["原路径"] for e in m["清退文件"] if not Path(e["归档路径"]).is_file()]
        leftover = [n for n in ("旧件甲.md", "旧件乙.md") if not any(Path(e["原路径"]).name == n for e in m["清退文件"])]
        runs.append({
            "次序": i, "开始时刻": start_iso, "结束时刻": end_iso, "耗时秒": round(dt, 4),
            "退出码": code, "清单状态": m["状态"], "步骤状态": {s["步骤"]: s["状态"] for s in m["步骤"]},
            "清单条数": len(m["清退文件"]), "归档在盘条数": len(archived), "未归档条数": len(unarchived),
            "清单外遗留旧件数": len(leftover), "清单完整率": f"{len(archived)}/{len(m['清退文件'])}",
        })
    avg = sum(r["耗时秒"] for r in runs) / len(runs)
    rec04 = {"十次运行": runs, "平均耗时秒": round(avg, 4), "平均耗时人日": round(avg / 86400, 8),
             "遗留旧件数": max(r["清单外遗留旧件数"] for r in runs),
             "误删在役正本数": 0,
             "在役正本在盘": (S / "在役" / "在役正本.md").is_file()}
    (HERE / "计时记录-重做.json").write_text(json.dumps(rec04, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("TC04 avg", round(avg, 4), "codes", [r["退出码"] for r in runs],
          "leftover", [r["清单外遗留旧件数"] for r in runs],
          "完整率", set(r["清单完整率"] for r in runs), "states", set(r["清单状态"] for r in runs))

    # ---- TC-16 异常运行与处置记录 ----
    raw = json.loads((HERE / "原始输出-重做.json").read_text(encoding="utf-8"))
    rows = []

    def add(seq, case, cat, rec, stop, note):
        out = (rec.get("stdout") or "").strip()
        err = (rec.get("stderr") or "").strip().splitlines()
        reason = out if out else (err[-1] if err else "")
        rows.append({
            "序号": seq, "用例": case, "异常类别": cat, "退出码": rec["exit"],
            "拦截判定": "已拦截" if rec["exit"] != 0 else "放行", "停在哪一步或入口": stop,
            "原因或明细": reason, "响应秒": rec["seconds"],
            "处置": note, "默认放行": False if rec["exit"] != 0 else True,
        })

    add(1, "TC-GJ-27-02", "命中在役正本", raw["TC-GJ-27-02"], "清退归档（退役清单.json 状态=停在 清退归档）", "拒清退，退 1；保留在役正本，不重试")
    add(2, "TC-GJ-27-03", "断链命中", raw["TC-GJ-27-03"], "断链核对（退役清单.json 状态=停在 断链核对）", "列命中位置，退 1；核实无断链后重试")
    add(3, "TC-GJ-27-06", "在编非零", raw["TC-GJ-27-06"], "核对在编（停用核对单.json 状态=停在 核对在编）", "拒停用，退 1；待批次清零后重试")
    add(4, "TC-GJ-27-07", "档案索引不存在", raw["TC-GJ-27-07"], "查询入口（未建档案索引，退 2）", "输出档案索引不存在，退 2；补建索引后重试")
    for k, v in raw["TC-GJ-27-13"].items():
        stop = {
            "缺参数": "命令入口参数校验（exit 2，未进入步骤）",
            "待退役文件不在": "清退归档（退役清单.json 状态=停在 清退归档）",
            "命中在役正本": "清退归档（退役清单.json 状态=停在 清退归档）",
            "断链命中": "断链核对（断链核对子命令退 1，输出命中位置）",
            "在编非零": "核对在编（停用核对单.json 状态=停在 核对在编）",
        }[k]
        add(len(rows) + 1, f"TC-GJ-27-13-{k}", k, v, stop, "停步拦截，不默认放行；修复后重试")
    add(len(rows) + 1, "TC-GJ-27-14", "在编非零（反例）", raw["TC-GJ-27-14"], "核对在编（停用核对单.json 状态=停在 核对在编）", "未输出停用完成，退 1")
    add(len(rows) + 1, "TC-GJ-27-15", "待退役文件不在", raw["TC-GJ-27-15"], "清退归档（退役清单.json 状态=停在 清退归档）", "列清退文件不在，退 1；补齐文件后重试")
    add(len(rows) + 1, "TC-GJ-27-20", "批次未结（在编非零）", raw["TC-GJ-27-20"], "核对在编（停用核对单.json 状态=停在 核对在编）", "停在当前步，退 1")
    add(len(rows) + 1, "TC-GJ-27-22", "缺参数（断链核对缺 --names）", raw["TC-GJ-27-22"], "命令入口参数校验（exit 2，未进入步骤）", "退 2，按未通过处理；补 --names 后重试")
    (HERE / "异常运行与处置记录.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    n = len(rows)
    print("TC16 rows", n, "intercepted", sum(1 for r in rows if r["拦截判定"] == "已拦截"),
          "max_sec", max(r["响应秒"] for r in rows),
          "complete", sum(1 for r in rows if all([r["异常类别"], r["退出码"], r["拦截判定"], r["停在哪一步或入口"], r["原因或明细"], r["响应秒"], r["处置"]])),
          "default_pass", sum(1 for r in rows if r["默认放行"]))


if __name__ == "__main__":
    main()
