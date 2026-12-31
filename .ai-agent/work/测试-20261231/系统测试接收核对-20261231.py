#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统测试 步骤 1 接收对象 与 步骤 2 核对输入与版本（2026-12-31，按系统测试规程 v2.4，批十二重做 204 条口径）。"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BASE = REPO / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程"
BOOKS = BASE / "10-系统测试用例"
COVER = BASE / "20-覆盖核对表.md"
SPEC = BASE / "01-系统测试规程.md"
ASM = HERE / "装配体/JZ-07"
EVID = HERE / "检查证据/系统测试"
SAMPLES = HERE / "样例"
LEDGER = HERE / "测试运行台账.jsonl"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

BOOK_EXPECT = {
    "01-实测池用例.md": ("SC", 69),
    "02-触发实验用例.md": ("CF", 37),
    "03-命令检查用例.md": ("JC", 73),
    "04-基准计时用例.md": ("JS", 25),
}


def read_book_cases() -> tuple[dict, dict]:
    """返回 用例编号 -> {指标编号, 书}, 逐册计数。"""
    cases, per = {}, {}
    for fn, (tag, n) in BOOK_EXPECT.items():
        t = (BOOKS / fn).read_text(encoding="utf-8")
        ids = re.findall(r"^用例编号：(\S+)\s*$", t, re.M)
        mids = re.findall(r"^指标编号：(\S+)\s*$", t, re.M)
        per[fn] = len(ids)
        for i, m in zip(ids, mids):
            cases[i] = {"指标编号": m, "书": fn}
    return cases, per


def parse_cover():
    t = COVER.read_text(encoding="utf-8")
    rows2 = [ln for ln in t.splitlines() if re.match(r"^\| (SF-\d+|SR-[FQE]-\d+) \|", ln)]
    rows3 = [ln for ln in t.splitlines() if re.match(r"^\| M-[A-Za-z0-9\-]+ \|", ln)]
    return rows2, rows3


