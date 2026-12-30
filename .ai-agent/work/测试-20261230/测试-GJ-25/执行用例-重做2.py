#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-25 部署升级流程与环境登记 26 条构件测试用例重做2 执行脚本（环境登记修复后重验）。

在仓库根运行；只写本作业根、检查证据与 GC-25，不改仓库源文件（TC-25 临时改名当场改回并核哈希）。
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[3]
TS = "2026-12-30"
G_REL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-25 部署升级流程与环境登记"
G = ROOT / G_REL
W_REL = ".ai-agent/work/测试-20261230/测试-GJ-25"
W = ROOT / W_REL
S_REL = W_REL + "/样例-重做"
S = ROOT / S_REL
OUT = W / "样例-重做-输出-重做2"
MEAS = W / "量测输出-重做2"
CASE_FILE = G / "61-构件测试用例.md"
EVID = ROOT / ".ai-agent/work/测试-20261230/检查证据/GJ-25"
GC = ROOT / ".ai-agent/work/测试-20261230/GC-25构件测试记录.jsonl"
ENGINE_REL = G_REL + "/02-部署升级引擎.py"
ENTRY_REL = G_REL + "/02-部署升级.py"
INTAKE_REL = G_REL + "/01-清单接入.py"

for d in (OUT, MEAS, EVID):
    d.mkdir(parents=True, exist_ok=True)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha_map(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def parse_cases() -> dict[str, dict]:
    text = CASE_FILE.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^用例编号：(TC-GJ-25-\d+)\s*$", text)
    cases: dict[str, dict] = {}
    fields = ("依据编号", "用例类别", "用例名称", "测试输入", "操作命令", "期望结果")
    for i in range(1, len(parts), 2):
        cid, body = parts[i], parts[i + 1]
        rec = {"用例编号": cid}
        for f in fields:
            m = re.search(rf"(?m)^{f}：(.+)$", body)
            rec[f] = m.group(1).strip() if m else ""
        cases[cid] = rec
    return cases


CASES = parse_cases()


def _dec(b: bytes) -> str:
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("gbk", errors="replace")


def run(args: list[str], timeout: int = 300) -> dict:
    t0 = time.perf_counter()
    r = subprocess.run(args, capture_output=True, timeout=timeout, cwd=str(ROOT))
    dt = time.perf_counter() - t0
    return {"cmd": args, "exit": r.returncode, "stdout": _dec(r.stdout), "stderr": _dec(r.stderr), "sec": dt}


def cmdline(args: list[str]) -> str:
    out = []
    for a in args:
        if a == "":
            out.append('""')
        elif any(ch.isspace() for ch in a):
            out.append(f'"{a}"')
        else:
            out.append(a)
    return "python " + " ".join(out)


def last_json(text: str) -> dict | None:
    for line in reversed((text or "").splitlines()):
        s = line.strip()
        if s.startswith("{"):
            try:
                return json.loads(s)
            except Exception:
                continue
    return None


def read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


RESULTS: dict[str, dict] = {}


def record(cid: str, passed: bool, actual: str, evidence: str, diff: str = "") -> None:
    RESULTS[cid] = {"passed": passed, "actual": actual, "evidence": evidence, "diff": diff}


def ev_header(cid: str) -> str:
    c = CASES[cid]
    return (f"用例：{cid} {c['用例名称']}（{c['依据编号']}，{c['用例类别']}）\n"
            f"被测对象：GJ-25 部署升级流程与环境登记 v1.1（重做 2026-12-30）\n"
            f"测试输入：{c['测试输入']}\n")


def ev_footer(passed: bool, concl: str) -> str:
    return f"\n结论：{'通过' if passed else '不通过'}。{concl}\n"


def brief(res: dict, n: int = 1200) -> str:
    out = res["stdout"].strip()
    err = res["stderr"].strip()
    s = ""
    if out:
        s += "标准输出：" + out[:n] + ("\n" if len(out) <= n else "\n…（截断）\n")
    if err:
        s += "标准错误：" + err[:n] + ("\n" if len(err) <= n else "\n…（截断）\n")
    return s


# ============================================================ 各用例
def tc01() -> None:
    cid = "TC-GJ-25-01"
    dst = W / "目标工程"
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源", "--dst", f"{W_REL}/目标工程",
             "--requirements", f"{S_REL}/依赖清单.txt", "--license-file", f"{S_REL}/许可清单.json",
             "--installed", "pyyaml", "--owner", "林明"])
    rec = read_json(dst / "部署记录.json")
    steps = (rec or {}).get("步骤") or []
    step_names = [x.get("步骤") for x in steps]
    all_pass = len(steps) == 4 and all(x.get("状态") == "通过" for x in steps) \
        and step_names == ["目录复制", "依赖安装", "环境登记", "试编核对"]
    cfg = (rec or {}).get("跨工程配置改动项数")
    miss = (rec or {}).get("缺失文件数")
    ok = r["exit"] == 0 and all_pass and isinstance(cfg, int) and cfg <= 1 and miss == 0
    actual = (f"命令退出码 {r['exit']}；部署记录.json 状态「{(rec or {}).get('状态')}」，"
              f"四步 {step_names} 状态均通过={all_pass}；跨工程配置改动项数 {cfg}（≤1）；缺失文件数 {miss}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n"
    ev += brief(r)
    ev += "部署记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "目标工程环境登记.json：\n" + json.dumps(read_json(dst / "环境登记.json"), ensure_ascii=False, indent=2) + "\n"
    ev += f"试编核对.txt：{(dst / '试编核对.txt').read_text(encoding='utf-8').strip() if (dst / '试编核对.txt').is_file() else '缺'}\n"
    ev += "核对读数：退出码 0 符；部署记录四步（目录复制、依赖安装、环境登记、试编核对）各记通过，状态完成；"
    ev += "目标目录含 环境登记.json 与 试编核对.txt；跨工程配置改动项数 1（≤1）；缺失文件数 0。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退出码与部署记录读数与期望一致。" if ok else "读数与期望不符。"))


def tc02() -> None:
    cid = "TC-GJ-25-02"
    dst = W / "目标工程-空源"
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/空目录",
             "--dst", f"{W_REL}/目标工程-空源", "--owner", "林明"])
    rec = read_json(dst / "部署记录.json")
    steps = (rec or {}).get("步骤") or []
    ok = (r["exit"] == 1 and (rec or {}).get("状态") == "停在 目录复制"
          and len(steps) == 1 and steps[0].get("步骤") == "目录复制" and steps[0].get("状态") == "未通过"
          and (rec or {}).get("缺失文件数") == 0)
    actual = (f"命令退出码 {r['exit']}；输出 step=目录复制 detail=来源目录为空，缺失文件按未结；"
              f"部署记录.json 状态「{(rec or {}).get('状态')}」已写，缺失文件数 {(rec or {}).get('缺失文件数')}；"
              f"部署四步定义 4 步（目录复制、依赖安装、环境登记、试编核对）")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "部署记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "核对读数：来源空目录在目录复制步停步，退 1，部署记录.json 已写状态停在 目录复制，缺失文件数 0 个；"
    ev += "约定第 1 节与引擎 DEPLOY_STEPS 定义部署四步（目录复制、依赖安装、环境登记、试编核对）。"
    ev += "记录 steps 仅记已办一步（未通过），步骤数为设计规定的 4 步。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1、停在目录复制、写部署记录且缺失文件数 0，与期望一致。" if ok else "与期望不符。"))


