#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按风险取样，出人工抽检单。

取样三块：风险前 3、按批次号做种子的 10% 随机（不少于 3）、1 步最低风险对照。
种子可复算，不能挑样。

用法：
    python 06-抽检抽取.py --report <五查报告.json> [--out-dir <目录>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import FAIL, TOOL_DIR, ensure_utf8  # noqa: E402

CONTROL = 1


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--percent", type=float, default=0.10)
    ap.add_argument("--min-random", type=int, default=3)
    args = ap.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    steps = {k: v for k, v in report.get("steps", {}).items() if k != "批次"}
    if not steps:
        print("报告里没有步")
        return 2

    root = Path(report.get("root") or ".")
    out_dir = Path(args.out_dir) if args.out_dir else root / "抽检单"
    out_dir.mkdir(parents=True, exist_ok=True)

    ranked = sorted(steps, key=lambda s: (-steps[s]["risk"], s))
    picked = list(ranked[:3])

    batch = report.get("batch") or "batch"
    seed = int(hashlib.sha256(batch.encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    pool = [s for s in ranked if s not in picked]
    k = max(args.min_random, int(round(len(steps) * args.percent)))
    k = min(k, len(pool))
    picked += rng.sample(pool, k)

    lowest = ranked[-1]
    if lowest not in picked:
        picked.append(lowest)

    picked = sorted(set(picked), key=ranked.index)
    lines = ["# 抽检名单", "",
             f"批次 {batch}｜种子 {seed:08x}｜共 {len(steps)} 步，抽 {len(picked)} 步",
             "", "| 步号 | 风险分 | 选中理由 |", "|---|---|---|"]
    reasons = {s: "风险前 3" for s in ranked[:3]}
    for s in picked:
        if s not in reasons:
            reasons[s] = "随机" if s != lowest else "最低风险对照"
        lines.append(f"| {s} | {steps[s]['risk']} | {reasons[s]} |")
    (out_dir / "抽检名单.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for s in picked:
        fs = steps[s]["findings"]
        fails = [f for f in fs if f["severity"] == FAIL][:12]
        step_dir = report.get("step_dirs", {}).get(s, "")
        cmd = (f'python "00-文档编制工具/05-执行纪律/00-五查总跑.py" '
               f'"{step_dir}" --mode strict --role reviewer --batch {batch} '
               f'--profile {report.get("profile", "doc-authoring")}')
        body = [
            f"# 抽检单 {s}",
            "",
            f"批次 {batch}｜风险分 {steps[s]['risk']}｜"
            f"FAIL {steps[s]['fail']} / WARN {steps[s]['warn']}",
            "",
            "## 一 这一步的断言",
            "",
            f"见 `{step_dir}/路由卡.md` 与 `D-1-1` 首段。",
            "",
            "## 二 源证",
            "",
            f"打开 `{step_dir}/D-1-1-文档审核依据研读记录.md` 的读据表；"
            "逐行核对引句、行号、指纹。",
            "",
            "## 三 果证",
            "",
            f"打开 `{step_dir}/D-1-5-分项展示.md` 与产出落点；"
            "核对摘句与指纹。",
            "",
            "## 四 复跑",
            "",
            "```bash",
            cmd,
            "```",
            "",
            "## 五 三问三答",
            "",
            "| 问题 | 过 | 不过 |",
            "|---|---|---|",
            "| 引句在标称行段内，且与这一步有关？ |  |  |",
            "| 产出落在标称位置，且不是模板话？ |  |  |",
            "| 复跑结果与回执一致？ |  |  |",
            "",
            "## 六 本步已报发现（供对照，不替代亲核）",
            "",
        ]
        if fails:
            body.append("| 查 | 规则 | 说明 |")
            body.append("|---|---|---|")
            for f in fails:
                body.append(f"| {f['check']} | {f['rule']} | {f['detail']} |")
        else:
            body.append("无 FAIL。")
        body.append("")
        body.append("结论：______（过／不过；不过即红牌）")
        (out_dir / f"{s}.md").write_text("\n".join(body) + "\n", encoding="utf-8")

    print(f"抽检 {len(picked)} 步：{'、'.join(picked)}")
    print(f"单据目录 {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
