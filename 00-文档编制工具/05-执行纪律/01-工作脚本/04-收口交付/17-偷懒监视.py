#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""偷懒监视：自检、检查、停点清单。

用法：
    python 17-偷懒监视.py 自检 --task-root <任务根>
    python 17-偷懒监视.py 检查 --task-root <任务根> [--step-dir <步目录>]
    python 17-偷懒监视.py 停点清单 --task-root <任务根> [--out <清单.md>]

判据：3.4 四类偷懒；P-08 防偷懒；7.3 停点抽检；B-18 停点动作与产出清单。
只读台账与产出，只报不改。红灯退出码 2，黄灯绿灯退出码 0。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import Ledger, new_run_id  # noqa: E402

MECH = "机械"
HUMAN = "人做"
RED = "红"
YELLOW = "黄"
COLUMNS = ("文档编号", "文档名称", "文档行数", "变更行数", "变更说明")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def tables(text: str):
    block: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def action_rows(task_root: Path, step_dir: Path | None = None) -> list[dict]:
    paths = []
    if step_dir:
        p = step_dir / "停点动作清单.md"
        if p.is_file():
            paths = [p]
    if not paths:
        paths = sorted(task_root.rglob("停点动作清单.md"))
    if not paths:
        return []
    path = paths[0]
    text = path.read_text(encoding="utf-8", errors="replace")
    for block in tables(text):
        if len(block) < 2:
            continue
        header = cells(block[0])
        if "动作名称" in header and "办理状态" in header:
            out = []
            for line in block[2:]:
                cs = cells(line)
                if len(cs) < len(header):
                    cs += [""] * (len(header) - len(cs))
                out.append(dict(zip(header, cs)))
            return out
    return []


def flag(flags: list[dict], kind: str, severity: str, step: str, evidence: str) -> None:
    flags.append({
        "flag_id": f"F-{len(flags) + 1:04d}",
        "ts": now(),
        "type": kind,
        "severity": severity,
        "step": step,
        "evidence": evidence,
        "status": "未闭合",
    })


def append_jsonl(path: Path, records: list[dict]) -> None:
    prev = ""
    if path.is_file():
        lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        if lines:
            try:
                prev = json.loads(lines[-1]).get("hash", "")
            except Exception:
                prev = ""
    with path.open("a", encoding="utf-8") as fh:
        for rec in records:
            body = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            rec["prev_hash"] = prev
            digest = hashlib.sha256((prev + body).encode("utf-8")).hexdigest()
            rec["hash"] = digest[:16]
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            prev = rec["hash"]


def ledger_rc(task_root: Path) -> int | None:
    path = task_root / "五查运行台账.jsonl"
    if not path.is_file():
        return None
    lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    for line in reversed(lines[-20:]):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        for key in ("rc", "exit", "code", "returncode"):
            if key in rec:
                try:
                    return int(rec[key])
                except Exception:
                    continue
    return 0


def md_files(task_root: Path) -> list[Path]:
    skip = {"临时", "_archive", "归档"}
    out = []
    for p in sorted(task_root.rglob("*.md")):
        if any(part in skip for part in p.parts):
            continue
        if p.name.startswith("偷懒监视") or p.name.startswith("停点产出清单"):
            continue
        out.append(p)
    return out


REPO_ROOT = Path(__file__).resolve().parents[4]


def resolve_evidence(task_root: Path, evidence: str) -> tuple[Path | None, int | None, int | None]:
    ev = evidence.strip().strip("`")
    raw = ev
    start = end = None
    m = re.match(r"^(.+):(\d+)(?:-(\d+))?$", ev)
    if m and not (len(m.group(1)) == 1 and m.group(1).isalpha()):
        raw = m.group(1)
        start = int(m.group(2))
        end = int(m.group(3)) if m.group(3) else start
    p = Path(raw)
    candidates = [p] if p.is_absolute() else [task_root / raw, REPO_ROOT / raw]
    for c in candidates:
        if c.is_file():
            return c, start, end
    return None, start, end


def evidence_ok(task_root: Path, evidence: str) -> tuple[bool, str]:
    path, start, end = resolve_evidence(task_root, evidence)
    if path is None:
        return False, "证据路径打不开"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines:
        return False, "证据文件为空"
    if start is not None and end is not None and end > len(lines):
        return False, f"行段 {start} 至 {end} 超出文件 {len(lines)} 行"
    return True, ""



