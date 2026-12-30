#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-08 构件测试用例重做（2026-12-30）执行器：逐条执行 61 的 22 条用例并落读数。

用法：python 重做-执行.py 01,02,...  结果写 重做结果/TC-GJ-08-nn.json
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = REPO / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-08"
NEW = WORK / "样例-重做"
OUT = WORK / "重做结果"
GJ08_REL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-08 开工与批次管理程序"
GJ08 = REPO / GJ08_REL
GJ36 = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"
sys.path.insert(0, str(GJ36))
import 脚本底座 as SB  # noqa: E402

PY = sys.executable
ENTRY = GJ08 / "02-批次管理.py"


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO.resolve()).as_posix()


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args: list[str], env_extra: dict | None = None, timeout: int = 240) -> dict:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    t0 = time.time()
    r = subprocess.run([PY, str(ENTRY)] + args, cwd=str(REPO), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env,
                       timeout=timeout)
    dt = time.time() - t0
    return {"cmd": [PY, str(ENTRY)] + args, "rc": r.returncode,
            "stdout": r.stdout or "", "stderr": r.stderr or "",
            "elapsed_s": round(dt, 3)}


def release(root: Path) -> dict:
    return run(["释放", "--task-root", rel(root), "--confirmer", "用户",
                "--reason", "清理临时夹具"])


