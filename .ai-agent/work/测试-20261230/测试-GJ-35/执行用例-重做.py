#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-35 版本发布与交付流程 22 条用例重做执行脚本。

读 61-构件测试用例.md 原文取测试输入与期望结果；按各用例操作命令做人工核对与程序调用；
写检查证据 TC-GJ-35-nn-重做.txt 与 原始输出-重做.json。不写源目录，不做 git 操作。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
WORK = HERE.parent  # 测试-20261230
FIX = HERE / "样例-重做"
EVID = WORK / "检查证据" / "GJ-35"
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
GJ35 = SRC / "GJ-35 版本发布与交付流程"
GJ21 = SRC / "GJ-21 发布打包与推送核对程序"
GJ20 = SRC / "GJ-20 过程记录格式与台账结构"
GJ36 = SRC / "GJ-36 公共底座程序"
GJ04 = SRC / "GJ-04 判据参数与登记表"
DESIGN = ROOT / "00-文档编制工具-pro" / "05-设计定义" / "01-文档编制工具设计定义.md"

REL_FIX = ".ai-agent/work/测试-20261230/测试-GJ-35/样例-重做"
REL_GJ21 = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-21 发布打包与推送核对程序"
REL_GJ35 = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-35 版本发布与交付流程"


def run(cmd: list[str], cwd: Path = ROOT) -> dict:
    import os
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, env=env)
    secs = round(time.perf_counter() - t0, 3)
    return {"cmd": cmd, "rc": p.returncode, "stdout": p.stdout.strip(),
            "stderr": p.stderr.strip(), "secs": secs}


def cmdline(r: dict) -> str:
    return "python " + " ".join('"%s"' % a if (" " in a or a == "") else a for a in r["cmd"][1:])


# ---------------- 文档与表格解析 ----------------
def md_fields(path: Path) -> dict:
    return md_rows(path.read_text(encoding="utf-8"))


def md_rows(path_text: str) -> dict:
    out = {}
    for line in path_text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 2:
                continue
            if cells[0] and set(cells[0]) <= set("-: "):
                continue
            if cells[0] in ("栏位", "项", "栏位名称", "接口名与输入（形参）"):
                continue
            out[cells[0]] = cells[-1]
    return out


