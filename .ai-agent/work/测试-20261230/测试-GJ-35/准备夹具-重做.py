#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""备 GJ-35 重做夹具到 测试-GJ-35/样例-重做/。只写作业根内文件，不触碰源目录。"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

sys_stdout = None
try:
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] if False else HERE.parents[2]
# HERE = .ai-agent/work/测试-20261230/测试-GJ-35 -> 仓库根为 parents[4]
ROOT = HERE.parents[3]
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
GJ21 = SRC / "GJ-21 发布打包与推送核对程序"
GJ04 = SRC / "GJ-04 判据参数与登记表"
FIX = HERE / "样例-重做"


def w(rel: str, text: str) -> Path:
    p = FIX / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def wjson(rel: str, obj) -> Path:
    return w(rel, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def wjsonl(rel: str, rows) -> Path:
    p = FIX / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return p


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def main() -> int:
    if FIX.exists():
        shutil.rmtree(FIX)
    FIX.mkdir(parents=True)

    # ---- 敏感材料清单与公开仓库样例 ----
    w("敏感材料.txt", "私密台账\n未公开名单\n")
    w("仓库/命中样例/资料/公开说明.md", "# 公开说明\n\n本目录供发布打包样例用。\n")
    w("仓库/命中样例/资料/私密台账.md", "# 私密台账\n\n样例：内容不入库。\n")
    w("仓库/干净样例/资料/公开说明.md", "# 公开说明\n\n本目录供发布打包样例用。\n")
    w("仓库/干净样例/资料/版本清单.md", "# 版本清单\n\n- 构件清单 v1.0\n- 派生件清单 v1.0\n")

    # ---- 待发布版本清单 ----
    w("记录/待发布版本清单.md", """# 待发布版本清单

| 项 | 内容 |
|---|---|
| 版本号 | v1.0 |
| 构件清单 | 36 件构件，版本均 v1.0 |
| 派生件清单 | 6 件派生件，版本均 v1.0 |
| 试跑验证结果 | 22 条用例全部通过 |
""")

    # ---- 发布记录样例 ----
    rec_tpl_head = """# 版本发布记录

| 栏位 | 填写要求 | 填写 |
|---|---|---|
"""
    rec_full_rows = [
        "| 版本号 | 按 v主版本.次版本填写 | v1.0 |",
        "| 版本清单 | 构件清单与派生件清单的版本与位置 | 构件清单 36 件 v1.0；派生件清单 6 件 v1.0 |",
        "| 测试结果 | 全量回归、系统测试与试跑验证的通过项数与不通过项数 | 全量回归 44 通过 0 不通过；系统测试 1198 通过 0 不通过；试跑验证 22 通过 0 不通过 |",
        "| 发布时间 | ISO 8601 日期与时刻 | 2026-12-30T11:00:00+08:00 |",
        "| 发布人 | 实名发布人 | 周明 |",
        "| 提交哈希 | 本地与两个远端的提交哈希 | 本地 3f2a1b0；origin 3f2a1b0；gitee 3f2a1b0 |",
        "| 公开仓库扫描 | 扫描结论与命中数 | 无命中，命中数 0 |",
    ]
    pub_rec = w("记录/发布记录样例/版本发布记录.md", rec_tpl_head + "\n".join(rec_full_rows) + "\n")
    fp8 = sha8(pub_rec)
    wjson("记录/发布记录样例/推送结果.json", {
        "local": "3f2a1b0", "remotes": {"origin": "3f2a1b0", "gitee": "3f2a1b0"},
        "equal": True, "pushed": True,
    })

    # ---- 确认记录样例（结果件指纹取发布记录样例文件 SHA-256 前八位）----
    confirm_head = """# 交付确认记录

| 栏位 | 填写要求 | 填写 |
|---|---|---|
"""
    confirm_rows = [
        "| 版本号 | 与版本发布记录一致 | v1.0 |",
        "| 确认人 | 实名确认人 | 周明 |",
        "| 时刻 | ISO 8601 日期与时刻 | 2026-12-30T11:10:00+08:00 |",
        "| 确认标识 | 本次确认的标识 | QR-09 |",
        "| 答复 | 同意发布或退回 | 同意发布 |",
        f"| 结果件指纹 | 版本发布记录的 SHA-256 全值或前八位 | {fp8} |",
    ]
    w("记录/确认记录样例/交付确认记录.md", confirm_head + "\n".join(confirm_rows) + "\n")
    # 变异样例 1：删去「结果件指纹」1 项
    w("记录/确认记录-变异样例1-删去结果件指纹/交付确认记录.md",
      confirm_head + "\n".join(confirm_rows[:-1]) + "\n")
    # 变异样例 2：改写「结果件指纹」1 处（改为 deadbeef，与结果件不符）
    mut2 = list(confirm_rows)
    mut2[-1] = "| 结果件指纹 | 版本发布记录的 SHA-256 全值或前八位 | deadbeef |"
    w("记录/确认记录-变异样例2-改写结果件指纹/交付确认记录.md",
      confirm_head + "\n".join(mut2) + "\n")

    # ---- 回退记录样例 ----
    w("记录/回退记录样例/回退记录.md", """# 回退记录

| 栏位 | 填写要求 | 填写 |
|---|---|---|
| 回退版本 | 回退到的上一版本号 | v0.9 |
| 触发原因 | 推送失败、发布失败或拦截命中 | 发布失败 |
| 回退时刻 | ISO 8601 日期与时刻 | 2026-12-30T11:20:00+08:00 |
| 回退人 | 实名操作人 | 周明 |
| 回退完成 | 真或假 | 真 |
""")

    # ---- 缺发布记录样例（缺发布时间、发布人）----
    missing_rows = [
        "| 版本号 | 按 v主版本.次版本填写 | v1.0 |",
        "| 版本清单 | 构件清单与派生件清单的版本与位置 | 构件清单 36 件 v1.0；派生件清单 6 件 v1.0 |",
        "| 测试结果 | 全量回归、系统测试与试跑验证的通过项数与不通过项数 | 全量回归 44 通过 0 不通过；系统测试 1198 通过 0 不通过；试跑验证 22 通过 0 不通过 |",
        "| 发布时间 | ISO 8601 日期与时刻 |  |",
        "| 发布人 | 实名发布人 |  |",
        "| 提交哈希 | 本地与两个远端的提交哈希 |  |",
        "| 公开仓库扫描 | 扫描结论与命中数 |  |",
    ]
    w("记录/缺发布记录样例/版本发布记录.md", rec_tpl_head + "\n".join(missing_rows) + "\n")
    w("记录/缺发布记录样例/情况说明.md", """# 缺发布记录样例情况说明

步骤 1 登记版本已通过（版本号 v1.0）。
步骤 2 写版本发布记录产出 `版本发布记录.md`，发布时间与发布人两栏空白（其余栏未填）。
按约定版本发布记录缺要素退补，不进入步骤 3 推送双远端；步骤 4 确认发布未进入。
""")

    # ---- 无确认样例 ----
    noconf_rows = [
        "| 版本号 | 与版本发布记录一致 | v1.0 |",
        "| 确认人 | 实名确认人 |  |",
        "| 时刻 | ISO 8601 日期与时刻 |  |",
        "| 确认标识 | 本次确认的标识 |  |",
        "| 答复 | 同意发布或退回 |  |",
        "| 结果件指纹 | 版本发布记录的 SHA-256 全值或前八位 |  |",
    ]
    w("记录/无确认样例/交付确认记录.md", confirm_head + "\n".join(noconf_rows) + "\n")
    w("记录/无确认样例/情况说明.md", """# 无确认样例情况说明

步骤 1 至 3 已通过（登记版本、写版本发布记录、推送双远端）。
步骤 4 确认发布：确认栏未填，无确认人实名、无时刻与确认标识，未经确认人实名确认。
按约定不判发布，停在确认发布步。
""")

    # ---- 单端不符样例 ----
    wjson("记录/单端不符样例/推送结果.json", {
        "local": "3f2a1b0",
        "remotes": {"origin": "3f2a1b0", "gitee": "9c8d7e6"},
        "equal": False, "pushed": False, "success_reported": False,
    })
    w("记录/单端不符样例/交付过程记录.md", """# 单端不符样例交付过程记录

| 步骤 | 状态 | 说明 |
|---|---|---|
| 登记版本 | 通过 | 版本号 v1.0 |
| 写版本发布记录 | 通过 | 五要素齐 |
| 推送双远端 | 停步 | 本地 3f2a1b0，origin 3f2a1b0 一致；gitee 9c8d7e6 不符；不报成功，修复或按上一版回退并留记录 |
| 确认发布 | 未进入 | — |
""")

    # ---- 已发布版本缺失样例（TC-19）----
    w("记录/已发布版本缺失样例/情况说明.md", """# 已发布版本缺失样例情况说明

交付到部署时，版本发布记录未生成、无已发布版本与推送结果（版本发布记录 无，推送结果 无）。
按 IF-36 失败处置：已发布版本缺失时停在部署与升级入口，退回交付重核对。
""")

    # ---- 版本不符样例 ----
    mismatch_rows = [
        "| 版本号 | 按 v主版本.次版本填写 | v1.1 |",
        "| 版本清单 | 构件清单与派生件清单的版本与位置 | 构件清单 36 件 v1.1；派生件清单 6 件 v1.1 |",
        "| 测试结果 | 全量回归、系统测试与试跑验证的通过项数与不通过项数 | 全量回归 44 通过 0 不通过；系统测试 1198 通过 0 不通过；试跑验证 22 通过 0 不通过 |",
        "| 发布时间 | ISO 8601 日期与时刻 | 2026-12-30T11:00:00+08:00 |",
        "| 发布人 | 实名发布人 | 周明 |",
        "| 提交哈希 | 本地与两个远端的提交哈希 | 本地 3f2a1b0；origin 3f2a1b0；gitee 3f2a1b0 |",
        "| 公开仓库扫描 | 扫描结论与命中数 | 无命中，命中数 0 |",
    ]
    w("记录/版本不符样例/待发布版本清单.md",
      w("记录/待发布版本清单.md", (FIX / "记录/待发布版本清单.md").read_text(encoding="utf-8")).read_text(encoding="utf-8"))
    w("记录/版本不符样例/版本发布记录.md", rec_tpl_head + "\n".join(mismatch_rows) + "\n")
    w("记录/版本不符样例/交付过程记录.md", """# 版本不符样例交付过程记录

| 步骤 | 状态 | 说明 |
|---|---|---|
| 登记版本 | 通过 | 待发布版本清单版本号 v1.0 |
| 写版本发布记录 | 停步 | 版本发布记录版本号 v1.1 与待发布版本清单 v1.0 不符，停在写版本发布记录步 |
| 推送双远端 | 未进入 | — |
| 确认发布 | 未进入 | — |
""")

    # ---- 四步交付样例 ----
    w("四步交付样例/01-登记版本.md", """# 步骤 1 登记版本产出

按待发布版本清单（v1.0）填版本发布记录登记栏：版本号 v1.0、版本清单（构件清单 36 件、派生件清单 6 件）、试跑结果 22 条用例全部通过。
""")
    w("四步交付样例/02-版本发布记录.md", pub_rec.read_text(encoding="utf-8"))
    w("四步交付样例/03-推送结果.json", (FIX / "记录/发布记录样例/推送结果.json").read_text(encoding="utf-8"))
    w("四步交付样例/04-确认记录.md", (FIX / "记录/确认记录样例/交付确认记录.md").read_text(encoding="utf-8"))

    # ---- 逐步骤交付记录（20 次交付 × 4 步）----
    steps = ["登记版本", "写版本发布记录", "推送双远端", "确认发布"]
    rows = []
    n = 0
    for i in range(1, 21):
        for s in steps:
            n += 1
            once = "一次通过"
            note = f"第 {i} 次交付 {s}"
            if i == 6 and s == "推送双远端":
                once = "未通过"
                note = f"第 {i} 次交付 推送双远端 gitee 哈希不符停步，修复后重做通过（重做记录另计，不计入一次合格）"
            rows.append({
                "记录号": f"D-{n:02d}", "交付序号": i, "版本": f"v1.{i - 1}",
                "步骤": s, "一次结果": once, "是否跳步": False, "说明": note,
            })
    wjsonl("逐步骤交付记录.jsonl", rows)

    # ---- 低合格率样例（推送双远端 18/20=90%）----
    low = []
    for i in range(1, 21):
        once = "一次通过" if i <= 18 else "未通过"
        low.append({"记录号": f"L-{i:02d}", "步骤": "推送双远端", "一次结果": once,
                    "说明": f"第 {i} 次交付 推送双远端" + ("" if once == "一次通过" else " 一端远端哈希不符停步，修改后重做")})
    wjsonl("低合格率样例/交付记录.jsonl", low)

    # ---- 变异样例 ----
    mut_dir = FIX / "变异样例"
    mut_dir.mkdir(parents=True, exist_ok=True)
    src_entry = (GJ21 / "10-发布代理.py").read_text(encoding="utf-8")
    assert 'for _d in ("GJ-36 公共底座程序",):' in src_entry
    mut_entry = src_entry.replace('for _d in ("GJ-36 公共底座程序",):', 'for _d in ():', 1)
    (mut_dir / "10-发布代理-变异.py").write_text(mut_entry, encoding="utf-8", newline="\n")

    iface = (SRC / "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md").read_text(encoding="utf-8")
    lines = iface.splitlines(keepends=True)
    keep = [ln for ln in lines if "`run_command(command: 'str', tool_dir: 'Path | None' = None) -> 'int'`" not in ln]
    assert len(keep) == len(lines) - 1, (len(keep), len(lines))
    (mut_dir / "公共底座组件接口清单-变异.md").write_text("".join(keep), encoding="utf-8", newline="\n")

    mapping = json.loads((GJ04 / "30-运行约定" / "02-命令映射.json").read_text(encoding="utf-8"))
    sub = mapping["commands"]["发布代理"]["subcommands"]
    assert "公开仓库扫描" in sub
    del sub["公开仓库扫描"]
    (mut_dir / "02-命令映射-变异.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print("夹具已备：", FIX)
    print("发布记录样例 SHA-256 前八位（确认记录样例结果件指纹取此值）：", fp8)
    for p in sorted(FIX.rglob("*")):
        if p.is_file():
            print(" ", p.relative_to(FIX).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
