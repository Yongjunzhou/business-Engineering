#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""形式扫描引擎：标题、扫描覆盖、停点、文风量尺、单字、对偶、列名、元信息、目的、主线、单字扫描、概念覆盖、数字名候选、命名核对。

命令入口为 01-工作脚本/05-现行命令/07-形式扫描.py；
本模块由命令分发按 03-判据参数/11-命令映射/01-命令映射.json 调入。
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402
from 核查共用 import cells_plain, han_count  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count as han  # noqa: E402

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

HAN_标题 = re.compile(r'[\u4e00-\u9fff]')
RE_H = re.compile(r'^(#{1,6})\s+(.*?)\s*$')
RE_NUM = re.compile(r'^(\d+(?:\.\d+)*)[\s\u3000]+(.*)$')
RE_CH = re.compile(r'^第\s*\d+\s*章[\s\u3000]*(.*)$')
RE_DOCNUM = re.compile(r'^(\d+)\s*(?:·|[-—])\s*(.*)$')
RE_TAB = re.compile(r'^\s*(?:\*\*)?表([0-9A-Z]+)-(\d+)：\s*(.+?)(?:\*\*)?\s*$')

FOURQ = ('是什么', '不是什么', '怎么用', '怎么做成')
QNAME = ('从哪来', '从哪儿来', '往哪去', '记什么', '怎么做')
PRON = ('它', '这', '那', '此')
TEMPLATE = ('误解现场', '本章要回答什么', '本章的骨架', '认知反转', '小结', '附录')
NUMWORD = re.compile(r'几[个类条件样处种道项步次条群]|哪几|[两三四五六七八九十][个类条件样处种道项步次关词层域态级组站条]')
STOPCH = re.compile(r'[走得了的地]')
EMPTY = ('取值', '一览', '说明')

ORDER = ('四问名', '问名扩展', '阿拉伯数字', '顿号并列', '问号', '指代', '超十五字',
         '带「的」', '撞上级', '形近复述', '首句复现', '汉字数字义',
         '表题带数', '表题空话', '表题超十五字', '表题带「的」')
# 「的」这一条出自《文风优化规则集》v1.1 题面六条新规，语料多成于该条之前；
# 报出来供清账，不作门槛，所以单列另报、不计入退出码。
REPORT_ONLY = ('带「的」', '表题带「的」')
HARD = tuple(k for k in ORDER if k not in REPORT_ONLY)


def clean(s):
    """去掉不算数的字样：版本号（版本号不算数字）、作为词素的「目的」「的确」。"""
    s = re.sub(r'（?\bv\d+(?:\.\d+)*\b）?', '', s)
    return re.sub(r'目的|的确', '', s)


def split_title(raw, level):
    """返回 (题面, 编号分段表)；章题与文档题名无分段。"""
    m = RE_CH.match(raw)
    if m:
        return m.group(1).strip(), None
    if level == 1:
        m = RE_DOCNUM.match(raw)
        if m:
            return m.group(2).strip(), None
    m = RE_NUM.match(raw)
    if m:
        return m.group(2).strip(), [int(x) for x in m.group(1).split('.')]
    return raw.strip(), None


def first_prose(lines, start):
    for j in range(start + 1, min(start + 13, len(lines))):
        t = lines[j].strip()
        if not t or t.startswith('#') or t.startswith('|') or t.startswith('>'):
            continue
        if t.startswith('```') or t.startswith('---') or t.startswith('**表'):
            continue
        return t
    return ''


def detect_mode(heads):
    one = two = 0
    for h in heads:
        if h['level'] != 2:
            continue
        m = RE_NUM.match(h['raw'])
        if not m:
            continue
        if '.' not in m.group(1):
            one += 1
        elif m.group(1).count('.') == 1:
            two += 1
    return 'book' if two > one else 'doc'


def layer_of(level, parts, mode):
    if level == 1:
        return 'chapter'
    if parts is None:
        return 'section' if level >= 3 else 'block'
    n = len(parts)
    if mode == 'book':
        if n <= 2:
            return 'block'
        return 'section' if n == 3 else 'subsection'
    if n == 1:
        return 'block'
    return 'section' if n == 2 else 'subsection'


def parents_of(heads, idx):
    """上级题面的候选：上一级题面；带「：」的取冒号后那一句（书稿章题副题）。"""
    cur = heads[idx]
    for j in range(idx - 1, -1, -1):
        if heads[j]['level'] < cur['level']:
            text = heads[j]['text']
            if '：' in text:
                sub = text.split('：', 1)[1].strip()
                if sub:
                    return [sub], heads[j]['layer']
            return ([text], heads[j]['layer']) if text else ([], heads[j]['layer'])
    return [], ''


def longest_common(a, b):
    best = 0
    for i in range(len(a)):
        for j in range(i + best + 1, len(a) + 1):
            if a[i:j] in b:
                best = j - i
    return best


def scan_file(path, forced=None):
    lines = open(path, encoding='utf-8').read().split('\n')
    heads = []
    for i, line in enumerate(lines):
        m = RE_H.match(line)
        if not m:
            continue
        heads.append({'line': i + 1, 'level': len(m.group(1)), 'raw': m.group(2)})
    mode = forced or detect_mode(heads)

    rows = {k: [] for k in ORDER}
    counts = {'chapter': 0, 'block': 0, 'section': 0, 'subsection': 0}

    for idx, h in enumerate(heads):
        title, parts = split_title(h['raw'], h['level'])
        layer = layer_of(h['level'], parts, mode)
        h['text'], h['parts'], h['layer'] = title, parts, layer
        if mode == 'book' and parts is None and layer in ('block', 'section'):
            continue
        counts[layer] += 1
        if mode == 'book' and title in TEMPLATE and layer in ('block', 'section'):
            continue
        no = '' if parts is None else '.'.join(str(x) for x in parts)
        flat = clean(title)
        base = {'line': h['line'], 'layer': layer, 'no': no, 'title': title}

        def flag(key, note='', **extra):
            row = dict(base)
            row['note'] = note
            row.update(extra)
            rows[key].append(row)

        if layer == 'block' and title.rstrip('。').endswith(FOURQ):
            flag('四问名')
        if layer == 'block' and title.rstrip('。').endswith(QNAME):
            flag('问名扩展')
        if re.search(r'[0-9]', flat):
            flag('阿拉伯数字')
        if title.count('、') >= 2:
            flag('顿号并列')
        if '？' in title or '?' in title:
            flag('问号')
        for p in PRON:
            if p in title:
                flag('指代', '←「%s」' % p)
                break
        if han(title) > 15:
            flag('超十五字')
        if '的' in flat:
            flag('带「的」')
        nm = NUMWORD.search(title)
        if nm:
            flag('汉字数字义', '←「%s」' % nm.group(0))

        if layer != 'chapter' and mode == 'book':
            parents, pl = parents_of(heads, idx)
            for p in parents:
                if p in ('附录', '前言', '后记', '目录', '参考文献') and title.startswith(p):
                    break
                hit = p in title or (title in p and len(title) >= 4)
                if hit:
                    flag('撞上级', '←上级「%s」' % p, parent=pl)
                    break
                if longest_common(STOPCH.sub('', title), STOPCH.sub('', p)) >= 5:
                    flag('形近复述', '←上级「%s」' % p, parent=pl)
                    break

        first = first_prose(lines, h['line'] - 1)
        core = title.rstrip('。')
        if core and first and (first.startswith(core) or core in first[:len(core) + 6]):
            flag('首句复现', '←首句「%s…」' % first[:28])

    tabs = 0
    for i, line in enumerate(lines):
        m = RE_TAB.match(line)
        if not m:
            continue
        tabs += 1
        cap = m.group(3).strip()
        flat = clean(cap)
        base = {'line': i + 1, 'layer': 'table', 'no': '表%s-%s' % (m.group(1), m.group(2)), 'title': cap}

        def flag(key, note=''):
            row = dict(base)
            row['note'] = note
            rows[key].append(row)

        if re.search(r'[0-9]', flat):
            flag('表题带数')
        # 空话：整条题只剩「取值」「一览」「说明」这类词才报；题里有实词的不算
        rest = cap
        for w in EMPTY:
            rest = rest.replace(w, '')
        if len(re.sub(r'[、，与和的\s]', '', rest)) < 2:
            flag('表题空话', '←全由空话组成')
        if han(cap) > 15:
            flag('表题超十五字')
        if '的' in flat:
            flag('表题带「的」')

    total = sum(len(rows[k]) for k in HARD)
    return mode, counts, tabs, rows, total


