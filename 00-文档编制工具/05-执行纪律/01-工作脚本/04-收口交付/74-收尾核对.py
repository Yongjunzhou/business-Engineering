#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收尾核对：工作区干净、HEAD 与收尾登记一致、记忆里的提交号对得上。

用法：
    python 74-收尾核对.py --task-root <任务根> --repo <仓库根> \
        [--memory <记忆文件>] [--record]

退出码：0 一致；1 有缺口。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8  # noqa: E402


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--memory", default="")
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    root = Path(args.task_root).resolve()
    repo = Path(args.repo).resolve()
    problems = []
    st = git(repo, "status", "--porcelain")
    if st.returncode != 0:
        problems.append(f"git 状态读不了：{st.stderr.strip()}")
    elif st.stdout.strip():
        problems.append("工作区不干净：" + st.stdout.strip().splitlines()[0])
    head_p = git(repo, "rev-parse", "HEAD")
    head = head_p.stdout.strip() if head_p.returncode == 0 else ""
    if not head:
        problems.append("读不到 HEAD")
    reg = root / "收尾登记.json"
    old = {}
    if reg.is_file():
        try:
            old = json.loads(reg.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        if head and str(old.get("commit") or "") != head:
            problems.append(f"收尾登记 {old.get('commit', '空')} 与 HEAD {head} 不一致")
    elif not args.record:
        problems.append("缺收尾登记.json；加 --record 生成")
    if args.memory:
        mp = Path(args.memory)
        if not mp.is_file():
            problems.append(f"记忆文件不在：{mp}")
        else:
            text = mp.read_text(encoding="utf-8", errors="replace")
            if "未提交" in text:
                problems.append("记忆仍写「未提交」")
            if head and head[:8] not in text:
                problems.append(f"记忆里没有 HEAD 前八位 {head[:8]}")
    if problems:
        print("收尾核对未过：")
        for p in problems:
            print("  - " + p)
        return 1
    if args.record:
        reg.write_text(json.dumps({
            "commit": head, "task_root": str(root),
            "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"已记录收尾：{head[:8]}")
    print(f"收尾核对通过：{head[:8]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
