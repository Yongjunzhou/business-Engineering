# -*- coding: utf-8 -*-
"""GJ-20 构件测试重做补充核对（测试侧工具）。用法：python 补充核对-重做.py <项号> [参数...]"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

SRC = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-20 过程记录格式与台账结构"
S = ".ai-agent/work/测试-20261230/测试-GJ-20/样例-重做"
sys.path.insert(0, SRC)
import 台账读写 as t  # noqa: E402


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def tc01() -> None:
    root = Path(S) / "任务根-完整"
    print("六类过程记录：", list(t.PROCESS_RECORD_CLASSES.keys()))
    print("九类台账：", list(t.LEDGER_CLASSES.keys()))
    miss = []
    for cls, files in t.LEDGER_CLASSES.items():
        for f in files:
            p = root / f
            ok = p.is_file() and p.stat().st_size > 0
            if not ok:
                miss.append(f"{cls}/{f}")
            print(f"  {cls} -> {f} 存在非空={ok}")
    print("缺类数：", len(miss))
    for f in ["4.2/D-5-1-研读记录.md", "4.3/D-5-1-研读记录.md", "4.2/报告-4.2.md",
              "4.3/报告-4.3.md", "4.2/D-5-2-生成说明.md", "4.3/D-5-2-生成说明.md",
              "4.2/D-5-3-审查回执.md", "4.3/执行单回执.md"]:
        p = root / f
        print(f"过程记录件 {f} 存在非空={p.is_file() and p.stat().st_size > 0}")
    print("D-5-2 含修改处置表分节：",
          "修改处置表" in (root / "4.2/D-5-2-生成说明.md").read_text(encoding="utf-8"))
    print("确认事件.jsonl 行数：", len((root / "确认事件.jsonl").read_text(encoding="utf-8").splitlines()))


def tc02() -> None:
    p = Path(S) / "任务根-缺字段" / "确认事件.jsonl"
    print("追加后 sha8：", sha8(p), "行数：", len(p.read_text(encoding="utf-8").splitlines()))


def tc05() -> None:
    p = Path(S) / "任务根-完整" / "审查台账.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    print("审查台账.jsonl 行数：", len(lines))
    print("前两条 sha8：",
          hashlib.sha256(("\n".join(lines[:2]) + "\n").encode("utf-8")).hexdigest()[:8],
          "期望（追加前两条 sha8）：", sys.argv[2])
    print("verify(任务根-完整, 审查台账)：", t.verify(S + "/任务根-完整", "审查台账"))
    for i, ln in enumerate(lines, 1):
        r = json.loads(ln)
        print(f"行 {i}: event={r.get('event')} step={r.get('step')} receipt_fp={r.get('receipt_fp')} "
              f"prev={r.get('prev')} hash={r.get('hash')} run_id={r.get('run_id')}")
    hits = t.index_records(S + "/任务根-完整", "审查台账", step="4.2")
    print("定位：", [t.locate(r) for r in hits])


def tc06() -> None:
    print("verify(任务根-篡改, 确认事件)：", t.verify(S + "/任务根-篡改", "确认事件"))
    print("verify(任务根-篡改, 授权事件台账)：", t.verify(S + "/任务根-篡改", "授权事件台账"))
    print("verify(任务根-篡改, 审查台账)：", t.verify(S + "/任务根-篡改", "审查台账"))


def tc07() -> None:
    root = str(Path(S, "任务根-中断").resolve())
    print("以绝对路径读 resume_point：")
    print(t.resume_point(root))
    print("批次状态.json：", (Path(root) / "批次状态.json").read_text(encoding="utf-8").strip())
    print("工作项状态.json events：",
          json.loads((Path(root) / "工作项状态.json").read_text(encoding="utf-8"))
          ["work_items"]["WI-002"]["events"])


def tc08() -> None:
    hits = t.index_records(S + "/任务根-完整", "审查台账", item="4.2")
    print("命中条数：", len(hits))
    for r in hits:
        print("  _file=", r.get("_file"), "_line=", r.get("_line"), "step=", r.get("step"),
              "round=", r.get("round"), "route=", r.get("route"))


def tc10() -> None:
    p = Path(S) / "任务根-不存在"
    print("执行后 任务根-不存在 是否存在：", p.exists())
    f = p / "审查台账.jsonl"
    print("文件是否存在：", f.is_file())
    leftovers = sorted(x.name for x in Path(S).iterdir() if "tmp" in x.name.lower() or x.name.endswith(".tmp"))
    print("样例根下临时文件：", leftovers)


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


def tc16() -> None:
    rows = t.read_class(S + "/任务根-完整", "授权事件台账")
    print("授权事件台账条数：", len(rows), "带_file与_line：",
          sum(1 for r in rows if r.get("_file") and r.get("_line")))
    print("按文件：", {f: sum(1 for r in rows if r["_file"] == f)
                        for f in ["确认事件.jsonl", "停点台账.jsonl", "红牌台账.jsonl"]})
    print("受理编号记录：", [(r["_line"], r.get("受理编号"), r.get("确认人"))
                              for r in rows if r.get("受理编号")])


def tc17() -> None:
    rows = t.read_class(S + "/任务根-完整", "运行台账")
    print("运行台账条数：", len(rows), "带_file与_line：",
          sum(1 for r in rows if r.get("_file") and r.get("_line")))
    print("按文件：", {f: sum(1 for r in rows if r["_file"] == f)
                        for f in ["五查运行台账.jsonl", "构件生成运行台账.jsonl"]})
    print("问题处置条：", [(r["_file"], r["_line"], r.get("受理编号"), r.get("处置原因"),
                            r.get("处置结果"), r.get("排查记录"))
                           for r in rows if r.get("受理编号")])


def tc18() -> None:
    r = S + "/任务根-完整"
    print("文档登记链", t.verify(r, "文档登记"))
    print("快照索引链", t.verify(r, "快照索引"))
    print("文档登记记录", [(x["_file"], x["_line"], x.get("document"), x.get("version"))
                            for x in t.read_class(r, "文档登记")])
    print("快照索引记录", [(x["_file"], x["_line"], x.get("document"), x.get("snapshot"))
                            for x in t.read_class(r, "快照索引")])
    for fn in ("退役清单.md", "停用决定.md", "在编批次清单.md"):
        print(f"---{fn}---")
        print((Path(r) / fn).read_text(encoding="utf-8").strip())


def tc19() -> None:
    import 公共底座
    print("批次状态.公共底座.POLICY_VERSION =", 公共底座.POLICY_VERSION)
    from 脚本底座 import execution_discipline_hash, process_doc_path, sha8 as sha8_fn
    import 规则集视图
    print("脚本底座取用：execution_discipline_hash/process_doc_path/sha8 可导入 =",
          callable(execution_discipline_hash), callable(process_doc_path), callable(sha8_fn))
    print("规则集视图 step_views 可调用 =", callable(规则集视图.step_views))


def main() -> int:
    which = sys.argv[1]
    {
        "tc01": tc01,
        "tc02": tc02,
        "tc05": tc05,
        "tc06": tc06,
        "tc07": tc07,
        "tc08": tc08,
        "tc10": tc10,
        "tc12": tc12,
        "tc14": tc14,
        "tc16": tc16,
        "tc17": tc17,
        "tc18": tc18,
        "tc19": tc19,
    }[which]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
