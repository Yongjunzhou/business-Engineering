#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布代理引擎：发布正本、包格式表、台账核对。

命令入口为 08-发布代理/04-发布代理.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, atomic_write_text, claim_document, document_conflict, ensure_utf8,
    find_process_doc, load_profile, parse_tables, publish_stages, read_text,
    session_id, sha8,
)
import legacy20  # noqa: E402
from 工作项状态 import read_state  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    Ledger, atomic_write_text, claim_document, document_conflict,
    ensure_utf8, find_process_doc, load_profile, parse_tables,
    publish_stages, read_text, session_id, sha8,
)
import legacy20  # noqa: E402
from 工作项状态 import read_state  # noqa: E402


def fail(code: str, message: str) -> int:
    print(json.dumps({"ok": False, "code": code, "error": message}, ensure_ascii=False))
    return 2


def open_red_cards(task_root: Path) -> list[dict]:
    p = task_root / "红牌台账.jsonl"
    if not p.is_file():
        return []
    issued, closed = {}, set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "issue":
            issued[rec.get("card_id")] = rec
        elif rec.get("event") == "close":
            closed.add(rec.get("card_id"))
    return [v for k, v in issued.items() if k not in closed]


def step_dir_of(task_root: Path, step: str) -> Path:
    """按步骤进度取该步目录；缺记录时退回任务根/步号。"""
    p = task_root / "步骤进度.json"
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            sd = ((d.get("steps") or {}).get(step) or {}).get("step_dir") or ""
            if sd:
                return Path(sd).resolve()
        except Exception:
            pass
    return (task_root / step).resolve()


def batch_state(task_root: Path) -> dict:
    p = task_root / "批次状态.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def last_read_id(task_root: Path, step: str) -> str:
    last = ""
    for rec in Ledger(task_root / "取证事件.jsonl").load():
        if rec.get("event") == "read" and str(rec.get("step")) == str(step):
            last = str(rec.get("read_id") or "")
    return last


def last_version(task_root: Path, document: Path) -> str:
    rows = []
    for name in ("文档登记.jsonl", "发布回执.jsonl"):
        for rec in Ledger(task_root / name).load():
            try:
                same = Path(str(rec.get("document"))).resolve() == document.resolve()
            except Exception:
                same = str(rec.get("document")) == str(document)
            ver = str(rec.get("version") or "")
            if same and ver:
                rows.append((str(rec.get("ts") or ""), ver))
    rows.sort()
    return rows[-1][1] if rows else ""


def whitelist_ok(task_root: Path, out: Path, allowed: list) -> tuple[bool, str]:
    """产出白名单：具体路径逐条比；描述性产出按当前步目录收口。"""
    concrete, logical = [], []
    for raw in allowed or []:
        s = str(raw).strip()
        if not s:
            continue
        if any(k in s for k in (".md", "/", "\\")):
            p = Path(s)
            concrete.append(str((p if p.is_absolute() else task_root / p).resolve()))
        else:
            logical.append(s)
    if concrete:
        return (str(out) in concrete,
                f"产出不在本步白名单：{out}；白名单 {'、'.join(concrete)}")
    raw_step = str(batch_state(task_root).get("step_dir") or "").strip()
    if raw_step:
        step_dir = Path(raw_step).resolve()
        if out.is_relative_to(step_dir):
            return True, ""
    if logical:
        return False, f"产出不在本步白名单：{out}；本步产出 {'、'.join(logical)}"
    return False, "本步没有产出白名单；先发卡"



_PUBLISH = publish_stages()
STAGES = {k: (v["stage"], v["name"]) for k, v in _PUBLISH["stages"].items()}
ORDER_TEXT = _PUBLISH["order_text"]


