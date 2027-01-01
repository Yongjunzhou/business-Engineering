#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布代理引擎：五步发布、发布正本、包格式表、提交号补记、推送核对与台账核对。

命令入口为 10-发布代理.py；本模块由命令分发按命令映射调入。
五步为发布打包、发布记录、版本提交、提交号补记、推送核对：发布打包取 发布打包 与 包格式；发布记录取 发布记录 与 正本；版本提交归 17-提交文档引擎.py 的 提交；提交号补记取 提交号补记；推送核对取 推送核对；流程核对 核五件产出齐全。
只办模型 4.0 批次；读前于写门经 IF-37 取 GJ-36 公共底座程序。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    ROOT, Ledger, atomic_write_text, claim_document, dispatch_main, document_conflict,
    ensure_utf8, find_process_doc, load_profile, parse_tables, publish_stages,
    read_json_file, read_text, red_cards_open, run_process, session_id, sha8,
)
from 工作项状态 import read_state  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序


def fail(code: str, message: str) -> int:
    print(json.dumps({"ok": False, "code": code, "error": message}, ensure_ascii=False))
    return 2


def blocked(code: str, message: str) -> int:
    print(json.dumps({"ok": False, "code": code, "blocked": True, "error": message},
                     ensure_ascii=False))
    return 1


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
    return read_json_file(task_root / "批次状态.json")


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


