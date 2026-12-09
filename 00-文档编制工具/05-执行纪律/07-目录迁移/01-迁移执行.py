#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次性目录迁移：01-工作脚本 按阶段分四子目录；文件不改名。

搬运、改 sys.path、改引用、写迁移表。00 号与 11 号清单的重跑另做。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
SCRIPTS = TOOL / "01-工作脚本"

PHASES = {
    "01-接入准备": ["13-清单解析.py", "28-清单合成.py"],
    "02-开工发卡": ["11-批次开工.py", "12-路由发卡.py"],
    "03-逐步执行": [
        "01-五查总跑.py", "02-形式核对.py", "03-模板核对.py", "04-回执核对.py",
        "05-表结构核对.py", "06-事实句表核对.py", "07-全库检索核对.py",
        "08-毒样核对.py", "09-抽检抽取.py", "15-取证工具.py", "16-覆盖核对.py",
        "18-读据核对.py", "19-标题形式.py", "20-扫描覆盖.py", "21-停点形式.py",
        "22-文风量尺.py", "23-单字形式.py", "24-对偶形式.py", "25-列名形式.py",
        "26-元信息形式.py", "27-字段契约核对.py",
    ],
    "04-收口交付": ["10-门禁红牌.py", "14-收口清理.py", "17-偷懒监视.py"],
}
FILE_PHASE = {name: phase for phase, names in PHASES.items() for name in names}

TARGETS = [
    "00-文档编制工具/05-执行纪律/00-说明文档.md",
    "00-文档编制工具/05-执行纪律/05-钩子脚本/02-写入后查.py",
    "00-文档编制工具/05-执行纪律/05-钩子脚本/03-收工检查.py",
    "00-文档编制工具/05-执行纪律/06-试样回归/01-回归试样.py",
    "00-文档编制工具/00-指南手册/00-文档编制通用指南.md",
    "00-文档编制工具/00-指南手册/52-架构师书稿逐章编制手册.md",
    "00-文档编制工具/00-指南手册/12-产品数据规范编制手册.md",
    "00-文档编制工具/00-指南手册/13-产品数据范例编制手册.md",
    "00-文档编制工具/00-指南手册/04-分层与调用接口.md",
    "00-文档编制工具/02-规则集/01-规则集-文风优化.md",
    "00-文档编制工具/03-形式扫描/README.md",
    "CLAUDE.md",
    ".claude/memory/pending-guide-codeification.md",
    ".ai-agent/work/通用指南v3.7-优化试跑/40-正文编写/00-文档编制通用指南-v3.7-候选.md",
    ".ai-agent/work/通用指南v3.7-优化试跑/50-监视机制改进/03-机制设计.md",
]


def move(name: str, phase: str) -> None:
    src = SCRIPTS / name
    dst = SCRIPTS / phase / name
    if not src.is_file():
        print(f"跳过（已不在原位）：{name}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "mv", str(src), str(dst)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        shutil.move(str(src), str(dst))


def rewrite(path: Path) -> int:
    if not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8", errors="replace")
    old = text
    for name, phase in FILE_PHASE.items():
        text = text.replace(f"01-工作脚本/{name}",
                            f"01-工作脚本/{phase}/{name}")
    if text != old:
        path.write_text(text, encoding="utf-8")
        return 1
    return 0


def main() -> int:
    for phase, names in PHASES.items():
        for name in names:
            move(name, phase)

    for phase, names in PHASES.items():
        for name in names:
            p = SCRIPTS / phase / name
            if not p.is_file():
                continue
            t = p.read_text(encoding="utf-8")
            t = t.replace(
                'Path(__file__).resolve().parents[1] / "02-脚本底座"',
                'Path(__file__).resolve().parents[2] / "02-脚本底座"')
            t = t.replace(
                'Path(__file__).resolve().parent / "17-偷懒监视.py"',
                'Path(__file__).resolve().parents[1] / "04-收口交付" / "17-偷懒监视.py"')
            p.write_text(t, encoding="utf-8")

    targets = [ROOT / x for x in TARGETS]
    targets += [SCRIPTS / phase / name
                for phase, names in PHASES.items() for name in names]
    targets += sorted((TOOL / "04-步骤清单").rglob("*.json"))
    changed = sum(rewrite(p) for p in targets)

    doc = ROOT / "00-文档编制工具/05-执行纪律/00-说明文档.md"
    t = doc.read_text(encoding="utf-8")
    t = t.replace(
        "二十八个现行工作脚本收在 `01-工作脚本/`。",
        "二十八个现行工作脚本按阶段收在 `01-工作脚本/` 的四个子目录。")
    t = t.replace(
        "| 01 | `01-工作脚本/` | 通用指南要调用的二十八个现行代码工作 |",
        "| 01 | `01-工作脚本/` | 四个阶段子目录：10 接入准备、20 开工发卡、30 逐步执行、40 收口交付 |")
    t = t.replace(
        "| 06 | `06-试样回归/` | 模板、回执、子代理闸、写入门与收工闸的正负样回归 |",
        "| 06 | `06-试样回归/` | 模板、回执、子代理闸、写入门与收工闸的正负样回归 |\n"
        "| 07 | `07-目录迁移/` | 一次性目录迁移表与执行脚本 |")
    doc.write_text(t, encoding="utf-8")

    rows = ["# 目录迁移表", "",
            "> 日期：2026-12-09。把 `01-工作脚本/` 按阶段分四子目录；文件不改名。", "",
            "| 旧路径 | 新路径 |", "|---|---|"]
    for name, phase in FILE_PHASE.items():
        rows.append(f"| 01-工作脚本/{name} | 01-工作脚本/{phase}/{name} |")
    rows += ["", "## 未纳入", "",
             "- `10-系统工程研究/04-产品数据范例/00-交稿-体检.py`：项目侧引用，另开项目提交。",
             "- `.ai-agent/work` 的历史工作现场：过程记录，不回改。",
             "- 仓库根 `CLAUDE.md` 已改；其余项目文档如另有引用，按同一替换规则处理。"]
    (TOOL / "07-目录迁移" / "目录迁移表.md").write_text(
        "\n".join(rows) + "\n", encoding="utf-8")

    print(f"迁移 {len(FILE_PHASE)} 个脚本；改引用 {changed} 个文件")
    print(f"迁移表：{TOOL / '07-目录迁移' / '目录迁移表.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
