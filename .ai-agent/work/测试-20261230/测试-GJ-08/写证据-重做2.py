#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 61-构件测试用例.md 与 重做结果/TC-GJ-08-nn.json 写 检查证据/GJ-08/TC-GJ-08-nn-重做2.txt。"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = REPO / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-08"
RES = WORK / "重做结果"
CASE_MD = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-08 开工与批次管理程序" / "61-构件测试用例.md"
OUT = REPO / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "GJ-08"


def parse_cases() -> dict[str, dict]:
    text = CASE_MD.read_text(encoding="utf-8")
    sec = text.split("## 3 测试用例", 1)[1].split("## 4 ", 1)[0]
    out: dict[str, dict] = {}
    cur: dict | None = None
    for ln in sec.splitlines():
        s = ln.strip()
        if s.startswith("用例编号："):
            cur = {"用例编号": s.split("：", 1)[1].strip()}
            out[cur["用例编号"]] = cur
        elif cur is not None and any(s.startswith(k + "：") for k in ("依据编号", "用例类别", "用例名称", "测试输入", "期望结果")):
            k, v = s.split("：", 1)
            cur[k] = v.strip()
    return out


def main() -> int:
    cases = parse_cases()
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for nn in range(1, 23):
        cid = f"TC-GJ-08-{nn:02d}"
        d = json.loads((RES / f"{cid}.json").read_text(encoding="utf-8"))
        c = cases[cid]
        lines = [
            f"用例编号：{cid}",
            f"用例名称：{c.get('用例名称', '')}",
            f"依据编号：{c.get('依据编号', '')}",
            f"用例类别：{c.get('用例类别', '')}",
            f"测试输入：{c.get('测试输入', '')}",
            f"期望结果：{c.get('期望结果', '')}",
            f"操作命令：{d.get('命令', '')}",
            f"退出码：{d.get('退出码')}",
        ]
        if d.get("耗时s") is not None:
            lines.append(f"命令耗时（秒）：{d.get('耗时s')}")
        lines += [
            "---STDOUT---",
            str(d.get("stdout", "") or ""),
            "---STDERR---",
            str(d.get("stderr", "") or ""),
            "人工核对与读数：",
        ]
        for x in d.get("人工核对") or []:
            lines.append("- " + str(x))
        lines.append("数据明细（重做结果 json 摘要）：")
        lines.append(json.dumps(d.get("读数"), ensure_ascii=False))
        lines.append(f"判定：{d.get('判定', '')}")
        (OUT / f"{cid}-重做2.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        n += 1
    print("written", n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
