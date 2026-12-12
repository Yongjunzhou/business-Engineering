#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项包格式：打包正文、状态、台账、快照与证据，校验逐件哈希；旧包默认拒。

用法：
    python 02-包格式表.py 打包 --task-root <根> --out <包目录> --version <n> --machine <机器号>
    python 02-包格式表.py 校验 --package <包目录> --min-version <n>
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, sha8  # noqa: E402


PACK_FILES = [
    "当前正文.md",
    "工作项状态.json", "批次状态.json", "指南执行.json", "步骤进度.json",
    "文档登记.jsonl", "提交历史.jsonl", "快照索引.jsonl", "取证事件.jsonl",
    "发布回执.jsonl", "五查运行台账.jsonl", "红牌台账.jsonl", "开关台账.jsonl",
    "子代理台账.jsonl", "确认事件.jsonl", "偷懒监视.jsonl",
]
PACK_DIRS = ["快照", "证据", "共享区"]


def 打包(args) -> int:
    task_root = Path(args.task_root).resolve()
    out = Path(args.out).resolve()
    if out.exists():
        print(f"包目录已存在：{out}")
        return 2
    out.mkdir(parents=True)
    body = task_root / "当前正文.md"
    if not body.is_file():
        body.write_text("", encoding="utf-8")
    files: list[dict] = []
    for rel in PACK_FILES:
        src = task_root / rel
        if not src.is_file():
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files.append({"path": rel, "hash": sha8(dst)})
    dirs: list[str] = []
    for rel in PACK_DIRS:
        src = task_root / rel
        if not src.is_dir():
            continue
        dst = out / rel
        shutil.copytree(src, dst)
        dirs.append(rel)
        for p in sorted(dst.rglob("*")):
            if p.is_file():
                files.append({"path": str(p.relative_to(out)).replace("\\", "/"),
                              "hash": sha8(p)})
    manifest = {
        "version": int(args.version),
        "work_item": args.work_item,
        "machine_id": args.machine,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "body": "当前正文.md",
        "hash": sha8(out / "当前正文.md"),
        "files": files,
        "dirs": dirs,
    }
    (out / "包清单.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "package": str(out), **manifest}, ensure_ascii=False))
    return 0


def 校验(args) -> int:
    pkg = Path(args.package).resolve()
    mf = pkg / "包清单.json"
    if not mf.is_file():
        print(json.dumps({"ok": False, "code": "no_manifest", "error": "缺包清单"}, ensure_ascii=False))
        return 2
    try:
        m = json.loads(mf.read_text(encoding="utf-8"))
    except Exception:
        print(json.dumps({"ok": False, "code": "bad_manifest", "error": "包清单不是 JSON"}, ensure_ascii=False))
        return 2
    if int(m.get("version") or 0) < int(args.min_version):
        print(json.dumps({"ok": False, "code": "old_package",
                          "error": f"旧包：{m.get('version')} < {args.min_version}"}, ensure_ascii=False))
        return 2
    body = pkg / str(m.get("body") or "当前正文.md")
    if not body.is_file():
        print(json.dumps({"ok": False, "code": "no_body", "error": "缺当前正文"}, ensure_ascii=False))
        return 2
    actual = sha8(body)
    if actual != str(m.get("hash") or ""):
        print(json.dumps({"ok": False, "code": "hash_mismatch",
                          "error": f"哈希不符：清单 {m.get('hash')}，实际 {actual}"}, ensure_ascii=False))
        return 2
    for rec in m.get("files") or []:
        rel = str(rec.get("path") or "")
        p = pkg / rel
        if not p.is_file():
            print(json.dumps({"ok": False, "code": "missing_file",
                              "error": f"包内缺件：{rel}"}, ensure_ascii=False))
            return 2
        if sha8(p) != str(rec.get("hash") or ""):
            print(json.dumps({"ok": False, "code": "file_hash_mismatch",
                              "error": f"包内件哈希不符：{rel}"}, ensure_ascii=False))
            return 2
    print(json.dumps({"ok": True, "package": str(pkg), "version": m.get("version"),
                      "hash": actual, "files": len(m.get("files") or [])},
                     ensure_ascii=False))
    return 0


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("打包")
    p1.add_argument("--task-root", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--version", type=int, required=True)
    p1.add_argument("--machine", required=True)
    p1.add_argument("--work-item", default="")
    p2 = sub.add_parser("校验")
    p2.add_argument("--package", required=True)
    p2.add_argument("--min-version", type=int, required=True)
    args = ap.parse_args()
    if args.cmd == "打包":
        return 打包(args)
    return 校验(args)


if __name__ == "__main__":
    sys.exit(main())