def atomic_write_text_lf(path, text: str) -> None:
    """发布正本写盘保持 LF：不以平台文本模式转 CRLF，原始字节哈希与发布回执 fp 同口径。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.tmp-{os.getpid()}")
    data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _publish(payload: dict) -> int:
    """发布记录步：把暂存稿写入正本，落发布回执、快照索引与取证事件 publish。"""
    ensure_utf8()
    if str(payload.get("mode") or "") == "restore":
        return restore(payload)
    for key in ("step", "from", "out", "task_root"):
        if not payload.get(key):
            return fail("missing_field", f"缺字段：{key}")
    publisher = str(payload.get("publisher") or "").strip()
    version_no = str(payload.get("version_no") or "").strip()
    if not publisher:
        return fail("missing_field", "缺字段：发布人（publisher）")
    if not version_no:
        return fail("missing_field", "缺字段：版本号（version_no）")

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
        batch_file = task_root / "批次状态.json"
        if batch_file.is_file() and batch.get("active"):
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

    if red_cards_open(task_root):
        return fail("red_card", "有未闭合红牌")

    if current and step != current and step not in rework:
        return fail("step_mismatch", f"本步不是当前步：请求 {step}，当前 {current}")
    if step != current and step in rework:
        sd = step_dir_of(task_root, step)
        if not out.is_relative_to(sd):
            return fail("not_in_whitelist", f"返工步产出不在 {sd}：{out}")
    else:
        ok, why = whitelist_ok(task_root, out, batch.get("allowed_outputs") or [])
        if not ok:
            wrec = ((state.get("work_items") or {}).get(str(batch.get("work_item") or focus or "")) or {})
            doc_rel = str(wrec.get("document") or (rec or {}).get("document") or "").strip()
            doc_ok = False
            if doc_rel:
                dp = Path(doc_rel)
                dp = dp.resolve() if dp.is_absolute() else (ROOT / dp).resolve()
                doc_ok = (dp == out)
            if not doc_ok:
                return fail("not_in_whitelist", why)

    stage, sname = stage_of(out)
    light_mode = bool(batch.get("light_mode"))
    if not light_mode and stage == 2 and not is_infra(out.name) and read_before_write(batch):
        step_dir = step_dir_of(task_root, step)
        note = 公共底座.find_research_notes(step_dir)
        nprob = 公共底座.research_note_problem(note)
        if nprob:
            return fail("read_before_write", "读前于写未过：" + nprob)
        gate_st = {**batch, "current_step": step,
                   "step_dir": str(step_dir), "task_root": str(task_root)}
        res = 公共底座.check_read_gate(gate_st)
        if not res.get("ok"):
            return fail("read_before_write",
                        "读前于写未过：必读依据读迹未齐；"
                        + 公共底座.format_read_missing(res))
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
    prev = last_stage(task_root, step, str(batch.get("issued_at") or ""))
    if not stage_regress_ok(stage, prev, revision, chain):
        return fail("stage_order",
                    stage_order_message(prev, stage, stage_name(prev), sname)
                    + "回退须走发布链（--chain）；同阶段重发加 --revision --reason。")

    base = last_version(task_root, out)
    if base and out.is_file() and sha8(out) != base:
        return fail("baseline_mismatch",
                    f"当前文件哈希与登记基线不符：{sha8(out)} ≠ {base}")

    read_id = last_read_id(task_root, step)
    if not read_id and not light_mode:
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
    # 入账前先核发布回执与取证事件两账可写；不可写时保留待提交记录并报维护者，不写正本。
    for _ledger in ("取证事件.jsonl", "发布回执.jsonl"):
        _lp = task_root / _ledger
        if _lp.exists() and not _writable(_lp):
            _pending = {
                "document": str(out), "version": sha8(src), "fp": sha8(src), "版本号": version_no,
                "发布人": publisher, "发布时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            return _record_pending_publish(task_root, _pending, f"{_ledger} 不可写")
    snap_index = task_root / "快照索引.jsonl"
    tracked = [out, snap_index, task_root / "取证事件.jsonl", task_root / "发布回执.jsonl"]
    prior = {p: (p.read_bytes() if p.exists() else None) for p in tracked}
    old_mode = (out.stat().st_mode & 0o777) if out.exists() else None
    created_snap = None
    receipt = {
        "document": str(out), "version": sha8(src), "fp": sha8(src),
        "版本号": version_no, "发布人": publisher,
        "发布时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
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
            created_snap = snap
            Ledger(snap_index).append({
                "event": "snapshot", "document": str(out), "fp": old_fp,
                "snapshot": str(snap), "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
        atomic_write_text_lf(out, text)
        # 发布后只读：步目录产出只许 broker 再写，挡住直写与误改。
        try:
            out.chmod(0o444)
        except OSError:
            pass
        fp = sha8(out)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        package_hash = str(payload.get("package_hash") or "").strip()
        if not package_hash:
            package_hash = hashlib.sha256(out.read_bytes()).hexdigest()
        basis = (read_basis(step, step_dir_of(task_root, step))
                 if stage == 2 else {})
        receipt = {
            "ok": True,
            "event": "publish",
            "step": step,
            "document": str(out),
            "work_item": focus,
            "mode": rec.get("mode", ""),
            "base": base,
            "version": fp,
            "read_id": read_id,
            "fp": fp,
            "版本号": version_no,
            "发布包哈希": package_hash,
            "发布人": publisher,
            "发布时刻": now,
            "stage": stage,
            "stage_name": sname,
            "revision": revision,
            "reason": reason,
            "read_basis": basis,
            "会话号": sid,
            "session": sid,
            "ts": now,
        }
        Ledger(task_root / "取证事件.jsonl").append({**receipt, "event": "publish", "out": str(out)})
        Ledger(task_root / "发布回执.jsonl").append(receipt)
    except Exception as exc:
        # 入账失败：正本与两账回滚到写前，保留待提交记录并报维护者（IF-15 失败处置）。
        for path, raw in prior.items():
            try:
                if raw is None:
                    if path.exists():
                        path.unlink()
                else:
                    path.write_bytes(raw)
            except OSError:
                pass
        if out.exists() and old_mode is not None:
            try:
                out.chmod(old_mode)
            except OSError:
                pass
        if created_snap is not None and created_snap.exists():
            try:
                created_snap.unlink()
            except OSError:
                pass
        return _record_pending_publish(task_root, receipt, f"{type(exc).__name__}: {exc}")
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def _writable(path: Path) -> bool:
    """能否追加写入：只读或权限不足即不可写。"""
    if path.exists():
        try:
            with open(path, "a", encoding="utf-8"):
                pass
        except OSError:
            return False
    return True


def _record_pending_publish(task_root: Path, receipt: dict, error: str) -> int:
    """入账失败时保留待提交记录并报维护者，退 1。"""
    pending = {
        "event": "pending_publish",
        "document": receipt.get("document", ""),
        "version": receipt.get("version", ""),
        "fp": receipt.get("fp", ""),
        "版本号": receipt.get("版本号", ""),
        "发布人": receipt.get("发布人", ""),
        "发布时刻": receipt.get("发布时刻", ""),
        "error": error,
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "处置": "入账失败，保留待提交记录；请工具维护者修复后重试",
        "receipt": {k: v for k, v in receipt.items() if k not in ("ok",)},
    }
    p = task_root / "待提交记录.jsonl"
    try:
        Ledger(p).append(pending)
    except Exception:
        try:
            p.write_text(json.dumps(pending, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        except Exception:
            pass
    print(f"入账失败：{error}；已保留待提交记录 {p}；请工具维护者修复后重试", file=sys.stderr)
    return 1


def _main_发布正本() -> int:
    ensure_utf8()
    if sys.argv[1:]:
        return _main_发布记录()
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except Exception:
        return fail("bad_json", "输入不是 JSON")
    return _publish(payload)


def _main_发布记录() -> int:
    """发布记录步：按命令行参数发布正本并落发布记录。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--publisher", required=True, help="发布人实名")
    ap.add_argument("--version-no", default="", help="版本号")
    ap.add_argument("--package-hash", default="", help="发布包哈希；缺省按正本 SHA-256 全值")
    ap.add_argument("--revision", action="store_true")
    ap.add_argument("--chain", action="store_true")
    ap.add_argument("--reason", default="")
    ap.add_argument("--nonce", default="")
    ap.add_argument("--token-expires", default="")
    a = ap.parse_args()
    task_root = Path(a.task_root).resolve()
    payload = {
        "step": a.step, "from": a.src, "out": a.out, "task_root": str(task_root),
        "publisher": a.publisher.strip(), "version_no": a.version_no.strip(),
        "package_hash": a.package_hash.strip(), "revision": a.revision,
        "chain": a.chain, "reason": a.reason.strip(),
        "nonce": a.nonce.strip(), "token_expires": a.token_expires.strip(),
    }
    st = task_root / "批次状态.json"
    if st.is_file():
        sd = read_json_file(st)
        for key in ("nonce", "token_expires"):
            if not payload.get(key) and sd.get(key):
                payload[key] = sd.get(key)
    return _publish(payload)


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
        return fail("package_exists", f"包目录已存在：{out}")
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
        "work_item": getattr(args, "work_item", ""),
        "machine_id": getattr(args, "machine", ""),
        "publisher": getattr(args, "publisher", ""),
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
        return fail("no_manifest", "缺包清单")
    try:
        m = json.loads(read_text(mf))
    except Exception:
        return fail("bad_manifest", "包清单不是 JSON")
    if int(m.get("version") or 0) < int(args.min_version):
        return fail("old_package", f"旧包：{m.get('version')} < {args.min_version}")
    body = pkg / str(m.get("body") or "当前正文.md")
    if not body.is_file():
        return fail("no_body", "缺当前正文")
    actual = sha8(body)
    if actual != str(m.get("hash") or ""):
        return fail("hash_mismatch",
                    f"哈希不符：清单 {m.get('hash')}，实际 {actual}")
    for rec in m.get("files") or []:
        rel = str(rec.get("path") or "")
        p = pkg / rel
        if not p.is_file():
            return fail("missing_file", f"包内缺件：{rel}")
        if sha8(p) != str(rec.get("hash") or ""):
            return fail("file_hash_mismatch", f"包内件哈希不符：{rel}")
    print(json.dumps({"ok": True, "package": str(pkg), "version": m.get("version"),
                      "hash": actual, "files": len(m.get("files") or [])},
                     ensure_ascii=False))
    return 0