def append_ledger(item: str, result: str) -> bool:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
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


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    cases, per_book = read_book_cases()
    all_ids = sorted(cases)
    rows2, rows3 = parse_cover()

    # 步骤 1
    reg = json.loads((HERE / "HG-01全量回归输出-批十二.json").read_text(encoding="utf-8"))
    log_rel = reg.get("回归日志路径", "")
    log_ok = bool(log_rel) and (REPO / log_rel).is_file() and (REPO / log_rel).stat().st_size > 0
    rel_ok = reg.get("通过项数") == 44 and reg.get("不通过项数") == 0 and reg.get("退出码") == 0 and log_ok
    rel = {"判定": "通过" if rel_ok else "未通过", "批次": reg.get("批次"), "通过项数": reg.get("通过项数"),
           "不通过项数": reg.get("不通过项数"), "退出码": reg.get("退出码"), "回归日志路径": log_rel,
           "日志在且非空": log_ok}

    rl = json.loads((ASM / "待发布版本清单.json").read_text(encoding="utf-8"))
    irec = json.loads((ASM / "集成记录.json").read_text(encoding="utf-8"))
    hand = json.loads((ASM / "层交接物.json").read_text(encoding="utf-8"))
    rc = json.loads((ASM / "层验证回执.json").read_text(encoding="utf-8"))
    ver_ok = (bool(rl.get("版本号")) and rl.get("版本号") == rl.get("层版本") == irec.get("层版本")
              and rl.get("层节点编号") == "JZ-07" == irec.get("层节点编号") == rc.get("层节点编号")
              and rl.get("交接物摘要") == irec.get("交接物摘要") == hand.get("交接物摘要")
              and rc.get("结论") == "放行" and rc.get("不通过项数") == 0)
    ver = {"判定": "通过" if ver_ok else "未通过", "版本号": rl.get("版本号"), "层节点编号": rl.get("层节点编号"),
           "层版本": rl.get("层版本"), "交接物摘要": rl.get("交接物摘要"), "层验证回执": rc.get("记录编号"),
           "回执结论": rc.get("结论"), "集成版本字段一致": rl.get("版本号") == rl.get("层版本") == irec.get("层版本")}

    total = sum(per_book.values())
    cases_ok = (sorted(per_book) == sorted(BOOK_EXPECT) and per_book == {k: v[1] for k, v in BOOK_EXPECT.items()}
                and total == 204 and len(cases) == 204)
    c1 = {"判定": "通过" if cases_ok else "未通过", "用例条数": total, "册数": len(per_book), "逐册": per_book}

    cf_text = (BOOKS / "02-触发实验用例.md").read_text(encoding="utf-8")
    xz = re.findall(r"^\| (XZ-\d{2}) \|", cf_text, re.M)
    xz_ok = xz == [f"XZ-{i:02d}" for i in range(1, 95)]
    xzr = {"判定": "通过" if xz_ok else "未通过", "组数": len(xz), "组号": f"{xz[0] if xz else ''} 至 {xz[-1] if xz else ''}"}

    cov_ok = len(rows2) == 598 and len(rows3) == 204
    cover = {"判定": "通过" if cov_ok else "未通过", "需求行数": len(rows2), "指标行数": len(rows3)}

    sdirs = sorted(d.name for d in SAMPLES.iterdir() if d.is_dir()) if SAMPLES.is_dir() else []
    missing = [i for i in all_ids if i not in sdirs]
    empty = [d for d in sdirs if not any(p.is_file() for p in (SAMPLES / d).rglob("*"))]
    sample_ok = len(sdirs) == 204 and not missing and not empty
    sample = {"判定": "通过" if sample_ok else "未通过", "样例目录数": len(sdirs), "用例总数": 204,
              "缺目录": len(missing), "空目录": len(empty),
              "文件合计": sum(1 for p in SAMPLES.rglob("*") if p.is_file()),
              "样例清单": "检查证据/系统测试/系统测试-样例清单-20261231-重做.json"}

    s1_parts = (("回归结果", rel), ("集成后的工具版本", ver), ("系统测试用例", c1),
                ("触发实验组清单", xzr), ("覆盖核对表", cover), ("输入样例", sample))
    overall1 = all(x["判定"] == "通过" for _, x in s1_parts)
    s1 = {"任务": "系统测试 步骤 1 接收对象", "时刻": NOW, "作业根": ".ai-agent/work/测试-20261231",
          **{k: v for k, v in s1_parts}, "总体判定": "通过" if overall1 else "未通过",
          "结论": (f"六项判据全部通过。集成后的工具版本 {rl.get('层节点编号')} {rl.get('版本号')} 摘要 {rl.get('交接物摘要')}，层验证回执 {rc.get('记录编号')} 放行；"
                   "回归结果 HG-01 通过 44 项、不通过 0 项；四册用例 204 条；触发实验组 94 组；覆盖核对表 598 行与 204 行；输入样例 204 条。转步骤 2。")
          if overall1 else "有判据不通过，停步。"}
    (EVID / "系统测试-接收核对-20261231-批十二.json").write_text(json.dumps(s1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    t1 = ["系统测试 步骤 1 接收对象 核对结果（批十二重做）", f"时刻：{NOW}", ""]
    for k, v in s1_parts:
        t1.append(f"【{k}】判定：{v['判定']}；{json.dumps({x: y for x, y in v.items() if x != '判定'}, ensure_ascii=False)}")
    t1 += [f"总体判定：{s1['总体判定']}", f"结论：{s1['结论']}"]
    (EVID / "系统测试-接收核对-20261231-批十二.txt").write_text("\n".join(t1) + "\n", encoding="utf-8")

    # 步骤 2
    v2_ok = (rl.get("版本号") == "v1.0" and rl.get("层版本") == "v1.0" and rc.get("层版本") == "v1.0"
             and rl.get("交接物摘要") == irec.get("交接物摘要") == hand.get("交接物摘要"))
    v2 = {"判定": "通过" if v2_ok else "未通过", "被测工具版本": f"{rl.get('层节点编号')} 装配体 {rl.get('版本号')}",
          "待发布版本清单版本号": rl.get("版本号"), "层版本": rl.get("层版本"), "回执层版本": rc.get("层版本"),
          "交接物摘要": rl.get("交接物摘要"), "一致": v2_ok}

    seq_ok = True
    detail_seq = {}
    for fn, (tag, n) in BOOK_EXPECT.items():
        nums = [int(i.split("-")[-1]) for i in all_ids if cases[i]["书"] == fn]
        ok = nums == list(range(1, n + 1))
        detail_seq[fn] = {"条数": len(nums), "连续": ok}
        seq_ok = seq_ok and ok
    c2_ok = len(cases) == 204 and seq_ok and len(set(all_ids)) == 204
    c2 = {"判定": "通过" if c2_ok else "未通过", "用例条数": len(cases), "编号连续": seq_ok, "逐册": detail_seq}

    cover_pairs = {}
    for ln in rows3:
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        # 表3-1 列：指标编号 | 指标名称 | 指标层级 | 承接分块 | 用例编号 | 覆盖状态 | 缺口说明
        cover_pairs[c[0]] = {"指标编号": c[0], "用例编号": c[4], "覆盖状态": c[5]}
    mismatch = []
    for i in all_ids:
        m = cases[i]["指标编号"]
        row = cover_pairs.get(m)
        if not row or row["用例编号"] != i:
            mismatch.append({"用例编号": i, "指标编号": m, "覆盖表用例": row["用例编号"] if row else None})
    pair_ok = not mismatch and len(cover_pairs) == 204
    c3 = {"判定": "通过" if pair_ok else "未通过", "用例指标对": len(all_ids), "覆盖表指标行": len(cover_pairs),
          "不一致数": len(mismatch), "不一致明细": mismatch[:20]}

    cov_ids = set(cover_pairs[k]["用例编号"] for k in cover_pairs)
    no_src = [i for i in all_ids if i not in cov_ids]
    gap2 = [ln for ln in rows2 if "已覆盖" not in ln]
    gap3 = [ln for ln in rows3 if "已覆盖" not in ln]
    cv2_ok = len(rows2) == 598 and not gap2 and len(rows3) == 204 and not gap3 and not no_src and cov_ids == set(all_ids)
    cv2 = {"判定": "通过" if cv2_ok else "未通过", "需求行数": len(rows2), "已覆盖需求": len(rows2) - len(gap2),
           "指标行数": len(rows3), "已覆盖指标": len(rows3) - len(gap3), "缺口0": not gap2 and not gap3,
           "无出处用例0": not no_src, "用例编号与四册一致": cov_ids == set(all_ids)}

    sp2_ok = sdirs and all((SAMPLES / i).is_dir() and any(p.is_file() for p in (SAMPLES / i).rglob("*")) for i in all_ids) and len(sdirs) == 204
    sp2 = {"判定": "通过" if sp2_ok else "未通过", "样例目录数": len(sdirs), "用例总数": 204, "逐条对应": bool(sp2_ok)}

    s2_parts = (("版本一致", v2), ("用例齐全", c2), ("指标对应", c3), ("覆盖状态", cv2), ("样例对应", sp2))
    overall2 = all(x["判定"] == "通过" for _, x in s2_parts)
    s2 = {"任务": "系统测试 步骤 2 核对输入与版本", "时刻": NOW, **{k: v for k, v in s2_parts},
          "总体判定": "通过" if overall2 else "未通过",
          "结论": ("版本一致，用例 204 条齐全、编号连续，用例指标编号与表3-1 所列 204 条一致，覆盖核对表已覆盖 598 条需求与 204 条指标、缺口 0 条、无出处用例 0 条，输入样例 204 条逐条对应，核对无不通过项。转步骤 3。"
                   if overall2 else "有核对项不通过，停步。")}
    (EVID / "系统测试-核对-20261231-批十二.json").write_text(json.dumps(s2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    t2 = ["系统测试 步骤 2 核对输入与版本（批十二重做）", f"时刻：{NOW}", ""]
    for k, v in s2_parts:
        t2.append(f"【{k}】判定：{v['判定']}；{json.dumps({x: y for x, y in v.items() if x != '判定'}, ensure_ascii=False)}")
    t2 += [f"总体判定：{s2['总体判定']}", f"结论：{s2['结论']}"]
    (EVID / "系统测试-核对-20261231-批十二.txt").write_text("\n".join(t2) + "\n", encoding="utf-8")

    a1 = append_ledger("系统测试 接收（批十二）", s1["总体判定"])
    a2 = append_ledger("系统测试 核对（批十二）", s2["总体判定"])
    print("s1", s1["总体判定"], "s2", s2["总体判定"], "ledger appended", a1, a2, NOW)
    return 0 if overall1 and overall2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
