# -*- coding: utf-8 -*-
"""GJ-20 构件测试补充核对（测试侧工具）。用法：python 补充核对.py <项号> [参数...]"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

SRC = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-20 过程记录格式与台账结构"
S = ".ai-agent/work/测试-20261230/测试-GJ-20/样例"
sys.path.insert(0, SRC)
import 台账读写 as t  # noqa: E402


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def tc02() -> None:
    p = Path(S) / "任务根-缺字段" / "确认事件.jsonl"
    print("追加前 sha8：", sha8(p), "行数：", len(p.read_text(encoding="utf-8").splitlines()))
    try:
        t.append_record(S + "/任务根-缺字段", "授权事件台账",
                        {"event": "confirm", "ts": "2026-12-29 10:00:00"},
                        file_name="确认事件.jsonl")
    except Exception as e:  # noqa: BLE001
        print("以 file_name=确认事件.jsonl 调用 append_record 抛出：", type(e).__name__, "：", str(e))
    print("追加后 sha8：", sha8(p), "行数：", len(p.read_text(encoding="utf-8").splitlines()))


def tc05(before_sha: str) -> None:
    p = Path(S) / "任务根-完整" / "审查台账.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    print("审查台账.jsonl 行数：", len(lines))
    print("前两条 sha8：", hashlib.sha256(("\n".join(lines[:2]) + "\n").encode("utf-8")).hexdigest()[:8],
          "期望（追加前两条 sha8）：", before_sha)
    print("verify(任务根-完整, 审查台账)：", t.verify(S + "/任务根-完整", "审查台账"))
    import json
    for i, ln in enumerate(lines, 1):
        r = json.loads(ln)
        print(f"行 {i}: event={r.get('event')} step={r.get('step')} receipt_fp={r.get('receipt_fp')} "
              f"prev={r.get('prev')} hash={r.get('hash')}")
    hits = t.index_records(S + "/任务根-完整", "审查台账", step="4.2")
    print("定位：", [t.locate(r) for r in hits])


def tc06() -> None:
    print("verify(任务根-篡改, 授权事件台账)：", t.verify(S + "/任务根-篡改", "授权事件台账"))
    print("verify(任务根-篡改, 审查台账)：", t.verify(S + "/任务根-篡改", "审查台账"))


def tc08() -> None:
    hits = t.index_records(S + "/任务根-完整", "审查台账", item="4.2")
    print("命中条数：", len(hits))
    for r in hits:
        print("  _file=", r.get("_file"), "_line=", r.get("_line"), "step=", r.get("step"),
              "round=", r.get("round"), "route=", r.get("route"))


def tc10() -> None:
    p = Path(S) / "任务根-不存在"
    print("目录是否存在：", p.exists())
    f = p / "审查台账.jsonl"
    print("文件是否存在：", f.is_file())
    if f.is_file():
        print("文件行数：", len(f.read_text(encoding="utf-8").splitlines()))
        print("文件内容：", f.read_text(encoding="utf-8").strip())


def tc12() -> None:
    rows = t.read_class(S + "/任务根-完整", "授权事件台账")
    conf = [r for r in rows if r.get("_file") == "确认事件.jsonl"]
    print("确认事件.jsonl 记录数：", len(conf))
    for r in conf:
        print(" 行", r.get("_line"), "event=", r.get("event"), "document=", r.get("document"),
              "ts=", r.get("ts"), "confirmer=", r.get("confirmer"), "answer=", r.get("answer"),
              "nonce=", r.get("nonce"), "artifact_fp=", r.get("artifact_fp"))
    stop = [r for r in rows if r.get("_file") == "停点台账.jsonl"]
    print("停点台账.jsonl 记录数：", len(stop))
    for r in stop:
        print(" 行", r.get("_line"), "event=", r.get("event"), "stop_id=", r.get("stop_id"),
              "round=", r.get("round"), "confirmer=", r.get("confirmer"), "answer=", r.get("answer"),
              "evidence=", r.get("evidence"), "ts=", r.get("ts"))


def tc14() -> None:
    hits = t.index_records(S + "/任务根-完整", "审查台账", document="报告", stage="4",
                           step="4.2", item="review")
    print("四项限定命中：", [t.locate(r) + " class=" + str(r.get("class")) + " route=" + str(r.get("route"))
                              + " round=" + str(r.get("round")) for r in hits])
    all_hits = t.index_records(S + "/任务根-完整", "审查台账")
    print("四项为空命中条数：", len(all_hits))


def tc19() -> None:
    import 公共底座
    print("批次状态.公共底座.POLICY_VERSION =", 公共底座.POLICY_VERSION)
    from 脚本底座 import execution_discipline_hash, process_doc_path, sha8
    import 规则集视图
    print("脚本底座取用：execution_discipline_hash/process_doc_path/sha8 可导入 =", callable(execution_discipline_hash), callable(process_doc_path), callable(sha8))
    print("规则集视图 step_views 可调用 =", callable(规则集视图.step_views))


def tc20pre() -> None:
    import importlib
    import importlib.util
    sys.path.insert(0, S + "/副本")
    spec = importlib.util.find_spec("台账读写")
    print("GJ-36 目录存在（移走前）：", Path(S, "GJ-36 公共底座程序").is_dir())
    print("副本/台账读写.py 可定位：", bool(spec))
    m = importlib.import_module("台账读写")
    print("移走前导入成功，模块文件：", m.__file__)


def main() -> int:
    which = sys.argv[1]
    {
        "tc02": tc02,
        "tc05": lambda: tc05(sys.argv[2]),
        "tc06": tc06,
        "tc08": tc08,
        "tc10": tc10,
        "tc12": tc12,
        "tc14": tc14,
        "tc19": tc19,
        "tc20pre": tc20pre,
    }[which]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