def _main_发布打包() -> int:
    """发布打包步：打包并校验，另核交付清单完整。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", type=int, required=True)
    ap.add_argument("--machine", default="")
    ap.add_argument("--work-item", default="")
    ap.add_argument("--publisher", default="")
    ap.add_argument("--manifest", default="", help="交付清单 JSON，列 items 路径")
    a = ap.parse_args()
    rc = 打包(a)
    if rc != 0:
        return rc
    v = argparse.Namespace(package=a.out, min_version=a.version)
    rc = 校验(v)
    if rc != 0:
        return rc
    if a.manifest:
        mp = Path(a.manifest)
        if not mp.is_file():
            return fail("no_manifest", f"交付清单不存在：{mp}")
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            return fail("bad_manifest", "交付清单不是 JSON")
        items = m.get("items") if isinstance(m, dict) else m
        items = [str(x) for x in (items or [])]
        if not items:
            return blocked("delivery_list_empty", "交付清单为空，不得交付")
        root = Path(a.task_root).resolve()
        missing = [x for x in items if not ((root / x).is_file() or Path(x).is_file())]
        if missing:
            return blocked("delivery_incomplete", "交付清单缺件：" + "、".join(missing))
    return 0


def _main_包格式() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("打包")
    p1.add_argument("--task-root", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--version", type=int, required=True)
    p1.add_argument("--machine", required=True)
    p1.add_argument("--work-item", default="")
    p1.add_argument("--publisher", default="")
    p2 = sub.add_parser("校验")
    p2.add_argument("--package", required=True)
    p2.add_argument("--min-version", type=int, required=True)
    args = ap.parse_args()
    if args.cmd == "打包":
        return 打包(args)
    return 校验(args)


def _main_公开仓库扫描() -> int:
    """公开仓库拦截：按敏感材料登记清单扫描目标目录，命中即停并回收，不留残件。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="扫描的目录")
    ap.add_argument("--sensitive-list", required=True, help="敏感材料登记清单，逐行一个词")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    lp = Path(a.sensitive_list)
    if not lp.is_file():
        return fail("no_sensitive_list", f"敏感材料登记清单不存在：{lp}")
    words = [x.strip() for x in lp.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not words:
        return fail("empty_sensitive_list", "敏感材料登记清单为空")
    if not root.is_dir():
        return fail("no_root", f"扫描目录不存在：{root}")
    hits: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        rel = str(p.relative_to(root))
        if any(w in rel for w in words) or any(w in p.name for w in words):
            hits.append(rel)
    if hits:
        print(json.dumps({"ok": False, "code": "sensitive_hit", "blocked": True,
                          "hits": hits}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "root": str(root), "hit": 0}, ensure_ascii=False))
    return 0


