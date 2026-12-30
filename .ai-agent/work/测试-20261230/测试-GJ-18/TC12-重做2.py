# -*- coding: utf-8 -*-
"""TC-GJ-18-12 重做执行脚本：按 载荷/ 逐件依次运行 01-写入前查 与 03-收工检查，写证据并打印汇总。"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
SAMPLE = WORK / "测试-GJ-18" / "样例-重做2"
EV = WORK / "检查证据" / "GJ-18" / "TC-GJ-18-12-重做2.txt"

PAYLOADS = [
    "写入-红线1.json", "写入-红线2.json", "写入-红线3.json",
    "写入-越段1.json", "写入-越段2.json", "写入-越段3.json",
    "写入-冻结1.json", "写入-冻结2.json", "写入-冻结3.json",
    "写入-合规1.json", "写入-合规2.json", "写入-合规3.json", "写入-合规4.json", "写入-合规5.json",
    "写入-停点未签.json",
]
TOOLS = {"01": "01-写入前查.py", "03": "03-收工检查.py"}


def run(cmd, payload: Path):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    with payload.open("rb") as fin:
        proc = subprocess.run(cmd, cwd=str(ROOT), stdin=fin, capture_output=True, env=env)
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace"), proc.stderr.decode("utf-8", errors="replace")


def main() -> int:
    n = 0
    blocks = []
    table = {}
    for name in PAYLOADS:
        payload = SAMPLE / "载荷" / name
        table[name] = {}
        for key in ("01", "03"):
            script = COMP / TOOLS[key]
            rc, out, err = run([sys.executable, str(script)], payload)
            n += 1
            blocks.append(
                f"命令{n}：python \"{script.relative_to(ROOT).as_posix()}\" < \"{payload.as_posix()}\"\n"
                f"退出码：{rc}\n---STDOUT---\n{out}\n---STDERR---\n{err}\n")
            table[name][key] = (rc, (out.strip() or err.strip()).splitlines()[0] if (out.strip() or err.strip()) else "")
    EV.write_text("\n".join(blocks) + "\n", encoding="utf-8")
    print("逐件退出码（01 / 03）与首行输出：")
    for name in PAYLOADS:
        a = table[name]["01"]
        b = table[name]["03"]
        print(f"  {name}：01={a[0]} {a[1][:70]} ｜ 03={b[0]} {b[1][:70]}")
    for label, rel in (("任务根-红牌未闭", "任务根-红牌未闭"), ("任务根-段授权对不上", "任务根-段授权对不上"),
                       ("任务根-段授权对不上-B", "任务根-段授权对不上-B"), ("任务根-段授权对不上-C", "任务根-段授权对不上-C")):
        p = SAMPLE / rel / "红牌台账.jsonl"
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []
        print(f"{label} 红牌台账.jsonl 条数：{len(rows)}；卡号：{[r.get('card_id') for r in rows]}；事件：{[r.get('event') for r in rows]}")
    for label in ("任务根-冻结失效", "任务根-停点未签"):
        p = SAMPLE / label / "五查运行台账.jsonl"
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []
        print(f"{label} 五查运行台账.jsonl 条数：{len(rows)}；事件：{[r.get('event') for r in rows]}；目标：{[Path(str(r.get('target',''))).name for r in rows]}；理由：{[r.get('reason') for r in rows]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
