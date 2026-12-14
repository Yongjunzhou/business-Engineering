#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""确认登记：把确认人的点头写成独立事件，绑步骤与结果指纹。

用法：python 37-确认登记.py --task-root <根> --step-dir <步目录> \
        --confirmer <确认人> [--kind gate|reader|sampling|red_card|after_fact] \
        [--template <填好的人签件>] [--artifact <结果件>] [--answer <答复>]
        [--source 用户消息] [--note <说明>]
退出码：0 已登记；2 用法或读取错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, find_process_doc  # noqa: E402


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--confirmer", required=True)
    ap.add_argument("--kind", default="gate",
                    choices=["gate", "reader", "sampling", "red_card", "after_fact",
                             "exemption", "acceptance", "grade_basis"])
    ap.add_argument("--template", default="")
    ap.add_argument("--answer", default="")
    ap.add_argument("--source", default="用户消息")
    ap.add_argument("--note", default="")
    ap.add_argument("--nonce", default="")
    ap.add_argument("--stop-id", default="",
                    help="停点号，如 S-7.4；停点签署时与 nonce 一起绑定")
    ap.add_argument("--segment", default="",
                    help="段号；停点签署时可选")
    ap.add_argument("--artifact", default="",
                    help="结果件；非步类事件可指入口文件或其他确认件")
    args = ap.parse_args()

    task_root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    step = step_dir.name
    d3 = find_process_doc(step_dir, "D-1-3", step)
    if not d3.is_file():
        if args.artifact:
            d3 = Path(args.artifact)
            if not d3.is_absolute():
                d3 = step_dir / d3
        elif args.kind in ("grade_basis", "acceptance"):
            for cand in (task_root / "10-入口" / "00-入口文件.md",
                         task_root / "入口文件.md"):
                if cand.is_file():
                    d3 = cand
                    break
        if not d3.is_file():
            print(f"缺结果件：{d3}；非步类事件用 --artifact 或入口文件")
            return 2
    if not args.confirmer.strip():
        print("确认人为空")
        return 2
    fp = hashlib.sha256(d3.read_bytes()).hexdigest()[:8]
    rec = {
        "event": "confirm",
        "kind": args.kind,
        "step": step,
        "artifact": d3.name,
        "artifact_fp": fp,
        "confirmer": args.confirmer.strip(),
        "answer": args.answer.strip(),
        "source": args.source.strip(),
        "note": args.note.strip(),
        "nonce": args.nonce.strip() or uuid.uuid4().hex[:8],
        "stop_id": args.stop_id.strip(),
        "segment": args.segment.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if args.template:
        tp = Path(args.template)
        if not tp.is_file():
            print(f"人签件不存在：{tp}")
            return 2
        rec["template"] = tp.name
        rec["template_fp"] = hashlib.sha256(tp.read_bytes()).hexdigest()[:8]
    with (task_root / "确认事件.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"已登记确认：{step} {fp} 确认人 {rec['confirmer']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F1 段授权落地：2026-12-14 定稿（定2）
