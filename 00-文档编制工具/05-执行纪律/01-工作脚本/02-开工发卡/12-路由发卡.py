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
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, Ledger, artifact, atomic_write_text, claim_document,
    concrete_outputs, document_conflict, ensure_utf8, find_task_root,
    load_profile, owner_session, publish_stages, read_progress, session_id,
    set_progress, step_by_id,
)


def required_rules(step: str) -> list[dict]:
    """本步产出要守的规则集：步骤条目 + 步号首段的前缀规则，按文件合并条款。"""
    p = (Path(__file__).resolve().parents[2] / "03-判据参数"
         / "09-规则归属" / "01-规则归属.json")
    if not p.is_file():
        return []
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    rules = d.get("output_rules") or {}
    if rules:
        items = list((rules.get("steps") or {}).get(step) or [])
        items += list((rules.get("prefix") or {}).get(str(step).split(".")[0]) or [])
    else:
        # 旧版登记：steps 与 prefix_rules 顶层并列。
        items = list((d.get("steps") or {}).get(step) or [])
        items += list((d.get("prefix_rules") or {}).get(str(step).split(".")[0]) or [])
    merged = {}
    for r in items:
        f = str(r.get("file") or "").strip()
        c = str(r.get("clauses") or "").strip()
        if not f:
            continue
        if f in merged:
            if c and c not in merged[f]:
                merged[f] = (merged[f] + "、" + c) if merged[f] else c
        else:
            merged[f] = c
    return [{"file": f, "clauses": c} for f, c in merged.items()]


