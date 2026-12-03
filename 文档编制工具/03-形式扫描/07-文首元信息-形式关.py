#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文首元信息形式关：查摘要前引用块里连续两行以上的同一段。

凭什么：《问题与方案报告编制手册》8.2 与《研究报告编制手册》8.2：
        文首版本、证据等级、边界、读法（或法规时点）逐项成段。
查什么：第一个“摘要”标题之前，引用块内同一段落有 2 行以上非空的 “>” 行。
        这类写法在 Markdown 里是一个段落，PDF 渲染后并成一块。
用法：python 07-文首元信息-形式关.py <md 文件或目录> [...]
退出码：0 零命中；1 有命中；2 用法不对。
"""
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def check_file(path):
    lines = open(path, encoding='utf-8', errors='ignore').read().splitlines()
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
    bad = []
    for block in blocks:
        para = []
        for ln, s in block:
            content = s[1:].strip()
            if content:
                para.append((ln, content))
            else:
                if len(para) >= 2:
                    bad.append(para)
                para = []
        if len(para) >= 2:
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
