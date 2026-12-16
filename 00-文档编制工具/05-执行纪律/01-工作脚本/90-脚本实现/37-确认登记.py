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
from 脚本底座 import (  # noqa: E402
    EXEMPT_FILE, ROOT, approved, ensure_utf8, find_process_doc, session_id,
)


def prompt_event_ok(nonce: str) -> bool:
    """提示词事件必须由 06 钩子写入，且标为肯定豁免请求。"""
    nonce = str(nonce or "").strip()
    if not nonce:
        return False
    p = Path(ROOT) / ".ai-agent" / "work" / ".运行态" / "提示词事件.jsonl"
    if not p.is_file():
        return False
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "prompt":
            continue
        if str(rec.get("nonce") or "").strip() != nonce:
            continue
        cur = session_id()
        sid = str(rec.get("session_id") or "").strip()
        if cur and sid and sid != cur:
            continue
        return bool(rec.get("exemption_requested"))
    return False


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
    ap.add_argument("--exemption-target", default="",
                    help="豁免对象；--kind exemption 时必填，路径相对仓根")
    ap.add_argument("--exemption-expires", default="",
                    help="豁免到期日；--kind exemption 时必填，形如 2026-12-20")
    ap.add_argument("--exemption-dir", action="store_true",
                    help="豁免对象是目录，写入 grants.dirs；缺省写入 grants.paths")
    ap.add_argument("--prompt-nonce", default="",
                    help="提示词事件号；--kind exemption 时必填，由 06 提示词前置钩子写入")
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
    confirmer = args.confirmer.strip()
    if not confirmer:
        print("确认人为空")
        return 2
    bad_conf = ("主笔", "AI", "Claude", "模型", "助手", "作者", "自查", "自动")
    if confirmer in ("确认人", "待", "无") or any(x in confirmer for x in bad_conf):
        print(f"确认人不是实名确认人：{confirmer}；自填确认不成立")
        return 2
    if not args.answer.strip():
        print("答复为空；确认人未答，不登记")
        return 2
    fp = hashlib.sha256(d3.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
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
    if args.kind == "exemption":
        if not args.exemption_target or not args.exemption_expires:
            print("豁免登记缺 --exemption-target 或 --exemption-expires")
            return 2
        if not approved(rec["answer"]):
            print("确认人答复不是肯定语；豁免不登记")
            return 2
        if not prompt_event_ok(args.prompt_nonce):
            print("豁免登记缺有效的提示词事件：--prompt-nonce 指不回 06 钩子记下的肯定豁免请求")
            return 2
    with (task_root / "确认事件.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if args.kind == "exemption":
        ep = Path(ROOT) / EXEMPT_FILE
        data = {}
        if ep.is_file():
            try:
                data = json.loads(ep.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data.setdefault("confirmer", rec["confirmer"])
        data.setdefault("reason", rec["note"] or "确认人显性要求豁免")
        data.setdefault("expires", args.exemption_expires)
        data.setdefault("dirs", [])
        data.setdefault("grants", [])
        grant = {
            "target": args.exemption_target,
            "gate": "写入前查",
            "reason": rec["note"],
            "answer": rec["answer"],
            "confirmer": rec["confirmer"],
            "issued_by": rec["confirmer"],
            "nonce": rec["nonce"],
            "prompt_nonce": args.prompt_nonce.strip(),
            "expires": args.exemption_expires,
        }
        if args.exemption_dir:
            grant["dirs"] = [args.exemption_target]
        else:
            grant["paths"] = [args.exemption_target]
        data["grants"].append(grant)
        ep.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"已登记豁免：{args.exemption_target} 到期 {args.exemption_expires} nonce {rec['nonce']}")
    print(f"已登记确认：{step} {fp} 确认人 {rec['confirmer']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F1 段授权落地：2026-12-14 定稿（定2）
