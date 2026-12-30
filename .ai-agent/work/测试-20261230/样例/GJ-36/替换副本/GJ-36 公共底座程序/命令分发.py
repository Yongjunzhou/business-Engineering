#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令分发：十一个现行命令按命令映射（路径登记表 mapping.commands）的子命令表调实现模块。

命令入口只认子命令与参数；核法在 02-脚本实现 的实现模块里。
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 依赖守卫 import 依赖缺失  # noqa: E402
from 路径登记 import path_of, tool_rel  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
TOOL_DIR = ROOT / "00-文档编制工具" / "05-实现方案"
REGISTRY_REL = path_of("mapping.commands")


def load_registry(tool_dir: Path | None = None) -> dict:
    p = Path(tool_dir) / REGISTRY_REL if tool_dir and not Path(REGISTRY_REL).is_absolute() else Path(REGISTRY_REL)
    return json.loads(p.read_text(encoding="utf-8"))


def _usage(reg: dict, command: str) -> str:
    spec = (reg.get("commands") or {}).get(command) or {}
    subs = "、".join((spec.get("subcommands") or {}).keys())
    files = {k: Path(str(v.get("file") or k)).name
             for k, v in (reg.get("commands") or {}).items() if v.get("file")}
    return (f"命令「{command}」子命令：{subs}\n"
            f"用法：{files.get(command, command)} <子命令> [参数...]")


def _impl_path(tool: Path, impl_rel: str) -> Path:
    p = Path(impl_rel)
    if p.is_absolute():
        return p
    for base in (ROOT, tool, TOOL_DIR):
        cand = base / p
        if cand.is_file():
            return cand
    return ROOT / p


def _run_impl(tool: Path, impl_rel: str, args: list[str]) -> int:
    p = _impl_path(tool, impl_rel)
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
    except 依赖缺失 as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    finally:
        sys.argv = old_argv


def _resolve_tool(tool_dir: Path | None) -> Path:
    tool = Path(tool_dir) if tool_dir else TOOL_DIR
    try:
        if Path(REGISTRY_REL).is_file():
            return tool
        if (tool / REGISTRY_REL).is_file():
            return tool
    except Exception:
        pass
    return TOOL_DIR


def run_command(command: str, tool_dir: Path | None = None) -> int:
    tool = _resolve_tool(tool_dir)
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
        print(_usage(reg, command))
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    sub = argv[0]
    entry = (spec.get("subcommands") or {}).get(sub)
    if not isinstance(entry, dict):
        print(_usage(reg, command), file=sys.stderr)
        return 2
    args = list(entry.get("prefix") or []) + argv[1:]
    return _run_impl(tool, str(entry.get("impl") or ""), args)