def stage_order_message(prev: int, stage: int, prev_name: str, sname: str) -> str:
    """回退时报错：按阶段号说先后，不按已发/要发的变量次序。"""
    return (f"阶段号不能回退：已发 {prev_name}（{prev}），要发 {sname}（{stage}）；"
            f"应先 {sname}（{stage}）后 {prev_name}（{prev}）。"
            f"首次发布按阶段号递增：{ORDER_TEXT}。")


def stage_regress_ok(stage: int, prev: int | None, revision: bool, chain: bool) -> bool:
    """阶段只许前进；回退须同时有 revision 与 chain，单发 --revision 不放行。"""
    return prev is None or stage >= prev or (revision and chain)


def stage_of(out: Path) -> tuple[int, str]:
    for key, val in STAGES.items():
        if out.name.startswith(key):
            return val
    return 2, "内容"


INFRA = ("路由卡", "停点动作清单", "审查拆分单", "修订说明")
INFRA_RECEIPT = ("审查回执", "冷读回执", "对抗回执", "代理回执", "回执-R", "回执R")


def is_infra(name: str) -> bool:
    return any(k in name for k in INFRA) or (
        "回执" in name and any(k in name for k in INFRA_RECEIPT))


def read_before_write(batch: dict) -> bool:
    if "read_before_write" in batch:
        return bool(batch.get("read_before_write"))
    name = str(batch.get("profile") or "").strip()
    if not name:
        return False
    try:
        return bool(load_profile(name).get("read_before_write"))
    except Exception:
        return False


def read_basis(step: str, step_dir: Path) -> dict:
    d1 = find_process_doc(step_dir, "D-1-1", step)
    if not d1.is_file():
        return {}
    ids: list[str] = []
    for t in parse_tables(read_text(d1)):
        h = t["header"]
        if "read_id" not in h:
            continue
        i = h.index("read_id")
        for _, row in t["rows"]:
            if i < len(row):
                rid = row[i].strip().strip("`")
                if rid:
                    ids.append(rid)
    return {"d1": d1.name, "fp": sha8(d1), "read_ids": sorted(set(ids))}


def coverage_fail(step: str, root: Path, step_dir: Path) -> tuple[bool, str]:
    tool = Path(__file__).resolve().parents[1] / "01-工作脚本" / "05-现行命令"
    d1 = find_process_doc(step_dir, "D-1-1", step)
    if not d1.is_file():
        return True, "缺 D-1-1 研读记录；先读规则与范例，再发内容"
    runs = [
        [sys.executable, str(tool / "05-证据核对.py"), "读据核对", str(d1),
         "--task-root", str(root), "--require-read-id"],
        [sys.executable, str(tool / "05-证据核对.py"), "承重件核对",
         "--task-root", str(root), "--step-dir", str(step_dir),
         "--only-coverage"],
    ]
    for cmd in runs:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        if r.returncode != 0:
            tail = [x for x in (r.stdout or "").splitlines() if x.strip()][-8:]
            return True, "；".join(tail) or f"{Path(cmd[1]).name} 退出 {r.returncode}"
    return False, ""


def last_stage(task_root: Path, step: str, since: str = "") -> int | None:
    p = task_root / "取证事件.jsonl"
    if not p.is_file():
        return None
    top = None
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") != "publish" or str(rec.get("step")) != str(step):
            continue
        if since and str(rec.get("ts") or "")[:16] < since[:16]:
            continue
        if rec.get("stage") is not None:
            n = int(rec["stage"])
        else:
            n, _ = stage_of(Path(str(rec.get("out") or rec.get("document") or "")))
        top = n if top is None else max(top, n)
    return top


def stage_name(n: int) -> str:
    for key, val in STAGES.items():
        if val[0] == n:
            return val[1]
    return "内容"


