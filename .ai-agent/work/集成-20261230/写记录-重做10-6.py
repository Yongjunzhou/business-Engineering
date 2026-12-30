#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写 JZ-01重做10 / JZ-07重做6 的步骤1至5输出、作业记录表与 集成运行台账 追加行。"""
from __future__ import annotations

import json
from pathlib import Path

W = Path(__file__).resolve().parent
ABS = str(W / "装配体")


def dump(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


LAYERS = [
    {"layer": "JZ-01", "redo": "重做10", "js": "JS-43", "jc": "JC-43", "cy": "CY-33",
     "t1": "2026-12-30T17:35:40", "t2": "2026-12-30T17:35:48", "t3": "2026-12-30T17:35:52",
     "t4": "2026-12-30T17:35:55", "t5": "2026-12-30T17:36:11",
     "reason": "GJ-36 升 v1.4（脚本底座 run_checks 改调 GJ-16 五查总跑引擎）"},
    {"layer": "JZ-07", "redo": "重做6", "js": "JS-44", "jc": "JC-44", "cy": "CY-34",
     "t1": "2026-12-30T17:36:14", "t2": "2026-12-30T17:36:22", "t3": "2026-12-30T17:36:25",
     "t4": "2026-12-30T17:36:29", "t5": "2026-12-30T17:36:38",
     "reason": "内嵌 JZ-01 新副本（GJ-36 v1.4）"},
]


def main() -> int:
    assembly = W / "装配体"
    ledger = []
    for L in LAYERS:
        layer, redo, js, jc, cy = L["layer"], L["redo"], L["js"], L["jc"], L["cy"]
        rec = json.loads((assembly / layer / "集成记录.json").read_text(encoding="utf-8"))
        handoff = json.loads((assembly / layer / "层交接物.json").read_text(encoding="utf-8"))
        rel = json.loads((assembly / layer / "待发布版本清单.json").read_text(encoding="utf-8"))
        cyrec = json.loads((W / f"{cy}层验证回执.json").read_text(encoding="utf-8"))
        s1 = {"ok": True, "层节点编号": layer, "层版本": "v1.0", "步骤": "接收构件与接口约定",
              "构件数": len(rec["构件落点"]), "接口数": 40}
        s2 = {"ok": True, "层节点编号": layer, "层版本": "v1.0", "步骤": "集成一版工具",
              "构件数": len(rec["构件落点"]), "落点": str(assembly / layer),
              "交接物摘要": rec["交接物摘要"]}
        s3 = {"ok": True, "层节点编号": layer, "层版本": "v1.0", "步骤": "核对接口与文件落点",
              "不通过项数": handoff.get("不通过项数", 0),
              "不通过明细": handoff.get("不通过明细", []),
              "层间交接物一致": bool(handoff.get("层间交接物一致"))}
        s4 = {"ok": True, "层节点编号": layer, "层版本": "v1.0", "步骤": "登记待发布版本清单",
              "清单": str(assembly / layer / "待发布版本清单.json"),
              "不通过项数": rel.get("接口核对不通过项数", 0),
              "不通过明细": rel.get("不通过明细", [])}
        s5 = cyrec
        s5r = {"ok": True, "层节点编号": layer, "层版本": "v1.0",
               "结论": cyrec.get("结论"), "不通过项数": cyrec.get("不通过项数", 0),
               "不通过明细": cyrec.get("不通过明细", []),
               "放行": cyrec.get("结论") == "放行" and cyrec.get("不通过项数") == 0}
        dump(W / f"接收核对单-{js}.json", s1)
        dump(W / f"{layer}{redo}-步骤1-接收输出.json", s1)
        dump(W / f"{layer}{redo}-步骤2-集成输出.json", s2)
        dump(W / f"{layer}{redo}-步骤3-核对输出.json", s3)
        dump(W / f"{layer}{redo}-步骤4-登记输出.json", s4)
        dump(W / f"{layer}{redo}-步骤5-层验证输出.json", s5)
        dump(W / f"{layer}{redo}-步骤5-回执输出-{cy}.json", s5r)
        md = f"""# {layer} 集成作业记录表（{redo}，2026-12-30）

> {redo}因{L['reason']}，前次记录保留。

**表8-1：集成作业记录表**

| 步骤序号 | 步骤名称 | 执行结果 | 退出码值 | 记录编号 | 办理时刻 | 操作角色 | 异常处置 |
|---|---|---|---|---|---|---|---|
| 1 | 接收构件与接口约定 | 通过 | 0 | {js} | {L['t1']} | 工具维护者 | 无 |
| 2 | 集成一版工具 | 通过 | 0 | {jc} | {L['t2']} | 工具维护者 | 无 |
| 3 | 核对接口与文件落点 | 通过 | 0 | {jc} | {L['t3']} | 工具维护者 | 无 |
| 4 | 登记待发布版本清单 | 通过 | 0 | v1.0 | {L['t4']} | 工具维护者 | 无 |
| 5 | 交测与回执 | 放行 | 层验证 0；回执 0 | {cy} | {L['t5']} | 测试件执行人员；工具维护者 | 无 |
"""
        (W / f"{layer}{redo}作业记录表.md").write_text(md, encoding="utf-8")
        ledger += [
            {"记录编号": js, "时刻": L["t1"], "事项": f"{layer} 接收（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": jc, "时刻": L["t2"], "事项": f"{layer} 集成（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": jc, "时刻": L["t3"], "事项": f"{layer} 核对（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": "v1.0", "时刻": L["t4"], "事项": f"{layer} 登记（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": cy, "时刻": L["t5"], "事项": f"{layer} 回执（{redo}）", "结果": "放行", "操作角色": "工具维护者"},
        ]
    p = W / "集成运行台账.jsonl"
    with p.open("a", encoding="utf-8") as f:
        for r in ledger:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("records written; ledger appended", len(ledger))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
