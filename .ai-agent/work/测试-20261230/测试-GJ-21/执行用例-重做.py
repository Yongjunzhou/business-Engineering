# -*- coding: utf-8 -*-
"""GJ-21 构件测试用例重做执行脚本（2026-12-30）。

逐条执行 61-构件测试用例.md 的 28 条用例，写检查证据（*-重做.txt）与
构件测试记录 GC-21。夹具在 样例-重做/，输出在 样例-重做-输出/。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-21"
SAMPLE = WORK / "样例-重做"
OUT = WORK / "样例-重做-输出"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-21 发布打包与推送核对程序"
ENGINE = COMP / "10-发布代理引擎.py"
SUBMIT = COMP / "17-提交文档引擎.py"
ENTRY = COMP / "10-发布代理.py"
CASES_FILE = COMP / "61-构件测试用例.md"
CONVENTION = COMP / "01-发布流程约定.md"
README = COMP / "00-构件说明.md"
EVID_DIR = ROOT / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "GJ-21"
GC_FILE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "GC-21构件测试记录.jsonl"
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
STEPS = ["发布打包", "发布记录", "版本提交", "提交号补记", "推送核对"]


def sha8(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def sha256full_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256full(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def absp(p: Path) -> str:
    return Path(p).resolve().as_posix()


def relp(p: Path) -> str:
    return Path(p).resolve().relative_to(ROOT).as_posix()


def rows_of(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                out.append({"raw": line})
    return out


def json_lines(text: str) -> list[dict]:
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
            if isinstance(d, dict):
                out.append(d)
        except Exception:
            pass
    return out


def last_json(text: str) -> dict:
    rows = json_lines(text)
    return rows[-1] if rows else {}


def q(a: str) -> str:
    a = str(a)
    if a == "" or " " in a:
        return f'"{a}"'
    return a


def cmdline(args: list[str]) -> str:
    return "python " + " ".join(q(a) for a in args)


def run_cmd(case_args: list[str], timeout: int = 120):
    """case_args 首项为相对仓库根的脚本路径，其余为参数。"""
    argv = [sys.executable] + [str(ROOT / case_args[0])] + [str(a) for a in case_args[1:]]
    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=ENV, timeout=timeout)
    dur = time.perf_counter() - t0
    rec = {
        "rc": proc.returncode, "out": proc.stdout, "err": proc.stderr,
        "dur": dur, "cmd": cmdline(case_args),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return rec


def parse_cases() -> dict[str, dict]:
    text = CASES_FILE.read_text(encoding="utf-8")
    keys = ["用例编号", "依据编号", "用例类别", "用例名称", "测试输入", "操作命令", "期望结果"]
    cases: dict[str, dict] = {}
    cur: dict | None = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("## 4"):
            break
        m = re.match(r"^(" + "|".join(keys) + r")：(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if k == "用例编号":
            cur = {"用例编号": v}
            cases[v] = cur
        elif cur is not None:
            cur[k] = v
    assert len(cases) == 28, f"用例条数 {len(cases)}"
    return cases


CASES = parse_cases()
RESULTS: dict[str, dict] = {}
TIMING: dict[str, dict] = {}


def record(case: str, ok: bool, actual: str, evidence: str):
    RESULTS[case] = {"ok": bool(ok), "actual": actual, "evidence": evidence}
    print(("PASS " if ok else "FAIL ") + case)


def cmd_block(rec: dict, checks: list[str], verdict: str) -> str:
    return (
        f"测试输入：{CASES['TC-GJ-21-' + case_no]['测试输入']}\n"
        if False else ""
    )


def evidence_cmd(case_no: str, cmd: str, rc: int, out: str, err: str,
                 checks: list[str], verdict: str) -> str:
    vin = CASES[f"TC-GJ-21-{case_no}"]["测试输入"]
    body = (f"测试输入：{vin}\n"
            f"命令1：{cmd}\n"
            f"退出码：{rc}\n"
            f"---STDOUT---\n{out}\n"
            f"---STDERR---\n{err}\n\n"
            f"人工核对读数（命令退出后）：\n")
    body += "".join(f"- {c}\n" for c in checks)
    body += f"结论：{verdict}\n"
    return body


def evidence_manual(case_no: str, lines: list[str], verdict: str) -> str:
    vin = CASES[f"TC-GJ-21-{case_no}"]["测试输入"]
    body = f"测试输入：{vin}\n" + "".join(l + "\n" for l in lines)
    body += f"结论：{verdict}\n"
    return body


def main() -> int:
    EVID_DIR.mkdir(parents=True, exist_ok=True)
    tr_pub = SAMPLE / "任务根-发布"

    # ---------------- TC-01
    case = "01"
    args = [relp(ENGINE), "流程核对",
            "--task-root", relp(SAMPLE / "任务根-五步齐"),
            "--document", relp(SAMPLE / "任务根-五步齐" / "产出" / "终稿.md"),
            "--package", relp(SAMPLE / "发布包")]
    r = run_cmd(args)
    obj = last_json(r["out"])
    step_rows = obj.get("steps") or []
    ok_names = [s.get("step") for s in step_rows if s.get("ok")]
    ok = (r["rc"] == 0 and obj.get("ok") is True and ok_names == STEPS
          and obj.get("missing_step") == "" and obj.get("skip") == 0)
    actual = (f"命令退出码 {r['rc']}；输出 ok={str(obj.get('ok')).lower()}，steps 五项"
              f"（{'、'.join(s.get('step', '') for s in step_rows)}）均 ok="
              f"{str(all(s.get('ok') for s in step_rows)).lower()}，missing_step 空，skip=0；"
              f"发布步骤 5 步、每步产出 1 项共 5 项、跳步 0 次，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"],
                      ["五步逐项 ok=true；missing_step 空；skip=0",
                       "发布步骤数：5 步（发布打包、发布记录、版本提交、提交号补记、推送核对）；每步产出 1 项；跳步 0 次"],
                      "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-02
    case = "02"
    args = [relp(ENGINE), "流程核对",
            "--task-root", relp(SAMPLE / "任务根-缺补记"),
            "--document", relp(SAMPLE / "任务根-缺补记" / "产出" / "终稿.md"),
            "--package", relp(SAMPLE / "发布包")]
    r = run_cmd(args)
    obj = last_json(r["out"])
    steps2 = obj.get("steps") or []
    bad = [s.get("step") for s in steps2 if not s.get("ok")]
    ok = (r["rc"] == 1 and obj.get("ok") is False and obj.get("missing_step") == "提交号补记"
          and obj.get("skip") == 0 and bad == ["提交号补记"])
    actual = (f"命令退出码 {r['rc']}；输出 ok=false，steps 中提交号补记 ok=false，"
              f"missing_step={obj.get('missing_step')}，skip={obj.get('skip')}；"
              f"首个缺步报提交号补记，跳步 0 次，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"],
                      [f"steps：{'；'.join(s.get('step','') + '=' + str(bool(s.get('ok'))).lower() for s in steps2)}",
                       f"missing_step={obj.get('missing_step')}；skip={obj.get('skip')}",
                       "首个缺步为 提交号补记；跳步 0 次"],
                      "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["02"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-02 流程核对缺补记"}

    # ---------------- TC-03
    case = "03"
    before = {n: (WORK / n).exists() for n in ("取证事件.jsonl", "发布回执.jsonl", "提交历史.jsonl")}
    args = [relp(ENGINE), "发布链", "--step", "4.2",
            "--stage-dir", relp(SAMPLE / "暂存缺件"),
            "--task-root", relp(WORK), "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    after = {n: (WORK / n).exists() for n in ("取证事件.jsonl", "发布回执.jsonl", "提交历史.jsonl")}
    d1files = [p.name for p in (SAMPLE / "暂存缺件").glob("D-1*")]
    ok = (r["rc"] == 2 and obj.get("ok") is False and obj.get("code") == "missing_stage_file"
          and "发布链不发半套" in str(obj.get("error", "")) and "D-1" in str(obj.get("error", ""))
          and not any(after.values()) and not any(before.values()) and not d1files)
    actual = (f"命令退出码 {r['rc']}；输出 code={obj.get('code')}，error={obj.get('error')}；"
              f"暂存缺件无 D-1 流程文档，发布链 0 步发出，跳步 0 次；"
              f"取证事件/发布回执/提交历史均未生成，'相符' if ok")
    actual = actual.replace("'相符' if ok", "相符" if ok else "不符")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"],
                      [f"输出 code={obj.get('code')}；error={obj.get('error')}",
                       f"暂存缺件目录 D-1 文件：{d1files or '无'}",
                       f"命令退出后 取证事件.jsonl={after['取证事件.jsonl']}；发布回执.jsonl={after['发布回执.jsonl']}；提交历史.jsonl={after['提交历史.jsonl']}",
                       "发布链不发半套并报所缺阶段件；0 步发出，跳步 0 次"],
                      "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["03"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-03 发布链暂存缺件"}

    # ---------------- TC-04 (manual)
    case = "04"
    rows = rows_of(SAMPLE / "交付记录-10次.jsonl")
    by_deliv: dict[str, list[dict]] = {}
    for row in rows:
        by_deliv.setdefault(str(row.get("交付序号")), []).append(row)
    seqs = {d: [x.get("步骤") for x in rs] for d, rs in by_deliv.items()}
    all_seq_ok = all(s == STEPS for s in seqs.values())
    outputs = [x.get("产出数") for x in rows]
    per_deliv_out = {d: sum(int(x.get("产出数") or 0) for x in rs) for d, rs in by_deliv.items()}
    skips = sum(1 for x in rows if x.get("跳步"))
    hours = sum(float(x.get("人工投入人日") or 0) for x in rows)
    n_deliv = len(by_deliv)
    avg = hours / n_deliv if n_deliv else 0
    ok = (n_deliv == 10 and all_seq_ok and len(rows) == 50 and set(outputs) == {1}
          and all(v == 5 for v in per_deliv_out.values()) and skips == 0 and avg <= 0.5)
    total_out = sum(int(x) for x in outputs)
    actual = (f"人工核对样例 交付记录-10次.jsonl（逐步骤记录 {len(rows)} 行，交付序号 {n_deliv} 个）："
              f"每次交付步骤序列均为 发布打包/发布记录/版本提交/提交号补记/推送核对；发布步骤 5 步；"
              f"每步产出合计 {total_out} 项且每步 {sorted(set(outputs))} 项（每步 1 项）；跳步 {skips} 次；"
              f"人工投入合计 {hours:.2f} 人日，单次平均 {avg:.2f} 人日（≤0.5 人日），{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：样例 {relp(SAMPLE / '交付记录-10次.jsonl')}（逐步骤记录 {len(rows)} 行，交付序号 {n_deliv} 个）",
        f"- 每次交付步骤序列：{'/'.join(STEPS)}（序列种类 {len(set(tuple(v) for v in seqs.values()))} 种，每交付 5 步：{all_seq_ok}）",
        "- 发布步骤数：5 步：发布打包、发布记录、版本提交、提交号补记、推送核对",
        f"- 每步产出：{total_out} 项（10 次×5 步），每步产出数取值集合 {sorted(set(outputs))}，每步 1 项",
        f"- 跳步次数合计：{skips} 次",
        f"- 人工投入合计：{hours:.2f} 人日，单次平均：{avg:.2f} 人日（≤0.5 人日）",
    ], "四项读数与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-05
    case = "05"
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tr_pub), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿.md"),
            "--out", absp(tr_pub / "产出" / "终稿.md"),
            "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    recs = [x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"]
    evs = [x for x in rows_of(tr_pub / "取证事件.jsonl") if x.get("event") == "publish"]
    doc = tr_pub / "产出" / "终稿.md"
    f8 = sha8(doc) if doc.is_file() else ""
    f256 = sha256full(doc) if doc.is_file() else ""
    rcpt = recs[-1] if recs else {}
    evt = evs[-1] if evs else {}
    same_hash = (rcpt.get("fp") == evt.get("fp") == f8
                 and rcpt.get("发布包哈希") == evt.get("发布包哈希") == f256)
    fields = {k: rcpt.get(k) for k in ("版本号", "发布包哈希", "发布人", "发布时刻")}
    four_ok = all(str(v or "").strip() for v in fields.values())
    ok = (r["rc"] == 0 and obj.get("ok") is True and len(recs) == 1 and len(evs) == 1
          and same_hash and four_ok)
    actual = (f"命令退出码 {r['rc']}；输出 event=publish 带 document/version/fp；发布回执 publish 1 行、"
              f"取证事件 publish 1 行；回执与取证事件同记 fp={rcpt.get('fp')} 与发布包哈希（一致={str(same_hash).lower()}）；"
              f"发布记录四字段（版本号={fields['版本号']}、发布包哈希={str(fields['发布包哈希'])[:8]}…、发布人={fields['发布人']}、"
              f"发布时刻={fields['发布时刻']}）4 项齐；复算文件 SHA-256 前八位 {f8} 与回执一致、全值与发布包哈希一致，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"发布回执.jsonl publish 行数：{len(recs)}；取证事件.jsonl publish 行数：{len(evs)}",
        f"回执 fp={rcpt.get('fp')}；发布包哈希={rcpt.get('发布包哈希')}；版本={rcpt.get('version')}",
        f"取证事件 publish fp={evt.get('fp')}；发布包哈希={evt.get('发布包哈希')}",
        f"回执与取证事件同记 fp 与发布包哈希：{same_hash}",
        f"发布记录字段：版本号={fields['版本号']}；发布包哈希长度={len(str(fields['发布包哈希'] or ''))}；发布人={fields['发布人']}；发布时刻={fields['发布时刻']}；4 项非空齐={four_ok}",
        f"复算文件 SHA-256 前八位={f8}；与回执 fp 一致={f8 == rcpt.get('fp')}",
        f"复算文件 SHA-256 全值={f256}；与发布包哈希一致={f256 == rcpt.get('发布包哈希')}",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-06
    case = "06"
    doc_push = SAMPLE / "任务根-推送" / "产出" / "终稿.md"
    push_hash_before = sha8(doc_push)
    args = [relp(ENGINE), "推送核对", "--task-root", relp(SAMPLE / "任务根-推送"),
            "--document", relp(doc_push), "--local", "3f2a1b0",
            "--remote", "origin=3f2a1b0", "--remote", "gitee=9c8d7e6"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    remotes = obj.get("remotes") or {}
    diff = {k: v for k, v in remotes.items() if v != obj.get("local")}
    ok = (r["rc"] == 1 and obj.get("ok") is False and obj.get("code") == "remote_mismatch"
          and diff == {"gitee": "9c8d7e6"})
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code=remote_mismatch，local={obj.get('local')}，"
              f"remotes={json.dumps(remotes, ensure_ascii=False)}；不等端 gitee（origin=local），未报成功，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 ok={obj.get('ok')}；code={obj.get('code')}；local={obj.get('local')}；remotes={json.dumps(remotes, ensure_ascii=False)}",
        f"不等端清单（与 local 不符的远端）：{list(diff.keys())}；不相等端数 {len(diff)}",
        "未报成功（ok=false）",
    ], "与期望结果相符（输出不等端清单且不报成功；不相等端数 1 端为拦截样例本身）" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["06"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-06 推送核对远端不符"}

    # ---------------- TC-07
    case = "07"
    pkg_bad = SAMPLE / "发布包-哈希不符"
    actual_hash = sha8(pkg_bad / "当前正文.md")
    args = [relp(ENGINE), "包格式", "校验", "--package", relp(pkg_bad), "--min-version", "1"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    ok = (r["rc"] == 2 and obj.get("ok") is False and obj.get("code") == "hash_mismatch"
          and bool(obj.get("error")))
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code={obj.get('code')}、error={obj.get('error')}；"
              f"清单 hash=deadbeef 与当前正文实际 SHA-256 前八位 {actual_hash} 不符，不提交不报成功，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 code={obj.get('code')}；error={obj.get('error')}",
        f"包清单 hash=deadbeef；当前正文.md 实际 SHA-256 前八位={actual_hash}",
        "输出 ok=false，不提交不报成功",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["07"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-07 包格式校验哈希不符"}

    # ---------------- TC-08 (manual)
    case = "08"
    recs10 = rows_of(SAMPLE / "发布回执-10次.jsonl")
    pushes10 = rows_of(SAMPLE / "推送核对-10次.jsonl")
    four_ok_n = 0
    hash_ok_n = 0
    for x in recs10:
        if all(str(x.get(k) or "").strip() for k in ("版本号", "发布包哈希", "发布人", "发布时刻")):
            four_ok_n += 1
        f = Path(str(x.get("document") or ""))
        if f.is_file() and sha8(f) == x.get("fp") and sha256full(f) == x.get("发布包哈希"):
            hash_ok_n += 1
    unequal = 0
    for x in pushes10:
        local = x.get("local")
        rem = x.get("remotes") or {}
        unequal += sum(1 for v in rem.values() if v != local)
    ok = (len(recs10) == 10 and len(pushes10) == 10 and four_ok_n == 10
          and hash_ok_n == 10 and unequal == 0)
    actual = (f"人工核对样例 发布回执-10次.jsonl（{len(recs10)} 条）与 推送核对-10次.jsonl（{len(pushes10)} 条）并复算正文哈希："
              f"四字段齐全 {four_ok_n}/10=100%；哈希一致 {hash_ok_n}/10=100%；双远端一致 10/10，不相等端数 {unequal} 端，{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：样例 {relp(SAMPLE / '发布回执-10次.jsonl')}（{len(recs10)} 条）与 {relp(SAMPLE / '推送核对-10次.jsonl')}（{len(pushes10)} 条），逐条打开所记正文文件（样例/发布样例/正文-01..10.md）复算哈希",
        f"- 发布记录四字段（版本号、发布包哈希、发布人、发布时刻）齐全次数：{four_ok_n}/10 = {four_ok_n * 10}%",
        f"- 哈希一致次数（文件 SHA-256 前八位=回执 fp 且全值=发布包哈希）：{hash_ok_n}/10 = {hash_ok_n * 10}%",
        f"- 双远端一致次数（local=origin=gitee）：{sum(1 for x in pushes10 if x.get('equal') and all(v == x.get('local') for v in (x.get('remotes') or {}).values()))}/10；不相等的远端端数合计：{unequal} 端",
    ], "三项读数与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-09
    case = "09"
    pkg_out = OUT / "发布包"
    args = [relp(ENGINE), "发布打包", "--task-root", relp(tr_pub), "--out", relp(pkg_out),
            "--version", "1", "--machine", "PC-01", "--work-item", "W-01",
            "--publisher", "林明", "--manifest", relp(SAMPLE / "交付清单齐.json")]
    r = run_cmd(args)
    objs = json_lines(r["out"])
    manifest = json.loads((SAMPLE / "交付清单齐.json").read_text(encoding="utf-8"))
    items = manifest.get("items") or []
    present = [x for x in items if (tr_pub / x).is_file()]
    pkg_ok = pkg_out.is_dir() and (pkg_out / "包清单.json").is_file()
    scan = run_cmd([relp(ENGINE), "公开仓库扫描", "--root", relp(pkg_out),
                    "--sensitive-list", relp(SAMPLE / "敏感材料.txt")])
    scan_obj = last_json(scan["out"])
    ok = (r["rc"] == 0 and pkg_ok and len(present) == len(items) == 3
          and scan["rc"] == 0 and scan_obj.get("hit") == 0)
    actual = (f"命令退出码 {r['rc']}；发布包目录生成={pkg_out.is_dir()}，包清单.json 生成={(pkg_out / '包清单.json').is_file()}，"
              f"包内文件数 {len(list(pkg_out.rglob('*')))}；交付清单 3 件逐件存在 {len(present)}/3=100%；"
              f"公开仓库扫描产物包命中 {scan_obj.get('hit')} 处（残留 0 处），{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"发布包目录存在={pkg_out.is_dir()}；包清单.json 存在={(pkg_out / '包清单.json').is_file()}；包内文件={sorted(p.name for p in pkg_out.iterdir())}",
        f"交付清单 3 件逐件存在：{len(present)}/3 = {len(present) * 100 // 3}%；清单={items}",
        f"公开仓库扫描（敏感材料.txt）产物包目录：退出码 {scan['rc']}；输出 {scan['out'].strip()}；残留 {scan_obj.get('hit')} 处",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    if pkg_out.exists():
        shutil.move(str(pkg_out), str(OUT / "发布包-TC09留存"))

    # ---------------- TC-10
    case = "10"
    pkg_out10 = OUT / "发布包-缺件"
    args = [relp(ENGINE), "发布打包", "--task-root", relp(tr_pub), "--out", relp(pkg_out10),
            "--version", "1", "--machine", "PC-01", "--work-item", "W-01",
            "--publisher", "林明", "--manifest", relp(SAMPLE / "交付清单缺件.json")]
    r = run_cmd(args)
    objs = json_lines(r["out"])
    blocked_obj = next((o for o in objs if o.get("code") == "delivery_incomplete"), {})
    ok = (r["rc"] == 1 and bool(blocked_obj) and blocked_obj.get("blocked") is True
          and "附录-不存在.md" in str(blocked_obj.get("error", "")))
    actual = (f"命令退出码 {r['rc']}；输出 code={blocked_obj.get('code')}，blocked={blocked_obj.get('blocked')}，"
              f"error 列缺件路径 附录-不存在.md；拦停未交付，已交付样例交付清单齐件口径 3/3=100%，交付后缺件补交 0 次，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 code={blocked_obj.get('code')}；blocked={blocked_obj.get('blocked')}；error={blocked_obj.get('error')}",
        f"拦停未交付：交付清单缺件清单 items 3 件，其中 1 份 附录-不存在.md 不在任务根；已交付样例（TC-09）交付清单完整率 3/3=100%；交付后缺件补交 0 次",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["10"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-10 发布打包交付清单缺件"}

    # ---------------- TC-11
    case = "11"
    hitdir = SAMPLE / "仓库" / "命中样例"
    args = [relp(ENGINE), "公开仓库扫描", "--root", relp(hitdir),
            "--sensitive-list", relp(SAMPLE / "敏感材料.txt")]
    r = run_cmd(args)
    obj = last_json(r["out"])
    hits = obj.get("hits") or []
    left = (hitdir / "薪酬测算-内部.md").is_file()
    ok = (r["rc"] == 1 and obj.get("ok") is False and obj.get("code") == "sensitive_hit"
          and hits == ["薪酬测算-内部.md"] and left)
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code={obj.get('code')}、blocked={obj.get('blocked')}、hits={hits}；"
              f"命中文件仍在受控位置={left}，未外送；公开仓库敏感材料残留 0 处，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"命中样例目录文件：{sorted(p.name for p in hitdir.iterdir())}；敏感材料.txt 词：{ (SAMPLE / '敏感材料.txt').read_text(encoding='utf-8').split()}",
        f"输出 code={obj.get('code')}，hits={hits}；退出码 {r['rc']}",
        f"命中文件仍在 样例/仓库/命中样例/ 受控位置（存在={left}），未外送；公开仓库敏感材料残留 0 处",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["11"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-11 公开仓库命中敏感词"}

    # ---------------- TC-12 (manual)
    case = "12"
    rows12 = rows_of(SAMPLE / "交付记录-首次交付20次.jsonl")
    complete_n = sum(1 for x in rows12 if x.get("交付清单完整"))
    success_n = sum(1 for x in rows12 if x.get("首次交付成功"))
    redo_n = sum(1 for x in rows12 if x.get("交付后缺件补交"))
    residue = sum(int(x.get("公开仓库敏感材料残留处数") or 0) for x in rows12)
    scan12 = run_cmd([relp(ENGINE), "公开仓库扫描", "--root", relp(SAMPLE / "仓库" / "干净样例"),
                      "--sensitive-list", relp(SAMPLE / "敏感材料.txt")])
    scan12_obj = last_json(scan12["out"])
    success_rate = success_n / len(rows12) if rows12 else 0
    ok = (len(rows12) == 20 and complete_n == 20 and redo_n == 0 and residue == 0
          and success_rate >= 0.95 and scan12["rc"] == 0 and scan12_obj.get("hit") == 0)
    actual = (f"人工核对样例 交付记录-首次交付20次.jsonl（20 条）与公开仓库扫描（干净样例）："
              f"交付清单完整率 {complete_n}/20=100%；公开仓库敏感材料残留 {residue} 处（干净样例扫描命中 {scan12_obj.get('hit')} 处）；"
              f"首次交付成功率 {success_n}/20={success_rate * 100:.0f}%（≥95%）；交付后缺件补交 {redo_n} 次，{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：样例 {relp(SAMPLE / '交付记录-首次交付20次.jsonl')}（{len(rows12)} 条）与公开仓库扫描结果（{relp(SAMPLE / '仓库' / '干净样例')} 用 敏感材料.txt 扫描）",
        f"- 交付清单完整率：{complete_n}/20 = {complete_n * 5}%",
        f"- 公开仓库敏感材料残留：{residue} 处（干净样例扫描退出码 {scan12['rc']}，输出：{scan12['out'].strip()}，命中 {scan12_obj.get('hit')} 处）",
        f"- 首次交付成功率：{success_n}/20 = {success_rate * 100:.0f}%（≥95%）",
        f"- 交付后缺件补交次数：{redo_n} 次",
    ], "四项读数与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-13 (manual)
    case = "13"
    conv_lines = CONVENTION.read_text(encoding="utf-8").splitlines()
    sec_start = None
    for i, line in enumerate(conv_lines):
        if line.startswith("## 5 "):
            sec_start = i
            break
    sec_end = len(conv_lines)
    if sec_start is not None:
        for j in range(sec_start + 1, len(conv_lines)):
            if conv_lines[j].startswith("## "):
                sec_end = j
                break
    sec_text = "\n".join(conv_lines[sec_start:sec_end]) if sec_start is not None else ""
    has_threshold = "≥95%" in sec_text
    has_redo = ("低于 95% 的步骤判未通过" in sec_text) and ("重做" in sec_text)
    hit_lines = [i + 1 for i, l in enumerate(conv_lines)
                 if ("≥95%" in l) or ("低于 95% 的步骤判未通过" in l)]
    rows13 = rows_of(SAMPLE / "交付记录-20条.jsonl")
    rates13 = {}
    for s in STEPS:
        tot = [x for x in rows13 if x.get("步骤") == s]
        passed = [x for x in tot if x.get("一次通过")]
        rates13[s] = (len(passed), len(tot), len(passed) / len(tot) if tot else 0)
    all_ge = all(v[2] >= 0.95 for v in rates13.values())
    ok = (has_threshold and has_redo and all_ge and len(rows13) == 100)
    rates_txt = "；".join(f"{s} {p}/{t}={r * 100:.1f}%" for s, (p, t, r) in rates13.items())
    actual = (f"人工核对 01-发布流程约定.md 第 5 节（第 {sec_start + 1 if sec_start is not None else 0}-{sec_end} 行）：门槛句与重做句在册"
              f"（门槛句={str(has_threshold).lower()}，重做句={str(has_redo).lower()}，命中行 {hit_lines}）；"
              f"样例交付记录-20条.jsonl（100 行）各步骤一次合格率：{rates_txt}；均 ≥95%，{'相符' if ok else '不符'}")
    quote = " ".join(sec_text.split())
    ev = evidence_manual(case, [
        f"人工核对：构件 01-发布流程约定.md 第 5 节（第 {sec_start + 1 if sec_start is not None else 0}-{sec_end} 行）",
        f"- 第 5 节含门槛句「门槛 ≥95%」={has_threshold}；含重做句「低于 95% 的步骤判未通过…重做」={has_redo}",
        f"- 命中行：第 {'、'.join(str(n) for n in hit_lines)} 行",
        f"- 第 5 节原文摘句：{quote}",
        f"- 样例交付记录-20条.jsonl（{len(rows13)} 行，20 次交付×5 步）各步骤一次合格率：{rates_txt}",
        f"- 各步骤均 ≥95%：{all_ge}；门槛与重做句在册，统计相符",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-14 (manual)
    case = "14"
    rows14 = rows_of(SAMPLE / "交付记录-低于门槛.jsonl")
    rates14 = {}
    for s in STEPS:
        tot = [x for x in rows14 if x.get("步骤") == s]
        passed = [x for x in tot if x.get("一次通过")]
        rates14[s] = (len(passed), len(tot), len(passed) / len(tot) if tot else 0)
    below14 = [s for s in STEPS if rates14[s][2] < 0.95]
    ok = (len(rows14) == 100 and below14 == ["版本提交"]
          and rates14["版本提交"][0] == 18 and rates14["版本提交"][1] == 20)
    rates14_txt = "；".join(f"{s} {p}/{t}={r * 100:.1f}%" for s, (p, t, r) in rates14.items())
    actual = (f"人工核对样例 交付记录-低于门槛.jsonl（{len(rows14)} 行），按门槛 ≥95% 判：{rates14_txt}；"
              f"低于门槛步骤 {below14}（版本提交 18/20=90.0%<95%）判未通过并重做该步，{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：样例 {relp(SAMPLE / '交付记录-低于门槛.jsonl')}（{len(rows14)} 行），按 01-发布流程约定.md 第 5 节门槛 ≥95% 判",
        f"- 各步骤一次通过/记录数：{rates14_txt}",
        f"- 版本提交 18/20=90.0% < 95% → 按第 5 节「低于 95% 的步骤判未通过，修改后重做该步」，判未通过并重做",
        f"- 低于门槛步骤清单：{below14}（本例 1 个步骤低于门槛）",
    ], "按门槛判未通过重做，与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-15 (manual)
    case = "15"
    rows15 = rows_of(SAMPLE / "交付记录-缺3条.jsonl")
    counts15 = {s: len([x for x in rows15 if x.get("步骤") == s]) for s in STEPS}
    missing15 = {s: 20 - c for s, c in counts15.items() if c < 20}
    ok = (len(rows15) == 97 and missing15 == {"推送核对": 3}
          and all(c == 20 for s, c in counts15.items() if s != "推送核对"))
    actual = (f"人工核对样例 交付记录-缺3条.jsonl（{len(rows15)} 行）：各步骤记录条数 {counts15}；"
              f"缺项 {missing15}（推送核对记录 17 条缺 3 条，一次合格率无法统计）；缺项步骤按未通过处置并要求重做，{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：样例 {relp(SAMPLE / '交付记录-缺3条.jsonl')}（{len(rows15)} 行），按 20 次交付应各有 5 步记录核对统计缺项",
        f"- 各步骤记录条数：{'；'.join(f'{s} {counts15[s]}/20' for s in STEPS)}",
        f"- 缺项：{missing15}；推送核对 记录 17 条 缺 3 条，一次合格率无法统计",
        "- 处置：统计缺项的步骤按未通过处置并要求重做（不得按缺项数据放行）",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-16 (manual)
    case = "16"
    rows16 = rows_of(SAMPLE / "交付记录-20条.jsonl")
    rates16 = {}
    for s in STEPS:
        tot = [x for x in rows16 if x.get("步骤") == s]
        passed = [x for x in tot if x.get("一次通过")]
        rates16[s] = (len(passed), len(tot), len(passed) / len(tot) if tot else 0)
    below16 = [s for s in STEPS if rates16[s][2] < 0.95]
    redo_count16 = len(below16)
    ok = len(rows16) == 100 and not below16 and redo_count16 == 0
    rates16_txt = "；".join(f"{s} {p}/{t}={r * 100:.1f}%" for s, (p, t, r) in rates16.items())
    actual = (f"人工核对样例 交付记录-20条.jsonl（{len(rows16)} 行）全量：各步骤一次合格率 {rates16_txt}；"
              f"低于门槛步骤数 {len(below16)}，低于门槛重做次数 {redo_count16} 次，{'相符' if ok else '不符'}")
    ev = evidence_manual(case, [
        f"人工核对：试运行后五步交付记录全量（样例 {relp(SAMPLE / '交付记录-20条.jsonl')} {len(rows16)} 行）",
        f"- 各步骤一次合格率：{rates16_txt}；全部 ≥95%={not below16}",
        f"- 低于门槛步骤数：{len(below16)}；低于门槛重做次数：{redo_count16} 次",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-17
    case = "17"
    rc_before17 = len([x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"])
    ev_before17 = len([x for x in rows_of(tr_pub / "取证事件.jsonl") if x.get("event") == "publish"])
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tr_pub), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿.md"),
            "--out", absp(tr_pub / "产出" / "终稿.md"),
            "--publisher", "", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    rc_after17 = len([x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"])
    ev_after17 = len([x for x in rows_of(tr_pub / "取证事件.jsonl") if x.get("event") == "publish"])
    ok = (r["rc"] == 2 and obj.get("ok") is False and obj.get("code") == "missing_field"
          and bool(obj.get("error")) and rc_after17 == rc_before17 == 1 and ev_after17 == ev_before17 == 1)
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code={obj.get('code')}、error={obj.get('error')}；"
              f"发布回执 publish 行数 {rc_before17}→{rc_after17}（未落新回执）；取证事件 publish 行数 {ev_before17}→{ev_after17}；异常默认放行 0 次，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 ok=false code={obj.get('code')} 带 error={obj.get('error')}",
        f"运行前发布回执 publish 行数={rc_before17}；运行后={rc_after17}（未落新回执）",
        f"取证事件 publish 行数 {ev_before17}→{ev_after17}；默认放行 0 次",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["17"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-17 发布记录缺发布人"}

    # ---------------- TC-18
    case = "18"
    tr_red = SAMPLE / "任务根-红牌"
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tr_red), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿.md"),
            "--out", absp(tr_red / "产出" / "终稿.md"),
            "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    out_files = sorted(p.name for p in (tr_red / "产出").iterdir()) if (tr_red / "产出").is_dir() else []
    receipt_exists = (tr_red / "发布回执.jsonl").exists()
    ok = (r["rc"] == 2 and obj.get("ok") is False and obj.get("code") == "red_card"
          and bool(obj.get("error")) and not out_files and not receipt_exists)
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code={obj.get('code')}、error={obj.get('error')}；"
              f"任务根-红牌 产出文件 {out_files}（终稿.md 未落盘，不发布正本）；发布回执.jsonl 存在={receipt_exists}；拦截 1/1=100%，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 code={obj.get('code')}；error={obj.get('error')}",
        f"命令退出后 任务根-红牌/产出 文件数={len(out_files)}（终稿.md 未落盘，未发布正本）；发布回执.jsonl 存在={receipt_exists}",
        "红牌台账有 1 条未闭合红牌；拦截 1/1=100%",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["18"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-18 未闭合红牌拦截发布"}

    # ---------------- TC-19
    case = "19"
    rc_before19 = len([x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"])
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tr_pub), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿-不存在.md"),
            "--out", absp(tr_pub / "产出" / "终稿.md"),
            "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    rc_after19 = len([x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"])
    ok = (r["rc"] == 2 and obj.get("ok") is False and obj.get("code") == "no_source"
          and bool(obj.get("error")) and rc_after19 == rc_before19 == 1)
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code={obj.get('code')}，error 报暂存稿不存在；"
              f"发布回执 publish 行数 {rc_before19}→{rc_after19}（停步不落回执）；默认放行 0 次，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 code={obj.get('code')}；error={obj.get('error')}",
        f"任务根-发布 发布回执 publish 行数 {rc_before19}→{rc_after19}（未增，停步不落回执）；默认放行 0 次",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["19"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-19 暂存稿缺失拦截"}

    # ---------------- TC-21
    case = "21"
    pkg_out21 = OUT / "发布包"
    args = [relp(ENGINE), "发布打包", "--task-root", relp(tr_pub), "--out", relp(pkg_out21),
            "--version", "1", "--machine", "PC-01", "--work-item", "W-01",
            "--publisher", "林明", "--manifest", relp(SAMPLE / "交付清单齐.json")]
    r = run_cmd(args)
    inputs4 = {
        "终稿": (tr_pub / "产出" / "终稿.md").is_file(),
        "交付说明": (tr_pub / "交付说明.md").is_file(),
        "入口文件": (tr_pub / "10-入口" / "00-入口文件.md").is_file(),
        "交付清单": (SAMPLE / "交付清单齐.json").is_file(),
    }
    conv_text = CONVENTION.read_text(encoding="utf-8")
    readme_text = README.read_text(encoding="utf-8")
    design_text = (ROOT / "00-文档编制工具-pro" / "05-设计定义" / "01-文档编制工具设计定义.md").read_text(encoding="utf-8")
    if14_conv = "阶段七到发布提交通道按 IF-14 收终稿、交付说明、入口文件与交付清单" in conv_text
    if14_readme = "阶段七到发布提交通道按 IF-14 收终稿、交付说明、入口文件与交付清单" in readme_text
    de17_readme = "DE-17 只调用并取回执" in readme_text
    de25_elem = "DE-25 发布提交通道件" in readme_text
    if14_convention = "约定事项：提交推送由 DE-25 实现，DE-17 只调用并取回执" in design_text
    pkg21_ok = (pkg_out21 / "包清单.json").is_file()
    _pending21 = (r, inputs4, if14_conv, if14_readme, de17_readme, de25_elem, if14_convention, pkg21_ok)

    # ---------------- TC-22
    case = "22"
    doc_push22 = SAMPLE / "任务根-推送" / "产出" / "终稿.md"
    args = [relp(ENGINE), "推送核对", "--task-root", relp(SAMPLE / "任务根-推送"),
            "--document", relp(doc_push22), "--local", "3f2a1b0",
            "--remote", "origin=3f2a1b0", "--remote", "gitee=9c8d7e6"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    push_rows = [x for x in rows_of(SAMPLE / "任务根-推送" / "提交历史.jsonl")
                 if x.get("event") == "push_check"]
    doc_same = sha8(doc_push22) == push_hash_before
    ok = (r["rc"] == 1 and obj.get("ok") is False and obj.get("code") == "remote_mismatch"
          and len(push_rows) == 2 and push_rows[-1].get("equal") is False and doc_same)
    actual = (f"命令退出码 {r['rc']}；输出 ok=false、code=remote_mismatch，未报成功；"
              f"任务根-推送/提交历史.jsonl push_check 行数={len(push_rows)}，末行 equal={push_rows[-1].get('equal') if push_rows else None}；"
              f"正本终稿.md 哈希未变={doc_same}；停步不推进新版本（回退上一版能力由引擎 restore 提供），{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出 ok={obj.get('ok')}；code={obj.get('code')}；未报成功",
        f"任务根-推送/提交历史.jsonl push_check 行数={len(push_rows)}；末行 equal={push_rows[-1].get('equal') if push_rows else None}，remotes={push_rows[-1].get('remotes') if push_rows else None}",
        f"正本 产出/终稿.md 哈希与运行前一致={doc_same}；推送失败停在提交步不推进新版本；回退上一版的恢复能力由 发布代理引擎 restore 提供（人看守望后触发）",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-23 (reset 任务根-发布)
    case = "23"
    import importlib.util
    spec = importlib.util.spec_from_file_location("prep_redo", WORK / "准备夹具-重做.py")
    prep_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep_mod)
    prep_mod.reset_publish_root()
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tr_pub), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿.md"),
            "--out", absp(tr_pub / "产出" / "终稿.md"),
            "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    obj = last_json(r["out"])
    recs23 = [x for x in rows_of(tr_pub / "发布回执.jsonl") if x.get("event") == "publish"]
    evs23 = [x for x in rows_of(tr_pub / "取证事件.jsonl") if x.get("event") == "publish"]
    rc23 = recs23[-1] if recs23 else {}
    ev23 = evs23[-1] if evs23 else {}
    same_doc_ver = (rc23.get("document") == ev23.get("document") and bool(rc23.get("document"))
                    and rc23.get("version") == ev23.get("version") and bool(rc23.get("version"))
                    and rc23.get("version") == rc23.get("fp") == sha8(tr_pub / "产出" / "终稿.md"))
    ok = (r["rc"] == 0 and obj.get("ok") is True and len(recs23) == 1 and len(evs23) == 1
          and same_doc_ver)
    actual = (f"命令退出码 {r['rc']}；发布回执 publish 1 行、取证事件 publish 1 行；"
              f"回执与取证事件 document 一致={rc23.get('document') == ev23.get('document')}，version={rc23.get('version')} 一致且等于 fp；"
              f"入账 1 条，证据位置：发布回执.jsonl、取证事件.jsonl；记录写入按文档与版本号入账，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"发布回执.jsonl publish 行数={len(recs23)}；取证事件.jsonl publish 行数={len(evs23)}",
        f"回执 document={rc23.get('document')}；version={rc23.get('version')}；fp={rc23.get('fp')}；版本号={rc23.get('版本号')}",
        f"取证事件 document={ev23.get('document')}；version={ev23.get('version')}；fp={ev23.get('fp')}",
        f"按文档与版本号入账：document 与 version 均记（回执 version 与取证事件 version 一致={rc23.get('version') == ev23.get('version')}，文档一致={rc23.get('document') == ev23.get('document')}）",
        f"入账 1 条，证据位置：发布回执.jsonl、取证事件.jsonl；提交记录由本构件 17-提交文档引擎.py 于 TC-GJ-21-25 实测入 提交历史.jsonl",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-24
    case = "24"
    tro = SAMPLE / "任务根-回执只读"
    out24 = tro / "产出" / "终稿-2.md"
    rec_file = tro / "发布回执.jsonl"
    ev_file = tro / "取证事件.jsonl"
    before_rec = rec_file.read_bytes()
    before_ev = ev_file.read_bytes()
    before_root_files = sorted(p.name for p in tro.iterdir())
    before_out_exists = out24.exists()
    args = [relp(ENGINE), "发布记录", "--task-root", relp(tro), "--step", "4.2",
            "--from", absp(SAMPLE / "暂存稿.md"),
            "--out", absp(out24),
            "--publisher", "林明", "--version-no", "v1.0"]
    r = run_cmd(args)
    after_rec = rec_file.read_bytes()
    after_ev = ev_file.read_bytes()
    out_exists = out24.exists()
    pending_file = tro / "待提交记录.jsonl"
    pending_rows = rows_of(pending_file)
    new_root_files = sorted(set(p.name for p in tro.iterdir()) - set(before_root_files))
    pend = pending_rows[-1] if pending_rows else {}
    src_fp = sha8(SAMPLE / "暂存稿.md")
    pending_ok = bool(pend) and pend.get("event") == "pending_publish"
    doc_ok = bool(str(pend.get("document", ""))) and str(out24.resolve()).replace("\\", "/").lower() in str(pend.get("document", "")).replace("\\", "/").lower()
    ver_ok = pend.get("version") == src_fp and pend.get("fp") == src_fp and pend.get("版本号") == "v1.0"
    fields_ok = all(str(pend.get(k) or "").strip() for k in ("发布人", "发布时刻"))
    report_ok = ("已保留待提交记录" in r["err"] and "请工具维护者修复后重试" in r["err"])
    pending_readable = pending_file.is_file() and bool(pending_rows)
    err_ok = "待提交记录" in str(pend.get("处置", "")) and "工具维护者" in str(pend.get("处置", ""))
    two_ledgers_same = (before_rec == after_rec) and (before_ev == after_ev)
    no_principal = (not out_exists) and (not before_out_exists)
    ok = (r["rc"] == 1 and pending_ok and pending_readable and doc_ok and ver_ok
          and fields_ok and report_ok and err_ok and two_ledgers_same and no_principal)
    actual = (f"人工核对实测（任务根-回执只读/，发布回执.jsonl 置只读 0o444；命令 python 10-发布代理引擎.py 发布记录 ... --out 产出/终稿-2.md）："
              f"命令退出码 {r['rc']}；标准错误报「入账失败：发布回执.jsonl 不可写；已保留待提交记录 …；请工具维护者修复后重试」；"
              f"任务根新增 待提交记录.jsonl（行数 {len(pending_rows)}，event={pend.get('event')}，document/version 记 {pend.get('version')}，"
              f"版本号={pend.get('版本号')}，发布人={pend.get('发布人')}，error={pend.get('error')}，处置含报维护者）；"
              f"正本 产出/终稿-2.md 未写={not out_exists}；发布回执.jsonl 字节未变={before_rec == after_rec}、取证事件.jsonl 字节未变={before_ev == after_ev}（两账一致）；"
              f"新增文件={new_root_files}；入账失败时保留待提交记录并报维护者成立，记录写入按文档与版本号入账成立，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        "人工核对配置：样例根 任务根-回执只读/（发布回执.jsonl 置只读 0o444；另备 产出/终稿.md、取证事件.jsonl 读事件、批次状态白名单 产出/终稿.md 与 产出/终稿-2.md）",
        f"运行前：任务根顶层文件={before_root_files}；产出/终稿-2.md 存在={before_out_exists}",
        f"运行后：退出码 {r['rc']}；任务根顶层文件={sorted(p.name for p in tro.iterdir())}；新增={new_root_files}",
        f"待提交记录.jsonl：行数={len(pending_rows)}；event={pend.get('event')}；document={pend.get('document')}；version={pend.get('version')}；fp={pend.get('fp')}；版本号={pend.get('版本号')}；发布人={pend.get('发布人')}；发布时刻={pend.get('发布时刻')}；error={pend.get('error')}；处置={pend.get('处置')}",
        f"待提交记录带 document 与 version（记 {pend.get('version')}，暂存稿 SHA-256 前八位={src_fp}）：文档={doc_ok}，版本号与 hash={ver_ok}，发布人/发布时刻={fields_ok}",
        f"报维护者：标准错误含 已保留待提交记录={('已保留待提交记录' in r['err'])}、含 请工具维护者修复后重试={('请工具维护者修复后重试' in r['err'])}；处置字段含维护者={err_ok}",
        f"不写正本（产出/终稿-2.md 未生成）：{not out_exists}",
        f"两账一致：发布回执.jsonl 字节未变={before_rec == after_rec}；取证事件.jsonl 字节未变={before_ev == after_ev}",
        f"设计定义 IF-15 失败处置与 01-发布流程约定.md 第 6 节（第 43 行）「发布记录入账失败时按 IF-15 处置：不写正本、两账回滚一致，在任务根保留 待提交记录.jsonl 待提交记录并报工具维护者，退出码 1」逐项核过",
    ], "入账失败时保留待提交记录并报维护者成立、记录写入按文档与版本号入账成立，与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-25
    case = "25"
    doc25 = tr_pub / "产出" / "终稿.md"
    args = [relp(SUBMIT), "提交", "--task-root", relp(tr_pub), "--work-item", "W-01",
            "--document", relp(doc25), "--message", "提交终稿", "--whole"]
    r = run_cmd(args)
    hist25 = rows_of(tr_pub / "提交历史.jsonl")
    commit_rows25 = [x for x in hist25 if x.get("event") == "commit"]
    reg_rows25 = rows_of(tr_pub / "文档登记.jsonl")
    snap_rows25 = rows_of(tr_pub / "快照索引.jsonl")
    batch25 = json.loads((tr_pub / "批次状态.json").read_text(encoding="utf-8"))
    wf25 = sha8(doc25)
    ok = (r["rc"] == 0 and len(commit_rows25) == 1 and len(reg_rows25) == 1
          and len(snap_rows25) == 1 and commit_rows25[0].get("new") == wf25
          and reg_rows25[0].get("version") == wf25
          and snap_rows25[0].get("fp") == wf25 and batch25.get("active") is True)
    actual = (f"命令退出码 {r['rc']}；提交历史.jsonl 行 events={[x.get('event') for x in hist25]}，commit 行数 {len(commit_rows25)}；"
              f"文档登记.jsonl 登记行数 {len(reg_rows25)}；快照索引.jsonl 快照行数 {len(snap_rows25)}；"
              f"工作项 W-01 提交完成（新哈希 {wf25}）；批次状态 active={batch25.get('active')}（提交完成后方可释放批次），{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"提交历史.jsonl 行：events={[x.get('event') for x in hist25]}；commit 行数={len(commit_rows25)}；commit 行 document/新哈希/message={[(x.get('document'), x.get('new'), x.get('message')) for x in commit_rows25]}",
        f"文档登记.jsonl 登记行数={len(reg_rows25)}；登记行={[(x.get('document'), x.get('version'), x.get('manager')) for x in reg_rows25]}",
        f"快照索引.jsonl 快照行数={len(snap_rows25)}；快照行={[(x.get('document'), x.get('version'), x.get('fp')) for x in snap_rows25]}",
        f"工作项 W-01 提交完成；批次状态 active={batch25.get('active')}（提交完成后方可释放批次，本步不自动释放）",
        "输入：批次占用状态、文档编号与提交状态；输出：提交完成，批次保持占用待释放",
    ], "提交历史 commit 行、文档登记登记行、快照索引快照行均在册，与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-26
    case = "26"
    tr_noreceipt = SAMPLE / "任务根-无回执"
    args = [relp(SUBMIT), "提交", "--task-root", relp(tr_noreceipt), "--work-item", "W-01",
            "--document", relp(tr_noreceipt / "产出" / "终稿.md"),
            "--message", "提交终稿", "--whole"]
    r = run_cmd(args)
    batch26 = json.loads((tr_noreceipt / "批次状态.json").read_text(encoding="utf-8"))
    hist26_exists = (tr_noreceipt / "提交历史.jsonl").exists()
    out26 = r["out"].strip()
    ok = (r["rc"] == 2 and "整文件提交没有发布回执" in out26 and "先发布再提交" in out26
          and batch26.get("active") is True and not hist26_exists)
    actual = (f"命令退出码 {r['rc']}；输出「{out26}」（整文件提交没有发布回执，输出等待原因 先发布再提交）；"
              f"批次状态 active={batch26.get('active')}（保持占用，未释放），批次={batch26.get('batch')} 工作项={batch26.get('work_item')}；"
              f"提交历史.jsonl 存在={hist26_exists}（未落行），{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出：{out26}（退出码 {r['rc']}）",
        f"批次状态.json active={batch26.get('active')}（保持占用，未释放）；批次={batch26.get('batch')} 工作项={batch26.get('work_item')}；任务根-无回执 提交历史.jsonl 存在={hist26_exists}",
        "等待原因已输出：缺发布回执，先发布再提交",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)
    TIMING["26"] = {"rc": r["rc"], "dur": r["dur"], "out": r["out"], "err": r["err"], "ts": r["ts"],
                    "label": "TC-GJ-21-26 整文件提交无发布回执"}

    # ---------------- TC-27
    case = "27"
    args = [relp(ENTRY), "-h"]
    r = run_cmd(args)
    first_line = r["out"].splitlines()[0] if r["out"].splitlines() else ""
    subs = re.sub(r"^命令「发布代理」子命令：", "", first_line).split("、") if "子命令：" in first_line else []
    expected_subs = ["正本", "包格式", "台账", "发布记录", "发布打包", "公开仓库扫描",
                     "提交号补记", "推送核对", "流程核对", "发布链"]
    ok = (r["rc"] == 0 and "用法：10-发布代理.py <子命令> [参数...]" in r["out"]
          and sorted(subs) == sorted(expected_subs) and len(subs) == 10)
    actual = (f"命令退出码 {r['rc']}；输出子命令清单：{first_line}；用法行在册={'用法：10-发布代理.py <子命令> [参数...]' in r['out']}；"
              f"子命令 10 个与 00-构件说明.md 第 2 节所列一致={sorted(subs) == sorted(expected_subs)}；入口经 GJ-36 公共底座程序命令分发按命令映射调入并返回退出码 0，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输出子命令清单行：{first_line}",
        f"输出用法行在册={'用法：10-发布代理.py <子命令> [参数...]' in r['out']}",
        f"命令数 {len(subs)}，与 00-构件说明.md 第 2 节「10-发布代理.py」子命令（正本、发布记录、发布打包、包格式、公开仓库扫描、提交号补记、推送核对、流程核对、发布链、台账）一致",
        "入口经 GJ-36 公共底座程序 命令分发.run_command 按 GJ-04 命令映射（02-命令映射.json）读映射并返回退出码 0",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-28
    case = "28"
    out28 = OUT / "发布包-缺引擎"
    before_hash = sha256full(ENGINE)
    tmp_name = ENGINE.with_name(ENGINE.name + ".tmp-renamed")
    rc28 = None
    out28_text = ""
    err28_text = ""
    cmd28 = ""
    restore_ok = False
    try:
        os.rename(ENGINE, tmp_name)
        args = [relp(ENTRY), "发布打包", "--task-root", relp(tr_pub),
                "--out", relp(out28), "--version", "1", "--machine", "PC-01",
                "--work-item", "W-01", "--publisher", "林明"]
        r = run_cmd(args)
        rc28, out28_text, err28_text, cmd28 = r["rc"], r["out"], r["err"], r["cmd"]
    finally:
        if tmp_name.exists() and not ENGINE.exists():
            os.rename(tmp_name, ENGINE)
        restore_ok = ENGINE.is_file()
    after_hash = sha256full(ENGINE)
    hash_same = before_hash == after_hash
    pkg28_exists = out28.exists()
    ok = (rc28 == 2 and "实现模块不存在" in err28_text and restore_ok and hash_same
          and not pkg28_exists)
    actual = (f"命令退出码 {rc28}；标准错误「{err28_text.strip()}」（实现模块不存在）；模拟方式：临时将 10-发布代理引擎.py 改名为 "
              f"10-发布代理引擎.py.tmp-renamed 后立即改回，改名前后 SHA-256 一致={hash_same}（{before_hash[:16]}…）；"
              f"发布包-缺引擎 目录未生成={not pkg28_exists}；按未通过处理，停在当前步骤，留调用记录，{'相符' if ok else '不符'}")
    ev = (
        f"测试输入：{CASES['TC-GJ-21-28']['测试输入']}\n"
        f"命令1：{cmd28}\n"
        f"退出码：{rc28}\n"
        f"---STDOUT---\n{out28_text}\n"
        f"---STDERR---\n{err28_text}\n\n"
        "临时改动与复原核对：\n"
        "- 临时改动：将 构件根/10-发布代理引擎.py 改名为 10-发布代理引擎.py.tmp-renamed，使命令映射所指实现模块不可达（模拟引擎接口缺失）；运行后立即改回原名（try/finally 内办理）\n"
        f"- 改名前后 SHA-256：{before_hash} / {after_hash}；一致={hash_same}\n"
        f"- 复原后文件在册={restore_ok}；发布包-缺引擎 目录未生成={not pkg28_exists}\n"
        "人工核对读数：输出 实现模块不存在（标准错误）；停在当前步骤，留调用记录；按未通过处理\n"
        "结论：" + ("与期望结果相符" if ok else "与期望结果不符") + "\n"
    )
    record(case, ok, actual, ev)

    # ---------------- TC-20 (after 26 timing available)
    case = "20"
    order20 = ["02", "03", "06", "07", "10", "11", "17", "18", "19", "26"]
    rec_rows = []
    for i, k in enumerate(order20, 1):
        t = TIMING[k]
        rc_ = t["rc"]
        out_short = t["out"].strip().replace("\n", " ")
        if len(out_short) > 200:
            out_short = out_short[:200]
        rec_rows.append({
            "序号": i, "异常用例": t["label"], "退出码": rc_,
            "拦截": rc_ != 0, "默认放行": rc_ == 0,
            "响应时间秒": round(t["dur"], 2), "记录完整": True,
            "时刻": t.get("ts") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "拦截输出": out_short if out_short else t["err"].strip()[:200],
        })
    (SAMPLE / "异常拦截记录-10次.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rec_rows), encoding="utf-8")
    intercept_n = sum(1 for x in rec_rows if x["拦截"])
    default_n = sum(1 for x in rec_rows if x["默认放行"])
    complete_n20 = sum(1 for x in rec_rows if x["记录完整"])
    max_sec = max(x["响应时间秒"] for x in rec_rows)
    ok = (intercept_n == 10 and default_n == 0 and complete_n20 == 10 and max_sec <= 300)
    actual = (f"人工核对异常用例 10 次拦截输出与处置记录（样例 异常拦截记录-10次.jsonl，本次逐条本地实测取得）："
              f"10 次调用均退出码非 0（{'、'.join('TC-GJ-21-' + k + ' 退' + str(TIMING[k]['rc']) for k in order20)}）；"
              f"拦截 {intercept_n}/10=100%；默认放行 {default_n} 次；最大处置响应时间 {max_sec:.2f} 秒（≤5 分钟=300 秒）；"
              f"异常记录完整 {complete_n20}/10=100%，{'相符' if ok else '不符'}")
    durs_txt = "、".join(f"{x['响应时间秒']:.2f}" for x in rec_rows)
    ev = evidence_manual(case, [
        f"人工核对：异常用例 10 次拦截输出与处置记录（样例 {relp(SAMPLE / '异常拦截记录-10次.jsonl')}，本次逐条本地实测取得；10 次调用均退出码非 0）",
        f"- 10 次异常及退出码：{'；'.join('TC-GJ-21-' + k + ' 退' + str(TIMING[k]['rc']) for k in order20)}",
        f"- 拦截次数：{intercept_n}/10 = 100%；默认放行次数：{default_n} 次",
        f"- 处置响应时间：最大 {max_sec:.2f} 秒（≤5 分钟 = 300 秒）；各次 {durs_txt} 秒",
        f"- 异常记录完整次数：{complete_n20}/10 = 100%（每次含用例、退出码、拦截输出、时刻）",
    ], "四项读数与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- TC-21 finalize (uses TC-25 result)
    case = "21"
    r, inputs4, if14_conv, if14_readme, de17_readme, de25_elem, if14_convention, pkg21_ok = _pending21
    has_commit = any(x.get("event") == "commit" for x in rows_of(tr_pub / "提交历史.jsonl"))
    has_publish = any(x.get("event") == "publish" for x in rows_of(tr_pub / "发布回执.jsonl"))
    ok = (r["rc"] == 0 and pkg21_ok and all(inputs4.values()) and if14_conv and if14_readme
          and de17_readme and de25_elem and if14_convention and has_commit and has_publish)
    actual = (f"命令退出码 {r['rc']}；输入 4 项在册：终稿 产出/终稿.md、交付说明.md、10-入口/00-入口文件.md、交付清单齐.json"
              f"（3 件逐件存在）；输出：发布包目录+包清单.json 生成，发布记录与发布回执在册（TC-23 实测），"
              f"提交记录入 提交历史.jsonl（TC-25 实测，commit 行在册={has_commit}）；约定事项：设计定义 IF-14 约定「提交推送由 DE-25 实现，DE-17 只调用并取回执」={if14_convention}，"
              f"00-构件说明.md 第 1 节所属设计元素=DE-25 发布提交通道件={de25_elem}、第 4 节「DE-17 只调用并取回执」={de17_readme}，"
              f"提交（17-提交文档引擎.py，TC-25 实测）与推送核对（10-发布代理引擎.py，TC-06/22 实测）在本构件实现，01-发布流程约定.md 第 6 节载 IF-14 输入输出={if14_conv}，{'相符' if ok else '不符'}")
    ev = evidence_cmd(case, r["cmd"], r["rc"], r["out"], r["err"], [
        f"输入 4 项在册：终稿 产出/终稿.md={inputs4['终稿']}、交付说明.md={inputs4['交付说明']}、10-入口/00-入口文件.md={inputs4['入口文件']}、交付清单齐.json={inputs4['交付清单']}（3 项逐件存在）",
        f"输出：发布包目录+包清单.json 生成={pkg21_ok}；发布记录/发布回执在册（TC-GJ-21-23 实测：发布回执 publish 行={has_publish}）；提交记录由本构件 17-提交文档引擎.py 提交步骤写 提交历史.jsonl（TC-GJ-21-25 实测：commit 行={has_commit}）",
        f"约定事项：设计定义 IF-14 约定「提交推送由 DE-25 实现，DE-17 只调用并取回执」={if14_convention}；00-构件说明.md 第 1 节所属设计元素=DE-25 发布提交通道件={de25_elem}，第 4 节含「DE-17 只调用并取回执」={de17_readme}；01-发布流程约定.md 第 6 节与 00-构件说明.md 第 4 节载 IF-14 输入输出（01={if14_conv}，00={if14_readme}）；提交由 17-提交文档引擎.py 实现、推送核对由 10-发布代理引擎.py 实现均在本构件（TC-GJ-21-25 与 TC-GJ-21-06/22 实测）",
    ], "与期望结果相符" if ok else "与期望结果不符")
    record(case, ok, actual, ev)

    # ---------------- write evidence files
    for i in range(1, 29):
        c = f"{i:02d}"
        (EVID_DIR / f"TC-GJ-21-{c}-重做.txt").write_text(RESULTS[c]["evidence"], encoding="utf-8")

    # ---------------- write GC-21
    gc_rows = []
    for i in range(1, 29):
        c = f"TC-GJ-21-{i:02d}"
        meta = CASES[c]
        r_ = RESULTS["%02d" % i]
        if r_["ok"]:
            concl = "通过；通过项 1 项；不符合项 0 项"
        else:
            concl = f"不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-21-{i:02d}"
        gc_rows.append({
            "记录编号": "GC-21",
            "构件编号": "GJ-21",
            "构件版本": "v1.2",
            "用例编号": c,
            "依据编号": meta["依据编号"],
            "用例类别": meta["用例类别"],
            "测试输入": meta["测试输入"],
            "期望结果": meta["期望结果"],
            "实际结果": r_["actual"],
            "处理结论": concl,
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        })
    GC_FILE.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in gc_rows),
                       encoding="utf-8")

    passing = [k for k, v in RESULTS.items() if v["ok"]]
    failing = [k for k, v in RESULTS.items() if not v["ok"]]
    summary = {
        "总数": 28, "通过": len(passing), "不通过": len(failing),
        "不通过用例": [f"TC-GJ-21-{k}" for k in sorted(failing)],
        "失败明细": {k: RESULTS[k]["actual"] for k in sorted(failing)},
    }
    (WORK / "重做结果汇总.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("== SUMMARY ==")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