def result_end(p: Path):
    """D-1-3 声明的结束时刻；解析不了返回 None。"""
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    m = re.search(r"结束\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}(?::\d{2})?)", text)
    if not m:
        return None
    t = m.group(2) if m.group(2).count(":") == 2 else m.group(2) + ":00"
    try:
        return datetime.strptime(f"{m.group(1)} {t}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None

def restore(payload: dict) -> int:
    """回退：按快照索引把正本恢复到指定指纹，记 restore 事件。

    由人看守望报告后触发，不接受自动回退；没有快照即拒。
    """
    task_root = Path(payload["task_root"]).resolve()
    out = Path(payload.get("out") or "")
    out = out.resolve() if out.is_absolute() else (task_root / out).resolve()
    want = str(payload.get("fp") or "").strip()
    idx = task_root / "快照索引.jsonl"
    if not idx.is_file():
        return fail("no_snapshot", "没有快照索引；先发布一次再回退")
    pick = None
    for line in idx.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            if Path(str(rec.get("document") or "")).resolve() != out:
                continue
        except Exception:
            continue
        if want and rec.get("fp") != want:
            continue
        pick = rec
    if not pick:
        return fail("no_snapshot", f"没有 {out} 的快照 {want or '（任意）'}")
    snap = Path(str(pick.get("snapshot") or ""))
    if not snap.is_file():
        return fail("no_snapshot_file", f"快照文件不在：{snap}")
    try:
        out.chmod(0o644)
    except OSError:
        pass
    out.write_bytes(snap.read_bytes())
    try:
        out.chmod(0o444)
    except OSError:
        pass
    fp_now = sha8(out)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    receipt = {
        "ok": True,
        "event": "restore",
        "document": str(out),
        "fp": fp_now,
        "restored_from": str(snap),
        "ts": now,
    }
    Ledger(task_root / "取证事件.jsonl").append({**receipt, "out": str(out)})
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def _main_发布正本() -> int:
    ensure_utf8()
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except Exception:
        return fail("bad_json", "输入不是 JSON")
    if str(payload.get("mode") or "") == "restore":
        return restore(payload)
    for key in ("step", "from", "out", "task_root"):
        if not payload.get(key):
            return fail("missing_field", f"缺字段：{key}")

    task_root = Path(payload["task_root"]).resolve()
    src = Path(payload["from"])
    if not src.is_absolute():
        src = (task_root / src).resolve()
    if not src.is_file():
        return fail("no_source", f"暂存稿不存在：{src}")
    out = Path(payload["out"])
    out = out.resolve() if out.is_absolute() else (task_root / out).resolve()

    state = read_state(task_root)
    batch = batch_state(task_root)
    step = str(payload["step"])
    current = str(batch.get("current_step") or "").strip()
    rework = {str(x) for x in (batch.get("rework_range") or [])}
    focus = state.get("focus") or ""
    # 返工段内的非当前步：用该步自己的工作项，不借用当前步的持用者与产出白名单。
    if step != current and step in rework:
        focus = f"{batch.get('batch')}-{step}"
    rec = (state.get("work_items") or {}).get(focus)
    if not rec:
        # 旧批次没有工作项状态：按批次状态回退，兼容 B4 前开工的批次。
        batch_file = task_root / "批次状态.json"
        if batch_file.is_file():
            if batch.get("active"):
                focus = str(batch.get("work_item") or batch.get("batch") or "batch")
                rec = {
                    "work_item": focus,
                    "status": "active",
                    "mode": str(batch.get("mode") or "编制型"),
                }
    if not rec:
        return fail("no_work_item", "没有活动工作项或焦点")
    if rec.get("status") != "active":
        return fail("not_active", f"工作项状态不是 active：{rec.get('status')}")
    exec_sess = str(rec.get("execution_session") or "").strip()
    if exec_sess and exec_sess != session_id():
        return fail("old_session", f"工作项已由会话 {exec_sess} 持用；旧会话不写")
    if rec.get("mode") == "审阅型":
        return fail("read_only", "审阅型工作项只读，不发布")
    if rec.get("mode") == "编辑型":
        return fail("edit_mode", "编辑型只走补丁提交，不发布整文件")

    if open_red_cards(task_root):
        return fail("red_card", "有未闭合红牌")

    if current and step != current and step not in rework:
        return fail("step_mismatch",
                    f"本步不是当前步：请求 {step}，当前 {current}")
    if step != current and step in rework:
        sd = step_dir_of(task_root, step)
        if not out.is_relative_to(sd):
            return fail("not_in_whitelist", f"返工步产出不在 {sd}：{out}")
    else:
        ok, why = whitelist_ok(task_root, out, batch.get("allowed_outputs") or [])
        if not ok:
            return fail("not_in_whitelist", why)

    stage, sname = stage_of(out)
    if stage == 2 and not is_infra(out.name) and read_before_write(batch):
        step_dir = step_dir_of(task_root, str(payload["step"]))
        if str(batch.get("model_version") or "") == "2.0":
            bad = legacy20.legacy_read_before_write(task_root, step_dir, str(payload["step"]))
            if bad:
                return fail(bad[0], bad[1])
        else:
            bad, why = coverage_fail(str(payload["step"]), task_root, step_dir)
            if bad:
                return fail("read_before_write",
                            "读前于写未过；先补 D-1-1 与本步写作提示词：" + why)
    revision = bool(payload.get("revision"))
    chain = bool(payload.get("chain"))
    reason = str(payload.get("reason") or "").strip()
    # 重发已有产出即修订，按结构判定，不靠调用者记得加旗标；修订须写缘由。
    if not revision and out.is_file():
        revision = True
    if out.name.startswith("D-1-3-"):
        end = result_end(src)
        if end and datetime.now() < end:
            return fail("result_before_end",
                        f"D-1-3 结束时间 {end:%Y-%m-%d %H:%M:%S} 晚于发布时刻；"
                        "结果记录须做完再发布，不许提前写结束时间；修订同样核")
    prev = last_stage(task_root, str(payload["step"]), str(batch.get("issued_at") or ""))
    if not stage_regress_ok(stage, prev, revision, chain):
        return fail("stage_order",
                    stage_order_message(prev, stage, stage_name(prev), sname)
                    + "回退须走发布链（--chain）；同阶段重发加 --revision --reason。")

    base = last_version(task_root, out)
    if base and out.is_file() and sha8(out) != base:
        return fail("baseline_mismatch",
                    f"当前文件哈希与登记基线不符：{sha8(out)} ≠ {base}")

    read_id = last_read_id(task_root, str(payload["step"]))
    if not read_id:
        return fail("no_read", "本步没有取引事件；先取引句再发布")

    expected_nonce = str(batch.get("nonce") or "").strip()
    if expected_nonce:
        if str(payload.get("nonce") or "").strip() != expected_nonce:
            return fail("bad_nonce", "步骤卡 nonce 不符")
        expires = str(payload.get("token_expires") or batch.get("token_expires") or "").strip()
        if not expires:
            return fail("no_token", "缺写入令牌；先发卡")
        try:
            if datetime.strptime(expires, "%Y-%m-%d %H:%M:%S") < datetime.now():
                return fail("token_expired", "写入令牌已过期")
        except ValueError:
            return fail("bad_token", "token_expires 格式不对")

    sid = session_id()
    conf = document_conflict(out, sid, task_root)
    if conf and str(conf.get("session_id", "")).strip() != sid:
        return fail("document_conflict",
                    f"文档 {out} 已由会话 {conf.get('session_id') or '无主'} 占用")
    claim_state = {
        "owner": {"session_id": sid},
        "task_root": str(task_root),
        "batch": str(rec.get("batch") or rec.get("work_item") or ""),
    }
    ok, why = claim_document(out, claim_state, task_root)
    if not ok:
        return fail("document_conflict", why)

    if revision and not reason:
        return fail("revision_reason", "重发已有产出须写 --reason，记明修订缘由")
    text = src.read_text(encoding="utf-8", errors="replace")
    if out.is_file():
        try:
            out.chmod(0o644)
        except OSError:
            pass
        # 覆盖前存旧件：守望发现未登记改动时，靠这份快照回退。
        snap_dir = task_root / "快照"
        snap_dir.mkdir(exist_ok=True)
        old_fp = sha8(out)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        snap = snap_dir / f"{out.stem}-{old_fp}-{stamp}{out.suffix}"
        snap.write_bytes(out.read_bytes())
        Ledger(task_root / "快照索引.jsonl").append({
            "event": "snapshot", "document": str(out), "fp": old_fp,
            "snapshot": str(snap), "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    atomic_write_text(out, text)
    # 发布后只读：步目录产出只许 broker 再写，挡住直写与误改。
    try:
        out.chmod(0o444)
    except OSError:
        pass
    fp = sha8(out)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    basis = (read_basis(str(payload["step"]),
                        step_dir_of(task_root, str(payload["step"])))
             if stage == 2 else {})
    receipt = {
        "ok": True,
        "event": "publish",
        "step": payload["step"],
        "document": str(out),
        "work_item": focus,
        "mode": rec.get("mode", ""),
        "base": base,
        "version": fp,
        "read_id": read_id,
        "fp": fp,
        "stage": stage,
        "stage_name": sname,
        "revision": revision,
        "reason": reason,
        "read_basis": basis,
        "ts": now,
    }
    Ledger(task_root / "取证事件.jsonl").append({**receipt, "event": "publish", "out": str(out)})
    Ledger(task_root / "发布回执.jsonl").append(receipt)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, sha8  # noqa: E402


PACK_FILES = [
    "当前正文.md",
    "工作项状态.json", "批次状态.json", "指南执行.json", "步骤进度.json",
    "文档登记.jsonl", "提交历史.jsonl", "快照索引.jsonl", "取证事件.jsonl",
    "发布回执.jsonl", "五查运行台账.jsonl", "红牌台账.jsonl", "开关台账.jsonl",
    "子代理台账.jsonl", "确认事件.jsonl", "偷懒监视.jsonl",
]
PACK_DIRS = ["快照", "证据", "共享区"]


def 打包(args) -> int:
    task_root = Path(args.task_root).resolve()
    out = Path(args.out).resolve()
    if out.exists():
        print(f"包目录已存在：{out}")
        return 2
    out.mkdir(parents=True)
    body = task_root / "当前正文.md"
    if not body.is_file():
        body.write_text("", encoding="utf-8")
    files: list[dict] = []
    for rel in PACK_FILES:
        src = task_root / rel
        if not src.is_file():
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files.append({"path": rel, "hash": sha8(dst)})
    dirs: list[str] = []
    for rel in PACK_DIRS:
        src = task_root / rel
        if not src.is_dir():
            continue
        dst = out / rel
        shutil.copytree(src, dst)
        dirs.append(rel)
        for p in sorted(dst.rglob("*")):
            if p.is_file():
                files.append({"path": str(p.relative_to(out)).replace("\\", "/"),
                              "hash": sha8(p)})
    manifest = {
        "version": int(args.version),
        "work_item": args.work_item,
        "machine_id": args.machine,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "body": "当前正文.md",
        "hash": sha8(out / "当前正文.md"),
        "files": files,
        "dirs": dirs,
    }
    (out / "包清单.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "package": str(out), **manifest}, ensure_ascii=False))
    return 0


def 校验(args) -> int:
    pkg = Path(args.package).resolve()
    mf = pkg / "包清单.json"
    if not mf.is_file():
        print(json.dumps({"ok": False, "code": "no_manifest", "error": "缺包清单"}, ensure_ascii=False))
        return 2
    try:
        m = json.loads(mf.read_text(encoding="utf-8"))
    except Exception:
        print(json.dumps({"ok": False, "code": "bad_manifest", "error": "包清单不是 JSON"}, ensure_ascii=False))
        return 2
    if int(m.get("version") or 0) < int(args.min_version):
        print(json.dumps({"ok": False, "code": "old_package",
                          "error": f"旧包：{m.get('version')} < {args.min_version}"}, ensure_ascii=False))
        return 2
    body = pkg / str(m.get("body") or "当前正文.md")
    if not body.is_file():
        print(json.dumps({"ok": False, "code": "no_body", "error": "缺当前正文"}, ensure_ascii=False))
        return 2
    actual = sha8(body)
    if actual != str(m.get("hash") or ""):
        print(json.dumps({"ok": False, "code": "hash_mismatch",
                          "error": f"哈希不符：清单 {m.get('hash')}，实际 {actual}"}, ensure_ascii=False))
        return 2
    for rec in m.get("files") or []:
        rel = str(rec.get("path") or "")
        p = pkg / rel
        if not p.is_file():
            print(json.dumps({"ok": False, "code": "missing_file",
                              "error": f"包内缺件：{rel}"}, ensure_ascii=False))
            return 2
        if sha8(p) != str(rec.get("hash") or ""):
            print(json.dumps({"ok": False, "code": "file_hash_mismatch",
                              "error": f"包内件哈希不符：{rel}"}, ensure_ascii=False))
            return 2
    print(json.dumps({"ok": True, "package": str(pkg), "version": m.get("version"),
                      "hash": actual, "files": len(m.get("files") or [])},
                     ensure_ascii=False))
    return 0


def _main_包格式表() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("打包")
    p1.add_argument("--task-root", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--version", type=int, required=True)
    p1.add_argument("--machine", required=True)
    p1.add_argument("--work-item", default="")
    p2 = sub.add_parser("校验")
    p2.add_argument("--package", required=True)
    p2.add_argument("--min-version", type=int, required=True)
    args = ap.parse_args()
    if args.cmd == "打包":
        return 打包(args)
    return 校验(args)


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import Ledger, ensure_utf8  # noqa: E402

LEDGERS = [
    ("运行台账", "五查运行台账.jsonl"),
    ("取证事件", "取证事件.jsonl"),
    ("红牌台账", "红牌台账.jsonl"),
    ("开关台账", "开关台账.jsonl"),
    ("步骤进度", "步骤进度.json"),
    ("子代理台账", "子代理台账.jsonl"),
    ("工作项状态", "工作项状态.json"),
    ("文档登记", "文档登记.jsonl"),
    ("提交历史", "提交历史.jsonl"),
    ("快照索引", "快照索引.jsonl"),
]


def find(task_root: Path, name: str) -> Path:
    for base in (task_root, task_root / "共享区"):
        p = base / name
        if p.is_file():
            return p
    return task_root / name


def _main_台账核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    rows, bad = [], 0
    for label, name in LEDGERS:
        p = find(root, name)
        ok = p.is_file()
        detail = "在" if ok else "缺"
        if ok and name.endswith(".jsonl"):
            try:
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip():
                        json.loads(line)
                errs = Ledger(p).verify()
                if errs:
                    ok, detail = False, f"哈希链断 {len(errs)} 处"
            except Exception:
                ok, detail = False, "链上有非 JSON"
        if not ok:
            bad += 1
        rows.append((label, name, detail))
    print("| 台账 | 文件 | 判定 |")
    print("|---|---|---|")
    for label, name, detail in rows:
        print(f"| {label} | {name} | {detail} |")
    print(f"\n十项台账：{len(rows)}；不过 {bad}")
    return 1 if bad else 0





def _run_argv(fn, argv: list[str]) -> int:
    old = list(sys.argv)
    sys.argv = [old[0] if old else __file__] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：04-发布代理.py <子命令> [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    table = {
        "正本": _main_发布正本,
        "包格式": _main_包格式表,
        "台账": _main_台账核对,
    }
    fn = table.get(sub)
    if fn is None:
        print(f"未知子命令：{sub}")
        return 2
    return _run_argv(fn, rest)


if __name__ == "__main__":
    sys.exit(main())