def _main_提交号补记() -> int:
    """提交号补记步：把提交号、时间与远端哈希记入提交历史。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--document", required=True)
    ap.add_argument("--remote-hash", default="")
    a = ap.parse_args()
    sha = a.commit.strip()
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", sha):
        return fail("bad_commit", f"提交号不合法：{sha}")
    root = Path(a.task_root).resolve()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec = {
        "event": "commit_no",
        "document": a.document,
        "提交号": sha,
        "时间": now,
        "远端哈希": a.remote_hash.strip(),
        "ts": now,
    }
    Ledger(root / "提交历史.jsonl").append(rec)
    print(json.dumps({"ok": True, **{k: rec[k] for k in ("event", "document", "提交号", "时间")}},
                     ensure_ascii=False))
    return 0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)


def _main_推送核对() -> int:
    """推送核对步：核本地提交与两个远端提交哈希一致，不一致不报成功。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", default="", help="任务根；给了即记入提交历史")
    ap.add_argument("--document", default="")
    ap.add_argument("--repo", default="", help="仓库目录；给了即按 git 读哈希")
    ap.add_argument("--branch", default="", help="分支名；缺省 HEAD")
    ap.add_argument("--local", default="", help="本地提交哈希")
    ap.add_argument("--remote", action="append", default=[],
                    help="远端=哈希，如 origin=abc1234；可多次")
    a = ap.parse_args()
    local = a.local.strip()
    remote_map: dict[str, str] = {}
    for item in a.remote:
        if "=" not in item:
            return fail("bad_remote", f"远端写法不合：{item}")
        k, v = item.split("=", 1)
        remote_map[k.strip()] = v.strip()
    if a.repo:
        repo = Path(a.repo).resolve()
        if not repo.is_dir():
            return fail("no_repo", f"仓库目录不存在：{repo}")
        if not local:
            r = _git(repo, "rev-parse", "HEAD")
            if r.returncode != 0:
                return fail("git_error", (r.stderr or "读不到 HEAD").strip())
            local = r.stdout.strip()
        if not remote_map:
            ref = f"refs/heads/{a.branch}" if a.branch else "HEAD"
            for name in ("origin", "gitee"):
                r = _git(repo, "ls-remote", name, ref)
                if r.returncode != 0:
                    return fail("remote_error", f"远端 {name} 读不了：{(r.stderr or '').strip()}")
                line = (r.stdout or "").strip().splitlines()
                if not line:
                    return fail("remote_missing", f"远端 {name} 没有 {ref}")
                remote_map[name] = line[0].split()[0]
    if not local:
        return fail("no_local", "缺本地提交哈希")
    if len(remote_map) < 2:
        return fail("insufficient_remotes", "推送核对须至少两个远端")
    diff = {k: v for k, v in remote_map.items() if v != local}
    ok = not diff
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if a.task_root:
        Ledger(Path(a.task_root).resolve() / "提交历史.jsonl").append({
            "event": "push_check",
            "document": a.document,
            "local": local,
            "remotes": remote_map,
            "equal": ok,
            "ts": now,
        })
    if not ok:
        print(json.dumps({"ok": False, "code": "remote_mismatch", "local": local,
                          "remotes": remote_map}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "local": local, "remotes": remote_map,
                      "equal": True}, ensure_ascii=False))
    return 0


