#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从冻结步骤执行清单开工：核指南指纹、发首张卡、立批次状态。

用法：
    python 11-批次开工.py --guide <指南路径> --profile <档型> \
        --batch <批次> --task-root <任务根> --output <首步产出> \
        [--step <步号>] [--input "文件:行段"] [--manifest <步骤执行清单>] [--force]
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
    ROOT, TOOL_DIR, Ledger, ensure_utf8, load_profile, sha8,
)


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--step", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--manifest", default="")
    ap.add_argument("--agent", default="主笔")
    ap.add_argument("--confirmer", default="确认人")
    ap.add_argument("--semantic-review", action="store_true",
                    help="本批要求语义审查回执；收工与门禁都核")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    profile = load_profile(args.profile)
    manifest_path = Path(args.manifest) if args.manifest else (
        TOOL_DIR / "04-步骤清单" / f"{guide.stem}.json"
    )
    if not manifest_path.is_file():
        print(f"步骤执行清单不存在：{manifest_path}；先跑 13-清单解析.py --confirm")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("guide", {}).get("fp") != sha8(guide):
        print("指南指纹与步骤执行清单不符；指南已改，重跑 13-清单解析.py --confirm")
        return 1
    if manifest.get("profile") != profile.get("name", args.profile):
        print(f"步骤执行清单档型 {manifest.get('profile')} 与 {args.profile} 不符")
        return 1

    steps = manifest.get("steps", [])
    if not steps:
        print("步骤执行清单没有步骤")
        return 1
    if args.step:
        step = next((s for s in steps if s["id"] == args.step), None)
        if not step:
            print(f"步骤执行清单里没有步 {args.step}")
            return 1
    else:
        step = next((s for s in steps if s["id"] not in ("Start", "End")), steps[0])

    inputs = args.input or step.get("inputs", [])
    if not inputs and not args.force:
        print(f"步 {step['id']} 没有输入行段；补 --input 或加 --force")
        return 1

    task_root = Path(args.task_root).resolve()
    step_dir = task_root / str(step["id"])
    step_dir.mkdir(parents=True, exist_ok=True)
    (task_root / "临时").mkdir(exist_ok=True)

    nonce = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    inputs_text = "\n".join(f"- `{x}`" for x in inputs) or "- （未填）"
    card = step_dir / "路由卡.md"
    card.write_text(f"""# 路由卡 {step['id']}

| 栏目 | 内容 |
|---|---|
| 步号 | {step['id']} |
| 名称 | {step.get('name', '')} |
| 动作 | {step.get('action', '')} |
| 输入 | {inputs[0] if inputs else '（未填）'} |
| 产出 | {args.output} |
| 判据行 | {guide.name} 第 {step.get('criteria', {}).get('line', '')} 行 |
| 禁止读项 | 全库、别步产出、别路回执 |
| 批次 | {args.batch} |
| 代理 | {args.agent} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布.py；本步五查不过，不发下一步卡。

输入清单：

{inputs_text}
""", encoding="utf-8")

    state = {
        "active": True,
        "batch": args.batch,
        "profile": profile.get("name", args.profile),
        "guide": str(guide),
        "manifest": str(manifest_path),
        "task_root": str(task_root),
        "current_step": str(step["id"]),
        "step_dir": str(step_dir),
        "nonce": nonce,
        "allowed_outputs": [args.output],
        "stop_attempts": 0,
        "semantic_review_required": bool(args.semantic_review),
        "passed": False,
        "issued_at": now,
    }
    monitor = Path(__file__).resolve().parent / "17-偷懒监视.py"
    r = subprocess.run(
        [sys.executable, str(monitor), "自检", "--task-root", str(task_root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60,
    )
    if r.returncode != 0:
        print((r.stdout or r.stderr or "偷懒监视自检未过").strip())
        return 2

    marker = {
        "guide": str(guide),
        "profile": state["profile"],
        "task_root": str(task_root),
        "step_dir": str(step_dir),
        "monitor_script": str(monitor),
        "monitor_mode": "strict",
        "confirmer": args.confirmer,
        "started_at": now,
    }
    (task_root / "指南执行.json").write_text(
        json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
    (task_root / "批次状态.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    Ledger(task_root / "五查运行台账.jsonl").append({
        "event": "card",
        "role": "system",
        "batch": args.batch,
        "profile": state["profile"],
        "step": str(step["id"]),
        "nonce": nonce,
        "guide_fp": manifest["guide"]["fp"],
        "ts": now,
    })

    print(f"已开工：{args.batch}")
    print(f"首步 {step['id']} {step.get('name', '')}")
    print(f"路由卡 {card}")
    print(f"nonce {nonce}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