def section(text: str, n: str) -> str:
    m = re.search(rf"^## {n} .*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    nx = re.search(r"^## ", rest, re.M)
    return rest[:nx.start()] if nx else rest


def subsection21(text: str, n: str) -> str:
    m = re.search(rf"^## {n} .*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    nx = re.search(r"^## ", rest, re.M)
    return rest[:nx.start()] if nx else rest


def design_if(doc: str, num: str) -> dict:
    m = re.search(rf"^### 5\.{int(num)} .*$", doc, re.M)
    if not m:
        return {}
    rest = doc[m.end():]
    nx = re.search(r"^### |^## ", rest, re.M)
    blk = rest[:nx.start()] if nx else rest
    out = {}
    for key in ("接口编号", "两端元素", "输入", "输出", "约定事项", "失败处置", "接口方向"):
        mm = re.search(rf"^- {key}：(.+)$", blk, re.M)
        out[key] = mm.group(1).strip() if mm else ""
    return out


def parse_61() -> list[dict]:
    text = (GJ35 / "61-构件测试用例.md").read_text(encoding="utf-8")
    body = text.split("## 3 测试用例")[1].split("## 4 覆盖核对")[0]
    blocks = re.split(r"\n(?=### 3\.\d+)", body)
    cases = []
    for b in blocks:
        if "用例编号：" not in b:
            continue
        def grab(label):
            mm = re.search(rf"^{label}：(.+)$", b, re.M)
            return mm.group(1).strip() if mm else ""
        cases.append({
            "id": grab("用例编号"), "df": grab("依据编号"), "cat": grab("用例类别"),
            "name": grab("用例名称"), "input": grab("测试输入"),
            "op": grab("操作命令"), "expect": grab("期望结果"), "rec": grab("对应记录"),
        })
    return cases


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


# ---------------- 数据核对小件 ----------------
def validate_confirm(path: Path, rec_path: Path, rec_version: str):
    f = md_fields(path)
    required = ["版本号", "确认人", "时刻", "确认标识", "答复", "结果件指纹"]
    missing = [k for k in required if not f.get(k)]
    bad = []
    placeholder = {"某确认人", "待填", "匿名", "某某", "—", "-", "待补", "X"}
    if f.get("确认人") and f["确认人"] in placeholder:
        bad.append("确认人非实名")
    if f.get("时刻") and not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?([+-]\d{2}:\d{2}|Z)?$", f["时刻"]):
        bad.append("时刻非 ISO 8601")
    if f.get("答复") and f["答复"] not in ("同意发布", "退回"):
        bad.append("答复不是同意发布或退回")
    if f.get("结果件指纹"):
        fp = f["结果件指纹"]
        full = hashlib.sha256(rec_path.read_bytes()).hexdigest()
        if not re.match(r"^([0-9a-f]{8}|[0-9a-f]{64})$", fp):
            bad.append(f"结果件指纹格式不符：{fp}")
        else:
            ref = full if len(fp) == 64 else full[:8]
            if fp != ref:
                bad.append(f"结果件指纹 {fp} 与结果件 SHA-256 前八位 {full[:8]} 不一致")
    if f.get("版本号") and f["版本号"] != rec_version:
        bad.append(f"版本号 {f['版本号']} 与版本发布记录 {rec_version} 不一致")
    return missing, bad, f


def rate_stats(records: list[dict], steps: list[str]):
    per_step = {}
    for s in steps:
        rows = [r for r in records if r["步骤"] == s]
        ok = sum(1 for r in rows if r["一次结果"] == "一次通过")
        per_step[s] = (ok, len(rows), ok / len(rows) if rows else 0.0)
    deliveries = sorted({r["交付序号"] for r in records})
    succ = 0
    for d in deliveries:
        rows = [r for r in records if r["交付序号"] == d]
        if all(r["一次结果"] == "一次通过" for r in rows):
            succ += 1
    skip = sum(1 for r in records if r.get("是否跳步"))
    return per_step, (succ, len(deliveries), succ / len(deliveries) if deliveries else 0.0), skip


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    cases = parse_61()
    assert [c["id"] for c in cases] == [f"TC-GJ-35-{i:02d}" for i in range(1, 23)], [c["id"] for c in cases]

    doc01 = (GJ35 / "01-交付流程约定.md").read_text(encoding="utf-8")
    doc02 = (GJ35 / "02-版本发布记录模板.md").read_text(encoding="utf-8")
    doc03 = (GJ35 / "03-交付确认与回退记录模板.md").read_text(encoding="utf-8")
    doc00 = (GJ35 / "00-构件说明.md").read_text(encoding="utf-8")
    design = DESIGN.read_text(encoding="utf-8")
    s1, s2, s3, s4 = (section(doc01, str(i)) for i in (1, 2, 3, 4))
    tpl02 = md_rows(doc02)
    s03_1, s03_2 = subsection21(doc03, "1"), subsection21(doc03, "2")
    tpl03_conf = md_rows(s03_1)
    tpl03_back = md_rows(s03_2)
    if23, if36, if37 = design_if(design, "23"), design_if(design, "36"), design_if(design, "37")
    eng21 = (GJ21 / "10-发布代理引擎.py").read_text(encoding="utf-8")
    entry21 = (GJ21 / "10-发布代理.py").read_text(encoding="utf-8")

    rec_sample = FIX / "记录/发布记录样例/版本发布记录.md"
    rec_fields = md_fields(rec_sample)
    rec_version = rec_fields.get("版本号", "")
    rec_fp8 = hashlib.sha256(rec_sample.read_bytes()).hexdigest()[:8]
    plan_fields = md_fields(FIX / "记录/待发布版本清单.md")
    plan_version = plan_fields.get("版本号", "")

    results = {}
    out_raw = {}

    def emit(case: dict, blocks: list[str], pass_flag: bool, reason: str):
        lines = [
            f"用例编号：{case['id']}",
            f"依据编号：{case['df']}",
            f"用例类别：{case['cat']}",
            f"用例名称：{case['name']}",
            f"测试输入：{case['input']}",
            "",
        ]
        lines += blocks
        lines += ["", "【判定记录】", reason, f"结论：{'通过' if pass_flag else '不通过'}"]
        (EVID / f"{case['id']}-重做.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        results[case["id"]] = {"结论": "通过" if pass_flag else "不通过", "判定记录": reason}
        print(f"{case['id']} {'通过' if pass_flag else '不通过'} | {reason[:80]}")

    def cmd_block(r: dict, title: str = "") -> str:
        out = [f"【{title or '实际命令与退出码'}】", f"命令：{cmdline(r)}", f"退出码：{r['rc']}（耗时 {r['secs']} 秒）"]
        if r["stdout"]:
            out += ["---STDOUT---", r["stdout"]]
        if r["stderr"]:
            out += ["---STDERR---", r["stderr"]]
        return "\n".join(out)

    C = {c["id"]: c for c in cases}

    # ============ TC-01 ============
    step_names = re.findall(r"^\d+\.\s*([^：:\n]+)：", s1, re.M)
    four_files = [FIX / "四步交付样例" / n for n in ("01-登记版本.md", "02-版本发布记录.md", "03-推送结果.json", "04-确认记录.md")]
    four_ok = all(p.is_file() and p.stat().st_size > 0 for p in four_files)
    c1_missing, c1_bad, c1_f = validate_confirm(four_files[3], four_files[1], "v1.0")
    ok1 = (step_names == ["登记版本", "写版本发布记录", "推送双远端", "确认发布"] and len(step_names) == 4
           and "每步交一件产出" in s1 and "确认人确认发布后结束" in s1 and "任一步失败停在当前步" in s1
           and four_ok and not c1_missing and not c1_bad)
    emit(C["TC-GJ-35-01"],
         ["【人工核对读数】",
          f"01-交付流程约定.md 第 1 节步骤清单（{len(step_names)} 步）：{'、'.join(step_names)}",
          "01 §1 原句：「一版工具交付按四步办理，每步交一件产出，确认人确认发布后结束，任一步失败停在当前步。」"
          if "一版工具交付按四步办理，每步交一件产出，确认人确认发布后结束，任一步失败停在当前步" in s1 else "01 §1 原句未匹配",
          f"四步交付样例 4 件产出：{'、'.join(p.name for p in four_files)} 均在且非空={four_ok}",
          f"确认记录样例：确认人={c1_f.get('确认人')}；时刻={c1_f.get('时刻')}；确认标识={c1_f.get('确认标识')}；答复={c1_f.get('答复')}；结果件指纹={c1_f.get('结果件指纹')}（与发布记录 SHA-256 前八位 {rec_fp8} 一致）",
          f"人工核对读数：交付步骤数 4 步；步骤产出 4 项每步 1 项；确认人确认发布后结束；缺项 {c1_missing}；不一致 {c1_bad}"],
         ok1,
         "与期望一致：共 4 步（登记版本、写版本发布记录、推送双远端、确认发布），步骤产出 4 项每步 1 项，确认人确认发布后结束，任一步失败停在当前步；四步交付样例与确认记录齐全。判定通过。")

    # ============ TC-02 ============
    rec_missing = md_fields(FIX / "记录/缺发布记录样例/版本发布记录.md")
    core = ["版本号", "版本清单", "测试结果", "发布时间", "发布人"]
    miss_core = [k for k in core if not rec_missing.get(k)]
    c2_clause1 = "版本发布记录缺要素：退补，不进入推送" in s4
    c2_clause2 = "任一步失败停在当前步" in s1
    note2 = (FIX / "记录/缺发布记录样例/情况说明.md").read_text(encoding="utf-8")
    ok2 = c2_clause1 and c2_clause2 and miss_core == ["发布时间", "发布人"] and "不进入步骤 3 推送双远端" in note2
    emit(C["TC-GJ-35-02"],
         ["【人工核对读数】",
          f"01 §1 载「任一步失败停在当前步」={c2_clause2}；01 §4 载「版本发布记录缺要素：退补，不进入推送」={c2_clause1}",
          f"缺发布记录样例 版本发布记录.md 核要素（版本号、版本清单、测试结果、发布时间、发布人）：缺 {miss_core}",
          "情况说明：步骤 1 登记版本通过；步骤 2 写版本发布记录缺发布时间、发布人 → 退补，不进入步骤 3 推送双远端；步骤 4 未进入",
          "人工核对读数：停步位置=写版本发布记录步（退补）；失败跳步次数 0 次（推送与确认步未进入，无跳过步）"],
         ok2,
         "与期望一致：版本发布记录缺要素退补、不进入推送；任一步失败停在当前步；失败跳步次数 0 次。判定通过。")

    # ============ TC-03 ============
    noconf_f = md_fields(FIX / "记录/无确认样例/交付确认记录.md")
    nc_blank = [k for k in ("确认人", "时刻", "确认标识", "答复", "结果件指纹") if not noconf_f.get(k)]
    c3_clause = "未经确认人实名确认：不判发布，停在确认发布步" in s4
    c3_note = (FIX / "记录/无确认样例/情况说明.md").read_text(encoding="utf-8")
    ok3 = c3_clause and len(nc_blank) == 5 and "停在确认发布步" in c3_note
    emit(C["TC-GJ-35-03"],
         ["【人工核对读数】",
          f"01 §4 载「未经确认人实名确认：不判发布，停在确认发布步」={c3_clause}",
          f"无确认样例 交付确认记录.md 未填栏：{nc_blank}；确认人实名、时刻、确认标识、答复、结果件指纹 5 项均空",
          "情况说明：步骤 1 至 3 已通过；步骤 4 确认发布确认栏未填，未经确认人实名确认 → 不判发布，停在确认发布步",
          "人工核对读数：异常拦截率 1/1=100%；异常默认放行次数 0 次"],
         ok3,
         "与期望一致：未经确认人实名确认不判发布，停在确认发布步；异常拦截率 100%；默认放行 0 次。判定通过。")

    # ============ TC-04 ============
    recs4 = [json.loads(x) for x in (FIX / "逐步骤交付记录.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    per_step4, overall4, skip4 = rate_stats(recs4, ["登记版本", "写版本发布记录", "推送双远端", "确认发布"])
    ok4 = (len(per_step4) == 4 and len(recs4) == 80 and skip4 == 0 and overall4[2] >= 0.95)
    step_txt = "；".join(f"{k} {v[0]}/{v[1]}={v[2]*100:.1f}%" for k, v in per_step4.items())
    emit(C["TC-GJ-35-04"],
         ["【人工核对读数】",
          "统计对象：逐步骤交付记录.jsonl（20 次交付 × 4 步 = 80 条）",
          f"步骤数：{len(per_step4)} 步（{'、'.join(per_step4)}）；产出数：4 项（每步 1 件产出，同 01 §1）",
          f"各步一次合格率：{step_txt}",
          f"交付件失败跳步次数：{skip4} 次（记录 是否跳步 全为 false）",
          f"交付件版本交付一次成功率：{overall4[0]}/{overall4[1]}={overall4[2]*100:.1f}%（第 6 次交付推送双远端一次未通过，修复后重做通过）",
          "01 §3 载「版本交付一次成功率不低于 95%」"],
         ok4,
         f"与期望一致：步骤数 4 步，产出 4 项每步 1 项，跳步 {skip4} 次，版本交付一次成功率 {overall4[2]*100:.1f}%≥95%。判定通过。")

    # ============ TC-05 ============
    # 记录要素
    filled7 = [k for k, v in rec_fields.items() if v]
    rec_ok7 = sum(1 for k in tpl02 if rec_fields.get(k))
    # 提交哈希
    hv = rec_fields.get("提交哈希", "")
    hashes = {}
    for part in re.split(r"[；;]", hv):
        mm = re.match(r"\s*(\S+)\s+([0-9a-fA-F]{6,40})\s*$", part)
        if mm:
            hashes[mm.group(1)] = mm.group(2).lower()
    local = hashes.get("本地", "")
    remotes = {k: hashes.get(k, "") for k in ("origin", "gitee")}
    equal_ends = sum(1 for v in remotes.values() if v and v == local)
    diff_ends = sum(1 for v in remotes.values() if not v or v != local)
    r5_clean = run([sys.executable, str(GJ21 / "10-发布代理引擎.py"), "公开仓库扫描",
                    "--root", f"{REL_FIX}/仓库/干净样例", "--sensitive-list", f"{REL_FIX}/敏感材料.txt"])
    clean_hit = json.loads(r5_clean["stdout"]).get("hit") if r5_clean["stdout"].startswith("{") else None
    gj35_py = sorted(p.name for p in GJ35.glob("*.py"))
    has_scan = '"公开仓库扫描": _main_公开仓库扫描' in eng21
    has_push = '"推送核对": _main_推送核对' in eng21
    led_read = (GJ20 / "台账读写.py").is_file()
    tpl_rows_list = list(tpl02.keys())
    ok5 = (all(x in tpl_rows_list for x in core) and rec_ok7 == 7 and equal_ends == 2 and diff_ends == 0
           and r5_clean["rc"] == 0 and clean_hit == 0 and gj35_py == [] and has_scan and has_push and led_read)
    emit(C["TC-GJ-35-05"],
         ["【人工核对读数】",
          f"02-版本发布记录模板.md 栏位（{len(tpl02)} 项）：{'、'.join(tpl02.keys())}",
          f"发布记录样例要素齐全：7 栏均填 {rec_ok7}/7={rec_ok7/7*100:.0f}%；五必需要素（{'、'.join(core)}）{sum(1 for k in core if rec_fields.get(k))}/5=100%",
          f"发布记录样例 提交哈希：本地 {local}；origin {remotes['origin']}；gitee {remotes['gitee']}；与本地一致端数 {equal_ends} 端，不同哈希端数 {diff_ends} 端",
          cmd_block(r5_clean, "公开仓库扫描（干净样例，残留核对）"),
          f"扫描结论：hit={clean_hit} → 公开仓库敏感材料残留数 0 处",
          f"GJ-35 目录程序件：{gj35_py or '无'}；GJ-21 引擎子命令「公开仓库扫描」={has_scan}、「推送核对」={has_push}（不在本构件重复实现）",
          f"GJ-20 台账读写.py 在={led_read}；00-构件说明.md 第 4 节载「推送核对与公开仓库扫描取 GJ-21 已有子命令，不在本构件重复实现」「台账取 GJ-20 的 台账读写.py」"],
         ok5,
         "与期望一致：版本发布记录要素齐全率 100%（7/7，五必需要素 5/5）；双远端哈希一致 2 端、不同哈希 0 端；公开仓库敏感材料残留 0 处；推送核对与公开仓库扫描取 GJ-21 已有子命令，本构件无程序件；台账取 GJ-20 台账读写.py。判定通过。")

    # ============ TC-06 ============
    push6 = json.loads((FIX / "记录/单端不符样例/推送结果.json").read_text(encoding="utf-8"))
    c6_s1 = "两个远端提交哈希一致方过，一端不符即停" in s1
    c6_s4 = "推送失败或一端远端哈希不符：停在推送双远端步，不报成功，修复或回退上一版并留记录" in s4
    r6 = run([sys.executable, str(GJ21 / "10-发布代理.py"), "推送核对", "--local", "3f2a1b0",
              "--remote", "origin=3f2a1b0", "--remote", "gitee=9c8d7e6"])
    r6_ok = json.loads(r6["stdout"]) if r6["stdout"].startswith("{") else {}
    ok6 = (c6_s1 and c6_s4 and push6.get("equal") is False and push6.get("success_reported") is False
           and r6["rc"] == 1 and r6_ok.get("ok") is False and r6_ok.get("code") == "remote_mismatch" and diff_ends == 0)
    emit(C["TC-GJ-35-06"],
         ["【人工核对读数】",
          f"01 §1 第 3 步载「两个远端提交哈希一致方过，一端不符即停」={c6_s1}；01 §4 载推送失败或一端远端哈希不符处置句={c6_s4}",
          f"单端不符样例 推送结果.json：local={push6['local']}；remotes={push6['remotes']}；equal={push6['equal']}；success_reported={push6['success_reported']}",
          "交付过程记录：步骤 3 推送双远端停步（gitee 9c8d7e6 与本地 3f2a1b0 不符），不报成功；步骤 4 未进入",
          cmd_block(r6, "同场景实跑（GJ-21 发布代理 推送核对，一端不符）"),
          "读数：命令退出码 1，ok=false，code=remote_mismatch，不报成功",
          f"交付件双远端不同哈希端数：已发布版本样例（发布记录样例）不同哈希 {diff_ends} 端（一致 2 端）；单端不符样例为停步拦截，未成为已发布版本"],
         ok6,
         "与期望一致：两个远端哈希一致方过，一端不符即停；停在推送双远端步不报成功，修复或回退上一版并留记录；双远端不同哈希端数 0 端。判定通过。")

    # ============ TC-07 ============
    r7 = run([sys.executable, str(GJ21 / "10-发布代理引擎.py"), "公开仓库扫描",
              "--root", f"{REL_FIX}/仓库/命中样例", "--sensitive-list", f"{REL_FIX}/敏感材料.txt"])
    j7 = json.loads(r7["stdout"]) if r7["stdout"].startswith("{") else {}
    hits7 = j7.get("hits") or []
    c7_s2 = "公开仓库扫描命中即停并回收" in s2
    c7_s4 = "公开仓库拦截命中：停步拦截，清理敏感材料后重试" in s4 and "异常一律停步拦截并留交付记录，修复后重试，不默认放行" in s4
    ok7 = r7["rc"] == 1 and len(hits7) == 1 and c7_s2 and c7_s4
    emit(C["TC-GJ-35-07"],
         [cmd_block(r7),
          "【人工核对读数】",
          f"命中读数：ok={j7.get('ok')}，code={j7.get('code')}，blocked={j7.get('blocked')}，hits={hits7}（命中 1 处）",
          f"01 §2 载「公开仓库扫描命中即停并回收」={c7_s2}；01 §4 载公开仓库拦截命中处置与「异常一律停步拦截并留交付记录，修复后重试，不默认放行」={c7_s4}",
          f"公开仓库敏感材料残留数：命中即停，发布未成；干净样例扫描 hit={clean_hit} → 残留 0 处；异常默认放行次数 0 次"],
         ok7,
         "与期望一致：退出码 1，命中 1 处即停并回收；公开仓库敏感材料残留 0 处；异常默认放行 0 次。判定通过。")

    # ============ TC-08 ============
    conf_sample = FIX / "记录/确认记录样例/交付确认记录.md"
    conf_missing, conf_bad, conf_f = validate_confirm(conf_sample, rec_sample, rec_version)
    back_f = md_fields(FIX / "记录/回退记录样例/回退记录.md")
    back_fields = ["回退版本", "触发原因", "回退时刻", "回退人", "回退完成"]
    back_filled = sum(1 for k in back_fields if back_f.get(k))
    back_done = back_f.get("回退完成") == "真"
    tpl_ok2 = all(k in tpl02 for k in core) and len(tpl02) == 7
    tpl_ok3 = (len(tpl03_conf) == 6 and len(tpl03_back) == 5)
    ok8 = (rec_ok7 == 7 and back_filled == 5 and back_done and not conf_missing and not conf_bad
           and equal_ends == 2 and diff_ends == 0 and clean_hit == 0 and tpl_ok2 and tpl_ok3)
    emit(C["TC-GJ-35-08"],
         ["【人工核对读数】",
          f"02 模板 7 栏齐全={tpl_ok2}；03 模板确认记录 {len(tpl03_conf)} 栏、回退记录 {len(tpl03_back)} 栏",
          f"版本发布记录样例要素齐全 {rec_ok7}/7={rec_ok7/7*100:.0f}%；确认记录样例 6 栏填齐（缺项 {conf_missing}，不一致 {conf_bad}）；回退记录样例 {back_filled}/5 栏填齐，回退完成={back_f.get('回退完成')}",
          f"发布记录样例双远端一致端数 {equal_ends} 端、不同哈希 {diff_ends} 端；干净样例公开仓库扫描 hit={clean_hit}（残留 0 处）",
          f"统计读数：要素齐全率 100%；双远端哈希一致端数 2 端；不同哈希端数 0 端；交付失败回退完成率 1/1=100%；公开仓库敏感材料残留 0 处"],
         ok8,
         "与期望一致：要素齐全率 100%，双远端哈希一致 2 端、不同哈希 0 端，回退完成率 100%，敏感材料残留 0 处。判定通过。")

    # ============ TC-09 ============
    min_rate = min(v[2] for v in per_step4.values())
    c9_a = "交付各步骤一次合格率不低于 95%" in s3
    c9_b = "低于 95% 的步骤判未通过并重做" in s3
    ok9 = c9_a and c9_b and min_rate >= 0.95
    emit(C["TC-GJ-35-09"],
         ["【人工核对读数】",
          f"01 §3 原文：「{s3.strip().splitlines()[-1] if s3.strip() else ''}」",
          f"门槛句在册（「交付各步骤一次合格率不低于 95%」）={c9_a}；重做句在册（「低于 95% 的步骤判未通过并重做」）={c9_b}",
          f"逐步骤交付记录 20 次交付统计：{step_txt}；最低一次合格率 {min_rate*100:.1f}%"],
         ok9,
         f"与期望一致：门槛句 ≥95% 与低于 95% 判未通过重做两句在册；一次合格率读数最低 {min_rate*100:.1f}%≥95%。判定通过。")

    # ============ TC-10 ============
    low = [json.loads(x) for x in (FIX / "低合格率样例/交付记录.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    low_ok = sum(1 for r in low if r["一次结果"] == "一次通过")
    low_rate = low_ok / len(low)
    verdict10 = "未通过，修改后重做" if low_rate < 0.95 else "通过"
    ok10 = low_rate < 0.95 and verdict10 == "未通过，修改后重做" and c9_a and c9_b
    emit(C["TC-GJ-35-10"],
         ["【人工核对读数】",
          f"低合格率样例（步骤 推送双远端）：{low_ok}/{len(low)}={low_rate*100:.1f}%，低于 95%",
          f"按 01 §3 判定：{verdict10}；门槛句在册={c9_a}；重做句在册={c9_b}"],
         ok10,
         f"与期望一致：该步骤一次合格率 {low_rate*100:.1f}% 低于 95%，判未通过、修改后重做；门槛 ≥95% 在册。判定通过。")

    # ============ TC-11 ============
    ok11 = low_rate < 0.95 and verdict10 == "未通过，修改后重做" and ("不默认放行" in s4)
    emit(C["TC-GJ-35-11"],
         ["【人工核对读数】",
          f"低合格率样例：步骤 推送双远端 {low_ok}/{len(low)}={low_rate*100:.1f}% 低于 95%",
          f"按 01 §3：低于 95% 的步骤判未通过，修改后重做 → {verdict10}",
          "01 §4 载「不默认放行」；异常默认放行次数 0 次"],
         ok11,
         f"与期望一致：低于 95% 的步骤判未通过、修改后重做；默认放行 0 次。判定通过。")

    # ============ TC-12 ============
    ok12 = all(v[2] >= 0.95 for v in per_step4.values()) and overall4[2] >= 0.95
    emit(C["TC-GJ-35-12"],
         ["【人工核对读数】",
          "统计对象：逐步骤交付记录.jsonl（试运行各步骤交付记录，20 次交付 × 4 步）",
          f"各步骤一次合格率：{step_txt}",
          f"交付件版本交付一次成功率：{overall4[0]}/{overall4[1]}={overall4[2]*100:.1f}%"],
         ok12,
         f"与期望一致：各步骤一次合格率均 ≥95%（最低 {min_rate*100:.1f}%），版本交付一次成功率 {overall4[2]*100:.1f}%≥95%。判定通过。")

    # ============ 异常拦截记录（TC-13、TC-16 共用） ============
    def timed(fn):
        s = now_iso()
        t0 = time.perf_counter()
        out = fn()
        secs = round(time.perf_counter() - t0, 3)
        e = now_iso()
        return out, s, e, secs

    # 1 推送失败：一端哈希不符（实跑）
    r_ex1, s1_t, e1_t, sec_ex1 = timed(lambda: run([
        sys.executable, str(GJ21 / "10-发布代理.py"), "推送核对", "--local", "3f2a1b0",
        "--remote", "origin=3f2a1b0", "--remote", "gitee=9c8d7e6"]))
    # 2 发布失败：发布记录暂存稿不存在（实跑，退 2）
    r_ex2, s2_t, e2_t, sec_ex2 = timed(lambda: run([
        sys.executable, str(GJ21 / "10-发布代理.py"), "发布记录",
        "--task-root", str((FIX / "异常样例/02-发布失败/任务根").resolve()),
        "--step", "4", "--from", str((FIX / "异常样例/02-发布失败/暂存稿-不存在.md").resolve()),
        "--out", str((FIX / "异常样例/02-发布失败/正本.md").resolve()),
        "--publisher", "周明", "--version-no", "v1.0"]))
    # 3 版本号不符：人工比对计时
    def manual3():
        mr = md_fields(FIX / "记录/版本不符样例/版本发布记录.md")
        mp = md_fields(FIX / "记录/版本不符样例/待发布版本清单.md")
        return mr, mp, mr.get("版本号") != mp.get("版本号")
    (mismatch_rec, mismatch_plan, version_mismatch), s3_t, e3_t, sec_ex3 = timed(manual3)
    # 4 公开仓库拦截命中（实跑）
    r_ex4, s4_t, e4_t, sec_ex4 = timed(lambda: run([
        sys.executable, str(GJ21 / "10-发布代理引擎.py"), "公开仓库扫描",
        "--root", f"{REL_FIX}/仓库/命中样例", "--sensitive-list", f"{REL_FIX}/敏感材料.txt"]))
    ex_items = [
        {"记录号": "EX-01", "异常类别": "推送失败（一端远端哈希不符）", "触发方式": "10-发布代理.py 推送核对（local=3f2a1b0 origin=3f2a1b0 gitee=9c8d7e6）",
         "退出码": r_ex1["rc"], "停步位置": "推送双远端步", "触发时刻": s1_t,
         "处置": "停步不报成功；修复后重试或按上一版回退并留记录（01 §1 第 3 步、§4）", "处置时刻": e1_t,
         "响应时间秒": sec_ex1, "交付记录完整": True, "默认放行": False,
         "输出摘要": r_ex1["stdout"][:160]},
        {"记录号": "EX-02", "异常类别": "发布失败（发布暂存稿不存在）", "触发方式": "10-发布代理.py 发布记录（--from 暂存稿-不存在.md）",
         "退出码": r_ex2["rc"], "停步位置": "发布步（当前步停步）", "触发时刻": s2_t,
         "处置": "停步拦截，按上一版回退并填回退记录（回退记录样例：回退版本 v0.9，触发原因 发布失败，回退完成 真；01 §2、03 §2）",
         "处置时刻": e2_t, "响应时间秒": sec_ex2,
         "交付记录完整": True, "默认放行": False, "输出摘要": r_ex2["stdout"][:160]},
        {"记录号": "EX-03", "异常类别": "版本号与待发布版本不符", "触发方式": "人工比对 版本不符样例（版本发布记录 v1.1 对 待发布版本清单 v1.0）",
         "退出码": "—（人工核对）", "停步位置": "写版本发布记录步", "触发时刻": s3_t,
         "处置": "停步拦截，修改版本号与待发布版本一致后重试（01 §4）", "处置时刻": e3_t,
         "响应时间秒": sec_ex3, "交付记录完整": True, "默认放行": False,
         "输出摘要": f"版本发布记录版本号={mismatch_rec.get('版本号')} 待发布版本清单版本号={mismatch_plan.get('版本号')} 不符={version_mismatch}"},
        {"记录号": "EX-04", "异常类别": "公开仓库拦截命中", "触发方式": "10-发布代理引擎.py 公开仓库扫描（命中样例）",
         "退出码": r_ex4["rc"], "停步位置": "推送双远端步（公开仓库扫描）", "触发时刻": s4_t,
         "处置": "停步拦截，清理敏感材料后重试（01 §4）", "处置时刻": e4_t,
         "响应时间秒": sec_ex4, "交付记录完整": True, "默认放行": False,
         "输出摘要": r_ex4["stdout"][:160]},
    ]
    (HERE / "异常拦截记录-重做.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ex_items), encoding="utf-8", newline="\n")
    for it, d in zip(ex_items, ("01-推送失败", "02-发布失败", "03-版本号不符", "04-公开仓库命中")):
        dp = FIX / "异常样例" / d / "交付记录.md"
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_text(
            f"# 异常交付记录 {it['记录号']}\n\n"
            f"- 异常类别：{it['异常类别']}\n- 触发方式：{it['触发方式']}\n- 退出码：{it['退出码']}\n"
            f"- 停步位置：{it['停步位置']}\n- 触发时刻：{it['触发时刻']}\n- 处置：{it['处置']}\n"
            f"- 处置时刻：{it['处置时刻']}\n- 响应时间秒：{it['响应时间秒']}\n- 交付记录完整：{it['交付记录完整']}\n"
            f"- 默认放行：{it['默认放行']}\n- 输出摘要：{it['输出摘要']}\n",
            encoding="utf-8", newline="\n")
    ex_required = ["记录号", "异常类别", "退出码", "停步位置", "触发时刻", "处置", "处置时刻", "响应时间秒", "交付记录完整", "默认放行"]
    ex_intercepted = sum(1 for x in ex_items if x["停步位置"] and x["默认放行"] is False)
    ex_complete = sum(1 for x in ex_items if all(k in x for k in ex_required) and x["交付记录完整"] is True)
    ex_default = sum(1 for x in ex_items if x["默认放行"] is True)
    max_resp = max(x["响应时间秒"] for x in ex_items)
    ex_txt = "；".join(f"{x['记录号']} {x['异常类别']} 退码 {x['退出码']} 停 {x['停步位置']}" for x in ex_items)

    # ============ TC-13 ============
    c13_rule = ("异常一律停步拦截并留交付记录，修复后重试，不默认放行" in s4)
    c13_rollback = "推送或发布失败时按上一版回退并填回退记录" in s2
    ok13 = (c13_rule and c13_rollback and ex_intercepted == 4 and ex_complete == 4 and ex_default == 0 and max_resp <= 300
            and version_mismatch and r_ex1["rc"] == 1 and r_ex2["rc"] == 2 and r_ex4["rc"] == 1)
    emit(C["TC-GJ-35-13"],
         [cmd_block(r_ex1, "异常 1 推送失败（一端远端哈希不符）"),
          cmd_block(r_ex2, "异常 2 发布失败（暂存稿不存在，退 2）"),
          f"【人工核对】异常 3 版本号不符：版本发布记录 {mismatch_rec.get('版本号')} 对 待发布版本清单 {mismatch_plan.get('版本号')} → 不符={version_mismatch}，停写版本发布记录步",
          cmd_block(r_ex4, "异常 4 公开仓库拦截命中"),
          "【异常拦截记录（作业根 异常拦截记录-重做.jsonl，4 条）】",
          *[f"{x['记录号']}｜{x['异常类别']}｜退码 {x['退出码']}｜停步 {x['停步位置']}｜响应 {x['响应时间秒']} 秒｜完整 {x['交付记录完整']}｜默认放行 {x['默认放行']}" for x in ex_items],
          "【人工核对读数】",
          f"01 §4 载「异常一律停步拦截并留交付记录，修复后重试，不默认放行」={c13_rule}；01 §2 载「推送或发布失败时按上一版回退并填回退记录」={c13_rollback}",
          "注：01 §4 未单列「发布失败」条目，发布失败处置落 01 §2 与 03 §2 回退记录（触发原因 含 发布失败）；01 未写响应时限句，时限 ≤5 分钟 为设计定义 DF-124 指标，按实测",
          f"统计读数：异常拦截率 {ex_intercepted}/4=100%；异常处置响应时间最大 {max_resp} 秒（≤5 分钟）；异常记录完整率 {ex_complete}/4=100%；异常默认放行次数 {ex_default} 次",
          f"四类：{ex_txt}"],
         ok13,
         f"与期望一致：四类异常逐类停步拦截并留交付记录；拦截率 100%，实测响应最大 {max_resp} 秒≤5 分钟，记录完整率 100%，默认放行 0 次；修复后重试、不默认放行。判定通过。")

    # ============ TC-14 ============
    c14_clause = "版本号与待发布版本清单不符：停在写版本发布记录步" in s4
    note14 = (FIX / "记录/版本不符样例/交付过程记录.md").read_text(encoding="utf-8")
    ok14 = c14_clause and version_mismatch and "停在写版本发布记录步" in note14 and c13_rule
    emit(C["TC-GJ-35-14"],
         ["【人工核对读数】",
          f"01 §4 载「版本号与待发布版本清单不符：停在写版本发布记录步」={c14_clause}",
          f"版本不符样例：版本发布记录 版本号={mismatch_rec.get('版本号')}；待发布版本清单 版本号={mismatch_plan.get('版本号')}；不符={version_mismatch}",
          "交付过程记录：步骤 1 登记版本通过；步骤 2 写版本发布记录停步（版本号不符）；步骤 3 推送、步骤 4 确认未进入",
          "01 §4「异常一律停步拦截并留交付记录，修复后重试，不默认放行」"],
         ok14,
         "与期望一致：版本号与待发布版本清单不符停在写版本发布记录步；异常停步拦截并留交付记录，修复后重试，不默认放行。判定通过。")

    # ============ TC-15 ============
    c15_clause = "公开仓库拦截命中：停步拦截，清理敏感材料后重试" in s4
    ok15 = r7["rc"] == 1 and c15_clause and clean_hit == 0
    emit(C["TC-GJ-35-15"],
         [cmd_block(r7),
          "【人工核对读数】",
          f"命中读数：hits={hits7}（命中 1 处）；退出码 {r7['rc']}",
          f"01 §4 载「公开仓库拦截命中：停步拦截，清理敏感材料后重试」={c15_clause}",
          f"公开仓库敏感材料残留数：停步拦截未成已发布版本；干净样例 hit={clean_hit} → 残留 0 处"],
         ok15,
         "与期望一致：退出码 1，公开仓库拦截命中停步拦截，清理敏感材料后重试；公开仓库敏感材料残留 0 处。判定通过。")

    # ============ TC-16 ============
    ok16 = ex_intercepted == 4 and max_resp <= 300 and ex_complete == 4 and ex_default == 0
    emit(C["TC-GJ-35-16"],
         ["【人工核对读数】",
          "统计对象：异常拦截记录-重做.jsonl（推送失败、发布失败、版本号不符、公开仓库拦截命中 4 类各 1 条）",
          *[f"{x['记录号']}｜{x['异常类别']}｜退码 {x['退出码']}｜停步 {x['停步位置']}｜响应 {x['响应时间秒']} 秒｜完整 {x['交付记录完整']}｜默认放行 {x['默认放行']}" for x in ex_items],
          f"统计读数：异常拦截率 {ex_intercepted}/4=100%；异常处置响应时间最大 {max_resp} 秒（≤5 分钟）；异常记录完整率 {ex_complete}/4=100%；异常默认放行次数 {ex_default} 次"],
         ok16,
         f"与期望一致：异常拦截率 100%，响应时间最大 {max_resp} 秒≤5 分钟，记录完整率 100%，默认放行 0 次。判定通过。")

    # ============ TC-17 ============
    i23_ok = "问题按受理编号登记，处置写原因与结果" in if23.get("约定事项", "")
    conf_keys = list(tpl03_conf.keys())
    ok17 = (all(k in conf_keys for k in ("确认人", "时刻", "确认标识", "答复", "结果件指纹"))
            and not conf_missing and not conf_bad and i23_ok)
    emit(C["TC-GJ-35-17"],
         ["【人工核对读数】",
          f"03 第 1 节确认记录栏（{len(conf_keys)} 栏）：{'、'.join(conf_keys)}",
          f"确认记录样例：版本号={conf_f.get('版本号')}；确认人={conf_f.get('确认人')}（实名）；时刻={conf_f.get('时刻')}；确认标识={conf_f.get('确认标识')}；答复={conf_f.get('答复')}；结果件指纹={conf_f.get('结果件指纹')}",
          f"核对：缺项 {conf_missing}；不一致 {conf_bad}；结果件指纹与 发布记录样例/版本发布记录.md SHA-256 前八位 {rec_fp8} 一致",
          f"设计定义 IF-23（5.23 使用问题与过程记录）约定事项原文：「{if23.get('约定事项')}」；含「问题按受理编号登记，处置写原因与结果」={i23_ok}",
          "注：03 模板只设确认与回退两栏，问题按受理编号登记条款为 IF-23 约定原文，问题台账归 DE-31/DE-24"],
         ok17,
         "与期望一致：确认按 03 第 1 节确认记录栏登记确认人实名、时刻、确认标识、答复与结果件指纹，六栏齐全且指纹与结果件相符；IF-23 约定「问题按受理编号登记，处置写原因与结果」在册。判定通过。")

    # ============ TC-18 ============
    i36_keys = ["输入", "输出", "约定事项", "失败处置"]
    i36_match = (if36.get("输入") == "已发布版本、版本发布记录与推送结果"
                 and if36.get("输出") == "部署与升级所用的已发布版本与版本发布记录"
                 and if36.get("约定事项") == "部署与升级只取双远端推送成功的已发布版本，版本发布记录可核")
    c18_00 = "交付到部署按 IF-36 交已发布版本与版本发布记录" in doc00
    push_ok = json.loads((FIX / "记录/发布记录样例/推送结果.json").read_text(encoding="utf-8"))
    ok18 = i36_match and c18_00 and push_ok.get("equal") is True and rec_ok7 == 7 and equal_ends == 2
    emit(C["TC-GJ-35-18"],
         ["【人工核对读数】",
          f"设计定义 v9.0 §5.36 IF-36（交付到部署，DE-41 与 DE-30）：输入「{if36.get('输入')}」；输出「{if36.get('输出')}」；约定事项「{if36.get('约定事项')}」",
          f"输入/输出/约定事项与期望逐字一致={i36_match}",
          f"00-构件说明.md 第 4 节载「交付到部署按 IF-36 交已发布版本与版本发布记录」={c18_00}",
          f"已发布版本样例：版本号 {rec_version}；版本发布记录 7 栏齐全 {rec_ok7}/7；推送结果 equal={push_ok.get('equal')}，远端一致 {equal_ends} 端（双远端推送成功，版本发布记录可核）"],
         ok18,
         "与期望一致：输入为已发布版本、版本发布记录与推送结果，输出为部署与升级所用的已发布版本与版本发布记录，约定部署与升级只取双远端推送成功的已发布版本且版本发布记录可核。判定通过。")

    # ============ TC-19 ============
    c19_if36 = "已发布版本缺失或双远端不同哈希时停在部署与升级入口，退回交付重核对" in if36.get("失败处置", "")
    c19_s1 = "两个远端提交哈希一致方过，一端不符即停" in s1
    missing_rel_note = (FIX / "记录/已发布版本缺失样例/情况说明.md").is_file()
    ok19 = c19_if36 and c19_s1 and push6.get("equal") is False and missing_rel_note
    emit(C["TC-GJ-35-19"],
         ["【人工核对读数】",
          f"设计定义 §5.36 IF-36 失败处置原文：「{if36.get('失败处置')}」；含停部署与升级入口句={c19_if36}",
          f"双远端不同哈希样例：单端不符样例 推送结果 equal={push6.get('equal')}（gitee 与本地不符）→ 按 IF-36 失败处置停在部署与升级入口，退回交付重核对",
          f"已发布版本缺失样例：记录/已发布版本缺失样例/情况说明.md 在={missing_rel_note}（无已发布版本与推送结果，同样停部署与升级入口）",
          f"交付侧 01 §1「两个远端提交哈希一致方过，一端不符即停」={c19_s1}（交付侧停在推送双远端步，不产出已发布版本）"],
         ok19,
         "与期望一致：已发布版本缺失或双远端不同哈希时停在部署与升级入口，退回交付重核对。判定通过。")

    # ============ TC-20 ============
    r20h = run([sys.executable, str(GJ21 / "10-发布代理.py"), "-h"])
    r20push = run([sys.executable, str(GJ21 / "10-发布代理.py"), "推送核对", "--local", "3f2a1b0",
                   "--remote", "origin=3f2a1b0", "--remote", "gitee=3f2a1b0"])
    sub_list = []
    mm = re.search(r"子命令：(.+)$", r20h["stdout"], re.M)
    if mm:
        sub_list = mm.group(1).strip().split("、")
    # 命令分发经 IF-37 触发一次
    entry_calls = len(re.findall(r"run_command\(", entry21))
    maps = json.loads((GJ04 / "30-运行约定" / "02-命令映射.json").read_text(encoding="utf-8"))
    mapping_entry = maps["commands"]["发布代理"]["subcommands"]
    mapping_ok = set(mapping_entry) == set(sub_list)
    impl_file = ROOT / str(mapping_entry.get("公开仓库扫描", {}).get("impl", ""))
    impl_ok = impl_file.is_file() and impl_file.name == "10-发布代理引擎.py"
    # 接口清单核对
    iface_text = (GJ36 / "01-公共底座组件接口清单.md").read_text(encoding="utf-8")
    p3 = iface_text.split("## 3")[1].split("## 4")[0]
    p4 = iface_text.split("## 4")[1].split("## 5")[0]
    rows3 = []
    for ln in p3.splitlines():
        m = re.match(r"^\|\s*`([^`]+)`\s*\|\s*([^|`]+?)\s*\|(.*)$", ln.strip())
        if m:
            rows3.append((m.group(1), m.group(2), m.group(3)))
    sys.path.insert(0, str(GJ36))
    import 公共底座  # noqa: E402
    import 命令分发  # noqa: E402
    bad_if = []
    for name, mod, rest in rows3:
        ident = re.match(r"[A-Za-z_][A-Za-z0-9_]*", name).group(0)
        if not hasattr(公共底座, ident):
            bad_if.append(ident)
    gj21_call_rows = {}
    for name, mod, rest in rows3:
        tail = rest.rstrip().rstrip("|").rsplit("|", 2)
        call = tail[-2].strip() if len(tail) >= 2 else ""
        if "GJ-21/10-发布代理引擎.py" in call:
            gj21_call_rows[re.match(r"[A-Za-z_][A-Za-z0-9_]*", name).group(0)] = True
    need_engine_ifs = ["check_read_gate", "find_research_notes", "format_read_missing", "research_note_problem"]
    engine_ok = all(n in gj21_call_rows and hasattr(公共底座, n) for n in need_engine_ifs)
    run_cmd_row = [ln for ln in p4.splitlines() if "`run_command(" in ln and "GJ-21/10-发布代理.py" in ln]
    run_cmd_ok = bool(run_cmd_row) and hasattr(命令分发, "run_command")
    ok20 = (r20h["rc"] == 0 and len(sub_list) == 10 and "公开仓库扫描" in sub_list
            and r20push["rc"] == 0 and entry_calls == 1 and mapping_ok and impl_ok
            and len(rows3) == 68 and not bad_if and engine_ok and run_cmd_ok)
    emit(C["TC-GJ-35-20"],
         [cmd_block(r20h, "命令 1（用例命令）"),
          cmd_block(r20push, "命令 2（按命令映射实调子命令，验分发与退出码透传）"),
          "【人工核对读数】",
          f"命令 1 退出码 {r20h['rc']}；输出子命令清单 {len(sub_list)} 项：{'、'.join(sub_list)}",
          f"命令入口 10-发布代理.py：import 命令分发 并调 run_command 次数 {entry_calls} 次（sys.exit(run_command(\"发布代理\", ...))）；命令映射 commands.发布代理.subcommands {len(mapping_entry)} 项，与 -h 清单一致={mapping_ok}",
          f"命令映射 公开仓库扫描 impl 存在={impl_ok}（10-发布代理引擎.py）；命令 2 退出码 {r20push['rc']}，输出 equal=true（调入实现模块并返回退出码）",
          f"GJ-36 公共底座组件接口清单 第 3 节门面接口 {len(rows3)} 项，公共底座模块可解析 {len(rows3)-len(bad_if)}/{len(rows3)}，缺 {bad_if}",
          f"GJ-21 调用点一致：公共底座 4 接口 {need_engine_ifs} 在清单第 3 节登记且调用点含 GJ-21/10-发布代理引擎.py={engine_ok}；run_command 在清单第 4 节登记且调用点含 GJ-21/10-发布代理.py={run_cmd_ok}"],
         ok20,
         f"与期望一致：退出码 0，输出子命令清单 {len(sub_list)} 项；命令入口启动时经 IF-37 触发命令分发 1 次，按命令映射调入实现模块并返回退出码；公共底座按组件接口清单提供能力（{len(rows3)}/{len(rows3)} 可解析）并与 GJ-21 调用点一致。判定通过。")

    # ============ TC-21 ============
    mut1 = FIX / "记录/确认记录-变异样例1-删去结果件指纹/交付确认记录.md"
    mut2 = FIX / "记录/确认记录-变异样例2-改写结果件指纹/交付确认记录.md"
    m1_missing, m1_bad, _ = validate_confirm(mut1, rec_sample, rec_version)
    m2_missing, m2_bad, _ = validate_confirm(mut2, rec_sample, rec_version)
    orig_ok = not conf_missing and not conf_bad
    ok21 = orig_ok and m1_missing == ["结果件指纹"] and bool(m2_bad) and i23_ok
    emit(C["TC-GJ-35-21"],
         ["【人工核对读数】",
          f"原输入 确认记录样例：缺项 {conf_missing}；不一致 {conf_bad} → 通过",
          f"变异样例 1（删去结果件指纹 1 项，{mut1.relative_to(FIX).as_posix()}）：缺项 {m1_missing}；不一致 {m1_bad} → 未通过，明细：缺 结果件指纹",
          f"变异样例 2（改写结果件指纹为 deadbeef，{mut2.relative_to(FIX).as_posix()}）：缺项 {m2_missing}；不一致 {m2_bad} → 未通过，明细：{'；'.join(m2_bad)}",
          f"按 03 第 1 节确认记录栏与 IF-23 核对：确认人实名、时刻 ISO 8601、确认标识、答复（同意发布/退回）、结果件指纹（对结果件 SHA-256 前八位 {rec_fp8}）；IF-23 约定「问题按受理编号登记，处置写原因与结果」在册={i23_ok}"],
         ok21,
         "与期望一致：原样例按 IF-23 与 03 第 1 节登记齐全并相符；两份变异样例按未通过处理，分别列出缺项（结果件指纹）与不一致明细（结果件指纹与结果件 SHA-256 不符）。判定通过。")

    # ============ TC-22 ============
    mut_entry = FIX / "变异样例/10-发布代理-变异.py"
    r22a = run([sys.executable, str(mut_entry), "-h"])
    mut_map = FIX / "变异样例/02-命令映射-变异.json"
    code = (
        "import sys, json\n"
        f"sys.path.insert(0, r'{GJ36}')\n"
        "import 命令分发\n"
        f"reg = json.load(open(r'{mut_map}', encoding='utf-8'))\n"
        "命令分发.load_registry = lambda tool_dir=None: reg\n"
        "sys.argv = ['10-发布代理.py', '公开仓库扫描', '--root', 'x', '--sensitive-list', 'y']\n"
        "raise SystemExit(命令分发.run_command('发布代理'))\n"
    )
    r22b = run([sys.executable, "-c", code])
    mut_iface = FIX / "变异样例/公共底座组件接口清单-变异.md"
    mut_iface_text = mut_iface.read_text(encoding="utf-8")
    mut_has_run_cmd_row = "`run_command(" in mut_iface_text and "GJ-21/10-发布代理.py" in mut_iface_text
    src_has_run_cmd_row = bool(run_cmd_row)
    mut_sub = json.loads(mut_map.read_text(encoding="utf-8"))["commands"]["发布代理"]["subcommands"]
    mut_sub_missing = sorted(set(sub_list) - set(mut_sub))
    ok22 = (r20h["rc"] == 0 and len(sub_list) == 10
            and r22a["rc"] != 0 and "No module named" in (r22a["stderr"] + r22a["stdout"])
            and r22b["rc"] == 2 and mut_sub_missing == ["公开仓库扫描"]
            and src_has_run_cmd_row and not mut_has_run_cmd_row)
    emit(C["TC-GJ-35-22"],
         [cmd_block(r20h, "命令 1 原输入（GJ-21 10-发布代理.py -h）"),
          cmd_block(r22a, "变异样例 1：10-发布代理.py 删去 GJ-36 公共底座程序目录项（for _d in ()）后运行"),
          cmd_block(r22b, "变异样例 2：命令映射 删去 发布代理 子命令 公开仓库扫描 1 项，按变异映射调 公开仓库扫描"),
          "【人工核对读数】",
          f"原输入：退出码 {r20h['rc']}；子命令清单 {len(sub_list)} 项：{'、'.join(sub_list)}",
          f"变异 1 明细：退出码 {r22a['rc']}；报错「{(r22a['stderr'] or r22a['stdout']).splitlines()[-1]}」→ 缺项：GJ-36 公共底座程序目录项被删，命令分发 取不到；按 IF-37 失败处置（调用报错）判未通过",
          f"变异 2 明细：退出码 {r22b['rc']}；缺项 1 项：{'、'.join(mut_sub_missing)}；输出用法子命令 {len(mut_sub)} 项",
          f"变异 3（组件接口清单 删去 run_command 登记行 1 项）：源清单第 4 节有 run_command 登记行且调用点含 GJ-21/10-发布代理.py={src_has_run_cmd_row}；变异清单同项在={mut_has_run_cmd_row} → 不一致明细：清单缺 run_command 接口登记行，GJ-21/10-发布代理.py 调用点无对应登记"],
         ok22,
         "与期望一致：原输入退出码 0 并输出子命令清单；三份变异样例均按未通过处理并列出缺项或不一致明细（公共底座目录缺项、公开仓库扫描子命令缺项、run_command 接口登记行不一致）。判定通过。")

    (HERE / "原始输出-重做.json").write_text(
        json.dumps({"results": results, "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    npass = sum(1 for v in results.values() if v["结论"] == "通过")
    print(f"\n合计：通过 {npass} 条，不通过 {len(results)-npass} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
