# -*- coding: utf-8 -*-
"""GJ-28 授权申请与事件台账构件测试用例重做执行脚本。

在仓库根运行；夹具落 测试-GJ-28/样例-重做/；原始输出落 测试-GJ-28/重做输出.json。
不改任何仓库源文件。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
BASE = ".ai-agent/work/测试-20261230/测试-GJ-28"
SAMPLE = "样例-重做"
SBASE = Path(BASE) / SAMPLE
COMP = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-28 授权申请与事件台账"
ENTRY = f"{COMP}/02-授权管理.py"
GJ29 = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-29 敏感材料登记与核对/02-敏感材料.py"

RUNS: list[dict] = []


def shq(s: str) -> str:
    return '"' + s + '"' if (" " in s or not s) else s


def display(argv: list[str]) -> str:
    return "python " + " ".join(shq(a) for a in argv)


def run(label: str, args: list[str], cwd: Path | None = None) -> dict:
    argv = [sys.executable] + args
    t0 = time.time()
    p = subprocess.run(argv, cwd=str(cwd or REPO), capture_output=True)
    t1 = time.time()
    try:
        out = p.stdout.decode("utf-8")
    except Exception:
        out = p.stdout.decode("utf-8", "replace")
    try:
        err = p.stderr.decode("utf-8")
    except Exception:
        err = p.stderr.decode("utf-8", "replace")
    rec = {
        "label": label,
        "display": display(args),
        "rc": p.returncode,
        "stdout": out,
        "stderr": err,
        "t_start": datetime.fromtimestamp(t0).isoformat(timespec="seconds"),
        "t_end": datetime.fromtimestamp(t1).isoformat(timespec="seconds"),
        "t_start_epoch": t0,
        "seconds": round(t1 - t0, 3),
    }
    RUNS.append(rec)
    return rec


def wj(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def rj(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def wrj(p: Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def by_label(label: str) -> dict:
    for r in RUNS:
        if r["label"] == label:
            return r
    raise KeyError(label)


def main() -> int:
    # 清空本次夹具根（首次新建）
    if SBASE.is_dir():
        shutil.rmtree(SBASE)
    (SBASE / "台账甲").mkdir(parents=True, exist_ok=True)
    (SBASE / "台账异常").mkdir(parents=True, exist_ok=True)
    (SBASE / "台账拒绝").mkdir(parents=True, exist_ok=True)
    (SBASE / "台账缺项").mkdir(parents=True, exist_ok=True)

    # ---------- 静态夹具 ----------
    # 台账缺字段：一行缺确认人
    wrj(SBASE / "台账缺字段" / "授权事件台账.jsonl", [
        {"受理编号": "SQ-M1", "申请人": "主笔", "事项": "受控写入", "裁定": "同意",
         "授权范围": "发布", "期限": "2026-12-31", "日期": "2026-12-29"}
    ])
    # 交付记录类样品（TC-09 至 TC-12）
    wj(SBASE / "交付记录" / "交付记录.json", json.dumps({
        "范围": "授权管理逐步骤交付记录样例（合规）",
        "步骤": [
            {"步骤": "申请", "交付件数": 20, "一次合格": 20},
            {"步骤": "裁定", "交付件数": 20, "一次合格": 19},
            {"步骤": "权限更新", "交付件数": 20, "一次合格": 20},
            {"步骤": "核查", "交付件数": 20, "一次合格": 19},
        ],
        "重做记录": [],
    }, ensure_ascii=False, indent=2) + "\n")
    wj(SBASE / "交付记录-低合格率" / "交付记录.json", json.dumps({
        "范围": "授权管理逐步骤交付记录样例（裁定步骤一次合格率 90%）",
        "步骤": [
            {"步骤": "申请", "交付件数": 20, "一次合格": 20, "判定": "通过"},
            {"步骤": "裁定", "交付件数": 20, "一次合格": 18, "判定": "未通过"},
            {"步骤": "权限更新", "交付件数": 20, "一次合格": 20, "判定": "通过"},
            {"步骤": "核查", "交付件数": 20, "一次合格": 19, "判定": "通过"},
        ],
        "重做记录": [
            {"步骤": "裁定", "原因": "一次合格率 90% 低于 95%", "重做样本量": 20, "重做合格": 20,
             "重做后一次合格率": "100%", "重做日期": "2026-12-29"}
        ],
    }, ensure_ascii=False, indent=2) + "\n")
    wj(SBASE / "交付记录-缺记录" / "交付记录.json", json.dumps({
        "范围": "授权管理逐步骤交付记录样例（权限更新步骤交付记录缺失 1 份，应有 10 份在册 9 份）",
        "步骤": [
            {"步骤": "申请", "应有交付记录": 20, "在册交付记录": 20, "一次合格": 20, "一次合格率": "100.0%", "判定": "通过"},
            {"步骤": "裁定", "应有交付记录": 20, "在册交付记录": 20, "一次合格": 19, "一次合格率": "95.0%", "判定": "通过"},
            {"步骤": "权限更新", "应有交付记录": 10, "在册交付记录": 9, "一次合格": 9, "缺失": 1, "一次合格率": "90.0%", "判定": "未通过"},
            {"步骤": "核查", "应有交付记录": 20, "在册交付记录": 20, "一次合格": 19, "一次合格率": "95.0%", "判定": "通过"},
        ],
        "重做记录": [
            {"步骤": "权限更新", "原因": "一次合格率 90.0%（9/10）低于 95%", "要求": "修改后重做", "状态": "待重做"}
        ],
    }, ensure_ascii=False, indent=2) + "\n")
    wj(SBASE / "试用期交付记录" / "交付记录.json", json.dumps({
        "统计范围": "2026-10-01 至 2026-12-30 试用期授权管理逐步骤交付记录全量",
        "步骤": [
            {"步骤": "申请", "交付件数": 40, "一次合格": 39},
            {"步骤": "裁定", "交付件数": 40, "一次合格": 38},
            {"步骤": "权限更新", "交付件数": 40, "一次合格": 40},
            {"步骤": "核查", "交付件数": 40, "一次合格": 39},
        ],
        "重做记录": [],
    }, ensure_ascii=False, indent=2) + "\n")
    # 敏感材料夹具（TC-16、TC-22 用 GJ-29）
    (SBASE / "敏感材料" / "受控").mkdir(parents=True, exist_ok=True)
    wj(SBASE / "敏感材料" / "受控" / "发布.txt", "授权范围为发布的受控材料样例。\n")

    L = f"{BASE}/{SAMPLE}"
    out: dict = {}

    # ---------- TC-GJ-28-01：实名裁定写台账字段（台账甲） ----------
    r1a = run("TC-01-申请", [ENTRY, "申请", "--ledger-dir", f"{L}/台账甲", "--id", "SQ-01",
                            "--applicant", "主笔", "--matter", "受控写入", "--scope", "发布", "--until", "2026-12-31"])
    r1b = run("TC-01-裁定", [ENTRY, "裁定", "--ledger-dir", f"{L}/台账甲", "--id", "SQ-01",
                            "--decision", "同意", "--confirmer", "张三"])
    # 夹具预备：台账甲已申请受理编号 SQ-02（TC-02 输入）
    rpre = run("PREP-申请SQ-02", [ENTRY, "申请", "--ledger-dir", f"{L}/台账甲", "--id", "SQ-02",
                                 "--applicant", "主笔", "--matter", "受控写入", "--scope", "发布", "--until", "2026-12-31"])
    out["TC-01"] = {"cmds": [r1a, r1b], "ledger": rj(SBASE / "台账甲" / "授权事件台账.jsonl")}

    # ---------- TC-GJ-28-02：泛称确认人拒裁定 ----------
    r2 = run("TC-02-裁定", [ENTRY, "裁定", "--ledger-dir", f"{L}/台账甲", "--id", "SQ-02",
                           "--decision", "同意", "--confirmer", "自动"])
    out["TC-02"] = {"cmds": [r2], "dispose": rj(SBASE / "台账甲" / "授权处置记录.jsonl")}

    # ---------- TC-GJ-28-03：台账缺字段核对报错 ----------
    r3 = run("TC-03-台账", [ENTRY, "台账", "--ledger-dir", f"{L}/台账缺字段"])
    out["TC-03"] = {"cmds": [r3]}

    # ---------- TC-GJ-28-04：台账字段完整率量测 ----------
    r4 = run("TC-04-台账", [ENTRY, "台账", "--ledger-dir", f"{L}/台账甲"])
    out["TC-04"] = {"cmds": [r4], "ledger": rj(SBASE / "台账甲" / "授权事件台账.jsonl")}

    # ---------- TC-GJ-28-05：异常逐项拦截留记录（台账异常） ----------
    c5 = []
    c5.append(("申请缺授权范围", run("TC-05-申请-缺范围", [ENTRY, "申请", "--ledger-dir", f"{L}/台账异常", "--id", "SQ-A1",
                                                         "--applicant", "主笔", "--matter", "受控写入", "--scope", "", "--until", "2026-12-31"])))
    c5.append(("确认人拒绝-申请", run("TC-05-申请-SQ-A2", [ENTRY, "申请", "--ledger-dir", f"{L}/台账异常", "--id", "SQ-A2",
                                                         "--applicant", "主笔", "--matter", "受控写入", "--scope", "发布", "--until", "2026-12-31"])))
    c5.append(("确认人拒绝", run("TC-05-裁定-拒绝", [ENTRY, "裁定", "--ledger-dir", f"{L}/台账异常", "--id", "SQ-A2",
                                                 "--decision", "拒绝", "--confirmer", "张三"])))
    c5.append(("授权过期-申请", run("TC-05-申请-SQ-A3", [ENTRY, "申请", "--ledger-dir", f"{L}/台账异常", "--id", "SQ-A3",
                                                       "--applicant", "主笔", "--matter", "受控写入", "--scope", "发布", "--until", "2026-01-01"])))
    c5.append(("授权过期-裁定同意", run("TC-05-裁定-同意", [ENTRY, "裁定", "--ledger-dir", f"{L}/台账异常", "--id", "SQ-A3",
                                                         "--decision", "同意", "--confirmer", "张三"])))
    c5.append(("授权过期-核查", run("TC-05-核查-过期", [ENTRY, "核查", "--ledger-dir", f"{L}/台账异常", "--action", "发布"])))
    c5.append(("未经实名授权核查", run("TC-05-核查-未授权", [ENTRY, "核查", "--ledger-dir", f"{L}/台账异常", "--action", "归档"])))
    c5.append(("越权写入核查", run("TC-05-核查-越权", [ENTRY, "核查", "--ledger-dir", f"{L}/台账异常", "--action", "删除"])))
    out["TC-05"] = {"cmds": [{**r, "class": k} for k, r in c5],
                    "dispose": rj(SBASE / "台账异常" / "授权处置记录.jsonl"),
                    "ledger": rj(SBASE / "台账异常" / "授权事件台账.jsonl"),
                    "apply": rj(SBASE / "台账异常" / "授权申请.jsonl")}

    # ---------- TC-GJ-28-06：拒绝后核查仍拦截（台账拒绝） ----------
    c6 = []
    c6.append(("申请SQ-03", run("TC-06-申请", [ENTRY, "申请", "--ledger-dir", f"{L}/台账拒绝", "--id", "SQ-03",
                                              "--applicant", "主笔", "--matter", "受控写入", "--scope", "发布", "--until", "2026-12-31"])))
    c6.append(("裁定拒绝", run("TC-06-裁定拒绝", [ENTRY, "裁定", "--ledger-dir", f"{L}/台账拒绝", "--id", "SQ-03",
                                                "--decision", "拒绝", "--confirmer", "张三"])))
    c6.append(("核查发布", run("TC-06-核查", [ENTRY, "核查", "--ledger-dir", f"{L}/台账拒绝", "--action", "发布"])))
    out["TC-06"] = {"cmds": [{**r, "class": k} for k, r in c6],
                    "dispose": rj(SBASE / "台账拒绝" / "授权处置记录.jsonl"),
                    "ledger": rj(SBASE / "台账拒绝" / "授权事件台账.jsonl"),
                    "perm_exists": (SBASE / "台账拒绝" / "权限.json").is_file()}

    # ---------- TC-GJ-28-07：申请材料不全拦下（台账缺项） ----------
    r7 = run("TC-07-申请-空范围", [ENTRY, "申请", "--ledger-dir", f"{L}/台账缺项", "--id", "SQ-04",
                                  "--applicant", "主笔", "--matter", "受控写入", "--scope", "", "--until", "2026-12-31"])
    out["TC-07"] = {"cmds": [r7], "dispose": rj(SBASE / "台账缺项" / "授权处置记录.jsonl"),
                    "apply_exists": (SBASE / "台账缺项" / "授权申请.jsonl").is_file()}

    # ---------- TC-GJ-28-08：拦截率与响应时间量测 ----------
    disp = rj(SBASE / "台账异常" / "授权处置记录.jsonl")
    trigger = {}
    for k in ("TC-05-申请-缺范围", "TC-05-裁定-拒绝", "TC-05-核查-过期", "TC-05-核查-未授权", "TC-05-核查-越权"):
        trigger[k] = by_label(k)
    # 逐条：以命令触发时刻（t_start）对处置记录 ts 求间隔
    intervals = []
    order = ["TC-05-申请-缺范围", "TC-05-裁定-拒绝", "TC-05-核查-过期", "TC-05-核查-未授权", "TC-05-核查-越权"]
    for d, k in zip(disp, order):
        ts = datetime.fromisoformat(str(d.get("ts")))
        st = datetime.fromisoformat(trigger[k]["t_start"])
        intervals.append(round((ts - st).total_seconds(), 3))
    complete = [all(str(d.get(f, "")).strip() for f in ("event", "code", "detail", "ts")) for d in disp]
    release = 0
    out["TC-08"] = {"dispose": disp, "intervals_sec": intervals, "complete": complete,
                    "trigger_times": {k: trigger[k]["t_start"] for k in order},
                    "dispose_ts": [d.get("ts") for d in disp],
                    "cmd_durations": [trigger[k]["seconds"] for k in order],
                    "release_count": release, "codes": [d.get("code") for d in disp]}

    # ---------- TC-GJ-28-17：公共底座经公共底座程序 ----------
    r17 = run("TC-17-帮助", [ENTRY, "-h"])
    out["TC-17"] = {"cmds": [r17]}

    # ---------- TC-GJ-28-18：接口缺失调用报错 ----------
    r18 = run("TC-18-核查缺action", [ENTRY, "核查", "--ledger-dir", f"{L}/台账甲"])
    out["TC-18"] = {"cmds": [r18]}

    # ---------- TC-GJ-28-16：授权引证供访问控制（GJ-29 读台账甲 SQ-01） ----------
    reg = f"{L}/敏感材料/敏感材料登记.json"
    r16a = run("TC-16-GJ29登记", [GJ29, "登记", "--registry", reg, "--id", "发布", "--name", "发布授权受控材料",
                                 "--location", f"{L}/敏感材料/受控/发布.txt", "--scope", "发布",
                                 "--controlled-root", f"{L}/敏感材料/受控"])
    r16b = run("TC-16-GJ29访问", [GJ29, "访问", "--registry", reg, "--id", "发布", "--requester", "李四",
                                 "--auth-ledger-dir", f"{L}/台账甲", "--auth-id", "SQ-01"])
    out["TC-16"] = {"cmds": [r16a, r16b], "access_ledger": rj(SBASE / "敏感材料" / "访问台账.jsonl"),
                    "registry": json.loads(Path(BASE, SAMPLE, "敏感材料", "敏感材料登记.json").read_text(encoding="utf-8"))
                    if Path(BASE, SAMPLE, "敏感材料", "敏感材料登记.json").is_file() else None,
                    "dispose": rj(SBASE / "敏感材料" / "敏感材料处置记录.jsonl")}

    # ---------- 变异样例生成（TC-19 至 TC-22） ----------
    led_j = rj(SBASE / "台账甲" / "授权事件台账.jsonl")
    app_j = rj(SBASE / "台账甲" / "授权申请.jsonl")
    led_r = rj(SBASE / "台账拒绝" / "授权事件台账.jsonl")

    # TC-19 变异-申请：授权申请.jsonl 的 SQ-01 行删去 申请人
    v19 = [dict(x) for x in app_j]
    for x in v19:
        if x.get("受理编号") == "SQ-01":
            x.pop("申请人", None)
    wrj(SBASE / "变异-申请" / "授权申请.jsonl", v19)
    r19a = run("TC-19-裁定", [ENTRY, "裁定", "--ledger-dir", f"{L}/变异-申请", "--id", "SQ-01",
                             "--decision", "同意", "--confirmer", "李四"])
    r19b = run("TC-19-台账", [ENTRY, "台账", "--ledger-dir", f"{L}/变异-申请"])
    out["TC-19"] = {"cmds": [r19a, r19b], "variant_apply": v19,
                    "ledger": rj(SBASE / "变异-申请" / "授权事件台账.jsonl")}

    # TC-20 变异-台账：授权事件台账.jsonl 的 SQ-01 行删去 确认人
    v20 = [dict(x) for x in led_j]
    for x in v20:
        if x.get("受理编号") == "SQ-01":
            x.pop("确认人", None)
    wrj(SBASE / "变异-台账" / "授权事件台账.jsonl", v20)
    r20 = run("TC-20-台账", [ENTRY, "台账", "--ledger-dir", f"{L}/变异-台账"])
    out["TC-20"] = {"cmds": [r20], "variant_ledger": v20}

    # TC-21 变异-确认同意（同意答复删确认人）与 变异-确认拒绝（拒绝答复删裁定）
    v21a = [dict(x) for x in led_j]
    for x in v21a:
        if x.get("受理编号") == "SQ-01":
            x.pop("确认人", None)
    wrj(SBASE / "变异-确认同意" / "授权事件台账.jsonl", v21a)
    v21b = [dict(x) for x in led_r]
    for x in v21b:
        if x.get("受理编号") == "SQ-03":
            x.pop("裁定", None)
    wrj(SBASE / "变异-确认拒绝" / "授权事件台账.jsonl", v21b)
    r21a = run("TC-21-台账-同意变异", [ENTRY, "台账", "--ledger-dir", f"{L}/变异-确认同意"])
    r21b = run("TC-21-台账-拒绝变异", [ENTRY, "台账", "--ledger-dir", f"{L}/变异-确认拒绝"])
    out["TC-21"] = {"cmds": [r21a, r21b], "variant_agree": v21a, "variant_refuse": v21b}

    # TC-22 变异-授权引证：SQ-01 行删确认人；GJ-29 访问与 GJ-28 台账
    v22 = [dict(x) for x in led_j]
    for x in v22:
        if x.get("受理编号") == "SQ-01":
            x.pop("确认人", None)
    wrj(SBASE / "变异-授权引证" / "授权事件台账.jsonl", v22)
    r22a = run("TC-22-GJ29访问", [GJ29, "访问", "--registry", reg, "--id", "发布", "--requester", "李四",
                                 "--auth-ledger-dir", f"{L}/变异-授权引证", "--auth-id", "SQ-01"])
    r22b = run("TC-22-台账", [ENTRY, "台账", "--ledger-dir", f"{L}/变异-授权引证"])
    out["TC-22"] = {"cmds": [r22a, r22b], "variant": v22,
                    "dispose": rj(SBASE / "敏感材料" / "敏感材料处置记录.jsonl")}

    # ---------- 文类读数（TC-09 至 TC-12） ----------
    def rates(rel: str) -> list[dict]:
        d = json.loads((SBASE / rel).read_text(encoding="utf-8"))
        rows = []
        for s in d["步骤"]:
            tot = s["交付件数"]
            rows.append({"步骤": s["步骤"], "交付件数": tot, "一次合格": s["一次合格"],
                         "一次合格率": round(s["一次合格"] / tot * 100, 1),
                         "达标≥95%": s["一次合格"] / tot * 100 >= 95})
        return rows

    out["TC-09"] = {"rates": rates("交付记录/交付记录.json")}
    out["TC-10"] = {"rates": rates("交付记录-低合格率/交付记录.json"),
                    "doc": json.loads((SBASE / "交付记录-低合格率/交付记录.json").read_text(encoding="utf-8"))}
    out["TC-11"] = {"doc": json.loads((SBASE / "交付记录-缺记录/交付记录.json").read_text(encoding="utf-8"))}
    out["TC-12"] = {"rates": rates("试用期交付记录/交付记录.json"),
                    "doc": json.loads((SBASE / "试用期交付记录/交付记录.json").read_text(encoding="utf-8"))}

    # 条文读数辅助
    conv = (REPO / COMP / "01-授权管理约定.md").read_text(encoding="utf-8").splitlines()
    out["约定条文"] = {"第3节行23": conv[22], "第2节行19": conv[18], "第5节行36-37": conv[35:37],
                   "第1节行13-15": conv[12:15], "第4节行27-32": conv[26:32]}

    # 转换 RUNS 中 epoch 字段（保留）
    (REPO / BASE / "重做输出.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (REPO / BASE / "命令记录.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in RUNS), encoding="utf-8")
    print("done", len(RUNS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