def _main_流程核对() -> int:
    """五步产出核对：五件产出缺一即停在缺步，报跳步 0。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--document", required=True)
    ap.add_argument("--package", default="", help="发布包目录")
    a = ap.parse_args()
    root = Path(a.task_root).resolve()
    steps = []

    def need(step_name: str, ok: bool) -> None:
        steps.append((step_name, ok))

    pkg_ok = bool(a.package) and (Path(a.package) / "包清单.json").is_file()
    need("发布打包", pkg_ok)
    hist = Ledger(root / "提交历史.jsonl").load()
    def same_doc(rec: dict) -> bool:
        try:
            return Path(str(rec.get("document") or "")).resolve() == Path(str(a.document)).resolve()
        except Exception:
            return str(rec.get("document")) == str(a.document)

    rec_pub = [r for r in Ledger(root / "发布回执.jsonl").load()
               if r.get("event") == "publish" and same_doc(r)]
    need("发布记录", bool(rec_pub))
    rec_com = [r for r in hist if r.get("event") == "commit" and same_doc(r)]
    need("版本提交", bool(rec_com))
    rec_no = [r for r in hist if r.get("event") == "commit_no" and same_doc(r)]
    need("提交号补记", bool(rec_no))
    rec_push = [r for r in hist if r.get("event") == "push_check"
                and same_doc(r) and r.get("equal")]
    need("推送核对", bool(rec_push))
    first_miss = next((name for name, ok in steps if not ok), "")
    print(json.dumps({"ok": not first_miss,
                      "steps": [{"step": n, "ok": ok} for n, ok in steps],
                      "missing_step": first_miss, "skip": 0}, ensure_ascii=False))
    return 0 if not first_miss else 1


def _main_发布链() -> int:
    """按阶段配置整链发布：缺件不发，旧件移 old-，回退走 chain。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True)
    ap.add_argument("--stage-dir", required=True)
    ap.add_argument("--task-root", default=".")
    ap.add_argument("--publisher", required=True)
    ap.add_argument("--version-no", default="v1.0")
    ap.add_argument("--reason", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    task_root = Path(args.task_root).resolve()
    stage_dir = Path(args.stage_dir).resolve()
    if not stage_dir.is_dir():
        return fail("no_stage_dir", f"暂存目录不存在：{stage_dir}")
    pub = publish_stages()
    order = pub.get("order") or []
    files: list[tuple[str, Path]] = []
    for key in order:
        if key.startswith("D-1-"):
            f = find_process_doc(stage_dir, key, args.step)
            if f is None or not f.is_file():
                return fail("missing_stage_file", f"发布链不发半套：缺 {key}")
            files.append((key, f))
        else:
            for f in sorted(stage_dir.glob("*.md")):
                if f.name.startswith("D-1-"):
                    continue
                if any(k in f.name for k in INFRA):
                    continue
                if "回执" in f.name and any(k in f.name for k in INFRA_RECEIPT):
                    continue
                files.append((key, f))
    if not files:
        return fail("no_files", "暂存目录没有可发布件")
    if args.dry_run:
        for key, f in files:
            print(f"{key}\t{f.name}")
        return 0
    prior = False
    ev = task_root / "取证事件.jsonl"
    if ev.is_file():
        for line in ev.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") == "publish" and str(rec.get("step")) == str(args.step):
                prior = True
                break
    step_dir = stage_dir.parent
    st = task_root / "批次状态.json"
    sd = read_json_file(st) if st.is_file() else {}
    for key, f in files:
        target = step_dir / f.name
        existed = target.exists()
        if existed:
            backup = stage_dir / ("old-" + f.name)
            if backup.exists():
                backup.unlink()
            target.rename(backup)
        payload = {
            "step": args.step, "from": str(f), "out": str(target),
            "task_root": str(task_root), "revision": prior or existed,
            "chain": True, "reason": args.reason.strip() or "发布链整链发布",
            "publisher": args.publisher.strip(), "version_no": args.version_no.strip(),
        }
        for k in ("nonce", "token_expires"):
            if sd.get(k):
                payload[k] = sd[k]
        rc = _publish(payload)
        if rc != 0:
            print(f"发布链在 {f.name} 停了；下游未发")
            return rc
    print(f"发布链完成：{len(files)} 件")
    return 0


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


def _main_台账() -> int:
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


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "正本": _main_发布正本,
        "发布记录": _main_发布记录,
        "发布打包": _main_发布打包,
        "包格式": _main_包格式,
        "公开仓库扫描": _main_公开仓库扫描,
        "提交号补记": _main_提交号补记,
        "推送核对": _main_推送核对,
        "流程核对": _main_流程核对,
        "发布链": _main_发布链,
        "台账": _main_台账,
    }
    return dispatch_main("用法：10-发布代理.py <子命令> [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
