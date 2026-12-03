# -*- coding: utf-8 -*-
"""13b 重扫合并计算：读九块第一遍台账与第二遍命中，算件头、散文句、命中与新条目比例。"""
import io
import os

BASE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ("把关系压成动作", "自造流程词", "让物当施动者", "计数动词压缩", "单字与量词", "其他 AI 味")


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def table_rows(path):
    if not os.path.exists(path):
        return []
    lines = io.open(path, encoding="utf-8").read().splitlines()
    rows = []
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and c[0].isdigit():
            rows.append(c)
    return rows


def main():
    total_rows = total_head = total_prose = 0
    first_hits = second_hits = new_entries = overlap = 0
    first_sent = second_sent = new_sent = set()
    first_cls = {c: 0 for c in CLASSES}
    second_cls = {c: 0 for c in CLASSES}
    new_cls = {c: 0 for c in CLASSES}
    first_only_cls = {c: 0 for c in CLASSES}
    print("| 块 | 台账行 | 件头 | 散文 | 第一遍命中 | 第二遍命中 | 重合 | 新条目 | 第二遍涉及句 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b in range(1, 10):
        fp = os.path.join(BASE, "块%d-第一遍台账.md" % b)
        sp = os.path.join(BASE, "块%d-第二遍.md" % b)
        frows = table_rows(fp)
        srows = table_rows(sp)
        head = 0
        fset = set()
        for c in frows:
            if len(c) < 5:
                continue
            reason = c[4] if len(c) > 4 else ""
            cls = c[2] if len(c) > 2 else ""
            if "件头" in reason or "件头" in cls:
                head += 1
                continue
            if cls in CLASSES:
                fset.add((c[0], cls))
                first_cls[cls] += 1
        sset = set()
        for c in srows:
            if len(c) < 4:
                continue
            cls = c[2] if len(c) > 2 else ""
            if cls in CLASSES:
                sset.add((c[0], cls))
                second_cls[cls] += 1
        prose = len(frows) - head
        ov = len(fset & sset)
        new = sset - fset
        total_rows += len(frows)
        total_head += head
        total_prose += prose
        first_hits += len(fset)
        second_hits += len(sset)
        overlap += ov
        new_entries += len(new)
        first_sent |= {(b, x[0]) for x in fset}
        second_sent |= {(b, x[0]) for x in sset}
        new_sent |= {(b, x[0]) for x in new}
        for cls in CLASSES:
            new_cls[cls] += sum(1 for x in new if x[1] == cls)
            first_only_cls[cls] += sum(1 for x in (fset - sset) if x[1] == cls)
        print("| %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            b, len(frows), head, prose, len(fset), len(sset), ov, len(new),
            len({x[0] for x in sset})))
    print("| 合计 | %d | %d | %d | %d | %d | %d | %d | %d |" % (
        total_rows, total_head, total_prose, first_hits, second_hits, overlap, new_entries, len(second_sent)))
    print("\n| 类别 | 第一遍 | 第二遍 | 重合 | 第一遍单有 | 并集 |")
    print("|---|---:|---:|---:|---:|---:|")
    union_total = 0
    for cls in CLASSES:
        overlap_cls = second_cls[cls] - new_cls[cls]
        union_cls = first_cls[cls] + new_cls[cls]
        union_total += union_cls
        print("| %s | %d | %d | %d | %d | %d |" % (
            cls, first_cls[cls], second_cls[cls], overlap_cls, first_only_cls[cls], union_cls))
    print("| 合计 | %d | %d | %d | %d | %d |" % (
        first_hits, second_hits, overlap, first_hits - overlap, union_total))
    if total_prose:
        print("\n新条目占散文句：%.2f%%（%d／%d）" % (100.0 * new_entries / total_prose, new_entries, total_prose))
        print("新条目占第一遍命中：%.2f%%（%d／%d）" % (100.0 * new_entries / first_hits, new_entries, first_hits))
        print("涉及句：第一遍 %d 句，第二遍 %d 句，其中新句 %d 句；散文 %d 句。" % (
            len(first_sent), len(second_sent), len(new_sent), total_prose))


if __name__ == "__main__":
    main()
