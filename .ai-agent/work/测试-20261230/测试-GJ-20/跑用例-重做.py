# -*- coding: utf-8 -*-
"""按 61-构件测试用例.md 原文对 GJ-20 重做全部 26 条用例，采集原始输出。

样例根：.ai-agent/work/测试-20261230/测试-GJ-20/样例-重做/
原始输出写：.ai-agent/work/测试-20261230/测试-GJ-20/原始输出-重做.json
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SRC = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-20 过程记录格式与台账结构"
SRC_PY = REPO / SRC
SAMPLE_REL = ".ai-agent/work/测试-20261230/测试-GJ-20/样例-重做"
SAMPLE = HERE / "样例-重做"
SUP = ".ai-agent/work/测试-20261230/测试-GJ-20/补充核对-重做.py"
CHECK = ".ai-agent/work/测试-20261230/测试-GJ-20/核对脚本.py"

ENV = dict(os.environ)
ENV["PYTHONUTF8"] = "1"
ENV["PYTHONIOENCODING"] = "utf-8"

RESULTS: dict[str, list[dict]] = {}


def run(tid: str, label: str, argv: list[str], display: str = "", cwd: Path | None = None) -> dict:
    p = subprocess.run(argv, cwd=str(cwd or REPO), capture_output=True, env=ENV)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    rec = {
        "用例": tid, "标签": label,
        "命令": display or " ".join(argv),
        "argv": argv,
        "cwd": str(cwd or REPO),
        "退出码": p.returncode,
        "stdout": out,
        "stderr": err,
    }
    RESULTS.setdefault(tid, []).append(rec)
    print(f"[{tid}] {label} exit={p.returncode} stdout_len={len(out)} stderr_len={len(err)}")
    return rec


def pyc(tid: str, label: str, code: str) -> dict:
    return run(tid, label, ["python", "-c", code], display="python -c " + code)


def pys(tid: str, label: str, script: str, *args: str) -> dict:
    argv = ["python", script, *args]
    return run(tid, label, argv, display=" ".join(argv))


def sha8(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def main() -> int:
    S = SAMPLE_REL

    # 用例前状态记录
    pre: dict[str, str] = {}
    pre["任务根-缺字段/确认事件.jsonl"] = sha8(SAMPLE / "任务根-缺字段" / "确认事件.jsonl") + " 行数 " + str(
        len((SAMPLE / "任务根-缺字段" / "确认事件.jsonl").read_text(encoding="utf-8").splitlines()))
    pre["任务根-完整/审查台账.jsonl"] = sha8(SAMPLE / "任务根-完整" / "审查台账.jsonl")
    pre["任务根-不存在 exists"] = str((SAMPLE / "任务根-不存在").exists())

    # TC-GJ-20-01
    pyc("TC-GJ-20-01", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t, 批次状态, 工作项状态; "
        "a=len(t.PROCESS_RECORD_CLASSES); b=len(t.LEDGER_CLASSES); c=callable(批次状态.open_state); "
        "d=callable(工作项状态.new_work_item); print(a, b, c, d)")
    pys("TC-GJ-20-01", "命令2", SUP, "tc01")

    # TC-GJ-20-02
    pyc("TC-GJ-20-02", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"t.append_record('{S}/任务根-缺字段', '确认事件', "
        "{'event': 'confirm', 'ts': '2026-12-29 10:00:00'})")
    pys("TC-GJ-20-02", "命令2", SUP, "tc02")

    # TC-GJ-20-03 / 04（人工核对，用测试侧核对脚本读数）
    pys("TC-GJ-20-03", "命令1", CHECK, "人工核对", f"{S}/任务根-步骤记录缺项")
    pys("TC-GJ-20-04", "命令1", CHECK, "人工核对", f"{S}/任务根-完整")

    # TC-GJ-20-05
    pyc("TC-GJ-20-05", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"t.append_record('{S}/任务根-完整', '审查台账', "
        "{'event': 'review', 'step': '4.2', 'receipt_fp': 'abc12345', 'ts': '2026-12-29 10:00:00'})")
    pys("TC-GJ-20-05", "命令2", SUP, "tc05", pre["任务根-完整/审查台账.jsonl"])

    # TC-GJ-20-06
    pyc("TC-GJ-20-06", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"e=t.verify('{S}/任务根-篡改', '确认事件'); print(e)")
    pys("TC-GJ-20-06", "命令2", SUP, "tc06")
    pys("TC-GJ-20-06", "命令3", CHECK, "字段缺项", f"{S}/任务根-篡改")

    # TC-GJ-20-07
    pyc("TC-GJ-20-07", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"r=t.resume_point('{S}/任务根-中断'); print(r)")
    pys("TC-GJ-20-07", "命令2", SUP, "tc07")

    # TC-GJ-20-08
    pyc("TC-GJ-20-08", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"hits=t.index_records('{S}/任务根-完整', '审查台账', item='4.2'); "
        "out=[t.locate(r) for r in hits]; print(out)")
    pys("TC-GJ-20-08", "命令2", SUP, "tc08")

    # TC-GJ-20-09
    pyc("TC-GJ-20-09", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"hits=t.index_records('{S}/任务根-完整', '文档登记', document='报告', step='4.2'); "
        "n=len(hits); out=[t.locate(r) for r in hits]; print(n, out)")

    # TC-GJ-20-10
    pre10 = {
        "before_exists": (SAMPLE / "任务根-不存在").exists(),
        "sample_before": sorted(p.name for p in SAMPLE.iterdir()),
    }
    RESULTS.setdefault("_pre10", []).append(pre10)
    pyc("TC-GJ-20-10", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"t.append_record('{S}/任务根-不存在', '审查台账', "
        "{'event': 'review', 'step': '4.2', 'receipt_fp': 'abc12345', 'ts': '2026-12-29 10:00:00'})")
    pys("TC-GJ-20-10", "命令2", SUP, "tc10")

    # TC-GJ-20-11
    pyc("TC-GJ-20-11", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.index_records('{S}/任务根-完整', '审查台账', stage='4', step='4.2'); print(rows)")

    # TC-GJ-20-12
    pyc("TC-GJ-20-12", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '确认事件'); print(rows)")
    pys("TC-GJ-20-12", "命令2", SUP, "tc12")

    # TC-GJ-20-13
    pyc("TC-GJ-20-13", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        "a=t.files_of('文档登记'); b=t.files_of('文件指纹登记'); print(a, b)")

    # TC-GJ-20-14
    pyc("TC-GJ-20-14", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"hits=t.index_records('{S}/任务根-完整', '审查台账', document='报告', stage='4', "
        "step='4.2', item='review'); out=[t.locate(r) for r in hits]; print(out)")
    pys("TC-GJ-20-14", "命令2", SUP, "tc14")

    # TC-GJ-20-15
    pyc("TC-GJ-20-15", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"e=t.verify('{S}/任务根-篡改', '确认事件'); print(e)")
    pys("TC-GJ-20-15", "命令2", SUP, "tc06")

    # TC-GJ-20-16
    pyc("TC-GJ-20-16", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '授权事件台账'); print(rows)")
    pys("TC-GJ-20-16", "命令2", SUP, "tc16")

    # TC-GJ-20-17
    pyc("TC-GJ-20-17", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '运行台账'); print(rows)")
    pys("TC-GJ-20-17", "命令2", SUP, "tc17")

    # TC-GJ-20-18
    pyc("TC-GJ-20-18", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        "a=t.files_of('文档登记'); b=t.files_of('快照索引'); print(a, b)")
    pys("TC-GJ-20-18", "命令2", SUP, "tc18")

    # TC-GJ-20-19
    pyc("TC-GJ-20-19", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 批次状态; "
        "print(批次状态.公共底座.POLICY_VERSION)")
    pys("TC-GJ-20-19", "命令2", SUP, "tc19")

    # TC-GJ-20-20：移走 GJ-36 公共底座程序副本后导入副本/台账读写.py
    gj36 = SAMPLE / "GJ-36 公共底座程序"
    moved = HERE / "移走的GJ-36-重做"
    pre20 = {"gj36_exists_before": gj36.is_dir()}
    if gj36.is_dir():
        moved.mkdir(exist_ok=True)
        shutil.move(str(gj36), str(moved / "GJ-36 公共底座程序"))
    pre20["gj36_exists_after"] = gj36.is_dir()
    pre20["moved_to"] = str(moved / "GJ-36 公共底座程序")
    RESULTS.setdefault("_pre20", []).append(pre20)
    pyc("TC-GJ-20-20", "命令1",
        f"import sys; sys.path.insert(0, '{S}/副本'); import 台账读写")

    # TC-GJ-20-21
    pyc("TC-GJ-20-21", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.index_records('{S}/任务根-完整', '审查台账', stage='4', step='4.2'); print(rows)")
    pyc("TC-GJ-20-21", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.index_records('{S}/变异-审查', '审查台账', stage='4', step='4.2'); print(rows)")
    pyc("TC-GJ-20-21", "命令3",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"print('verify 审查台账:', t.verify('{S}/变异-审查','审查台账'))")
    pys("TC-GJ-20-21", "命令4", CHECK, "字段缺项", f"{S}/变异-审查")

    # TC-GJ-20-22
    pyc("TC-GJ-20-22", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '确认事件'); print(rows)")
    pyc("TC-GJ-20-22", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/变异-确认', '确认事件'); print(rows)")
    pyc("TC-GJ-20-22", "命令3",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"print('verify 确认事件:', t.verify('{S}/变异-确认','确认事件'))")
    pys("TC-GJ-20-22", "命令4", CHECK, "字段缺项", f"{S}/变异-确认")

    # TC-GJ-20-23
    pyc("TC-GJ-20-23", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        "a=t.files_of('文档登记'); b=t.files_of('文件指纹登记'); print(a, b)")
    pyc("TC-GJ-20-23", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"print('verify 文件指纹登记:', t.verify('{S}/变异-发布','文件指纹登记')); "
        f"print('verify 文档登记:', t.verify('{S}/变异-发布','文档登记'))")
    pys("TC-GJ-20-23", "命令3", CHECK, "字段缺项", f"{S}/变异-发布")

    # TC-GJ-20-24
    pyc("TC-GJ-20-24", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '授权事件台账'); print(rows)")
    pyc("TC-GJ-20-24", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/变异-授权', '授权事件台账'); "
        "print('变异样例条数', len(rows), [(r['_file'], r['_line'], r.get('event')) for r in rows])")
    pyc("TC-GJ-20-24", "命令3",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"print('verify 授权事件台账:', t.verify('{S}/变异-授权','授权事件台账'))")
    pys("TC-GJ-20-24", "命令4", CHECK, "字段缺项", f"{S}/变异-授权")
    pyc("TC-GJ-20-24", "命令5",
        "import json; "
        f"p=r'{S}/变异-授权/确认事件.jsonl'; "
        "recs=[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()]; g=recs[1]; "
        "need=['受理编号','申请人','事项','裁定','授权范围','期限','确认人','日期']; "
        "print('确认事件.jsonl 行2 event=',g.get('event'),'授权八项缺项：',"
        "[k for k in need if not str(g.get(k) or '').strip()])")

    # TC-GJ-20-25
    pyc("TC-GJ-20-25", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/任务根-完整', '运行台账'); print(rows)")
    pyc("TC-GJ-20-25", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"rows=t.read_class('{S}/变异-运行', '运行台账'); "
        "print('变异样例条数', len(rows), [(r['_file'], r['_line'], r.get('event')) for r in rows]); "
        f"print('verify 运行台账:', t.verify('{S}/变异-运行','运行台账'))")
    pys("TC-GJ-20-25", "命令3", CHECK, "字段缺项", f"{S}/变异-运行")
    pyc("TC-GJ-20-25", "命令4",
        "import json; "
        f"p=r'{S}/变异-运行/五查运行台账.jsonl'; "
        "recs=[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()]; r=recs[1]; "
        "need=['受理编号','问题描述','排查记录','处置原因','处置结果']; "
        "print('五查运行台账.jsonl 行2 问题处置栏缺项：',"
        "[k for k in need if not str(r.get(k) or '').strip()])")

    # TC-GJ-20-26
    pyc("TC-GJ-20-26", "命令1",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        "a=t.files_of('文档登记'); b=t.files_of('快照索引'); print(a, b)")
    pyc("TC-GJ-20-26", "命令2",
        f"import sys; sys.path.insert(0, '{SRC}'); import 台账读写 as t; "
        f"print('verify 文档登记:', t.verify('{S}/变异-文档快照','文档登记')); "
        f"print('verify 快照索引:', t.verify('{S}/变异-文档快照','快照索引'))")
    pys("TC-GJ-20-26", "命令3", CHECK, "字段缺项", f"{S}/变异-文档快照")

    post = {
        "任务根-缺字段/确认事件.jsonl": sha8(SAMPLE / "任务根-缺字段" / "确认事件.jsonl") + " 行数 " + str(
            len((SAMPLE / "任务根-缺字段" / "确认事件.jsonl").read_text(encoding="utf-8").splitlines())),
        "任务根-没有不存在目录": not (SAMPLE / "任务根-不存在").exists(),
        "任务根-完整/审查台账行数": len((SAMPLE / "任务根-完整" / "审查台账.jsonl").read_text(encoding="utf-8").splitlines()),
    }
    out = {"pre": pre, "pre10": pre10, "pre20": pre20, "results": RESULTS, "post": post}
    (HERE / "原始输出-重做.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print("写出", HERE / "原始输出-重做.json")
    print("pre:", json.dumps(pre, ensure_ascii=False))
    print("post:", json.dumps(post, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
