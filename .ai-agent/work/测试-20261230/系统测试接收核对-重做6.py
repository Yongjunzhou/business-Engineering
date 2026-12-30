#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统测试 步骤 1 接收对象 与 步骤 2 核对输入与版本（重做6，GJ-08/GJ-16/GJ-18/GJ-36 升版并重出 JZ-01/JZ-04/JZ-05/JZ-07 集成后）证据生成。"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BOOKS = REPO / "00-文档编制工具-pro" / "10-实现之测试" / "20-系统测试作业规程" / "10-系统测试用例"
COVER = REPO / "00-文档编制工具-pro" / "10-实现之测试" / "20-系统测试作业规程" / "20-覆盖核对表.md"
EVID = HERE / "检查证据" / "系统测试"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def main() -> int:
    # 步骤 1
    reg = json.loads((HERE / "HG-03全量回归输出.json").read_text(encoding="utf-8"))
    rel_ok = reg.get("通过项数") == 44 and reg.get("不通过项数") == 0 and reg.get("退出码") == 0
    rel = {"判定": "通过" if rel_ok else "未通过", "通过项数": reg.get("通过项数"),
           "不通过项数": reg.get("不通过项数"), "退出码": reg.get("退出码"), "批次": reg.get("批次")}
    rl = json.loads((HERE / "装配体" / "JZ-07" / "待发布版本清单.json").read_text(encoding="utf-8"))
    rc = json.loads((HERE / "装配体" / "JZ-07" / "层验证回执.json").read_text(encoding="utf-8"))
    ver_ok = bool(rl.get("版本号")) and rl.get("层节点编号") == "JZ-07" and rc.get("结论") == "放行"
    ver = {"判定": "通过" if ver_ok else "未通过", "版本号": rl.get("版本号"),
           "层节点编号": rl.get("层节点编号"), "层版本": rl.get("层版本"),
           "交接物摘要": rl.get("交接物摘要"), "层验证回执": rc.get("记录编号"),
           "回执结论": rc.get("结论")}
    per_book = {}
    for p in sorted(BOOKS.glob("*.md")):
        per_book[p.name] = sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("用例编号："))
    total_cases = sum(per_book.values())
    cases = {"判定": "通过" if len(per_book) == 11 and total_cases == 1198 else "未通过",
             "用例条数": total_cases, "册数": len(per_book), "逐册": per_book}
    cov_lines = COVER.read_text(encoding="utf-8").splitlines()
    cov_rows = [ln for ln in cov_lines if re.match(r"^\| (SF|SR-[FQE])-", ln)]
    covered = [ln for ln in cov_rows if "已覆盖" in ln]
    cov_ids = []
    for ln in cov_rows:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        for cid in cells[2].split("、"):
            if cid.strip():
                cov_ids.append(cid.strip())
    book_ids = []
    for p in sorted(BOOKS.glob("*.md")):
        book_ids += [ln.split("：", 1)[1].strip() for ln in p.read_text(encoding="utf-8").splitlines()
                     if ln.startswith("用例编号：")]
    cov_ok = len(cov_rows) == 599 and len(covered) == 599 and len(cov_ids) == 1198 and sorted(cov_ids) == sorted(book_ids)
    cover = {"判定": "通过" if cov_ok else "未通过", "行数": len(cov_rows), "已覆盖行数": len(covered),
             "用例编号数": len(cov_ids), "与十一册一致": sorted(cov_ids) == sorted(book_ids)}
    sample_root = HERE / "样例"
    tc_dirs = [d for d in sample_root.iterdir() if d.is_dir() and d.name.startswith("TC-")] if sample_root.is_dir() else []
    missing = [x for x in book_ids if not (sample_root / x).is_dir()]
    empty = [d.name for d in tc_dirs if not any(d.rglob("*"))]
    nfiles = sum(1 for d in tc_dirs for p in d.rglob("*") if p.is_file())
    sample_ok = len(tc_dirs) == 1198 and not missing and not empty
    sample = {"判定": "通过" if sample_ok else "未通过", "样例目录数": len(tc_dirs), "用例总数": len(book_ids),
              "缺目录": len(missing), "空目录": len(empty), "文件合计": nfiles,
              "构造类型清单": "检查证据/系统测试/系统测试-样例清单-20261230.json"}
    overall = all(x["判定"] == "通过" for x in (rel, ver, cases, cover, sample))
    s1 = {"任务": "系统测试 步骤 1 接收对象（重做6，GJ-08 v1.4、GJ-16 v1.2、GJ-18 v1.2、GJ-36 v1.6 并重出 JZ-01/JZ-04/JZ-05/JZ-07 集成后）",
          "时刻": NOW, "作业根": ".ai-agent/work/测试-20261230",
          "回归结果": rel, "集成后的工具版本": ver, "系统测试用例": cases, "覆盖核对表": cover,
          "输入样例": sample, "总体判定": "通过" if overall else "未通过",
          "结论": ("五项判据全部通过。JZ-01 重做11（CY-35）、JZ-04 重做4（CY-36）、JZ-05 重做4（CY-37）、JZ-07 重做7（CY-38）重出集成与层验证放行后重核："
                   f"集成后的工具版本摘要 {str(rl.get('交接物摘要'))[:8]}、{rc.get('记录编号')} 放行；用例 1198 条、覆盖 599 条、样例 1198 条均通过。转步骤 2。")
          if overall else "有判据不通过，停步。"}
    (EVID / "系统测试-接收核对-20261231-重做6.json").write_text(json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8")
    t1 = ["系统测试 步骤 1 接收对象 核对结果（重做6）", f"时刻：{NOW}", ""]
    for k, v in (("回归结果", rel), ("集成后的工具版本", ver), ("系统测试用例", cases), ("覆盖核对表", cover), ("输入样例", sample)):
        t1.append(f"【{k}】判定：{v['判定']}；{json.dumps({x: y for x, y in v.items() if x != '判定'}, ensure_ascii=False)}")
    t1 += [f"总体判定：{s1['总体判定']}", f"结论：{s1['结论']}"]
    (EVID / "系统测试-接收核对-20261231-重做6.txt").write_text("\n".join(t1) + "\n", encoding="utf-8")

    # 步骤 2
    consistency = rl.get("版本号") == "v1.0" and rl.get("层版本") == "v1.0"
    v2 = {"被测工具版本": f"{rl.get('层节点编号')} 装配体 {rl.get('版本号')}",
          "待发布版本清单版本号": rl.get("版本号"), "层版本": rl.get("层版本"),
          "一致": consistency, "判定": "通过" if consistency else "未通过"}
    reqs = []
    for ln in cov_rows:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        reqs.append(cells[0])
    derive_bad, pair_bad = [], []
    for cid in book_ids:
        m = re.match(r"^TC-(SF-\d+|SR-[FQE]-\d+)-\d{2}$", cid)
        if not m:
            derive_bad.append(cid)
    for rid in reqs:
        have = [x for x in book_ids if x.startswith("TC-" + rid + "-")]
        if sorted(have) != sorted(["TC-" + rid + "-01", "TC-" + rid + "-02"]):
            pair_bad.append(rid)
    c2 = {"用例条数": len(book_ids), "系统需求条数": len(reqs),
          "每条需求两条": not pair_bad and len(book_ids) == 2 * len(reqs),
          "编号派生违规": derive_bad[:20], "01与02成对违规": pair_bad[:20],
          "判定": "通过" if not derive_bad and not pair_bad and len(book_ids) == 2 * len(reqs) == 1198 else "未通过"}
    gap = sum(1 for ln in cov_rows if "已覆盖" not in ln)
    no_src = sum(1 for cid in book_ids if cid not in cov_ids)
    cv2 = {"覆盖核对表行数": len(cov_rows), "已覆盖": len(covered), "缺口0": gap == 0,
           "无出处用例0": no_src == 0, "用例编号与覆盖表一致": sorted(cov_ids) == sorted(book_ids),
           "判定": "通过" if gap == 0 and no_src == 0 and sorted(cov_ids) == sorted(book_ids) else "未通过"}
    sp2 = {"样例目录存在": len(tc_dirs), "用例总数": len(book_ids),
           "逐条对应": all((sample_root / x).is_dir() for x in book_ids),
           "判定": "通过" if all((sample_root / x).is_dir() for x in book_ids) else "未通过"}
    overall2 = all(x["判定"] == "通过" for x in (v2, c2, cv2, sp2))
    s2 = {"任务": "系统测试 步骤 2 核对输入与版本（重做6，GJ-08 v1.4、GJ-16 v1.2、GJ-18 v1.2、GJ-36 v1.6 并重出 JZ-01/JZ-04/JZ-05/JZ-07 集成后）",
          "时刻": NOW, "版本一致": v2, "用例齐全": c2, "覆盖状态": cv2, "样例对应": sp2,
          "总体判定": "通过" if overall2 else "未通过",
          "结论": ("版本一致，用例 1198 条齐全、每条需求两条、编号由系统需求编号派生且成对，覆盖核对表已覆盖 599 条、缺口 0 条、无出处用例 0 条，输入样例 1198 条逐条对应，核对无不通过项。转步骤 3。"
                   if overall2 else "有核对项不通过，停步。")}
    (EVID / "系统测试-核对-20261231-重做6.json").write_text(json.dumps(s2, ensure_ascii=False, indent=2), encoding="utf-8")
    t2 = ["系统测试 步骤 2 核对输入与版本（重做6）", f"时刻：{NOW}", ""]
    for k, v in (("版本一致", v2), ("用例齐全", c2), ("覆盖状态", cv2), ("样例对应", sp2)):
        t2.append(f"【{k}】判定：{v['判定']}；{json.dumps({x: y for x, y in v.items() if x != '判定'}, ensure_ascii=False)}")
    t2 += [f"总体判定：{s2['总体判定']}", f"结论：{s2['结论']}"]
    (EVID / "系统测试-核对-20261231-重做6.txt").write_text("\n".join(t2) + "\n", encoding="utf-8")
    print("s1", s1["总体判定"], "s2", s2["总体判定"], NOW)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