def label(r):
    return 'L%d %s %s（%d字）' % (r['line'], r['no'], r['title'], han(r['title']))


def _main_标题形式(argv) -> int:
    args = [a for a in argv if not a.startswith('--')]
    forced = 'book' if '--book' in argv else ('doc' if '--doc' in argv else None)
    want_json = '--json' in argv
    want_de = '--de' in argv
    if not args:
        print(__doc__)
        return 2

    files = []
    for a in args:
        if os.path.isdir(a):
            files += sorted(glob.glob(os.path.join(a, '*.md')))
        elif os.path.exists(a):
            files.append(a)
        else:
            print('找不到：%s' % a, file=sys.stderr)
            return 2

    bad = 0
    rep_bad = 0
    dump = []
    for path in files:
        mode, counts, tabs, rows, total = scan_file(path, forced)
        bad += total
        if want_json:
            dump.append({'file': os.path.basename(path), 'mode': mode, 'counts': counts,
                         'tables': tabs, 'rows': rows})
            continue
        print('=' * 74)
        print('%s（%s式）　章题 %d｜块题 %d｜节题 %d｜子节 %d｜表题 %d' % (
            os.path.basename(path), '书稿' if mode == 'book' else '文档',
            counts['chapter'], counts['block'], counts['section'], counts['subsection'], tabs))
        print('【按病种】' + '　'.join('%s %d' % (k, len(rows[k])) for k in HARD))
        for k in HARD:
            if not rows[k]:
                continue
            print('—— %s（%d）——' % (k, len(rows[k])))
            for r in rows[k]:
                note = ('  ' + r['note']) if r['note'] else ''
                print('   %s%s' % (label(r), note))
        rep = sum(len(rows[k]) for k in REPORT_ONLY)
        rep_bad += rep
        print('【另报·不计入】' + '　'.join('%s %d' % (k, len(rows[k])) for k in REPORT_ONLY) +
              '　（题面禁「的」出自规则 v1.1，语料多早于该条，先报清账、不作门槛）')
        if want_de:
            for k in REPORT_ONLY:
                if not rows[k]:
                    continue
                print('—— %s（%d）——' % (k, len(rows[k])))
                for r in rows[k]:
                    print('   ' + label(r))

    if want_json:
        print(json.dumps(dump, ensure_ascii=False, indent=1))
    else:
        print('\n合计命中 %d 条；另报 %d 条不计入。零命中退出码 0，有命中 1。' % (bad, rep_bad))
    return 0 if bad == 0 else 1





CJK = re.compile(r'[一-鿿]')
SENT_END = re.compile(r'(?<=[。！？!?])')


def prose_sentences(path):
    out = []
    in_code = False
    for raw in io.open(path, encoding='utf-8'):
        line = raw.rstrip('\n')
        if line.strip().startswith('```'):
            in_code = not in_code
            continue
        if in_code:
            continue
        s = line.strip()
        if not s:
            continue
        if s.startswith('#') or s.startswith('|') or s.startswith('>') or s.startswith('---'):
            continue
        s = re.sub(r'^\s*(?:[-*+]|\d+[.、])\s+', '', s)
        for part in SENT_END.split(s):
            part = part.strip()
            if part and CJK.search(part):
                out.append(part)
    return out


def ledger_rows(path):
    rows = []
    for raw in io.open(path, encoding='utf-8'):
        s = raw.strip()
        m = re.match(r'^\|\s*(\d+)\s*\|', s)
        if m:
            rows.append(m.group(1))
            continue
        m = re.match(r'^\s*(\d+)[.、]\s+', s)
        if m:
            rows.append(m.group(1))
    return rows


def _main_扫描覆盖(argv) -> int:
    ap = argparse.ArgumentParser(description='正文散文句数与扫描单行数对账')
    ap.add_argument('body')
    ap.add_argument('ledger', nargs='?')
    ap.add_argument('--emit', action='store_true', help='按正文生成扫描单骨架')
    a = ap.parse_args(argv)

    sents = prose_sentences(a.body)

    if a.emit:
        print('| 句序 | 原句 | 类别 | 处置 | 理由 |')
        print('|---|---|---|---|---|')
        for i, s in enumerate(sents, 1):
            print('| %d | %s |  |  |  |' % (i, s))
        print('正文散文句 %d 句' % len(sents), file=sys.stderr)
        return 0

    if not a.ledger:
        print('需要扫描单路径；只生成骨架用 --emit', file=sys.stderr)
        return 2

    rows = ledger_rows(a.ledger)
    diff = len(sents) - len(rows)
    print('正文散文句 %d｜扫描单行 %d｜差 %d' % (len(sents), len(rows), diff))
    if diff != 0:
        print('缺口：扫描单行数与正文散文句数不等，扫描未做。', file=sys.stderr)
        return 1
    return 0





ROOT = Path(__file__).resolve().parents[4]

