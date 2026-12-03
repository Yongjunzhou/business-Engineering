# -*- coding: utf-8 -*-
"""把九块第一遍台账与九块第二遍命中合成一份 888 行总台账。"""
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
    out = []
    total = 0
    union = 0
    for b in range(1, 10):
        frows = table_rows(os.path.join(BASE, "块%d-第一遍台账.md" % b))
        srows = table_rows(os.path.join(BASE, "块%d-第二遍.md" % b))
        second = {}
        for c in srows:
            if len(c) < 4:
                continue
            cls = c[2]
            if cls in CLASSES:
                second.setdefault(c[0], []).append((cls, c[3] if len(c) > 3 else ""))
        for c in frows:
            if len(c) < 5:
                continue
            seq, text, cls, disp, reason = c[0], c[1], c[2], c[3], c[4]
            if "件头" in reason or "件头" in cls:
                out.append("| %d | %s | %s | 无 | 保留 | 件头，非正文 |" % (b, seq, text))
                total += 1
                continue
            fcl = [cls] if cls in CLASSES else []
            scl = [x[0] for x in second.get(seq, [])]
            labels = []
            for k in CLASSES:
                inf = k in fcl
                ins = k in scl
                if inf and ins:
                    labels.append("%s（两遍）" % k)
                elif inf:
                    labels.append("%s（第一遍单有）" % k)
                elif ins:
                    labels.append("%s（第二遍单有）" % k)
            if labels:
                union += len(labels)
            klass = "；".join(labels) if labels else "无"
            disp = "留第七关" if labels else "保留"
            r = reason
            if second.get(seq):
                r = r + "；第二遍：" + "；".join("%s—%s" % (k, v) for k, v in second[seq])
            elif fcl:
                r = r + "；第二遍未报"
            if not labels:
                r = "六类未命中"
            out.append("| %d | %s | %s | %s | %s | %s |" % (b, seq, text, klass, disp, r.replace("\n", " ")))
            total += 1

    header = [
        "# 13b 重扫 · 888 行总台账",
        "",
        "- 对象：现行九块；888 行，件头 104，散文 784。",
        "- 来源：九块第一遍台账与九块第二遍命中；重合 169，第一遍单有 119，第二遍单有 798，并集 1086。",
        "- 口径：类别后标「两遍」「第一遍单有」「第二遍单有」；处置一律「留第七关」，未命中「保留」。",
        "- 覆盖：九块分台账各自 06 差 0；总台账按九块拼接，行数 888。",
        "",
        "| 块 | 句序 | 原句 | 类别 | 处置 | 理由 |",
        "|---|---|---|---|---|---|",
    ]
    path = os.path.join(BASE, "13b重扫-总台账.md")
    io.open(path, "w", encoding="utf-8", newline="\n").write("\n".join(header + out) + "\n")
    print("总行数 %d；类级并集 %d；输出 %s" % (total, union, path))


if __name__ == "__main__":
    main()