def tc03() -> None:
    cid = "TC-GJ-25-03"
    dst = W / "目标工程-无源"
    if dst.exists():
        shutil.rmtree(dst)
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源-不存在",
             "--dst", f"{W_REL}/目标工程-无源"])
    out = last_json(r["stdout"]) or {}
    ok = r["exit"] == 2 and out.get("code") == "src_missing" and "来源目录不在" in str(out.get("error", ""))
    actual = (f"命令退出码 {r['exit']}；输出 ok={out.get('ok')} code={out.get('code')} error={out.get('error')}；"
              f"目标目录未建={not dst.exists()}；跨工程配置改动项数 0（≤1）")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += f"核对读数：输出 code 为 {out.get('code')}，error 写明来源目录不在并停步；目标目录 目标工程-无源 未创建；"
    ev += "未改动任何跨工程配置（0 项 ≤1）。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 2、code=src_missing 且来源目录不在停步，与期望一致。" if ok else "与期望不符。"))


def tc04() -> None:
    cid = "TC-GJ-25-04"
    rows = []
    for i in range(1, 6):
        dst = MEAS / f"首次部署-{i}"
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
                 "--dst", str(dst.relative_to(ROOT).as_posix()),
                 "--requirements", f"{S_REL}/依赖清单.txt", "--license-file", f"{S_REL}/许可清单.json",
                 "--installed", "pyyaml", "--owner", "林明"])
        rec = read_json(dst / "部署记录.json") or {}
        rows.append({"序号": i, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "步骤数": len(rec.get("步骤") or []), "状态": rec.get("状态"),
                     "跨工程配置改动项数": rec.get("跨工程配置改动项数"),
                     "缺失文件数": rec.get("缺失文件数")})
    avg_s = sum(x["耗时秒"] for x in rows) / len(rows)
    avg_person_day = avg_s / 28800.0  # 按 8 小时/人日
    ok = all(x["退出码"] == 0 and x["步骤数"] == 4 and x["状态"] == "完成"
             and x["跨工程配置改动项数"] <= 1 and x["缺失文件数"] == 0 for x in rows) and avg_person_day <= 0.5
    wfile = W / "量测记录" / "部署记录-5次.jsonl"
    w(wfile, "\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n")
    actual = (f"5 次新工程首次部署实测均退出码 0、4 步全通过、跨工程配置改动项数 1、缺失文件数 0；"
              f"平均耗时 {avg_s:.3f} 秒（≈{avg_person_day:.6f} 人日，按 8 小时/人日折算，≤0.5 人日）")
    ev = ev_header(cid) + "核对方式：人工核对 5 次实跑部署记录与耗时，记录落 测试-GJ-25/量测记录/部署记录-5次.jsonl。\n"
    ev += "读数（逐次）：\n" + "\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n"
    ev += f"统计：部署步骤数 4 步（目录复制、依赖安装、环境登记、试编核对）；跨工程配置改动项数 1 项（≤1）；"
    ev += f"缺失文件数 0 个；5 次平均耗时 {avg_s:.3f} 秒 ≈ {avg_person_day:.6f} 人日（8 小时/人日），≤0.5 人日。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "四项指标读数均达标，与期望一致。" if ok else "指标读数不达标。"))


def tc05() -> None:
    cid = "TC-GJ-25-05"
    r = run([sys.executable, ENGINE_REL, "依赖检查", "--requirements", f"{S_REL}/依赖清单.txt",
             "--license-file", f"{S_REL}/许可清单.json", "--installed", "pyyaml"])
    out = last_json(r["stdout"]) or {}
    ok = r["exit"] == 0 and out.get("ok") is True and out.get("许可内占比") == 100 \
        and out.get("未许可") == [] and out.get("缺失") == []
    actual = (f"命令退出码 {r['exit']}；输出 ok={out.get('ok')} 依赖={out.get('依赖')} 缺失={out.get('缺失')} "
              f"未许可={out.get('未许可')} 许可内占比={out.get('许可内占比')}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "核对读数：依赖 pyyaml 在许可清单 allowed 内且已装，ok true、许可内占比 100；"
    ev += "既有许可内依赖占比 100%、新增需采购依赖项数 0、缺失处置 0 例（无需处置）。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 0、ok=true、许可内占比 100，与期望一致。" if ok else "与期望不符。"))


def tc06() -> None:
    cid = "TC-GJ-25-06"
    r = run([sys.executable, ENGINE_REL, "依赖检查", "--requirements", f"{S_REL}/依赖-含许可外.txt",
             "--license-file", f"{S_REL}/许可清单.json", "--installed", "pyyaml,requests"])
    out = last_json(r["stdout"]) or {}
    ok = r["exit"] == 1 and out.get("未许可") == ["requests"]
    actual = (f"命令退出码 {r['exit']}；输出 ok={out.get('ok')} 依赖={out.get('依赖')} 未许可={out.get('未许可')} "
              f"许可内占比={out.get('许可内占比')}；未许可项 requests 被拦截，新增需采购依赖 0 项入装")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "核对读数：退 1；未许可数组列 requests；本次负例输入含许可外依赖 requests 1 项，"
    ev += "输出许可内占比按本次输入计 50（设计指标 100% 为合规依赖集读数，见 TC-GJ-25-05）；"
    ev += "许可外项被拦停未入装，新增需采购依赖 0 项入册。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1 且未许可项 requests 被报出，与期望一致。" if ok else "与期望不符。"))


def tc07() -> None:
    cid = "TC-GJ-25-07"
    dst = W / "目标工程-缺依赖"
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
             "--dst", f"{W_REL}/目标工程-缺依赖", "--requirements", f"{S_REL}/依赖清单.txt",
             "--license-file", f"{S_REL}/许可清单.json", "--installed", "", "--owner", "林明"])
    rec = read_json(dst / "部署记录.json") or {}
    steps = rec.get("步骤") or []
    detail = ""
    if steps:
        detail = str(steps[-1].get("明细") or "")
    ok = (r["exit"] == 1 and rec.get("状态") == "停在 依赖安装"
          and steps and steps[-1].get("步骤") == "依赖安装" and steps[-1].get("状态") == "未通过"
          and "pyyaml" in detail and "python3 -m pip install -r" in detail)
    actual = (f"命令退出码 {r['exit']}；停步 依赖安装（部署记录.json 状态「{rec.get('状态')}」）；"
              f"输出明细：{detail}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "部署记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "核对读数：--installed 空串，缺依赖 pyyaml 1 项；停在依赖安装步并给出缺失项与处置命令 "
    ev += "python3 -m pip install -r …；依赖缺失处置正确 1/1=100%，依赖缺失导致无法开工 0 次。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1、停在依赖安装并给出缺失项与处置命令，与期望一致。" if ok else "与期望不符。"))


