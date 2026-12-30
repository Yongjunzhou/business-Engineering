#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收尾清理：从共享 .ai-agent/work/.运行态/占用.json 中清掉 测试-GJ-08 作业根条目，并写记录。"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = REPO / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-08"
EVID = REPO / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "GJ-08"
sys.path.insert(0, str(REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"))
import 脚本底座 as SB  # noqa: E402

d = SB.read_claims(WORK)
docs = d.get("documents") or {}
ours = [k for k in docs if "测试-GJ-08" in k or "测试-GJ-08" in str(docs[k].get("task_root", ""))]
before = len(docs)
kept = {k: v for k, v in docs.items() if k not in set(ours)}
d["documents"] = kept
SB.write_claims(d, WORK)
after = len(SB.read_claims(WORK).get("documents") or {})
lines = [
    "收尾清理：共享运行态 .ai-agent/work/.运行态/占用.json 中本作业根（.ai-agent/work/测试-20261230/测试-GJ-08）条目清理记录（重做2）",
    f"清理前占用条目总数：{before}；其中本作业根（测试-GJ-08/样例-重做）共 {len(ours)} 条",
    f"清理后占用条目总数：{after}；本作业根剩余条目：{len(ours) - (before - after)}",
    "说明：只清共享占用.json 中本作业根条目；夹具目录与状态文件（含活动批次，owner 会话甲/会话乙）保留原样，未改任何源构件文件。",
]
(EVID / "收尾清理-共享占用-重做2.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
