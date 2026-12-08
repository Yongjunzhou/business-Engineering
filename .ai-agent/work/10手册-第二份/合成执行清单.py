#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按绑定表把 00 号 49 步与本类 14 步合成执行清单（实例件）。

来源：00 号附录 C 表C.1 与 10 号 5.8 表5-1；合并不改任何一行的内容，只排序与落来源。
插入位置：关四 4.3 之后插 5.4-01 至 5.4-10；关七 7.2 之后插 5.7-01 至 5.7-04。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path("00-文档编制工具/05-执行纪律").resolve()))
from _common import find_table, parse_tables, read_text, row_get, sha8  # noqa: E402

G00 = Path("00-文档编制工具/00-指南手册/00-文档编制通用指南.md")
G10 = Path("00-文档编制工具/00-指南手册/10-报告编制手册编制指南.md")
M10 = Path(".ai-agent/work/10手册-第二份/manifests/10-报告编制手册.json")
OUT = Path(".ai-agent/work/10手册-第二份/manifests/10-报告编制手册-执行清单.json")

# 10 号步号前缀到关号
OWNER_GUAN = {"5.4": 4, "5.7": 7}
INSERT_AFTER = {"4.3": ["5.4-01", "5.4-02", "5.4-03", "5.4-04", "5.4-05",
                        "5.4-06", "5.4-07", "5.4-08", "5.4-09", "5.4-10"],
                "7.2": ["5.7-01", "5.7-02", "5.7-03", "5.7-04"]}


def general_steps() -> list[dict]:
    t = find_table(parse_tables(read_text(G00)), "步号", "步骤名称")
    assert t, "00 号未找到步骤表"
    out = []
    for ln, cells in t["rows"]:
        sid = row_get(cells, t["header"], "步号").strip()
        if not sid:
            continue
        raw = row_get(cells, t["header"], "输入")
        out.append({
            "id": sid,
            "name": row_get(cells, t["header"], "步骤名称").strip(),
            "action": row_get(cells, t["header"], "动作").strip(),
            "inputs": [x.strip() for x in raw.replace("；", ";").split(";") if x.strip()],
            "outputs": [row_get(cells, t["header"], "产出").strip()],
            "criteria": {"line": ln,
                         "quote": row_get(cells, t["header"], "步骤名称").strip(),
                         "clause": row_get(cells, t["header"], "判据").strip()},
            "source": "00 号附录 C 表C.1",
            "guan": int(sid.split(".")[0]),
        })
    return out


def owner_steps() -> dict[str, dict]:
    m = json.loads(M10.read_text(encoding="utf-8"))
    out = {}
    for s in m["steps"]:
        guan = OWNER_GUAN[s["id"].rsplit("-", 1)[0]]
        out[s["id"]] = dict(s, source="10 号 5.8 表5-1", guan=guan)
    assert len(out) == 14, f"本类步数 {len(out)}，应为 14"
    return out


def main() -> int:
    gen = general_steps()
    own = owner_steps()
    merged = []
    used = set()
    for s in gen:
        merged.append(s)
        for extra in INSERT_AFTER.get(s["id"], []):
            merged.append(own[extra])
            used.add(extra)
    missing = set(own) - used
    assert not missing, f"未插入的步：{missing}"
    assert len(merged) == 63, f"合并 {len(merged)} 步，应为 63"

    payload = {
        "guide": {
            "path": str(G10).replace("\\", "/"),
            "fp": sha8(G10),
            "lines": len(read_text(G10).splitlines()),
        },
        "profile": "10-报告编制手册-第二份试点",
        "kind": "执行清单（实例件，半绑定：输入栏留逻辑件名，发卡时按步绑行段）",
        "binding": {
            "general": {"path": str(G00).replace("\\", "/"), "fp": sha8(G00),
                        "steps": len(gen)},
            "owner": {"path": str(M10).replace("\\", "/"), "steps": len(own)},
            "insert_after": INSERT_AFTER,
        },
        "steps": merged,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"合并 {len(merged)} 步：通用 {len(gen)}，本类 {len(own)}")
    print(f"指南指纹 {payload['guide']['fp']}；通用指纹 {payload['binding']['general']['fp']}")
    print(f"已写 {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