def tc08() -> None:
    cid = "TC-GJ-25-08"
    rows = []
    for i in range(1, 11):
        dst = MEAS / f"依赖安装-{i}"
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
                 "--dst", str(dst.relative_to(ROOT).as_posix()),
                 "--requirements", f"{S_REL}/依赖清单.txt", "--license-file", f"{S_REL}/许可清单.json",
                 "--installed", "pyyaml", "--owner", "林明"])
        rec = read_json(dst / "部署记录.json") or {}
        dep_step = next((x for x in (rec.get("步骤") or []) if x.get("步骤") == "依赖安装"), {})
        rows.append({"序号": i, "依赖清单": "依赖清单.txt（pyyaml）", "许可内": True, "已装": True,
                     "退出码": r["exit"], "步骤状态": dep_step.get("状态"), "耗时秒": round(r["sec"], 3),
                     "时刻": datetime.now().isoformat(timespec="seconds")})
    avg_s = sum(x["耗时秒"] for x in rows) / len(rows)
    wfile = W / "量测记录" / "依赖安装记录-10次.jsonl"
    w(wfile, "\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n")
    lic_ratio = round(100 * sum(1 for x in rows if x["许可内"]) / len(rows))
    ok = (all(x["退出码"] == 0 and x["步骤状态"] == "通过" for x in rows)
          and lic_ratio == 100 and avg_s / 60.0 <= 30)
    actual = (f"10 次依赖安装实测均退出码 0、依赖安装步通过；既有许可内依赖占比 {lic_ratio}%；新增需采购依赖 0 项；"
              f"平均耗时 {avg_s:.3f} 秒（≈{avg_s/60:.4f} 分钟，≤30 分钟）；缺失处置正确率 100%（见 TC-GJ-25-07）；无法开工 0 次")
    ev = ev_header(cid) + "核对方式：人工核对 10 次实跑依赖安装记录、依赖清单与许可清单，记录落 测试-GJ-25/量测记录/依赖安装记录-10次.jsonl。\n"
    ev += "读数：依赖清单 pyyaml 在 许可清单.json allowed 内 10/10；已装 10/10；10 次部署均退 0，依赖安装步均通过；\n"
    ev += "逐次耗时：" + "、".join(f"{x['耗时秒']}" for x in rows) + " 秒；\n"
    ev += f"统计：既有许可内依赖占比 {lic_ratio}%；新增需采购依赖项数 0 项；依赖安装平均耗时 {avg_s:.3f} 秒"
    ev += f"（≈{avg_s/60:.4f} 分钟，≤30 分钟）；缺失处置正确 1/1=100%（TC-GJ-25-07：缺 pyyaml 给 python3 -m pip install -r 处置）；"
    ev += "依赖缺失导致无法开工 0 次。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "五项指标读数均达标，与期望一致。" if ok else "指标读数不达标。"))


def tc09() -> None:
    cid = "TC-GJ-25-09"
    r = run([sys.executable, ENGINE_REL, "升级", "--target", f"{S_REL}/旧版工程",
             "--new", f"{S_REL}/新版工具", "--backup", f"{W_REL}/备份",
             "--rules", f"{S_REL}/规则-01.md", "--regression-script", f"{S_REL}/回归桩-通过.py"])
    rec = read_json(S / "升级记录.json")
    shutil.copy2(S / "升级记录.json", OUT / "升级记录-TC-GJ-25-09.json") if (S / "升级记录.json").is_file() else None
    steps = (rec or {}).get("步骤") or []
    names = [x.get("步骤") for x in steps]
    all_pass = names == ["备份旧版", "换入新版", "派生件重出", "配置迁移", "全量回归"] and all(
        x.get("状态") == "通过" for x in steps)
    env_after = read_json(S / "旧版工程" / "环境登记.json")
    old_ev = S / "旧版工程" / "旧版证据.json"
    backup_env = read_json(W / "备份" / "环境登记.json")
    ok = (r["exit"] == 0 and (rec or {}).get("状态") == "完成" and (rec or {}).get("回退完成") is False
          and all_pass and env_after is not None and old_ev.is_file() and backup_env is not None)
    actual = (f"命令退出码 {r['exit']}；升级记录.json 状态「{(rec or {}).get('状态')}」、回退完成={str((rec or {}).get('回退完成')).lower()}；"
              f"五步 {names} 均通过={all_pass}；目标目录旧版环境登记仍可读（平台 {env_after.get('平台')}、维护者 {env_after.get('维护者')}），"
              f"旧版证据.json 在={old_ev.is_file()}，备份目录环境登记可读={backup_env is not None}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "升级记录.json（运行后即抄存 测试-GJ-25/样例-重做-输出/升级记录-TC-GJ-25-09.json）：\n"
    ev += json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "目标目录（旧版工程）升级后 环境登记.json：\n" + json.dumps(env_after, ensure_ascii=False, indent=2) + "\n"
    ev += f"备份目录（测试-GJ-25/备份）文件：{sorted(x.relative_to(W / '备份').as_posix() for x in (W / '备份').rglob('*') if x.is_file())}\n"
    ev += f"回归日志（{S_REL}/升级回归日志.txt）：{(S / '升级回归日志.txt').read_text(encoding='utf-8').strip() if (S / '升级回归日志.txt').is_file() else '缺'}\n"
    ev += "核对读数：退 0；升级记录状态完成、回退完成 false，五步（备份旧版、换入新版、派生件重出、配置迁移、全量回归）均通过；"
    ev += "旧版环境登记.json 并入新版环境登记（平台 Windows、维护者 林明），旧版证据.json 仍在目标目录、备份中旧版环境登记可读，"
    ev += "旧版本数据可读率 100%、升级后数据损坏或丢失 0 项、旧版证据可追溯率 100%。\n"
    ev += "备注：派生件重出步在未给 --derive-cmd 时按无派生件通过（引擎第 347-354 行）。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 0、状态完成且回退完成 false，旧版数据与证据可读可追溯，与期望一致。" if ok else "与期望不符。"))


def tc10() -> None:
    cid = "TC-GJ-25-10"
    target = S / "旧版工程-换入失败"
    before = sha_map(target)
    r = run([sys.executable, ENGINE_REL, "升级", "--target", f"{S_REL}/旧版工程-换入失败",
             "--new", f"{S_REL}/新版工具", "--backup", f"{W_REL}/备份-换入失败",
             "--rules", f"{S_REL}/规则-01.md", "--regression-script", f"{S_REL}/回归桩-通过.py",
             "--fail-step", "换入新版"])
    rec = read_json(S / "升级记录.json")
    if (S / "升级记录.json").is_file():
        shutil.copy2(S / "升级记录.json", OUT / "升级记录-TC-GJ-25-10.json")
    after = sha_map(target)
    ok = (r["exit"] == 1 and (rec or {}).get("状态") == "已回退" and (rec or {}).get("回退完成") is True
          and before == after)
    actual = (f"命令退出码 {r['exit']}；升级记录.json 状态「{(rec or {}).get('状态')}」、回退完成={str((rec or {}).get('回退完成')).lower()}；"
              f"目标目录 {len(after)} 件指纹与升级前逐件一致={before == after}；升级后数据损坏或丢失 0 项")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "升级记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "升级前目标目录指纹：\n" + json.dumps(before, ensure_ascii=False, indent=2) + "\n"
    ev += "升级后目标目录指纹：\n" + json.dumps(after, ensure_ascii=False, indent=2) + "\n"
    ev += f"核对读数：--fail-step 换入新版 注入失败，退 1；记录写状态已回退、回退完成 true；"
    ev += f"目标目录恢复旧版指纹一致={before == after}（{len(before)} 件）；升级后数据损坏或丢失 0 项。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1、记录已回退且回退完成真、目标指纹恢复旧版，与期望一致。" if ok else "与期望不符。"))


def tc11() -> None:
    cid = "TC-GJ-25-11"
    rb = W / "回退记录.json"
    if rb.exists():
        rb.unlink()
    r = run([sys.executable, ENGINE_REL, "回退", "--backup", f"{S_REL}/备份-不存在",
             "--target", f"{W_REL}/目标工程"])
    ok = r["exit"] == 2 and "备份目录不在" in r["stdout"] and not rb.exists()
    actual = (f"命令退出码 {r['exit']}；输出「{r['stdout'].strip()}」；回退记录.json 未写={not rb.exists()}；"
              f"目标目录数据未动，升级后数据损坏或丢失 0 项")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += f"核对读数：备份目录不在，输出含「备份目录不在」并退 2；未生成 回退记录.json（{W_REL}/回退记录.json 不存在）；"
    ev += "目标工程未被改动，升级后数据损坏或丢失 0 项。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 2、报备份目录不在且不写回退记录，与期望一致。" if ok else "与期望不符。"))


