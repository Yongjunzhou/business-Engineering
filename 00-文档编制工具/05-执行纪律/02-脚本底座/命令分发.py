#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令分发：十个现行命令按 03-判据参数/11-命令映射 的子命令表调实现模块。

命令入口只认子命令与参数；核法在 90-脚本实现 的实现模块里；旧入口壳只转发。
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
REGISTRY_REL = "03-判据参数/11-命令映射/01-命令映射.json"


def load_registry(tool_dir: Path | None = None) -> dict:
    tool = Path(tool_dir) if tool_dir else TOOL_DIR
    p = tool / REGISTRY_REL
    return json.loads(p.read_text(encoding="utf-8"))


def _usage(command: str, spec: dict) -> str:
    subs = "、".join(spec.get("subcommands", {}).keys())
    return f"命令「{command}」子命令：{subs}\n用法：{Path(COMMAND_FILES.get(command, command)).name} <子命令> [参数...]"


COMMAND_FILES: dict[str, str] = {}


def _run_impl(tool: Path, impl_rel: str, args: list[str]) -> int:
    p = tool / impl_rel
    if not p.is_file():
        print(f"实现模块不存在：{p}", file=sys.stderr)
        return 2
    spec = importlib.util.spec_from_file_location("_impl_" + p.stem, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old_argv = list(sys.argv)
    sys.argv = [str(p)] + list(args)
    try:
        fn = mod.main
        try:
            req = [q for q in inspect.signature(fn).parameters.values()
                   if q.kind in (q.POSITIONAL_ONLY, q.POSITIONAL_OR_KEYWORD)
                   and q.default is inspect.Parameter.empty]
        except (TypeError, ValueError):
            req = []
        rc = fn(list(args)) if req else fn()
        return int(rc) if isinstance(rc, int) else 0
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    finally:
        sys.argv = old_argv


def run_command(command: str, tool_dir: Path | None = None) -> int:
    tool = Path(tool_dir) if tool_dir else TOOL_DIR
    try:
        reg = load_registry(tool)
    except Exception as exc:
        print(f"读命令映射失败：{exc}", file=sys.stderr)
        return 2
    spec = (reg.get("commands") or {}).get(command)
    if not isinstance(spec, dict):
        print(f"未知命令：{command}", file=sys.stderr)
        return 2
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        for k, v in (reg.get("commands") or {}).items():
            if v.get("file"):
                COMMAND_FILES[k] = Path(str(v["file"])).name
        print(_usage(command, spec))
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    sub = argv[0]
    entry = (spec.get("subcommands") or {}).get(sub)
    if not isinstance(entry, dict):
        for k, v in (reg.get("commands") or {}).items():
            if v.get("file"):
                COMMAND_FILES[k] = Path(str(v["file"])).name
        print(_usage(command, spec), file=sys.stderr)
        return 2
    args = list(entry.get("prefix") or []) + argv[1:]
    return _run_impl(tool, str(entry.get("impl") or ""), args)
