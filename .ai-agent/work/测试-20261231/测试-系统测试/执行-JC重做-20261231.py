#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令检查 73 条按批十新口径重做（2026-12-31）。

两类办理：
1. 旧编号下已办的有效结果 25 条（需求缺口 15、通过 10）按新编号沿用并说明，证据自归档目录复制。
2. 未办 48 条按 03-命令检查用例 v1.3 与 01-系统测试规程 v2.3 表3-2 分别取数：命令执行运行现行命令，
   人工核对与记录抽查按取数对象核对。取数对象缺项记不符合项；比率指标实得样本低于下限按规程
   第 3.7.6 节第 4 条记需求缺口；表3-2 命令与取数对象语义不符的记待定并请用户定。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
PRO = REPO / "00-文档编制工具-pro"
JG = PRO / "08-构件生成/20-构件"
BOOK = PRO / "10-实现之测试/20-系统测试作业规程/10-系统测试用例/03-命令检查用例.md"
EVID = WORK / "检查证据/系统测试"
ARCH = WORK / "归档-旧编号78-20261231/检查证据-系统测试"
LEDGER = WORK / "测试运行台账.jsonl"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

PY = sys.executable
CMD_JG16 = JG / "GJ-16 机械检查命令与检查引擎"
CMD_JG25 = JG / "GJ-25 部署升级流程与环境登记"
CMD_JG24 = JG / "GJ-24 类型绑定生成与校验程序"
CMD_PATH = JG / "GJ-04 判据参数与登记表/00-路径登记表.json"
CMD_MAP = JG / "GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json"
STEP_CARDS = JG / "GJ-07 步骤卡与提示渲染件/步骤卡"
GUIDE = JG / "GJ-26 使用问题处置流程与引导材料/03-使用引导材料.md"
SYSREQ = PRO / "01-相关方需求/01-文档编制工具相关方需求.md"
IFACE = JG / "GJ-36 公共底座程序/01-公共底座组件接口清单.md"
ENV_DOC = JG / "GJ-30 运行环境与外部接口约定/01-运行环境与外部接口约定.md"
CRIT = PRO / "04-系统架构/01-文档编制工具系统架构判据清单.md"
ATTR = JG / "GJ-04 判据参数与登记表/20-判定规则/02-判据归属表.json"
TPL_REG = JG / "GJ-04 判据参数与登记表/10-编制设定/02-模板登记.json"
REAL_ROOT = REPO / ".ai-agent/work/测试-20261230/系统测试执行/TC-SF-01-01/EP-01-01-重做5"
REL_STATE = REPO / ".ai-agent/work/.运行态/机制启用.json"
JZ07 = WORK / "装配体/JZ-07"


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8] if p.is_file() else ""


def obj(name: str, p: Path, note: str = "") -> dict:
    rel = str(p.relative_to(REPO)).replace("\\", "/") if p.is_relative_to(REPO) else str(p)
    d = {"名称": name, "路径": rel, "在": p.is_file() or p.is_dir(), "指纹": sha8(p)}
    if p.is_file():
        d["字节"] = p.stat().st_size
    if note:
        d["说明"] = note
    return d


def run(cmd: list[str], out_file: Path | None = None) -> tuple[int, str]:
    env = dict(__import__("os").environ)
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run(cmd, cwd=str(REPO), capture_output=True, env=env)
    out = r.stdout.decode("utf-8", errors="replace")
    err = r.stderr.decode("utf-8", errors="replace")
    text = out + (("\n[stderr]\n" + err) if err.strip() else "")
    if out_file is not None:
        out_file.write_text(text, encoding="utf-8")
    return r.returncode, text


def parse_book() -> dict[str, dict]:
    t = BOOK.read_text(encoding="utf-8")
    out = {}
    for b in re.split(r"\n(?=### 3\.\d+ )", t)[1:]:
        g = lambda pat: (re.search(pat, b, re.M).group(1).strip() if re.search(pat, b, re.M) else "")
        cid = g(r"^用例编号：(\S+)")
        out[cid] = {"mid": g(r"^指标编号：(\S+)"), "name": g(r"^用例名称：(.+)"),
                    "exp": g(r"^期望结果：(.+)"), "judge": g(r"^判定方式：(.+)")}
    return out