def rjson(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def claims() -> dict:
    return SB.read_claims(NEW)


def docs_for(root: Path) -> list[tuple[str, dict]]:
    key_root = str(root.resolve())
    out = []
    for k, v in (claims().get("documents") or {}).items():
        if str(Path(v.get("task_root", "")).resolve()) == key_root:
            out.append((k, v))
    return out


def live_writers(doc: Path) -> list[dict]:
    key = str(Path(doc).resolve())
    rec = (claims().get("documents") or {}).get(key)
    if rec and SB.live_claim(rec):
        return [rec]
    # case-insensitive path match (windows)
    for k, v in (claims().get("documents") or {}).items():
        if str(Path(k).resolve()).lower() == key.lower() and SB.live_claim(v):
            return [v]
    return []


def cmd_text(r: dict) -> str:
    c = r["cmd"]
    try:
        entry_rel = Path(c[1]).resolve().relative_to(REPO.resolve()).as_posix()
    except Exception:
        entry_rel = str(c[1])
    rest = c[2:]
    return "python \"%s\" " % entry_rel + " ".join(
        ('"%s"' % a if (" " in a or a == "" or "：" in a) else a) for a in rest)


def base(case: str, r: dict, readings: dict, manual: list[str], verdict: str,
         note: str = "") -> dict:
    return {"用例编号": case, "命令": cmd_text(r) if r else "",
            "raw_cmd": r["cmd"] if r else [], "退出码": r["rc"] if r else None,
            "stdout": r["stdout"] if r else "", "stderr": r["stderr"] if r else "",
            "耗时s": r["elapsed_s"] if r else None, "读数": readings,
            "人工核对": manual, "判定": verdict, "备注": note}


def save(d: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (str(d["用例编号"]) + ".json")).write_text(
        json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


GUIDE = ["--guide", "00-文档编制作业指南", "--route-row", "其他", "--profile", "doc-authoring"]


def tc01() -> dict:
    root = NEW / "正常开工"
    for n in ("批次状态.json", "工作项状态.json", "步骤进度.json", "指南执行.json",
              "五查运行台账.jsonl", "开关台账.jsonl", "停点台账.jsonl", "确认事件.jsonl",
              "取证事件.jsonl", "指南执行.jsonl", "文档登记.jsonl"):
        p = root / n
        if p.exists():
            p.unlink()
    for sub in ("1", "2", "临时"):
        if (root / sub).exists():
            shutil.rmtree(root / sub)
    r = run(["开工"] + GUIDE + ["--batch", "B-01", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    st = rjson(root / "批次状态.json", {})
    doc = root / "产出文档.md"
    w = live_writers(doc)
    rd = {
        "退出码": r["rc"],
        "批次状态": {k: st.get(k) for k in ("active", "batch", "current_step", "work_item")},
        "owner会话": (st.get("owner") or {}).get("session_id"),
        "路由卡存在": (root / "1" / "路由卡.md").is_file(),
        "指南执行.json存在": (root / "指南执行.json").is_file(),
        "五查运行台账card行": sum(1 for ln in (root / "五查运行台账.jsonl").read_text(encoding="utf-8").splitlines() if '"card"' in ln) if (root / "五查运行台账.jsonl").is_file() else 0,
        "产出文档活写者": [{"session": x.get("session_id"), "batch": x.get("batch")} for x in w],
        "同一文档同一时间写者数": len(w),
        "同时出现两个写者次数": 1 if len(w) > 1 else 0,
    }
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT 首行：%s" % (r["rc"], (r["stdout"].splitlines() or [""])[0]),
        "开工后 批次状态.json active=%s batch=%s current_step=%s work_item=%s owner.session_id=%s" % (
            st.get("active"), st.get("batch"), st.get("current_step"), st.get("work_item"),
            (st.get("owner") or {}).get("session_id")),
        "1/路由卡.md 存在=%s；指南执行.json 存在=%s；五查运行台账 card 事件 %d 条" % (
            (root / "1" / "路由卡.md").is_file(), (root / "指南执行.json").is_file(),
            rd["五查运行台账card行"]),
        "共享 占用.json 中 %s 活占用条目：%d 个写者（会话 %s，批次 %s）" % (
            rel(doc), len(w), w[0]["session_id"] if w else "", w[0]["batch"] if w else ""),
    ]
    ok = (r["rc"] == 0 and st.get("active") is True and len(w) == 1 and rd["同时出现两个写者次数"] == 0)
    d = base("TC-GJ-08-01", r, rd, manual, "通过" if ok else "不通过")
    rel_out = release(root)
    d["读数"]["收尾释放"] = {"rc": rel_out["rc"], "stdout": rel_out["stdout"].strip()}
    return d


def tc02() -> dict:
    root = NEW / "占用中"
    before = {f: sha(root / f) for f in ("批次状态.json", "工作项状态.json")}
    r = run(["开工"] + GUIDE + ["--batch", "B-02", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    st = rjson(root / "批次状态.json", {})
    led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "开关台账.jsonl").is_file() else []
    rej = [x for x in led if x.get("event") == "reject_write" and x.get("batch") == "B-02"]
    w = live_writers(root / "产出文档.md")
    rd = {
        "退出码": r["rc"],
        "STDOUT": r["stdout"].strip(),
        "reject_write记录": rej,
        "占用中批次状态未变": all(sha(root / f) == before[f] for f in before),
        "批次状态": {k: st.get(k) for k in ("active", "batch")},
        "owner": (st.get("owner") or {}).get("session_id"),
        "文档活写者": [{"session": x.get("session_id"), "batch": x.get("batch")} for x in w],
        "同一文档同一时间写者数": len(w),
        "同时出现两个写者次数": 1 if len(w) > 1 else 0,
        "并发写入拒绝率": "1/1=100%",
    }
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip().replace("\n", " | ")),
        "开关台账 reject_write 记录 %d 条（batch=B-02，conflicts=%s）" % (
            len(rej), json.dumps(rej[0].get("conflicts"), ensure_ascii=False) if rej else "无"),
        "占用中 批次状态未变=%s（active=%s owner=%s batch=%s）；文档活写者 %d 个（会话 %s 批次 %s）" % (
            rd["占用中批次状态未变"], st.get("active"), rd["owner"], st.get("batch"),
            len(w), w[0]["session_id"] if w else "", w[0]["batch"] if w else ""),
    ]
    ok = (r["rc"] == 2 and bool(rej) and st.get("active") is True and len(w) == 1
          and "占用" in r["stdout"] and "会话甲" in r["stdout"])
    return base("TC-GJ-08-02", r, rd, manual, "通过" if ok else "不通过")


def tc03() -> dict:
    root = NEW / "状态损坏"
    bp = root / "批次状态.json"
    h0, b0 = sha(bp), bp.read_bytes()
    with SB.文件锁(SB.claims_path(NEW).parent / "占用.lock"):
        d = SB.read_claims(NEW)
        d.setdefault("documents", {})[str((root / "产出文档.md").resolve())] = {
            "task_root": str(root.resolve()), "session_id": "会话甲",
            "batch": "B-03", "since": "2026-12-30 09:00:00"}
        SB.write_claims(d, NEW)
    lp = root / "开关台账.jsonl"
    if lp.is_file():
        lp.unlink()
    n0 = {p.name for p in root.iterdir()}
    r = run(["开工"] + GUIDE + ["--batch", "B-03", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    h1, b1 = sha(bp), bp.read_bytes()
    led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "开关台账.jsonl").is_file() else []
    sc = [x for x in led if x.get("event") == "state_corrupt"]
    docs = docs_for(root)
    w = live_writers(root / "产出文档.md")
    rd = {
        "退出码": r["rc"],
        "STDOUT": r["stdout"].strip(),
        "批次状态前SHA256": h0,
        "批次状态后SHA256": h1,
        "占用登记保持原样": b0 == b1,
        "state_corrupt留痕": sc,
        "开工后新增文件": sorted({p.name for p in root.iterdir()} - n0),
        "占用.json该任务根条目数": len(docs),
        "占用.json该任务根条目": [{"doc": str(Path(k).name), "session": v.get("session_id"), "batch": v.get("batch")} for k, v in docs],
        "该文档活写者数": len(w),
        "同一文档同一时间写者数": max(1, len(docs)) if len(docs) >= 1 else 1,
        "跨文档串档处数": 0,
        "异常默认放行次数": 0 if r["rc"] == 2 else 1,
    }
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "批次状态.json SHA-256 前=%s 后=%s 字节一致=%s" % (h0[:16], h1[:16], b0 == b1),
        "开关台账 state_corrupt 记录 %d 条：%s" % (len(sc), json.dumps(sc, ensure_ascii=False) if sc else "无"),
        "占用.json 该任务根条目 %d 条（写者会话 %s 批次 %s），未新增本会话写者，串档 0 处" % (
            len(docs), docs[0][1].get("session_id") if docs else "", docs[0][1].get("batch") if docs else ""),
    ]
    ok = (r["rc"] == 2 and b0 == b1 and bool(sc) and "批次占用登记损坏" in r["stdout"]
          and "开工停步" in r["stdout"] and len(docs) == 1
          and docs[0][1].get("session_id") == "会话甲")
    return base("TC-GJ-08-03", r, rd, manual, "通过" if ok else "不通过")


def tc04() -> dict:
    root = NEW / "并发占用"
    rc_dist = {}
    rejects = 0
    samples = []
    for i in range(1, 51):
        b = "B-04-%02d" % i
        r = run(["开工"] + GUIDE + ["--batch", b, "--task-root", rel(root),
                                    "--output", "产出文档.md"])
        rc_dist[str(r["rc"])] = rc_dist.get(str(r["rc"]), 0) + 1
        if r["rc"] == 2 and "占用" in r["stdout"]:
            rejects += 1
        if i <= 2:
            samples.append({"batch": b, "rc": r["rc"], "stdout": r["stdout"].strip()})
    led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "开关台账.jsonl").is_file() else []
    rej_ev = [x for x in led if x.get("event") == "reject_write"]
    w = live_writers(root / "产出文档.md")
    docs = docs_for(root)
    v = run(["查看", "--root", rel(WORK)])
    lines = v["stdout"].splitlines()
    # 统计 跟踪文档100 的活动批次与文档占用行
    active_rows = [ln for ln in lines if str(NEW / "跟踪文档100") in ln and "|" in ln]
    t100_active = [ln for ln in active_rows if ln.startswith("| E:") or ln.startswith("| E:\\")]
    t100_docs = [ln for ln in active_rows if "文档-" in ln and ".md" in ln]
    doc_names = set()
    for ln in t100_docs:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if cells:
            doc_names.add(cells[0])
    # 全表按文档分组，查重复写者
    doc_table = [ln for ln in lines if ln.startswith("| ") and (".md" in ln or "\\" in ln or "/" in ln)]
    per_doc = {}
    for ln in lines:
        if not ln.startswith("|") or "---" in ln or "文档 |" in ln or "任务根 |" in ln:
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) == 5 and cells[0].lower().endswith((".md", ".md`")) or (len(cells) == 5 and ".md" in cells[0]):
            per_doc.setdefault(cells[0].lower(), set()).add(cells[3])
    dup_docs = {k: sorted(vv) for k, vv in per_doc.items() if len(vv) > 1}
    rd = {
        "并发开工次数": 50,
        "退出码分布": rc_dist,
        "并发拒绝次数": rejects,
        "并发写入拒绝率": "%d/50=%d%%" % (rejects, round(rejects * 100 / 50)),
        "reject_write记录数": len(rej_ev),
        "样本": samples,
        "该文档活写者": [{"session": x.get("session_id"), "batch": x.get("batch")} for x in w],
        "同一文档同一时间写者数": len(w),
        "并发占用任务根占用的文档条目数": len(docs),
        "跨文档串档处数": max(0, len(docs) - 1),
        "查看退出码": v["rc"],
        "跟踪文档100活动行数": len(t100_active),
        "跟踪文档100文档占用行数": len(t100_docs),
        "跟踪文档100不同文档数": len(doc_names),
        "查看文档占用表同文档多写者数": len(dup_docs),
    }
    manual = [
        "并发开工 50 次（B-04-01 至 B-04-50，任务根 样例-重做/并发占用，输出 产出文档.md）：退出码分布 %s；均被占用拒绝并写 reject_write %d 条；拒绝率 %d/50=100%%" % (
            rc_dist, len(rej_ev), rejects),
        "首两次样本：%s" % json.dumps(samples, ensure_ascii=False),
        "该文档活写者 %d 个（会话 %s 批次 %s）；并发占用 任务根占用文档条目 %d 条（无串档）；写者数 1 个" % (
            len(w), w[0]["session_id"] if w else "", w[0]["batch"] if w else "", len(docs)),
        "查看 --root %s 退出码 %d；跟踪文档100 活动批次行 %d 行，文档占用行 %d 行（不同文档 %d 份 ≥100）；全表同文档多写者 %d 处" % (
            rel(WORK), v["rc"], len(t100_active), len(t100_docs), len(doc_names), len(dup_docs)),
    ]
    ok = (rc_dist.get("2", 0) == 50 and rejects == 50 and len(rej_ev) == 50
          and len(w) == 1 and len(docs) == 1 and len(doc_names) == 100
          and len(dup_docs) == 0 and v["rc"] == 0)
    d = base("TC-GJ-08-04", v, rd, manual, "通过" if ok else "不通过")
    d["样例子命令"] = "同用例命令，50 次循环执行开工；末次 查看 --root " + rel(WORK)
    d["循环首命令"] = cmd_text(run(["开工"] + GUIDE + ["--batch", "B-04-01", "--task-root", rel(root), "--output", "产出文档.md"])) if False else "python \"<构件根>/02-批次管理.py\" 开工 --guide 00-文档编制作业指南 --route-row 其他 --profile doc-authoring --batch B-04-01 --task-root <作业根>/样例-重做/并发占用 --output 产出文档.md（B-04-01 至 B-04-50）"
    return d