MUST_ZERO = [
    "00-文档编制工具/00-指南手册/01-文档编制路由说明.md",
    "00-文档编制工具/00-指南手册/04-分层与调用接口.md",
    "00-文档编制工具/00-指南手册/11-通用研究报告编制手册.md",
    "00-文档编制工具/00-指南手册/12-产品数据规范编制手册.md",
    "00-文档编制工具/00-指南手册/13-产品数据范例编制手册.md",
    "00-文档编制工具/00-指南手册/14-方法与概念解析编制手册.md",
    "00-文档编制工具/00-指南手册/15-问题与方案报告编制手册.md",
    "00-文档编制工具/00-指南手册/51-通用书稿逐章编制手册.md",
    "00-文档编制工具/00-指南手册/52-架构师书稿逐章编制手册.md",
    "00-文档编制工具/00-指南手册/README.md",
    "00-文档编制工具/02-规则集合/01-文风优化.md",
    "00-文档编制工具/02-规则集合/02-架构清单.md",
    "00-文档编制工具/02-规则集合/03-代理审查.md",
]

SEAL_ONLY = [
    "CLAUDE.md",
    "10-系统工程研究/CLAUDE.md",
    ".claude/skills/doc-authoring/SKILL.md",
    ".claude/skills/next-chapter/SKILL.md",
    "10-系统工程研究/claude-memory/MEMORY.md",
    "10-系统工程研究/claude-memory/feedback-步内不停不逐步请示.md",
]

PATTERNS = [
    r"停点",
    r"一阶一停",
    r"一关一停",
    r"每步两停",
    r"一步两停",
    r"一条一停",
    r"各停一次",
    r"停两次",
    r"停顿位置",
    r"交完即停",
    r"交齐，停",
    r"停：这一阶",
    r"停点总表",
    r"每阶一停",
    r"每阶.*停",
]

# 指针、否定与描述性提法不按违规算；等级与停点不得列入，避免掩盖重复表。
ALLOW_ANY = [
    r"不是停点",
    r"不是过程停点",
    r"不设停点",
    r"不另立停点",
    r"表4-1",
    r"表4-3",
    r"表4-4",
    r"表5-4",
    r"5\.11\.4",
    r"4\.2",
    r"4\.3",
    r"4\.4",
    r"不设中间停点",
    r"中间停点数",
    r"停点判定",
    r"停点与授权",
    r"停点清单",
    r"停点正本",
    r"停点规则",
    r"越权定义停点",
    r"停点按",
    r"停点照",
    r"停点回",
    r"停点见",
    r"判停点",
    r"停点增减",
    r"停点处",
    r"停点前",
    r"停点展示",
    r"试读、停点",
    r"关口停点",
    r"中间停点",
]

ALLOW_SEAL = [
    r"表4-1",
    r"不设停点",
    r"不是停点",
    r"不是过程停点",
    r"停点正本",
]


def check_file_停点(path: Path, allow: list[str]) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    if not path.exists():
        return [(0, f"文件不存在：{path}")]
    text = path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), start=1):
        # 记忆索引只查当前索引行；其下的历史记录是档案，不是现行规则。
        if path.name == "MEMORY.md" and not line.startswith("- ["):
            continue
        if not any(re.search(p, line) for p in PATTERNS):
            continue
        if any(re.search(a, line) for a in allow):
            continue
        hits.append((lineno, line.strip()))
    return hits


def _main_停点形式() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="只报告，有命中也不退出 1")
    args = parser.parse_args()

    violations: list[tuple[str, int, str]] = []
    for rel in MUST_ZERO:
        for lineno, line in check_file_停点(ROOT / rel, ALLOW_ANY):
            violations.append((rel, lineno, line))
    for rel in SEAL_ONLY:
        for lineno, line in check_file_停点(ROOT / rel, ALLOW_SEAL):
            violations.append((rel, lineno, line))

    if not violations:
        print("停点正本形式关：0 处命中。")
        return 0

    for rel, lineno, line in violations:
        print(f"{rel}:{lineno}: {line}")
    print(f"停点正本形式关：{len(violations)} 处命中。")
    return 0 if args.report else 1





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count as han  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HAN = re.compile(r"[\u4e00-\u9fff]")
SENT = re.compile(r"[。！？]")
META = ["一句：", "本轮", "★", "必须点破", "这就", "只说一点", "先立一句", "一句话说透"]

# 判据：段只守 200 硬线，段中位与短段占比不设线（2026-11-25 用户裁：「每段不超过 200 就 ok 了，
# 不需要设定段中位」「也不需要报」）；句中位 ≤24、加粗 ≤6、破折号 ≤10‰ 取《文风优化规则集》§9 表9-1；
# 段 >150 只记数；段的一意判据见《文风优化规则集》第 5 章。
L_SENT_MED, L_BOLD = 24, 6.0
L_PARA_HARD, L_DASH = 200, 10.0


def prose_lines(text):
    """返回 [(行号, 段落文本)]，只含散文段。"""
    out, fence, in_record, record_level = [], False, False, 0
    for i, raw in enumerate(text.split("\n"), 1):
        s = raw.strip()
        if s.startswith("```"):
            fence = not fence
            continue
        if fence or not s:
            continue
        if s.startswith("#"):
            # 节级豁免：「修订记录」一节整节不量（含它下面各小节），到下一个同级或更高级标题为止。
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                level, title = len(m.group(1)), m.group(2)
                if "修订记录" in title:
                    record_level = level
                    in_record = True
                elif in_record and level <= record_level:
                    in_record, record_level = False, 0
            continue
        if in_record:
            continue
        if s.startswith("|") or s.startswith(">"):
            continue
        if re.match(r"^([-*+]|\d+[.)])\s", s):
            continue
        if re.match(r"^\*\*[^*]{1,12}\*\*：", s):      # 章前件：**…**：标签行
            continue
        if re.match(r"^\*\*表\d+-\d+：", s):          # 表题：**表7-1：…**，不是散文段
            continue
        if (s.startswith("**版本**：") or s.startswith("版本：")
                or re.match(r"^v\d+\.\d+（", s) or s.startswith("更早的版本段移出")
                or re.match(r"^\*\*v\d+\.\d+", s)):
            continue
        out.append((i, s))
    return out


def brackets(s):
    """返回 (括号对数, 嵌套括号数, 括号内含句读的对数)。"""
    pairs = nest = inner_punct = 0
    depth = 0
    buf = []
    for ch in s:
        if ch in "（(":
            depth += 1
            if depth > 1:
                nest += 1
            if depth == 1:
                buf = []
            pairs += 1 if depth == 1 else 0
        elif ch in "）)":
            if depth == 1 and any(c in "。，；！？" for c in buf):
                inner_punct += 1
            depth = max(0, depth - 1)
        elif depth >= 1:
            buf.append(ch)
    return pairs, nest, inner_punct


def dash_count(s):
    n = s.count("——")
    return n + (s.replace("——", "").count("—"))