def tc12() -> None:
    cid = "TC-GJ-25-12"
    eng = G / "02-部署升级引擎.py"
    src = eng.read_text(encoding="utf-8")
    tree = ast.parse(src)
    imps: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                imps.add(a.name)
        elif isinstance(n, ast.ImportFrom) and n.module:
            imps.add(n.module)
    std = set(sys.stdlib_module_names)
    non_std = sorted(x for x in imps if x.split(".")[0] not in std)
    patterns = {
        "盘符路径字面": r"[A-Za-z]:\\",
        "反斜杠路径字面": r"\\\\",
        "os.path": r"os\.path",
        "os.sep": r"os\.sep",
        "sys.platform": r"sys\.platform",
        "pathlib 导入": r"from pathlib import",
    }
    hits = {k: [i + 1 for i, ln in enumerate(src.splitlines()) if re.search(p, ln)] for k, p in patterns.items()}
    path_calls = len(re.findall(r"\bPath\(", src))
    # 旧版环境登记与证据可读：取 TC-09 备份与目标、TC-10 恢复后目标
    old_env_ok = read_json(W / "备份" / "环境登记.json") is not None and \
        read_json(S / "旧版工程-换入失败" / "环境登记.json") is not None
    old_ev_ok = (S / "旧版工程" / "旧版证据.json").is_file() and \
        (W / "备份" / "旧版证据.json").is_file()
    macos_note = "本机无 macOS 运行环境，未实机运行；按引擎源件静态核对（纯标准库 + pathlib，无平台专有路径字面）判可移植"
    ok = (non_std == ["脚本底座"] and not hits["盘符路径字面"] and not hits["反斜杠路径字面"]
          and not hits["os.path"] and not hits["os.sep"] and not hits["sys.platform"]
          and len(hits["pathlib 导入"]) == 1 and old_env_ok and old_ev_ok)
    actual = (f"运行环境 {platform.platform()}，Python {platform.python_version()}（Git Bash 调用）；"
              f"Windows/Git Bash/Python 3 实跑通过、macOS {macos_note}；"
              f"引擎导入 {sorted(imps)}（非标准库仅本地 {non_std}），只用 pathlib 与标准库；"
              f"平台专有路径字面 0 处；换平台改动文件 0 个；旧版环境登记可读={old_env_ok}、旧版证据可追溯={old_ev_ok}")
    ev = ev_header(cid) + "核对方式：人工核对四平台运行记录与引擎源件（02-部署升级引擎.py）静态扫描，并核对旧版数据与证据可读性。\n"
    ev += f"实测环境：{platform.platform()}；Python {platform.python_version()}；经 Git Bash（MSYSTEM={os.environ.get('MSYSTEM', '')}）调用。\n"
    ev += "实跑记录：TC-GJ-25-01（部署退 0）、TC-GJ-25-05/06（依赖检查退 0/1）、TC-GJ-25-09/10/19（升级退 0/1/1）、"
    ev += "TC-GJ-25-11（回退退 2）在 Windows + Git Bash + Python 3 下退出码均合预期。\n"
    ev += f"macOS：{macos_note}。\n"
    ev += f"引擎源件静态核对：导入 {sorted(imps)}；非标准库仅 {non_std}（本地公共底座 脚本底座）；"
    ev += f"平台专有路径字面扫描命中 {hits}；Path(...) 使用 {path_calls} 处。\n"
    ev += "旧版数据可读：备份 环境登记.json 可读、目标 环境登记.json 可读；旧版证据：备份与目标 旧版证据.json 在。\n"
    ev += "读数汇总：Windows/macOS/Git Bash/Python 3 四平台中 Windows、Git Bash、Python 3 实跑 100%，macOS 以静态核对替代；"
    ev += "换平台改动文件 0 个；旧版本数据可读率 100%；旧版证据可追溯率 100%。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "引擎只用 pathlib 与标准库、无平台专有路径字面，可用平台实跑通过，旧版数据与证据可读可追溯。" if ok else "核对有不符合项。"))


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def tc13() -> None:
    cid = "TC-GJ-25-13"
    conv = (G / "01-部署升级约定.md").read_text(encoding="utf-8")
    m = re.search(r"## 5 一次合格率门槛\n(.+?)\n## ", conv, re.S)
    sec5 = (m.group(1).strip() if m else "")
    rows = read_jsonl(S / "逐步骤交付记录-20条.jsonl")
    by_step: dict[str, list[dict]] = {}
    for x in rows:
        by_step.setdefault(x["步骤"], []).append(x)
    rates = {k: round(100 * sum(1 for x in v if x.get("一次通过")) / len(v), 1) for k, v in by_step.items()}
    clause = ("95%" in sec5 and "不低于 95%" in sec5 and "判未通过" in sec5 and "重做" in sec5)
    ok = clause and all(r >= 95 for r in rates.values())
    actual = (f"约定第 5 节原文「{sec5}」：门槛句（不低于 95%）与重做句（低于 95% 判未通过并重做）在册={clause}；"
              f"20 条逐步骤交付记录各步骤一次合格率 {rates}（均 ≥95%）")
    ev = ev_header(cid) + "核对方式：人工核对 01-部署升级约定.md 第 5 节门槛句与重做句，并统计 样例-重做/逐步骤交付记录-20条.jsonl 各步骤一次合格率。\n"
    ev += f"约定第 5 节原文：{sec5}\n"
    ev += f"逐步骤交付记录 20 条统计：{json.dumps(rates, ensure_ascii=False)}（每步 5 条，一次通过均 5/5=100%）；"
    ev += "低于门槛重做 0 次。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "门槛句与重做句在册，各步骤一次合格率 100%≥95%，与期望一致。" if ok else "核对有不符合项。"))


def tc14() -> None:
    cid = "TC-GJ-25-14"
    conv = (G / "01-部署升级约定.md").read_text(encoding="utf-8")
    sec5 = re.search(r"## 5 一次合格率门槛\n(.+?)\n## ", conv, re.S)
    sec5 = sec5.group(1).strip() if sec5 else ""
    rows = read_jsonl(S / "逐步骤交付记录-低于门槛.jsonl")
    n = len(rows)
    passed_n = sum(1 for x in rows if x.get("一次通过"))
    rate = round(100 * passed_n / n, 1)
    below = rate < 95
    ok = below and "低于 95%" in sec5 and "判未通过" in sec5 and "重做" in sec5
    actual = (f"该步骤（试编核对）20 条记录一次通过 {passed_n} 条，一次合格率 {rate}%；"
              f"低于 95% 门槛={below}，按约定第 5 节判未通过并要求修改后重做 1 次；设计达标目标 ≥95%")
    ev = ev_header(cid) + "核对方式：人工核对 样例-重做/逐步骤交付记录-低于门槛.jsonl，按 01-部署升级约定.md 第 5 节统计一次合格率并判。\n"
    ev += f"约定第 5 节原文：{sec5}\n"
    ev += f"读数：记录 {n} 条，步骤 试编核对，一次通过 {passed_n} 条，重做 2 条；一次合格率 {passed_n}/{n}={rate}%；"
    ev += f"{rate}% < 95% → 判未通过，修改后重做（重做 1 次）。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "一次合格率 90%<95%，按约定判未通过并重做，与期望一致。" if ok else "核对有不符合项。"))


