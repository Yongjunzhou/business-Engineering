# -*- coding: utf-8 -*-
"""准备 GJ-27 构件的 样例-重做2 夹具（2026-12-30 重做2，构件 v1.1）。"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE / "样例-重做2"
STEPS = ("清退归档", "断链核对", "交接交付物", "核对在编", "处置批次", "归档数据", "停用入口", "保留查询")


def w(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def wjson(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def wjsonl(p: Path, rows) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    if S.exists():
        shutil.rmtree(S)
    S.mkdir(parents=True)

    # 退役样例
    w(S / "退役" / "旧件甲.md", "# 旧件甲\n\n旧版规则草稿一，待清退归档。\n")
    w(S / "退役" / "旧件乙.md", "# 旧件乙\n\n旧版规则草稿二，待清退归档。\n")
    w(S / "在役正本.txt", "在役正本.md\n")
    w(S / "在役" / "在役正本.md", "# 在役正本\n\n在役规则正文，不得被误删。\n")

    # 断链样例
    w(S / "断链" / "旧件.md", "# 旧件\n\n待退役旧件正文。\n")
    w(S / "断链" / "引用方.md", "# 引用方\n\n正文引用 旧件.md 的条目，退役后即成断链。\n")

    # 缺失样例
    (S / "缺失").mkdir(parents=True, exist_ok=True)

    # 任务根样例
    (S / "任务根-空").mkdir(parents=True, exist_ok=True)
    wjson(S / "任务根-在编" / "批次状态.json", {"批次": "B-01", "owner": "会话甲", "active": True, "状态": "在编"})

    # 数据目录
    w(S / "数据" / "文档.md", "# 文档\n\n样例文档正文。\n")

    # 交付记录（DF-92）
    rows = []
    seq = 0
    for step in STEPS:
        for i in range(1, 21):
            seq += 1
            ok = "一次不合格" if i == 20 else "一次合格"
            rows.append({"序号": seq, "步骤": step, "交付次序": i, "结果": ok,
                         "备注": "修改后重做通过" if i == 20 else ""})
    wjsonl(S / "交付记录" / "达标.jsonl", rows)

    rows = []
    seq = 0
    for step in STEPS:
        n = 10 if step == "断链核对" else 20
        for i in range(1, n + 1):
            seq += 1
            ok = "一次不合格" if (step == "断链核对" and i == 10) or (step == "保留查询" and i == 20) else "一次合格"
            rows.append({"序号": seq, "步骤": step, "交付次序": i, "结果": ok, "备注": ""})
    wjsonl(S / "交付记录" / "低于门槛.jsonl", rows)
    redo = []
    for i in range(1, 11):
        redo.append({"序号": i, "步骤": "断链核对", "重做次序": i, "原因": "一次合格率 90% 低于 95%，判未通过",
                     "修改": "改正引用核对范围后重做", "结果": "一次合格"})
    wjsonl(S / "交付记录" / "低于门槛-重做记录.jsonl", redo)

    rows = []
    seq = 0
    for step in STEPS:
        n = 19 if step == "归档数据" else 20
        for i in range(1, n + 1):
            seq += 1
            ok = "一次不合格" if (step == "归档数据" and i == 19) or (step == "保留查询" and i == 20) else "一次合格"
            rows.append({"序号": seq, "步骤": step, "交付次序": i, "结果": ok, "备注": ""})
    wjsonl(S / "交付记录" / "缺记录.jsonl", rows)
    redo = []
    for i in range(1, 21):
        redo.append({"序号": i, "步骤": "归档数据", "重做次序": i,
                     "原因": "归档数据步骤交付记录缺失 1 份且一次合格率 90% 低于 95%，判未通过",
                     "修改": "补齐归档数据交付记录并改正后重做", "结果": "一次合格"})
    wjsonl(S / "交付记录" / "缺记录-重做记录.jsonl", redo)

    rows = []
    seq = 0
    bad = {"断链核对": 13, "处置批次": 7, "保留查询": 5}
    for step in STEPS:
        for i in range(1, 26):
            seq += 1
            ok = "一次不合格" if bad.get(step) == i else "一次合格"
            rows.append({"序号": seq, "步骤": step, "交付次序": i, "结果": ok, "备注": ""})
    wjsonl(S / "交付记录" / "试用期全量.jsonl", rows)

    # 确认登记样例（IF-23，TC-18 正例 / TC-24 变异）
    dec = S / "确认登记" / "停用决定文档.md"
    w(dec, "# 停用决定\n\n决定：文档编制工具停用。\n确认人：林明\n时刻：2026-12-30T10:00:00\n确认标识：CF-27-01\n")
    fp = sha256(dec)
    ans = (f"# 确认人答复\n\n确认人实名：林明\n时刻：2026-12-30T10:05:00\n确认标识：CF-27-01\n"
           f"答复：同意停用\n结果件指纹：{fp}\n")
    w(S / "确认登记" / "确认人答复.md", ans)
    w(S / "确认登记" / "变异-缺项" / "确认人答复.md",
      "\n".join(l for l in ans.splitlines() if not l.startswith("结果件指纹：")) + "\n")
    w(S / "确认登记" / "变异-不一致" / "停用决定文档.md", dec.read_text(encoding="utf-8"))
    w(S / "确认登记" / "变异-不一致" / "确认人答复.md", ans.replace("确认标识：CF-27-01", "确认标识：CF-27-99"))

    print("fixtures ready:", S, "decision sha256:", fp)


if __name__ == "__main__":
    main()
