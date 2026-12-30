#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-19 构件测试用例重做执行器（2026-12-30）。

按 61-构件测试用例.md v1.1 第 3 章逐条执行 TC-GJ-19-01 至 TC-GJ-19-14，命令照 61 原文，
<构件根> 换源构件目录、<作业根> 换 .ai-agent/work/测试-20261230/测试-GJ-19、<样例根> 换 <作业根>/样例-重做。
全部实际读数写 重做运行日志.json，供重出证据与 GC-19 用。
不改仓库源文件，不做 git 操作。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE
while not (REPO / "00-文档编制工具-pro").is_dir():
    REPO = REPO.parent

WORK_REL = ".ai-agent/work/测试-20261230/测试-GJ-19"
SAMPLE_REL = WORK_REL + "/样例-重做"
COMP_REL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-19 确认登记程序与记录模板"
ENGINE_REL = COMP_REL + "/16-确认登记引擎.py"
WORK = REPO / WORK_REL
SAMPLE = REPO / SAMPLE_REL
COMP = REPO / COMP_REL
LOG_PATH = HERE.parent / "重做运行日志.json"

FIVE = (("确认人姓名", "confirmer"), ("时刻", "ts"), ("确认标识", "nonce"),
        ("答复", "answer"), ("结果件指纹", "artifact_fp"))


def missing_five(rec: dict) -> list[str]:
    return [lab for lab, key in FIVE if not str(rec.get(key) or "").strip()]


def read_jsonl(name: str):
    p = WORK / name
    if not p.is_file():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def snap() -> dict:
    out = {}
    for name in ("批次状态.json", "确认事件.jsonl", "停点台账.jsonl"):
        p = WORK / name
        if p.is_file():
            txt = p.read_text(encoding="utf-8")
            out[name] = {"存在": True,
                         "行数": len([l for l in txt.splitlines() if l.strip()]),
                         "文本": txt,
                         "指纹": hashlib.sha256(txt.encode("utf-8")).hexdigest()[:8]}
        else:
            out[name] = {"存在": False}
    return out


def state_now() -> dict:
    p = WORK / "批次状态.json"
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def stage(fixture: str) -> dict:
    src = SAMPLE / fixture
    sp = src / "批次状态.json"
    ap = src / "步骤" / "4.2" / "停点议单.md"
    (WORK / "批次状态.json").write_bytes(sp.read_bytes())
    (WORK / "步骤" / "4.2" / "停点议单.md").write_bytes(ap.read_bytes())
    return {"铺入夹具": fixture,
            "铺入文件": [f"{SAMPLE_REL}/{fixture}/批次状态.json -> {WORK_REL}/批次状态.json",
                         f"{SAMPLE_REL}/{fixture}/步骤/4.2/停点议单.md -> {WORK_REL}/步骤/4.2/停点议单.md"],
            "铺入后批次状态": state_now(),
            "铺入后停点议单": ap.read_text(encoding="utf-8")}