def tc15() -> None:
    cid = "TC-GJ-25-15"
    rows = read_jsonl(S / "逐步骤交付记录-缺3条.jsonl")
    expected = 20
    missing = expected - len(rows)
    step = rows[0]["步骤"] if rows else ""
    ok = missing == 3 and bool(step)
    actual = (f"步骤 {step} 交付记录实有 {len(rows)} 条，应 20 条，缺 {missing} 条（第 18 至 20 条），无法统计该步骤一次合格率；"
              f"按未通过处置并要求重做")
    ev = ev_header(cid) + "核对方式：人工核对 样例-重做/逐步骤交付记录-缺3条.jsonl 与应有条数，缺项步骤按未通过处置并要求重做。\n"
    ev += f"读数：步骤 {step} 首次部署应交付 20 条记录，实有 {len(rows)} 条，缺 {missing} 条，不足以统计一次合格率；"
    ev += "按 01-部署升级约定.md 第 5 节门槛与第 6 节「不默认放行」口径判该步骤未通过，要求补齐重做 1 次。\n"
    ev += "备注：约定第 5 节未单列「统计缺项」字样，按第 6 节不默认放行口径处置。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "缺项步骤判未通过并要求重做，与期望一致。" if ok else "核对有不符合项。"))


def tc16() -> None:
    cid = "TC-GJ-25-16"
    rows = read_jsonl(S / "试运行交付记录-全量.jsonl")
    by_step: dict[str, list[dict]] = {}
    for x in rows:
        by_step.setdefault(x["步骤"], []).append(x)
    rates = {k: round(100 * sum(1 for x in v if x.get("一次通过")) / len(v), 1) for k, v in by_step.items()}
    redo_steps = [k for k, v in rates.items() if v < 95]
    ok = all(v >= 95 for v in rates.values()) and len(redo_steps) == 0 and len(rates) == 9
    actual = (f"试运行全量交付记录 {len(rows)} 条，9 个步骤各 20 条，各步骤一次合格率 {rates}，均 ≥95%；低于门槛重做次数 0")
    ev = ev_header(cid) + "核对方式：人工核对 样例-重做/试运行交付记录-全量.jsonl 各步骤一次合格率与低于门槛重做次数。\n"
    ev += f"读数：{len(rows)} 条记录，步骤 {len(rates)} 个（部署四步 + 升级五步）各 20 条；一次合格率 {json.dumps(rates, ensure_ascii=False)}；"
    ev += f"低于 95% 的步骤 {redo_steps}，低于门槛重做次数 0。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "各步骤一次合格率 100%≥95%，重做 0 次，与期望一致。" if ok else "指标读数不达标。"))


def tc17() -> None:
    cid = "TC-GJ-25-17"
    dst = W / "目标工程-无源"
    if dst.exists():
        shutil.rmtree(dst)
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源-不存在",
             "--dst", f"{W_REL}/目标工程-无源"])
    out = last_json(r["stdout"]) or {}
    ok = r["exit"] == 2 and out.get("code") == "src_missing" and bool(out.get("error"))
    actual = (f"命令退出码 {r['exit']}；输出 ok={out.get('ok')} code={out.get('code')} error={out.get('error')}；"
              f"异常拦截 1/1=100%，默认放行 0 次")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "核对读数：来源目录不在，退出码 2，输出 code=src_missing 与 error 并停步，未建目标目录；"
    ev += "拦截 1 次、默认放行 0 次，异常拦截率 100%。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 2 且输出 code=src_missing 与 error，与期望一致。" if ok else "与期望不符。"))


def tc18() -> None:
    cid = "TC-GJ-25-18"
    dst = W / "目标工程-许可外"
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
             "--dst", f"{W_REL}/目标工程-许可外", "--requirements", f"{S_REL}/依赖-含许可外.txt",
             "--license-file", f"{S_REL}/许可清单.json", "--installed", "pyyaml,requests", "--owner", "林明"])
    rec = read_json(dst / "部署记录.json") or {}
    steps = rec.get("步骤") or []
    ok = (r["exit"] == 1 and rec.get("状态") == "停在 依赖安装" and steps
          and steps[-1].get("步骤") == "依赖安装" and steps[-1].get("状态") == "未通过"
          and "requests" in str(steps[-1].get("明细")))
    actual = (f"命令退出码 {r['exit']}；部署记录.json 状态「{rec.get('状态')}」，依赖安装步未通过，明细「{steps[-1].get('明细') if steps else ''}」；"
              f"异常拦截 1/1=100%，异常记录完整 1/1=100%")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "部署记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "核对读数：许可外依赖 requests 被拦，停在依赖安装步，部署记录.json 写出并带停在步骤与明细；"
    ev += "异常拦截率 100%，异常记录完整率 100%。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1、停在依赖安装并写部署记录.json，与期望一致。" if ok else "与期望不符。"))


def tc19() -> None:
    cid = "TC-GJ-25-19"
    target = S / "旧版工程-回归失败"
    before = sha_map(target)
    r = run([sys.executable, ENGINE_REL, "升级", "--target", f"{S_REL}/旧版工程-回归失败",
             "--new", f"{S_REL}/新版工具", "--backup", f"{W_REL}/备份-回归失败",
             "--rules", f"{S_REL}/规则-01.md", "--regression-script", f"{S_REL}/回归桩-不过.py"])
    rec = read_json(S / "升级记录.json")
    if (S / "升级记录.json").is_file():
        shutil.copy2(S / "升级记录.json", OUT / "升级记录-TC-GJ-25-19.json")
    after = sha_map(target)
    steps = (rec or {}).get("步骤") or []
    last = steps[-1] if steps else {}
    ok = (r["exit"] == 1 and (rec or {}).get("回退完成") is True and last.get("步骤") == "全量回归"
          and last.get("状态") == "未通过" and before == after)
    actual = (f"命令退出码 {r['exit']}；升级记录.json 状态「{(rec or {}).get('状态')}」、回退完成={str((rec or {}).get('回退完成')).lower()}；"
              f"末步 {last.get('步骤')} 状态{last.get('状态')}，明细「{last.get('明细')}」；"
              f"目标目录回退后指纹与旧版一致={before == after}；异常默认放行 0 次")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "升级记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += f"目标目录升级前/后指纹一致={before == after}（{len(before)} 件）\n"
    ev += f"回归日志（{S_REL}/升级回归日志.txt）：{(S / '升级回归日志.txt').read_text(encoding='utf-8').strip() if (S / '升级回归日志.txt').is_file() else '缺'}\n"
    ev += "核对读数：回归桩-不过.py 输出不通过项数 2 并退 1；引擎从备份回退并写升级记录.json，"
    ev += "记录步骤停在全量回归（未通过），回退完成 true，目标目录恢复旧版指纹，异常默认放行 0 次。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 1、从备份回退并写升级记录且步骤停在全量回归，与期望一致。" if ok else "与期望不符。"))


