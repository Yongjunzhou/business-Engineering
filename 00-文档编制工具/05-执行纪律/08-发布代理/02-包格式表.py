#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作项包格式：打包与校验；旧包默认拒。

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
    target = out / "当前正文.md"
    shutil.copy2(body, target)
    manifest = {
        "version": int(args.version),
        "work_item": args.work_item,
        "machine_id": args.machine,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "body": "当前正文.md",
        "hash": sha8(target),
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
    print(json.dumps({"ok": True, "package": str(pkg), "version": m.get("version"),
                      "hash": actual}, ensure_ascii=False))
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
