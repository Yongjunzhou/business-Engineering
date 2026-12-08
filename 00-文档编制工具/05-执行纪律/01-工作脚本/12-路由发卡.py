#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发下一步的路由卡。上一步五查不过，不发卡。

用法：
    python 12-路由发卡.py --task-root <任务根> --batch <批次> \
        --step 1.3 --name 目的与目标 --action 写目的与目标 \
        --input "源文件.md:573-577" --output "第一关展示件第五节" \
        --criteria "00 号 6.1.3；关内清单第 3 行" [--prev 1.2] [--mode strict]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, Ledger, artifact, ensure_utf8, find_task_root, load_profile,
)


def find_step_dir(root: Path, step: str, profile: dict | None = None):
    glob = ((profile or {}).get("steps") or {}).get("discover", "*-产出.md")
    for p in root.rglob("*"):
        if p.is_dir() and p.name == step and (artifact(p, 1) or any(p.glob(glob))):
            return p
    return None


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--action", required=True)
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--output", required=True)
    ap.add_argument("--criteria", required=True)
    ap.add_argument("--prev", default="")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--agent", default="")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        task_root = find_task_root(task_root)

    prof = load_profile(args.profile)

    if args.prev:
        prev_dir = find_step_dir(task_root, args.prev, prof)
        if not prev_dir:
            print(f"找不到上一步目录：{args.prev}")
            return 2
        cmd = [
            sys.executable, str(TOOL_DIR / "01-工作脚本" / "01-五查总跑.py"), str(prev_dir),
            "--mode", args.mode, "--role", "writer",
            "--batch", args.batch, "--agent", args.agent or "主笔",
            "--profile", args.profile,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"上一步 {args.prev} 五查未过，不发卡。")
            tail = [x for x in (r.stdout or "").splitlines() if "FAIL" in x]
            for line in tail[:12]:
                print("  " + line.strip())
            return 1

    if any(x in args.action for x in ("并", "以及", "、", "同时")):
        print(f"动作不是单一动作：{args.action}")
        return 1

    nonce = uuid.uuid4().hex[:8]
    step_dir = task_root / args.step
    step_dir.mkdir(parents=True, exist_ok=True)
    card = step_dir / "路由卡.md"

    inputs = "\n".join(f"- `{x}`" for x in args.input) or "- （未填，开工前补）"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    card.write_text(f"""# 路由卡 {args.step}

| 栏目 | 内容 |
|---|---|
| 步号 | {args.step} |
| 名称 | {args.name} |
| 动作 | {args.action} |
| 输入 | {args.input[0] if args.input else '（未填）'} |
| 产出 | {args.output} |
| 判据行 | {args.criteria} |
| 禁止读项 | 全库、别步产出、别路回执 |
| 批次 | {args.batch} |
| 代理 | {args.agent or '主笔'} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布.py；本步五查不过，不发下一步卡。

输入清单：

{inputs}
""", encoding="utf-8")

    state = {
        "active": True,
        "batch": args.batch,
        "profile": args.profile,
        "task_root": str(task_root),
        "current_step": args.step,
        "step_dir": str(step_dir),
        "nonce": nonce,
        "allowed_outputs": [args.output],
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    (task_root / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "step": args.step,
        "nonce": nonce,
        "prev": args.prev,
        "ts": now,
    })

    print(f"已发卡 {card}")
    print(f"nonce {nonce}")
    print(f"产出白名单 {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