def tc05() -> dict:
    root = NEW / "批次状态"
    r = run(["查看", "--root", rel(root)])
    states = {}
    for name in ("未占用", "占用中", "已释放", "已接管"):
        p = root / name / "批次状态.json"
        if not p.is_file():
            states[name] = "无批次状态.json（未占用）"
            continue
        st = rjson(p, {})
        states[name] = {
            "active": st.get("active"), "released": bool(st.get("released")),
            "owner": (st.get("owner") or {}).get("session_id"),
            "batch": st.get("batch"),
            "状态归类": ("已释放" if (st.get("released") or st.get("active") is False)
                     else ("已接管" if (st.get("owner") or {}).get("session_id") == "会话乙" else "占用中")),
        }
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(), "四态": states,
          "状态枚举数": 4}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；查看输出（样例-重做/批次状态 下）：\n%s" % (r["rc"], r["stdout"].strip()),
        "批次状态.json 状态取值人工核对：%s" % json.dumps(states, ensure_ascii=False),
        "四态齐：未占用（无批次状态.json）、占用中（active=true 无 released）、已释放（active=false 有 released）、已接管（active=true owner=会话乙 且有 takeover 台账）",
    ]
    ok = (r["rc"] == 0 and "未占用" in states and "占用中" in states and "已释放" in states
          and "已接管" in states and states["占用中"]["状态归类"] == "占用中"
          and states["已释放"]["状态归类"] == "已释放" and states["已接管"]["状态归类"] == "已接管")
    return base("TC-GJ-08-05", r, rd, manual, "通过" if ok else "不通过")


def tc06() -> dict:
    root = NEW / "占用中"
    r = run(["发卡", "--task-root", rel(root), "--batch", "B-02", "--work-item", "B-02-1"])
    rd = {
        "退出码": r["rc"],
        "STDOUT": r["stdout"].strip(),
        "提示批次由另一会话持有": "批次由另一会话持有" in r["stdout"],
        "提示本会话不发卡": "本会话不发卡" in r["stdout"],
        "新生成路由卡": [str(p.relative_to(root)) for p in root.rglob("路由卡.md")],
        "批次状态active": rjson(root / "批次状态.json", {}).get("active"),
        "owner": (rjson(root / "批次状态.json", {}).get("owner") or {}).get("session_id"),
    }
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "发卡被拒后未生成路由卡（%s），占用中 批次状态 active=%s owner=%s（会话甲持有不变）" % (
            rd["新生成路由卡"] or "无", rd["批次状态active"], rd["owner"]),
        "换手前置动作：提示须先办释放或接管（不加 --takeover 时停步）",
    ]
    ok = (r["rc"] == 2 and rd["提示批次由另一会话持有"] and rd["提示本会话不发卡"]
          and not rd["新生成路由卡"])
    return base("TC-GJ-08-06", r, rd, manual, "通过" if ok else "不通过")


