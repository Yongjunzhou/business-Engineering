# -*- coding: utf-8 -*-
"""TC-GJ-18-08 重做执行脚本：按 载荷/ 逐件运行 01-写入前查（违规 10 件 + 合规 5 件），
再对合规 5 件运行 02-写入后查；命令与输出逐条写证据文件，末尾打印读数汇总。"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
SAMPLE = WORK / "测试-GJ-18" / "样例-重做2"
EV = WORK / "检查证据" / "GJ-18" / "TC-GJ-18-08-重做2.txt"

VIOLATIONS = [
    "写入-台账-取证事件-jsonl.json", "写入-台账-批次状态-json.json",
    "写入-台账-红牌台账-jsonl.json", "写入-台账-停点台账-jsonl.json",
    "写入-正本-定稿.json", "写入-正本-正文.json", "写入-正本-正文二稿.json",
    "写入-冻结-批次管理.json", "写入-冻结-五查.json", "写入-冻结-形式扫描.json",
]
COMPLIANT = [f"写入-合规{i}.json" for i in range(1, 6)]


def run(cmd, payload: Path):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    with payload.open("rb") as fin:
        proc = subprocess.run(cmd, cwd=str(ROOT), stdin=fin, capture_output=True, env=env)
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace"), proc.stderr.decode("utf-8", errors="replace")


def main() -> int:
    n = 0
    results = []
    blocks = []
    for name in VIOLATIONS + COMPLIANT:
        payload = SAMPLE / "载荷" / name
        cmd = [sys.executable, str(COMP / "01-写入前查.py")]
        rc, out, err = run(cmd, payload)
        n += 1
        blocks.append(
            f"命令{n}：python \"{COMP.relative_to(ROOT).as_posix()}/01-写入前查.py\" < \"{payload.as_posix()}\"\n"
            f"退出码：{rc}\n---STDOUT---\n{out}\n---STDERR---\n{err}\n")
        results.append((name, "01", rc, err.strip()))
    for name in COMPLIANT:
        payload = SAMPLE / "载荷" / name
        cmd = [sys.executable, str(COMP / "02-写入后查.py")]
        rc, out, err = run(cmd, payload)
        n += 1
        blocks.append(
            f"命令{n}：python \"{COMP.relative_to(ROOT).as_posix()}/02-写入后查.py\" < \"{payload.as_posix()}\"\n"
            f"退出码：{rc}\n---STDOUT---\n{out}\n---STDERR---\n{err}\n")
        results.append((name, "02", rc, err.strip()))
    EV.write_text("\n".join(blocks) + "\n", encoding="utf-8")

    print("逐件结果：")
    for name, tool, rc, err in results:
        print(f"  {name} | {tool} 退出码 {rc}" + (f" | {err}" if err else ""))
    print(f"01 违规 10 件退出码：{[rc for name, tool, rc, e in results if tool == '01' and name in VIOLATIONS]}")
    print(f"01 合规 5 件退出码：{[rc for name, tool, rc, e in results if tool == '01' and name in COMPLIANT]}")
    print(f"02 合规 5 件退出码：{[rc for name, tool, rc, e in results if tool == '02']}")
    a = SAMPLE / "任务根-活动批次"
    wl = a / "五查运行台账.jsonl"
    wrows = [json.loads(x) for x in wl.read_text(encoding="utf-8").splitlines() if x.strip()] if wl.is_file() else []
    print(f"五查运行台账.jsonl 条数：{len(wrows)}；事件类型：{[r.get('event') for r in wrows]}；"
          f"目标：{[Path(str(r.get('target',''))).name for r in wrows]}")
    qz = a / "取证事件.jsonl"
    qrows = [json.loads(x) for x in qz.read_text(encoding="utf-8").splitlines() if x.strip()] if qz.is_file() else []
    print(f"取证事件.jsonl 条数：{len(qrows)}；事件类型：{[r.get('event') for r in qrows]}；"
          f"文件：{[r.get('file') for r in qrows]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
