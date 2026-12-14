#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""概念覆盖：正文里高频出现、清单未收的候选词，逐条列出。

用法：
    python 46-概念覆盖.py <D-1-3-结果记录-5.1.md> --task-root <任务根>
        [--body 4.4/正文.md] [--min-count 3] [--report]

判据：
    1. 从正文抽二至六字的中文串，出现次数不少于 --min-count。
    2. 清单里任何表的「术语」列收过的词，算已覆盖。
    3. 候选是已收词的子串、或落在常用词表里，跳过。
    4. 其余候选逐条列出；有候选即退出码 1，--report 只报告。

用途：5.1 概念清单的范围闸。候选必须进清单某一类（术语、基础、标签或日常），
或在清单里写明判为日常的理由；不收即失败。
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

HAN_RUN = re.compile(r"[一-鿿]{2,}")
STOP = {
    "一个", "一种", "一些", "一样", "一起", "一直", "一次", "两个", "三个", "四个",
    "这个", "那个", "这些", "那些", "这样", "那样", "这里", "那里", "其中", "其他",
    "不是", "不能", "不得", "不会", "没有", "已经", "可以", "需要", "必须", "应该",
    "因为", "所以", "如果", "但是", "而且", "以及", "或者", "并且", "然后", "因此",
    "由于", "虽然", "然而", "同时", "只是", "还是", "就是", "也是", "都是", "才是",
    "什么", "怎么", "为什么", "怎样", "多少", "多少", "自己", "我们", "他们", "人们",
    "时候", "现在", "以后", "以前", "之后", "之前", "过程", "结果", "原因", "目的",
    "要求", "规定", "做法", "事情", "东西", "工作", "使用", "知道", "看见", "写完",
    "所有", "每个", "任何", "主要", "一般", "直接", "间接", "具体", "整个", "部分",
    "方式", "方法", "情况", "问题", "内容", "地方", "时间", "人员", "进行", "通过",
    "出现", "发生", "属于", "作为", "对于", "关于", "不是", "而是", "不能", "只能",
    "看得", "看不见", "看得到", "说得", "写得", "做得", "拿到", "拿到", "回到",
    "第一", "第二", "第三", "第四", "第五", "一是", "二是", "三是", "四是",
    "上面", "下面", "前面", "后面", "里面", "外面", "中间", "之间", "左右",
    "多次", "几次", "一次", "两次", "三次", "每次", "本次", "上次", "下次",
}


def listed_terms(tables) -> set[str]:
    out = set()
    for t in tables:
        h = t["header"]
        if "术语" in h:
            i = h.index("术语")
            for _, cells in t["rows"]:
                if i < len(cells) and cells[i].strip():
                    out.add(cells[i].strip())
    return out


EDGE = set("的个一是了在把就也都和与或为对从到上下里中之其这那每各本该第两三四五六七八九十多少大小新旧再又还很最更没不有能可要会")
SUFFIX = set("层点件权表查门据单卡项率数号关制器链线面体化对核证本句纹者人组库区段步闸账稿期限额")
MARK = ("核对", "审查", "事件", "门禁", "矩阵", "哈希", "闸门", "回执",
        "证据", "引句", "指纹", "版本", "底本", "回归", "脚本", "钩子",
        "工作项", "任务根", "批次", "会话", "文档", "提交")


def dismissed(tables) -> tuple[set[str], list[str]]:
    """候选判定表：候选 | 判定 | 理由。判定与理由都不许空。"""
    out: set[str] = set()
    bad: list[str] = []
    for t in tables:
        h = t["header"]
        if not all(c in h for c in ("候选", "判定", "理由")):
            continue
        ci, ji, ri = h.index("候选"), h.index("判定"), h.index("理由")
        for _, cells in t["rows"]:
            if ci >= len(cells):
                continue
            w = cells[ci].strip()
            j = cells[ji].strip() if ji < len(cells) else ""
            r = cells[ri].strip() if ri < len(cells) else ""
            if not w:
                continue
            if not j or not r:
                bad.append(w)
            out.add(w)
    return out, bad


def candidates(body: str, min_count: int) -> Counter:
    cnt: Counter = Counter()
    for line in body.splitlines():
        if line.lstrip().startswith(("|", "#", ">")):
            continue
        for run in HAN_RUN.findall(line):
            n = len(run)
            for size in range(2, min(6, n) + 1):
                for i in range(n - size + 1):
                    w = run[i:i + size]
                    if w[0] in EDGE or w[-1] in EDGE:
                        continue
                    if w[-1] not in SUFFIX and not any(m in w for m in MARK):
                        continue
                    cnt[w] += 1
    cnt = Counter({k: v for k, v in cnt.items() if v >= min_count})
    # 取最长：被更长的候选包含且次数相近的，丢掉短串
    out: Counter = Counter()
    for w, n in sorted(cnt.items(), key=lambda x: (-len(x[0]), -x[1])):
        if any(w in longer and longer != w and cnt[longer] >= n * 0.9
               for longer in cnt):
            continue
        out[w] = n
    return out


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--body", default="4.4/正文.md")
    ap.add_argument("--min-count", type=int, default=3)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    d3 = Path(args.d3)
    if not d3.is_file():
        print(f"清单不存在：{d3}")
        return 2
    root = Path(args.task_root)
    body_path = Path(args.body)
    if not body_path.is_absolute():
        body_path = root / body_path
    if not body_path.is_file():
        print(f"正文打不开：{body_path}")
        return 2

    tables = parse_tables(read_text(d3))
    terms = listed_terms(tables)
    skip, bad = dismissed(tables)
    body = read_text(body_path)
    cnt = candidates(body, args.min_count)
    lines = body.splitlines()

    missing = []
    for word, n in cnt.most_common():
        if word in terms or word in skip:
            continue
        if word in STOP:
            continue
        if any(word in t for t in terms):
            continue
        first = next((i for i, l in enumerate(lines, 1) if word in l), 0)
        missing.append((word, n, first))

    print(f"清单收词 {len(terms)} 个；判定表 {len(skip)} 个；正文候选 {len(cnt)} 个；未收 {len(missing)} 个")
    for w in bad:
        print(f"[FAIL] 判定表有行缺判定或理由：{w}")
    if missing:
        print("| 候选 | 次数 | 首现行 |")
        print("|---|---|---|")
        for w, n, ln in missing[:80]:
            print(f"| {w} | {n} | {ln} |")
    if bad:
        return 0 if args.report else 1
    return 0 if args.report or not missing else 1


if __name__ == "__main__":
    sys.exit(main())