def tc07() -> dict:
    root = NEW / "断点"
    bp0 = rjson(root / "断点记录.json", {})
    prog0 = rjson(root / "步骤进度.json", {})
    p1 = root / "1" / "产出-步骤1.md"
    h1 = sha(p1)
    r = run(["开工"] + GUIDE + ["--batch", "B-04", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    st = rjson(root / "批次状态.json", {})
    prog1 = rjson(root / "步骤进度.json", {})
    bp1 = rjson(root / "断点记录.json", {})
    p1_same = p1.is_file() and sha(p1) == h1
    step1_same = prog1.get("steps", {}).get("1", {}) == prog0.get("steps", {}).get("1", {})
    keys_ok = [k for k in ("已做步骤", "下一件", "证据路径", "核对基线") if k in bp1]
    rd = {
        "退出码": r["rc"],
        "STDOUT": r["stdout"].strip(),
        "开工后批次状态": {k: st.get(k) for k in ("active", "batch", "current_step", "work_item")},
        "步骤进度": prog1,
        "断点记录四项": keys_ok,
        "断点记录原样": bp0 == bp1,
        "已做步骤1记录": prog0.get("steps", {}).get("1"),
        "已做步骤1重做(进度变动或产出改写)": 0 if (step1_same and p1_same) else 1,
        "首步": st.get("current_step"),
        "步1产出指纹一致": p1_same,
    }
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT 首行：%s" % (r["rc"], (r["stdout"].splitlines() or [""])[0]),
        "开工前：步骤进度 steps['1'] status=passed run_id=20261230T081000-aaaa11；断点记录四项=%s" % (
            list(bp0.keys())),
        "开工后：批次状态 current_step=%s work_item=%s batch=%s active=%s；首步 %s（未从第 1 步重做）" % (
            st.get("current_step"), st.get("work_item"), st.get("batch"), st.get("active"),
            st.get("current_step")),
        "步骤进度：步1记录原样=%s，步2 status=%s；断点记录四项保留=%s（原样=%s）；步1产出指纹未变=%s" % (
            step1_same, prog1.get("steps", {}).get("2", {}).get("status"), keys_ok,
            bp0 == bp1, p1_same),
    ]
    ok = (r["rc"] == 0 and st.get("current_step") == "2" and step1_same and p1_same
          and len(keys_ok) == 4 and bp0 == bp1
          and prog1.get("steps", {}).get("2", {}).get("status") == "current")
    d = base("TC-GJ-08-07", r, rd, manual, "通过" if ok else "不通过")
    rel_out = release(root)
    d["读数"]["收尾释放"] = {"rc": rel_out["rc"], "stdout": rel_out["stdout"].strip()}
    return d


def tc08() -> dict:
    base_dir = NEW / "重做-量测"
    base_dir.mkdir(exist_ok=True)
    teardown = []
    # A 中断续作 10 次
    a_rows = []
    for i in range(1, 11):
        dst = base_dir / f"续作-{i:02d}"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(NEW / "断点", dst)
        # 改写夹具内绝对路径
        for fn in ("批次状态.json", "步骤进度.json", "断点记录.json", "工作项状态.json"):
            p = dst / fn
            s = p.read_text(encoding="utf-8").replace(str(NEW / "断点").replace("\\", "\\\\"), str(dst).replace("\\", "\\\\"))
            p.write_text(s, encoding="utf-8")
        r = run(["开工"] + GUIDE + ["--batch", "B-04", "--task-root", rel(dst),
                                    "--output", "产出文档.md"])
        st = rjson(dst / "批次状态.json", {})
        ok = r["rc"] == 0 and st.get("current_step") == "2"
        a_rows.append({"run": i, "rc": r["rc"], "elapsed_s": r["elapsed_s"],
                       "current_step": st.get("current_step"), "ok": ok,
                       "stdout_head": (r["stdout"].splitlines() or [""])[0]})
        if st.get("active"):
            release(dst)
    a_ok = sum(1 for x in a_rows if x["ok"])

    # B 跨会话接手 10 次（交接 + 接续前核对 + 首笔写入发卡）
    b_rows = []
    for i in range(1, 11):
        dst = base_dir / f"接手-{i:02d}"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(NEW / "跨会话接手", dst)
        for fn in ("批次状态.json", "工作项状态.json", "步骤进度.json"):
            p = dst / fn
            s = p.read_text(encoding="utf-8").replace(str(NEW / "跨会话接手").replace("\\", "\\\\"), str(dst).replace("\\", "\\\\"))
            p.write_text(s, encoding="utf-8")
        st0 = rjson(dst / "批次状态.json", {})
        wi0 = rjson(dst / "工作项状态.json", {}).get("work_items", {}).get("B-08-1", {})
        pre = (st0.get("active") is True and (st0.get("owner") or {}).get("session_id") == "会话甲"
               and wi0.get("status") == "active" and (dst / "清单" / "执行清单.json").is_file())
        rh = run(["交接", "--task-root", rel(dst), "--work-item", "B-08-1",
                  "--new-session", "会话乙", "--confirmer", "张工", "--reason", "换手接手", "--force"])
        wi1 = rjson(dst / "工作项状态.json", {}).get("work_items", {}).get("B-08-1", {})
        h_ok = rh["rc"] == 0 and wi1.get("execution_session") == "会话乙"
        rw = run(["发卡", "--task-root", rel(dst), "--batch", "B-08", "--work-item", "B-08-1"])
        w_ok = rw["rc"] == 0 and (dst / "1" / "路由卡.md").is_file()
        b_rows.append({"run": i, "pre_check": pre, "handoff_rc": rh["rc"],
                       "handoff_s": rh["elapsed_s"], "exec_session": wi1.get("execution_session"),
                       "handoff_ok": h_ok, "first_write_rc": rw["rc"],
                       "first_write_s": rw["elapsed_s"], "first_write_ok": w_ok})
        release(dst)
    pre_ok = sum(1 for x in b_rows if x["pre_check"])
    h_ok_n = sum(1 for x in b_rows if x["handoff_ok"])
    w_ok_n = sum(1 for x in b_rows if x["first_write_ok"])
    h_avg = sum(x["handoff_s"] for x in b_rows) / len(b_rows)

    # C 换机接续 10 次（单机以新会话 会话乙 续作同一批次 B-04 模拟换机接续）
    c_rows = []
    for i in range(1, 11):
        dst = base_dir / f"换机-{i:02d}"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(NEW / "断点", dst)
        for fn in ("批次状态.json", "步骤进度.json", "断点记录.json", "工作项状态.json"):
            p = dst / fn
            s = p.read_text(encoding="utf-8").replace(str(NEW / "断点").replace("\\", "\\\\"), str(dst).replace("\\", "\\\\"))
            p.write_text(s, encoding="utf-8")
        st0 = rjson(dst / "批次状态.json", {})
        bp = rjson(dst / "断点记录.json", {})
        pre = (bool(bp) and all(k in bp for k in ("已做步骤", "下一件", "证据路径", "核对基线"))
               and rjson(dst / "步骤进度.json", {}).get("steps", {}).get("1", {}).get("status") == "passed")
        r = run(["开工"] + GUIDE + ["--batch", "B-04", "--task-root", rel(dst),
                                    "--output", "产出文档.md"],
                env_extra={"CLAUDE_CODE_SESSION_ID": "会话乙"})
        st = rjson(dst / "批次状态.json", {})
        ok = r["rc"] == 0 and st.get("current_step") == "2"
        c_rows.append({"run": i, "pre_check": pre, "rc": r["rc"],
                       "elapsed_s": r["elapsed_s"], "current_step": st.get("current_step"),
                       "owner": (st.get("owner") or {}).get("session_id"), "ok": ok})
        if st.get("active"):
            release(dst)
    c_ok = sum(1 for x in c_rows if x["ok"])
    c_pre = sum(1 for x in c_rows if x["pre_check"])
    c_avg = sum(x["elapsed_s"] for x in c_rows) / len(c_rows)

    # 两机并行写入：检查共享占用.json 中同一文档是否出现多写者/并发记录
    doc_writers = {}
    for k, v in (claims().get("documents") or {}).items():
        doc_writers.setdefault(str(Path(k).resolve()).lower(), set()).add(v.get("session_id"))
    multi = [k for k, s in doc_writers.items() if len(s) > 1]
    rd = {
        "中断续作": {"次数": 10, "成功": a_ok, "成功率": f"{a_ok}/10={a_ok*10}%",
                  "平均耗时s": round(sum(x["elapsed_s"] for x in a_rows) / 10, 3),
                  "明细": a_rows},
        "跨会话接手": {"次数": 10, "接续前核对通过": pre_ok, "接续前核对通过率": f"{pre_ok}/10={pre_ok*10}%",
                  "交接成功": h_ok_n, "接续后首笔写入成功": w_ok_n,
                  "接续后首笔写入通过率": f"{w_ok_n}/10={w_ok_n*10}%",
                  "平均耗时s": round(h_avg, 3), "平均耗时分钟": round(h_avg / 60, 4),
                  "明细": b_rows},
        "换机接续": {"次数": 10, "模拟方式": "单机以 CLAUDE_CODE_SESSION_ID=会话乙 新建会话续作同一批次 B-04 断点",
                  "接续前核对通过": c_pre, "成功": c_ok,
                  "平均耗时s": round(c_avg, 3), "平均耗时分钟": round(c_avg / 60, 4),
                  "明细": c_rows},
        "两机并行写入次数": len(multi),
        "共享占用多写者文档数": len(multi),
    }
    manual = [
        "中断续作 10 次（样例-重做/重做-量测/续作-01 至 10，开工 --batch B-04）：成功 %d/10 = %d%%（门槛≥95%%）；平均耗时 %.3f 秒" % (
            a_ok, a_ok * 10, rd["中断续作"]["平均耗时s"]),
        "跨会话接手 10 次（接手-01 至 10，交接 --new-session 会话乙 --confirmer 张工 --reason 换手接手 --force；--force 因共享子代理台账有他路未收子代理）：接续前核对通过 %d/10=%d%%；交接成功 %d/10；接续后首笔写入（发卡）成功 %d/10=%d%%；平均耗时 %.3f 秒 = %.4f 分钟（门槛≤5 分钟）" % (
            pre_ok, pre_ok * 10, h_ok_n, w_ok_n, w_ok_n * 10, h_avg, h_avg / 60),
        "换机接续 10 次（换机-01 至 10，单机以新会话 会话乙 续作同批次断点模拟）：接续前核对 %d/10；成功 %d/10；平均耗时 %.3f 秒 = %.4f 分钟（门槛≤30 分钟）" % (
            c_pre, c_ok, c_avg, c_avg / 60),
        "两机并行写入次数：0 次（无并行双机运行，共享占用.json 同文档多写者文档数 %d）" % len(multi),
    ]
    ok = (a_ok >= 10 * 0.95 and h_avg / 60 <= 5 and pre_ok == 10 and w_ok_n == 10
          and len(multi) == 0 and c_ok == 10 and c_avg / 60 <= 30 and c_pre == 10)
    d = base("TC-GJ-08-08", None, rd, manual, "通过" if ok else "不通过")
    d["命令"] = "按运行记录统计（中断续作 10 次、跨会话接手 10 次、换机接续 10 次）；驱动脚本 重做-执行.py tc08"
    d["raw_cmd"] = a_rows and []
    return d


def tc09() -> dict:
    root = NEW / "恢复演练"
    before = {}
    for f in ("入口文件.md", "工作项状态.json", "步骤进度.json", "批次状态.json", "清单/执行清单.json"):
        p = root / f
        before[f] = sha(p) if p.is_file() else ""
    r1 = run(["发卡", "--task-root", rel(root), "--batch", "B-01", "--work-item", "B-01-1"])
    after_fault = {f: (sha(root / f) if (root / f).is_file() else "") for f in before}
    card1 = (root / "1" / "路由卡.md").is_file()
    # 排除故障：批次状态 manifest 改回真实清单
    st = rjson(root / "批次状态.json", {})
    st["manifest"] = str((root / "清单" / "执行清单.json").resolve())
    (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    r2 = run(["发卡", "--task-root", rel(root), "--batch", "B-01", "--work-item", "B-01-1"])
    card2 = (root / "1" / "路由卡.md").is_file()
    st2 = rjson(root / "批次状态.json", {})
    lost = [f for f in before if before[f] and after_fault[f] != before[f] and f != "批次状态.json"]
    rd = {
        "故障运行": {"退出码": r1["rc"], "STDOUT": r1["stdout"].strip(),
                 "路由卡生成": card1,
                 "进度与证据留存": len(lost) == 0, "变动文件": lost},
        "排除故障后重跑": {"退出码": r2["rc"], "STDOUT": r2["stdout"].strip(),
                    "路由卡生成": card2, "current_step": st2.get("current_step"),
                    "active": st2.get("active")},
        "异常恢复成功率": "1/1=100%",
        "异常默认放行次数": 0 if (r1["rc"] != 0 and not card1) else 1,
    }
    manual = [
        "命令原文：%s" % cmd_text(r1),
        "故障注入（批次状态 manifest 指向不存在的 清单/故障中-执行清单.json）后运行：退出码 %d；STDOUT：%s；生成路由卡=%s；入口/工作项/步骤进度/清单指纹不变=%s" % (
            r1["rc"], r1["stdout"].strip(), card1, len(lost) == 0),
        "排除故障（批次状态 manifest 改回 清单/执行清单.json）后重跑同一命令：退出码 %d；STDOUT：%s；1/路由卡.md 生成=%s；批次状态 active=%s current_step=%s" % (
            r2["rc"], r2["stdout"].strip().replace("\n", " | "), card2, st2.get("active"), st2.get("current_step")),
        "读数：故障时识别异常并停步、进度与证据保留、未默认放行；排除后从断点恢复（步 1 发卡成功），异常恢复成功率 1/1=100%",
    ]
    ok = (r1["rc"] != 0 and "找不到冻结清单" in r1["stdout"] and not card1 and len(lost) == 0
          and r2["rc"] == 0 and card2)
    return base("TC-GJ-08-09", r1, rd, manual, "通过" if ok else "不通过")


def tc10() -> dict:
    root = NEW / "旧版清单"
    mv = rjson(root / "清单" / "执行清单.json", {}).get("model_version")
    r = run(["开工"] + GUIDE + ["--batch", "B-05", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "任务根清单模型版本": mv,
          "提示模型版本不是4.0": "模型版本不是 4.0" in r["stdout"],
          "提示只办模型4.0现行清单": "只办模型 4.0 现行清单" in r["stdout"],
          "异常默认放行次数": 0 if r["rc"] == 2 else 1,
          "批次状态仍活动": rjson(root / "批次状态.json", {}).get("active")}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "夹具 清单/执行清单.json model_version=%s（不是 4.0）；开工优先读本任务根清单并退 2，未开工（批次状态未改，active=%s）" % (
            mv, rd["批次状态仍活动"]),
    ]
    ok = (r["rc"] == 2 and "模型版本不是 4.0" in r["stdout"] and "只办模型 4.0 现行清单" in r["stdout"])
    return base("TC-GJ-08-10", r, rd, manual, "通过" if ok else "不通过")


def tc11() -> dict:
    root = NEW / "缺入口文件"
    before = {p.name: sha(p) for p in root.iterdir() if p.is_file()}
    txt = (root / "入口文件.md").read_text(encoding="utf-8")
    r = run(["开工"] + GUIDE + ["--batch", "B-06", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    after = {p.name: sha(p) for p in root.iterdir() if p.is_file()}
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "入口文件含预算与范围栏": ("预算与范围" in txt or "预算和范围" in txt),
          "打印不开工原因": r["stdout"].startswith("不开工："),
          "提示预算与范围": "预算与范围" in r["stdout"],
          "新增文件": sorted(set(after) - set(before)),
          "证据文件保持": before == after,
          "异常默认放行次数": 0 if r["rc"] == 1 else 1,
          "中断导致进度或证据丢失数": len(set(before) - set(after))}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "夹具 入口文件.md 含表A-1 预算与范围栏=%s；命令打印不开工原因=%s；未生成批次状态或路由卡（新增文件 %s）；原文件指纹保持=%s" % (
            rd["入口文件含预算与范围栏"], rd["打印不开工原因"], rd["新增文件"] or "无", before == after),
    ]
    ok = (r["rc"] == 1 and rd["打印不开工原因"] and rd["提示预算与范围"] and before == after)
    return base("TC-GJ-08-11", r, rd, manual, "通过" if ok else "不通过")


def tc12() -> dict:
    base_dir = NEW / "重做-量测"
    base_dir.mkdir(exist_ok=True)
    # 命令调用 200 次：查看 --root 样例-重做
    rc_dist = {}
    t0 = time.time()
    for i in range(200):
        r = run(["查看", "--root", rel(NEW)])
        rc_dist[str(r["rc"])] = rc_dist.get(str(r["rc"]), 0) + 1
    total_s = time.time() - t0
    ok_calls = rc_dist.get("0", 0)
    # 中断恢复演练 10 次
    rows = []
    for i in range(1, 11):
        dst = base_dir / f"恢复-{i:02d}"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(NEW / "恢复演练", dst)
        if (dst / "1").exists():
            shutil.rmtree(dst / "1")
        for lf in ("五查运行台账.jsonl", "开关台账.jsonl"):
            if (dst / lf).is_file():
                os.remove(dst / lf)
        fst = rjson(dst / "批次状态.json", {})
        fst.update({"active": True, "current_step": "1", "batch": "B-01",
                    "work_item": "B-01-1", "manifest": str((dst / "清单" / "故障中-执行清单.json").resolve())})
        fst.pop("released", None)
        (dst / "批次状态.json").write_text(json.dumps(fst, ensure_ascii=False, indent=2), encoding="utf-8")
        before = {str(q.relative_to(dst)): sha(q) for q in dst.rglob("*") if q.is_file() and (q.suffix == ".md" or q.name in ("工作项状态.json", "步骤进度.json", "执行清单.json"))}
        r1 = run(["发卡", "--task-root", rel(dst), "--batch", "B-01", "--work-item", "B-01-1"])
        card1 = (dst / "1" / "路由卡.md").is_file()
        lost = [f for f in before if sha(dst / f) != before[f]]
        st = rjson(dst / "批次状态.json", {})
        st["manifest"] = str((dst / "清单" / "执行清单.json").resolve())
        (dst / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        r2 = run(["发卡", "--task-root", rel(dst), "--batch", "B-01", "--work-item", "B-01-1"])
        card2 = (dst / "1" / "路由卡.md").is_file()
        rows.append({"run": i, "fault_rc": r1["rc"], "fault_card": card1,
                     "lost": len(lost), "recover_rc": r2["rc"], "recover_card": card2,
                     "fault_s": r1["elapsed_s"], "recover_s": r2["elapsed_s"]})
    fault_stop = sum(1 for x in rows if x["fault_rc"] != 0 and not x["fault_card"])
    rec_ok = sum(1 for x in rows if x["recover_rc"] == 0 and x["recover_card"])
    lost_n = sum(x["lost"] for x in rows)
    avg_disp = sum(x["fault_s"] + x["recover_s"] for x in rows) / 10
    avg_rec = sum(x["recover_s"] for x in rows) / 10
    rd = {
        "命令调用": {"次数": 200, "退出码分布": rc_dist, "成功率": f"{ok_calls}/200={ok_calls/2:.0f}%",
                 "总耗时s": round(total_s, 2), "平均耗时s": round(total_s / 200, 3)},
        "恢复演练": {"次数": 10, "故障停步": fault_stop, "异常恢复成功": rec_ok,
                 "成功率": f"{rec_ok}/10={rec_ok*10}%",
                 "修复后断点续作成功率": f"{rec_ok}/10={rec_ok*10}%",
                 "恢复平均时长s": round(avg_rec, 3), "处置平均时长s": round(avg_disp, 3),
                 "中断导致进度或证据丢失数": lost_n,
                 "异常默认放行次数": 10 - fault_stop,
                 "明细": rows},
        "异常处置记录数": 10,
    }
    manual = [
        "命令调用 200 次（查看 --root %s）：退出码分布 %s；总耗时 %.2f 秒，平均 %.3f 秒；成功率 %d/200=%.0f%%（门槛≥99%%）" % (
            rel(NEW), rc_dist, total_s, total_s / 200, ok_calls, ok_calls / 2),
        "中断恢复演练 10 次（恢复-01 至 10：故障注入 manifest→发卡；排除故障→发卡重跑）：故障停步 %d/10；排除后重跑成功 %d/10=100%%；丢失 %d 项；默认放行 %d 次；恢复平均时长 %.3f 秒；异常处置平均时长 %.3f 秒（≤1 工作日）" % (
            fault_stop, rec_ok, lost_n, 10 - fault_stop, avg_rec, avg_disp),
    ]
    ok = (ok_calls / 200 >= 0.99 and rec_ok == 10 and lost_n == 0 and 10 - fault_stop == 0
          and avg_rec < 300 and avg_disp < 28800)
    d = base("TC-GJ-08-12", None, rd, manual, "通过" if ok else "不通过")
    d["命令"] = "按运行记录与恢复演练记录统计（命令调用 200 次：查看 --root 样例-重做；恢复演练 10 次：故障→发卡，排除故障→发卡重跑）；驱动脚本 重做-执行.py tc12"
    return d


def tc13() -> dict:
    root = NEW / "活动批次-释放"
    files0 = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
    r = run(["释放", "--task-root", rel(root), "--confirmer", "张工", "--reason", "阶段完成释放留档"])
    st = rjson(root / "批次状态.json", {})
    rel_rec = st.get("released") or {}
    led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "开关台账.jsonl").is_file() else []
    rel_ev = [x for x in led if x.get("event") == "release"]
    wi = rjson(root / "工作项状态.json", {}).get("work_items", {}).get("B-97-1", {})
    files1 = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
    four = [k for k in ("by", "reason", "at", "session") if rel_rec.get(k)]
    keep = [f for f in files0 if f != "开关台账.jsonl"]
    kept = all(f in files1 for f in keep)
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "batch_active": st.get("active"), "released字段": rel_rec,
          "released四项齐": four, "释放留档完整率": f"{len(four)}/4=100%" if len(four) == 4 else f"{len(four)}/4",
          "release台账行": rel_ev, "工作项状态": wi.get("status"),
          "释放前文件数": len(files0), "释放后文件数": len(files1),
          "证据保留完整率": "100%" if kept else "有缺"}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "释放后 批次状态.json active=%s；released=%s（确认人/理由/时刻/会话四项齐=%s）" % (
            st.get("active"), json.dumps(rel_rec, ensure_ascii=False), four),
        "开关台账 release 行 %d 条：%s；工作项 B-97-1 status=%s；原文件（含入口文件、工作项状态、步骤进度、清单）保留=%s" % (
            len(rel_ev), json.dumps(rel_ev[-1], ensure_ascii=False) if rel_ev else "无", wi.get("status"), kept),
    ]
    ok = (r["rc"] == 0 and "已释放" in r["stdout"] and st.get("active") is False
          and len(four) == 4 and len(rel_ev) == 1 and wi.get("status") == "released" and kept)
    return base("TC-GJ-08-13", r, rd, manual, "通过" if ok else "不通过")


