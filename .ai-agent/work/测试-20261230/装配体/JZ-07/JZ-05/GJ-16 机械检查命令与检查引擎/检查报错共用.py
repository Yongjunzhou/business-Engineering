#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查报错共用：检查命令的统一报错捕获、退出码与报错证据保留。

退出码照 DF-34：0 通过，1 有命中或拦截，2 参数或运行错误。检查报错与超时一律按未通过处理：写报错证据并返回 2，不得放行。

报错证据落任务根 `检查证据/` 下一个 JSON 文件，写输入、报错消息与检查输出三项；找不到真实任务根时落仓库根 `.ai-agent/work/检查证据/`。真实任务根认入口文件、10-入口/00-入口文件.md、五查运行台账.jsonl 与 临时 目录。
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
EVIDENCE_DIR = "检查证据"
_MARKS = ("入口文件.md", "10-入口/00-入口文件.md", "五查运行台账.jsonl")
_PATH_FLAGS = ("--doc", "--table", "--base", "--spec", "--out", "--file", "--snapshot-dir")
_BOOL_FLAGS = ("--report", "--json", "--strict", "--no-ledger", "--no-09", "--allow-missing",
               "--all", "--exemption-dir", "--require-read-id", "--require-split",
               "--require-poison-key", "--require-evidence", "--require-independent",
               "--no-write", "--check", "--quiet", "--dry-run")


class _Buf:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, s: str) -> int:
        self.parts.append(str(s))
        return len(str(s))

    def flush(self) -> None:
        pass

    def getvalue(self) -> str:
        return "".join(self.parts)


class _Tee:
    """把输出同时写给原流与缓冲，供报错时把检查输出写入证据。"""

    def __init__(self, real, buf: _Buf) -> None:
        self.real = real
        self.buf = buf

    def write(self, s: str) -> int:
        self.buf.write(s)
        return self.real.write(s)

    def flush(self) -> None:
        try:
            self.real.flush()
        except Exception:
            pass

    def reconfigure(self, **kw) -> None:
        try:
            self.real.reconfigure(**kw)
        except Exception:
            pass

    def isatty(self) -> bool:
        return False

    @property
    def encoding(self) -> str:
        return getattr(self.real, "encoding", "utf-8") or "utf-8"


def _real_task_root(start: Path | None) -> Path | None:
    if start is None:
        return None
    try:
        p = start.resolve()
    except Exception:
        return None
    if p.is_file():
        p = p.parent
    for anc in [p, *p.parents]:
        if re.fullmatch(r"(?:\d+(?:\.\d+)?|T-\d{2})", anc.name):
            continue
        if any((anc / m).is_file() for m in _MARKS) or (anc / "临时").is_dir():
            return anc
    return None


def _scan_argv(argv: list[str]) -> tuple[Path | None, list[Path], str]:
    task_arg: Path | None = None
    cands: list[Path] = []
    sub = ""
    i = 0
    while i < len(argv):
        a = str(argv[i])
        if a in ("--task-root", "--root", "--step-dir") and i + 1 < len(argv):
            v = str(argv[i + 1])
            if a == "--task-root":
                task_arg = Path(v)
            cands.append(Path(v))
            i += 2
            continue
        if a in _PATH_FLAGS and i + 1 < len(argv):
            cands.append(Path(str(argv[i + 1])))
            i += 2
            continue
        if a.startswith("-"):
            if a not in _BOOL_FLAGS and i + 1 < len(argv) and not str(argv[i + 1]).startswith("-"):
                v = str(argv[i + 1])
                if a.startswith("--") and ("/" in v or "\\" in v or v.startswith(".")):
                    cands.append(Path(v))
                i += 2
                continue
            i += 1
            continue
        if ("/" in a or "\\" in a) or Path(a).exists():
            cands.append(Path(a))
        elif not sub:
            sub = a
        i += 1
    return task_arg, cands, sub


def _safe_name(s: str) -> str:
    return re.sub(r"[^\w\-]+", "_", str(s or "主命令"))[:40] or "主命令"


def resolve_evidence_dir(argv: list[str]) -> tuple[Path, Path | None, str, list[Path]]:
    task_arg, cands, _sub = _scan_argv(argv)
    if task_arg is not None:
        try:
            t = task_arg.resolve()
        except Exception:
            t = task_arg
        if t.is_dir():
            return t / EVIDENCE_DIR, t, "任务根", cands
    for c in cands:
        try:
            tr = _real_task_root(c if c.is_absolute() else (Path.cwd() / c))
        except Exception:
            tr = None
        if tr is not None:
            return tr / EVIDENCE_DIR, tr, "任务根", cands
    return REPO / ".ai-agent" / "work" / EVIDENCE_DIR, None, "工作区兜底", cands


def write_evidence(command: str, sub: str, argv: list[str], exc: BaseException,
                   out_text: str, err_text: str, traced: str) -> Path:
    edir, task_root, where, cands = resolve_evidence_dir(argv)
    edir.mkdir(parents=True, exist_ok=True)
    now = time.strftime("%Y%m%d-%H%M%S")
    seq = 1
    while True:
        p = edir / f"{_safe_name(command)}-{_safe_name(sub)}-{now}-{seq}.json"
        if not p.exists():
            break
        seq += 1
    rec = {
        "命令": command,
        "子命令": sub,
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "输入": {
            "参数": list(argv),
            "被查路径": [str(c) for c in cands],
            "任务根": str(task_root) if task_root is not None else "",
        },
        "报错消息": {
            "类型": type(exc).__name__,
            "消息": str(exc),
            "堆栈": traced,
        },
        "检查输出": {
            "标准输出": out_text,
            "标准错误": err_text,
        },
        "退出码": 2,
        "证据落点": where,
        "处理去向": "停在当前步，修复后重试",
    }
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def guard(command: str, fn, argv: list[str] | None = None) -> int:
    """执行检查函数；未捕获异常与超时写证据并返回 2；命中与通过照旧返回 1 或 0。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    _ta, _ca, sub = _scan_argv(argv)
    sub = sub or "主命令"
    real_out, real_err = sys.stdout, sys.stderr
    obuf, ebuf = _Buf(), _Buf()
    sys.stdout, sys.stderr = _Tee(real_out, obuf), _Tee(real_err, ebuf)
    try:
        rc = fn()
        return int(rc) if isinstance(rc, int) else 0
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        print(f"检查报错（{command} {sub}）：{type(exc).__name__}：{exc}", file=real_err)
        try:
            ev = write_evidence(command, sub, argv, exc, obuf.getvalue(),
                                ebuf.getvalue(), traceback.format_exc())
            print(f"报错证据已写：{ev}", file=real_err)
        except Exception as exc2:
            print(f"报错证据未写成：{exc2}", file=real_err)
        return 2
    finally:
        try:
            real_out.flush()
        except Exception:
            pass
        try:
            real_err.flush()
        except Exception:
            pass
        sys.stdout, sys.stderr = real_out, real_err