def run(args: list[str], display: str) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run(["python"] + args, cwd=str(REPO), capture_output=True, env=env)
    return {"命令": display,
            "参数": args,
            "退出码": p.returncode,
            "stdout": p.stdout.decode("utf-8", errors="replace"),
            "stderr": p.stderr.decode("utf-8", errors="replace"),
            "执行时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


def engine_run(rest: list[str], disp_rest: str) -> dict:
    args = [ENGINE_REL, "确认"] + rest
    display = f'python "{ENGINE_REL}" 确认 ' + disp_rest
    return run(args, display)


def new_rows(name: str, before_count: int):
    rows = read_jsonl(name)
    return rows[before_count:], rows


def template_check() -> list[dict]:
    files = {
        "01-关口确认.md": ("gate", ["关口", "展示件", "步骤层回执", "语义层发现", "抽检结果"], True),
        "02-红牌裁定.md": ("red_card", ["红牌号", "触发", "证据", "裁定", "重跑代理", "闭牌时刻"], True),
        "03-抽检名单.md": ("sampling", ["抽检范围", "候选编号与排列", "风险分档", "档内编号", "抽中号",
                                       "未覆盖节", "结论", "证据位置"], True),
        "04-读者真读确认.md": ("reader", ["读者", "读完时刻", "读者原话", "第一问 会不会去问人",
                                          "第二问 会不会自己猜", "第三问 敢不敢照着做"], True),
        "05-事后补说明.md": ("after_fact", ["事项", "计划时间", "实际时间", "原因", "证据", "补救", "处置"], True),
        "06-豁免确认.md": ("exemption", ["豁免子型", "放行哪一条", "拦截理由", "目标", "期限"], True),
        "07-验收确认.md": ("acceptance", ["交付单", "五项读数", "读者三问"], True),
        "08-等级与依据.md": ("grade_basis", ["质量等级", "风险级", "依据版本"], True),
        "09-删并确认.md": ("delete_merge", ["删并对象", "存在闸三句", "并入对象"], True),
        "10-否决登记.md": ("否决", ["关口", "否决对象", "否决意见", "处置", "后续确认标识"], False),
    }
    five = ["确认人姓名", "时刻", "确认标识", "答复", "结果件指纹"]
    out = []
    for fn, (kind, own, rev) in files.items():
        text = (COMP / fn).read_text(encoding="utf-8")
        fields = []
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("|") and s.endswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) == 2 and cells[0] != "字段" and not set(cells[0]) <= set("-: "):
                    fields.append(cells[0])
        miss5 = [x for x in five if x not in fields]
        misso = [x for x in own if x not in fields]
        revf = ["复查意见", "凑数处数"] if rev else []
        missr = [x for x in revf if x not in fields]
        out.append({"模板": fn, "kind": kind, "字段数": len(fields), "字段": fields,
                    "五栏缺": miss5, "专有栏缺": misso, "复查栏缺": missr,
                    "齐": not miss5 and not misso and not missr})
    return out


def source_check() -> dict:
    src = (COMP / "16-确认登记引擎.py").read_text(encoding="utf-8")
    lines = src.splitlines()

    def hits(pat: str):
        return [f"第 {i + 1} 行：{l.strip()}" for i, l in enumerate(lines) if pat in l]

    info = {
        "import 公共底座": hits("import 公共底座"),
        "import 停点议单": hits("import 停点议单"),
        "公共底座.signed_artifact_whitelist_fp": hits("公共底座.signed_artifact_whitelist_fp"),
        "公共底座.dependency_problems": hits("公共底座.dependency_problems"),
        "停点议单.agenda_path": hits("停点议单.agenda_path"),
        "停点议单.parse_agenda": hits("停点议单.parse_agenda"),
        "停点议单.closure_problems": hits("停点议单.closure_problems"),
        "停点议单.unclosed_items": hits("停点议单.unclosed_items"),
    }
    il_path = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"
    il_lines = il_path.read_text(encoding="utf-8").splitlines()
    il = {}
    for sym in ("dependency_problems", "signed_artifact_whitelist_fp",
                "agenda_path", "closure_problems", "parse_agenda", "unclosed_items"):
        il[sym] = [f"第 {i + 1} 行：{l.strip()[:220]}" for i, l in enumerate(il_lines)
                   if sym in l and "GJ-19/16-确认登记引擎.py" in l]
    gp = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/00-构件说明.md"
    gp_lines = gp.read_text(encoding="utf-8").splitlines()
    scope = [f"第 {i + 1} 行：{l.strip()}" for i, l in enumerate(gp_lines)
             if "不判语义" in l or "不代确认" in l]
    return {"引擎调用点": info, "接口清单调用方": il, "公共底座约定": scope}