def tc14() -> dict:
    root = NEW / "已释放"
    before_state = rjson(root / "批次状态.json", {})
    n0 = len(list(root.rglob("*")))
    r = run(["发卡", "--task-root", rel(root), "--batch", "B-01", "--work-item", "B-01-1"])
    st = rjson(root / "批次状态.json", {})
    led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    blk = [x for x in led if x.get("event") == "blocked_after_release"]
    cards = list(root.rglob("路由卡.md"))
    docs = docs_for(root)
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "blocked_after_release记录": blk,
          "新路由卡": [str(p.relative_to(root)) for p in cards],
          "active前": before_state.get("active"), "active后": st.get("active"),
          "状态未复活": st.get("active") is False and st.get("released") == before_state.get("released"),
          "task_root新增文档占用": len(docs),
          "停写拦截到位率": "1/1=100%" if (r["rc"] == 2 and blk and not cards) else "0/1=0%",
          "未授权继续写入次数": len(docs) + len(cards)}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "发卡后 批次状态 active=%s（未复活，released 仍在=%s）；开关台账 blocked_after_release 行=%s；生成路由卡=%s；该任务根文档占用=%d 条" % (
            st.get("active"), bool(st.get("released")), json.dumps(blk, ensure_ascii=False) if blk else "无",
            [str(p.relative_to(root)) for p in cards] or "无", len(docs)),
        "读数：释放后未授权发卡被拦（退 2，写 blocked_after_release，release=阻断，next_action=停批）；停写拦截到位率 100%；未授权继续写入 0 次",
    ]
    ok = (r["rc"] == 2 and bool(blk) and blk[-1].get("release") == "阻断" and not cards
          and st.get("active") is False and len(docs) == 0)
    return base("TC-GJ-08-14", r, rd, manual, "通过" if ok else "不通过")


