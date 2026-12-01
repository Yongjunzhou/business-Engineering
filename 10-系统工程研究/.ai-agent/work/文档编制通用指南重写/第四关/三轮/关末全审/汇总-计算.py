# -*- coding: utf-8 -*-
"""关末全审汇总计算：只读文件，输出 14b 汇总表与计时台账行。"""
import hashlib
import os
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))

# 件名, 受审文件名, 发现, 退回, 补正, 判留, 转裁定, 硬伤, 代理时长毫秒, 评审记录文件名
ITEMS = [
    ("0 关内清单", "0-关内清单.md", 25, 1, 18, 4, 2, 1, 918045, "0-关内清单-评审记录.md"),
    ("1b 底本核对表", "1b-底本核对表.md", 18, 1, 16, 1, 0, 1, 961894, "1b-评审记录.md"),
    ("2b 现状量测表", "2b-现状量测表.md", 11, 0, 9, 2, 0, 0, 651977, "2b-评审记录.md"),
    ("3b 结构件改动表", "3b-结构件改动表.md", 15, 2, 12, 0, 1, 2, 783912, "3b-评审记录.md"),
    ("4b 取舍裁定表", "4b-取舍裁定表.md", 16, 4, 11, 0, 1, 4, 686769, "4b-评审记录.md"),
    ("5b 附录归组表", "5b-附录归组表.md", 16, 3, 11, 2, 0, 3, 591846, "5b-评审记录.md"),
    ("6-1b 正文（第1章）", "6-1b-正文-章1-重写.md", 22, 4, 15, 1, 2, 4, 552960, "6-1b-评审记录.md"),
    ("6-2b 正文（第2章）", "6-2b-正文.md", 25, 3, 17, 1, 4, 3, 852039, "6-2b-评审记录.md"),
    ("6-3b 正文（第3章）", "6-3b-正文.md", 16, 1, 13, 1, 1, 1, 587172, "6-3b-评审记录.md"),
    ("6-4b 正文（第4章）", "6-4b-正文.md", 19, 2, 14, 1, 2, 2, 513317, "6-4b-评审记录.md"),
    ("6-5b 正文（第5章）", "6-5b-正文-块5.md", 9, 1, 8, 0, 0, 1, 606802, "6-5b-评审记录.md"),
    ("6-6b 正文（第6章）", "6-6b-正文-块6.md", 10, 1, 8, 1, 0, 1, 622636, "6-6b-评审记录.md"),
    ("6-7b 正文（第7章）", "6-7b-正文-块7.md", 10, 1, 8, 0, 1, 1, 600548, "6-7b-评审记录.md"),
    ("6-8b 正文（第8章）", "6-8b-正文-块8.md", 13, 0, 7, 5, 1, 0, 699363, "6-8b-评审记录.md"),
    ("6-9b 正文（第9章与附录）", "6-9b-正文-块9.md", 13, 1, 9, 3, 0, 1, 750287, "6-9b-评审记录.md"),
    ("7b 重复清单", "7b-重复清单.md", 16, 1, 14, 0, 1, 1, 536035, "7b-评审记录.md"),
    ("8b 冗余清理记录", "8b-冗余清理记录.md", 11, 2, 7, 1, 1, 2, 511403, "8b-评审记录.md"),
    ("9b 对话改写不适用登记", "9b-对话改写不适用登记.md", 9, 0, 7, 2, 0, 0, 481462, "9b-评审记录.md"),
    ("10b 比喻处置落表", "10b-比喻处置落表.md", 13, 1, 11, 0, 1, 1, 577136, "10b-评审记录.md"),
    ("11b 一致性核对表", "11b-一致性核对表.md", 18, 0, 15, 1, 2, 0, 667610, "11b-评审记录.md"),
    ("12b 复算表与承重句表回填", "12b-复算表与承重句表回填.md", 19, 4, 14, 0, 1, 4, 670433, "12b-评审记录.md"),
    ("13b 文风扫描记录", "13b-文风扫描记录.md", 15, 3, 9, 2, 1, 3, 704968, "13b-评审记录.md"),
    ("14b 展示件清单与关口记录", "14b-展示件清单与关口记录.md", 15, 1, 12, 0, 2, 1, 572994, "14b-评审记录.md"),
]

