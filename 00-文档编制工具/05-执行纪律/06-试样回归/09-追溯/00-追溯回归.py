#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""追溯边表回归：生成与核对正样必过，四类负样必拦。

用法：python 00-追溯回归.py
退出码：0 全部符合预期；1 有不符合。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
CHECK = TOOL / "01-工作脚本" / "03-逐步执行" / "64-追溯核对.py"


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CHECK)] + args,
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)


def case(name: str, doc: dict, tmp: Path, want: int) -> int:
    p = tmp / f"{name}.json"
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    r = run(["核对", "--edges", str(p)])
    ok = r.returncode == want
    print(f"{'PASS' if ok else 'FAIL'}  {name}  期望 {want}，实际 {r.returncode}")
    if not ok:
        for line in (r.stdout or "").splitlines()[-6:]:
            print("    " + line)
    return 0 if ok else 1


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="trace-"))
    edge = tmp / "edge.json"
    r = run(["生成", "--out", str(edge)])
    if r.returncode != 0:
        print("FAIL  生成  期望 0，实际", r.returncode)
        return 1
    print("PASS  生成  期望 0，实际 0")
    r = run(["核对", "--edges", str(edge)])
    print(f"{'PASS' if r.returncode == 0 else 'FAIL'}  正样  期望 0，实际 {r.returncode}")
    bad = 0 if r.returncode == 0 else 1

    doc = json.loads(edge.read_text(encoding="utf-8"))

    # 一 条款锚不符
    d1 = json.loads(json.dumps(doc))
    for e in d1["edges"]:
        if e.get("type") == "引用":
            e["anchor"] = "deadbeef"
            break
    bad += case("锚不符", d1, tmp, 1)

    # 二 步不存在
    d2 = json.loads(json.dumps(doc))
    d2["edges"].append({"type": "引用", "from": "clause:7.1.1",
                        "to": "step:99.9", "anchor": "", "source": "负样"})
    bad += case("步不存在", d2, tmp, 1)

    # 三 件无检测器
    d3 = json.loads(json.dumps(doc))
    item = next(e["to"] for e in d3["edges"] if e.get("type") == "产出")
    d3["edges"] = [e for e in d3["edges"]
                   if not (e.get("type") == "核" and e.get("from") == item)]
    bad += case("件无检测器", d3, tmp, 1)

    # 四 检测器缺证
    d4 = json.loads(json.dumps(doc))
    d4["edges"] = [e for e in d4["edges"]
                   if not (e.get("type") == "证"
                           and e.get("from") == "detector:59-完成声明核对.py")]
    bad += case("检测器缺证", d4, tmp, 1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
