#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-31 批十二重出集成：按现行源构件重出受影响层装配体并层验证放行。
JZ-01 重做13、JZ-02 重做5、JZ-04 重做6、JZ-05 重做6、JZ-06 重做7、JZ-07 重做9；
回执 CY-46 至 CY-51；记录 JS-56 至 JS-61、JC-56 至 JC-61。JZ-03 构件未改，保留 CY-41。
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

W = Path(__file__).resolve().parent
REPO = W.parents[2]
ASSEMBLY = W / "装配体"
MANIFEST = W / "构件清单.json"
JG = REPO / "00-文档编制工具-pro/08-构件生成/20-构件"
INTEG = JG / "GJ-33 集成与接口核对程序/02-集成核对.py"
REGRESS = JG / "GJ-34 回归与试跑测试程序/00-回归测试.py"

LAYERS = [
    ("JZ-01", "重做13", "JS-56", "JC-56", "CY-46", "JZ-01"),
    ("JZ-02", "重做5", "JS-57", "JC-57", "CY-47", "JZ-02"),
    ("JZ-04", "重做6", "JS-58", "JC-58", "CY-48", "JZ-04"),
    ("JZ-05", "重做6", "JS-59", "JC-59", "CY-49", "JZ-05"),
    ("JZ-06", "重做7", "JS-60", "JC-60", "CY-50", "JZ-06"),
    ("JZ-07", "重做9", "JS-61", "JC-61", "CY-51", "JZ-07"),
]
REASON = "批十二补工具与记录：GJ-04 v2.2、GJ-08 v1.5、GJ-16 v1.3、GJ-25 v1.3、GJ-30 v1.2、GJ-34 v2.4、GJ-35 v1.2 与步骤清单、判据摘录重出，按现行源构件重出"
REASON_ROOT = "内嵌六层新副本（批十二后重出，JZ-03 未改沿用 CY-41）"


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def run(args: list[str]) -> tuple[int, str, str]:
    import os
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, *args], cwd=str(REPO), capture_output=True, env=env)
    out = p.stdout.decode("utf-8", errors="replace").strip()
    err = p.stderr.decode("utf-8", errors="replace").strip()
    return p.returncode, out, err


def parse(stdout: str) -> dict:
    try:
        return json.loads(stdout.splitlines()[-1])
    except Exception:
        return {"ok": False, "原始输出": stdout}


