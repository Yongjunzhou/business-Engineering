#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依赖守卫：可选外部库的延迟载入、缺库异常与文本解码。

外部依赖只在真正调用时载入；缺库抛 依赖缺失，由命令入口统一转成退出码 2 并提示安装。
未直接使用外部库的命令不导入本模块之外的东西，只用标准库。
"""
from __future__ import annotations

REQUIREMENTS_REL = "00-文档编制工具/05-实现方案/requirements.txt"


class 依赖缺失(RuntimeError):
    """可选外部库未安装。"""

    def __init__(self, lib: str, install: str = ""):
        self.lib = lib
        if install:
            self.install = install
        else:
            self.install = f"python3 -m pip install -r {REQUIREMENTS_REL}"
        super().__init__(f"缺少依赖 {lib}：先运行 {self.install} 安装")


def load_optional(module: str):
    """延迟导入可选库；缺库抛 依赖缺失。module 用点号包名。"""
    try:
        return __import__(module, fromlist=["*"])
    except Exception as exc:
        lib = module.split(".")[0]
        names = {"markdown_it": "markdown-it-py", "rapidfuzz": "rapidfuzz",
                 "jieba": "jieba", "chardet": "chardet"}
        raise 依赖缺失(names.get(lib, lib)) from exc


def decode_bytes(raw: bytes) -> str:
    """UTF-8 直解；非 UTF-8 用 chardet 探测编码后解码，缺 chardet 抛 依赖缺失。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            chardet = load_optional("chardet")
        except 依赖缺失:
            raise
        det = chardet.detect(raw) or {}
        enc = str(det.get("encoding") or "utf-8")
        try:
            return raw.decode(enc)
        except Exception:
            for fallback in ("gb18030", "utf-8"):
                if fallback.lower() == enc.lower():
                    continue
                try:
                    return raw.decode(fallback)
                except Exception:
                    continue
            return raw.decode(enc, errors="replace")
