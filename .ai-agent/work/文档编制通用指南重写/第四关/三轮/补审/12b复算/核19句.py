# -*- coding: utf-8 -*-
"""把第二关 6b 的十九句定稿句逐句回现行正本核：全句命中／首句命中／首分句命中／未命中。"""
import io
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = r"e:/mywork/business-engineering"
GUIDE = os.path.join(ROOT, "00-文档编制通用工具", "00-文档编制通用指南.md")
SIXB = os.path.join(ROOT, "10-系统工程研究", ".ai-agent", "work", "文档编制通用指南重写", "第二关", "6b-承重句表.md")


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def norm(s):
    return re.sub(r"\s+", "", s)


def main():
    text = io.open(GUIDE, encoding="utf-8").read()
    ntext = norm(text)
    lines = text.splitlines()
    nlines = [norm(x) for x in lines]
    rows = []
    for line in io.open(SIXB, encoding="utf-8"):
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and c[0].isdigit() and len(c) >= 5:
            rows.append(c)
    for c in rows:
        num, final = c[0], c[4]
        nf = norm(final)
        first_sent = nf.split("。")[0] if nf else ""
        first_clause = nf.split("；")[0] if nf else ""
        status, line_no = "未命中", ""
        for key, label in ((nf, "全句"), (first_sent, "首句"), (first_clause, "首分句")):
            if not key:
                continue
            hit = False
            for i, nl in enumerate(nlines, 1):
                if key in nl:
                    status, line_no = label + "命中", "L%d" % i
                    hit = True
                    break
            if hit:
                break
        print("| %s | %s | %s | %s |" % (num, status, line_no, final[:34].replace("|", "｜")))


if __name__ == "__main__":
    main()