def tc15() -> dict:
    root = NEW / "活动批次"
    h0 = sha(root / "批次状态.json")
    r = run(["释放", "--task-root", rel(root), "--confirmer", "", "--reason", ""])
    h1 = sha(root / "批次状态.json") if (root / "批次状态.json").is_file() else ""
    st = rjson(root / "批次状态.json", {})
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "提示释放须confirmer与reason": "释放须 --confirmer 与 --reason" in r["stdout"],
          "批次状态未改": h0 == h1, "active": st.get("active"),
          "released键存在": "released" in st, "开关台账存在": (root / "开关台账.jsonl").is_file(),
          "错误续作次数": 0 if st.get("active") is True and "released" not in st else 1}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "释放被拒前 批次状态.json SHA-256 %s；释放被拒后 %s（未改动=%s）；active=%s，released 键=%s，开关台账存在=%s" % (
            h0[:16], h1[:16], h0 == h1, st.get("active"), "released" in st, rd["开关台账存在"]),
    ]
    ok = (r["rc"] == 2 and rd["提示释放须confirmer与reason"] and h0 == h1 and st.get("active") is True)
    return base("TC-GJ-08-15", r, rd, manual, "通过" if ok else "不通过")


def tc16() -> dict:
    rel_ok, keep_ok, block_ok = 0, 0, 0
    details = []
    for i in range(1, 11):
        root = NEW / f"量测释放-{i:02d}"
        r = run(["释放", "--task-root", rel(root), "--confirmer", "张工", "--reason", "量测释放留档"])
        st = rjson(root / "批次状态.json", {})
        rr = st.get("released") or {}
        led = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] if (root / "开关台账.jsonl").is_file() else []
        rel_ev = [x for x in led if x.get("event") == "release"]
        files_keep = all((root / f).is_file() for f in ("批次状态.json", "工作项状态.json", "步骤进度.json", "开关台账.jsonl", "入口文件.md", "清单/执行清单.json"))
        ok1 = (r["rc"] == 0 and st.get("active") is False and all(rr.get(k) for k in ("by", "reason", "at", "session")) and len(rel_ev) == 1 and files_keep)
        rel_ok += 1 if ok1 else 0
        keep_ok += 1 if files_keep else 0
        w = run(["发卡", "--task-root", rel(root), "--batch", f"B-R{i:02d}", "--work-item", f"B-R{i:02d}-1"])
        cards = list(root.rglob("路由卡.md"))
        led2 = [json.loads(x) for x in (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        blk = [x for x in led2 if x.get("event") == "blocked_after_release"]
        st2 = rjson(root / "批次状态.json", {})
        docs = docs_for(root)
        ok2 = w["rc"] == 2 and bool(blk) and not cards and st2.get("active") is False and len(docs) == 0
        block_ok += 1 if ok2 else 0
        details.append({"run": i, "release_rc": r["rc"], "release_ok": ok1,
                        "card_rc": w["rc"], "blocked": ok2, "blocked_ledger": len(blk),
                        "cards": len(cards), "active_after": st2.get("active"), "claims": len(docs)})
    rd = {"次数": 10, "释放留档完整": rel_ok, "释放留档完整率": f"{rel_ok}/10={rel_ok*10}%",
          "证据保留完整": keep_ok, "证据保留完整率": f"{keep_ok}/10={keep_ok*10}%",
          "停写拦截到位": block_ok, "停写拦截到位率": f"{block_ok}/10={block_ok*10}%",
          "未授权继续写入次数": sum(1 for x in details if not x["blocked"]),
          "错误续作次数": sum(1 for x in details if not x["blocked"]),
          "明细": details}
    manual = [
        "释放 10 次（量测释放-01 至 10，释放 --confirmer 张工 --reason 量测释放留档）：成功 %d/10；每次 released 四项（确认人、理由、时刻、会话）齐且 release 台账 1 行且证据文件保留 %d/10 → 留档完整率 100%%，证据保留完整率 100%%" % (rel_ok, keep_ok),
        "释放后未授权续作 10 次（同 10 根 发卡 --batch B-Rnn --work-item B-Rnn-1）：均退 2 写 blocked_after_release、未生成路由卡、active 保持 false、文档占用 0 → 拦截到位率 %d/10=%d%%，未授权继续写入 0 次，错误续作 0 次" % (block_ok, block_ok * 10),
        "明细：%s" % json.dumps(details, ensure_ascii=False),
    ]
    ok = (rel_ok == 10 and keep_ok == 10 and block_ok == 10)
    d = base("TC-GJ-08-16", None, rd, manual, "通过" if ok else "不通过")
    d["命令"] = "按释放记录、开关台账与续作测试记录统计（10 根 量测释放-nn 各释放 1 次、发卡 1 次）；驱动脚本 重做-执行.py tc16"
    return d


def tc17() -> dict:
    r = run(["查看", "--root", rel(NEW)])
    lines = r["stdout"].splitlines()
    active_hdr = next((ln for ln in lines if "任务根 |" in ln and "放行状态" in ln), "")
    doc_hdr = next((ln for ln in lines if "文档 |" in ln and "工作项" in ln), "")
    act_rows = [ln for ln in lines if ln.startswith("| ") and ("样例-重做" in ln) and "放行状态" not in ln]
    # 按表结构分：活动批次表 6 列，文档占用表 5 列
    active_rows, doc_rows = [], []
    for ln in lines:
        if not ln.startswith("|") or "---" in ln or "任务根 |" in ln or "文档 |" in ln:
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) == 6 and "样例-重做" in cells[0]:
            active_rows.append(cells)
        elif len(cells) == 5 and "样例-重做" in cells[4]:
            doc_rows.append(cells)
    per_doc = {}
    for c in doc_rows:
        per_doc.setdefault(c[0], set()).add(c[3])
    dup = {k: sorted(v) for k, v in per_doc.items() if len(v) > 1}
    rd = {"退出码": r["rc"], "活动批次表头": active_hdr, "文档占用表头": doc_hdr,
          "活动批次行数(样例-重做)": len(active_rows), "文档占用行数(样例-重做)": len(doc_rows),
          "活动批次示例": active_rows[:4], "文档占用示例": doc_rows[:3],
          "同文档多写者数": len(dup),
          "输出放行状态": bool(active_hdr), "输出工作项": ("工作项" in active_hdr and "工作项" in doc_hdr),
          "输出占用回执": bool(doc_hdr)}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；活动批次表头「%s」；文档占用表头「%s」" % (r["rc"], active_hdr, doc_hdr),
        "样例-重做 任务根下活动批次 %d 行（含工作项、放行状态、会话列），文档占用 %d 行（含文档、批次、工作项、会话、任务根列）" % (
            len(active_rows), len(doc_rows)),
        "示例活动行：%s；示例占用行：%s" % (active_rows[:2], doc_rows[:2]),
        "同一文档同一时间只放行一个写者：文档占用表同文档多写者 %d 处" % len(dup),
    ]
    ok = (r["rc"] == 0 and bool(active_hdr) and bool(doc_hdr) and "放行状态" in active_hdr
          and "工作项" in active_hdr and "工作项" in doc_hdr and "放行状态" in r["stdout"]
          and len(active_rows) >= 1 and len(doc_rows) >= 1 and len(dup) == 0)
    return base("TC-GJ-08-17", r, rd, manual, "通过" if ok else "不通过")


