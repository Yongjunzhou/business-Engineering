#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""改动实质核对：计划快照与现行件去注释、去空白后比；只改注释或空白判形状充数。

用法：
    python 72-改动实质核对.py --task-root <任务根> --step-dir <步目录> --step <步号>

退出码：0 都有实质改动；1 有形状充数或未落。
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tokenize
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text, sha8  # noqa: E402

DROP = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
        tokenize.INDENT, tokenize.DEDENT)


def norm_py(text: str) -> str:
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in DROP:
                continue
            out.append(tok.string)
    except Exception:
        return re.sub(r"\s+", "", text)
    return "\n".join(out)


def norm_json(text: str) -> str:
    try:
        return json.dumps(json.loads(text), ensure_ascii=False, sort_keys=True)
    except Exception:
        return re.sub(r"\s+", "", text)


def norm_other(text: str) -> str:
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        lines.append(re.sub(r"\s+", "", s))
    return "\n".join(lines)


def normalize(path: Path, text: str, suffix: str = "") -> str:
    suffix = (suffix or path.suffix).lower()
    if suffix == ".py":
        return norm_py(text)
    if suffix == ".json":
        return norm_json(text)
    return norm_other(text)


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--step", required=True)
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    snap_dir = root / "计划快照" / args.step
    manifest = snap_dir / "清单.json"
    if not manifest.is_file():
        print(f"[FAIL] 缺计划快照：{manifest}；先 30 快照")
        return 1
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[FAIL] 计划快照读不了：{exc}")
        return 1
    rows = []
    bad = 0
    for rec in data.get("files") or []:
        p = Path(str(rec.get("path") or ""))
        old = str(rec.get("fp") or "")
        if not p.is_file():
            rows.append((p.name, "FAIL", "计划产出未落"))
            bad += 1
            continue
        if not old:
            rows.append((p.name, "PASS", "计划时未存在，按新件"))
            continue
        if sha8(p) == old:
            rows.append((p.name, "FAIL", "内容未变"))
            bad += 1
            continue
        sp = Path(str(rec.get("snapshot") or ""))
        if not sp.is_file():
            sp = snap_dir / f"{p.name}-{old}"
        if not sp.is_file():
            rows.append((p.name, "FAIL", "缺快照副本"))
            bad += 1
            continue
        if (normalize(p, read_text(p))
                == normalize(sp, read_text(sp), suffix=p.suffix)):
            rows.append((p.name, "FAIL", "只改注释或空白，按形状充数"))
            bad += 1
        else:
            rows.append((p.name, "PASS", "有实质改动"))
    print("| 文件 | 判定 | 说明 |")
    print("|---|---|---|")
    for name, verdict, why in rows:
        print(f"| {name} | {verdict} | {why} |")
    print(f"合计 {len(rows)} 件，FAIL {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
