#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统测试 20261231 输入样例准备（批十重做）：按四册用例测试输入栏为 204 条各备构造输入。
四项口径照拟案 D-03：样例目录只放构造输入，真实办理产出在步骤 3 生成并登记。
实测池：合规底本三份。触发实验：合规底本三份与触发样张说明。命令检查：检查对象清单。基准计时：基准输入与标准环境记录。
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parents[2]
BOOKS = REPO / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/10-系统测试用例"
SPEC = REPO / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/01-系统测试规程.md"
CF_BOOK = BOOKS / "02-触发实验用例.md"
BASE_SRC = REPO / ".ai-agent/work/测试-20261230/样例/TC-SF-01-01/材料库"
SAMPLES = WORK / "样例"
EVID = WORK / "检查证据/系统测试"
NOW = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
INTEG = json.loads((REPO / ".ai-agent/work/集成-20261230/装配体/JZ-07/待发布版本清单.json").read_text(encoding="utf-8"))

FILES = {
    "SC": BOOKS / "01-实测池用例.md",
    "CF": BOOKS / "02-触发实验用例.md",
    "JC": BOOKS / "03-命令检查用例.md",
    "JS": BOOKS / "04-基准计时用例.md",
}


def parse_book(p: Path) -> list[dict]:
    t = p.read_text(encoding="utf-8")
    ids = re.findall(r"^用例编号：(\S+)\s*$", t, re.M)
    mids = re.findall(r"^指标编号：(\S+)\s*$", t, re.M)
    names = re.findall(r"^用例名称：(.+)$", t, re.M)
    exp = re.findall(r"^期望结果：(.+)$", t, re.M)
    judge = re.findall(r"^判定方式：(.+)$", t, re.M)
    return [{"id": a, "mid": b, "name": c, "expected": d, "judge": e}
            for a, b, c, d, e in zip(ids, mids, names, exp, judge)]


def parse_table32() -> dict[str, dict]:
    t = SPEC.read_text(encoding="utf-8")
    rows = {}
    for ln in t.splitlines():
        if not ln.startswith("| TC-JC-"):
            continue
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) >= 6:
            rows[c[0]] = {"judge": c[2], "cmd": c[3], "sub": c[4], "object": c[5]}
    return rows


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_base(dst: Path) -> list[str]:
    dst.mkdir(parents=True, exist_ok=True)
    out = []
    for src in sorted(BASE_SRC.glob("*.md")):
        shutil.copy2(src, dst / src.name)
        out.append(src.name)
    return out