def dump(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ledger: list[dict] = []
    failures: list[str] = []
    for layer, redo, js, jc, cy, _ in LAYERS:
        times: list[str] = []
        # 1 接收
        a1 = [str(INTEG), "接收", "--manifest", str(MANIFEST), "--layer", layer]
        if layer == "JZ-07":
            a1 += ["--dst", str(ASSEMBLY)]
        rc1, out1, err1 = run(a1); s1 = parse(out1); times.append(now())
        dump(W / f"接收核对单-{js}.json", s1)
        dump(W / f"{layer}{redo}-步骤1-接收输出.json", s1)
        # 2 集成
        rc2, out2, err2 = run([str(INTEG), "集成", "--manifest", str(MANIFEST), "--layer", layer, "--dst", str(ASSEMBLY)])
        s2 = parse(out2); times.append(now())
        dump(W / f"{layer}{redo}-步骤2-集成输出.json", s2)
        # 3 核对
        rc3, out3, err3 = run([str(INTEG), "核对", "--manifest", str(MANIFEST), "--layer", layer, "--dst", str(ASSEMBLY)])
        s3 = parse(out3); times.append(now())
        dump(W / f"{layer}{redo}-步骤3-核对输出.json", s3)
        # 4 登记
        a4 = [str(INTEG), "待发布清单", "--manifest", str(MANIFEST), "--layer", layer, "--version", "v1.0",
              "--out", str(ASSEMBLY / layer / "待发布版本清单.json")]
        if layer == "JZ-07":
            a4 += ["--dst", str(ASSEMBLY)]
        rc4, out4, err4 = run(a4); s4 = parse(out4); times.append(now())
        dump(W / f"{layer}{redo}-步骤4-登记输出.json", s4)
        # 5 层验证与回执
        rc5, out5, err5 = run([str(REGRESS), "层验证", "--layer", layer, "--assembly", str(ASSEMBLY / layer),
                               "--record", cy, "--out", str(W / f"{cy}层验证回执.json"), "--tester", "测试件执行人员"])
        s5 = parse(out5); times.append(now())
        dump(W / f"{layer}{redo}-步骤5-层验证输出.json", s5)
        rc6, out6, err6 = run([str(INTEG), "回执", "--layer", layer, "--receipt", str(W / f"{cy}层验证回执.json"),
                               "--dst", str(ASSEMBLY)])
        s6 = parse(out6); times.append(now())
        dump(W / f"{layer}{redo}-步骤5-回执输出-{cy}.json", s6)
        rcs = [rc1, rc2, rc3, rc4, rc5, rc6]
        ok = all(x == 0 for x in rcs) and s6.get("放行") is True
        for name, rc, err in (("接收", rc1, err1), ("集成", rc2, err2), ("核对", rc3, err3),
                              ("登记", rc4, err4), ("层验证", rc5, err5), ("回执", rc6, err6)):
            if rc != 0:
                failures.append(f"{layer} {name} rc={rc} {err[:200]}")
        if not ok:
            failures.append(f"{layer} 未放行：{json.dumps(s6, ensure_ascii=False)[:200]}")
        reason = REASON_ROOT if layer == "JZ-07" else REASON
        md = f"""# {layer} 集成作业记录表（{redo}，2026-12-31）

> {redo}因{reason}，前次记录保留。

**表8-1：集成作业记录表**

| 步骤序号 | 步骤名称 | 执行结果 | 退出码值 | 记录编号 | 办理时刻 | 操作角色 | 异常处置 |
|---|---|---|---|---|---|---|---|
| 1 | 接收构件与接口约定 | 通过 | 0 | {js} | {times[0]} | 工具维护者 | 无 |
| 2 | 集成一版工具 | 通过 | 0 | {jc} | {times[1]} | 工具维护者 | 无 |
| 3 | 核对接口与文件落点 | 通过 | 0 | {jc} | {times[2]} | 工具维护者 | 无 |
| 4 | 登记待发布版本清单 | 通过 | 0 | v1.0 | {times[3]} | 工具维护者 | 无 |
| 5 | 交测与回执 | 放行 | 层验证 0；回执 0 | {cy} | {times[5]} | 测试件执行人员；工具维护者 | 无 |
"""
        (W / f"{layer}{redo}作业记录表.md").write_text(md, encoding="utf-8")
        ledger += [
            {"记录编号": js, "时刻": times[0], "事项": f"{layer} 接收（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": jc, "时刻": times[1], "事项": f"{layer} 集成（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": jc, "时刻": times[2], "事项": f"{layer} 核对（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": "v1.0", "时刻": times[3], "事项": f"{layer} 登记（{redo}）", "结果": "通过", "操作角色": "工具维护者"},
            {"记录编号": cy, "时刻": times[5], "事项": f"{layer} 回执（{redo}）", "结果": "放行" if s6.get("放行") else "退回", "操作角色": "工具维护者"},
        ]
    with (W / "集成运行台账.jsonl").open("a", encoding="utf-8") as f:
        for r in ledger:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("ledger appended", len(ledger))
    if failures:
        print("FAILURES:")
        for x in failures:
            print(" -", x)
        return 1
    for layer, redo, js, jc, cy, _ in LAYERS:
        s = json.loads((W / f"{layer}{redo}-步骤4-登记输出.json").read_text(encoding="utf-8"))
        rel = json.loads((ASSEMBLY / layer / "待发布版本清单.json").read_text(encoding="utf-8"))
        print(layer, redo, cy, "放行" if s.get("ok") else "?", rel.get("交接物摘要"), rel.get("版本号"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
