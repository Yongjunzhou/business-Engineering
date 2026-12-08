#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收口清理：按签了字的收口确认，盘点、查引用、移到归档区、出删除清单。

它只管机械段：删什么由人写在确认件里，删不删由人签字。脚本不猜、不代签、不直删。
四道闸：
    1. 确认件七项齐：任务根、删除范围、件数、留下指针、确认人、确认日期、答复。
    2. 删除范围必须在任务根内，且不在 Git 追踪中；记录件要另加 --allow-records。
    3. 查引用：全库搜将删路径，有引用默认拦下；加 --allow-linked 才放行。
    4. 执行只移动不删除：先移到归档区，出删除清单；归档区留一轮。

用法：
    python 14-收口清理.py --confirm <收口确认.md> [--dry-run]
        [--archive <归档目录>] [--manifest <清单.md>]
        [--allow-linked] [--allow-records] [--json]

退出码：0 通过或只盘点；1 有拦截；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import ROOT  # noqa: E402
WORK = ROOT / ".ai-agent" / "work"
REQUIRED = ("任务根", "删除范围", "件数", "留下指针", "确认人", "确认日期", "答复")
RECORD_NAMES = {"入口.md", "交付说明.md", "关末审查回执.md", "概念审查记录.md",
                "文字定稿记录.md", "节号同步清单-草稿.md"}


def sha8(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read_confirm(path: Path) -> dict:
    data = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if len(c) >= 2 and c[0] in REQUIRED:
            data[c[0]] = c[1]
    return data


def expand(task_root: Path, spec: str) -> list[Path]:
    out = []
    for part in spec.replace("；", ";").replace("、", ";").replace("\n", ";").split(";"):
        part = part.strip().strip("`")
        if not part:
            continue
        if any(ch in part for ch in "*?["):
            out.extend(sorted(task_root.glob(part)))
        else:
            out.append(task_root / part)
    seen = []
    for p in out:
        if p not in seen:
            seen.append(p)
    return seen


def is_tracked(path: Path) -> bool:
    import subprocess
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch",
                        str(path.relative_to(ROOT))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0


def link_hits(target: Path, task_root: Path) -> list[str]:
    import subprocess
    rel = str(target.relative_to(ROOT)).replace("\\", "/")
    r = subprocess.run(["grep", "-rIl", "--exclude-dir=.git", "--exclude-dir=.ai-agent",
                        rel, str(ROOT)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [x for x in r.stdout.splitlines() if x.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--confirm", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--archive", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--allow-linked", action="store_true")
    ap.add_argument("--allow-records", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cpath = Path(args.confirm)
    if not cpath.is_file():
        print(f"确认件不存在：{cpath}")
        return 2
    conf = read_confirm(cpath)
    missing = [k for k in REQUIRED if not conf.get(k)]
    if missing:
        print("确认件缺项：" + "、".join(missing))
        return 1

    task_root = Path(conf["任务根"])
    if not task_root.is_absolute():
        task_root = ROOT / task_root
    task_root = task_root.resolve()
    if not task_root.is_dir() or task_root == WORK or WORK not in task_root.parents:
        print(f"任务根不合法：{task_root}；须在 {WORK} 之下")
        return 1

    if "可以收口" not in conf["答复"] and "同意" not in conf["答复"]:
        print(f"答复未写明可以收口：{conf['答复']}")
        return 1

    targets = expand(task_root, conf["删除范围"])
    problems: list[str] = []
    try:
        want = int(conf["件数"])
    except Exception:
        print(f"件数不是整数：{conf['件数']}")
        return 1
    if len(targets) != want:
        problems.append(f"件数不符：确认 {want}，实际 {len(targets)}")

    rows = []
    for t in targets:
        t = t.resolve()
        if WORK not in t.parents:
            problems.append(f"越界：{t}")
            continue
        if not t.exists():
            problems.append(f"不存在：{t.relative_to(ROOT)}")
            continue
        if is_tracked(t):
            problems.append(f"已入库，不许清：{t.relative_to(ROOT)}")
            continue
        if t.name in RECORD_NAMES and not args.allow_records:
            problems.append(f"记录件，需 --allow-records：{t.name}")
            continue
        hits = link_hits(t, task_root)
        if hits and not args.allow_linked:
            problems.append(f"有引用 {len(hits)} 处：{t.relative_to(ROOT)} → " +
                            "；".join(Path(h).name for h in hits[:3]))
            continue
        if t.is_file():
            n, size = 1, t.stat().st_size
        else:
            files = [x for x in t.rglob("*") if x.is_file()]
            n, size = len(files), sum(x.stat().st_size for x in files)
        rows.append({"path": t, "rel": str(t.relative_to(ROOT)).replace("\\", "/"),
                     "files": n, "bytes": size,
                     "fp": sha8(t) if t.is_file() else ""})

    if problems:
        print("拦截：")
        for p in problems:
            print("  - " + p)
        return 1

    if args.dry_run:
        print("盘点（dry-run，不移动）：")
        print("")
        print("| 序号 | 路径 | 件数 | 字节 | 指纹 |")
        print("|---|---|---|---|---|")
        for i, r in enumerate(rows, 1):
            print(f"| {i} | {r['rel']} | {r['files']} | {r['bytes']} | {r['fp'] or '—'} |")
        print("")
        print(f"合计：{len(rows)} 项，{sum(r['files'] for r in rows)} 件，"
              f"{sum(r['bytes'] for r in rows)} 字节。")
        return 0

    if not args.archive:
        print("执行需要 --archive <归档目录>；本脚本只移动、不直接删除。")
        return 1
    archive_root = Path(args.archive)
    if not archive_root.is_absolute():
        archive_root = ROOT / archive_root
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest_root = archive_root / stamp
    dest_root.mkdir(parents=True, exist_ok=True)

    moved = []
    for r in rows:
        dest = dest_root / Path(r["rel"]).relative_to(".ai-agent")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(r["path"]), str(dest))
        moved.append((r, dest))

    manifest = Path(args.manifest) if args.manifest else dest_root / "删除清单.md"
    lines = ["# 收口清理删除清单", "",
             f"任务根：{task_root}",
             f"确认件：{cpath}",
             f"确认人：{conf['确认人']}",
             f"确认日期：{conf['确认日期']}",
             f"执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             f"归档区：{dest_root}", "",
             "| 序号 | 原路径 | 件数 | 字节 | 指纹 | 归档路径 |",
             "|---|---|---|---|---|---|"]
    for i, (r, dest) in enumerate(moved, 1):
        lines.append(f"| {i} | {r['rel']} | {r['files']} | {r['bytes']} | "
                     f"{r['fp'] or '—'} | {dest} |")
    lines += ["", f"合计：{len(moved)} 项。归档区留一轮，确认无碍后再删。", ""]
    manifest.write_text("\n".join(lines), encoding="utf-8")

    if args.json:
        print(json.dumps({"moved": [r["rel"] for r, _ in moved],
                          "archive": str(dest_root), "manifest": str(manifest)},
                         ensure_ascii=False, indent=1))
    else:
        print(f"已移动 {len(moved)} 项到 {dest_root}")
        print(f"删除清单：{manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