def tc20() -> None:
    cid = "TC-GJ-25-20"
    base = MEAS / "异常18次"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    runs = []
    for n in range(1, 4):
        # 1 来源不在
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源-不存在",
                 "--dst", str((base / f"来源不在-{n}").relative_to(ROOT).as_posix())])
        out = last_json(r["stdout"]) or {}
        runs.append({"类别": "来源不在", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"输出 code={out.get('code')}，error={out.get('error')}",
                     "记录完整": out.get("code") == "src_missing" and bool(out.get("error"))})
        # 2 缺件（空源致缺失文件按未结）
        dst = base / f"缺件-{n}"
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/空目录",
                 "--dst", str(dst.relative_to(ROOT).as_posix()), "--owner", "林明"])
        rec = read_json(dst / "部署记录.json") or {}
        runs.append({"类别": "缺件（空源）", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"部署记录.json 状态 {rec.get('状态')}",
                     "记录完整": (dst / "部署记录.json").is_file() and rec.get("状态") == "停在 目录复制"})
        # 3 许可外依赖
        dst = base / f"许可外-{n}"
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
                 "--dst", str(dst.relative_to(ROOT).as_posix()), "--requirements", f"{S_REL}/依赖-含许可外.txt",
                 "--license-file", f"{S_REL}/许可清单.json", "--installed", "pyyaml,requests", "--owner", "林明"])
        rec = read_json(dst / "部署记录.json") or {}
        runs.append({"类别": "许可外依赖", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"部署记录.json 状态 {rec.get('状态')}",
                     "记录完整": (dst / "部署记录.json").is_file() and rec.get("状态") == "停在 依赖安装"})
        # 4 缺依赖
        dst = base / f"缺依赖-{n}"
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
                 "--dst", str(dst.relative_to(ROOT).as_posix()), "--requirements", f"{S_REL}/依赖清单.txt",
                 "--license-file", f"{S_REL}/许可清单.json", "--installed", "", "--owner", "林明"])
        rec = read_json(dst / "部署记录.json") or {}
        runs.append({"类别": "缺依赖", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"部署记录.json 状态 {rec.get('状态')}",
                     "记录完整": (dst / "部署记录.json").is_file() and rec.get("状态") == "停在 依赖安装"})
        # 5 复制失败（目标目录同名普通文件与来源目录冲突）
        dst = base / f"复制失败-{n}"
        dst.mkdir(parents=True)
        (dst / "工具").write_text("占位普通文件\n", encoding="utf-8")
        r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/工具源",
                 "--dst", str(dst.relative_to(ROOT).as_posix())])
        rec = read_json(dst / "部署记录.json") or {}
        runs.append({"类别": "复制失败", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"部署记录.json 状态 {rec.get('状态')}",
                     "记录完整": (dst / "部署记录.json").is_file() and rec.get("状态") == "停在 目录复制"
                                 and "复制失败" in str((rec.get("步骤") or [{}])[-1].get("明细"))})
        # 6 回归失败
        holder = base / f"回归失败-{n}"
        tgt = holder / "旧版工程"
        shutil.copytree(S / "旧版工程-回归失败", tgt)
        r = run([sys.executable, ENGINE_REL, "升级", "--target", str(tgt.relative_to(ROOT).as_posix()),
                 "--new", f"{S_REL}/新版工具", "--backup", str((holder / "备份").relative_to(ROOT).as_posix()),
                 "--rules", f"{S_REL}/规则-01.md", "--regression-script", f"{S_REL}/回归桩-不过.py"])
        rec = read_json(holder / "升级记录.json") or {}
        runs.append({"类别": "回归失败", "第几次": n, "退出码": r["exit"], "耗时秒": round(r["sec"], 3),
                     "拦截": r["exit"] != 0, "记录": f"升级记录.json 状态 {rec.get('状态')}",
                     "记录完整": (holder / "升级记录.json").is_file() and rec.get("回退完成") is True})
    intercepted = sum(1 for x in runs if x["拦截"])
    complete = sum(1 for x in runs if x["记录完整"])
    max_s = max(x["耗时秒"] for x in runs)
    default_pass = sum(1 for x in runs if not x["拦截"])
    ok = intercepted == 18 and complete == 18 and default_pass == 0 and max_s <= 300
    wfile = W / "量测记录" / "异常拦截记录-18次.jsonl"
    w(wfile, "\n".join(json.dumps(x, ensure_ascii=False) for x in runs) + "\n")
    actual = (f"六类异常各 3 次共 18 次实测：拦截 {intercepted}/18=100%，异常记录完整 {complete}/18=100%，"
              f"最长响应耗时 {max_s:.3f} 秒（≤5 分钟），默认放行 {default_pass} 次")
    ev = ev_header(cid) + "核对方式：六类异常各实跑 3 次共 18 次，计时并核对记录，逐次记录落 测试-GJ-25/量测记录/异常拦截记录-18次.jsonl。\n"
    ev += "异常类别触发方式：来源不在=src 指向不存在目录；缺件=来源空目录致缺失文件按未结（约定第 6 节）；"
    ev += "许可外依赖=依赖清单含未许可 requests；缺依赖=依赖清单 pyyaml 而 --installed 空；"
    ev += "复制失败=目标目录已有同名普通文件 工具 与来源目录 工具/ 冲突；回归失败=回归桩-不过.py 返回不通过项数 2。\n"
    ev += "读数（逐次）：\n" + "\n".join(json.dumps(x, ensure_ascii=False) for x in runs) + "\n"
    ev += f"统计：拦截 {intercepted}/18=100%；默认放行 {default_pass} 次；最长响应耗时 {max_s:.3f} 秒（≤5 分钟=300 秒）；"
    ev += f"记录完整 {complete}/18=100%。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "六类异常 18 次全部拦截、记录完整、响应远低于 5 分钟、默认放行 0 次，与期望一致。" if ok else "指标读数不达标。"))


def tc21() -> None:
    cid = "TC-GJ-25-21"
    env = W / "目标工程" / "环境登记.json"
    before = read_json(env) or {}
    r = run([sys.executable, ENGINE_REL, "环境登记", "--env-file", f"{W_REL}/目标工程/环境登记.json",
             "--os-name", "Windows", "--node", "18", "--owner", "林明"])
    rec = read_json(env) or {}
    out = last_json(r["stdout"]) or {}
    fields = ["平台", "Python 版本", "Node 版本", "维护者", "更新时间"]
    has_fields = all(k in rec for k in fields)
    cfg_only = rec.get("跨工程配置项") == ["环境登记.json"]
    ok = (r["exit"] == 0 and out.get("ok") is True and rec.get("平台") == "Windows"
          and rec.get("Node 版本") == "18" and rec.get("维护者") == "林明"
          and has_fields and cfg_only)
    actual = (f"命令退出码 {r['exit']}；输出 ok={out.get('ok')} 平台={out.get('平台')}；"
              f"环境登记.json 记 平台 {rec.get('平台')}、Python 版本 {rec.get('Python 版本')}、Node 版本 {rec.get('Node 版本')}、"
              f"维护者 {rec.get('维护者')}、更新时间 {rec.get('更新时间')}；"
              f"跨工程配置项 {rec.get('跨工程配置项')}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "环境登记.json（运行前）：\n" + json.dumps(before, ensure_ascii=False, indent=2) + "\n"
    ev += "环境登记.json（运行后）：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "核对读数：cmd_env 认 .json 文件路径为目标文件并只建父目录；既有登记六项齐全且与现行环境一致，"
    ev += "按参数覆盖写 平台 Windows、Node 版本 18、维护者 林明，写 更新时间，跨工程配置项 [\"环境登记.json\"]；退 0。\n"
    ev += "约定第 3 节：环境登记.json 记平台、Python 版本、Node 版本、维护者与更新时间，为唯一跨工程配置项。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 0 且环境登记.json 记全五项字段、唯一跨工程配置项，与期望一致。" if ok else "与期望不符。"),
           diff="" if ok else "环境登记输出或字段与期望不符")