def measure(path):
    text = open(path, encoding="utf-8").read()
    lines = prose_lines(text)
    paras = [(ln, han(s)) for ln, s in lines]
    total = sum(h for _, h in paras)
    if not paras or total == 0:
        return None
    sents = []
    dash = bold = pair = nest = inp = meta = 0
    long_paras = []
    for ln, s in lines:
        for piece in SENT.split(s):
            h = han(piece)
            if h:
                sents.append((ln, h))
        dash += dash_count(s)
        bold += s.count("**") // 2
        p, n, ip = brackets(s)
        pair += p
        nest += n
        inp += ip
        for w in META:
            meta += s.count(w)
        long_paras.append((ln, han(s), s))
    sents_sorted = sorted(h for _, h in sents)
    med = lambda a: a[len(a) // 2] if len(a) % 2 else (a[len(a) // 2 - 1] + a[len(a) // 2]) / 2
    return {
        "path": path,
        "paras": len(paras),
        "total": total,
        "s_med": med(sents_sorted) if sents_sorted else 0,
        "sents": len(sents),
        "s_max": max(sents_sorted) if sents_sorted else 0,
        "dash": dash,
        "dash_permille": round(dash * 1000 / total, 1),
        "bold": bold,
        "bold_per_k": round(bold * 1000 / total, 1),
        "p_over200": sum(1 for _, h in paras if h > L_PARA_HARD),
        "pair": pair,
        "nest": nest,
        "inner_punct": inp,
        "meta": meta,
        "top": sorted(long_paras, key=lambda x: -x[1])[:8],
    }


def _main_文风量尺(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    for path in argv:
        r = measure(path)
        if r is None:
            print("空文件或无散文段：%s" % path)
            continue
        name = path.replace("\\", "/").split("/")[-1]
        print("=" * 78)
        print("%s　散文 %d 段・汉字 %d・句 %d" % (name, r["paras"], r["total"], r["sents"]))
        rows = [
            ("句中位", r["s_med"], L_SENT_MED, r["s_med"] <= L_SENT_MED),
            ("最长句", r["s_max"], "-", True),
            ("破折号‰", r["dash_permille"], L_DASH, r["dash_permille"] <= L_DASH),
            ("加粗块/千字", r["bold_per_k"], L_BOLD, r["bold_per_k"] <= L_BOLD),
            ("段 >200", r["p_over200"], 0, r["p_over200"] == 0),
            ("括号对", r["pair"], "-", True),
            ("嵌套括号", r["nest"], 0, r["nest"] == 0),
            ("括号装内容", r["inner_punct"], 0, r["inner_punct"] == 0),
            ("元话语命中", r["meta"], 0, r["meta"] == 0),
        ]
        for k, v, line, ok in rows:
            mark = "" if ok else "  <== 破线"
            print("  %-14s %-8s 线 %-6s%s" % (k, v, line, mark))
            if not ok:
                bad += 1
        print("  最长的几段：")
        for ln, h, s in r["top"]:
            head = s if len(s) <= 42 else s[:42] + "…"
            print("    L%-5d %4d 字  %s" % (ln, h, head))
    print("=" * 78)
    print("红线：段长 200 硬线・句中位 24・加粗 6・破折号 10‰。段落长度只此一条，其余段长读数不报不判（《文风优化规则集》第 5 章）。")
    return 0 if bad == 0 else 1





NOUN = {'号': '编号', '件': '文档', '格': '数据项', '册': '规范', '栏': '字段', '卡': '48 号卡', '名': '名称'}
VERB = {'取': '取用', '写': '写出', '看': '查看', '改': '改动', '记': '记录', '标': '标注',
        '挂': '挂上', '判': '判定', '核': '核对', '拆': '拆开', '列': '列出', '画': '画出',
        '填': '填进', '查': '查得'}
KEEP_N = set('合资严规表价品性独人蛇风')   # 合格 资格 格式 …
KEEP_V = set()                               # 前后连汉字即词素，已由邻字判掉
# 单字站着的样子：卡上、栏与、名的、读的。后面那个字是虚词或方位词，就不算复合词。
# 名词把方位词算进来（卡上、栏里）；动词不算，否则挂上、判过、写到会被误报（2026-11-28 用户指「栏与不成立判定照卡写」）。
NOUN_AFTER = set('的了与和及是不都上里中前后这那')
VERB_AFTER = set('的了与和及是不都这那')
PREV_FUNC = set('的了与和及是把被由对为从按照向于将并之其各每这那')
MEASURE = '列行条份项处种位页章节约次件张个'

def cjk_单字形式(c):
    return bool(re.match(r'[\u4e00-\u9fff]', c or ''))

def scan_单字形式(path):
    hits = []
    for i, l in enumerate(io.open(path, encoding='utf-8'), 1):
        for m in re.finditer('[%s]' % ''.join(list(NOUN) + list(VERB)), l):
            a, b = m.start(), m.end()
            ch = l[a]
            prev = l[a-1] if a else ''
            nxt = l[b] if b < len(l) else ''
            after = NOUN_AFTER if ch in NOUN else VERB_AFTER
            if (cjk_单字形式(prev) and prev not in PREV_FUNC) or (cjk_单字形式(nxt) and nxt not in after):
                continue
            if prev in '0123456789一二三四五六七八九十百千两几这那每各半多' and ch in MEASURE:
                continue
            if ch in NOUN and (prev in KEEP_N or nxt in '式局外子言码段'):
                continue
            if ch == '号' and (prev.isdigit() or prev in 'N n ' or (prev == ' ' and a > 1 and l[a-2].isdigit())):
                continue  # 文档号：48 号 · 24 号，属名不属字段
            fix = NOUN.get(ch) or VERB.get(ch)
            hits.append((i, ch, fix, l.strip()[:40]))
    return hits


def _main_单字形式(argv) -> int:
    if not argv:
        print(__doc__); return 2
    bad = 0
    for p in argv:
        hits = scan_单字形式(p)
        print('=' * 70)
        nn = [h for h in hits if h[1] in NOUN]
        vv = [h for h in hits if h[1] in VERB]
        print('%s　名词 %d 处、动词 %d 处' % (p.replace('\\', '/').split('/')[-1], len(nn), len(vv)))
        for title, group in (('单字的名词', nn), ('单字的动词', vv)):
            if not group:
                continue
            print('  —— %s' % title)
            for i, ch, fix, ctx in group:
                print('  L%-5d %s → %s   %s' % (i, ch, fix, ctx))
        bad += len(hits)
    return 0 if bad == 0 else 1




sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count as han  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HAN_对偶 = re.compile(r"[\u4e00-\u9fff]")
SENT_SPLIT = re.compile(r"[。！？；]")

# R1 数量叠压（叠字复用如「一条一条」不算，那是正常说法）
R1 = re.compile(r"一(行|条|格|项|句|户|处|人|栏)一(个|条|样|件|号|岗|事)")

# R2 写 A 不写 B 型
R2 = re.compile(r"(写|按|记|列|判|取|给)[^，。；]{0,6}不(写|按|记|列|判|取|给)")

# R4 短句对举：段内逗号分句，后句以不/只/各/均起头
R4_HEAD = ("不", "只", "各", "均", "都")

# R6 索引句：冒号后以顿号并列三个以上去处，每一段都带「的」、都不带动作字
# 动作字只取常用的一批：名词里的「列」「分」「成」这类不算，免得把「来源」列读成动词
ACTION = set("把写填拿取记判给送交收用查存改删挂立核数做落抄搬换")
COLON = re.compile(r"[:：]")


def r6_hit(sent):
    m = COLON.search(sent)
    if not m:
        return None
    tail = sent[m.end():]
    parts = [x.strip() for x in tail.split("、") if x.strip()]
    if len(parts) < 3:
        return None
    for x in parts:
        if "的" not in x:
            return None
        if any(ch in ACTION for ch in x):
            return None
    return "、".join(parts[:3]) + "…"


# R5 压缩语词表（随判例库维护；命中即报，是否改由人判）
# 不收「占号不占行」：那是规程 4.5 定死的术语，不许改字，命中不算缺陷。
R5_WORDS = [
    "多对多", "那一半", "认者", "落成", "按号引", "按节对数", "写指针",
    "必列", "逐处", "各归其位", "至此", "据此", "回填表",
]

# R7 段首报数：段的第一句以「数词＋处・件・样・项・条」收尾
R7 = re.compile(r"[一二三四五六七八九十两]+(处|件|样|项|条)$")

VERBS = set("写记列编填取判落给算读改删并挂定立核数存归走做用带指抄搬换拆合连分标检退补加减留保压含收叫称成有在到从进出上下动排变整除")


def cjk_only(s):
    return "".join(HAN_对偶.findall(s))


def prose_lines_对偶(text):
    """与 22-文风量尺.py 同口径：只取散文行。"""
    out, fence, in_record, record_level = [], False, False, 0
    for i, raw in enumerate(text.split("\n"), 1):
        s = raw.strip()
        if s.startswith("```"):
            fence = not fence
            continue
        if fence or not s:
            continue
        if s.startswith("#"):
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                level, title = len(m.group(1)), m.group(2)
                if "修订记录" in title or "版本记录" in title:
                    record_level, in_record = level, True
                elif in_record and level <= record_level:
                    in_record, record_level = False, 0
            continue
        if in_record or s.startswith("|") or s.startswith(">"):
            continue
        if re.match(r"^([-*+]|\d+[.)])\s", s):
            continue
        if re.match(r"^\*\*[^*]{1,12}\*\*：", s):
            continue
        if re.match(r"^\*\*表\d+-\d+：", s):
            continue
        if (s.startswith("**版本**：") or s.startswith("版本：")
                or re.match(r"^v\d+\.\d+（", s) or s.startswith("更早的版本段移出")
                or re.match(r"^\*\*v\d+\.\d+", s)):
            continue
        out.append((i, s))
    return out


def clauses(s):
    """只按逗号切。顿号是并列项的分隔，切开会把「文档9、文档12」误读成两个分句。"""
    return [c.strip() for c in s.split("，") if c.strip()]


def scan_line(ln, s):
    hits = []
    sents = [x.strip() for x in SENT_SPLIT.split(s) if x.strip()]
    # R7 只判一段的头一句：报数式起头，读的人先接数、再等分项
    if sents and han(sents[0]) <= 14 and R7.search(sents[0]):
        hits.append((ln, "R7 段首报数", sents[0], sents[0]))
    for sent in sents:
        if not sent:
            continue
        if R1.search(sent):
            m = R1.search(sent).group(0)
            if m[1] != m[3]:  # 「一条一条」这类叠字复用不算
                hits.append((ln, "R1 数量叠压", sent, m))
        if R2.search(sent) and len(R2.search(sent).group(0)) <= 12:
            hits.append((ln, "R2 写A不写B", sent, R2.search(sent).group(0)))
        cl = clauses(sent)
        for a, b in zip(cl, cl[1:]):
            ha, hb = han(a), han(b)
            if ha == 0 or hb == 0:
                continue
            if ha <= 8 and hb <= 8:
                va = any(ch in VERBS for ch in a)
                vb = any(ch in VERBS for ch in b)
                if not va and not vb:
                    hits.append((ln, "R3 无谓语并置", sent, a + "，" + b))
                    continue
            if hb <= 10 and ha <= 10 and b.startswith(R4_HEAD):
                hits.append((ln, "R4 短句对举", sent, a + "，" + b))
    h6 = r6_hit(sent)
    if h6:
        hits.append((ln, "R6 索引句", sent, h6))
    for w in R5_WORDS:
        if w in s:
            hits.append((ln, "R5 压缩语", s, w))
    return hits


def scan_对偶(path):
    text = open(path, encoding="utf-8").read()
    hits = []
    for ln, s in prose_lines_对偶(text):
        hits.extend(scan_line(ln, s))
    return hits


def _main_对偶形式(argv) -> int:
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        print(__doc__)
        return 2
    total = 0
    out = {}
    for path in files:
        hits = scan_对偶(path)
        total += len(hits)
        name = path.replace("\\", "/").split("/")[-1]
        print("=" * 78)
        print("%s　命中 %d 处" % (name, len(hits)))
        for ln, rule, sent, frag in hits:
            head = sent if han(sent) <= 34 else sent[:34] + "…"
            print("  L%-5d %-14s %-22s %s" % (ln, rule, frag, head))
        out[name] = [{"line": ln, "rule": r, "sentence": s, "frag": f} for ln, r, s, f in hits]
    print("=" * 78)
    print("合计命中 %d 处。判法：命中只说明这一句是那种形，改不改由人按《文风优化规则集》第 2 章总判与第 3 章成串阈值定。" % total)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if total == 0 else 1





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import cells_plain as cells  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# 48 号卡与各册 3.2 已定的中文字段名，不足四个字照卡不改（4.4 例外一）
# 例外二（2026-11-23 用户裁）：两栏名各含一个「・」（U+30FB），是列名的一部分，非表名与字段名的分隔，照裁不改。
CARD_NAMES = {"编号", "角色", "说明", "现状", "强制性", "关切名", "名称", "类型", "词", "序", "#", "字段名", "写法", "不成立", "处置", "规则号", "判法", "反例", "出处", "来源",
              "主角色・被度对象", "触发事件・质量特性", "主角色"}
PRONOUNS = ["我们", "你们", "他们", "自己", "大家", "这", "那", "该", "本", "其", "每", "某", "另",
            "谁", "哪", "什么", "怎么", "多少", "几", "何", "彼此", "互相"]
PRONOUNS.sort(key=len, reverse=True)


def cjk_列名(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s))


def scan_列名(path):
    lines = open(path, encoding="utf-8").read().split("\n")
    rows = []
    for i in range(len(lines) - 1):
        nxt = lines[i + 1].strip()
        if not lines[i].startswith("|") or not nxt.startswith("|---"):
            continue
        for j, name in enumerate(cells(lines[i]), 1):
            n = cjk_列名(name)
            probe = name
            for w in ("版本", "脚本", "基本", "文本", "样本", "成本", "资本", "本份", "本册"):
                probe = probe.replace(w, "")
            hits = [p for p in PRONOUNS if p in probe]
            hits = [h for h in hits if not any(h != o and h in o for o in hits)]
            rows.append({
                "line": i + 1, "col": j, "name": name, "chars": n,
                "paren": ("（" in name) or ("(" in name),
                "digit": bool(re.search(r"[0-9０-９]", name)),
                "pronouns": hits,
                "question": name.endswith(("？", "?", "吗", "呢")),
                "exempt": name in CARD_NAMES,
            })
    return rows


def _main_列名形式() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    rows = scan_列名(args[0])
    bad = 0
    print(f"{'行':>5} {'列':>3} {'列名':24s} 汉字 括注 数字 代词 问句")
    for r in rows:
        flags = []
        if r["exempt"]:
            pass
        elif r["chars"] > 8:
            flags.append("超八"); bad += 1
        elif r["chars"] < 4:
            flags.append("不足四"); bad += 1
        if r["paren"]:
            flags.append("括注"); bad += 1
        if r["digit"]:
            flags.append("数字"); bad += 1
        if r["pronouns"]:
            flags.append("代词:" + "/".join(r["pronouns"])); bad += 1
        if r["question"]:
            flags.append("问句"); bad += 1
        tail = ("  <== " + "；".join(flags)) if flags else ""
        print(f"{r['line']:>5} {r['col']:>3} {r['name'][:22]:24s} {r['chars']:>3} "
              f"{'Y' if r['paren'] else '-':4s} {'Y' if r['digit'] else '-':4s} "
              f"{('/'.join(r['pronouns']) or '-'):5s} {'Y' if r['question'] else '-'}"
              f"{tail}")
    print(f"\n共 {len(rows)} 个列名；硬违规 {bad} 项（超八／不足四／括注／数字／代词／问句）。"
          f"宜不过六、是否名词短语两项人工核。")
    if "--json" in sys.argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    return 1 if bad else 0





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


def check_file_元信息(path):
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


def _main_元信息形式() -> int:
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
        bad = check_file_元信息(path)
        if bad:
            print(path)
            for para in bad:
                total += 1
                print('  合并段:', ', '.join(f'L{ln}' for ln, _ in para))
                for ln, content in para:
                    print('   ', ln, content[:100])
    print(f'合计命中 {total} 条')
    return 0 if total == 0 else 1





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

PLAN = ("先", "再", "然后", "随后", "接着", "逐关", "第一关", "本步", "下一步", "后续关")
STEP = ("输入", "产出", "下一关", "判据是", "步骤", "本步", "下一步")
PROGRESS = ("只到", "还没", "尚未", "目前", "进度")


def section(text: str, head: str) -> str:
    m = re.search(rf"^## {re.escape(head)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def _main_目的核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    p = Path(args.d3)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    text = read_text(p)
    purpose = section(text, "目的")
    goal = section(text, "目标")
    fails: list[str] = []

    if not purpose:
        fails.append("缺目的节")
    else:
        lines = [l.strip() for l in purpose.splitlines() if l.strip()]
        first = next((l for l in lines if not l.startswith("-")), "")
        if any(w in first for w in PLAN):
            fails.append(f"目的句含编排词：{first[:40]}")
        if purpose.count("缺口") != 1:
            fails.append(f"缺口应一处，实为 {purpose.count('缺口')} 处")
        for key in ("缺口", "不可替代", "解锁", "边界"):
            if f"{key}：" not in purpose and f"{key}:" not in purpose:
                fails.append(f"目的缺 {key}")
        gap = next((l for l in lines if l.startswith("- 缺口")), "")
        if any(w in gap for w in PROGRESS):
            fails.append(f"缺口写成项目进度：{gap[:40]}")
        if "证据" not in purpose and "现场" not in purpose and "书目" not in purpose:
            fails.append("缺口缺证据档（书目/现场）")
        boundary = next((l for l in lines if l.startswith("- 边界")), "")
        if any(w in boundary for w in ("本步", "下一步", "后续关")):
            fails.append(f"边界写成步骤边界：{boundary[:40]}")

    if not goal:
        fails.append("缺目标节")
    elif any(w in goal for w in STEP):
        fails.append("目标写成步骤输入/产出/下一关")

    if args.report:
        print(f"目的核对：失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, read_text  # noqa: E402

PLAN_主线 = ("先", "再", "然后", "随后", "接着", "00 号", "10/11", "逐关", "第一关", "后续关", "步骤")
STEP_主线 = ("00 号", "10/11", "步骤", "本步", "逐关", "第一关")


def section_主线(text: str, head: str) -> str:
    m = re.search(rf"^## {re.escape(head)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def _main_主线核对() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("d3")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    p = Path(args.d3)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    text = read_text(p)
    mainline = section_主线(text, "主线")
    qi = section_主线(text, "气脉")
    fulfill = section_主线(text, "兑现")
    fails: list[str] = []

    if not mainline:
        fails.append("缺主线节")
    else:
        one = mainline.splitlines()[0].strip()
        if any(w in one for w in PLAN_主线):
            fails.append(f"主线含计划/步骤词：{one[:50]}")
        if re.search(r"\d", one):
            fails.append("主线含数字")
        if one.count("。") > 0 and len([x for x in one.split("。") if x.strip()]) > 1:
            fails.append("主线不止一句")

    if not qi:
        fails.append("缺气脉节")
    else:
        one = qi.splitlines()[0].strip()
        if not one.endswith(("？", "?")):
            fails.append("气脉不以问号结尾")
        if any(w in one for w in STEP_主线):
            fails.append(f"气脉含步骤/项目词：{one[:50]}")

    for key in ("兑现形态", "各次兑现", "篇型"):
        if f"{key}：" not in fulfill and f"{key}:" not in fulfill:
            fails.append(f"兑现状缺 {key}")

    if args.report:
        print(f"主线核对：失败 {len(fails)}")
    for f in fails:
        print(f"[FAIL] {f}")
    return 1 if fails else 0





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import parse_tables, read_text  # noqa: E402

TARGETS = "管判带分持归缺写过记核交发"
ALLOW = {
    "管": ("管理", "管道", "管家", "管控", "管制"),
    "判": ("判断", "判定", "判据", "评判"),
    "带": ("带有", "带来", "带走", "带到"),
    "分": ("分为", "分别", "分工", "分开", "分析", "分支", "分钟", "总分", "评分", "得分"),
    "持": ("持有", "持续", "保持", "主持"),
    "归": ("归属", "归于", "归纳", "归到"),
    "缺": ("缺少", "缺失", "缺陷", "缺口"),
    "写": ("书写", "写下", "写明", "填写", "写作", "写坏", "写对", "写错"),
    "过": ("通过", "经过", "超过", "过后", "过不了", "走过", "做过", "试过", "学过", "看过"),
    "记": ("记录", "登记", "记住", "记载", "记下", "标记"),
    "核": ("核对", "核实", "核算", "核心", "复核"),
    "交": ("交付", "交办", "交给", "交齐", "交回", "提交", "交接"),
    "发": ("发放", "发生", "发现", "发送", "发布", "发起", "发出"),
}
PARTICLES = "的了着过吗呢吧啊"
ALLOW3 = {"过不了"}


def prose_lines_单字扫描(path: str):
    in_code = False
    for no, raw in enumerate(io.open(path, encoding="utf-8"), 1):
        line = raw.rstrip("\n")
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("|") or s.startswith(">") or s.startswith("---"):
            continue
        yield no, s


def table_rows_单字扫描(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "行号" in h and "字" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                ln = row[h.index("行号")].strip() if h.index("行号") < len(row) else ""
                ch = row[h.index("字")].strip() if h.index("字") < len(row) else ""
                rows.append((ln, ch))
            return rows
    return None


def _main_单字扫描() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--table", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    table = Path(a.table) if a.table else None
    if a.task_root:
        root = Path(a.task_root)
        body = Path(a.body) if a.body else root / "4.4" / "正文.md"
        table = table or Path(a.file)
    else:
        body = Path(a.body) if a.body else Path(a.file)
        table = table or None
    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2

    hits = []
    for no, line in prose_lines_单字扫描(str(body)):
        for i, ch in enumerate(line):
            if ch not in TARGETS:
                continue
            prev = line[i - 1] if i > 0 else ""
            nxt = line[i + 1] if i + 1 < len(line) else ""
            pair_next = ch + nxt
            pair_prev = prev + ch
            trio = line[i:i + 3]
            if (pair_next in ALLOW.get(ch, ()) or pair_prev in ALLOW.get(ch, ())
                    or trio in ALLOW3):
                continue
            if nxt in PARTICLES and ch == "过":
                continue
            lo = max(0, i - 12)
            hi = min(len(line), i + 13)
            hits.append((no, ch, line[lo:hi]))

    print(f"候选 {len(hits)} 处")
    print("")
    print("| 行号 | 字 | 上下文 |")
    print("|---|---|---|")
    for no, ch, ctx in hits:
        print(f"| {no} | {ch} | {ctx} |")

    if table is None:
        return 0
    if not table.is_file():
        print(f"单字表不存在：{table}")
        return 2
    listed = table_rows_单字扫描(table)
    if listed is None:
        print(f"FAIL  {table.name}：没有行号与字两栏的单字表")
        return 0 if a.report else 1
    want = [(str(no), ch) for no, ch, _ in hits]
    ok = listed == want
    print("")
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {len(listed)}，候选 {len(want)}")
    if not ok:
        only_table = [x for x in listed if x not in want]
        only_body = [x for x in want if x not in listed]
        if len(listed) != len(want):
            print(f"差 {len(listed) - len(want):+d} 行")
        for x in only_table[:10]:
            print(f"- 表多：{x[0]} {x[1]}")
        for x in only_body[:10]:
            print(f"- 表漏：{x[0]} {x[1]}")
    return 0 if (a.report or ok) else 1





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


def candidates_概念(body: str, min_count: int) -> Counter:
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


def _main_概念覆盖() -> int:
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
    cnt = candidates_概念(body, args.min_count)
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





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, parse_tables, read_text  # noqa: E402

NUM = "一二三四五六七八九十百千两0-9"
UNIT = ("样项步章处条类件个种份张套级栏节册篇行轮层段块句词页本名位家次遍道路组批回字人天周月年"
        "版处")
PAT = re.compile(rf"([{NUM}]+)(样|项|步|章|处|条|类|件|个|种|份|张|套|级|栏|节|册|篇|行|轮|层|段|块|句|词|页|本|名|位|家|次|遍|道|路|组|批|回|字|人|天|周|月|年|版)")
YEAR = re.compile(r"^(19|20)\d{2}$")


def prose_lines_数字名(path: Path):
    in_code = False
    for no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s:
            continue
        if s.startswith("#") or s.startswith("|") or s.startswith(">") or s.startswith("---"):
            continue
        yield no, s


def candidates_数字名(body: Path):
    out = []
    for no, line in prose_lines_数字名(body):
        for m in PAT.finditer(line):
            num, unit = m.group(1), m.group(2)
            if YEAR.match(num) and unit == "年":
                continue
            if "%" in line[max(0, m.end() - 1):m.end() + 1]:
                continue
            lo = max(0, m.start() - 12)
            hi = min(len(line), m.end() + 12)
            out.append((no, m.group(0), line[lo:hi]))
    return out


def table_rows_数字名(path: Path):
    for t in parse_tables(read_text(path)):
        h = t["header"]
        if "行号" in h and "候选" in h:
            rows = []
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                def cell(name):
                    return row[h.index(name)].strip() if name in h and h.index(name) < len(row) else ""
                rows.append((cell("行号"), cell("候选"), cell("处置")))
            return rows
    return None


def term_table(body: Path) -> set[str]:
    """正文术语表里的词条名。"""
    terms = set()
    for t in parse_tables(read_text(body)):
        h = t["header"]
        if "术语" in h and ("本文定义" in h or "定义" in h):
            for _, cells in t["rows"]:
                row = cells[0] if isinstance(cells, tuple) else cells
                i = h.index("术语")
                if i < len(row):
                    terms.add(row[i].strip())
    return terms


def disp_fails(rows, body: Path) -> list[str]:
    """处置口径的机械核：术语表有定义、成员已点名、次序三类须有正文依据。"""
    fails = []
    text_lines = body.read_text(encoding="utf-8").splitlines()
    terms = term_table(body)
    for ln, cand, disp in rows:
        try:
            line = text_lines[int(ln) - 1]
        except (ValueError, IndexError):
            continue
        if "术语表有定义" in disp:
            if not any(cand in t or t in cand for t in terms):
                fails.append(f"第 {ln} 行「{cand}」称术语表有定义，术语表查不到")
        if "成员已在句中" in disp:
            if line.count("、") < 2 and "（" not in line:
                fails.append(f"第 {ln} 行「{cand}」称成员已在句中点名，行内没有成员列举")
        if "次序" in disp:
            if "第" not in line and "最后" not in line and "哪一版" not in line:
                fails.append(f"第 {ln} 行「{cand}」称次序用法，行内没有次序标记")
    return fails


def _main_数字名候选() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--task-root", default="")
    ap.add_argument("--body", default="")
    ap.add_argument("--table", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    src = Path(a.file)
    table = Path(a.table) if a.table else None
    if a.task_root:
        root = Path(a.task_root)
        table = table or src
        body = Path(a.body) if a.body else root / "4.4" / "正文.md"
    else:
        body = Path(a.body) if a.body else src
        table = table or None

    if not body.is_file():
        print(f"正文不存在：{body}")
        return 2
    rows = candidates_数字名(body)
    print(f"候选 {len(rows)} 处")
    print("")
    print("| 行号 | 候选 | 上下文 |")
    print("|---|---|---|")
    for no, cand, ctx in rows:
        print(f"| {no} | {cand} | {ctx} |")

    if table is None:
        return 0
    if not table.is_file():
        print(f"清单不存在：{table}")
        return 2
    listed = table_rows_数字名(table)
    if listed is None:
        print(f"FAIL  {table.name}：没有行号与候选两栏的数字名表")
        return 0 if a.report else 1
    want = [(str(no), cand) for no, cand, _ in rows]
    listed_pairs = [(x[0], x[1]) for x in listed]
    ok = listed_pairs == want
    print("")
    print(f"{'PASS' if ok else 'FAIL'}  {table.name}：表行 {len(listed)}，候选 {len(want)}")
    if not ok:
        only_table = [x for x in listed_pairs if x not in want]
        only_body = [x for x in want if x not in listed_pairs]
        if len(listed) != len(want):
            print(f"差 {len(listed) - len(want):+d} 行")
        for x in only_table[:10]:
            print(f"- 表多：{x[0]} {x[1]}")
        for x in only_body[:10]:
            print(f"- 表漏：{x[0]} {x[1]}")
    for f in disp_fails(listed, body):
        print(f"- 处置不实：{f}")
        ok = False

    # 接 16 号覆盖核对：数字名表行数对候选数，并核稿指纹。
    r = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("16-覆盖核对.py")),
         "数字名", "--expect", str(len(want)), "--table", str(table),
         "--file", str(body)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    print(r.stdout.strip())
    ok = ok and r.returncode == 0
    return 0 if (a.report or ok) else 1





sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count  # noqa: E402

SKIP_DIRS = {"__pycache__", ".git"}
FIXED_FILES: set[str] = set()


def stem_of(p: Path) -> str:
    if p.is_dir():
        return p.name
    return p.stem if p.suffix else p.name


def exempt_file(p: Path, root: Path) -> bool:
    rel = p.relative_to(root)
    if rel.as_posix() in FIXED_FILES:
        return True
    if len(rel.parts) == 2 and rel.parts[0] == "00-指南手册":
        return True
    name = p.name
    return name.startswith("README") or name.startswith("eos-wft06")


def exempt_module(p: Path) -> bool:
    """P-12：可导入代码模块不能以数字开头，不带号。"""
    if p.suffix != ".py" or re.match(r"^\d+-", p.name):
        return False
    return "02-脚本底座" in p.parts or "05-钩子脚本" in p.parts


def _main_命名核对() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="00-文档编制工具")
    ap.add_argument("--report", action="store_true", help="只报告，不以违规退出")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"目录不存在：{root}")
        return 2

    problems: list[str] = []
    missing: list[str] = []
    free: list[str] = []
    for d in sorted([root] + [p for p in root.rglob("*") if p.is_dir()]):
        if any(x in SKIP_DIRS for x in d.parts):
            continue
        kids = [p for p in d.iterdir()
                if p.name not in SKIP_DIRS and not p.name.startswith(".")]
        dir_nums: dict[int, list[str]] = defaultdict(list)
        file_nums: dict[int, list[str]] = defaultdict(list)
        for p in kids:
            name = stem_of(p)
            m = re.match(r"^(\d+)-(.*)$", name)
            if not m:
                if p.is_file() and exempt_file(p, root):
                    continue
                if p.is_file() and exempt_module(p):
                    free.append(str(p.relative_to(root)))
                    continue
                missing.append(str(p.relative_to(root)))
                continue
            num = int(m.group(1))
            core = m.group(2)
            if p.is_dir():
                dir_nums[num].append(p.name)
            else:
                file_nums[num].append(p.name)
                if exempt_file(p, root):
                    continue
                n = han_count(core)
                if not (4 <= n <= 6):
                    problems.append(f"{p.relative_to(root)} | 汉字 {n} | {core}")
        for num, names in dir_nums.items():
            if len(names) > 1:
                problems.append(f"{d.relative_to(root)} | 目录重号 {num:02d} | {'、'.join(names)}")
        for num, names in file_nums.items():
            if len(names) < 2 or num == 0:
                continue
            if all(re.match(r"^\d+-文档", x) for x in names):
                continue
            problems.append(f"{d.relative_to(root)} | 文件重号 {num:02d} | {'、'.join(names)}")

    print(f"命名核对：{root}")
    print(f"违规 {len(problems)} 项；缺号 {len(missing)} 项；免号 {len(free)} 项")
    for x in problems:
        print("  违规 | " + x)
    for x in missing:
        print("  缺号 | " + x)
    for x in free:
        print("  免号 | " + x)
    if problems and not args.report:
        return 1
    return 0








def _run_argv(fn, argv: list[str]) -> int:
    old = list(sys.argv)
    sys.argv = [old[0] if old else __file__] + list(argv)
    try:
        return fn()
    finally:
        sys.argv = old


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：07-形式扫描.py <子命令> [参数...]")
        return 2
    sub, rest = args[0], args[1:]
    table = {
        "标题形式": _main_标题形式,
        "扫描覆盖": _main_扫描覆盖,
        "停点形式": _main_停点形式,
        "文风量尺": _main_文风量尺,
        "单字形式": _main_单字形式,
        "对偶形式": _main_对偶形式,
        "列名形式": _main_列名形式,
        "元信息形式": _main_元信息形式,
        "目的核对": _main_目的核对,
        "主线核对": _main_主线核对,
        "单字扫描": _main_单字扫描,
        "概念覆盖": _main_概念覆盖,
        "数字名候选": _main_数字名候选,
        "命名核对": _main_命名核对,
    }
    fn = table.get(sub)
    if fn is None:
        print(f"未知子命令：{sub}")
        return 2
    if sub in {"标题形式", "扫描覆盖", "文风量尺", "单字形式", "对偶形式"}:
        return fn(list(rest))
    return _run_argv(fn, rest)


if __name__ == "__main__":
    sys.exit(main())