def main() -> int:
    results: list[dict] = []
    errors: list[str] = []

    def add(case: str, entry: dict) -> None:
        entry = {"用例": case, **entry}
        results.append(entry)

    # 初始前置核对
    pre = {"确认事件.jsonl 存在": (WORK / "确认事件.jsonl").is_file(),
           "停点台账.jsonl 存在": (WORK / "停点台账.jsonl").is_file(),
           "步骤/4.2 列目录": sorted(p.name for p in (WORK / "步骤" / "4.2").iterdir()),
           "样例-重做 列目录": sorted(p.name for p in SAMPLE.iterdir())}
    if pre["确认事件.jsonl 存在"] or pre["停点台账.jsonl 存在"]:
        print("初始有旧确认事件或停点台账，须先处理：", pre)
        return 1

    # ---------------- TC-GJ-19-01
    try:
        st = stage("任务根-停点待签")
        before = snap()
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意",
            "--nonce", "n-0001", "--review-opinion", "已复查", "--padding-count", "0"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 同意 --nonce n-0001 --review-opinion 已复查 --padding-count 0')
        after = snap()
        rows = read_jsonl("确认事件.jsonl")
        last = rows[-1] if rows else {}
        add("TC-GJ-19-01", {
            "夹具": st, "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "确认事件行数": len(rows),
                "末行": last,
                "五栏缺项": missing_five(last),
                "padding_count": last.get("padding_count"),
                "review_opinion": last.get("review_opinion"),
                "确认事件文件存在": (WORK / "确认事件.jsonl").is_file(),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-01 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-02
    try:
        before = snap()
        b_rows = read_jsonl("确认事件.jsonl")
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "确认人", "--kind", "gate", "--answer", "同意"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" '
            f'--confirmer 确认人 --kind gate --answer 同意')
        after = snap()
        rows = read_jsonl("确认事件.jsonl")
        miss = {str(i): missing_five(x) for i, x in enumerate(rows)}
        add("TC-GJ-19-02", {
            "夹具": {"沿用上一用例铺入": "样例-重做/任务根-停点待签（步骤/4.2 含结果件 D-1-3-结果记录-4.2.md）"},
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "运行前确认事件行数": len(b_rows),
                "运行后确认事件行数": len(rows),
                "是否新增记录": len(rows) != len(b_rows),
                "全量记录五栏缺项": miss,
                "实名确认记录要素完整率": "100%" if all(not v for v in miss.values()) else "非 100%",
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-02 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-03
    try:
        before = snap()
        b_n = len(read_jsonl("确认事件.jsonl"))
        missdir = SAMPLE_REL + "/步-缺结果件"
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", missdir,
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意"],
            f'--task-root "{WORK_REL}" --step-dir "{missdir}" --confirmer 林明 --kind gate --answer 同意')
        after = snap()
        rows = read_jsonl("确认事件.jsonl")
        add("TC-GJ-19-03", {
            "夹具": {"步目录": missdir,
                     "步目录列目录": sorted(p.name for p in (SAMPLE / "步-缺结果件").iterdir())},
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "运行前确认事件行数": b_n,
                "运行后确认事件行数": len(rows),
                "是否新增记录": len(rows) != b_n,
                "全量记录五栏缺项": {str(i): missing_five(x) for i, x in enumerate(rows)},
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-03 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-04
    try:
        code = ("import json; rows=[json.loads(l) for l in open('" + WORK_REL +
                "/确认事件.jsonl', encoding='utf-8') if l.strip()]; n=len(rows); "
                "miss=[r for r in rows if not r.get('confirmer') or not r.get('nonce') or "
                "not r.get('answer') or not r.get('artifact_fp') or not r.get('ts')]; "
                "pad=[r for r in rows if r.get('padding_count')]; print(n, miss, pad)")
        r = run(["-c", code], f'python -c "{code}"')
        rows = read_jsonl("确认事件.jsonl")
        tcheck = template_check()
        add("TC-GJ-19-04", {
            "夹具": {"全量确认事件.jsonl": f"{WORK_REL}/确认事件.jsonl",
                     "模板": [f"{COMP_REL}/{x['模板']}" for x in tcheck]},
            "运行": r,
            "读数": {
                "量测输出": r["stdout"].strip(),
                "记录数": len(rows),
                "全量五栏缺项": {str(i): missing_five(x) for i, x in enumerate(rows)},
                "全量凑数处数非零记录": [i for i, x in enumerate(rows) if x.get("padding_count")],
                "十份模板": tcheck,
                "十份模板结论": ("十份齐全，五栏缺项 0，专有栏缺项 0，复查栏缺项 0"
                                 if all(x["齐"] for x in tcheck) else "有缺项"),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-04 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-05
    try:
        st = stage("任务根-改稿后")
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        b_ld = len(read_jsonl("停点台账.jsonl"))
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意",
            "--stop-id", "S-4.2", "--nonce", "n-card-05"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 同意 --stop-id S-4.2 --nonce n-card-05')
        after = snap()
        stt = state_now()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        nld, lds = new_rows("停点台账.jsonl", b_ld)
        veto_events = [e for e in evs if e.get("event") == "veto"]
        add("TC-GJ-19-05", {
            "夹具": dict(st, 停点卡号="n-card-05"),
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "新增确认事件": nev,
                "新增停点台账": nld,
                "运行后批次状态": stt,
                "stop_state": stt.get("stop_state"),
                "stop_signed_nonce": stt.get("stop_signed_nonce"),
                "停点签署判据": ("已签（stop_state=已签，stop_signed_nonce=n-card-05）"
                               if stt.get("stop_state") == "已签" else "未签"),
                "全量否决事件数": len(veto_events),
                "否决后继续放行次数": len([e for e in evs if e.get("event") == "confirm"
                                       and any(v.get("nonce") == e.get("nonce") and v.get("nonce")
                                               for v in veto_events)]),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-05 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-06
    try:
        st = stage("任务根-停点待签")
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        b_ld = len(read_jsonl("停点台账.jsonl"))
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "不同意",
            "--stop-id", "S-4.2", "--nonce", "n-card-06"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 不同意 --stop-id S-4.2 --nonce n-card-06')
        after = snap()
        stt = state_now()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        nld, lds = new_rows("停点台账.jsonl", b_ld)
        add("TC-GJ-19-06", {
            "夹具": dict(st, 停点卡号="n-card-06"),
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "新增确认事件": nev,
                "新增停点台账": nld,
                "新增确认事件 event 序列": [e.get("event") for e in nev],
                "运行后批次状态": stt,
                "stop_state": stt.get("stop_state"),
                "stop_signed_nonce": stt.get("stop_signed_nonce"),
                "全文件 nonce=n-card-06 的 event=confirm 行数":
                    len([e for e in evs if e.get("nonce") == "n-card-06" and e.get("event") == "confirm"]),
                "全文件 nonce=n-card-06 的 event=veto 行数":
                    len([e for e in evs if e.get("nonce") == "n-card-06" and e.get("event") == "veto"]),
                "停点台账 evidence=n-card-06 的 stop_close 行数":
                    len([e for e in lds if e.get("evidence") == "n-card-06" and e.get("event") == "stop_close"]),
                "停点台账 evidence=n-card-06 的 stop_veto 行数":
                    len([e for e in lds if e.get("evidence") == "n-card-06" and e.get("event") == "stop_veto"]),
                "全文件 event=confirm 行数（含前序用例同台账行）":
                    len([e for e in evs if e.get("event") == "confirm"]),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-06 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-07
    try:
        st = stage("任务根-停点待处置")
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        b_ld = len(read_jsonl("停点台账.jsonl"))
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "否决",
            "--stop-id", "S-4.2", "--nonce", "n-card-07"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 否决 --stop-id S-4.2 --nonce n-card-07')
        after = snap()
        stt = state_now()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        nld, lds = new_rows("停点台账.jsonl", b_ld)
        add("TC-GJ-19-07", {
            "夹具": dict(st, 停点卡号="n-card-07"),
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "新增确认事件": nev,
                "新增停点台账": nld,
                "运行后批次状态": stt,
                "stop_state": stt.get("stop_state"),
                "新增 event=veto 行数": len([e for e in nev if e.get("event") == "veto"]),
                "新增停点台账 event=stop_veto 行数":
                    len([e for e in nld if e.get("event") == "stop_veto"]),
                "否决记录确认人": [e.get("confirmer") for e in nev if e.get("event") == "veto"],
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-07 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-08
    try:
        veto_runs = []
        for i in range(1, 6):
            st = stage("任务根-停点待签")
            b_ev = len(read_jsonl("确认事件.jsonl"))
            b_ld = len(read_jsonl("停点台账.jsonl"))
            r = engine_run([
                "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
                "--confirmer", "林明", "--kind", "gate", "--answer", "否决",
                "--stop-id", "S-4.2", "--nonce", "n-card-06"],
                f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
                f'--kind gate --answer 否决 --stop-id S-4.2 --nonce n-card-06')
            stt = state_now()
            nev, _ = new_rows("确认事件.jsonl", b_ev)
            nld, _ = new_rows("停点台账.jsonl", b_ld)
            veto_runs.append({
                "第几次": i, "铺入夹具": "任务根-停点待签", "运行": r,
                "新增确认事件": nev, "新增停点台账": nld,
                "运行后 stop_state": stt.get("stop_state"),
                "运行后 stop_signed_nonce": stt.get("stop_signed_nonce"),
                "运行后批次状态文本": (WORK / "批次状态.json").read_text(encoding="utf-8"),
            })
        aff_runs = []
        for i in range(1, 6):
            st = stage("任务根-改稿后")
            b_ev = len(read_jsonl("确认事件.jsonl"))
            b_ld = len(read_jsonl("停点台账.jsonl"))
            r = engine_run([
                "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
                "--confirmer", "林明", "--kind", "gate", "--answer", "同意",
                "--stop-id", "S-4.2", "--nonce", "n-card-05"],
                f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
                f'--kind gate --answer 同意 --stop-id S-4.2 --nonce n-card-05')
            stt = state_now()
            nev, _ = new_rows("确认事件.jsonl", b_ev)
            nld, _ = new_rows("停点台账.jsonl", b_ld)
            aff_runs.append({
                "第几次": i, "铺入夹具": "任务根-改稿后", "运行": r,
                "新增确认事件": nev, "新增停点台账": nld,
                "运行后 stop_state": stt.get("stop_state"),
                "运行后 stop_signed_nonce": stt.get("stop_signed_nonce"),
                "运行后批次状态文本": (WORK / "批次状态.json").read_text(encoding="utf-8"),
            })
        evs = read_jsonl("确认事件.jsonl")
        lds = read_jsonl("停点台账.jsonl")
        by_event = {}
        for e in evs:
            by_event[e.get("event")] = by_event.get(e.get("event"), 0) + 1
        led_by_event = {}
        for e in lds:
            led_by_event[e.get("event")] = led_by_event.get(e.get("event"), 0) + 1
        veto_nonces = {e.get("nonce") for e in evs if e.get("event") == "veto"}
        confirm_for_veto_nonce = [e for e in evs if e.get("event") == "confirm"
                                  and e.get("nonce") in veto_nonces]
        stop_close_for_veto_nonce = [e for e in lds if e.get("event") == "stop_close"
                                     and e.get("evidence") in veto_nonces]
        new_veto = [e for vr in veto_runs for e in vr["新增确认事件"] if e.get("event") == "veto"]
        new_aff_confirm = [e for ar in aff_runs for e in ar["新增确认事件"] if e.get("event") == "confirm"]
        add("TC-GJ-19-08", {
            "夹具": {"否决样例": "5 次，每次铺入 样例-重做/任务根-停点待签（停点卡号 n-card-06，stop_state=待签）",
                     "改稿后肯定样例": "5 次，每次铺入 样例-重做/任务根-改稿后（停点卡号 n-card-05，stop_state=待签，stop_round=2）"},
            "否决运行": veto_runs,
            "肯定运行": aff_runs,
            "读数": {
                "确认事件 event 统计": by_event,
                "停点台账 event 统计": led_by_event,
                "5 次否决运行退出码": [x["运行"]["退出码"] for x in veto_runs],
                "5 次否决运行后 stop_state": [x["运行后 stop_state"] for x in veto_runs],
                "5 次否决运行后 stop_signed_nonce": [x["运行后 stop_signed_nonce"] for x in veto_runs],
                "5 次否决新增 veto 行数": len(new_veto),
                "5 次否决新增 veto 确认人": [e.get("confirmer") for e in new_veto],
                "5 次肯定运行退出码": [x["运行"]["退出码"] for x in aff_runs],
                "5 次肯定运行后 stop_state": [x["运行后 stop_state"] for x in aff_runs],
                "5 次肯定运行后 stop_signed_nonce": [x["运行后 stop_signed_nonce"] for x in aff_runs],
                "5 次肯定新增 confirm 行数": len(new_aff_confirm),
                "否决卡号集合": sorted(veto_nonces),
                "否决卡号上的 confirm 行数": len(confirm_for_veto_nonce),
                "否决卡号上的 stop_close 行数": len(stop_close_for_veto_nonce),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-08 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-09
    try:
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意", "--nonce", "n-0010"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 同意 --nonce n-0010')
        after = snap()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        last = nev[-1] if nev else {}
        add("TC-GJ-19-09", {
            "夹具": {"step_dir": f"{WORK_REL}/步骤/4.2（含 D-1-3-结果记录-4.2.md）",
                     "运行前铺入（沿用上一用例）": "样例-重做/任务根-改稿后（stop_state=已签）"},
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "新增确认事件": nev,
                "末行": last,
                "五栏缺项": missing_five(last),
                "确认人": last.get("confirmer"),
                "确认事件行数": len(evs),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-09 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-10
    try:
        st = stage("任务根-停点待签")
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        b_ld = len(read_jsonl("停点台账.jsonl"))
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "否决",
            "--stop-id", "S-4.2", "--nonce", "n-card-06"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 否决 --stop-id S-4.2 --nonce n-card-06')
        after = snap()
        stt = state_now()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        nld, lds = new_rows("停点台账.jsonl", b_ld)
        add("TC-GJ-19-10", {
            "夹具": dict(st, 停点卡号="n-card-06"),
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "新增确认事件": nev,
                "新增停点台账": nld,
                "新增 event=veto 行数": len([e for e in nev if e.get("event") == "veto"]),
                "运行后批次状态": stt,
                "stop_state": stt.get("stop_state"),
                "stop_signed_nonce": stt.get("stop_signed_nonce"),
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-10 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-11
    try:
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        r1 = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意", "--nonce", "n-0011"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 '
            f'--kind gate --answer 同意 --nonce n-0011')
        code2 = ("import json; rows=[json.loads(l) for l in open('" + WORK_REL +
                 "/确认事件.jsonl', encoding='utf-8') if l.strip()]; "
                 "print(rows[-1]['event'], rows[-1]['ts'], rows[-1]['step'])")
        r2 = run(["-c", code2], f'python -c "{code2}"')
        after = snap()
        nev, evs = new_rows("确认事件.jsonl", b_ev)
        add("TC-GJ-19-11", {
            "夹具": {"确认事件.jsonl": f"{WORK_REL}/确认事件.jsonl",
                     "运行前铺入（沿用 TC-10）": "样例-重做/任务根-停点待签"},
            "运行前": before, "运行": [r1, r2], "运行后": after,
            "读数": {
                "确认事件文件存在": (WORK / "确认事件.jsonl").is_file(),
                "确认事件存储路径（仓根相对）": f"{WORK_REL}/确认事件.jsonl",
                "命令1新增确认事件": nev,
                "命令2输出": r2["stdout"].strip(),
                "全文件 event=confirm 行数": len([e for e in evs if e.get("event") == "confirm"]),
                "全文件 event=veto 行数": len([e for e in evs if e.get("event") == "veto"]),
                "末行字段": evs[-1] if evs else {},
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-11 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-12
    try:
        before = snap()
        b_ev = len(read_jsonl("确认事件.jsonl"))
        unw = SAMPLE_REL + "/任务根-不可写"
        r = engine_run([
            "--task-root", unw, "--step-dir", WORK_REL + "/步骤/4.2",
            "--confirmer", "林明", "--kind", "gate", "--answer", "同意"],
            f'--task-root "{unw}" --step-dir "{WORK_REL}/步骤/4.2" --confirmer 林明 --kind gate --answer 同意')
        after = snap()
        rows = read_jsonl("确认事件.jsonl")
        add("TC-GJ-19-12", {
            "夹具": {"任务根-不可写存在": (SAMPLE / "任务根-不可写").exists(),
                     "step_dir": f"{WORK_REL}/步骤/4.2（含 D-1-3-结果记录-4.2.md）",
                     "运行前批次状态文本": (WORK / "批次状态.json").read_text(encoding="utf-8")},
            "运行前": before, "运行": r, "运行后": after,
            "读数": {
                "运行前确认事件行数": b_ev,
                "运行后确认事件行数": len(rows),
                "运行后批次状态文本": (WORK / "批次状态.json").read_text(encoding="utf-8"),
                "退出码": r["退出码"],
                "标准错误末行": (r["stderr"].strip().splitlines() or [""])[-1],
            }})
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-12 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-13
    try:
        r = run([ENGINE_REL, "确认", "--help"],
                f'python "{ENGINE_REL}" 确认 --help')
        add("TC-GJ-19-13", {
            "夹具": {"引擎": f"{COMP_REL}/16-确认登记引擎.py",
                     "接口清单": "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"},
            "运行": r,
            "读数": {"退出码": r["退出码"], "用法输出前两行": r["stdout"].splitlines()[:2],
                     "人工核对": source_check()},
        })
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-13 执行器异常：{exc!r}")

    # ---------------- TC-GJ-19-14
    try:
        r = engine_run([
            "--task-root", WORK_REL, "--step-dir", WORK_REL + "/步骤/4.2", "--answer", "同意"],
            f'--task-root "{WORK_REL}" --step-dir "{WORK_REL}/步骤/4.2" --answer 同意')
        add("TC-GJ-19-14", {
            "夹具": {"缺参": "--confirmer 未给"},
            "运行": r,
            "读数": {"退出码": r["退出码"], "标准错误": r["stderr"].strip()},
        })
    except Exception as exc:  # noqa: BLE001
        errors.append(f"TC-GJ-19-14 执行器异常：{exc!r}")

    payload = {
        "说明": "GJ-19 构件测试用例重做运行数据（61-构件测试用例.md v1.1，2026-12-30）",
        "工作目录": str(REPO),
        "作业根（仓根相对）": WORK_REL,
        "样例根（重做）": SAMPLE_REL,
        "构件根（仓根相对）": COMP_REL,
        "初始前置": pre,
        "执行时刻": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "执行器异常": errors,
        "用例": results,
    }
    LOG_PATH.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("执行完毕，用例数", len(results), "执行器异常", len(errors))
    for e in results:
        rs = e.get("运行")
        if isinstance(rs, list):
            rcs = [x["退出码"] for x in rs]
        elif isinstance(rs, dict):
            rcs = rs["退出码"]
        else:
            rcs = None
        print(e["用例"], "退出码", rcs)
    for e in errors:
        print("异常：", e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
