#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-04 重做夹具生成：只写 .ai-agent/work/测试-GJ-04/样例-重做/ 之下，不动源构件。"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
BASE = COMP / "GJ-04 判据参数与登记表"
SAMPLE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-04" / "样例-重做"


def dump(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def text(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def build_登记缺项():
    d = json.loads((BASE / "00-路径登记表.json").read_text(encoding="utf-8"))
    out = copy.deepcopy(d)
    removed = "rules.redline"
    popped = out["paths"].pop(removed, None)
    assert popped is not None
    dump(SAMPLE / "登记缺项" / "00-路径登记表.json", out)
    print(f"登记缺项：自现行 00-路径登记表.json 复制，删去 {removed} 条目；余 {len(out['paths'])} 条")


def build_归属撞册():
    d = json.loads((BASE / "20-判定规则" / "02-判据归属表.json").read_text(encoding="utf-8"))
    out = copy.deepcopy(d)
    row = next(r for r in out["rows"] if r.get("动作编号") == "03-16")
    dup = copy.deepcopy(row)
    dup["来源"] = "01 号规则集"
    out["rows"].append(dup)
    dump(SAMPLE / "归属撞册" / "02-判据归属表.json", out)
    print(f"归属撞册：自现行 02-判据归属表.json 复制，追加 动作编号 03-16 来源 01 号规则集 一行；行 {len(out['rows'])}")


def build_变更遗漏():
    bindir = BASE / "40-类型接入"
    allb = sorted(p.name for p in bindir.glob("*.json"))
    have = [x for x in allb if x != "52-架构师书稿.json"]
    dump(SAMPLE / "变更遗漏" / "派生件清单.json", {"应有": allb, "实有": have})
    fp = {}
    for name in have:
        fp[name] = hashlib.sha256((bindir / name).read_bytes()).hexdigest()
    dump(SAMPLE / "变更遗漏" / "派生件指纹登记.json", {"派生件": [{"名": k, "fp": v} for k, v in fp.items()]})
    dump(SAMPLE / "变更遗漏" / "规则改动记录.json", {
        "样例编号": "变更遗漏-01",
        "改动": "规则正本 52-架构师各章节规定 / 52-架构师书稿概要设计 改动后，应重出 40-类型接入 11 份绑定，漏重出 1 份",
        "影响清单": {"40-类型接入": allb},
        "抽样状态": "派生件清单实有 10 份，漏 1 份；指纹登记 10 条"
    })
    print(f"变更遗漏：应有 {len(allb)} 份，实有 {len(have)} 份，漏 52-架构师书稿.json")


def build_核查参数缺项():
    adir = BASE / "20-判定规则" / "04-核查参数"
    allc = sorted(p.name for p in adir.glob("*.json"))
    have = [x for x in allc if x != "04-五查总跑.json"]
    dump(SAMPLE / "核查参数缺项" / "参数清单.json", {"应有": allc, "实有": have})
    dump(SAMPLE / "核查参数缺项" / "判据查取记录.json", {
        "样例编号": "核查参数缺项-01",
        "检查命令": "五查总跑 总跑",
        "查取逻辑名": "checks.五查总跑",
        "查取路径": str((adir / "04-五查总跑.json").relative_to(ROOT)).replace("\\", "/"),
        "查取方式": "路径登记表逻辑名取路径，非写死",
        "查取结果": "缺项：文件不在 20-判定规则/04-核查参数/",
        "报出": "判据参数缺失或版本不符：<路径>（FileNotFoundError）；登记缺项；停在当前步骤，按未通过处理",
        "退出码": 2,
        "实现依据": "GJ-16 04-五查总跑引擎.py 第 37 至 45 行捕获判据参数读不到或节缺，第 1530 至 1533 行报登记缺项并退 2"
    })
    text(SAMPLE / "核查参数缺项" / "停步记录.md",
         "# 停步记录（样例 核查参数缺项）\n\n"
         "检查命令：五查总跑 总跑。\n\n"
         "查取 checks.五查总跑 时 04-核查参数/04-五查总跑.json 缺失，报登记缺项，停在当前步骤，不按通过放行，退出码 2。\n")
    print(f"核查参数缺项：应有 {len(allc)} 份，实有 {len(have)} 份，缺 04-五查总跑.json")


def build_改版不一致():
    d = SAMPLE / "改版不一致"
    dump(d / "派生件指纹.json", {
        "批次": "样例-GJ04-不-20261230",
        "派生件": [
            {"名": "50-判据摘录/索引.json", "fp": "0" * 64},
            {"名": "40-类型接入/11-研究报告.json", "fp": "0" * 64}
        ],
        "登记指纹": "1" * 64,
        "派生件实际指纹": "2" * 64,
        "登记一致": False
    })
    dump(d / "回归结果.json", {
        "批次": "样例-GJ04-不-20261230",
        "通过项数": 43,
        "不通过项数": 1,
        "不通过明细": ["HG-02"],
        "回归日志路径": "回归日志.txt",
        "退出码": 1
    })
    dump(d / "改版批次记录.json", {
        "批次": "样例-GJ04-不-20261230",
        "步骤": [
            {"步": 1, "名称": "派生件重出", "状态": "通过"},
            {"步": 2, "名称": "指纹重算", "状态": "不通过", "原因": "派生件指纹与登记不一致"},
            {"步": 3, "名称": "全量回归", "状态": "未办"}
        ],
        "批次状态": "停在本次改版",
        "旧版保留": True,
        "旧版路径": "50-判据摘录-旧版/、40-类型接入-旧版/"
    })
    text(d / "停步与旧版保留记录.md",
         "# 停步与旧版保留记录（样例 改版不一致）\n\n"
         "第 2 步 指纹重算 发现派生件指纹与登记不一致，回归样例不通过项数 1；停在本次改版，旧版派生件保留未覆盖。\n")
    print("改版不一致：派生件指纹与登记不一致、回归不通过 1 项、批次状态 停在本次改版、旧版保留 true")


def build_机械检查样例():
    d = SAMPLE / "机械检查样例"
    text(d / "01-短.md", "# 短\n\n样例。\n")
    text(d / "02-测试样例.md", "# 测试样例\n\n样例。\n")
    print("机械检查样例：01-短.md（题名 1 汉字，违反命名核对 4 至 6 汉字）与 02-测试样例.md")


def build_规则改动样例():
    idx = json.loads((BASE / "50-判据摘录" / "索引.json").read_text(encoding="utf-8"))
    bindir = BASE / "40-类型接入"
    allb = sorted(p.name for p in bindir.glob("*.json"))
    blocks = sum(len(v.get("blocks", [])) for v in idx["sources"].values())
    d = SAMPLE / "规则改动样例"
    dump(d / "规则改动记录.json", {
        "样例编号": "规则改动-抽查-01",
        "抽查对象": "索引.json generated_at " + str(idx.get("generated_at")) + " 所记最近一次派生件重出；40-类型接入 绑定件 generated_at 2026-12-29T21:42:57",
        "影响清单": {
            "40-类型接入": allb,
            "50-判据摘录": {"来源": len(idx["sources"]), "摘录块": blocks},
            "指纹登记": "50-判据摘录/索引.json sources 逐来源 fp 与 40-类型接入 绑定件来源 fp"
        }
    })
    print(f"规则改动样例：影响清单 40-类型接入 {len(allb)} 份；50-判据摘录 来源 {len(idx['sources'])} 份、块 {blocks} 块")


def build_改版合规样例():
    idx = json.loads((BASE / "50-判据摘录" / "索引.json").read_text(encoding="utf-8"))
    bindir = BASE / "40-类型接入"
    allb = sorted(p.name for p in bindir.glob("*.json"))
    blocks = sum(len(v.get("blocks", [])) for v in idx["sources"].values())
    d = SAMPLE / "改版合规样例"
    dump(d / "改版批次记录.json", {
        "批次": "样例-GJ04-合规-20261230",
        "步骤": [
            {"步": 1, "名称": "派生件重出", "状态": "通过"},
            {"步": 2, "名称": "指纹重算", "状态": "通过"},
            {"步": 3, "名称": "全量回归", "状态": "通过"},
            {"步": 4, "名称": "登记更新", "状态": "通过"},
            {"步": 5, "名称": "交接交付物", "状态": "通过"}
        ],
        "批次状态": "通过"
    })
    dump(d / "派生件清单.json", {"派生件": [f"40-类型接入/{x}" for x in allb],
                              "摘录": f"50-判据摘录 索引 来源 {len(idx['sources'])} 份、摘录块 {blocks} 块"})
    dump(d / "指纹登记.json", {
        "批次": "样例-GJ04-合规-20261230",
        "来源指纹": {k: v["fp"] for k, v in idx["sources"].items()},
        "派生件件数": len(allb) + blocks + 1 + 1,
        "登记一致": True
    })
    dump(d / "回归结果.json", {"批次": "样例-GJ04-合规-20261230", "通过项数": 44, "不通过项数": 0,
                             "不通过明细": [], "回归日志路径": "回归日志.txt", "退出码": 0})
    dump(d / "登记更新记录.json", {"批次": "样例-GJ04-合规-20261230", "登记时间": "2026-12-30T09:30:00",
                                 "登记人": "工具维护者"})
    text(d / "交接交付物清单.md",
         "# 交接交付物清单（样例）\n\n"
         f"批次 样例-GJ04-合规-20261230；派生件 40-类型接入 {len(allb)} 份与 50-判据摘录（来源 {len(idx['sources'])} 份、摘录块 {blocks} 块）；回归不通过 0 项；批次状态 通过。\n")
    print(f"改版合规样例：五步全通过；派生件 40-类型接入 {len(allb)} 份、50-判据摘录 来源 {len(idx['sources'])} 份、块 {blocks} 块")


def main():
    SAMPLE.mkdir(parents=True, exist_ok=True)
    build_登记缺项()
    build_归属撞册()
    build_变更遗漏()
    build_核查参数缺项()
    build_改版不一致()
    build_机械检查样例()
    build_规则改动样例()
    build_改版合规样例()
    return 0


if __name__ == "__main__":
    sys.exit(main())
