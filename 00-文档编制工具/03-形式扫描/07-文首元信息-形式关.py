#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文首元信息形式关：查文首引用块里连续两行以上的同一段。

凭什么：《问题与方案报告编制手册》8.2 与《通用研究报告编制手册》8.2：
        文首版本、证据等级、边界、读法（或法规时点）逐项成段。
查什么：标题后第一个引用块，以及第一个“摘要”标题之前的引用块，
        同一段落内有 2 行以上非空的 “>” 行；列表项不计入。这类写法
        在 Markdown 里是一个段落，PDF 渲染后并成一块；项与项之间
        须有空 “>” 行。
用法：python 07-文首元信息-形式关.py <md 文件或目录> [...]
退出码：0 零命中；1 有命中；2 用法不对。
"""
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def is_list_item(content):
    return re.match(r'^([-*+]|\d+[.)])\s+', content) is not None


def split_paragraphs(block):
    bad = []
    para = []
    for ln, s in block:
        content = s[1:].strip()
        if content and not is_list_item(content):
            para.append((ln, content))
        else:
            if len(para) >= 2:
                bad.append(para)
            para = []
    if len(para) >= 2:
        bad.append(para)
    return bad


def top_block(lines):
    """标题之后、第一个非引用行之前的引用块。"""
    i = 0
    n = len(lines)
    while i < n and not lines[i].strip():
        i += 1
    if i < n and re.match(r'^#\s+', lines[i].strip()):
        i += 1
    while i < n and not lines[i].strip():
        i += 1
    if i >= n or not lines[i].strip().startswith('>'):
        return []
    block = []
    while i < n and lines[i].strip().startswith('>'):
        block.append((i + 1, lines[i].strip()))
        i += 1
    return block


def before_abstract(lines):
    """第一个“摘要”标题之前最多三十行内的引用块。"""
    abs_i = None
    for i, line in enumerate(lines[:120]):
        if re.match(r'^#{1,3}\s*摘要', line.strip()):
            abs_i = i
            break
    if abs_i is None:
        return []
    start = max(0, abs_i - 30)
    region = []
    for i in range(start, abs_i):
        s = lines[i].strip()
        if s.startswith('>') or s == '':
            region.append((i + 1, s))
        else:
            region = []
    blocks = []
    cur = []
    for ln, s in region:
        if s.startswith('>'):
            cur.append((ln, s))
        else:
            if cur:
                blocks.append(cur)
                cur = []
    if cur:
        blocks.append(cur)
    return blocks


def check_file(path):
    lines = open(path, encoding='utf-8', errors='ignore').read().splitlines()
    bad = []
    seen = set()
    for block in [top_block(lines)] + before_abstract(lines):
        for para in split_paragraphs(block):
            key = tuple(ln for ln, _ in para)
            if key not in seen:
                seen.add(key)
                bad.append(para)
    return bad


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    files = []
    for arg in sys.argv[1:]:
        if os.path.isdir(arg):
            files += [
                os.path.join(arg, f)
                for f in sorted(os.listdir(arg))
                if f.endswith('.md')
            ]
        else:
            files.append(arg)
    total = 0
    for path in files:
        bad = check_file(path)
        if bad:
            print(path)
            for para in bad:
                total += 1
                print('  合并段:', ', '.join(f'L{ln}' for ln, _ in para))
                for ln, content in para:
                    print('   ', ln, content[:100])
    print(f'合计命中 {total} 条')
    return 0 if total == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
