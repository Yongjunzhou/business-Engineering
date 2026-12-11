#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交确认核对：7.3 须有确认件，确认时刻不晚于提交，且绑确认事件。

核四件：
1. 步目录有「提交确认.md」，六项齐：问句、确认人、确认日期、确认时刻、答复、提交号。
2. 答复写明继续、可以、同意、好或 OK。
3. 提交号在仓里找得到，且提交时刻不早于确认时刻。
4. 确认事件台账有本步一条，绑本步结果件指纹。

用法：python 55-提交确认核对.py <D-1-3 文件> [--task-root <根>]
退出码：0 过；1 失败；2 用法错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ROOT, ensure_utf8, read_text  # noqa: E402

REQUIRED = ("问句", "确认人", "确认日期", "确认时刻", "答复", "提交号")
AFFIRM = ("继续", "可以", "同意", "好", "ok", "okay", "批准")


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--task-root", default="")
    args = ap.parse_args()

    p = Path(args.result)
    if not p.is_file():
        print(f"结果件不存在：{p}")
        return 2
    step = p.parent
    root = Path(args.task_root) if args.task_root else step.parent
    conf = step / "提交确认.md"
    fails: list[str] = []

    if not conf.is_file():
        print("[FAIL] 缺提交确认.md")
        return 1
    data = {}
    for line in read_text(conf).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and (cells[0] in REQUIRED or cells[0] == "补记说明"):
            data[cells[0]] = cells[1]
    miss = [k for k in REQUIRED if not data.get(k)]
    if miss:
        fails.append("提交确认缺项：" + "、".join(miss))

    answer = data.get("答复", "")
    if answer and not any(a in answer.lower() for a in AFFIRM):
        fails.append(f"答复未写明肯定：{answer}")

    sha = data.get("提交号", "").strip().strip("`")
    if sha and not re.fullmatch(r"[0-9a-fA-F]{7,40}", sha):
        fails.append(f"提交号不合法：{sha}")
    elif sha:
        r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{sha}^{{commit}}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fails.append(f"提交号在仓里找不到：{sha}")
        else:
            ct = subprocess.run(["git", "-C", str(ROOT), "show", "-s", "--format=%ci", sha],
                                capture_output=True, text=True, encoding="utf-8").stdout.strip()
            try:
                cdt = datetime.fromisoformat(ct.rsplit(" ", 1)[0])
            except Exception:
                cdt = None
            try:
                adt = datetime.fromisoformat(f"{data.get('确认日期')} {data.get('确认时刻')}")
            except Exception:
                adt = None
            if cdt and adt and adt > cdt:
                fails.append(f"确认时刻晚于提交：{adt} > {cdt}")
        if sha not in read_text(p):
            fails.append(f"结果件未记提交号：{sha}")

    fp = hashlib.sha256(p.read_bytes()).hexdigest()[:8]
    ev = root / "确认事件.jsonl"
    hit = False
    if ev.is_file():
        for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if (d.get("event") == "confirm" and str(d.get("step")) == step.name
                    and str(d.get("artifact_fp")) == fp):
                hit = True
                break
    if not hit:
        fails.append(f"缺绑定本步的确认事件：{step.name} {fp}")

    note = data.get("补记说明", "")
    if note:
        print(f"[WARN] 补记：{note}")

    for f in fails:
        print(f"[FAIL] {f}")
    print(f"确认件 {conf.name}，提交 {sha or '空'}，事件 {'有' if hit else '无'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