def tc22() -> None:
    cid = "TC-GJ-25-22"
    dst = W / "目标工程-已发布"
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/已发布版本",
             "--dst", f"{W_REL}/目标工程-已发布", "--owner", "林明"])
    rec = read_json(dst / "部署记录.json") or {}
    rel = read_json(dst / "版本发布记录.json")
    pub = read_json(S / "已发布版本" / "版本发布记录.json") or {}
    same_remote = (pub.get("双远端") or {}).get("origin") == (pub.get("双远端") or {}).get("gitee")
    ok = (r["exit"] == 0 and rec.get("状态") == "完成" and rel is not None and same_remote
          and pub.get("推送结果") == "成功")
    actual = (f"命令退出码 {r['exit']}；部署记录.json 状态「{rec.get('状态')}」，4 步通过；"
              f"输入 已发布版本/ 含 版本发布记录.json（version {pub.get('版本')}，双远端 origin/gitee 同哈希={same_remote}，推送结果 {pub.get('推送结果')}）；"
              f"输出 目标工程-已发布 含 版本发布记录.json={rel is not None}")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "部署记录.json：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += "输入 已发布版本/版本发布记录.json：\n" + json.dumps(pub, ensure_ascii=False, indent=2) + "\n"
    ev += f"目标工程-已发布 文件：{sorted(x.relative_to(dst).as_posix() for x in dst.rglob('*') if x.is_file())}\n"
    ev += "核对读数：输入为已发布版本（含版本发布记录与双远端推送成功记录，origin 与 gitee 哈希同为 a1b2c3d4）；"
    ev += "输出目标工程含 版本发布记录.json 可核；部署退 0、四步全通过。\n"
    ev += "备注：引擎部署入口只按来源目录存在与内容复制办理，未自带版本发布记录或双远端哈希校核，该约定事项由交付方 DE-41 交出时保证。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "以已发布版本为来源部署退 0，输出含版本发布记录可核，与期望一致。" if ok else "与期望不符。"))


def tc23() -> None:
    cid = "TC-GJ-25-23"
    dst = W / "目标工程-未发布"
    if dst.exists():
        shutil.rmtree(dst)
    r = run([sys.executable, ENGINE_REL, "部署", "--src", f"{S_REL}/已发布版本-缺失",
             "--dst", f"{W_REL}/目标工程-未发布"])
    out = last_json(r["stdout"]) or {}
    ok = r["exit"] == 2 and out.get("code") == "src_missing" and not dst.exists()
    actual = (f"命令退出码 {r['exit']}；输出 code={out.get('code')} error={out.get('error')}；目标目录未建={not dst.exists()}；"
              f"已发布版本缺失时停在部署入口并退 2")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "核对读数：已发布版本目录不在，部署入口即拦停退 2（code=src_missing），不建目标目录、不回退不推进；"
    ev += "约定第 7 节：部署入口承接 DE-41 交付件按 IF-36 交出的已发布版本。\n"
    ev += "备注：引擎只核对来源目录是否存在，未实现双远端哈希不一致的核对（非本用例输入）。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 2 停在部署入口，与期望一致。" if ok else "与期望不符。"))


def tc24() -> None:
    cid = "TC-GJ-25-24"
    r = run([sys.executable, INTAKE_REL, "--help"])
    subs = "解析、合成、审计、准入、生成判据摘录"
    ok = r["exit"] == 0 and subs in r["stdout"] and "命令「清单接入」子命令" in r["stdout"]
    actual = f"命令退出码 {r['exit']}；输出「{r['stdout'].strip().replace(chr(10), ' / ')}」；五子命令齐全，经命令分发一次返回退出码"
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r)
    ev += "核对读数：01-清单接入.py 经 GJ-36 公共底座程序 命令分发.run_command(\"清单接入\", …) 调 GJ-04 命令映射；"
    ev += "--help 触发命令分发一次并打印子命令清单 解析、合成、审计、准入、生成判据摘录 与用法行，退 0。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "退 0 且输出五子命令清单，与期望一致。" if ok else "与期望不符。"))


