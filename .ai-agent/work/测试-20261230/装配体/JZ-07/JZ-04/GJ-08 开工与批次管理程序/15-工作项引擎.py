#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项引擎：查看、释放、聚焦、交接、例外、重开、偏差、覆盖、快照、依据、收口、暂停、关闭、设置。

命令入口为 01-工作脚本/01-命令入口/02-批次管理.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构", "GJ-07 步骤卡与提示渲染件"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, active_states, atomic_write_text, dispatch_main, ensure_utf8,
    find_process_doc, find_table, owner_session, parse_tables, process_doc_path,
    purge_claims, read_claims, read_json_file, read_progress, read_text,
    release_documents, resolve_location, run_process, session_id, set_progress, sha8,
)
from 工作项状态 import (  # noqa: E402
    close as close_item, complete as complete_item, handoff, new_work_item,
    pause as pause_item, read_state, set_focus, write_state,
)
from 批次共用 import confirmer_problem as _confirmer_problem, ledger_path as _subagent_ledger_path, signer_problem as _signer_problem, write_json as _write_json  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 批次状态  # noqa: E402


def open_subagents(task_root: Path) -> list[str]:
    p = _subagent_ledger_path(task_root)
    if not p.is_file():
        return []
    started, done = {}, set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        route = str(rec.get("route") or "")
        if rec.get("event") in ("start", "起"):
            started[route] = rec
        elif rec.get("event") in ("done", "收"):
            done.add(route)
    return sorted(r for r in started if r not in done)


def 查看(args) -> int:
    root = Path(args.root).resolve() if args.root else ROOT
    actives = active_states(root)
    purge_claims(root)
    docs = read_claims(root).get("documents") or {}
    print("| 任务根 | 批次 | 当前步 | 工作项 | 放行状态 | 会话 |")
    print("|---|---|---|---|---|---|")
    for _, st in actives:
        release = "放行" if st.get("active") and not st.get("released") else "未放行"
        print(f"| {st.get('task_root', '')} | {st.get('batch', '')} | "
              f"{st.get('current_step', '')} | {st.get('work_item', '')} | "
              f"{release} | {owner_session(st) or '无主'} |")
    if not actives:
        print("| （无活动批次） | | | | | |")
    print("")
    print("| 文档 | 批次 | 工作项 | 会话 | 任务根 |")
    print("|---|---|---|---|---|")
    for doc, rec in sorted(docs.items()):
        print(f"| {doc} | {rec.get('batch', '')} | {rec.get('batch', '')} | "
              f"{rec.get('session_id') or '无主'} | {rec.get('task_root', '')} |")
    if not docs:
        print("| （无文档占用） | | | | |")
    return 0


