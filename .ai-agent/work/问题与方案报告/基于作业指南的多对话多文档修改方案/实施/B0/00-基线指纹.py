#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B0 基线清单：对基线副本逐件算指纹，并与报告登记值对照。

指纹口径与执行纪律一致：sha256 原始字节取前八位。另算一份把 LF 归一为
CRLF 的指纹，用于与另一台机器的登记值对照。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BASE = HERE / "基线"

REGISTERED = {
    "00-文档编制工具/00-指南手册/00-文档编制通用指南.md": ("4daf51db", "CRLF"),
    "00-文档编制工具/00-指南手册/10-报告编制手册编制指南.md": ("2fa28c29", "CRLF"),
    "00-文档编制工具/00-指南手册/15-问题与方案报告编制手册.md": ("c3a7f228", "CRLF"),
    "00-文档编制工具/01-执行单/00-操作说明.md": ("33dae0e8", "CRLF"),
    "00-文档编制工具/02-规则集/01-规则集-文风优化.md": ("a1eb2eb2", "CRLF"),
    "00-文档编制工具/02-规则集/02-规则集-架构清单.md": ("c0c6765e", "CRLF"),
    "00-文档编制工具/02-规则集/03-规则集-代理审查.md": ("3fd178f6", "CRLF"),
    "00-文档编制工具/02-规则集/04-规则集-防偷懒.md": ("d912d835", "CRLF"),
    "00-文档编制工具/03-形式扫描/README.md": ("3b04b5d0", "CRLF"),
    "00-文档编制工具/05-执行纪律/00-说明文档.md": ("3832fde7", "LF"),
    "00-文档编制工具/05-执行纪律/90-设计/01-基于作业指南的多对话多文档编制机制与方案.md": ("edd4dcca", "LF"),
    "00-文档编制工具/05-执行纪律/90-设计/02-基于作业指南的多对话多文档修改方案.md": ("a7ccc2c2", "LF"),
}

OBJECTS = [
    ("00", "00 通用指南", "00-文档编制工具/00-指南手册/00-文档编制通用指南.md"),
    ("10", "10 手册编制指南", "00-文档编制工具/00-指南手册/10-报告编制手册编制指南.md"),
    ("01", "01 执行单", "00-文档编制工具/01-执行单"),
    ("02", "02 规则集", "00-文档编制工具/02-规则集"),
    ("03", "03 形式扫描", "00-文档编制工具/03-形式扫描"),
    ("04", "04 风格范例", "00-文档编制工具/04-风格范例"),
    ("05", "05 执行纪律", "00-文档编制工具/05-执行纪律"),
]


def sha8(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


def object_of(rel: str) -> str:
    for name, _label, prefix in OBJECTS:
        if rel == prefix or rel.startswith(prefix + "/"):
            return name
    return "?"


def main() -> int:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()

    files = []
    for path in sorted(BASE.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(BASE).as_posix()
        src = ROOT / rel
        data = path.read_bytes()
        src_data = src.read_bytes()
        if data != src_data:
            raise SystemExit(f"副本与源件不一致：{rel}")
        binary = b"\x00" in data
        files.append({
            "path": rel,
            "object": object_of(rel),
            "bytes": len(data),
            "lines": None if binary else len(data.splitlines()),
            "sha8_lf": sha8(data),
            "sha8_crlf": sha8(data.replace(b"\n", b"\r\n")),
            "binary": binary,
        })

    recon = []
    by_path = {f["path"]: f for f in files}
    for path, (registered, kind) in REGISTERED.items():
        item = by_path.get(path)
        if item is None:
            recon.append({"path": path, "registered": registered, "kind": kind,
                          "local_lf": "", "local_crlf": "", "match": None,
                          "note": "不在 B0 副本；B2-01 另取"})
            continue
        local = item["sha8_lf"] if kind == "LF" else item["sha8_crlf"]
        recon.append({
            "path": path,
            "registered": registered,
            "kind": kind,
            "local_lf": item["sha8_lf"],
            "local_crlf": item["sha8_crlf"],
            "match": local == registered,
        })

    objects = []
    for name, label, prefix in OBJECTS:
        group = [f for f in files if f["object"] == name]
        objects.append({
            "object": name,
            "label": label,
            "files": len(group),
            "bytes": sum(f["bytes"] for f in group),
        })

    payload = {
        "commit": commit,
        "branch": branch,
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total_files": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "objects": objects,
        "reconciliation": recon,
        "files": files,
    }

    (HERE / "基线清单.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    lines = [
        "# B0 基线清单",
        "",
        f"> 开工提交：`{commit}`｜分支：`{branch}`｜生成：{payload['generated']}",
        ">",
        f"> 基线副本：`实施/B0/基线/`｜跟踪口径：HEAD 跟踪件｜件数：{len(files)}｜字节：{payload['total_bytes']}",
        "",
        "指纹口径：sha256 原始字节取前八位；CRLF 列为把 LF 归一为 CRLF 后的值，用于与另一台机器的登记值对照。",
        "",
        "## 一 对象汇总",
        "",
        "| 对象 | 名称 | 件数 | 字节 |",
        "|---|---|---:|---:|",
    ]
    for o in objects:
        lines.append(f"| {o['object']} | {o['label']} | {o['files']} | {o['bytes']} |")

    lines += [
        "",
        "## 二 报告登记值对照",
        "",
        "| 文件 | 登记值 | 口径 | 本机 LF | 本机 CRLF | 对照 |",
        "|---|---|---|---|---|---|",
    ]
    for r in recon:
        if r["match"] is None:
            verdict = r.get("note", "不在副本")
        else:
            verdict = "对上" if r["match"] else "不符"
        lines.append(
            f"| `{r['path']}` | `{r['registered']}` | {r['kind']} | "
            f"`{r['local_lf']}` | `{r['local_crlf']}` | {verdict} |"
        )

    for name, label, prefix in OBJECTS:
        group = [f for f in files if f["object"] == name]
        lines += [
            "",
            f"## {name} {label}",
            "",
            "| 文件 | 字节 | 行数 | sha8 LF | sha8 CRLF |",
            "|---|---:|---:|---|---|",
        ]
        for f in group:
            lines.append(
                f"| `{f['path']}` | {f['bytes']} | "
                f"{'二进制' if f['binary'] else f['lines']} | `{f['sha8_lf']}` | `{f['sha8_crlf']}` |"
            )

    lines += [
        "",
        "## 三 使用边界",
        "",
        "本清单记录 HEAD 的七处源件与两份报告。基线副本不入库，按 `git archive` 与开工提交哈希重建。",
        "恢复时按副本覆盖目标文件，记一笔 void；恢复后复跑本脚本，指纹应与清单一致。",
        "",
    ]
    (HERE / "基线清单.md").write_text("\n".join(lines), encoding="utf-8")

    bad = [r for r in recon if r["match"] is False]
    print(f"件数 {len(files)}，字节 {payload['total_bytes']}，登记对照不符 {len(bad)} 项")
    for r in bad:
        print(f"  不符：{r['path']} 登记 {r['registered']} 本机 LF {r['local_lf']} CRLF {r['local_crlf']}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