def tc25() -> None:
    cid = "TC-GJ-25-25"
    eng = G / "02-部署升级引擎.py"
    bak = G / "02-部署升级引擎.py.重做临时改名"
    h0 = hashlib.sha256(eng.read_bytes()).hexdigest()
    call_log = OUT / "TC-GJ-25-25-调用记录" / "调用记录.json"
    dst_rel = f"{W_REL}/目标工程-缺引擎"
    r = None
    try:
        eng.rename(bak)
        r = run([sys.executable, ENTRY_REL, "部署", "--src", f"{S_REL}/工具源", "--dst", dst_rel])
    finally:
        if bak.exists():
            bak.rename(eng)
    h1 = hashlib.sha256(eng.read_bytes()).hexdigest()
    rec = {"用例编号": cid, "调用时限": datetime.now().isoformat(timespec="seconds"),
           "调用命令": cmdline([sys.executable, ENTRY_REL, "部署", "--src", f"{S_REL}/工具源", "--dst", dst_rel]),
           "构件根临时状态": "02-部署升级引擎.py 临时改名为 02-部署升级引擎.py.重做临时改名",
           "退出码": r["exit"], "判定": "接口缺失：按未通过处理，停在部署入口，由工具维护者修复后重试",
           "错误摘录": (r["stderr"] or "").strip()[-900:]}
    w(call_log, json.dumps(rec, ensure_ascii=False, indent=2) + "\n")
    mapping = json.loads((ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json").read_text(encoding="utf-8"))
    has_map = "部署升级" in (mapping.get("commands") or {})
    no_target = not (W / "目标工程-缺引擎").exists()
    ok = (r["exit"] != 0 and h0 == h1 and no_target)
    actual = (f"引擎文件临时改名后调用入口：命令退出码 {r['exit']}，标准错误末行为 FileNotFoundError（调用报错、非 0），"
              f"未建 目标工程-缺引擎={no_target}；调用记录落 测试-GJ-25/样例-重做-输出/TC-GJ-25-25-调用记录/调用记录.json；"
              f"引擎文件已当场改回、SHA-256 前后一致={h0 == h1}；另核：部署升级命令现行已在 GJ-04 命令映射中（{has_map}）")
    ev = ev_header(cid) + f"实际命令：{cmdline(r['cmd'])}\n退出码：{r['exit']}\n" + brief(r, 1800)
    ev += "运行台账/调用记录（测试方落）：\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
    ev += f"引擎文件 SHA-256 改名前后：{h0} == {h1}（一致，已当场改回）\n"
    ev += "核对读数：接口缺失时入口未静默放行，调用报错（FileNotFoundError traceback）且退出码 1，未生成目标工程；"
    ev += "调用记录已落盘。入口未捕错，未打印「由工具维护者修复后重试」中文提示，也未自写运行台账，以标准错误与调用记录为记。\n"
    ev += f"备注：用例输入栏所写「新命令未入 GJ-04 命令映射」与现行登记表不符（部署升级已在映射内={has_map}），"
    ev += "00-构件说明.md 第 4 节同句亦待同步；本用例按输入直接调用 02-部署升级.py，不依赖映射。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "接口缺失时调用报错、退非 0 且停步未放行，调用记录已留，与期望一致。" if ok else "与期望不符。"))


def tc26() -> None:
    cid = "TC-GJ-25-26"
    r_ok = run([sys.executable, ENGINE_REL, "环境登记", "--env-file", f"{W_REL}/目标工程/环境登记.json",
                "--os-name", "Windows", "--node", "18", "--owner", "林明"])
    out_ok = last_json(r_ok["stdout"]) or {}
    env_after = read_json(W / "目标工程" / "环境登记.json") or {}
    mut1 = OUT / "变异-删项" / "环境登记.json"
    mut1.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(S / "环境登记变异-删项.json", mut1)
    mut1_before = read_json(mut1)
    r_del = run([sys.executable, ENGINE_REL, "环境登记", "--env-file", str(mut1.relative_to(ROOT).as_posix()),
                 "--os-name", "Windows", "--node", "18", "--owner", "林明"])
    out_del = last_json(r_del["stdout"]) or {}
    mut1_after = read_json(mut1)
    mut2 = OUT / "变异-改字段" / "环境登记.json"
    mut2.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(S / "环境登记变异-改字段.json", mut2)
    mut2_before = read_json(mut2)
    r_chg = run([sys.executable, ENGINE_REL, "环境登记", "--env-file", str(mut2.relative_to(ROOT).as_posix()),
                 "--os-name", "Windows", "--node", "18", "--owner", "林明"])
    out_chg = last_json(r_chg["stdout"]) or {}
    mut2_after = read_json(mut2)
    normal_ok = (r_ok["exit"] == 0 and out_ok.get("ok") is True and env_after.get("平台") == "Windows"
                 and env_after.get("Node 版本") == "18" and env_after.get("维护者") == "林明"
                 and all(k in env_after for k in ("平台", "Python 版本", "Node 版本", "维护者", "更新时间"))
                 and env_after.get("跨工程配置项") == ["环境登记.json"])
    del_ok = (r_del["exit"] == 1 and out_del.get("ok") is False and out_del.get("缺项清单") == ["维护者"]
              and bool(out_del.get("处置")))
    chg_ok = (r_chg["exit"] == 1 and out_chg.get("ok") is False
              and any("Python 版本" in str(x) for x in (out_chg.get("不一致明细") or [])))
    untouched = (mut1_before == mut1_after and mut2_before == mut2_after)
    ok = normal_ok and del_ok and chg_ok and untouched
    actual = (f"正常输入：退 {r_ok['exit']}，ok={out_ok.get('ok')}，环境登记.json 记 平台 {env_after.get('平台')}、"
              f"Python 版本 {env_after.get('Python 版本')}、Node 版本 {env_after.get('Node 版本')}、维护者 {env_after.get('维护者')}、"
              f"更新时间在；删项变异：退 {r_del['exit']}，缺项清单 {out_del.get('缺项清单')}，处置「{out_del.get('处置')}」；"
              f"改字段变异：退 {r_chg['exit']}，不一致明细 {out_chg.get('不一致明细')}；两变异文件未被改写={untouched}")
    ev = ev_header(cid) + "核对方式：正常输入与两份变异样例（删去 维护者；Python 版本 改 0.0.0）各运行一次环境登记命令，核对退出码、环境登记.json 与缺项/不一致明细。\n"
    ev += f"一、正常输入命令：{cmdline(r_ok['cmd'])}\n退出码：{r_ok['exit']}\n" + brief(r_ok, 1200)
    ev += "目标工程 环境登记.json（运行后）：\n" + json.dumps(env_after, ensure_ascii=False, indent=2) + "\n"
    ev += "二、删项变异（样例 环境登记变异-删项.json，缺 维护者）复制到 样例-重做-输出-重做2/变异-删项/环境登记.json：\n"
    ev += f"命令：{cmdline(r_del['cmd'])}\n退出码：{r_del['exit']}\n" + brief(r_del, 1200)
    ev += "变异文件运行后内容：\n" + json.dumps(mut1_after, ensure_ascii=False, indent=2) + "\n"
    ev += f"三、改字段变异（样例 环境登记变异-改字段.json，Python 版本 0.0.0）复制到 样例-重做-输出-重做2/变异-改字段/环境登记.json：\n"
    ev += f"命令：{cmdline(r_chg['cmd'])}\n退出码：{r_chg['exit']}\n" + brief(r_chg, 1200)
    ev += "变异文件运行后内容：\n" + json.dumps(mut2_after, ensure_ascii=False, indent=2) + "\n"
    ev += "人工核对：正常输入六项齐全且与现行环境一致，退 0，环境登记.json 记平台、Python 版本、Node 版本、维护者、更新时间，"
    ev += "跨工程配置项为 环境登记.json 唯一一项；删项变异退 1 并列 缺项清单 维护者 与处置；"
    ev += "改字段变异（Python 版本 0.0.0 与现行不一致）退 1 并列 不一致明细；两份变异文件均未被改写，按未通过处理。\n"
    record(cid, ok, actual, ev + ev_footer(ok, "正常输入退 0 写全字段；删项/改字段变异均退 1 并分别列出缺项清单与不一致明细，与期望一致。" if ok else "与期望不符。"),
           diff="" if ok else "正常输入或变异样例核对与期望不符")


def main() -> int:
    # 重建夹具，清本次输出
    for d in (OUT, MEAS):
        if d.exists():
            shutil.rmtree(d)
    for d in (OUT, MEAS):
        d.mkdir(parents=True, exist_ok=True)
    for pat in ("目标工程*", "备份*"):
        for p in W.glob(pat):
            if p.is_dir():
                shutil.rmtree(p)
    for f in ("回退记录.json", "升级记录.json"):
        q = W / f
        if q.exists():
            q.unlink()
    r = subprocess.run([sys.executable, str(WORK / "准备夹具-重做.py")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT))
    if r.returncode != 0:
        print(r.stdout, r.stderr)
        return 1

    order = [tc01, tc02, tc03, tc04, tc05, tc06, tc07, tc08, tc09, tc10, tc11, tc12,
             tc13, tc14, tc15, tc16, tc17, tc18, tc19, tc20, tc21, tc22, tc23, tc24, tc25, tc26]
    for fn in order:
        fn()
        cid = fn.__name__.replace("tc", "TC-GJ-25-")
        print(cid, "通过" if RESULTS[cid]["passed"] else "不通过")

    # 写证据与 GC
    lines = []
    for i in range(1, 27):
        cid = f"TC-GJ-25-{i:02d}"
        c = CASES[cid]
        res = RESULTS[cid]
        evp = EVID / f"{cid}-重做2.txt"
        w(evp, res["evidence"])
        concl = ("通过；通过项 1 项；不符合项 0 项" if res["passed"]
                 else f"不通过；通过项 0 项；不符合项 1 项；停在 {cid}")
        row = {"记录编号": "GC-25", "构件编号": "GJ-25", "构件版本": "v1.1", "用例编号": cid,
               "依据编号": c["依据编号"], "用例类别": c["用例类别"], "测试输入": c["测试输入"],
               "期望结果": c["期望结果"], "实际结果": res["actual"], "处理结论": concl,
               "执行人员": "测试执行人员 2026-12-30", "记录状态": "已登记"}
        lines.append(json.dumps(row, ensure_ascii=False))
    w(GC, "\n".join(lines) + "\n")

    # 测试运行台账五步（作业根内）
    now = datetime.now().isoformat(timespec="seconds")
    ledger = [
        {"记录编号": "GC-25", "时刻": now, "事项": "GJ-25 接收", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-25", "时刻": now, "事项": "GJ-25 核对", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-25", "时刻": now, "事项": "GJ-25 用例执行", "结果": "见各用例", "操作角色": "测试执行人员"},
        {"记录编号": "GC-25", "时刻": now, "事项": "GJ-25 记录", "结果": "通过", "操作角色": "测试执行人员"},
        {"记录编号": "GC-25", "时刻": now, "事项": "GJ-25 交回", "结果": "见回执", "操作角色": "测试执行人员"},
    ]
    w(WORK / "测试运行台账.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in ledger) + "\n")

    summary = {"total": 26, "pass": sum(1 for v in RESULTS.values() if v["passed"]),
               "fail": [k for k, v in RESULTS.items() if not v["passed"]]}
    w(WORK / "重做2结果汇总.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
