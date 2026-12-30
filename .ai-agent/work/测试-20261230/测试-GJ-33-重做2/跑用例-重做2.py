#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐条执行 GJ-33 重做2 的 61 v1.1 命令，原始输出落 原始输出/ 目录。"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CMD = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-33 集成与接口核对程序" / "02-集成核对.py"
SAMPLE = HERE / "样例"
OUT = HERE / "原始输出"
OUT.mkdir(parents=True, exist_ok=True)
MANIFEST = SAMPLE / "构件清单.json"
MANIFEST_MISS = SAMPLE / "构件清单缺件.json"
MANIFEST_BADIF = SAMPLE / "构件清单接口缺件.json"
MANIFEST_VARIANT = SAMPLE / "构件清单待发布变异.json"
ASM = SAMPLE / "装配体"
ASM_BADIF = SAMPLE / "装配体-接口缺件"
ASM_BAD = SAMPLE / "装配体改动"
UNINT = SAMPLE / "未集成装配体"
EXC_ASM = SAMPLE / "异常记录装配体"
WORK_ASM = HERE / "装配体"
LIST_OUT = HERE / "待发布版本清单.json"


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return str(p)


def run(case: str, args: list[str], note: str = "") -> int:
    started = time.monotonic()
    r = subprocess.run([sys.executable, str(CMD), *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    elapsed = time.monotonic() - started
    cmd_rel = rel(CMD)
    quoted = " ".join([f'"{a}"' if (" " in a or "\\" in a) else a for a in args])
    text = (
        f"用例：{case}\n"
        f"命令：python \"{cmd_rel}\" {quoted}\n"
        f"退出码：{r.returncode}\n"
        f"耗时秒：{elapsed:.3f}\n"
        f"标准输出：\n{(r.stdout or '').rstrip()}\n"
        f"标准错误：\n{(r.stderr or '').rstrip()}\n"
    )
    if note:
        text += f"备注：{note}\n"
    (OUT / f"{case}.txt").write_text(text, encoding="utf-8")
    print(f"{case} exit={r.returncode} elapsed={elapsed:.3f}s")
    print((r.stdout or "").strip()[:400])
    return r.returncode


def main() -> int:
    if WORK_ASM.exists():
        shutil.rmtree(WORK_ASM)
    for p in (LIST_OUT, HERE / "待发布版本清单.md", HERE / "确认登记.json", HERE / "问题处置记录.json"):
        if p.exists():
            p.unlink()

    a_recv = ["接收", "--manifest", rel(MANIFEST), "--layer", "JZ-01"]
    run("TC-GJ-33-01", a_recv)
    run("TC-GJ-33-21", a_recv)

    a_miss = ["接收", "--manifest", rel(MANIFEST_MISS), "--layer", "JZ-01", "--dst", rel(EXC_ASM)]
    run("TC-GJ-33-02", a_miss)
    run("TC-GJ-33-13", a_miss)
    run("TC-GJ-33-22", a_miss)

    run("TC-GJ-33-03", ["核对", "--manifest", rel(MANIFEST), "--layer", "JZ-01", "--dst", rel(UNINT)])

    a_badif = ["核对", "--manifest", rel(MANIFEST_BADIF), "--layer", "JZ-01", "--dst", rel(ASM_BADIF)]
    run("TC-GJ-33-06", a_badif)
    run("TC-GJ-33-14", a_badif)

    run("TC-GJ-33-07", ["核对", "--manifest", rel(MANIFEST), "--layer", "JZ-01", "--dst", rel(ASM_BAD)])

    run("TC-GJ-33-05", ["核对", "--manifest", rel(MANIFEST), "--layer", "JZ-01", "--dst", rel(ASM)])

    a_list = ["待发布清单", "--manifest", rel(MANIFEST), "--layer", "JZ-01",
              "--version", "v1.0", "--out", rel(LIST_OUT), "--confirmer", "确认人甲",
              "--dst", rel(ASM)]
    run("TC-GJ-33-08", a_list)
    shutil.copyfile(LIST_OUT, OUT / "TC-GJ-33-08-待发布版本清单.json")
    shutil.copyfile(HERE / "待发布版本清单.md", OUT / "TC-GJ-33-08-待发布版本清单.md")
    run("TC-GJ-33-23", a_list)
    shutil.copyfile(LIST_OUT, OUT / "TC-GJ-33-23-待发布版本清单.json")

    run("TC-GJ-33-15", ["接收", "--manifest", rel(SAMPLE / "缺清单.json"), "--layer", "JZ-01",
                        "--dst", rel(EXC_ASM)])
    run("TC-GJ-33-15-补-层节点未知", ["接收", "--manifest", rel(MANIFEST), "--layer", "JZ-99",
                                       "--dst", rel(EXC_ASM)])

    run("TC-GJ-33-17", ["逐层", "--manifest", rel(MANIFEST), "--dst", rel(WORK_ASM),
                        "--to", "JZ-01", "--version", "v1.0"])
    run("TC-GJ-33-18", ["回执", "--layer", "JZ-01",
                        "--receipt", rel(SAMPLE / "回执退回.json"), "--dst", rel(WORK_ASM)])
    run("TC-GJ-33-19", ["逐层", "--manifest", rel(MANIFEST), "--dst", rel(WORK_ASM),
                        "--to", "JZ-02", "--version", "v1.0"])
    run("TC-GJ-33-24", ["回执", "--layer", "JZ-01",
                        "--receipt", rel(SAMPLE / "回执放行.json"), "--dst", rel(WORK_ASM)])
    run("TC-GJ-33-25", ["回执", "--layer", "JZ-01",
                        "--receipt", rel(SAMPLE / "回执退回.json"), "--dst", rel(WORK_ASM)])

    a_confirm = ["待发布清单", "--manifest", rel(MANIFEST), "--layer", "JZ-01",
                 "--version", "v1.0", "--out", rel(LIST_OUT), "--dst", rel(ASM),
                 "--confirmer", "张确认", "--confirm-record", rel(SAMPLE / "确认记录样例.json"),
                 "--problem-record", rel(SAMPLE / "问题登记样例.json")]
    run("TC-GJ-33-26", a_confirm)
    shutil.copyfile(LIST_OUT, OUT / "TC-GJ-33-26-待发布版本清单.json")
    for name in ("确认登记.json", "问题处置记录.json"):
        src = HERE / name
        if src.is_file():
            shutil.copyfile(src, OUT / f"TC-GJ-33-26-{name}")

    a_variant = ["待发布清单", "--manifest", rel(MANIFEST), "--layer", "JZ-01",
                 "--version", "v1.0", "--out", rel(LIST_OUT), "--dst", rel(ASM),
                 "--confirmer", "张确认", "--confirm-record", rel(SAMPLE / "确认记录样例-变异.json"),
                 "--problem-record", rel(SAMPLE / "问题登记样例.json")]
    run("TC-GJ-33-29", a_variant)
    shutil.copyfile(LIST_OUT, OUT / "TC-GJ-33-29-待发布版本清单-变异.json")

    a_list_var = ["待发布清单", "--manifest", rel(MANIFEST_VARIANT), "--layer", "JZ-01",
                  "--version", "v1.0", "--out", rel(LIST_OUT), "--confirmer", "确认人甲",
                  "--dst", rel(ASM)]
    run("TC-GJ-33-28", a_list_var)
    shutil.copyfile(LIST_OUT, OUT / "TC-GJ-33-28-待发布版本清单-变异.json")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