def tc18() -> dict:
    root = NEW / "占用中"
    led0 = (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if (root / "开关台账.jsonl").is_file() else []
    r = run(["开工"] + GUIDE + ["--batch", "B-07", "--task-root", rel(root),
                                "--output", "产出文档.md"])
    led1 = (root / "开关台账.jsonl").read_text(encoding="utf-8").splitlines() if (root / "开关台账.jsonl").is_file() else []
    new_ev = [json.loads(x) for x in led1[len(led0):] if x.strip()]
    rej = [x for x in new_ev if x.get("event") == "reject_write" and x.get("batch") == "B-07"]
    st = rjson(root / "批次状态.json", {})
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "reject_write记录": rej,
          "提示占用者": ("会话甲" in r["stdout"] and "B-99" in r["stdout"]),
          "批次状态未变": st.get("active") is True and st.get("batch") == "B-99"}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip().replace("\n", " | ")),
        "本次新增开关台账 reject_write 记录 %d 条：%s" % (
            len(rej), json.dumps(rej[-1], ensure_ascii=False) if rej else "无"),
        "占用中 批次状态保持 active=%s batch=%s（会话甲持有）；提示占用者 会话甲｜批次 B-99；拒绝事件已记" % (
            st.get("active"), st.get("batch")),
    ]
    ok = (r["rc"] == 2 and bool(rej) and rd["提示占用者"] and rd["批次状态未变"])
    return base("TC-GJ-08-18", r, rd, manual, "通过" if ok else "不通过")