def issue_red_cards(task_root: Path, step_dir: Path | None, flags: list[dict]) -> list[str]:
    """红灯即开牌：每条 RED 写一张红牌事件，同批同步同证不重复开。"""
    reds = [x for x in flags if x["severity"] == RED]
    if not reds:
        return []
    state: dict = {}
    sp = task_root / "批次状态.json"
    if sp.is_file():
        try:
            state = json.loads(sp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            state = {}
    batch = str(state.get("batch", ""))
    step = str(state.get("current_step", "")) or (step_dir.name if step_dir else "")
    led = Ledger(task_root / "红牌台账.jsonl")
    rows = led.load()
    issued = {r["card_id"]: r for r in rows if r.get("event") == "issue"}
    closed = {r["card_id"] for r in rows if r.get("event") == "close"}
    open_rows = [r for cid, r in issued.items() if cid not in closed]
    existing = {
        (r.get("batch", ""), r.get("scope", ""), r.get("trigger", ""), r.get("evidence", ""))
        for r in open_rows
    }
    new_ids: list[str] = []
    for f in reds:
        trigger = "偷懒监视红灯：" + str(f.get("type", ""))
        evidence = str(f.get("evidence", ""))
        key = (batch, step, trigger, evidence)
        if key in existing:
            continue
        card_id = new_run_id()
        led.append({
            "event": "issue",
            "card_id": card_id,
            "rule_id": "E-16",
            "batch": batch,
            "trigger": trigger,
            "evidence": evidence,
            "scope": step,
            "root_cause": str(f.get("type", "")),
            "issued_by": "17 号偷懒监视",
            "upgrade": "换代理重跑",
            "ts": datetime.now().isoformat(timespec="seconds"),
        })
        existing.add(key)
        new_ids.append(card_id)
    return new_ids


def check(task_root: Path, step_dir: Path | None) -> int:
    flags: list[dict] = []
    rows = action_rows(task_root, step_dir)
    if not rows:
        has_docs = bool(step_dir and step_dir.is_dir()
                        and any(step_dir.glob("D-1-*.md")))
        if has_docs:
            flag(flags, "跳步", YELLOW, "停点",
                 "停点动作清单缺失或没有动作表；补件后复核")
        else:
            flag(flags, "跳步", RED, "停点",
                 "停点动作清单缺失，步目录也没有产出")
    for row in rows:
        status = (row.get("办理状态") or "").strip()
        category = (row.get("执行类别") or "").strip()
        name = (row.get("动作名称") or "").strip()
        evidence = (row.get("证据位置") or "").strip()
        if status == "未办":
            kind = "跳步" if category == MECH else "浅做"
            sev = RED if category == MECH else YELLOW
            flag(flags, kind, sev, name, f"未办：{name}")
        elif status == "已办":
            if evidence in ("", "无"):
                flag(flags, "表演做", RED, name, f"已办但无证据：{name}")
            else:
                ok, why = evidence_ok(task_root, evidence)
                if not ok:
                    flag(flags, "假做", RED, name, f"已办但{why}：{name}")
        elif status == "不适用" and not evidence:
            flag(flags, "浅做", YELLOW, name, f"不适用但未写理由：{name}")

    rc = ledger_rc(task_root)
    if rc is None:
        flag(flags, "跳步", RED, "台账", "五查运行台账缺失")
    elif rc != 0:
        flag(flags, "假做", YELLOW, "台账", f"五查台账最近失败，退出码 {rc}")

    if step_dir and step_dir.is_dir():
        docs = [p for p in step_dir.rglob("*.md")]
        if not docs:
            flag(flags, "跳步", RED, step_dir.name, "步目录没有 Markdown 产出")
        for p in docs:
            if p.stat().st_size == 0:
                flag(flags, "表演做", RED, p.name, "产出为空文件")

    append_jsonl(task_root / "偷懒监视.jsonl", flags)
    new_cards = issue_red_cards(task_root, step_dir, flags)
    if new_cards:
        print(f"已开红牌 {len(new_cards)} 张：" + "、".join(new_cards))
    red = sum(1 for x in flags if x["severity"] == RED)
    yellow = sum(1 for x in flags if x["severity"] == YELLOW)
    lines = ["# 偷懒监视", "", f"> 时间：{now()}｜红 {red}｜黄 {yellow}｜绿 {max(0, len(flags) - red - yellow)}", ""]
    lines += ["| 旗标 | 类型 | 等级 | 步骤 | 证据 | 状态 |", "|---|---|---|---|---|---|"]
    for x in flags:
        lines.append(f"| {x['flag_id']} | {x['type']} | {x['severity']} | {x['step']} | {x['evidence']} | {x['status']} |")
    (task_root / "偷懒监视.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"偷懒监视：红 {red}，黄 {yellow}，共 {len(flags)} 条")
    return 2 if red else 0


def line_hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def snapshot_path(task_root: Path) -> Path:
    return task_root / "停点快照.json"


def doc_no(p: Path, root: Path) -> str:
    rel = p.relative_to(root)
    parent = rel.parts[0] if len(rel.parts) > 1 else ""
    m = re.match(r"^(\d+)", p.stem)
    prefix = m.group(1) if m else ""
    if parent and prefix:
        pm = re.match(r"^(\d+)", parent)
        return f"{pm.group(1) if pm else parent}-{prefix}"
    return prefix or p.stem


def stop_list(task_root: Path, out: Path) -> int:
    old = {}
    sp = snapshot_path(task_root)
    if sp.is_file():
        try:
            old = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    rows = []
    total_unchanged = 0
    for p in md_files(task_root):
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        hs = [line_hash(x) for x in lines]
        rel = p.relative_to(task_root).as_posix()
        prev = old.get(rel)
        if prev and prev.get("hashes") == hs:
            total_unchanged += 1
            continue
        if prev:
            sm = difflib.SequenceMatcher(None, prev.get("hashes", []), hs, autojunk=False)
            changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
            note = "改动"
        else:
            changed = len(lines)
            note = "新建"
        rows.append((doc_no(p, task_root), p.stem, len(lines), changed, note))
    rows.sort()
    body = ["# 停点产出清单", "", f"> 时间：{now()}｜产出 {len(rows)} 份｜未动 {total_unchanged} 份", "",
            "| 文档编号 | 文档名称 | 文档行数 | 变更行数 | 变更说明 |", "|---|---|---|---|---|"]
    for r in rows:
        body.append("| " + " | ".join(str(x) for x in r) + " |")
    out.write_text("\n".join(body) + "\n", encoding="utf-8")
    snap = {}
    for p in md_files(task_root):
        rel = p.relative_to(task_root).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        snap[rel] = {"lines": len(text.splitlines()), "hashes": [line_hash(x) for x in text.splitlines()]}
    sp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    print(f"停点清单：产出 {len(rows)} 份，未动 {total_unchanged} 份，写到 {out}")
    return 0


def verify_chain(task_root: Path) -> int:
    path = task_root / "偷懒监视.jsonl"
    if not path.is_file():
        print("没有监视日志，链不算有")
        return 0
    prev = ""
    lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    for n, line in enumerate(lines, 1):
        try:
            rec = json.loads(line)
        except Exception:
            print(f"第 {n} 行不是 JSON")
            return 2
        got = rec.pop("hash", None)
        ph = rec.pop("prev_hash", None)
        if not got or ph is None:
            print(f"第 {n} 行缺 hash 或 prev_hash")
            return 2
        body = json.dumps(rec, ensure_ascii=False, sort_keys=True)
        want = hashlib.sha256((ph + body).encode("utf-8")).hexdigest()[:16]
        if ph != prev or got != want:
            print(f"第 {n} 行断链：prev_hash 或 hash 不符")
            return 2
        prev = got
    print(f"链完整，{len(lines)} 条")
    return 0


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}


def switch_audit(task_root: Path) -> int:
    st = read_json(task_root / "批次状态.json")
    mk = read_json(task_root / "指南执行.json")
    active = bool(st.get("active"))
    state_monitor = str(st.get("monitor", "")).strip()
    state_mode = str(st.get("monitor_mode", "")).strip()
    marker_mode = str(mk.get("monitor_mode", "")).strip()
    manifest_monitor = ""
    if st.get("manifest"):
        m = read_json(Path(st["manifest"]))
        step = next((s for s in m.get("steps", [])
                     if str(s.get("id")) == str(st.get("current_step"))), None)
        if step is not None:
            manifest_monitor = str(step.get("monitor", "开")).strip() or "开"
    problems = []
    if active:
        if manifest_monitor and manifest_monitor != state_monitor:
            problems.append("清单监控与状态监控不一致")
        want = "strict" if state_monitor == "开" else ""
        if state_mode != want:
            problems.append("状态 monitor_mode 与监控值不符")
        if marker_mode != want:
            problems.append("标记 monitor_mode 与状态不符")
    elif marker_mode:
        problems.append("有标记无活动批次，半开")
    verdict = "一致" if not problems else "不一致：" + "；".join(problems)
    rows = [
        ("批次", str(st.get("batch", ""))),
        ("当前步", str(st.get("current_step", ""))),
        ("状态 active", str(active)),
        ("状态监控", state_monitor or "无"),
        ("状态 monitor_mode", state_mode or "空"),
        ("清单监控", manifest_monitor or "无"),
        ("标记 monitor_mode", marker_mode or "空"),
        ("判定", verdict),
    ]
    print("| 项 | 值 |")
    print("|---|---|")
    for k, v in rows:
        print(f"| {k} | {v} |")
    return 0 if not problems else 2


def table_rows(path: Path, required: tuple[str, ...]) -> list[dict]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    for block in tables(text):
        header = cells(block[0])
        if all(c in header for c in required):
            rows = []
            for line in block[2:]:
                cs = cells(line)
                if len(cs) < len(header):
                    cs += [""] * (len(header) - len(cs))
                rows.append(dict(zip(header, cs)))
            return rows
    return []


def exit_check(task_root: Path, stage: str, exit_file: str, record: str, plan: str) -> int:
    problems = []
    exit_path = Path(exit_file) if exit_file else task_root / "90-停点清单" / f"阶段出口-{stage}.md"
    if not exit_path.is_absolute():
        exit_path = Path.cwd() / exit_path
    rows = table_rows(exit_path, ("项", "类型", "状态", "证据"))
    if not rows:
        problems.append(f"阶段出口表缺失或没有出口项：{exit_path}")
    for row in rows:
        name = row.get("项", "").strip()
        status = row.get("状态", "").strip()
        ev = row.get("证据", "").strip()
        if status == "未办":
            problems.append(f"未办：{name}")
        elif status == "已办" and ev in ("", "无"):
            problems.append(f"已办无证据：{name}")
        elif status == "不适用" and not ev:
            problems.append(f"不适用无理由：{name}")
        elif status not in ("已办", "未办", "不适用"):
            problems.append(f"状态坏值：{name}｜{status}")
    rec_path = Path(record) if record else task_root / "40-正文编写" / "10-第二批改动记录.md"
    if not rec_path.is_absolute():
        rec_path = Path.cwd() / rec_path
    blocks = table_rows(rec_path, ("块次", "范围", "状态", "证据"))
    if not blocks:
        problems.append(f"块状态表缺失：{rec_path}")
    for row in blocks:
        if row.get("状态", "").strip() == "未办":
            problems.append(f"块未办：{row.get('块次', '').strip()}")
    plan_path = Path(plan) if plan else task_root / "40-正文编写" / "09-第二批方案.md"
    if not plan_path.is_absolute():
        plan_path = Path.cwd() / plan_path
    plan_blocks = table_rows(plan_path, ("块次", "改动单元", "位置"))
    if plan_blocks:
        plan_names = [r.get("块次", "").strip() for r in plan_blocks if r.get("块次", "").strip()]
        rec_names = [r.get("块次", "").strip() for r in blocks if r.get("块次", "").strip()]
        missing = [x for x in plan_names if x not in rec_names]
        extra = [x for x in rec_names if x not in plan_names]
        if missing:
            problems.append("改动记录缺块：" + "、".join(missing))
        if extra:
            problems.append("改动记录多块：" + "、".join(extra))
    print(f"阶段出口：{stage}")
    for p in problems:
        print(f"- {p}")
    print(f"结论：{'未闭合' if problems else '闭合'}")
    return 2 if problems else 0


def self_test(task_root: Path) -> int:
    if not task_root.is_dir():
        print(f"任务根不存在：{task_root}")
        return 2
    probe = task_root / ".监视自检.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        print(f"任务根不可写：{exc}")
        return 2
    print("偷懒监视自检通过")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("自检")
    p1.add_argument("--task-root", required=True)
    p2 = sub.add_parser("检查")
    p2.add_argument("--task-root", required=True)
    p2.add_argument("--step-dir", default="")
    p3 = sub.add_parser("停点清单")
    p3.add_argument("--task-root", required=True)
    p3.add_argument("--out", default="")
    p4 = sub.add_parser("校验")
    p4.add_argument("--task-root", required=True)
    p5 = sub.add_parser("开关")
    p5.add_argument("--task-root", required=True)
    p6 = sub.add_parser("出口")
    p6.add_argument("--task-root", required=True)
    p6.add_argument("--stage", default="第四停点")
    p6.add_argument("--exit-file", default="")
    p6.add_argument("--record", default="")
    p6.add_argument("--plan", default="")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    if args.cmd == "自检":
        return self_test(root)
    if args.cmd == "检查":
        step = Path(args.step_dir).resolve() if args.step_dir else None
        return check(root, step)
    if args.cmd == "校验":
        return verify_chain(root)
    if args.cmd == "开关":
        return switch_audit(root)
    if args.cmd == "出口":
        return exit_check(root, args.stage, args.exit_file, args.record, args.plan)
    out = Path(args.out).resolve() if args.out else root / "停点产出清单.md"
    return stop_list(root, out)


if __name__ == "__main__":
    sys.exit(main())