def open_red_cards(root: Path) -> bool:
    p = root / "红牌台账.jsonl"
    if not p.is_file():
        return False
    issued, closed = set(), set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued.add(rec.get("card_id"))
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return bool(issued - closed)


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
    ap.add_argument("--work-item", default="",
                    help="按工作项发卡；当前步由冻结清单与步骤进度推导")
    ap.add_argument("--step", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--action", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--output", default="")
    ap.add_argument("--criteria", default="")
    ap.add_argument("--prev", default="")
    ap.add_argument("--judgment-class", default="",
                    choices=["", "机械件", "判断件", "决策件"],
                    help="本步产出按 3.7 判类；不填则取清单或未标")
    ap.add_argument("--mode", choices=["strict", "legacy"], default="strict")
    ap.add_argument("--profile", default="doc-authoring")
    ap.add_argument("--agent", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--work-dir", default="")
    args = ap.parse_args()

    task_root = Path(args.task_root).resolve()
    if not task_root.is_dir():
        task_root = find_task_root(task_root)
    if open_red_cards(task_root):
        print("有未闭合红牌；不发卡")
        return 2

    progress = read_progress(task_root)
    state_path = task_root / "批次状态.json"
    old_state = {}
    if state_path.is_file():
        try:
            old_state = json.loads(state_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            old_state = {}
    sid = session_id()
    old_owner = owner_session(old_state)
    if old_state.get("active") and old_owner and old_owner != sid:
        print(f"批次由另一会话持有：{old_owner}｜批次 {old_state.get('batch', '')}｜"
              f"步 {old_state.get('current_step', '')}；本会话不发卡。")
        return 2

    if args.step and not args.work_item:
        msg = ("发卡只认工作项号：当前步由冻结清单与步骤进度推导，不由调用者传。"
               "--step 是弃用写法，改用 --work-item <工作项号>。")
        if args.mode == "strict":
            print(msg)
            return 2
        print("WARN " + msg + "（legacy 档放行，窗口结束后删）")

    if args.work_item:
        mf = Path(args.manifest) if args.manifest else Path(str(old_state.get("manifest") or ""))
        if mf and not mf.is_absolute():
            mf = task_root / mf
        if not mf.is_file():
            print("按工作项发卡但找不到冻结清单")
            return 2
        try:
            m = json.loads(mf.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            print("冻结清单读不了")
            return 2
        current = str(old_state.get("current_step") or "")
        s = step_by_id(m, current) if current else None
        if not s:
            print("工作项没有当前步；先跑 11 开工")
            return 2
        args.step = current
        args.name = str(s.get("name") or "")
        args.action = str(s.get("action") or "")
        args.output = str((s.get("outputs") or [""])[0])
        args.criteria = str((s.get("criteria") or {}).get("clause")
                            or (s.get("criteria") or {}).get("quote") or "")
        if not args.input:
            args.input = list(s.get("inputs") or [])
        if not (args.name and args.action and args.output):
            print(f"步 {current} 缺名称、动作或产出；清单不完整")
            return 2
    elif not (args.step and args.name and args.action and args.output and args.criteria):
        print("发卡须给 --work-item，或给齐 --step、--name、--action、--output、--criteria")
        return 2

    manifest_path = Path(args.manifest) if args.manifest else Path(old_state.get("manifest", ""))
    if manifest_path and not manifest_path.is_absolute():
        manifest_path = task_root / manifest_path
    manifest = {}
    step = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
            step = step_by_id(manifest, args.step) or {}
        except Exception:
            manifest = {}

    prev_id = args.prev
    if not prev_id and manifest:
        ids = [str(s.get("id")) for s in manifest.get("steps", [])]
        if str(args.step) in ids:
            i = ids.index(str(args.step))
            prev_id = ids[i - 1] if i > 0 else ""
    if prev_id:
        rec = (progress.get("steps") or {}).get(str(prev_id)) or {}
        if rec.get("status") != "passed":
            print(f"上一步 {prev_id} 未 passed，不发卡。")
            return 1

    prof = load_profile(args.profile)

    if prev_id:
        prev_dir = find_step_dir(task_root, prev_id, prof)
        if not prev_dir:
            print(f"找不到上一步目录：{prev_id}")
            return 2
        cmd = [
            sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py"), str(prev_dir),
            "--mode", args.mode, "--role", "writer",
            "--batch", args.batch, "--agent", args.agent or "主笔",
            "--profile", args.profile,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"上一步 {prev_id} 五查未过，不发卡。")
            tail = [x for x in (r.stdout or "").splitlines() if "FAIL" in x]
            for line in tail[:12]:
                print("  " + line.strip())
            return 1

    if any(x in args.action for x in ("并", "以及", "、", "同时")):
        print(f"动作不是单一动作：{args.action}")
        return 1

    from 工作项状态 import read_state
    focus = read_state(task_root).get("focus") or "—"

    nonce = uuid.uuid4().hex[:8]
    step_dir = task_root / (args.work_dir or step.get("work_dir") or args.step)
    step_dir.mkdir(parents=True, exist_ok=True)
    card = step_dir / "路由卡.md"

    inputs = "\n".join(f"- `{x}`" for x in args.input) or "- （未填，开工前补）"
    rules = required_rules(args.step)
    rules_cell = "；".join(
        f"`{Path(r['file']).name}`（{r['clauses']}）" for r in rules) or "（未登记）"
    rules_list = "\n".join(
        f"- `{r['file']}`（{r['clauses']}）" for r in rules) or "- （未登记）"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    pub_order = publish_stages()["order_text"]
    card.write_text(f"""# 路由卡 {args.step}

| 栏目 | 内容 |
|---|---|
| 步号 | {args.step} |
| 名称 | {args.name} |
| 动作 | {args.action} |
| 输入 | {args.input[0] if args.input else '（未填）'} |
| 必读规则 | {rules_cell} |
| 产出 | {args.output} |
| 发布次序 | {pub_order} |
| 反偷懒点 | 同一判读理由超过五成按空转退回；6.7 断点不得少于 6.8 冷读 |
| 承重件 | {'、'.join(step.get('load_bearing') or []) or '按表C-5'} |
| 判断类别 | {args.judgment_class or (old_state.get('judgment_class') if str(old_state.get('judgment_class_step') or '') == str(args.step) else '') or step.get('judgment_class') or '判断件'} |
| 判据 | {step.get('criteria', {}).get('clause') or args.criteria} |
| 判据行 | {args.criteria} |
| 停点与授权 | {step.get('stop') or '无'} |
| 禁止读项 | {step.get('forbidden') or '全库、别步产出、别路回执'} |
| 工作项 | {focus} |
| 焦点 | {focus} |
| 批次 | {args.batch} |
| 拆分 | {step.get('split', '按特征')} |
| 工作目录 | {args.work_dir or step.get('work_dir') or args.step} |
| 闸门 | {len(step.get('gate') or [])} 条 |
| 代理 | {args.agent or '主笔'} |
| nonce | {nonce} |
| 发卡时间 | {now} |

开工只读上面输入行段；写产出只走 发布.py；本步五查不过，不发下一步卡。

输入清单：

{inputs}

必读规则（D-1-1 第一项逐件列，留 read_id）：

{rules_list}
""", encoding="utf-8")

    outs = concrete_outputs(args.output, task_root)
    for doc in outs:
        rec = document_conflict(doc, sid, task_root)
        if rec:
            print(f"文档 {doc} 已由会话 {rec.get('session_id') or '无主'}"
                  f"（批次 {rec.get('batch', '')}）占用；本会话不发卡。")
            return 2

    monitor = str(step.get("monitor", old_state.get("monitor", "开"))).strip() or "开"
    same_step = str(old_state.get("judgment_class_step") or "") == str(args.step)
    judgment_class = (args.judgment_class
                      or (old_state.get("judgment_class") if same_step else "")
                      or step.get("judgment_class") or "判断件")
    state = {
        **old_state,
        "active": True,
        "owner": old_state.get("owner") or {
            "session_id": sid, "pid": os.getpid(), "started_at": now,
        },
        "batch": args.batch,
        "profile": args.profile,
        "task_root": str(task_root),
        "manifest": str(manifest_path) if manifest_path.is_file() else old_state.get("manifest", ""),
        "current_step": args.step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or args.step),
        "split": step.get("split", old_state.get("split", "按特征")),
        "judgment_class": judgment_class,
        "judgment_class_step": str(args.step),
        "split_sheet": "",
        "routes": [],
        "monitor": monitor,
        "monitor_mode": "strict" if monitor == "开" else "",
        "manifest_kind": manifest.get("kind", old_state.get("manifest_kind", "")),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "allowed_outputs": [args.output],
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }
    atomic_write_text(state_path,
                      json.dumps(state, ensure_ascii=False, indent=2))
    set_progress(task_root, args.step, "current",
                 batch=args.batch, step_dir=str(step_dir))

    for doc in outs:
        ok, why = claim_document(doc, state, task_root)
        if not ok:
            print(why)
            return 2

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