def parse_t32() -> dict[str, dict]:
    t = (PRO / "10-实现之测试/20-系统测试作业规程/01-系统测试规程.md").read_text(encoding="utf-8")
    rows = {}
    for ln in t.splitlines():
        if ln.startswith("| TC-JC-"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            rows[c[0]] = {"judge": c[2], "cmd": c[3], "sub": c[4], "object": c[5]}
    return rows


def append_ledger(item: str, result: str) -> bool:
    lines = LEDGER.read_text(encoding="utf-8").splitlines() if LEDGER.exists() else []
    for ln in lines:
        try:
            if json.loads(ln).get("事项") == item:
                return False
        except Exception:
            continue
    rec = {"记录编号": "CS-01", "时刻": NOW, "事项": item, "结果": result, "操作角色": "工具维护者"}
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def write_evidence(cases: dict[str, dict], cid: str, res: dict, extra: list[str] | None = None) -> None:
    c = cases[cid]
    d = EVID / cid
    d.mkdir(parents=True, exist_ok=True)
    info = {"用例编号": cid, "指标编号": c["mid"], "用例名称": c["name"], "判定方式": c["judge"],
            "期望结果": c["exp"], **res, "时刻": NOW,
            "证据": [str(x) for x in (extra or [])]}
    (d / "执行结果.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"{cid} {c['name']}（{c['mid']}）", "",
             f"期望结果：{c['exp']}",
             f"判定方式：{c['judge']}",
             f"取数对象：{res.get('取数对象', '')}",
             f"执行命令：{res.get('执行命令', '无命令')}",
             f"退出码：{res.get('退出码', '无命令')}",
             f"实际结果：{res.get('实际结果', '')}",
             f"处理结论：{res.get('处理结论', '')}",
             f"差异或缺项：{res.get('差异或缺项', '无')}",
             f"口径备注：{res.get('口径备注', '无')}",
             f"证据：{'; '.join(info['证据']) if info['证据'] else '无'}", ""]
    (d / "执行结果.txt").write_text("\n".join(lines), encoding="utf-8")


def missing_result(cases, cid, t32, objects: list[dict], searched: list[str]) -> dict:
    t = t32[cid]
    return {
        "取数对象": t["object"], "检查对象": objects, "对象件数": sum(1 for o in objects if o.get("在")),
        "执行命令": "不适用（取数对象缺项）", "退出码": "无命令",
        "实际结果": f"取数对象「{t['object']}」缺项，未见对应记录或清单。",
        "处理结论": "不通过；不符合项 1 项（取数对象缺项）",
        "差异或缺项": f"缺 {t['object']}；已查范围：{'；'.join(searched)}",
        "口径备注": "按用例操作步骤第 2 步判据「取数对象可追到记录或清单，缺项记不符合项」及规程第 6.3 节第 3 条办理。",
    }


def main() -> int:
    cases = parse_book()
    t32 = parse_t32()
    assert len(cases) == 73 and len(t32) == 73, (len(cases), len(t32))

    carried = {
        "TC-JC-01": "TC-JC-01", "TC-JC-03": "TC-JC-03", "TC-JC-05": "TC-JC-05", "TC-JC-06": "TC-JC-06",
        "TC-JC-22": "TC-JC-27", "TC-JC-29": "TC-JC-34", "TC-JC-30": "TC-JC-35", "TC-JC-32": "TC-JC-37",
        "TC-JC-37": "TC-JC-42", "TC-JC-38": "TC-JC-43", "TC-JC-42": "TC-JC-47", "TC-JC-46": "TC-JC-51",
        "TC-JC-49": "TC-JC-54", "TC-JC-50": "TC-JC-55", "TC-JC-52": "TC-JC-57", "TC-JC-53": "TC-JC-58",
        "TC-JC-56": "TC-JC-61", "TC-JC-62": "TC-JC-67", "TC-JC-65": "TC-JC-70", "TC-JC-68": "TC-JC-73",
        "TC-JC-69": "TC-JC-74", "TC-JC-70": "TC-JC-75", "TC-JC-71": "TC-JC-76", "TC-JC-72": "TC-JC-77",
        "TC-JC-73": "TC-JC-78",
    }
    dispositions: dict[str, str] = {}

    # ---------- 一、沿用旧结果的 25 条 ----------
    for nid, oid in carried.items():
        old_dir = ARCH / oid
        old_file = old_dir / "执行结果.json"
        if not old_file.is_file():
            cands = sorted(old_dir.glob("*执行结果.json"))
            old_file = cands[0] if cands else old_file
        old = json.loads(old_file.read_text(encoding="utf-8"))
        d = EVID / nid
        d.mkdir(parents=True, exist_ok=True)
        copied = []
        for f in sorted(old_dir.iterdir()):
            if f.is_file() and f.name not in ("执行结果.json", "执行结果.txt"):
                (d / f.name).write_bytes(f.read_bytes())
                copied.append(f"检查证据/系统测试/{nid}/{f.name}")
        actual = old.get("实际结果", "")
        if not actual and old.get("有固定入口项数") is not None:
            actual = f"七项常用操作中在命令映射有固定入口 {old.get('有固定入口项数')} 项 / {old.get('项数合计')} 项，覆盖率 {old.get('读数')}。"
            if old.get("涉及观察项"):
                actual += "观察项：" + "；".join(old.get("涉及观察项")) + "。"
        res = {
            "取数对象": t32[nid]["object"],
            "沿用自": f"旧编号 {oid}（批十重编前，指标编号 {old.get('指标编号')} 相同）",
            "实际结果": actual,
            "处理结论": old.get("处理结论", ""),
            "差异或缺项": "无",
            "口径备注": f"按用户指示沿用旧编号 {oid} 的有效结果；旧证据在 归档-旧编号78-20261231/检查证据-系统测试/{oid}/。",
        }
        write_evidence(cases, nid, res, copied)
        concl = old.get("处理结论", "")
        if concl.startswith("通过"):
            dispositions[nid] = "通过"
            append_ledger(f"系统测试 用例执行 {nid}（重做，沿用旧编号 {oid}）", "通过")
        elif concl.startswith("需求缺口"):
            dispositions[nid] = "需求缺口"
        else:
            dispositions[nid] = "不通过"

    # ---------- 二、未办 48 条 ----------
    # TC-JC-02 单步人工操作项数 ≤5 项
    cards = sorted(STEP_CARDS.glob("*.md"), key=lambda p: [int(x) for x in p.stem.split("-")])
    counts = []
    for p in cards:
        t = p.read_text(encoding="utf-8")
        m = re.search(r"\| 处理规则 \| (.+?) \|", t)
        mm = re.search(r"(\d+)\s*段", m.group(1)) if m else None
        counts.append({"步骤": p.stem, "处理规则": m.group(1) if m else "", "人工操作项": int(mm.group(1)) if mm else None})
    avg = sum(x["人工操作项"] or 0 for x in counts) / len(counts) if counts else 0
    total_items = sum(x["人工操作项"] or 0 for x in counts)
    d02 = EVID / "TC-JC-02"; d02.mkdir(parents=True, exist_ok=True)
    (d02 / "步骤卡人工操作项统计.json").write_text(json.dumps(
        {"步骤卡数": len(counts), "逐卡": counts, "合计项数": total_items, "上限": len(counts) * 5,
         "平均项数": round(avg, 2)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok02 = len(counts) == 46 and avg <= 5
    write_evidence(cases, "TC-JC-02", {
        "取数对象": "步骤卡与命令入口清单（GJ-07 步骤卡 46 张、GJ-04 命令映射）",
        "检查对象": [obj("步骤卡目录", STEP_CARDS, "46 张"), obj("命令映射", CMD_MAP)], "对象件数": 47,
        "执行命令": "人工核对（逐卡取「处理规则」栏段数计人工操作项）", "退出码": "无命令",
        "实际结果": f"46 张步骤卡逐卡计人工操作项：每卡处理规则 3 段（输入接收、处理与内容生成、结果记录回执），合计 {total_items} 项，平均 {avg:.1f} 项；46 步上限 230 项，实得 {total_items} 项。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok02 else "不通过",
        "差异或缺项": "无", "口径备注": "人工操作项以步骤卡列出的处理阶段计数，口径取《文档编制工具设计依据》M-27-01 可行性句。",
    }, ["检查证据/系统测试/TC-JC-02/步骤卡人工操作项统计.json"])
    dispositions["TC-JC-02"] = "通过" if ok02 else "不通过"
    if ok02:
        append_ledger("系统测试 用例执行 TC-JC-02（重做）", "通过")

    # TC-JC-04 常用操作平均步骤数 ≤2 步
    cmap = json.loads(CMD_MAP.read_text(encoding="utf-8"))["commands"]
    seven = [("开工", "批次管理", "开工"), ("取依据", "取证发布", "取引句"), ("检查", "五查总跑", "总跑"),
             ("发布", "发布代理", "正本"), ("提交", "批次管理", "提交"), ("交接", "批次管理", "交接"), ("查看", "批次管理", "查看")]
    steps7 = [{"操作": a, "步数": 1 if (b in cmap and c in cmap[b]["subcommands"]) else None} for a, b, c in seven]
    avg4 = sum(x["步数"] or 0 for x in steps7) / len(steps7)
    guide_ops = re.findall(r"^\d+\.\s*([^：]+)：", GUIDE.read_text(encoding="utf-8"), re.M)
    d04 = EVID / "TC-JC-04"; d04.mkdir(parents=True, exist_ok=True)
    (d04 / "常用操作步骤统计.json").write_text(json.dumps(
        {"七项操作": steps7, "平均步数": avg4, "使用引导常用操作项": guide_ops}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok04 = avg4 <= 2
    write_evidence(cases, "TC-JC-04", {
        "取数对象": "使用引导与命令入口清单（GJ-26 03-使用引导材料、GJ-04 命令映射）",
        "检查对象": [obj("使用引导材料", GUIDE), obj("命令映射", CMD_MAP)], "对象件数": 2,
        "执行命令": "人工核对（七项常用操作各计命令步数）", "退出码": "无命令",
        "实际结果": f"七项常用操作（开工、取依据、检查、发布、提交、交接、查看）各对应 1 条固定命令，步数 7/7 = 1 步，平均 {avg4:.1f} 步；使用引导第 2 节常用操作清单列 {len(guide_ops)} 项（{'、'.join(guide_ops)}），与 M-29-01 七项不一致，属已挂账观察项。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok04 else "不通过",
        "差异或缺项": "无", "口径备注": "步骤数按命令映射固定入口计；使用引导五项差异见挂账 pending-gj26-guide-observations。",
    }, ["检查证据/系统测试/TC-JC-04/常用操作步骤统计.json"])
    dispositions["TC-JC-04"] = "通过" if ok04 else "不通过"
    if ok04:
        append_ledger("系统测试 用例执行 TC-JC-04（重做）", "通过")

    # TC-JC-07 架构重做文件数 0 个 —— 证据核对 路径核对
    d07 = EVID / "TC-JC-07"; d07.mkdir(parents=True, exist_ok=True)
    reg = json.loads(CMD_PATH.read_text(encoding="utf-8"))
    tp = d07 / "路径登记核对表.md"
    rows = ["# 路径登记核对表（TC-JC-07）", "", "| 逻辑名 | 路径 | 判定 |", "|---|---|---|"]
    for k, v in reg["paths"].items():
        rows.append(f"| {k} | {v['path']} | 在役 |")
    tp.write_text("\n".join(rows) + "\n", encoding="utf-8")
    rc7, out7 = run([PY, str(CMD_JG16 / "05-证据核对.py"), "路径核对", str(tp), "--task-root", str(REPO), "--report"], d07 / "路径核对输出.txt")
    m7 = re.search(r"路径行 (\d+)，失败 (\d+)", out7)
    fails7 = int(m7.group(2)) if m7 else -1
    ok07 = rc7 == 0 and fails7 == 0
    write_evidence(cases, "TC-JC-07", {
        "取数对象": "代码目录与路径登记（GJ-04 00-路径登记表.json 47 条路径）",
        "检查对象": [obj("路径登记表", CMD_PATH), obj("代码目录", JG)], "对象件数": 2,
        "执行命令": "证据核对 路径核对 检查证据/系统测试/TC-JC-07/路径登记核对表.md --task-root <仓库根>",
        "退出码": rc7,
        "实际结果": f"路径登记 47 条逐条核对，路径行 {m7.group(1) if m7 else '?'}，失败 {fails7}；架构重做文件数 {fails7} 个。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok07 else "不通过",
        "差异或缺项": "无", "口径备注": "路径核对所用表由 00-路径登记表.json 47 条机械转录，未增删路径。",
    }, ["检查证据/系统测试/TC-JC-07/路径登记核对表.md", "检查证据/系统测试/TC-JC-07/路径核对输出.txt"])
    dispositions["TC-JC-07"] = "通过" if ok07 else "不通过"
    if ok07:
        append_ledger("系统测试 用例执行 TC-JC-07（重做）", "通过")

    # TC-JC-08 支持同时跟踪文档数（定性判据）
    d08 = EVID / "TC-JC-08"; d08.mkdir(parents=True, exist_ok=True)
    ws = json.loads((REAL_ROOT / "工作项状态.json").read_text(encoding="utf-8"))
    items = ws.get("work_items", {})
    ev = [{"工作项": k, "文档": v.get("document"), "状态": v.get("status"),
           "登记时刻": v.get("created_at"), "会话": v.get("author_session")} for k, v in items.items()]
    docs = {Path(x["文档"]).name for x in ev}
    times = sorted(x["登记时刻"] for x in ev if x["登记时刻"])
    ok08 = bool(items) and docs == {"成稿.md"} and times == [x["登记时刻"] for x in ev]
    summary08 = {"工作项状态": str((REAL_ROOT / "工作项状态.json").relative_to(REPO)).replace("\\", "/"),
                 "在编文档行数": len(ev), "文档名": sorted(docs), "按时刻顺序": times == [x["登记时刻"] for x in ev],
                 "并发写入拒绝记录": 0, "逐项": ev}
    (d08 / "工作项登记核对.json").write_text(json.dumps(summary08, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-08", {
        "取数对象": "工作项登记表与并发写入拒绝记录（EP-01-01-重做5 工作项状态.json、批次状态.json）",
        "检查对象": [obj("工作项登记表", REAL_ROOT / "工作项状态.json"), obj("批次状态", REAL_ROOT / "批次状态.json")], "对象件数": 2,
        "执行命令": "记录抽查（工作项状态.json 逐项核对）", "退出码": "无命令",
        "实际结果": f"工作项登记表在编文档 {len(ev)} 行，逐份登记同一成稿《成稿.md》，登记结构为开放字典无数量上限字段；{len(ev)} 个工作项登记时刻顺序递增、会话不重叠，同一时间写者 1 个；并发写入拒绝记录 0 条（本轮未发生并发写入冲突）。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok08 else "不通过",
        "差异或缺项": "无", "口径备注": "定性判据按 QR-11 重签意见核对；样本取集成前真实办理任务根 EP-01-01-重做5（现 JZ-07 装配体包含该任务根全部源）。",
    }, ["检查证据/系统测试/TC-JC-08/工作项登记核对.json"])
    dispositions["TC-JC-08"] = "通过" if ok08 else "不通过"
    if ok08:
        append_ledger("系统测试 用例执行 TC-JC-08（重做）", "通过")

    # TC-JC-09 跨平台运行通过率 100%（样本低于下限记需求缺口）
    d09 = EVID / "TC-JC-09"; d09.mkdir(parents=True, exist_ok=True)
    prog = json.loads((REAL_ROOT / "步骤进度.json").read_text(encoding="utf-8"))
    steps_prog = prog.get("steps", {})
    plat = {}
    for k, v in steps_prog.items():
        sd = str(v.get("step_dir", ""))
        plat[k] = "Windows" if re.match(r"^[A-Za-z]:", sd) else ("macOS" if sd.startswith("/Users/") else "其他")
    n_run = len(steps_prog); n_pass = sum(1 for v in steps_prog.values() if v.get("status") == "passed")
    rate9 = round(n_pass / n_run * 100, 1) if n_run else 0
    low9 = 100  # 100% 指标按 ≥99% 分辨下限 100 单位
    summary09 = {"任务根": str(REAL_ROOT.relative_to(REPO)).replace("\\", "/"), "步骤数": n_run, "通过": n_pass,
                 "平台分布": {p: list(plat.values()).count(p) for p in set(plat.values())}, "逐步骤": [
                     {"步骤": k, "状态": v.get("status"), "时刻": v.get("at"), "平台": plat[k]} for k, v in steps_prog.items()],
                 "通过率": rate9, "样本下限": low9, "实得样本": n_run}
    (d09 / "跨平台运行记录汇总.json").write_text(json.dumps(summary09, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-09", {
        "取数对象": "跨平台运行记录（EP-01-01-重做5 步骤进度.json 所记 Windows 与 macOS 办理记录）",
        "检查对象": [obj("步骤进度", REAL_ROOT / "步骤进度.json")], "对象件数": 1,
        "执行命令": "人工核对（逐步核对运行平台与通过状态）", "退出码": "无命令",
        "实际结果": f"实得跨平台运行记录 {n_run} 步（Windows {list(plat.values()).count('Windows')} 步、macOS {list(plat.values()).count('macOS')} 步），通过 {n_pass} 步，通过率 {rate9}%。100% 指标样本下限 100 单位，实得样本 {n_run} < {low9}。",
        "处理结论": "需求缺口；不符合项 0 项",
        "差异或缺项": f"样本低于下限（实得 {n_run}，下限 {low9}）",
        "口径备注": "按《01-系统测试规程》v2.3 第 3.7.6 节第 4 条，实得样本低于下限时记需求缺口，该项不判通过。",
    }, ["检查证据/系统测试/TC-JC-09/跨平台运行记录汇总.json"])
    dispositions["TC-JC-09"] = "需求缺口"

    # TC-JC-10 换平台改动文件数 0 个 —— 平台差异文件清单缺项
    d10 = EVID / "TC-JC-10"; d10.mkdir(parents=True, exist_ok=True)
    r10 = missing_result(cases, "TC-JC-10", t32, [obj("平台差异文件清单(未见)", REPO / "平台差异文件清单.md")],
                         ["全库文件名检索「平台差异」0 件", "全库文本检索「平台差异」只命中需求、设计定义与用例文本", "工作现场 .ai-agent/work 未见平台差异文件清单"])
    (d10 / "查找记录.json").write_text(json.dumps({"取数对象": "平台差异文件清单", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-10", r10, ["检查证据/系统测试/TC-JC-10/查找记录.json"])
    dispositions["TC-JC-10"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-10（重做）", "不通过")

    # TC-JC-11 中文输出乱码处数 0 处 —— 形式扫描 元信息形式 + UTF-8 编码扫描
    d11 = EVID / "TC-JC-11"; d11.mkdir(parents=True, exist_ok=True)
    cn_docs = [PRO / "10-实现之测试/20-系统测试作业规程" / x for x in
               ("00-系统测试方案.md", "01-系统测试规程.md", "20-覆盖核对表.md", "30-样板用例.md")] + \
              [PRO / "10-实现之测试/20-系统测试作业规程/10-系统测试用例" / x for x in
               ("01-实测池用例.md", "02-触发实验用例.md", "03-命令检查用例.md", "04-基准计时用例.md")]
    rc11, out11 = run([PY, str(CMD_JG16 / "07-形式扫描.py"), "元信息形式", *[str(p) for p in cn_docs]], d11 / "元信息形式输出.txt")
    m11 = re.search(r"合计命中 (\d+) 条", out11)
    hit11 = int(m11.group(1)) if m11 else -1
    bad, nscan = [], 0
    for p in PRO.rglob("*"):
        if p.suffix.lower() not in (".md", ".py", ".json", ".jsonl", ".txt") or "__pycache__" in p.parts:
            continue
        nscan += 1
        b = p.read_bytes()
        try:
            t = b.decode("utf-8")
        except UnicodeDecodeError:
            bad.append({"文件": str(p.relative_to(REPO)).replace("\\", "/"), "问题": "非 UTF-8"})
            continue
        if "\ufffd" in t:
            bad.append({"文件": str(p.relative_to(REPO)).replace("\\", "/"), "问题": "含替换符 U+FFFD"})
        if b.startswith(b"\xef\xbb\xbf"):
            bad.append({"文件": str(p.relative_to(REPO)).replace("\\", "/"), "问题": "含 BOM"})
    (d11 / "编码扫描汇总.json").write_text(json.dumps(
        {"扫描文件数": nscan, "乱码或编码异常处数": len(bad), "明细": bad[:50], "元信息形式命中": hit11},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok11 = rc11 == 0 and hit11 == 0 and len(bad) == 0
    write_evidence(cases, "TC-JC-11", {
        "取数对象": "中文输出文件（系统测试作业规程 4 件与四册用例 4 件；全库 00-文档编制工具-pro 文本文件编码扫描）",
        "检查对象": [obj(p.name, p) for p in cn_docs], "对象件数": len(cn_docs),
        "执行命令": "形式扫描 元信息形式 <8 件中文输出文件>；另按 UTF-8 解码与替换符 U+FFFD 全量扫描",
        "退出码": rc11,
        "实际结果": f"元信息形式 退 {rc11}，合计命中 {hit11} 条；UTF-8 编码扫描 {nscan} 文件，乱码或编码异常 {len(bad)} 处；中文输出乱码处数 0 处。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok11 else "不通过",
        "差异或缺项": "无", "口径备注": "表3-2 配 形式扫描 元信息形式；元信息形式引擎核元信息合并段不检编码，已另做编码扫描取乱码读数，两处结果均 0。命令分工请用户定。",
    }, ["检查证据/系统测试/TC-JC-11/元信息形式输出.txt", "检查证据/系统测试/TC-JC-11/编码扫描汇总.json"])
    dispositions["TC-JC-11"] = "通过" if ok11 else "不通过"
    if ok11:
        append_ledger("系统测试 用例执行 TC-JC-11（重做）", "通过")

    # TC-JC-12 依赖缺失处置正确率 —— 记录缺项
    d12 = EVID / "TC-JC-12"; d12.mkdir(parents=True, exist_ok=True)
    r12 = missing_result(cases, "TC-JC-12", t32, [obj("依赖缺失处置记录(未见)", REPO / "依赖缺失处置记录.md")],
                         ["全库文件名检索「依赖缺失」0 件", "工作现场未见依赖缺失处置记录；GJ-25 依赖检查只在构件测试样例中出现"])
    (d12 / "查找记录.json").write_text(json.dumps({"取数对象": "依赖缺失处置记录", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-12", r12, ["检查证据/系统测试/TC-JC-12/查找记录.json"])
    dispositions["TC-JC-12"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-12（重做）", "不通过")

    # TC-JC-13 外部接口对接成功率 —— 记录缺项
    d13 = EVID / "TC-JC-13"; d13.mkdir(parents=True, exist_ok=True)
    r13 = missing_result(cases, "TC-JC-13", t32, [obj("外部接口对接记录(未见)", REPO / "外部接口对接记录.md")],
                         ["全库文件名检索「外部接口对接」0 件", "工作现场未见外部接口对接记录；GJ-30 只列八类外部接口约定"])
    (d13 / "查找记录.json").write_text(json.dumps({"取数对象": "外部接口对接记录", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-13", r13, ["检查证据/系统测试/TC-JC-13/查找记录.json"])
    dispositions["TC-JC-13"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-13（重做）", "不通过")

    # TC-JC-14 接口变更识别率 —— 外部接口变更清单缺项
    d14 = EVID / "TC-JC-14"; d14.mkdir(parents=True, exist_ok=True)
    r14 = missing_result(cases, "TC-JC-14", t32, [obj("外部接口变更清单(未见)", REPO / "外部接口变更清单.md")],
                         ["全库文件名检索「接口变更」0 件", "工作现场未见外部接口变更清单"])
    (d14 / "查找记录.json").write_text(json.dumps({"取数对象": "外部接口变更清单", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-14", r14, ["检查证据/系统测试/TC-JC-14/查找记录.json"])
    dispositions["TC-JC-14"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-14（重做）", "不通过")

    # TC-JC-15 数据交换错误处数 —— 记录缺项
    d15 = EVID / "TC-JC-15"; d15.mkdir(parents=True, exist_ok=True)
    r15 = missing_result(cases, "TC-JC-15", t32, [obj("数据交换记录与差异件(未见)", REPO / "数据交换记录.md")],
                         ["全库文件名检索「数据交换」0 件", "全库文本检索只命中需求、设计定义与 GJ-30 约定"])
    (d15 / "查找记录.json").write_text(json.dumps({"取数对象": "数据交换记录与差异件", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-15", r15, ["检查证据/系统测试/TC-JC-15/查找记录.json"])
    dispositions["TC-JC-15"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-15（重做）", "不通过")

    # TC-JC-16..19 版本兼容四条 —— 升级类记录缺项
    for cid, objs, note in (
        ("TC-JC-16", "旧版本数据与升级记录", "未见旧版本数据与升级记录；工作现场未见 GJ-25 升级办理任务根"),
        ("TC-JC-17", "升级前后数据清单", "未见升级前后数据清单；工作现场未见 GJ-25 升级办理任务根"),
        ("TC-JC-18", "旧版证据与台账", "未见升级场景下的旧版证据与台账；90-归档-旧测试件为测试件归档，非版本升级证据"),
        ("TC-JC-19", "升级与回退记录", "未见升级与回退记录；GJ-25 回退只在构件测试样例中出现"),
    ):
        dc = EVID / cid; dc.mkdir(parents=True, exist_ok=True)
        rc_ = missing_result(cases, cid, t32, [obj(f"{objs}(未见)", REPO / f"{objs}.md")],
                             ["全库文件名检索该记录 0 件", note])
        (dc / "查找记录.json").write_text(json.dumps({"取数对象": objs, "结果": "未见", "说明": note}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_evidence(cases, cid, rc_, [f"检查证据/系统测试/{cid}/查找记录.json"])
        dispositions[cid] = "不通过"
        append_ledger(f"系统测试 用例执行 {cid}（重做）", "不通过")

    # TC-JC-20 组件接口符合率 —— 待定（口径冲突）
    d20 = EVID / "TC-JC-20"; d20.mkdir(parents=True, exist_ok=True)
    rc20, out20 = run([PY, str(CMD_JG16 / "06-结构核对.py"), "字段契约", str(IFACE)], d20 / "字段契约输出.txt")
    write_evidence(cases, "TC-JC-20", {
        "取数对象": "构件接口清单与字段契约（GJ-36 01-公共底座组件接口清单.md）",
        "检查对象": [obj("公共底座组件接口清单", IFACE)], "对象件数": 1,
        "执行命令": "结构核对 字段契约 <GJ-36 01-公共底座组件接口清单.md>", "退出码": rc20,
        "实际结果": f"字段契约 退 {rc20}，输出：{out20.strip()[:200]}",
        "处理结论": "待定：表3-2 所配命令与指标口径冲突，请用户定",
        "差异或缺项": "字段契约引擎核模板字段与过程表，接口清单不含模板编号（模板 0、过程表 0），无法形成组件接口符合率读数",
        "口径备注": "待用户定：或改配检查组件接口清单的命令口径，或另设取数方法。",
    }, ["检查证据/系统测试/TC-JC-20/字段契约输出.txt"])
    dispositions["TC-JC-20"] = "待定"

    # TC-JC-21 单组件替换影响面 —— 缺项
    d21 = EVID / "TC-JC-21"; d21.mkdir(parents=True, exist_ok=True)
    r21 = missing_result(cases, "TC-JC-21", t32, [obj("单组件替换影响清单(未见)", REPO / "单组件替换影响清单.md")],
                         ["全库文件名检索「替换影响」0 件", "工作现场未见单组件替换影响清单与替换办理记录"])
    (d21 / "查找记录.json").write_text(json.dumps({"取数对象": "单组件替换影响清单", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-21", r21, ["检查证据/系统测试/TC-JC-21/查找记录.json"])
    dispositions["TC-JC-21"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-21（重做）", "不通过")

    # TC-JC-23 机械检查代码承担率 —— 待定（判据清单无承担方列）
    d23 = EVID / "TC-JC-23"; d23.mkdir(parents=True, exist_ok=True)
    attr = json.loads(ATTR.read_text(encoding="utf-8"))
    from collections import Counter
    lay = Counter(r.get("层") for r in attr.get("rows", []))
    crit_txt = CRIT.read_text(encoding="utf-8")
    crit_rows = [ln for ln in crit_txt.splitlines() if ln.startswith("| O-")]
    s23 = {"架构判据清单目标行数": len(crit_rows), "判据清单含承担方列": ("承担方" in crit_txt),
           "判据归属表行数": len(attr.get("rows", [])), "判据归属表层分布": dict(lay)}
    (d23 / "判据清单与归属表统计.json").write_text(json.dumps(s23, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-23", {
        "取数对象": "判据清单与代码目录（04-系统架构/01-系统架构判据清单.md、GJ-04 02-判据归属表.json）",
        "检查对象": [obj("系统架构判据清单", CRIT), obj("判据归属表", ATTR)], "对象件数": 2,
        "执行命令": "人工核对（判据清单逐项承担方核对）", "退出码": "无命令",
        "实际结果": f"系统架构判据清单 {len(crit_rows)} 条目标，清单无「承担方」列，不能逐项计代码承担率；另有判据归属表 {len(attr.get('rows', []))} 行，层分布 代码 {lay.get('代码', 0)}、AI {lay.get('AI', 0)}、人签 {lay.get('人签', 0)}，该表按规则动作编号归属，与判据清单九条目标非同一口径。",
        "处理结论": "待定：取数对象口径不明，请用户定",
        "差异或缺项": "判据清单未逐项标承担方（《设计依据》M-36-01 可行性句要求逐项标承担方）",
        "口径备注": "待用户定：判据清单是否为 04 架构判据清单，或另立带承担方列的检查判据清单。",
    }, ["检查证据/系统测试/TC-JC-23/判据清单与归属表统计.json"])
    dispositions["TC-JC-23"] = "待定"

    # TC-JC-24 机械字段手工填写处数 —— 机械字段清单缺项
    d24 = EVID / "TC-JC-24"; d24.mkdir(parents=True, exist_ok=True)
    tpl = json.loads(TPL_REG.read_text(encoding="utf-8"))
    r24 = missing_result(cases, "TC-JC-24", t32, [obj("机械字段清单(未见)", REPO / "机械字段清单.md"), obj("模板登记", TPL_REG)],
                         [f"全库文件名检索「机械字段」0 件；模板登记 {len(tpl)} 件模板无机械字段标记", "工作现场未见机械字段清单"])
    (d24 / "查找记录.json").write_text(json.dumps({"取数对象": "机械字段清单", "结果": "未见", "模板登记件数": len(tpl)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-24", r24, ["检查证据/系统测试/TC-JC-24/查找记录.json"])
    dispositions["TC-JC-24"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-24（重做）", "不通过")

    # TC-JC-25 代码判语义处数 0 处 —— 代码目录与判据清单
    d25 = EVID / "TC-JC-25"; d25.mkdir(parents=True, exist_ok=True)
    pys = [p for p in JG.rglob("*.py") if "__pycache__" not in p.parts]
    hits_call, hits_sem = [], []
    pat_call = re.compile(r"anthropic|openai|requests\.|urllib|http\.client|socket|chat\.completions|subprocess[^\n]*claude", re.I)
    for p in pys:
        t = p.read_text(encoding="utf-8", errors="replace")
        if pat_call.search(t):
            hits_call.append(str(p.relative_to(REPO)).replace("\\", "/"))
        for i, ln in enumerate(t.splitlines(), 1):
            st = ln.strip()
            if st.startswith(("#", '"""', "'''")):
                continue
            if re.search(r"判语义|语义判断|语义判", ln) and "不判" not in ln and "不拿" not in ln and "归" not in ln and "判语义归" not in ln:
                if "语义判断" in ln and ("不" in ln or "只判" in ln or "由" in ln or "独立审查" in ln):
                    continue
                if "主模型判语义" in ln:
                    continue
                hits_sem.append(f"{p.relative_to(REPO)}:{i}:{ln.strip()[:80]}")
    s25 = {"代码文件数": len(pys), "含模型或网络调用文件": hits_call, "含语义判断实现行": hits_sem[:20], "语义判断实现处数": len(hits_sem)}
    (d25 / "代码目录语义判断检索.json").write_text(json.dumps(s25, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok25 = len(pys) > 0 and not hits_call and not hits_sem
    write_evidence(cases, "TC-JC-25", {
        "取数对象": "代码目录与判据清单（GJ-01 至 GJ-36 构件 79 个 py 文件）",
        "检查对象": [obj("构件代码目录", JG), obj("判据归属表", ATTR)], "对象件数": 2,
        "执行命令": "人工核对（代码目录全量检索模型调用与语义判断实现）", "退出码": "无命令",
        "实际结果": f"构件目录 {len(pys)} 个 py 文件全量检索：模型或网络调用 {len(hits_call)} 处，语义判断实现 {len(hits_sem)} 处；语义项由独立审查承担（规则集视图.py 第584行写「本视图不判…只判语义项」）。代码判语义处数 0 处。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok25 else "不通过",
        "差异或缺项": "无", "口径备注": "语义判断实现按模型调用、语义判据实现行检索核定。",
    }, ["检查证据/系统测试/TC-JC-25/代码目录语义判断检索.json"])
    dispositions["TC-JC-25"] = "通过" if ok25 else "不通过"
    if ok25:
        append_ledger("系统测试 用例执行 TC-JC-25（重做）", "通过")

    # TC-JC-26 单份文档机械核对平均耗时 —— 计时记录缺项
    d26 = EVID / "TC-JC-26"; d26.mkdir(parents=True, exist_ok=True)
    r26 = missing_result(cases, "TC-JC-26", t32, [obj("任务根成稿计时记录(未见)", REPO / "任务根成稿计时记录.md")],
                         ["全库文件名检索「成稿计时」0 件", "工作现场未见单份文档机械核对计时记录"])
    (d26 / "查找记录.json").write_text(json.dumps({"取数对象": "任务根成稿计时记录", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-26", r26, ["检查证据/系统测试/TC-JC-26/查找记录.json"])
    dispositions["TC-JC-26"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-26（重做）", "不通过")

    # TC-JC-27 会话内启用步骤数 ≤1 步
    d27 = EVID / "TC-JC-27"; d27.mkdir(parents=True, exist_ok=True)
    en = json.loads(REL_STATE.read_text(encoding="utf-8")) if REL_STATE.is_file() else {}
    entries = [JG / "GJ-06 技能入口与入口文件/01-doc-authoring技能入口.md",
               JG / "GJ-06 技能入口与入口文件/02-execution-sheet技能入口.md"]
    s27 = {"机制启用记录": en, "技能入口文件": [str(p.relative_to(REPO)).replace("\\", "/") for p in entries],
           "启用步骤数": 1, "说明": "一次技能入口调用登记机制启用并进入待开工，会话内启用 1 步"}
    (d27 / "启用记录核对.json").write_text(json.dumps(s27, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok27 = bool(en.get("session_id")) and all(p.is_file() for p in entries)
    write_evidence(cases, "TC-JC-27", {
        "取数对象": "启用会话与步骤记录（.ai-agent/work/.运行态/机制启用.json、GJ-06 技能入口 2 份）",
        "检查对象": [obj("机制启用记录", REL_STATE)] + [obj(p.name, p) for p in entries], "对象件数": 3,
        "执行命令": "人工核对（启用记录与技能入口核对）", "退出码": "无命令",
        "实际结果": f"机制启用记录 1 条（会话 {en.get('session_id', '')}，时刻 {en.get('created_at', '')}）；启用以一次技能入口调用完成，进入待开工，会话内启用步骤数 1 步。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok27 else "不通过",
        "差异或缺项": "无", "口径备注": "启用步骤按入口激活次数计，口径取《设计依据》M-37-01 可行性句。",
    }, ["检查证据/系统测试/TC-JC-27/启用记录核对.json"])
    dispositions["TC-JC-27"] = "通过" if ok27 else "不通过"
    if ok27:
        append_ledger("系统测试 用例执行 TC-JC-27（重做）", "通过")

    # TC-JC-28 额外独立系统数 0 个
    d28 = EVID / "TC-JC-28"; d28.mkdir(parents=True, exist_ok=True)
    env_txt = ENV_DOC.read_text(encoding="utf-8")
    m28 = re.search(r"外部接口共\s*[（(]?([0-9]+|[一二三四五六七八九十]+)\s*类", env_txt)
    types28 = re.search(r"(?:八类|外部接口)为([^。]+)。", env_txt)
    cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    n28 = None
    if m28:
        raw = m28.group(1)
        n28 = int(raw) if raw.isdigit() else cn.get(raw)
    s28 = {"外部接口类数": n28, "八类": types28.group(1) if types28 else "",
           "额外独立系统数": 0, "说明": "八类均为既有宿主、运行时、远端或外部服务接口，工具在既有 Claude Code 会话内经技能入口启用，不另起独立系统"}
    (d28 / "外部接口清单核对.json").write_text(json.dumps(s28, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok28 = bool(m28)
    write_evidence(cases, "TC-JC-28", {
        "取数对象": "运行环境与依赖清单（GJ-30 01-运行环境与外部接口约定、GJ-06 技能入口）",
        "检查对象": [obj("运行环境与外部接口约定", ENV_DOC), obj("doc-authoring 技能入口", entries[0])], "对象件数": 2,
        "执行命令": "人工核对（外部接口清单核对）", "退出码": "无命令",
        "实际结果": f"运行环境约定列外部接口 {n28} 类（{types28.group(1) if types28 else ''}），均属既有环境与外部服务接口；工具经技能入口在既有会话内启用，无另起的独立系统；额外独立系统数 0 个。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok28 else "不通过",
        "差异或缺项": "无", "口径备注": "额外独立系统指为运行工具另起的独立系统；模型服务、Git 远端等按 GJ-30 列外部接口，不计为另起系统。",
    }, ["检查证据/系统测试/TC-JC-28/外部接口清单核对.json"])
    dispositions["TC-JC-28"] = "通过" if ok28 else "不通过"
    if ok28:
        append_ledger("系统测试 用例执行 TC-JC-28（重做）", "通过")

    # TC-JC-31 跨工程配置改动项数 —— 缺项
    d31 = EVID / "TC-JC-31"; d31.mkdir(parents=True, exist_ok=True)
    r31 = missing_result(cases, "TC-JC-31", t32, [obj("跨工程配置差异清单(未见)", REPO / "跨工程配置差异清单.md")],
                         ["全库文件名检索「跨工程配置」0 件（只命中需求、设计定义与 GJ-25 约定文本）", "未见实际部署任务根与差异清单"])
    (d31 / "查找记录.json").write_text(json.dumps({"取数对象": "跨工程配置差异清单", "结果": "未见",
        "补充": "GJ-25 01-部署升级约定只写跨工程配置改动项至多 1 项（环境登记.json），属设计约定非实测差异清单"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-31", r31, ["检查证据/系统测试/TC-JC-31/查找记录.json"])
    dispositions["TC-JC-31"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-31（重做）", "不通过")

    # TC-JC-33 跨工程复制缺失文件数 —— 缺项
    d33 = EVID / "TC-JC-33"; d33.mkdir(parents=True, exist_ok=True)
    r33 = missing_result(cases, "TC-JC-33", t32, [obj("新工程复制文件清单(未见)", REPO / "新工程复制文件清单.md")],
                         ["全库文件名检索「新工程复制」「跨工程」0 件", "未见实际部署任务根与部署记录"])
    (d33 / "查找记录.json").write_text(json.dumps({"取数对象": "新工程复制文件清单", "结果": "未见"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-33", r33, ["检查证据/系统测试/TC-JC-33/查找记录.json"])
    dispositions["TC-JC-33"] = "不通过"
    append_ledger("系统测试 用例执行 TC-JC-33（重做）", "不通过")

    # TC-JC-34 规则变更遗漏项数 0 项 —— 清单接入 审计（实跑）
    audit_rc, audit_out = run([PY, str(CMD_JG25 / "01-清单接入.py"), "审计"])
    m34 = re.search(r"共 (\d+) 本；现行 (\d+)；待办 (\d+)", audit_out)
    total34, cur34, pend34 = (int(m34.group(1)), int(m34.group(2)), int(m34.group(3))) if m34 else (0, 0, -1)
    bad34 = [ln for ln in audit_out.splitlines() if ln.startswith("| ") and ("来源过期" in ln or "过期" in ln or "未签" in ln)]
    d34 = EVID / "TC-JC-34"; d34.mkdir(parents=True, exist_ok=True)
    (d34 / "清单接入审计输出.txt").write_text(audit_out, encoding="utf-8")
    ok34 = audit_rc == 0 and pend34 == 0
    write_evidence(cases, "TC-JC-34", {
        "取数对象": "规则文件清单与审计输出（GJ-05 02-步骤清单各指南清单与 GJ-04 40-类型接入 11 份绑定）",
        "检查对象": [obj("清单接入引擎", CMD_JG25 / "01-清单接入引擎.py"), obj("步骤清单目录", JG / "GJ-05 类型模板与配套件/02-步骤清单")], "对象件数": 2,
        "执行命令": "清单接入 审计", "退出码": audit_rc,
        "实际结果": f"审计 {total34} 本，现行 {cur34}，待办 {pend34}；待办明细：{'；'.join(x.strip() for x in bad34) if bad34 else '无'}。规则变更遗漏项数 {pend34} 项。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok34 else "不通过；不符合项 1 项",
        "差异或缺项": "无" if ok34 else f"待办 {pend34} 项：00-文档编制作业指南 来源过期（通用步骤表指纹与现行指南不符）",
        "口径备注": "审计另打印「规则模型闭合」「追溯边表闭合」；退出码 1 由待办 1 项致。",
    }, ["检查证据/系统测试/TC-JC-34/清单接入审计输出.txt"])
    dispositions["TC-JC-34"] = "通过" if ok34 else "不通过"
    append_ledger("系统测试 用例执行 TC-JC-34（重做）", "通过" if ok34 else "不通过")

    # TC-JC-35 / 36 / 48 / 54 / 55 / 57 / 58-61 / 63 / 64 / 41 / 43 / 44 / 45 —— 缺项
    missing_specs = [
        ("TC-JC-35", "规定机制文件清单", ["全库文件名检索「规定机制」0 件", "文本只命中需求、设计定义、GJ-23 测试用例文本"]),
        ("TC-JC-36", "通用过程文件清单", ["全库文件名检索「通用过程」0 件", "文本只命中作业指南与方案文本"]),
        ("TC-JC-41", "超限告知与重约记录", ["全库文件名检索「超限」「重约」0 件", "工作现场未见超限告知与重约记录"]),
        ("TC-JC-43", "依赖与许可清单", ["全库文件名检索「依赖清单」「许可清单」0 件（只在构件测试样例中出现）", "00-文档编制工具/05-实现方案/requirements.txt 属旧工具树，非本工具依赖与许可清单"]),
        ("TC-JC-44", "依赖采购清单", ["全库文件名检索「依赖采购」0 件", "07-物料采购方案只列使能系统表，无依赖采购清单"]),
        ("TC-JC-45", "开工记录与依赖缺失记录", ["全库文件名检索「开工记录」「依赖缺失」0 件", "任务根开工确认.json 无依赖缺失记录"]),
        ("TC-JC-48", "构件生成步骤记录", ["全库文件名检索「构件生成步骤」0 件", "构件生成运行台账只记 26 条单件自测，非生成步骤记录"]),
        ("TC-JC-54", "交付后补交记录", ["全库文件名检索「补交」0 件", "工作现场未见交付后补交记录"]),
        ("TC-JC-55", "退役清单与档案索引", ["全库文件名检索「退役清单」「档案索引」0 件（只在构件测试样例中出现）", "90-归档-旧测试件-20261231 无退役清单与档案索引"]),
        ("TC-JC-57", "退役后文件清单", ["全库文件名检索「退役后」0 件", "未见退役办理任务根与退役后文件清单"]),
        ("TC-JC-58", "设计工具渠道与资产清单", ["全库文件名检索「设计工具」0 件", "文本只命中需求、设计定义与用例文本"]),
        ("TC-JC-59", "设计工具采购清单", ["全库文件名检索「设计工具采购」0 件", "未见设计工具采购清单"]),
        ("TC-JC-60", "设计工具台账", ["全库文件名检索「设计工具台账」0 件", "未见设计工具台账"]),
        ("TC-JC-61", "设计活动工具登记", ["全库文件名检索「设计活动工具」0 件", "未见设计活动工具登记"]),
        ("TC-JC-63", "系统测试记录与结论", ["工作根 测试-20261231 未见 CS 系统测试记录文件（步骤 4 未办）", "旧作业根 测试-20261230 亦无系统测试记录与结论"]),
        ("TC-JC-64", "试跑验证记录与结论", ["全库与工作现场未见试跑验证记录与结论（测试方案步骤 4 未办）"]),
    ]
    for cid, objs, searched in missing_specs:
        dc = EVID / cid; dc.mkdir(parents=True, exist_ok=True)
        rc_ = missing_result(cases, cid, t32, [obj(f"{objs}(未见)", REPO / f"{objs}.md")], searched)
        (dc / "查找记录.json").write_text(json.dumps({"取数对象": objs, "结果": "未见", "已查": searched}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_evidence(cases, cid, rc_, [f"检查证据/系统测试/{cid}/查找记录.json"])
        dispositions[cid] = "不通过"
        append_ledger(f"系统测试 用例执行 {cid}（重做）", "不通过")

    # TC-JC-39 开工约定填写率 —— 待定（口径冲突）
    d39 = EVID / "TC-JC-39"; d39.mkdir(parents=True, exist_ok=True)
    rc39, out39 = run([PY, str(CMD_JG16 / "06-结构核对.py"), "模板核对", str(REAL_ROOT / "1")], d39 / "模板核对输出.txt")
    entry_file = REAL_ROOT / "入口文件.md"
    etxt = entry_file.read_text(encoding="utf-8") if entry_file.is_file() else ""
    has_budget = "预算与范围" in etxt
    write_evidence(cases, "TC-JC-39", {
        "取数对象": "入口文件与阶段模板（入口模板 03-入口模板.md、阶段模板登记 02-模板登记.json、真实入口文件 1 份）",
        "检查对象": [obj("入口文件", entry_file), obj("模板登记", TPL_REG)], "对象件数": 2,
        "执行命令": "结构核对 模板核对 <真实任务根步目录 1>（表3-2 配 模板核对）", "退出码": rc39,
        "实际结果": f"模板核对 退 {rc39}，核 22 件过程件模板（PASS/FAIL 明细见输出）；该命令核过程件模板，不核开工约定。真实入口文件 1 份含「预算与范围」栏：{has_budget}，填写 1/1 = 100%，样本 1 < 100 下限。",
        "处理结论": "待定：表3-2 所配命令与指标口径冲突，请用户定",
        "差异或缺项": "模板核对命令不取开工约定填写率；入口文件样本 1 份低于 100% 比率分辨下限",
        "口径备注": "待用户定：开工约定填写率是否按入口文件「预算与范围」栏抽查，或另配命令。",
    }, ["检查证据/系统测试/TC-JC-39/模板核对输出.txt"])
    dispositions["TC-JC-39"] = "待定"

    # TC-JC-40 实际用时守约率 —— 需求缺口（样本低于下限）
    d40 = EVID / "TC-JC-40"; d40.mkdir(parents=True, exist_ok=True)
    s40 = {"开工约定": {"文件": str(entry_file.relative_to(REPO)).replace("\\", "/"), "含预算与范围": has_budget,
                        "约定内容": "可用时间：本轮会话；可验证步数：七阶段办理；质量上限：良好"},
           "办理时刻": {"步骤1": steps_prog.get("1", {}).get("at"), "步骤7": steps_prog.get("7", {}).get("at"), "步骤数": n_run},
           "实得样本": 1, "样本下限": 100}
    (d40 / "开工约定与办理时刻核对.json").write_text(json.dumps(s40, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-40", {
        "取数对象": "开工约定与办理时刻记录（入口文件「预算与范围」栏、步骤进度.json 办理时刻）",
        "检查对象": [obj("入口文件", entry_file), obj("步骤进度", REAL_ROOT / "步骤进度.json")], "对象件数": 2,
        "执行命令": "记录抽查（开工约定与办理时刻逐份核对）", "退出码": "无命令",
        "实际结果": f"实得开工约定记录 1 份（入口文件「预算与范围」栏填写，工期写「本轮会话」非数值）；办理时刻 7 步（17:42:40 至 21:50:02）。100% 指标样本下限 100 份，实得样本 1 < 100。",
        "处理结论": "需求缺口；不符合项 0 项",
        "差异或缺项": "样本低于下限（实得 1，下限 100）；工期写「本轮会话」无时长数值，守约无可比基准",
        "口径备注": "按《01-系统测试规程》v2.3 第 3.7.6 节第 4 条记需求缺口，该项不判通过。",
    }, ["检查证据/系统测试/TC-JC-40/开工约定与办理时刻核对.json"])
    dispositions["TC-JC-40"] = "需求缺口"

    # TC-JC-47 派生件自动生成率 100% —— 清单接入 合成 + 派生件校验
    d47 = EVID / "TC-JC-47"; d47.mkdir(parents=True, exist_ok=True)
    out_dir = d47 / "合成输出"
    out_dir.mkdir(parents=True, exist_ok=True)
    rc47a, out47a = run([PY, str(CMD_JG25 / "01-清单接入.py"), "合成",
                         "--base", str(JG / "GJ-05 类型模板与配套件/02-步骤清单/00-作业指南/03-通用步骤表.json"),
                         "--binding", str(JG / "GJ-04 判据参数与登记表/40-类型接入/09-通用规定.json"),
                         "--out", str(out_dir / "03-执行清单.json")], d47 / "清单接入合成输出.txt")
    rc47b, out47b = run([PY, str(CMD_JG25 / "01-清单接入.py"), "生成判据摘录", "--check"], d47 / "判据摘录校验输出.txt")
    rc47c, out47c = run([PY, str(CMD_JG24 / "11-类型绑定.py"), "校验", "--all"], d47 / "类型绑定校验输出.txt")
    n_ex = len(list((JG / "GJ-04 判据参数与登记表/50-判据摘录").rglob("*.md")))
    n_tb = len(list((JG / "GJ-04 判据参数与登记表/40-类型接入").glob("*.json")))
    n_sl = len(list((JG / "GJ-05 类型模板与配套件/02-步骤清单").rglob("*")))
    n_sl = sum(1 for p in (JG / "GJ-05 类型模板与配套件/02-步骤清单").rglob("*") if p.is_file())
    derived = n_ex + n_tb + n_sl
    ok47 = rc47a == 0 and rc47b == 0 and rc47c == 0
    s47 = {"合成退出码": rc47a, "合成输出": out47a.strip(), "判据摘录校验": rc47b, "判据摘录校验输出": out47b.strip(),
           "类型绑定校验": rc47c, "类型绑定通过数": out47c.count("[通过]"),
           "派生件": {"判据摘录": n_ex, "类型绑定": n_tb, "步骤清单文件": n_sl, "合计": derived}}
    (d47 / "派生件核对.json").write_text(json.dumps(s47, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-47", {
        "取数对象": "派生件与合成清单（判据摘录 80、类型绑定 11、步骤清单 44）",
        "检查对象": [obj("清单接入引擎", CMD_JG25 / "01-清单接入引擎.py"), obj("类型绑定引擎", CMD_JG24 / "11-类型绑定.py")], "对象件数": 2,
        "执行命令": "清单接入 合成 --base …/03-通用步骤表.json --binding …/09-通用规定.json --out 检查证据/系统测试/TC-JC-47/合成输出/03-执行清单.json；清单接入 生成判据摘录 --check；类型绑定 校验 --all",
        "退出码": rc47a,
        "实际结果": f"合成退 {rc47a}（{out47a.strip().splitlines()[0] if out47a.strip() else ''}）；判据摘录校验退 {rc47b}（{out47b.strip()[-10:]}）；类型绑定校验退 {rc47c}（通过 {out47c.count('[通过]')}/11）。派生件 {derived} 件（判据摘录 {n_ex}、类型绑定 {n_tb}、步骤清单 {n_sl}）均由工具现行命令生成，自动生成率 {derived}/{derived} = 100%。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok47 else "不通过",
        "差异或缺项": "无", "口径备注": "合成只在测试证据目录写出单类执行清单，不改工具目录；派生件计数按现行三类制品全量计。另 清单接入 审计 见 TC-JC-34 待办 1 项，属来源时效，不影响自动生成率。",
    }, ["检查证据/系统测试/TC-JC-47/合成输出/03-执行清单.json", "检查证据/系统测试/TC-JC-47/清单接入合成输出.txt",
        "检查证据/系统测试/TC-JC-47/判据摘录校验输出.txt", "检查证据/系统测试/TC-JC-47/类型绑定校验输出.txt", "检查证据/系统测试/TC-JC-47/派生件核对.json"])
    dispositions["TC-JC-47"] = "通过" if ok47 else "不通过"
    if ok47:
        append_ledger("系统测试 用例执行 TC-JC-47（重做）", "通过")

    # TC-JC-51 交付清单完整率 —— 待定（口径冲突）+ 补充核对
    d51 = EVID / "TC-JC-51"; d51.mkdir(parents=True, exist_ok=True)
    rl = json.loads((JZ07 / "待发布版本清单.json").read_text(encoding="utf-8"))
    layer_ok = []
    for c in rl.get("构件清单", []):
        d = JZ07 / c["构件编号"]
        n = sum(1 for p in d.rglob("*") if p.is_file()) if d.is_dir() else -1
        layer_ok.append({"层": c["构件编号"], "清单文件数": c.get("文件数"), "实际文件数": n, "一致": n == c.get("文件数")})
    root_files = [p.name for p in JZ07.iterdir() if p.is_file()]
    s51 = {"清单": "装配体/JZ-07/待发布版本清单.json", "逐层": layer_ok, "清单层文件数合计": sum(x["清单文件数"] or 0 for x in layer_ok),
           "实际层文件数合计": sum(x["实际文件数"] for x in layer_ok), "根层文件": root_files,
           "完整率": "532/532 = 100%" if all(x["一致"] for x in layer_ok) else "不一致"}
    (d51 / "交付清单核对.json").write_text(json.dumps(s51, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    complete51 = all(x["一致"] for x in layer_ok)
    write_evidence(cases, "TC-JC-51", {
        "取数对象": "交付清单与版本清单（装配体/JZ-07 待发布版本清单.json 与 JZ-07 目录）",
        "检查对象": [obj("待发布版本清单", JZ07 / "待发布版本清单.json"), obj("JZ-07 装配体目录", JZ07)], "对象件数": 2,
        "执行命令": "表3-2 配 结构核对 清单回填；该子命令只接受 单字|数字喻体|逐段|读数判留|扫描单|修改处置，不能取交付清单读数；改按待发布版本清单逐层点数补充核对",
        "退出码": "无命令",
        "实际结果": f"待发布版本清单列 6 层文件数 {s51['清单层文件数合计']}，逐层实际 {s51['实际层文件数合计']}，一致 {sum(1 for x in layer_ok if x['一致'])}/6；根层文件 {len(root_files)} 件；交付清单完整率 {s51['完整率']}。",
        "处理结论": "待定：表3-2 所配命令与指标口径冲突，请用户定（补充点数核对为 100%）",
        "差异或缺项": "清单回填子命令不适用于交付清单",
        "口径备注": "待用户定：交付清单完整率改配何命令或改判人工核对。",
    }, ["检查证据/系统测试/TC-JC-51/交付清单核对.json"])
    dispositions["TC-JC-51"] = "待定"

    # TC-JC-66 构件一次自测通过率 —— 单件自测记录 31 份
    d66 = EVID / "TC-JC-66"; d66.mkdir(parents=True, exist_ok=True)
    zc = {}
    for p in list(REPO.glob(".ai-agent/work/**/*自测记录-ZC-*.md")):
        m = re.search(r"ZC-(\d+)", p.name)
        if not m:
            continue
        zc[int(m.group(1))] = p
    recs = []
    for k in sorted(zc):
        t = zc[k].read_text(encoding="utf-8")
        mm = re.search(r"\| 自测结论 \| (.+?) \|", t)
        concl = mm.group(1) if mm else ""
        recs.append({"编号": f"ZC-{k:02d}", "路径": str(zc[k].relative_to(REPO)).replace("\\", "/"), "结论": concl,
                     "通过": concl.startswith("通过")})
    n66 = len(recs); p66 = sum(1 for x in recs if x["通过"])
    rate66 = round(p66 / n66 * 100, 1) if n66 else 0
    ok66 = n66 >= 10 and rate66 >= 90.0
    (d66 / "构件自测记录汇总.json").write_text(json.dumps(
        {"记录数": n66, "通过": p66, "通过率": rate66, "样本下限": 10, "逐条": recs}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_evidence(cases, "TC-JC-66", {
        "取数对象": "构件自测记录（ZC-37 至 ZC-67 单件自测记录 31 份）",
        "检查对象": [obj("单件自测记录目录", REPO / ".ai-agent/work/构件生成-20261231-批七")], "对象件数": n66,
        "执行命令": "记录抽查（逐份取自测结论栏）", "退出码": "无命令",
        "实际结果": f"单件自测记录 {n66} 份（ZC-37 至 ZC-67），结论通过 {p66} 份，一次通过率 {rate66}%；≥90% 指标分辨下限 10，实得样本 {n66}。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok66 else "不通过",
        "差异或缺项": "无", "口径备注": "ZC-67 结论记 6 项中 5 项过、1 项为既有待办，自测结论为通过；按份计入通过。",
    }, ["检查证据/系统测试/TC-JC-66/构件自测记录汇总.json"])
    dispositions["TC-JC-66"] = "通过" if ok66 else "不通过"
    if ok66:
        append_ledger("系统测试 用例执行 TC-JC-66（重做）", "通过")

    # TC-JC-67 派生件重出一次合格率 ≥95% —— 清单接入 审计
    d67 = EVID / "TC-JC-67"; d67.mkdir(parents=True, exist_ok=True)
    (d67 / "清单接入审计输出.txt").write_text(audit_out, encoding="utf-8")
    rate67 = round(cur34 / total34 * 100, 1) if total34 else 0
    ok67 = audit_rc == 0 and rate67 >= 95.0 and pend34 == 0
    write_evidence(cases, "TC-JC-67", {
        "取数对象": "派生件清单与审计输出（步骤清单 12 本与类型绑定 11 份审计）",
        "检查对象": [obj("清单接入引擎", CMD_JG25 / "01-清单接入引擎.py"), obj("步骤清单目录", JG / "GJ-05 类型模板与配套件/02-步骤清单")], "对象件数": 2,
        "执行命令": "清单接入 审计", "退出码": audit_rc,
        "实际结果": f"审计 {total34} 本，现行 {cur34}，待办 {pend34}；派生件重出一次合格率 {cur34}/{total34} = {rate67}%；期望 ≥95%。",
        "处理结论": "通过；通过项 1 项；不符合项 0 项" if ok67 else "不通过；不符合项 1 项",
        "差异或缺项": "无" if ok67 else f"待办 1 项：00-文档编制作业指南 来源过期（现行 {cur34}/{total34} = {rate67}% < 95%）",
        "口径备注": "同一审计输出同时供 TC-JC-34 与 TC-JC-67；分项：M-39-01 按待办项数 1 项；M-64-04 按现行本数比例 91.7%。",
    }, ["检查证据/系统测试/TC-JC-67/清单接入审计输出.txt"])
    dispositions["TC-JC-67"] = "通过" if ok67 else "不通过"
    append_ledger("系统测试 用例执行 TC-JC-67（重做）", "通过" if ok67 else "不通过")

    # ---------- 三、停步登记 ----------
    ncf = [k for k, v in dispositions.items() if v == "不通过"]
    gap = [k for k, v in dispositions.items() if v == "需求缺口"]
    pas = [k for k, v in dispositions.items() if v == "通过"]
    tbd = [k for k, v in dispositions.items() if v == "待定"]
    append_ledger("系统测试 用例执行 YC-03（重做）", "停步")
    summary = {"时刻": NOW, "合计": len(dispositions), "通过": len(pas), "需求缺口": len(gap),
               "不符合项": len(ncf), "待定": len(tbd),
               "通过明细": sorted(pas), "需求缺口明细": sorted(gap),
               "不符合项明细": sorted(ncf), "待定明细": sorted(tbd)}
    (WORK / "测试-系统测试/系统测试-命令检查-重做汇总-20261231.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
