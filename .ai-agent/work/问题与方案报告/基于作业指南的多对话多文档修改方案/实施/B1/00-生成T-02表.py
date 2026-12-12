#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 00 号 T-02 逐项表与抽签池。

依据：报告二 4.2 的 T-02 甲口径。两三个字已定字段名保留；单字、代词、
问句、数字与括注改名词短语；机器字段名与词内字按人工核判留。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
GUIDE = ROOT / "00-文档编制工具/00-指南手册/00-文档编制通用指南.md"
SCAN = ROOT / "00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/25-列名形式.py"


def flags_of(row: dict) -> list[str]:
    flags = []
    if row["chars"] > 8:
        flags.append("超八")
    elif row["chars"] < 4:
        flags.append("不足四")
    if row["paren"]:
        flags.append("括注")
    if row["digit"]:
        flags.append("数字")
    if row["pronouns"]:
        flags.append("代词:" + "/".join(row["pronouns"]))
    if row["question"]:
        flags.append("问句")
    return flags


REWRITE = {
    "报出": "报出结果",
    "查名": "检查名称",
    "档位": "质量档位",
    "证名": "证据名称",
    "旧号": "旧节编号",
    "新号": "新节编号",
}


def disposition(row: dict, flags: list[str]) -> tuple[str, str]:
    if not flags:
        return "不适用", ""
    name = row["name"]
    if name in REWRITE:
        return "改写", f"改为「{REWRITE[name]}」"
    if name == "read_id":
        return "保留", "机器字段名"
    if name == "范本单元读数":
        return "保留", "『本』为『范本』词内字，非代词"
    if flags == ["不足四"] and 2 <= row["chars"] <= 3:
        return "保留", "两三个字已定字段名"
    return "待裁", "非既定例外，需确认人定"


def main() -> int:
    proc = subprocess.run(
        [sys.executable, str(SCAN), str(GUIDE), "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    text = proc.stdout
    rows = json.loads(text[text.index("\n["):])
    out = []
    for i, r in enumerate(rows, 1):
        flags = flags_of(r)
        verdict, note = disposition(r, flags)
        out.append({
            "seq": i,
            "line": r["line"],
            "col": r["col"],
            "name": r["name"],
            "chars": r["chars"],
            "flags": "/".join(flags),
            "disposition": verdict,
            "note": note,
        })
    hits = [r for r in out if r["flags"]]
    keeps = [r for r in hits if r["disposition"] == "保留"]
    rewrites = [r for r in hits if r["disposition"] == "改写"]
    pending = [r for r in hits if r["disposition"] == "待裁"]

    payload = {
        "guide": str(GUIDE.relative_to(ROOT)),
        "scanner": str(SCAN.relative_to(ROOT)),
        "exit": proc.returncode,
        "total": len(out),
        "hits": len(hits),
        "keep": len(keeps),
        "rewrite": len(rewrites),
        "pending": len(pending),
        "rows": out,
    }
    (HERE / "00-T-02逐项表.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [
        "# 00 号 T-02 列名逐项表",
        "",
        f"> 批次：B1｜对象：00 号《文档编制通用指南》｜扫描：25 号列名形式",
        f"> 列名 {len(out)} 个｜硬命中 {len(hits)} 项｜保留 {len(keeps)}｜改写 {len(rewrites)}｜待裁 {len(pending)}",
        "",
        "口径：报告二 4.2 的 T-02 甲。两三个字已定字段名保留；单字、代词、问句、数字与括注改名词短语；机器字段名与词内字按人工核判留。",
        "",
        "## 一 汇总",
        "",
        "| 项 | 数 |",
        "|---|---:|",
        f"| 列名总数 | {len(out)} |",
        f"| 硬命中 | {len(hits)} |",
        f"| 保留 | {len(keeps)} |",
        f"| 改写 | {len(rewrites)} |",
        f"| 待裁 | {len(pending)} |",
        "",
        "## 二 逐项表",
        "",
        "| 序号 | 行 | 列 | 列名 | 汉字数 | 命中项 | 处置 | 备注 |",
        "|---:|---:|---:|---|---:|---|---|---|",
    ]
    for r in out:
        lines.append(
            f"| {r['seq']} | {r['line']} | {r['col']} | {r['name']} | {r['chars']} | "
            f"{r['flags'] or '—'} | {r['disposition']} | {r['note']} |"
        )
    kept = {}
    for r in hits:
        if r["disposition"] == "保留":
            kept.setdefault(r["name"], [0, r["note"]])
            kept[r["name"]][0] += 1
    lines += [
        "",
        "## 三 保留字段名清单",
        "",
        "| 字段名 | 出现次数 | 保留理由 |",
        "|---|---:|---|",
    ]
    for name, (count, note) in sorted(kept.items(), key=lambda kv: (-kv[1][0], kv[0])):
        lines.append(f"| {name} | {count} | {note} |")
    (HERE / "00-T-02逐项表.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    pool = [
        "# 00 号 T-02 抽签池",
        "",
        f"> 批次：B1｜硬命中 {len(hits)} 项｜抽签按 09 号条目抽检，20% 取 16 项",
        "",
        "| 抽签序号 | 行 | 列 | 列名 | 汉字数 | 命中项 | 处置 | 备注 |",
        "|---:|---:|---:|---|---:|---|---|---|",
    ]
    for i, r in enumerate(hits, 1):
        pool.append(
            f"| {i} | {r['line']} | {r['col']} | {r['name']} | {r['chars']} | "
            f"{r['flags']} | {r['disposition']} | {r['note']} |"
        )
    (HERE / "00-T-02抽签池.md").write_text("\n".join(pool) + "\n", encoding="utf-8")

    print(f"列名 {len(out)}，硬命中 {len(hits)}，保留 {len(keeps)}，改写 {len(rewrites)}，待裁 {len(pending)}")
    return 0 if not pending else 1


if __name__ == "__main__":
    raise SystemExit(main())