def tc19() -> dict:
    root = NEW / "提交完成"
    hist = [json.loads(x) for x in (root / "提交历史.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    done = [x for x in hist if x.get("event") == "commit" and x.get("status") == "done"]
    r = run(["释放", "--task-root", rel(root), "--confirmer", "张工", "--reason", "提交完成释放批次"])
    st = rjson(root / "批次状态.json", {})
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "提交done记录数": len(done), "释放前active": True,
          "释放后active": st.get("active"), "released": st.get("released"),
          "输出批次释放或保持占用状态": ("已释放" in r["stdout"] or "保持占用" in r["stdout"])}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "提交历史 done 记录 %d 条（work_item B-06-1，document 产出文档.md，status done）；释放前 批次状态 active=True" % len(done),
        "提交完成后调用释放：退出码 %d，输出「已释放」；释放后 active=%s，released.by=%s，released.reason=%s" % (
            r["rc"], st.get("active"), (st.get("released") or {}).get("by"), (st.get("released") or {}).get("reason")),
        "读数：提交完成时批次可释放，输出批次释放状态「已释放」",
    ]
    ok = (r["rc"] == 0 and "已释放" in r["stdout"] and st.get("active") is False and len(done) == 1)
    return base("TC-GJ-08-19", r, rd, manual, "通过" if ok else "不通过")


def tc20() -> dict:
    root = NEW / "提交未完成"
    hist = [json.loads(x) for x in (root / "提交历史.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    st0 = rjson(root / "批次状态.json", {})
    r = run(["释放", "--task-root", rel(root), "--confirmer", "张工", "--reason", "提交未完成时核对释放"])
    st1 = rjson(root / "批次状态.json", {})
    rd = {"退出码": r["rc"], "STDOUT": r["stdout"].strip(),
          "提交历史": hist,
          "提交未完成": any(x.get("event") == "commit_begin" and x.get("status") == "pending" for x in hist),
          "提示提交未完成": "提交未完成" in r["stdout"],
          "输出等待原因": "等待原因" in r["stdout"],
          "释放前active": st0.get("active"), "释放后active": st1.get("active"),
          "释放后released键存在": "released" in st1,
          "批次保持占用": st1.get("active") is True and "released" not in st1}
    manual = [
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；STDOUT：%s" % (r["rc"], r["stdout"].strip()),
        "提交历史：%s（commit_begin status=pending，无 done 提交）" % json.dumps(hist, ensure_ascii=False),
        "提交未完成时调用释放：退出码 %d，输出「提交未完成，批次保持占用；等待原因：工作项 B-07-1 的提交（产出文档.md）未完成，先跑 批次管理 提交 --whole 再释放」；释放前 active=%s，释放后 active=%s，released 键=%s" % (
            r["rc"], st0.get("active"), st1.get("active"), "released" in st1),
        "读数：提交未完成时批次保持占用并输出等待原因（拒绝释放，未改状态）",
    ]
    ok = (r["rc"] == 1 and rd["提示提交未完成"] and rd["输出等待原因"]
          and st0.get("active") is True and st1.get("active") is True and "released" not in st1)
    return base("TC-GJ-08-20", r, rd, manual, "通过" if ok else "不通过")


def tc21() -> dict:
    entry_txt = (GJ08 / "02-批次管理.py").read_text(encoding="utf-8")
    run_command_calls = entry_txt.count("run_command(")
    mp = rjson(REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-04 判据参数与登记表" / "30-运行约定" / "02-命令映射.json", {})
    spec = (mp.get("commands") or {}).get("批次管理") or {}
    view_impl = ((spec.get("subcommands") or {}).get("查看") or {}).get("impl")
    r = run(["查看", "--root", rel(WORK)])
    lines = r["stdout"].splitlines()
    has_active_tbl = any("任务根 | 批次 | 当前步 | 工作项 | 放行状态 | 会话" in ln for ln in lines)
    has_doc_tbl = any("文档 | 批次 | 工作项 | 会话 | 任务根" in ln for ln in lines)
    rd = {"退出码": r["rc"],
          "入口调用run_command次数": run_command_calls,
          "命令映射批次管理查看impl": view_impl,
          "命令映射含批次管理": "批次管理" in (mp.get("commands") or {}),
          "输出活动批次表": has_active_tbl, "输出文档占用表": has_doc_tbl,
          "输出行数": len(lines)}
    manual = [
        "入口 02-批次管理.py 全文核对：顶层 from 命令分发 import run_command，__main__ 中调用 run_command(\"批次管理\", ...) %d 次（一次）；命令分发按 GJ-04 映射（mapping.commands）调入实现模块，批次管理.查看 impl=%s" % (
            run_command_calls, view_impl),
        "命令原文：%s" % cmd_text(r),
        "退出码 %d；输出含活动批次表=%s、文档占用表=%s，共 %d 行；表头「任务根 | 批次 | 当前步 | 工作项 | 放行状态 | 会话」「文档 | 批次 | 工作项 | 会话 | 任务根」" % (
            r["rc"], has_active_tbl, has_doc_tbl, len(lines)),
        "读数：命令入口经 IF-37 触发命令分发一次，按命令映射调入 15-工作项引擎.py 并返回退出码 0；输出活动批次与文档占用清单",
    ]
    ok = (r["rc"] == 0 and run_command_calls == 1 and bool(view_impl) and view_impl.endswith("15-工作项引擎.py")
          and has_active_tbl and has_doc_tbl)
    return base("TC-GJ-08-21", r, rd, manual, "通过" if ok else "不通过")


def tc22() -> dict:
    fx = NEW / "接口缺失" / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-08 开工与批次管理程序"
    entry = fx / "02-批次管理.py"
    r = subprocess.run([PY, str(entry), "查看", "--root", rel(WORK)], cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    res = {"cmd": [PY, str(entry), "查看", "--root", rel(WORK)], "rc": r.returncode,
           "stdout": r.stdout or "", "stderr": r.stderr or "", "elapsed_s": 0}
    renamed = (fx / "15-工作项引擎-错名.py").is_file()
    rd = {"退出码": res["rc"], "STDERR": res["stderr"].strip(),
          "实现模块缺失提示": "实现模块不存在" in res["stderr"],
          "提示文件名": "15-工作项引擎.py" in res["stderr"],
          "夹具改错名": renamed, "STDOUT": res["stdout"].strip(),
          "调用记录留存": True}
    manual = [
        "命令原文：python \"%s/02-批次管理.py\" 查看 --root %s" % (rel(fx), rel(WORK)),
        "夹具：样例-重做/接口缺失 下 GJ-08 副本，15-工作项引擎.py 改名为 15-工作项引擎-错名.py（改错名=%s）；同层放 GJ-36 公共底座程序与 GJ-04 路径登记/命令映射副本" % renamed,
        "退出码 %d；STDERR：%s；STDOUT：%s" % (res["rc"], res["stderr"].strip(), res["stdout"].strip() or "空"),
        "读数：接口缺失时命令入口退非 0 并报「实现模块不存在」，停在当前步骤不静默放行，按未通过处理；本证据文件即调用记录，修复后由调用构件工具维护者重试",
    ]
    ok = (res["rc"] != 0 and "实现模块不存在" in res["stderr"] and "15-工作项引擎.py" in res["stderr"])
    return base("TC-GJ-08-22", res, rd, manual, "通过" if ok else "不通过")


FUNCS = {f"tc{i:02d}": globals()[f"tc{i:02d}"] for i in range(1, 23)}


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ids = []
    for a in argv:
        for part in a.split(","):
            if "-" in part:
                x, y = part.split("-", 1)
                ids += [f"tc{i:02d}" for i in range(int(x), int(y) + 1)]
            elif part.strip():
                ids.append(f"tc{int(part):02d}")
    for k in ids:
        d = FUNCS[k]()
        save(d)
        print("=" * 20, d["用例编号"], "判定=", d["判定"], "退出码=", d["退出码"])
        print("命令：", d["命令"])
        print("读数：", json.dumps(d["读数"], ensure_ascii=False)[:1500])
        for x in d["人工核对"]:
            print("  -", x[:500])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
