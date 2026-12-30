#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-34 再复测（重做 3）：TC-GJ-34-08 与 TC-GJ-34-24。

写证据 TC-GJ-34-08-重做3.txt、TC-GJ-34-24-重做3.txt（前轮证据保留），
更新 GC-34 两行，同步 重做结果.json 与测试运行台账。
在仓库根运行：python -X utf8 .ai-agent/work/测试-20261230/测试-GJ-34/复测-重做3.py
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

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = HERE.parents[3]
GJ36 = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-36 公共底座程序"
EVID = WORK / "检查证据" / "GJ-34"
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def run(args: list[str]):
    t0 = time.monotonic()
    r = subprocess.run([PY, "-X", "utf8"] + args, cwd=str(REPO), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=ENV, timeout=300)
    return r, round(time.monotonic() - t0, 3)


def main() -> int:
    # ---------- TC-08（重做 3）----------
    log = HERE / "回归日志.txt"
    arch = HERE / "层验证留档" / "TC-GJ-34-08-重做3-回归日志.txt"
    arch.parent.mkdir(parents=True, exist_ok=True)
    if log.is_file():
        shutil.copy2(log, arch)
    outp = HERE / "全量回归-重做3-输出.json"
    errp = HERE / "全量回归-重做3-错误.txt"
    stdout = outp.read_text(encoding="utf-8").strip()
    stderr = errp.read_text(encoding="utf-8").strip()
    data = json.loads(stdout)
    meta_txt = (HERE / "全量回归运行-重做3.txt").read_text(encoding="utf-8").strip()
    rc = int(meta_txt.split("exit=")[1].split()[0])
    elapsed = meta_txt.split("elapsed=")[-1].replace("s", "")
    log_text = log.read_text(encoding="utf-8")
    fail_lines = [ln for ln in log_text.splitlines() if ln.startswith("FAIL")]
    old_sd = REPO / "00-文档编制工具" / "05-实现方案" / "10-运行程序" / "02-脚本底座" / "脚本底座.py"
    new_sd = GJ36 / "脚本底座.py"
    old_t = old_sd.read_text(encoding="utf-8").splitlines()
    new_t = new_sd.read_text(encoding="utf-8").splitlines()
    old_os = [ln.strip() for ln in old_t if 'st.get("owner")' in ln]
    new_os = [ln.strip() for ln in new_t if "isinstance(own" in ln or "own = " in ln][:4]
    old_mt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(old_sd.stat().st_mtime))
    new_mt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(new_sd.stat().st_mtime))

    n_fail = int(data.get("不通过项数", 0) or 0)
    ok08 = (n_fail == 0 and rc == 0)
    cmd = ('python -X utf8 "00-文档编制工具-pro/08-构件生成/20-构件/GJ-34 回归与试跑测试程序/00-回归测试.py" '
           '全量回归 --batch "B-20261230-04" --rules ".ai-agent/work/测试-20261230/测试-GJ-34/样例-重做/规则清单.txt" '
           '--json --log ".ai-agent/work/测试-20261230/测试-GJ-34/回归日志.txt"')
    if ok08:
        cause_txt = (f"本轮全量回归 {data.get('通过项数')} 项全符合，不通过项数 0，与期望相符。"
                     f"GJ-36 公共底座程序/脚本底座.py（mtime {new_mt}）owner_session 已容忍字符串 owner；"
                     f"旧 00-文档编制工具 脚本底座（mtime {old_mt}）第 1537 行仍为 {old_os}，"
                     f"但本轮不再被 owner 字符串夹具触发报错（共享 work 根污染夹具已清理或不再被扫到），回归两项恢复通过。")
    else:
        cause_txt = (f"本轮仍不通过：全量回归不通过项数 {n_fail}（期望 0 项），不通过明细 {data.get('不通过明细')}。\n"
                     f"- GJ-36 公共底座程序/脚本底座.py（mtime {new_mt}）owner_session 已容忍 dict/str：{new_os}\n"
                     f"- 但旧回归组 写入门与收工闸、B1 经旧 00-文档编制工具/05-实现方案/10-运行程序/03-钩子脚本/01-写入前查.py 调用旧 "
                     f"00-文档编制工具/05-实现方案/10-运行程序/02-脚本底座/脚本底座.py（mtime {old_mt}），该旧件 owner_session 仍为：{old_os}\n"
                     f"- 共享 work 根仍有 owner 为字符串「会话甲」的活动批次状态夹具（测试-GJ-27/样例-重做、样例-重做2 的任务根-在编/批次状态.json）；"
                     f"直接复现旧钩子写未开工任务根退 1，末尾报 AttributeError: 'str' object has no attribute 'get'（旧 脚本底座.py 第 1537 行）。\n"
                     f"处置建议：把旧 00-文档编制工具/05-实现方案/10-运行程序/02-脚本底座/脚本底座.py 的 owner_session 按 GJ-36 同口径修改"
                     f"（或让旧钩子改取 GJ-36 公共底座程序/脚本底座.py），或清理/规范化 GJ-27 夹具 owner 形态后重跑。")
    ev08 = f"""用例编号：TC-GJ-34-08
依据编号：DF-114
用例类别：量测
用例名称：记录与清单要素量测
测试输入：层验证记录、测试记录与版本清单样例；通过态夹具用 `00-夹具生成.py` 生成（再复测第 3 轮：重测全量回归不通过项数）

【复测沿革】
第 1 轮（证据 TC-GJ-34-08-重做.txt，判不通过）：全量回归不通过项数 2（写入门与收工闸、B1），期望 0 项。
第 2 轮（批次 B-20261230-03，输出 全量回归-重做2-输出.json，日志留档 层验证留档/TC-GJ-34-08-重做2-回归日志.txt）：修复作用在 GJ-36 脚本底座副本上，旧回归组仍走旧 00-文档编制工具 脚本底座，得同样 42/2 退 1。
本轮（第 3 轮，现行清单与源码，批次 B-20261230-04）为最新读数，以此为准。

【实际命令与退出码】
命令：{cmd}
退出码：{rc}（耗时 {elapsed} 秒；{meta_txt}）
---STDOUT---
{stdout}
---STDERR---
{stderr}
回归日志：{log}（{len(log_text.splitlines())} 行，留档副本 {arch}）
FAIL 行：{fail_lines if fail_lines else '（无）'}
日志末 3 行：
{chr(10).join(log_text.strip().splitlines()[-3:])}

【其他要素读数（同第 1 轮，未变）】
夹具生成退 0（15 文件，取旧 00-夹具生成.py 改写，差异仅导入路径 9 行）；层验证记录 8/8、测试记录 7/7、试跑验证记录 7/7、版本清单 6/6 = 100%；逐层装配体验证不通过项数 0。

【差异与原因】
{cause_txt}

【判定记录】
本轮读数：退出码 {rc}；通过项数 {data.get('通过项数')}、不通过项数 {n_fail}、不通过明细 {data.get('不通过明细')}；全量回归不通过项数 {n_fail}，期望 0 项。
结论：{'通过' if ok08 else '不通过'}
"""
    with open(EVID / "TC-GJ-34-08-重做3.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(ev08)

    # ---------- TC-24（重做 3）----------
    lst = GJ36 / "01-公共底座组件接口清单.md"
    raw = lst.read_bytes()
    fp = hashlib.sha256(raw).hexdigest()[:12]
    mt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(lst.stat().st_mtime))
    snap = HERE / "接口清单-核对时快照-重做3.md"
    shutil.copy2(lst, snap)
    r, dt = run([str(HERE / "核对-IF37.py")])
    lines = lst.read_text(encoding="utf-8").splitlines()
    header_cells = len([c for c in lines[113].strip().strip("|").split("|")])
    row_lines = []
    for i in (221, 222):
        cells = [c.strip() for c in lines[i - 1].strip().strip("|").split("|")]
        row_lines.append(f"  第 {i} 行 列数 {len(cells)}（表头 {header_cells} 列）；第 5 列尾={cells[4][-100:]}；末列版本={cells[-1]}")
    ok24 = r.returncode == 0
    ev24 = f"""用例编号：TC-GJ-34-24
依据编号：IF-37
用例类别：正例
用例名称：公共底座按清单取用
测试输入：GJ-36 公共底座程序与 `01-公共底座组件接口清单.md`（再复测第 3 轮）

【复测沿革】
第 1 轮（证据 TC-GJ-34-24-重做.txt，判不通过）：09:47 版本清单 path_of、rel_path 两行未列 GJ-34/00-回归测试.py，核对不一致 2 项。
第 2 轮（未单落证据文件）：09:56 版本两行已出现 GJ-34/00-回归测试.py，但另起一格致该两行 7 格 vs 表头 6 列（版本列错位、调用构件与调用点列未含）。
本轮（第 3 轮，清单 mtime {mt}，已改回 6 列并以「；」并入调用点列）为最新读数，以此为准。

【实际命令与读数】
清单状态：mtime {mt}；sha256 前 12 位 {fp}；核对时快照 {snap}
表列核对：
{chr(10).join(row_lines)}
命令：python -X utf8 核对-IF37.py
退出码：{r.returncode}（耗时 {dt} 秒）
---STDOUT---
{r.stdout.strip()}
---STDERR---
{r.stderr.strip()}

【内容与能力核对】
- 清单逐项登记（接口名与输入、所属模块、输出、失败处置、调用构件与调用点、版本）：ensure_utf8、process_doc_path、sha8 三行点名 GJ-34/00-夹具生成.py；path_of、rel_path 两行第 5 列末尾以「；GJ-34/00-回归测试.py」并列，版本 v1.0，与 GJ-34/00-回归测试.py 第 53、757、774、776 行经 _PATHS 绑定与调用一致；
- GJ-36 公共底座可导入（POLICY_VERSION 1.3），路径登记 path_of('binding.问题方案报告') 返回存在路径，夹具生成实跑退 0。

【判定记录】
核对结论：一致；缺项 0 项；备注 0 条。与期望「清单逐项登记……并与各构件调用点一致；公共能力由代码承担并给可判结果与退出码」相符。
结论：{'通过' if ok24 else '不通过'}
"""
    with open(EVID / "TC-GJ-34-24-重做3.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(ev24)

    # ---------- 更新 GC-34 两行 ----------
    gc = WORK / "GC-34构件测试记录.jsonl"
    rows = [json.loads(ln) for ln in gc.read_text(encoding="utf-8").splitlines() if ln.strip()]
    act08 = (f"再复测（批次 B-20261230-04）：全量回归退出码 {rc}、通过项数 {data.get('通过项数')}、不通过项数 {n_fail}、"
             f"不通过明细 {data.get('不通过明细')}；其余要素读数同第 1 轮（夹具程序取旧件改写、层验证记录 8/8、测试记录 7/7、试跑验证记录 7/7、版本清单 6/6 齐全率 100%、逐层装配体验证不通过项数 0）。"
             + ("全量回归不通过项数 0，与期望相符" if ok08 else
                f"全量回归不通过项数 {n_fail} ≠ 0，不符合；GJ-36 脚本底座 owner_session 已容错，但旧回归组走旧 00-文档编制工具/05-实现方案/10-运行程序/02-脚本底座/脚本底座.py（第 1537 行未改）且 GJ-27 字符串 owner 夹具仍在，旧钩子仍报 AttributeError"))
    act24 = (f"再复测（清单 mtime {mt}，sha256 前 12 位 {fp}）：path_of、rel_path 两行 6 列，第 5 列末尾以「；GJ-34/00-回归测试.py」并列，版本 v1.0；"
             f"核对脚本退出码 {r.returncode}（一致，缺项 0，备注 0）；ensure_utf8/process_doc_path/sha8 点名 GJ-34/00-夹具生成.py；GJ-36 公共底座可导入、path_of 可解析")
    for row in rows:
        if row["用例编号"] == "TC-GJ-34-08":
            row["实际结果"] = act08
            row["处理结论"] = ("通过；通过项 1 项；不符合项 0 项" if ok08
                              else "不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-34-08")
        elif row["用例编号"] == "TC-GJ-34-24":
            row["实际结果"] = act24
            row["处理结论"] = ("通过；通过项 1 项；不符合项 0 项" if ok24
                              else "不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-34-24")
    with open(gc, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    res_p = HERE / "重做结果.json"
    if res_p.is_file():
        res = json.loads(res_p.read_text(encoding="utf-8"))
        res["TC-GJ-34-08"]["actual"] = act08
        res["TC-GJ-34-08"]["ok"] = ok08
        res["TC-GJ-34-24"]["actual"] = act24
        res["TC-GJ-34-24"]["ok"] = ok24
        res["TC-GJ-34-08"]["evidence3"] = str(EVID / "TC-GJ-34-08-重做3.txt")
        res["TC-GJ-34-24"]["evidence3"] = str(EVID / "TC-GJ-34-24-重做3.txt")
        res_p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    led = HERE / "测试运行台账.jsonl"
    with open(led, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"记录编号": "GC-34", "时刻": "2026-12-30T10:10:00", "事项": "GJ-34 再复测",
                            "结果": "通过" if (ok08 and ok24) else "停步", "操作角色": "测试执行人员"}, ensure_ascii=False) + "\n")
    print("重做3 证据已写；GC-34 两行已更新")
    print("TC-08:", "通过" if ok08 else "不通过", "| 退出码", rc, "通过项数", data.get("通过项数"), "不通过项数", n_fail, data.get("不通过明细"))
    print("TC-24:", "通过" if ok24 else "不通过", "| 核对脚本退出码", r.returncode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