def main() -> int:
    if not BASE_SRC.is_dir():
        print("底本来源不在：", BASE_SRC)
        return 1
    t32 = parse_table32()
    if len(t32) != 73:
        print("表3-2 行数不是 73：", len(t32))
        return 1
    cf_text = CF_BOOK.read_text(encoding="utf-8")
    xz_rows = [ln for ln in cf_text.splitlines() if re.match(r"^\| XZ-\d{2} \|", ln)]
    manifest = {"时刻": NOW, "输入样例根": "样例/<用例编号>/", "用例数": 0, "逐条": {}}
    report = []
    for k, p in FILES.items():
        cases = parse_book(p)
        for c in cases:
            d = SAMPLES / c["id"]
            d.mkdir(parents=True, exist_ok=True)
            info = {"用例编号": c["id"], "指标编号": c["mid"], "用例名称": c["name"], "判定方式": c["judge"], "文件": []}
            if k == "SC":
                files = copy_base(d / "底本")
                note = (
                    f"# 输入样例说明 {c['id']}\n\n"
                    f"用例编号：{c['id']}\n\n指标编号：{c['mid']}\n\n用例名称：{c['name']}\n\n"
                    "输入样例：合规底本三份，放本目录 底本/ 子目录。\n\n"
                    "取数来源：实际读数取集成后 JZ-07 版本在任务根真实办理的交付件与台账全量，构造样例只作输入，不入总体。\n\n"
                    "生成时点：真实办理产出在步骤 3 生成，落 <用例根>/ 下任务根。\n"
                )
                (d / "输入样例说明.md").write_text(note, encoding="utf-8")
                info["文件"] = [f"底本/{x}" for x in files] + ["输入样例说明.md"]
            elif k == "CF":
                files = copy_base(d / "合规底本")
                note = (
                    f"# 触发样张说明 {c['id']}\n\n"
                    f"用例编号：{c['id']}\n\n指标编号：{c['mid']}\n\n用例名称：{c['name']}\n\n"
                    "合规底本：本目录 合规底本/ 子目录三份。\n\n"
                    "触发样张：按 `02-触发实验用例.md` 第 4 章表4-1 所列 94 组触发情形改制，每组取合规底本加触发条件 1 处，组号 XZ-01 至 XZ-94，每组任务根 10 个，落 <用例根>/XZ 组号/ 下输入目录。\n\n"
                    f"表4-1 组数：{len(xz_rows)} 行。\n\n"
                    "生成时点：触发样张在步骤 3 按组改制，本目录放合规底本与改制依据。\n"
                )
                (d / "触发样张说明.md").write_text(note, encoding="utf-8")
                info["文件"] = [f"合规底本/{x}" for x in files] + ["触发样张说明.md"]
            elif k == "JC":
                r = t32[c["id"]]
                note = (
                    f"# 检查对象清单 {c['id']}\n\n"
                    f"用例编号：{c['id']}\n\n指标编号：{c['mid']}\n\n用例名称：{c['name']}\n\n"
                    f"判定方式：{r['judge']}\n\n命令名称：{r['cmd']}\n\n选用子命令：{r['sub']}\n\n取数对象：{r['object']}\n\n"
                    "检查对象：成稿全量、规则清单、代码目录、清单文件与回归产物，按指标说明取对应对象，对象为现行仓库文件，不复制。\n\n"
                    "生成时点：对象路径、件数与指纹在步骤 3 登记，证据落 <作业根>/检查证据/系统测试/<用例编号>/。\n"
                )
                (d / "检查对象清单.md").write_text(note, encoding="utf-8")
                info["文件"] = ["检查对象清单.md"]
            else:
                files = copy_base(d / "基准输入")
                env = {
                    "记录时刻": NOW,
                    "机器": platform.node(),
                    "系统": platform.platform(),
                    "Python": platform.python_version(),
                    "仓库根": str(REPO),
                    "集成版本号": INTEG.get("版本号"),
                    "层节点编号": INTEG.get("层节点编号"),
                    "交接物摘要": INTEG.get("交接物摘要"),
                    "基准输入": [f"基准输入/{x}" for x in files],
                }
                (d / "标准环境记录.json").write_text(json.dumps(env, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                note = (
                    f"# 基准计时输入说明 {c['id']}\n\n"
                    f"用例编号：{c['id']}\n\n指标编号：{c['mid']}\n\n用例名称：{c['name']}\n\n"
                    "固定基准输入：本目录 基准输入/ 子目录三份。\n\n"
                    "标准环境记录：本目录 标准环境记录.json。\n\n"
                    "计时口径：同一基准输入按指标说明重复计时，起止点与取整照 `01-系统测试规程.md` 第 3.7.5 节。\n\n"
                    "生成时点：读数在步骤 3 取，证据落 <作业根>/检查证据/系统测试/<用例编号>/。\n"
                )
                (d / "输入样例说明.md").write_text(note, encoding="utf-8")
                info["文件"] = [f"基准输入/{x}" for x in files] + ["标准环境记录.json", "输入样例说明.md"]
            # 清单记实际文件与指纹
            info["文件"] = sorted(str(f.relative_to(d)).replace("\\", "/") for f in d.rglob("*") if f.is_file())
            manifest["逐条"][c["id"]] = info
            manifest["用例数"] += 1
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "系统测试-样例清单-20261231-重做.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 分块统计
    from collections import Counter
    c = Counter(x["用例编号"].split("-")[1] for x in manifest["逐条"].values())
    nfiles = sum(len(x["文件"]) for x in manifest["逐条"].values())
    print("样例目录", manifest["用例数"], dict(c), "文件合计", nfiles, "时刻", NOW)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