def 释放(args) -> int:
    root = Path(args.task_root).resolve()
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("释放须 --confirmer 与 --reason；" + problem)
        return 2
    hist = root / "提交历史.jsonl"
    if hist.is_file():
        pending_ops: dict[str, dict] = {}
        for line in hist.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            op = str(rec.get("op_id") or "")
            if rec.get("event") == "commit_begin" and rec.get("status") == "pending":
                pending_ops[op] = rec
            elif rec.get("event") == "commit" and rec.get("status") == "done":
                pending_ops.pop(op, None)
            elif rec.get("event") in ("commit_void", "commit_fail"):
                pending_ops.pop(op, None)
        if pending_ops:
            first = next(iter(pending_ops.values()))
            print(f"提交未完成，批次保持占用；等待原因：工作项 {first.get('work_item', '')} "
                  f"的提交（{first.get('document', '')}）未完成，先跑 批次管理 提交 --whole 再释放")
            return 1
    if not st.get("active"):
        marker = root / "指南执行.json"
        if marker.is_file():
            marker.unlink()
        removed = release_documents(root, root)
        print(f"批次已不活动；清文档占用 {removed} 条")
        return 0
    st["active"] = False
    st["released"] = {
        "by": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "session": session_id(),
    }
    ws = read_state(root)
    for rec in (ws.get("work_items") or {}).values():
        if rec.get("status") in ("active", "paused", "created"):
            rec["status"] = "released"
            rec["focus"] = False
    ws["focus"] = ""
    write_state(root, ws)
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    marker = root / "指南执行.json"
    if marker.is_file():
        marker.unlink()
    removed = release_documents(root, root)
    Ledger(root / "开关台账.jsonl").append({
        "event": "release",
        "batch": st.get("batch", ""),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "session": session_id(),
        "documents_removed": removed,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已释放 {root}；清文档占用 {removed} 条")
    return 0


def 聚焦(args) -> int:
    if not set_focus(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "focus", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已聚焦 {args.work_item}")
    return 0


def 交接(args) -> int:
    if not args.new_session.strip():
        print("交接须 --new-session、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("交接须 --new-session、--confirmer 与 --reason；" + problem)
        return 2
    pending = open_subagents(Path(args.task_root).resolve())
    if pending and not args.force:
        print("有未收子代理：" + "、".join(pending) + "；收齐再交，或加 --force")
        return 2
    if not handoff(args.task_root, args.work_item, args.new_session.strip(),
                   args.confirmer.strip(), args.reason.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "handoff", "work_item": args.work_item,
        "new_session": args.new_session.strip(),
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已交接 {args.work_item} 到 {args.new_session.strip()}")
    return 0


def 例外(args) -> int:
    """登记停点例外：交接或例外；只由确认人发起，记停点台账与开关台账。"""
    root = Path(args.task_root).resolve()
    problem = _signer_problem(args)
    if problem:
        print("例外须 --confirmer 与 --reason；" + problem)
        return 2
    kind = args.type.strip()
    if kind not in ("交接", "例外"):
        print("例外类型只许「交接」或「例外」")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec = {
        "event": "exception",
        "work_item": args.work_item or "",
        "type": kind,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "until": args.until.strip(),
        "status": "放行",
        "ts": now,
    }
    Ledger(root / "停点台账.jsonl").append(rec)
    Ledger(root / "开关台账.jsonl").append({
        "event": "exception",
        "work_item": args.work_item or "",
        "type": kind,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "until": args.until.strip(),
        "ts": now,
    })
    print(f"已登记例外：{kind}｜{args.reason.strip()}")
    return 0


def 重开(args) -> int:
    """把一步退回 current，保留台账，记 reopen；段授权挂起，须重签。"""
    root = Path(args.task_root).resolve()
    problem = _signer_problem(args)
    if problem:
        print("重开须 --confirmer 与 --reason；" + problem)
        return 2
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    step = str(args.step).strip()
    manifest_path = Path(str(st.get("manifest") or ""))
    if not manifest_path.is_file():
        print("找不到冻结清单")
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        print("冻结清单读不了")
        return 2
    steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
    target = next((s for s in steps if str(s.get("id")) == step), None)
    if not target:
        print(f"清单里没有步 {step}")
        return 2
    progress = read_progress(root)
    rec = (progress.get("steps") or {}).get(step) or {}
    from_status = str(rec.get("status") or "pending")
    if from_status not in ("passed", "failed", "current"):
        print(f"步 {step} 状态是 {from_status}；只重开已过、已失败或正在做的步")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sid = session_id()
    step_dir = root / (args.work_dir or target.get("work_dir") or step)
    step_dir.mkdir(parents=True, exist_ok=True)
    output = args.output.strip() or str(step_dir / "01-改动记录.md")
    batch = str(st.get("batch") or "")
    work_item = f"{batch}-{step}"
    new_work_item(root, work_item, output, str(st.get("mode") or "编制型"), batch, sid)
    seg = st.get("segment") or {}
    if seg:
        seg["status"] = "挂起"
        st["segment"] = seg
        Ledger(root / "停点台账.jsonl").append({
            "event": "segment_status", "segment": seg.get("id", ""),
            "status": "挂起", "reason": "重开一步，段授权挂起",
            "ts": now,
        })
    st.update(批次状态.reopen_update(
        args=args, step=step, step_dir=step_dir, target=target, sid=sid,
        now=now, output=output, work_item=work_item, from_status=from_status,
    ))
    _write_json(sp, st)
    set_progress(root, step, "current", batch=batch, step_dir=str(step_dir))
    Ledger(root / "开关台账.jsonl").append({
        "event": "reopen", "step": step, "from": from_status,
        "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
        "session": sid, "ts": now,
    })
    print(f"已重开 {step}（原 {from_status}）；台账保留，段授权挂起")
    return 0


def 偏差(args) -> int:
    """偏差登记：规则、范围、确认人、到期与关闭判据；或按编号关闭。"""
    root = Path(args.task_root).resolve()
    p = root / "偏差登记.jsonl"
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("偏差须实名确认人：" + cproblem)
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if args.close.strip():
        if not args.reason.strip():
            print("关闭偏差须 --reason")
            return 2
        hit = None
        for rec in Ledger(p).load():
            if rec.get("event") == "open" and str(rec.get("id")) == args.close.strip():
                hit = rec
        if not hit:
            print(f"找不到偏差 {args.close.strip()}")
            return 2
        Ledger(p).append({
            "event": "close", "id": args.close.strip(),
            "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
            "ts": now,
        })
        print(f"已关闭偏差 {args.close.strip()}")
        return 0
    if not (args.rule.strip() and args.scope.strip() and args.reason.strip()
            and args.expires.strip() and args.close_when.strip()):
        print("偏差须 --rule、--scope、--reason、--expires 与 --close-when")
        return 2
    try:
        datetime.strptime(args.expires.strip(), "%Y-%m-%d")
    except ValueError:
        print(f"到期日写法不合：{args.expires.strip()}；用 YYYY-MM-DD")
        return 2
    opens = [r for r in Ledger(p).load() if r.get("event") == "open"]
    seq = len(opens) + 1
    dev_id = f"DEV-{datetime.now().strftime('%Y%m%d')}-{seq:02d}"
    Ledger(p).append({
        "event": "open", "id": dev_id, "rule": args.rule.strip(),
        "scope": args.scope.strip(), "reason": args.reason.strip(),
        "confirmer": args.confirmer.strip(),
        "opened": datetime.now().strftime("%Y-%m-%d"),
        "expires": args.expires.strip(), "close_when": args.close_when.strip(),
        "status": "open", "ts": now,
    })
    print(f"已登记偏差 {dev_id}；到期 {args.expires.strip()}")
    return 0


def 覆盖(args) -> int:
    """登记前步产出的覆盖：旧步、路径、确认人与理由。"""
    root = Path(args.task_root).resolve()
    if not (args.old_step.strip() and args.path.strip()):
        print("覆盖须 --old-step、--path、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("覆盖须 --old-step、--path、--confirmer 与 --reason；" + problem)
        return 2
    p = Path(args.path.strip())
    p = p.resolve() if p.is_absolute() else (root / p).resolve()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    Ledger(root / "开关台账.jsonl").append({
        "event": "supersede", "old_step": args.old_step.strip(),
        "path": str(p), "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(), "session": session_id(), "ts": now,
    })
    print(f"已登记覆盖：{args.old_step.strip()} 的 {p}")
    return 0


def 快照(args) -> int:
    """按本步 D-1-2 的产出文档列，存计划时的文件快照与指纹。"""
    root = Path(args.task_root).resolve()
    st = read_json_file(root / "批次状态.json")
    if not st:
        print("任务根没有批次状态")
        return 2
    step = str(args.step or st.get("current_step") or "")
    step_dir = Path(str(st.get("step_dir") or root / step))
    plan = find_process_doc(step_dir, "D-1-2", step)
    raw_items: list[str] = []
    if plan.is_file():
        t = find_table(parse_tables(read_text(plan)), "产出文档")
        if not t:
            print("计划没有产出文档表")
            return 2
        for _, cells in t["rows"]:
            raw = ""
            for i, h in enumerate(t["header"]):
                if "产出文档" in h:
                    raw = cells[i] if i < len(cells) else ""
                    break
            raw_items += [v for v in raw.replace("、", ";").replace("，", ";").split(";")]
    elif str(st.get("model_version") or "") == "4.0":
        # 模型 4.0 无 D-1-2；按本步路由卡「产出」栏登记的计划产出取件。
        card = step_dir / "路由卡.md"
        if not card.is_file():
            print(f"缺计划且缺路由卡：{card}")
            return 2
        m = re.search(r"^\|\s*产出\s*\|\s*(.+?)\s*\|\s*$", read_text(card), re.M)
        raw_items = [v.strip().strip("`") for v in (m.group(1) if m else "").split("；") if v.strip()]
        if not raw_items:
            print("路由卡没有产出栏")
            return 2
    else:
        print(f"缺计划：{plan}")
        return 2
    snap_dir = root / "计划快照" / step
    snap_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for raw in raw_items:
        for v in raw.replace("、", ";").replace("，", ";").split(";"):
            v = v.strip().strip("`")
            if not v:
                continue
            loc = resolve_location(v, step_dir, root)
            p = Path(loc["path"]).resolve() if loc else (step_dir / v).resolve()
            rec = {"path": str(p), "fp": ""}
            if p.is_file():
                fp = sha8(p)
                rec["fp"] = fp
                dest = snap_dir / f"{p.name}-{fp}"
                shutil.copy2(p, dest)
                rec["snapshot"] = str(dest)
            files.append(rec)
    (snap_dir / "清单.json").write_text(json.dumps({
        "step": step, "taken_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": files}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已存计划快照：{step}，{len(files)} 件")
    return 0


def 依据(args) -> int:
    """登记依据换版：路径、现行指纹、确认人与理由。"""
    root = Path(args.task_root).resolve()
    if not args.path.strip():
        print("依据换版须 --path、--confirmer 与 --reason")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("依据换版须 --path、--confirmer 与 --reason；" + problem)
        return 2
    p = Path(args.path.strip())
    p = p.resolve() if p.is_absolute() else (ROOT / p).resolve()
    if not p.is_file():
        print(f"依据文件不存在：{p}")
        return 2
    fp = sha8(p)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    Ledger(root / "开关台账.jsonl").append({
        "event": "source_rebind", "path": str(p), "fp": fp,
        "confirmer": args.confirmer.strip(), "reason": args.reason.strip(),
        "ts": now,
    })
    print(f"已登记依据换版：{p}｜{fp}")
    return 0


def 收口(args) -> int:
    root = Path(args.task_root).resolve()
    _st = read_json_file(root / "批次状态.json")
    _frp = 公共底座.final_review_problem(_st)
    if _frp:
        print("收口前过程末文档质量审核未闭合：" + _frp)
        return 1
    _dep = 公共底座.dependency_problems(root)
    if _dep:
        print("收口前依赖核对未过（过期或断链）：\n- " + "\n- ".join(_dep[:20]))
        return 1
    light = bool(_st.get("light_mode"))
    if not light:
        progress = read_progress(root)
        steps = progress.get("steps") or {}
        if not steps:
            print("没有步骤进度；收口前先跑开工与发卡")
            return 1
        pending = [sid for sid, rec in steps.items() if rec.get("status") != "passed"]
        if pending:
            print("收口前仍有未过步：" + "、".join(sorted(pending)))
            return 1
        audit = (Path(__file__).resolve().parents[1] / "01-命令入口" / "02-批次管理.py")
        if audit.is_file():
            cp = run_process([sys.executable, str(audit), "审计", str(root)], timeout=30)
            if cp.returncode != 0:
                print("收口前状态审计未过：\n" + (cp.stdout or cp.stderr or "").strip())
                return 1
        targets = 公共底座.deliverable_targets(_st)
        if not targets or not any(Path(t).is_file() for t in targets):
            print("收口前缺整份交付文档；先产出交付文档")
            return 1
        prp = root / "发布回执.jsonl"
        pubs = [r for r in (Ledger(prp).load() if prp.is_file() else [])
                if r.get("event") == "publish"]
        for t in targets:
            tp = Path(t)
            if not tp.is_file():
                print(f"收口前整份交付文档不存在：{tp}")
                return 1
            cur = sha8(tp)
            hit = any(
                str(r.get("document") or "") and Path(str(r.get("document"))).resolve() == tp.resolve()
                and str(r.get("fp") or "") == cur
                for r in pubs
            )
            if not hit:
                print(f"收口前整份交付文档未走发布代理正本或指纹不符：{tp}（现行 {cur}）；先 发布代理 正本 发布")
                return 1
        hist = root / "提交历史.jsonl"
        done = hist.is_file() and any(
            rec.get("event") == "commit" and rec.get("status") == "done"
            and str(rec.get("work_item")) == str(args.work_item)
            for rec in Ledger(hist).load()
        )
        if not done:
            print("收口前没有本工作项的 done 提交；先 批次管理 提交 --whole 再收口")
            return 1
        evp = root / "取证事件.jsonl"
        last_ev: dict[str, str] = {}
        if evp.is_file():
            for rec in Ledger(evp).load():
                if rec.get("event") not in ("write", "publish"):
                    continue
                f = rec.get("file") or rec.get("document") or rec.get("out")
                if not f:
                    continue
                fp0 = str(rec.get("fp") or rec.get("version") or "")
                pp = Path(str(f))
                pp = pp.resolve() if pp.is_absolute() else (root / pp).resolve()
                try:
                    rel = pp.relative_to(root.resolve()).as_posix()
                except Exception:
                    continue
                last_ev[rel] = fp0
        chain_bad = []
        seen_fp: dict[str, str] = {}
        if evp.is_file():
            for rec in Ledger(evp).load():
                if rec.get("event") not in ("write", "publish"):
                    continue
                f = rec.get("file") or rec.get("document") or rec.get("out")
                if not f:
                    continue
                fp0 = str(rec.get("fp") or rec.get("version") or "")
                pp = Path(str(f))
                pp = pp.resolve() if pp.is_absolute() else (root / pp).resolve()
                key = str(pp)
                if key in seen_fp and "prev_fp" in rec:
                    prev = str(rec.get("prev_fp") or "")
                    if prev != seen_fp[key]:
                        chain_bad.append(f"{f}（写前 {prev or '无'}，上条事件 {seen_fp[key]}）")
                seen_fp[key] = fp0
        if chain_bad:
            print("收口前发现写入事件断链（写前指纹与上条事件不符）：\n- " + "\n- ".join(chain_bad))
            return 1
        skip_names = {"路由卡.md", "停点卡.md", "停点议单.md", "停点动作清单.md", "形式关回执.md", "入口文件.md"}
        skip_dirs = {"临时", "读据快照", "90-停点清单", "快照", "过程末审核", "审查回执", "执行单回执"}
        bad_files = []
        for pmd in sorted(root.rglob("*.md")):
            rel = pmd.relative_to(root).as_posix()
            parts = set(rel.split("/"))
            if parts & skip_dirs or pmd.name in skip_names:
                continue
            try:
                cur = sha8(pmd)
            except Exception:
                continue
            if last_ev.get(rel) != cur:
                bad_files.append(f"{rel}（现行 {cur}，事件 {last_ev.get(rel) or '无'}）")
        if bad_files:
            print("收口前发现无事件改动（现行指纹与最后写/发事件不符）：\n- " + "\n- ".join(bad_files))
            return 1
    ev_problems = 公共底座.evidence_consistency_problems(root)
    if ev_problems:
        print("收口前证据对账不符：\n- " + "\n- ".join(ev_problems[:20]))
        return 1
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("收口须实名确认人：" + cproblem)
        return 2
    if not complete_item(root, args.work_item, args.confirmer.strip(),
                         args.evidence.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(root / "开关台账.jsonl").append({
        "event": "complete", "work_item": args.work_item,
        "confirmer": args.confirmer.strip(),
        "evidence": args.evidence.strip(),
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已收口 {args.work_item}")
    return 0


def 暂停(args) -> int:
    root = Path(args.task_root).resolve()
    cproblem = _confirmer_problem(args.confirmer.strip())
    if cproblem:
        print("暂停须实名确认人：" + cproblem)
        return 2
    if not pause_item(root, args.work_item, args.confirmer.strip(),
                      args.reason.strip()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(root / "开关台账.jsonl").append({
        "event": "pause", "work_item": args.work_item,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    if args.out and args.version > 0 and args.machine.strip():
        packer = Path(__file__).resolve().parents[1] / "01-命令入口" / "10-发布代理.py"
        r = run_process(
            [sys.executable, str(packer), "包格式", "打包", "--task-root", str(root),
             "--out", args.out, "--version", str(args.version),
             "--machine", args.machine.strip(), "--work-item", args.work_item],
            timeout=120,
        )
        if r.returncode != 0:
            print((r.stdout or r.stderr or "打包失败").strip())
            return r.returncode
        print((r.stdout or "").strip().splitlines()[0])
    print(f"已暂停 {args.work_item}")
    return 0


def 关闭(args) -> int:
    _st = read_json_file(Path(args.task_root).resolve() / "批次状态.json")
    _frp = 公共底座.final_review_problem(_st)
    if _frp:
        print("关闭前过程末文档质量审核未闭合：" + _frp)
        return 1
    if not close_item(args.task_root, args.work_item, session_id()):
        print(f"工作项不存在：{args.work_item}")
        return 2
    Ledger(Path(args.task_root).resolve() / "开关台账.jsonl").append({
        "event": "close", "work_item": args.work_item,
        "session": session_id(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    print(f"已关闭 {args.work_item}")
    return 0


def 设置(args) -> int:
    """由确认人设置批次开关；clause_check 控制条款覆盖是严核还是放行。"""
    root = Path(args.task_root).resolve()
    sp = root / "批次状态.json"
    st = read_json_file(sp)
    if not st:
        print(f"任务根没有批次状态：{sp}")
        return 2
    problem = _signer_problem(args)
    if problem:
        print("设置须 --confirmer 与 --reason；" + problem)
        return 2
    allowed = {
        "clause_check": ("strict", "warn", "off"),
        "monitor": ("开", "关"),
        "monitor_mode": ("strict", ""),
    }
    if args.key not in allowed:
        print(f"不许设置 {args.key}；可设 {'、'.join(allowed)}")
        return 2
    if args.value not in allowed[args.key]:
        print(f"{args.key} 取值只许 {'、'.join(allowed[args.key])}")
        return 2
    owner = owner_session(st)
    if owner and owner != session_id() and not args.takeover:
        print(f"任务根由会话 {owner} 持有；要设置加 --takeover")
        return 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st[args.key] = args.value
    if args.takeover:
        st["owner"] = {"session_id": session_id(), "pid": os.getpid(),
                       "started_at": now}
    atomic_write_text(sp, json.dumps(st, ensure_ascii=False, indent=2))
    Ledger(root / "开关台账.jsonl").append({
        "event": "set",
        "key": args.key,
        "value": args.value,
        "confirmer": args.confirmer.strip(),
        "reason": args.reason.strip(),
        "session": session_id(),
        "ts": now,
    })
    print(f"已设置 {args.key}={args.value}；会话 {session_id()}")
    return 0


def _main_工作项管理() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("查看")
    p1.add_argument("--root", default="")
    p2 = sub.add_parser("释放")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--confirmer", required=True)
    p2.add_argument("--reason", required=True)
    p3 = sub.add_parser("聚焦")
    p3.add_argument("--task-root", required=True)
    p3.add_argument("--work-item", required=True)
    p4 = sub.add_parser("交接")
    p4.add_argument("--task-root", required=True)
    p4.add_argument("--work-item", required=True)
    p4.add_argument("--new-session", required=True)
    p4.add_argument("--confirmer", required=True)
    p4.add_argument("--reason", required=True)
    p4.add_argument("--force", action="store_true",
                    help="有未收子代理时仍交接；须确认人已知情")
    p5 = sub.add_parser("关闭")
    p5.add_argument("--task-root", required=True)
    p5.add_argument("--work-item", required=True)
    p6 = sub.add_parser("收口")
    p6.add_argument("--task-root", required=True)
    p6.add_argument("--work-item", required=True)
    p6.add_argument("--confirmer", required=True)
    p6.add_argument("--evidence", default="")
    p7 = sub.add_parser("暂停")
    p7.add_argument("--task-root", required=True)
    p7.add_argument("--work-item", required=True)
    p7.add_argument("--confirmer", required=True)
    p7.add_argument("--reason", default="")
    p7.add_argument("--out", default="")
    p7.add_argument("--version", type=int, default=0)
    p7.add_argument("--machine", default="")
    p8 = sub.add_parser("设置")
    p8.add_argument("--task-root", required=True)
    p8.add_argument("--key", required=True)
    p8.add_argument("--value", required=True)
    p8.add_argument("--confirmer", required=True)
    p8.add_argument("--reason", required=True)
    p8.add_argument("--takeover", action="store_true")
    p9 = sub.add_parser("例外")
    p9.add_argument("--task-root", required=True)
    p9.add_argument("--work-item", default="")
    p9.add_argument("--type", default="例外", choices=["交接", "例外"])
    p9.add_argument("--confirmer", required=True)
    p9.add_argument("--reason", required=True)
    p9.add_argument("--until", default="")
    p10 = sub.add_parser("重开")
    p10.add_argument("--task-root", required=True)
    p10.add_argument("--step", required=True)
    p10.add_argument("--confirmer", required=True)
    p10.add_argument("--reason", required=True)
    p10.add_argument("--output", default="")
    p10.add_argument("--work-dir", default="")
    p11 = sub.add_parser("偏差")
    p11.add_argument("--task-root", required=True)
    p11.add_argument("--rule", default="")
    p11.add_argument("--scope", default="")
    p11.add_argument("--reason", default="")
    p11.add_argument("--confirmer", required=True)
    p11.add_argument("--expires", default="")
    p11.add_argument("--close-when", default="")
    p11.add_argument("--close", default="")
    p12 = sub.add_parser("覆盖")
    p12.add_argument("--task-root", required=True)
    p12.add_argument("--old-step", required=True)
    p12.add_argument("--path", required=True)
    p12.add_argument("--confirmer", required=True)
    p12.add_argument("--reason", required=True)
    p13 = sub.add_parser("快照")
    p13.add_argument("--task-root", required=True)
    p13.add_argument("--step", default="")
    p14 = sub.add_parser("依据")
    p14.add_argument("--task-root", required=True)
    p14.add_argument("--path", required=True)
    p14.add_argument("--confirmer", required=True)
    p14.add_argument("--reason", required=True)
    args = ap.parse_args()
    handlers = {
        "查看": 查看, "释放": 释放, "聚焦": 聚焦, "交接": 交接, "关闭": 关闭,
        "收口": 收口, "暂停": 暂停, "设置": 设置, "例外": 例外, "重开": 重开,
        "偏差": 偏差, "覆盖": 覆盖, "快照": 快照, "依据": 依据,
    }
    return handlers[args.cmd](args)

def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {}
    for name in ("查看", "释放", "聚焦", "交接", "关闭", "收口", "暂停",
                 "设置", "例外", "重开", "偏差", "覆盖", "快照", "依据"):
        table[name] = (_main_工作项管理, "prefix")
    return dispatch_main("用法：02-批次管理.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
