#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从构件清单 v1.6 表1-1 与设计定义 v9.0 第 5 章生成 JZ-02 作业用构件清单.json。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LIST_MD = ROOT / "00-文档编制工具-pro/08-构件生成/10-构件清单/01-文档编制工具构件清单.md"
DEF_MD = ROOT / "00-文档编制工具-pro/05-设计定义/01-文档编制工具设计定义.md"
OUT = Path(__file__).resolve().parent / "构件清单.json"
COMP_ROOT = ROOT / "00-文档编制工具-pro"


def parse_components() -> list[dict]:
    rows = []
    for line in LIST_MD.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| GJ-"):
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        cid, name, elem, cat, loc, df, old, selftest, status = cols[:9]
        loc = loc.strip("`").strip()
        d = COMP_ROOT / loc
        if not d.is_dir():
            raise SystemExit(f"构件目录不在：{d}")
        files = sorted(
            p.relative_to(d).as_posix()
            for p in d.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
        )
        desc = (d / "00-构件说明.md").read_text(encoding="utf-8")
        m = re.search(r"版本号\s*(v\d+\.\d+)", desc)
        ver = m.group(1) if m else "v1.0"
        rows.append({
            "id": cid,
            "构件编号": cid,
            "构件名称": name,
            "版本": ver,
            "dir": f"00-文档编制工具-pro/{loc.rstrip('/')}",
            "files": files,
        })
    return rows


def parse_interfaces() -> list[dict]:
    text = DEF_MD.read_text(encoding="utf-8")
    sec = text.split("## 5 接口定义", 1)[1]
    items = []
    for block in re.split(r"\n### 5\.\d+ ", sec)[1:]:
        iid = re.search(r"- 接口编号：(IF-\d+)", block)
        ends = re.search(r"- 两端元素：(.+)", block)
        contract = re.search(r"- 约定事项：(.+)", block)
        if not (iid and ends and contract):
            continue
        raw = ends.group(1).strip()
        if " 与 " in raw:
            frm, to = [x.strip() for x in raw.split(" 与 ", 1)]
        else:
            frm = to = raw
        items.append({
            "id": iid.group(1),
            "接口编号": iid.group(1),
            "from": frm,
            "to": to,
            "两端元素": raw,
            "contract": contract.group(1).strip(),
        })
    return items


def main() -> None:
    comps = parse_components()
    ifaces = parse_interfaces()
    data = {
        "依据": "构件清单 v1.6 表1-1；设计定义 v9.0 第 5 章",
        "components": comps,
        "interfaces": ifaces,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"components={len(comps)} interfaces={len(ifaces)} -> {OUT}")
    for cid in ("GJ-01", "GJ-02", "GJ-03", "GJ-05", "GJ-24"):
        c = next(c for c in comps if c["id"] == cid)
        print(f"  {cid} {c['版本']} 文件 {len(c['files'])}")


if __name__ == "__main__":
    main()