CROSS = ("跨件核对", 30, 5, 20, 1, 4, 5, 522961, "跨件核对-评审记录.md")


def fp(path):
    data = open(path, "rb").read()
    return hashlib.md5(data).hexdigest()[:8], hashlib.sha256(data).hexdigest()[:8]


def mtime(path):
    return datetime.fromtimestamp(os.path.getmtime(path))


def fmt(dt):
    return dt.strftime("%H:%M:%S")


def dur(ms):
    s = round(ms / 1000)
    return "%d 分 %d 秒" % (s // 60, s % 60) if s >= 60 else "%d 秒" % s


def main():
    work = BASE
    root = os.path.abspath(os.path.join(work, ".."))
    print("## 汇总表")
    print("| 序号 | 件名 | 指纹（MD5／SHA-256） | 发现 | 退回 | 补正 | 判留 | 转裁定 | 硬伤 | 结论 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    totals = [0] * 6
    for i, (name, fname, n, t, b, k, z, h, ms, rec) in enumerate(ITEMS, 1):
        md5, sha = fp(os.path.join(root, fname))
        totals = [totals[0] + n, totals[1] + t, totals[2] + b, totals[3] + k, totals[4] + z, totals[5] + h]
        print("| %d | %s | %s／%s | %d | %d | %d | %d | %d | %d | %s |" % (
            i, name, md5, sha, n, t, b, k, z, h,
            "未闭合" if t else ("有补正" if b else "通过")))
    _, n, t, b, k, z, h, ms, rec = CROSS
    print("| 跨件 | 跨件核对 | — | %d | %d | %d | %d | %d | %d | 未通过 |" % (n, t, b, k, z, h))
    totals = [totals[0] + n, totals[1] + t, totals[2] + b, totals[3] + k, totals[4] + z, totals[5] + h]
    print("| 合计 | — | — | %d | %d | %d | %d | %d | %d | — |" % tuple(totals))

    print()
    print("## 计时台账行")
    print("| 序号 | 日期 | 对象 | 工序 | 开始时间 | 结束时间 | 时长 | 闭合凭据 | 备注 |")
    print("|---|---|---|---|---|---|---|---|---|")
    row = 84
    for name, fname, n, t, b, k, z, h, ms, rec in ITEMS:
        prefix = name.split()[0]
        exec_name = "0-关内清单-执行单.md" if prefix == "0" else prefix + "-执行单.md"
        exec_path = os.path.join(work, exec_name)
        rec_path = os.path.join(work, rec)
        if name == "10b 比喻处置落表":
            end = mtime(rec_path)
            start = end - timedelta(milliseconds=ms)
            print("| %d | 2026-12-01 | %s | 关末审查 | %s | %s | %s | %s | 关末全审；退回 %d、补正 %d、判留 %d、转裁定 %d；硬伤 %d |" % (
                row, name, fmt(start), fmt(end), dur(ms), rec, t, b, k, z, h))
            row += 1
            cend = mtime(exec_path)
            cstart = cend - timedelta(milliseconds=10282)
            print("| %d | 2026-12-01 | %s | 关末审查（补正复核） | %s | %s | %s | %s | F1 改记；硬伤 1 |" % (
                row, name, fmt(cstart), fmt(cend), dur(10282), "10b-执行单.md"))
            row += 1
        else:
            end = max(mtime(exec_path), mtime(rec_path))
            start = end - timedelta(milliseconds=ms)
            print("| %d | 2026-12-01 | %s | 关末审查 | %s | %s | %s | %s | 关末全审；退回 %d、补正 %d、判留 %d、转裁定 %d；硬伤 %d |" % (
                row, name, fmt(start), fmt(end), dur(ms), rec, t, b, k, z, h))
            row += 1
    _, n, t, b, k, z, h, ms, rec = CROSS
    rec_path = os.path.join(work, rec)
    end = mtime(rec_path)
    start = end - timedelta(milliseconds=ms)
    print("| %d | 2026-12-01 | 跨件核对 | 跨件核对 | %s | %s | %s | %s | 五样均不通过；退回 %d、补正 %d、判留 %d、转裁定 %d；硬伤 %d |" % (
        row, fmt(start), fmt(end), dur(ms), rec, t, b, k, z, h))


if __name__ == "__main__":
    main()
