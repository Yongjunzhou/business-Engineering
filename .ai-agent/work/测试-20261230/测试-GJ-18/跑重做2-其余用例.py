# -*- coding: utf-8 -*-
"""GJ-18 重做2 其余 16 条用例执行器（08 与 12 由 TC08-重做2.py、TC12-重做2.py 执行）。"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
JB = WORK / "测试-GJ-18"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
SAMPLE = JB / "样例-重做2"
EV = WORK / "检查证据" / "GJ-18"
PY = sys.executable


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return p.as_posix()


def hook(name: str):
    return [PY, str(COMP / name)]


def helper(args):
    return [PY, rel(JB / "辅助-重做2.py")] + args


def g16():
    return [PY, "00-文档编制工具-pro/08-构件生成/20-构件/GJ-16 机械检查命令与检查引擎/04-五查总跑.py"]


CASES = {
    "01": [("hook", "00-会话启动.py", "载荷/会话启动.json")],
    "02": [("cmd", helper(["挂接表", rel(SAMPLE / "挂接表-重复.md")]), None),
           ("cmd", helper(["挂接表", "00-文档编制工具-pro/08-构件生成/20-构件/GJ-18 九只钩子脚本/01-钩子挂接说明.md"]), None)],
    "03": [("hook", "06-提示词前置.py", "载荷/提示词前置.json")],
    "04": [("pyc", "-c", "import pathlib; p=pathlib.Path('00-文档编制工具-pro/08-构件生成/20-构件/GJ-18 九只钩子脚本'); fs=[f for f in p.glob('0*.py')]; n=len(fs); print(n)"),
           ("cmd", helper(["挂接表", "00-文档编制工具-pro/08-构件生成/20-构件/GJ-18 九只钩子脚本/01-钩子挂接说明.md"]), None)],
    "05": [("hook", "01-写入前查.py", "载荷/写入-合规.json"),
           ("hook", "01-写入前查.py", "载荷/写入-正本未发布.json")],
    "06": [("hook", "01-写入前查.py", "载荷/写入-正本未发布.json")],
    "07": [("hook", "02-写入后查.py", "载荷/写入后查-检查失败.json"),
           ("cmd", g16() + ["落查", rel(SAMPLE / "任务根-活动批次" / "步1"), "--strict", "--profile", rel(SAMPLE / "档型-检查失败.json")], None)],
    "09": [("hook", "01-写入前查.py", "载荷/写入-合规.json")],
    "10": [("hook", "01-写入前查.py", "载荷/写入-红牌未闭.json")],
    "11": [("hook", "01-写入前查.py", "载荷/写入-段授权对不上.json")],
    "13": [("hook", "01-写入前查.py", "载荷/写入-合规.json"),
           ("hook", "02-写入后查.py", "载荷/写入-合规.json")],
    "14": [("cmd", helper(["快照", rel(SAMPLE / "任务根-活动批次"), rel(JB / "TC14-前快照-重做2.json")]), None),
           ("cmd", helper(["台账快照", rel(SAMPLE / "任务根-活动批次" / "五查运行台账.jsonl"), rel(JB / "TC14-台账前-重做2.json")]), None),
           ("hook", "01-写入前查.py", "载荷/写入-正本未发布.json"),
           ("cmd", helper(["快照", rel(SAMPLE / "任务根-活动批次"), rel(JB / "TC14-后快照-重做2.json")]), None),
           ("cmd", helper(["台账快照", rel(SAMPLE / "任务根-活动批次" / "五查运行台账.jsonl"), rel(JB / "TC14-台账后-重做2.json")]), None),
           ("cmd", helper(["比快照", rel(JB / "TC14-前快照-重做2.json"), rel(JB / "TC14-后快照-重做2.json")]), None),
           ("cmd", helper(["台账比", rel(JB / "TC14-台账前-重做2.json"), rel(JB / "TC14-台账后-重做2.json"), "write_blocked"]), None)],
    "15": [("cmd", helper(["台账快照", rel(ROOT / ".ai-agent/work/.运行态/子代理台账.jsonl"), rel(JB / "TC15-台账前-重做2.json")]), None),
           ("hook", "04-子代理闸.py", "载荷/子代理闸-有效.json"),
           ("cmd", helper(["台账快照", rel(ROOT / ".ai-agent/work/.运行态/子代理台账.jsonl"), rel(JB / "TC15-台账后-重做2.json")]), None),
           ("cmd", helper(["台账比", rel(JB / "TC15-台账前-重做2.json"), rel(JB / "TC15-台账后-重做2.json"), "TC-GJ-18-15"]), None)],
    "16": [("cmd", helper(["台账快照", rel(ROOT / ".ai-agent/work/.运行态/子代理台账.jsonl"), rel(JB / "TC16-台账前-重做2.json")]), None),
           ("hook", "04-子代理闸.py", "载荷/子代理闸-缺路.json"),
           ("cmd", helper(["台账快照", rel(ROOT / ".ai-agent/work/.运行态/子代理台账.jsonl"), rel(JB / "TC16-台账后-重做2.json")]), None),
           ("cmd", helper(["台账比", rel(JB / "TC16-台账前-重做2.json"), rel(JB / "TC16-台账后-重做2.json"), "TC-GJ-18-16"]), None)],
    "17": [("hook", "00-会话启动.py", "载荷/会话启动.json"),
           ("cmd", helper(["行匹配", "00-文档编制工具-pro/08-构件生成/20-构件/GJ-18 九只钩子脚本/_钩子共用.py", "GJ-36|脚本底座"]), None),
           ("cmd", helper(["行匹配", "00-文档编制工具-pro/08-构件生成/20-构件/GJ-18 九只钩子脚本/00-会话启动.py", "GJ-36|_钩子共用|脚本底座"]), None),
           ("cmd", helper(["行匹配", "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md", "^本清单按 DF-125|^\\| (1|9|13) \\|.*GJ-18"]), None)],
    "18": [("hookpath", str(SAMPLE / "副本" / "01-写入前查.py"), "载荷/写入-合规.json")],
}


def run_one(spec):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    sentinel = None
    if spec[0] == "hook":
        _, script, payload = spec
        cmd = hook(script)
        sentinel = SAMPLE / payload
        argv = cmd
    elif spec[0] == "hookpath":
        _, script, payload = spec
        cmd = [PY, script]
        sentinel = SAMPLE / payload
        argv = cmd
    elif spec[0] == "pyc":
        argv = [PY] + list(spec[1:])
    else:
        _, argv, _ = spec
    fin = open(sentinel, "rb") if sentinel else None
    try:
        r = subprocess.run(argv, cwd=str(ROOT), stdin=fin, capture_output=True, env=env)
    finally:
        if fin:
            fin.close()
    out = r.stdout.decode("utf-8", errors="replace")
    err = r.stderr.decode("utf-8", errors="replace")
    if sentinel is not None:
        shown = "python \"%s\"" % (rel(Path(argv[1])) if Path(argv[1]).is_absolute() else argv[1])
        line = f"{shown}   （标准输入重定向自 {rel(sentinel)}）"
    else:
        line = "python " + " ".join(argv[1:])
    return line, r.returncode, out, err


def main() -> int:
    ids = sys.argv[1:] or sorted(CASES)
    for cid in ids:
        case = f"TC-GJ-18-{int(cid):02d}"
        blocks = []
        for i, spec in enumerate(CASES[cid], 1):
            line, rc, out, err = run_one(spec)
            print(f"[{case}] 命令{i} 退 {rc}: {line[:140]}")
            blocks.append(f"命令{i}：{line}\n退出码：{rc}\n---STDOUT---\n{out}\n---STDERR---\n{err}\n")
        (EV / f"{case}-重做2.txt").write_text("\n".join(blocks) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
