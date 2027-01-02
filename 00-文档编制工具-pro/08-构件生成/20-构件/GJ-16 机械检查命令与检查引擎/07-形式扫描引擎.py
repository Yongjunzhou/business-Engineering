#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""形式扫描引擎：标题、扫描覆盖、停点、文风量尺、单字、对偶、列名、元信息、目的、主线、单字扫描、概念覆盖、数字名候选、量词指代候选、重复句候选、命名核对。

命令入口为 01-工作脚本/01-命令入口/07-形式扫描.py；
本模块由命令分发按命令映射（路径登记表 mapping.commands）调入。
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import 检查报错共用 as _检查报错  # noqa: E402
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, d3_check_main, dispatch_main, ensure_utf8, file_scan_cli,
    parse_tables, read_text, run_process,
)
from 依赖守卫 import 依赖缺失  # noqa: E402
from 核查共用 import (  # noqa: E402
    cell_exact, cells_plain as cells, han_count, han_count as han,
    prose_plain_lines, prose_paragraphs,
)

_RULES_FILE = path_of("checks.形式扫描")
_RULES = json.loads(read_text(_RULES_FILE))

HAN_标题 = re.compile(r'[\u4e00-\u9fff]')
RE_H = re.compile(r'^(#{1,6})\s+(.*?)\s*$')
RE_NUM = re.compile(r'^(\d+(?:\.\d+)*)[\s\u3000]+(.*)$')
RE_CH = re.compile(r'^第\s*\d+\s*章[\s\u3000]*(.*)$')
RE_DOCNUM = re.compile(r'^(\d+)\s*(?:·|[-—])\s*(.*)$')
RE_TAB = re.compile(r'^\s*(?:\*\*)?表([0-9A-Z]+)-(\d+)：\s*(.+?)(?:\*\*)?\s*$')

_TITLE = _RULES["标题形式"]
FOURQ = tuple(_TITLE["FOURQ"])
QNAME = tuple(_TITLE["QNAME"])
PRON = tuple(_TITLE["PRON"])
TEMPLATE = tuple(_TITLE["TEMPLATE"])
NUMWORD = re.compile(_TITLE["NUMWORD"])
STOPCH = re.compile(_TITLE["STOPCH"])
EMPTY = tuple(_TITLE["EMPTY"])

ORDER = tuple(_TITLE["ORDER"])
# 「的」这一条出自《01 · 规则集 · 文风与表达》v1.1 题面六条新规，语料多成于该条之前；
# 报出来供清账，不作门槛，所以单列另报、不计入退出码。
REPORT_ONLY = tuple(_TITLE["REPORT_ONLY"])
HARD = tuple(k for k in ORDER if k not in REPORT_ONLY)
MAX_TITLE_HAN = _TITLE["MAX_TITLE_HAN"]
MAX_TABLE_TITLE_HAN = _TITLE["MAX_TABLE_TITLE_HAN"]
PARENT_EXEMPT = tuple(_TITLE["PARENT_EXEMPT"])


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
    lines = read_text(path).split('\n')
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
        if han(title) > MAX_TITLE_HAN:
            flag('超十五字')
        if '的' in flat:
            flag('带「的」')
        nm = NUMWORD.search(title)
        if nm:
            flag('汉字数字义', '←「%s」' % nm.group(0))

        if layer != 'chapter' and mode == 'book':
            parents, pl = parents_of(heads, idx)
            for p in parents:
                if p in PARENT_EXEMPT and title.startswith(p):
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
        if han(cap) > MAX_TABLE_TITLE_HAN:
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
    for line in read_text(path).splitlines():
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
    for raw in read_text(path).splitlines():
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

MUST_ZERO = list(_RULES["停点形式"]["MUST_ZERO"])
SEAL_ONLY = list(_RULES["停点形式"]["SEAL_ONLY"])
PATTERNS = list(_RULES["停点形式"]["PATTERNS"])
# 指针、否定与描述性提法不按违规算；等级与停点不得列入，避免掩盖重复表。
ALLOW_ANY = list(_RULES["停点形式"]["ALLOW_ANY"])
ALLOW_SEAL = list(_RULES["停点形式"]["ALLOW_SEAL"])


def check_file_停点(path: Path, allow: list[str]) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    if not path.exists():
        return [(0, f"文件不存在：{path}")]
    text = read_text(path)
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


def _main_议单形式() -> int:
    """议单形式：校验停点议单 D-4-11 的表头、取值、无待议写法与处置三值；有违规退出 1。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="校验停点议单 D-4-11 的形式。")
    parser.add_argument("path", nargs="?", default="", help="停点议单.md 路径")
    parser.add_argument("--report", action="store_true", help="只报告，有违规也不退出 1")
    args = parser.parse_args()
    if not args.path:
        print("用法：07-形式扫描.py 议单形式 <停点议单.md路径>")
        return 2
    import 停点议单 as _d
    agenda = _d.parse_agenda(Path(args.path))
    probs = _d.form_problems(agenda)
    for one in probs:
        print("违规：" + one)
    print(f"议单形式：{len(probs)} 处违规")
    return 0 if (not probs or args.report) else 1





HAN = re.compile(r"[\u4e00-\u9fff]")
SENT = re.compile(r"[。！？]")
META = list(_RULES["文风量尺"]["META"])
INTERNAL_REF = [re.compile(p) for p in _RULES["文风量尺"].get("INTERNAL_REF", [])]

# 判据：段只守 200 硬线，段中位与短段占比不设线（2026-11-25 用户裁：「每段不超过 200 就 ok 了，
# 不需要设定段中位」「也不需要报」）；句中位 ≤24、加粗 ≤6、破折号 ≤10‰ 取《01 · 规则集 · 文风与表达》§9 表9-1；
# 段 >150 只记数；段的一意判据见《01 · 规则集 · 文风与表达》第 5 章。
L_SENT_MED = _RULES["文风量尺"]["L_SENT_MED"]
L_BOLD = _RULES["文风量尺"]["L_BOLD"]
L_PARA_HARD = _RULES["文风量尺"]["L_PARA_HARD"]
L_DASH = _RULES["文风量尺"]["L_DASH"]


def prose_lines(text):
    return prose_paragraphs(text)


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
    text = read_text(path)
    lines = prose_lines(text)
    paras = [(ln, han(s)) for ln, s in lines]
    total = sum(h for _, h in paras)
    if not paras or total == 0:
        return None
    sents = []
    dash = bold = pair = nest = inp = meta = internal = 0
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
        for pat in INTERNAL_REF:
            internal += len(pat.findall(s))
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
        "internal": internal,
        "top": sorted(long_paras, key=lambda x: -x[1])[:8],
    }


def _render_文风量尺(path, r):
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
        ("内部证据标注", r["internal"], 0, r["internal"] == 0),
    ]
    bad = 0
    for k, v, line, ok in rows:
        mark = "" if ok else "  <== 破线"
        print("  %-14s %-8s 线 %-6s%s" % (k, v, line, mark))
        if not ok:
            bad += 1
    print("  最长的几段：")
    for ln, h, s in r["top"]:
        head = s if len(s) <= 42 else s[:42] + "…"
        print("    L%-5d %4d 字  %s" % (ln, h, head))
    return bad


def _footer_文风量尺(total):
    print("=" * 78)
    print("红线：段长 200 硬线・句中位 24・加粗 6・破折号 10‰。段落长度只此一条，其余段长读数不报不判（《01 · 规则集 · 文风与表达》第 5 章）。")


def _main_文风量尺(argv) -> int:
    return file_scan_cli(argv, __doc__, scan=measure, render=_render_文风量尺,
                         none_msg="空文件或无散文段：%s", footer=_footer_文风量尺)





NOUN = dict(_RULES["单字形式"]["NOUN"])
VERB = dict(_RULES["单字形式"]["VERB"])
KEEP_N = set(_RULES["单字形式"]["KEEP_N"])
KEEP_V = set(_RULES["单字形式"]["KEEP_V"])
# 单字站着的样子：卡上、栏与、名的、读的。后面那个字是虚词或方位词，就不算复合词。
# 名词把方位词算进来（卡上、栏里）；动词不算，否则挂上、判过、写到会被误报（2026-11-28 用户指「栏与不成立判定照卡写」）。
NOUN_AFTER = set(_RULES["单字形式"]["NOUN_AFTER"])
VERB_AFTER = set(_RULES["单字形式"]["VERB_AFTER"])
PREV_FUNC = set(_RULES["单字形式"]["PREV_FUNC"])
MEASURE = _RULES["单字形式"]["MEASURE"]

def cjk_单字形式(c):
    return bool(re.match(r'[\u4e00-\u9fff]', c or ''))

def scan_单字形式(path):
    hits = []
    for i, l in enumerate(read_text(path).splitlines(), 1):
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


def _render_单字形式(p, hits):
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
    return len(hits)


def _main_单字形式(argv) -> int:
    return file_scan_cli(argv, __doc__, scan=scan_单字形式, render=_render_单字形式)


def _jieba_posseg():
    """延迟导入切词与词性库 jieba；缺库返回 None，其余命令不受影响。"""
    try:
        import logging
        import jieba
        import jieba.posseg as pseg
    except Exception:
        return None
    jieba.setLogLevel(logging.ERROR)
    return pseg


def scan_单字词性(path):
    """用切词与词性标出单字名词与动词候选；候选不是违规，逐条判留。"""
    pseg = _jieba_posseg()
    if pseg is None:
        return None
    hits = []
    for i, l in enumerate(read_text(path).splitlines(), 1):
        if not l.strip():
            continue
        for w in pseg.cut(l):
            word = str(w.word or "")
            flag = str(w.flag or "")
            if (len(word) == 1 and re.match(r"[\u4e00-\u9fff]", word)
                    and flag[:1] in ("n", "v")):
                hits.append((i, word, flag, l.strip()[:40]))
    return hits


def _render_单字词性(p, hits):
    print("=" * 70)
    nn = [h for h in hits if h[2][:1] == "n"]
    vv = [h for h in hits if h[2][:1] == "v"]
    chars = sorted({h[1] for h in hits})
    print("%s　候选 %d 处（名词 %d 处、动词 %d 处；单字 %d 个）"
          % (p.replace("\\", "/").split("/")[-1], len(hits), len(nn), len(vv), len(chars)))
    print("  候选只报字与词性，不是违规；逐条判留，判据按 01 号规则集。")
    for title, group in (("单字名词", nn), ("单字动词", vv)):
        if not group:
            continue
        print("  —— %s" % title)
        for i, word, flag, ctx in group:
            print("  L%-5d %s [%s]   %s" % (i, word, flag, ctx))
    return len(hits)


def _main_单字词性(argv) -> int:
    if _jieba_posseg() is None:
        print("单字词性需要 jieba：先运行 python3 -m pip install jieba", file=sys.stderr)
        return 2
    if not argv:
        print(__doc__)
        return 2
    return file_scan_cli(argv, __doc__, scan=scan_单字词性, render=_render_单字词性)




HAN_对偶 = re.compile(r"[\u4e00-\u9fff]")
SENT_SPLIT = re.compile(r"[。！？；]")

# R1 数量叠压（叠字复用如「一条一条」不算，那是正常说法）
R1 = re.compile(_RULES["对偶形式"]["R1"])

# R2 写 A 不写 B 型
R2 = re.compile(_RULES["对偶形式"]["R2"])

# R4 短句对举：段内逗号分句，后句以不/只/各/均起头
R4_HEAD = tuple(_RULES["对偶形式"]["R4_HEAD"])

# R6 索引句：冒号后以顿号并列三个以上去处，每一段都带「的」、都不带动作字
# 动作字只取常用的一批：名词里的「列」「分」「成」这类不算，免得把「来源」列读成动词
ACTION = set(_RULES["对偶形式"]["ACTION"])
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
R5_WORDS = list(_RULES["对偶形式"]["R5_WORDS"])

# R7 段首报数：段的第一句以「数词＋处・件・样・项・条」收尾
R7 = re.compile(_RULES["对偶形式"]["R7"])

VERBS = set(_RULES["对偶形式"]["VERBS"])


def cjk_only(s):
    return "".join(HAN_对偶.findall(s))


def prose_lines_对偶(text):
    return prose_paragraphs(text, record_titles=("修订记录", "版本记录"))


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
    text = read_text(path)
    hits = []
    for ln, s in prose_lines_对偶(text):
        hits.extend(scan_line(ln, s))
    return hits


def _main_对偶形式(argv) -> int:
    out = {}

    def render(path, hits):
        name = path.replace("\\", "/").split("/")[-1]
        print("=" * 78)
        print("%s　命中 %d 处" % (name, len(hits)))
        for ln, rule, sent, frag in hits:
            head = sent if han(sent) <= 34 else sent[:34] + "…"
            print("  L%-5d %-14s %-22s %s" % (ln, rule, frag, head))
        out[name] = [{"line": ln, "rule": r, "sentence": s, "frag": f} for ln, r, s, f in hits]
        return len(hits)

    def footer(total):
        print("=" * 78)
        print("合计命中 %d 处。判法：命中只说明这一句是那种形，改不改由人按《01 · 规则集 · 文风与表达》第 2 章总判与第 3 章成串阈值定。" % total)
        if "--json" in argv:
            print(json.dumps(out, ensure_ascii=False, indent=1))

    return file_scan_cli(argv, __doc__, scan=scan_对偶, render=render,
                         footer=footer, filter_flags=True)





# 48 号卡与各册 3.2 已定的中文字段名，不足四个字照卡不改（4.4 例外一）
# 例外二（2026-11-23 用户裁）：两栏名各含一个「・」（U+30FB），是列名的一部分，非表名与字段名的分隔，照裁不改。
CARD_NAMES = set(_RULES["列名形式"]["CARD_NAMES"])
PRONOUNS = list(_RULES["列名形式"]["PRONOUNS"])
PRONOUNS.sort(key=len, reverse=True)
STRIP_WORDS = tuple(_RULES["列名形式"]["STRIP_WORDS"])
MAX_CHARS = _RULES["列名形式"]["MAX_CHARS"]
MIN_CHARS = _RULES["列名形式"]["MIN_CHARS"]
QUESTION_SUFFIX = tuple(_RULES["列名形式"]["QUESTION_SUFFIX"])


def cjk_列名(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s))


def scan_列名(path):
    lines = read_text(path).split("\n")
    rows = []
    for i in range(len(lines) - 1):
        nxt = lines[i + 1].strip()
        if not lines[i].startswith("|") or not nxt.startswith("|---"):
            continue
        for j, name in enumerate(cells(lines[i]), 1):
            n = cjk_列名(name)
            probe = name
            for w in STRIP_WORDS:
                probe = probe.replace(w, "")
            hits = [p for p in PRONOUNS if p in probe]
            hits = [h for h in hits if not any(h != o and h in o for o in hits)]
            rows.append({
                "line": i + 1, "col": j, "name": name, "chars": n,
                "paren": ("（" in name) or ("(" in name),
                "digit": bool(re.search(r"[0-9０-９]", name)),
                "pronouns": hits,
                "question": name.endswith(QUESTION_SUFFIX),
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
        else:
            if r["chars"] > MAX_CHARS:
                flags.append("超八"); bad += 1
            elif r["chars"] < MIN_CHARS:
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
    lines = read_text(path).splitlines()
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
        elif os.path.exists(arg):
            files.append(arg)
        else:
            print(f'找不到：{arg}', file=sys.stderr)
            return 2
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





PLAN = tuple(_RULES["目的核对"]["PLAN"])
STEP = tuple(_RULES["目的核对"]["STEP"])
PROGRESS = tuple(_RULES["目的核对"]["PROGRESS"])


def section(text: str, head: str) -> str:
    m = re.search(rf"^## {re.escape(head)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def _main_目的核对() -> int:
    def check(args, p, text):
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

        return fails, f"目的核对：失败 {len(fails)}"

    return d3_check_main(check)





PLAN_主线 = tuple(_RULES["主线核对"]["PLAN_主线"])
STEP_主线 = tuple(_RULES["主线核对"]["STEP_主线"])


def _main_主线核对() -> int:
    def check(args, p, text):
        mainline = section(text, "主线")
        qi = section(text, "气脉")
        fulfill = section(text, "兑现")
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

        return fails, f"主线核对：失败 {len(fails)}"

    return d3_check_main(check)





TARGETS = _RULES["单字扫描"]["TARGETS"]
ALLOW = {k: tuple(v) for k, v in _RULES["单字扫描"]["ALLOW"].items()}
PARTICLES = _RULES["单字扫描"]["PARTICLES"]
ALLOW3 = set(_RULES["单字扫描"]["ALLOW3"])


def prose_lines_单字扫描(path: str):
    yield from prose_plain_lines(read_text(path).splitlines())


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


def candidates_单字扫描(path) -> list[tuple[int, str, str]]:
    """单字扫描候选：返回 [(行号, 字, 上下文)]，只报候选。"""
    hits = []
    for no, line in prose_lines_单字扫描(str(path)):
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
    return hits


def _main_单字扫描() -> int:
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

    hits = candidates_单字扫描(body)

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





HAN_RUN = re.compile(r"[一-鿿]{2,}")
STOP = set(_RULES["概念覆盖"]["STOP"])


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


EDGE = set(_RULES["概念覆盖"]["EDGE"])
SUFFIX = set(_RULES["概念覆盖"]["SUFFIX"])
MARK = tuple(_RULES["概念覆盖"]["MARK"])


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
    ap.add_argument("--min-count", type=int, default=_RULES["概念覆盖"]["MIN_COUNT"])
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





NUM = _RULES["数字名候选"]["NUM"]
UNIT = tuple(_RULES["数字名候选"]["UNIT"])
PAT = re.compile(_RULES["数字名候选"]["PAT"])
YEAR = re.compile(_RULES["数字名候选"]["YEAR"])


def prose_lines_数字名(path: Path):
    yield from prose_plain_lines(read_text(path).splitlines())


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
                    return cell_exact(row, h, name)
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
    text_lines = read_text(body).splitlines()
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

    # 接 06-结构核对 覆盖核对：数字名表行数对候选数，并核稿指纹。
    r = run_process(
        [sys.executable, str(Path(__file__).resolve().parent / "06-结构核对.py"),
         "覆盖核对", "数字名", "--expect", str(len(want)), "--table", str(table),
         "--file", str(body)],
        timeout=60,
    )
    print(r.stdout.strip())
    ok = ok and r.returncode == 0
    return 0 if (a.report or ok) else 1





SKIP_DIRS = set(_RULES["命名核对"]["SKIP_DIRS"])
FIXED_FILES: set[str] = set(_RULES["命名核对"]["FIXED_FILES"])
EXEMPT_FILE_PREFIX = tuple(_RULES["命名核对"]["EXEMPT_FILE_PREFIX"])
EXEMPT_DIRS = tuple(_RULES["命名核对"].get("EXEMPT_DIRS") or [])
EXEMPT_MODULE_DIRS = tuple(_RULES["命名核对"]["EXEMPT_MODULE_DIRS"])


def stem_of(p: Path) -> str:
    if p.is_dir():
        return p.name
    return p.stem if p.suffix else p.name


def exempt_file(p: Path, root: Path) -> bool:
    rel = p.relative_to(root)
    if rel.as_posix() in FIXED_FILES:
        return True
    if len(rel.parts) == 2 and rel.parts[0] in EXEMPT_DIRS:
        return True
    name = p.name
    return name.startswith(EXEMPT_FILE_PREFIX)


def exempt_module(p: Path) -> bool:
    """P-12：可导入代码模块不能以数字开头，不带号。"""
    if p.suffix != ".py" or re.match(r"^\d+-", p.name):
        return False
    return any(x in p.parts for x in EXEMPT_MODULE_DIRS)


def _naming_actions() -> list[str]:
    """从判据归属表取承担命名核对的判据动作编号，一处回查。"""
    try:
        p = path_of("rules.attribution")
        data = json.loads(read_text(p))
    except Exception:
        return ["03-16"]
    out: list[str] = []
    for row in data.get("rows") or []:
        no = str(row.get("动作编号") or "").strip()
        if not no:
            continue
        hit = False
        subs = row.get("子项") or []
        if isinstance(subs, list):
            for sub in subs:
                if isinstance(sub, dict) and "命名核对" in str(sub.get("落点") or ""):
                    hit = True
        if "命名核对" in str(row.get("落点") or "") or "命名核对" in str(row.get("执行动作") or ""):
            hit = True
        if hit and no not in out:
            out.append(no)
    return out or ["03-16"]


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
    action_nos = _naming_actions()
    tag = "、".join(action_nos) if action_nos else "03-16"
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
                    problems.append(f"[{tag}] {p.relative_to(root)} | 汉字 {n} | {core}")
        for num, names in dir_nums.items():
            if len(names) > 1:
                problems.append(f"[{tag}] {d.relative_to(root)} | 目录重号 {num:02d} | {'、'.join(names)}")
        for num, names in file_nums.items():
            if len(names) < 2 or num == 0:
                continue
            if all(re.match(r"^\d+-文档", x) for x in names):
                continue
            problems.append(f"[{tag}] {d.relative_to(root)} | 文件重号 {num:02d} | {'、'.join(names)}")

    print(f"命名核对：{root}")
    print(f"判据动作编号：{tag}；按动作编号回查 02-判据归属表.json")
    print(f"违规 {len(problems)} 项；缺号 {len(missing)} 项；免号 {len(free)} 项")
    for x in problems:
        print("  违规 | " + x)
    for x in missing:
        print(f"  缺号 | [{tag}] " + x)
    for x in free:
        print("  免号 | " + x)
    if problems and not args.report:
        return 1
    return 0








_YUTI = tuple(_RULES.get("喻体候选", {}).get("MARKERS") or [])
_YUTI_RE = re.compile("|".join(re.escape(x) for x in sorted(_YUTI, key=len, reverse=True))) if _YUTI else None
_LIANG = _RULES.get("量词指代候选", {})
_PRON_C = tuple(_LIANG.get("PRON") or [])
_MEASURE_C = str(_LIANG.get("MEASURE") or "")
_MEASURE_SET = set(_MEASURE_C)
_CAT_SINGLE = set(_LIANG.get("CATEGORY_SINGLE") or [])
_CAT_PHRASE = tuple(_LIANG.get("CATEGORY_PHRASE") or [])
_CONNECT = tuple(_LIANG.get("CONNECT") or [])
_CAUSE = tuple(_LIANG.get("CAUSE") or [])
_MEASURE_RE = (re.compile(
    r"(?:这|那|每|哪|某|各|一|二|两|三|四|五|六|七|八|九|十|几|半|多|数|本|该)?"
    r"[0-9一二三四五六七八九十百千万两几]*[" + re.escape(_MEASURE_C) + r"]"
    r"(?=[，。；：、！？）\s]|$)") if _MEASURE_C else None)
_SENT_RE = re.compile(r"[^。！？；!?;]+[。！？；!?;]?")
_DEM_RE = re.compile(r"^(?:这|那|哪|哪一|这一|那一|每|某|各|此|该)$")
_QUANT_PREFIX_RE = re.compile(r"^[0-9一二三四五六七八九十百千万两几半多数本该这那哪每某各]*$")


def _require_posseg():
    pseg = _jieba_posseg()
    if pseg is None:
        raise 依赖缺失("jieba")
    return pseg


def _pos_tokens(pseg, line: str) -> list[dict]:
    out = []
    pos = 0
    for w in pseg.cut(line):
        word = str(getattr(w, "word", "") or "")
        flag = str(getattr(w, "flag", "") or "")
        if not word:
            continue
        idx = line.find(word, pos)
        if idx < 0:
            idx = pos
        out.append({"word": word, "flag": flag, "start": idx, "end": idx + len(word)})
        pos = idx + len(word)
    return out


def _sentence_spans(line: str) -> list[tuple[int, int, str]]:
    out = []
    for m in _SENT_RE.finditer(line):
        raw = m.group(0)
        st = raw.strip()
        if not st:
            continue
        lead = len(raw) - len(raw.lstrip())
        out.append((m.start() + lead, m.start() + lead + len(st), st))
    return out


def _ctx_at(line: str, start: int, end: int) -> str:
    return line[max(0, start - 12):min(len(line), end + 12)]


def _is_measure_token(tok: dict) -> bool:
    w = tok["word"]
    flag = tok["flag"]
    if not w or len(w) > 4 or w[-1] not in _MEASURE_SET:
        return False
    if flag[:1] in ("q", "m"):
        return bool(_QUANT_PREFIX_RE.fullmatch(w[:-1]))
    if len(w) == 1:
        return flag.startswith("n")
    return False


def candidates_喻体(text_or_path) -> list[tuple[int, str, str]]:
    """喻体候选：按喻词表列出疑似比喻用法，只报候选，判留归 AI。"""
    s = read_text(text_or_path) if isinstance(text_or_path, Path) and text_or_path.is_file() else (
        read_text(text_or_path) if isinstance(text_or_path, str) and Path(text_or_path).is_file()
        else str(text_or_path))
    if _YUTI_RE is None:
        return []
    out = []
    for no, line in prose_plain_lines(s.splitlines()):
        for m in _YUTI_RE.finditer(line):
            lo = max(0, m.start() - 12)
            hi = min(len(line), m.end() + 12)
            out.append((no, m.group(0), line[lo:hi]))
    return out


def _main_喻体候选() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    rows = candidates_喻体(a.file)
    print(f"候选 {len(rows)} 处")
    print("")
    print("| 行号 | 候选 | 上下文 |")
    print("|---|---|---|")
    for no, cand, ctx in rows:
        print(f"| {no} | {cand} | {ctx} |")
    if a.report:
        return 0
    return 0


def candidates_量词指代(text_or_path) -> list[tuple[int, str, str, str]]:
    """量词悬空、指代五型候选：返回 [(行号, 类别, 候选, 上下文)]，只报候选，判留归 AI。

    旧有代词与量词正则候选保留；另用 jieba 切词与词性补报：量词后面跟的不是名词即判悬空，
    指代五型按句检出候选（一词多指、一物多名、一物多量、承句缺失、统称代名）。
    """
    pseg = _require_posseg()
    s = read_text(text_or_path) if isinstance(text_or_path, Path) and text_or_path.is_file() else (
        read_text(text_or_path) if isinstance(text_or_path, str) and Path(text_or_path).is_file()
        else str(text_or_path))
    out: list[tuple[int, str, str, str]] = []
    seen: set[tuple] = set()

    def add(no: int, kind: str, word: str, ctx: str) -> None:
        key = (no, kind, word, ctx)
        if key not in seen:
            seen.add(key)
            out.append((no, kind, word, ctx))

    prev_sentence = ""
    for no, line in prose_plain_lines(s.splitlines()):
        for p in _PRON_C:
            start = 0
            while True:
                i = line.find(p, start)
                if i < 0:
                    break
                add(no, "指代", p, _ctx_at(line, i, i + len(p)))
                start = i + len(p)
        if _MEASURE_RE is not None:
            for m in _MEASURE_RE.finditer(line):
                add(no, "量词", m.group(0), _ctx_at(line, m.start(), m.end()))
        tokens = _pos_tokens(pseg, line)
        # 量词悬空：jieba 认出量词，后面紧跟的 token 不是名词即报候选
        for idx, tok in enumerate(tokens):
            if not _is_measure_token(tok):
                continue
            start, end, phrase = tok["start"], tok["end"], tok["word"]
            if idx > 0:
                prev = tokens[idx - 1]
                if (prev["end"] == start and _DEM_RE.match(prev["word"])
                        and not prev["flag"].startswith("n")):
                    phrase = line[prev["start"]:end]
                    start = prev["start"]
            nxt = tokens[idx + 1] if idx + 1 < len(tokens) else None
            if (nxt is not None and nxt["start"] == end
                    and (nxt["flag"].startswith("n") or nxt["flag"] in ("nr", "ns", "nt", "nz", "ng", "j"))):
                continue
            add(no, "量词", phrase, _ctx_at(line, start, end))
        # 指代五型：逐句判候选
        sents = _sentence_spans(line)
        for si, (a, b, stext) in enumerate(sents):
            stoks = [t for t in tokens if t["start"] >= a and t["end"] <= b]
            if not stoks:
                continue
            # 一词多指：一句里两个以上代词
            prons = [t for t in stoks if t["word"] in _PRON_C]
            if len(prons) >= 2:
                words = []
                for t in prons:
                    if t["word"] not in words:
                        words.append(t["word"])
                add(no, "指代", "一词多指：" + "、".join(words),
                    _ctx_at(line, prons[0]["start"], prons[-1]["end"]))
            # 一物多名：同句或近处两个名词近形，只报候选
            nouns = [t for t in stoks if len(t["word"]) >= 2 and t["flag"].startswith("n")]
            pair_done = False
            for i in range(len(nouns)):
                for j in range(i + 1, len(nouns)):
                    w1, w2 = nouns[i]["word"], nouns[j]["word"]
                    if w1 == w2:
                        continue
                    if (w1 in w2 or w2 in w1 or w1[:2] == w2[:2] or w1[-2:] == w2[-2:]):
                        add(no, "指代", f"一物多名：{w1}／{w2}",
                            _ctx_at(line, nouns[i]["start"], nouns[j]["end"]))
                        pair_done = True
                        break
                if pair_done:
                    break
            # 一物多量：同句出现两个不同量词
            mkeys = []
            for t in stoks:
                if _is_measure_token(t):
                    k = t["word"][-1]
                    if k not in mkeys:
                        mkeys.append(k)
            if len(mkeys) >= 2:
                add(no, "指代", "一物多量：" + "／".join(mkeys[:3]),
                    _ctx_at(line, stoks[0]["start"], stoks[-1]["end"]))
            # 承句缺失：句内承接词前无原因词，且前句也无原因词
            conn, conn_pos = None, -1
            for c in _CONNECT:
                i = stext.find(c)
                if i >= 0 and (conn_pos < 0 or i < conn_pos):
                    conn, conn_pos = c, i
            if conn:
                before = stext[:conn_pos].strip()
                if before:
                    has_cause = any(c in before for c in _CAUSE)
                else:
                    prev = sents[si - 1][2] if si > 0 else prev_sentence
                    has_cause = bool(prev and any(c in prev for c in _CAUSE))
                if not has_cause:
                    p0 = a + conn_pos
                    add(no, "指代", f"承句缺失：{conn}", _ctx_at(line, p0, p0 + len(conn)))
            # 统称代名：类别词或指示类别短语
            cat_seen: set[str] = set()
            for t in stoks:
                if (t["word"] in _CAT_SINGLE and t["flag"][:1] in ("r", "p", "n")
                        and t["word"] not in cat_seen):
                    cat_seen.add(t["word"])
                    add(no, "指代", f"统称代名：{t['word']}",
                        _ctx_at(line, t["start"], t["end"]))
            for phrase in _CAT_PHRASE:
                i = stext.find(phrase)
                if i >= 0 and phrase not in cat_seen:
                    cat_seen.add(phrase)
                    p0 = a + i
                    add(no, "指代", f"统称代名：{phrase}", _ctx_at(line, p0, p0 + len(phrase)))
        if sents:
            prev_sentence = sents[-1][2]
    return out


def _main_量词指代候选() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    rows = candidates_量词指代(a.file)
    print(f"候选 {len(rows)} 处")
    print("")
    print("| 行号 | 类别 | 候选 | 上下文 |")
    print("|---|---|---|---|")
    for no, kind, word, ctx in rows:
        print(f"| {no} | {kind} | {word} | {ctx} |")
    return 0


def _main_重复句候选() -> int:
    """重复句候选：散文句完全相同或近似达阈值即报；只报候选，不作判定。"""
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="形式扫描 重复句候选")
    ap.add_argument("file")
    ap.add_argument("--threshold", type=float, default=0.9)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    import 检测补位
    rows = 检测补位.duplicate_sentence_candidates(a.file, a.threshold)
    print(f"候选 {len(rows)} 对")
    print("")
    print("| 行号 | 对照行号 | 类别 | 相似度 | 句子 |")
    print("|---|---|---|---|---|")
    for r in rows:
        sent = str(r["sentence"]).replace("|", "｜")
        print(f"| {r['line']} | {r['other_line']} | {r['kind']} | {r['ratio']:.2f} | {sent} |")
    return 0


def _形式关_flags(title: str) -> list[str]:
    flat = clean(title)
    flags = []
    if "的" in flat:
        flags.append("带「的」")
    if re.search(r"[0-9]", flat):
        flags.append("带数字")
    if title.count("、") >= 2:
        flags.append("顿号并列")
    if "？" in title or "?" in title:
        flags.append("带问号")
    if any(p in title for p in PRON):
        flags.append("带指代")
    if han(title) > MAX_TITLE_HAN:
        flags.append("超过十五个汉字")
    if re.search(r"[≠⊃＝=]|\bvs\b", title):
        flags.append("带符号")
    if NUMWORD.search(title):
        flags.append("汉字数字义")
    return flags


def _main_形式关(argv) -> int:
    """形式关生成器：读标题清单，写汉字数量与形式关结果列，并出形式关回执。"""
    import 表格回填 as TB
    ap = argparse.ArgumentParser(prog="形式扫描 形式关")
    ap.add_argument("doc")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    doc = Path(a.doc)
    if not doc.is_file():
        print(f"文件不存在：{doc}")
        return 2
    lines = read_text(doc).splitlines()
    tbl = TB.find_table(lines, ["标题编号", "题面文字"])
    if tbl is None:
        print("缺标题清单（表头须有 标题编号、题面文字）")
        return 1
    hdr = tbl["header"]
    idx = {}
    for name in ("标题编号", "题面文字", "汉字数量", "形式关结果"):
        pos = next((i for i, h in enumerate(hdr) if name in h), -1)
        if pos < 0:
            print(f"标题清单缺列：{name}")
            return 1
        idx[name] = pos
    rows, out_rows = [], []
    fails = 0
    for ln, cells in tbl["rows"]:
        cells = list(cells) + [""] * (len(hdr) - len(cells))
        title = cells[idx["题面文字"]].strip()
        if not title:
            continue
        flags = _形式关_flags(title)
        n = han(title)
        res = "勾" if not flags else "叉：" + "、".join(flags)
        cells[idx["汉字数量"]] = str(n)
        cells[idx["形式关结果"]] = res
        if flags:
            fails += 1
        rows.append(cells)
        basis = "01 号规则集 §4.1 形式关机械项" if not flags else "命中：" + "、".join(flags)
        out_rows.append([str(len(rows)), cells[idx["标题编号"]].strip(), title, str(n), res, basis])
    if not a.no_write:
        TB._replace_rows(lines, tbl, rows)
        TB._write_lines(doc, lines)
    out = Path(a.out) if a.out else doc.parent / "形式关回执.md"
    body = ["# 形式关回执", "",
            f"输入：{doc.name}。标题 {len(rows)} 条；机械项命中 {fails} 条，通过 {len(rows) - fails} 条。"
            "工具与读数取 形式扫描 形式关；喻体、户口、显性支撑与同层句式等语义项由主笔与审查判。", "",
            "| 序号 | 标题编号 | 题面文字 | 汉字数量 | 形式关结果 | 判定依据 |",
            "|---|---|---|---|---|---|"]
    body += [TB._row(r) for r in out_rows]
    out.write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"形式关：标题 {len(rows)} 条；机械项命中 {fails} 条；回执：{out}")
    return 0


def _main_题名版本() -> int:
    """版本号在题名与文首且一致（02-35）。"""
    import 检测补位
    ap = argparse.ArgumentParser(prog="形式扫描 题名版本")
    ap.add_argument("doc")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    p = Path(a.doc)
    if not p.is_file():
        print(f"文件不存在：{p}")
        return 2
    probs = 检测补位.title_version_problems(p)
    if not probs:
        print(f"[PASS] 版本号在题名与文首一致：{p.name}")
    for x in probs:
        print(f"[FAIL] {x}")
    return 0 if (a.report or not probs) else 1


def _上游名单前名(prefix: str, names: list[str], nameset: set[str]) -> str:
    """返回紧邻版本号之前的名单文档名；没有则空串。"""
    s = prefix.rstrip().rstrip("（( \t")
    if s.endswith("的"):
        s = s[:-1].rstrip()
    if s.endswith("》"):
        i = s.rfind("《")
        if i >= 0:
            inner = s[i + 1:-1].strip()
            return inner if inner in nameset else ""
        return ""
    for n in names:
        if n and s.endswith(n):
            return n
    return ""


def _上游豁免类(line: str, section: str, in_code: bool, rules: dict, stripped: str) -> str:
    ex = rules.get("豁免") or {}
    if any(k in line for k in (ex.get("起止行关键词") or [])):
        return "起止与版本行"
    if in_code:
        return "代码块示例"
    if stripped.startswith("{") or re.match(ex.get("JSON示例行") or r"^\{", stripped):
        return "JSON记录示例行"
    if any(re.match(p, stripped) for p in (ex.get("构件表模式"), ex.get("节点表模式")) if p):
        return "构件表与节点表行"
    if any(k in section for k in (ex.get("记录节标题") or [])):
        return "版本记录与登记行"
    if any(k in line for k in (ex.get("登记行关键词") or [])):
        return "版本记录与登记行"
    if any(k in line for k in (ex.get("命令行关键词") or [])):
        return "命令行示例"
    if any(k in line for k in (ex.get("版本字段关键词") or [])):
        return "规则与工具与层版本号"
    return ""


def _main_上游版本字面() -> int:
    """正文上游文档版本号字面扫描（名单制）。"""
    rules = _RULES.get("上游版本字面") or {}
    if not rules or not rules.get("名单"):
        print("参数缺失：checks.形式扫描 未登记 上游版本字面")
        return 2
    names = sorted({str(x) for x in rules["名单"] if str(x)}, key=len, reverse=True)
    nameset = set(names)
    vpat = re.compile(rules.get("VERSION_PAT") or r"v\d+\.\d+")
    exempt_dirs = tuple((rules.get("豁免") or {}).get("整件豁免目录") or [])
    ap = argparse.ArgumentParser(prog="形式扫描 上游版本字面")
    ap.add_argument("doc", nargs="?", default="")
    ap.add_argument("--root", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not a.doc and not a.root:
        print("用法：07-形式扫描.py 上游版本字面 <文档> 或 --root <目录> [--report] [--out <json>]")
        return 2
    if a.root:
        rp = Path(a.root)
        if not rp.is_dir():
            print(f"目录不存在：{rp}")
            return 2
        files = sorted(p for p in rp.rglob("*.md") if p.is_file())
    else:
        dp = Path(a.doc)
        if not dp.is_file():
            print(f"文件不存在：{dp}")
            return 2
        files = [dp]
    hits = []
    exempt_counts: Counter = Counter()
    exempt_files = 0
    scanned = 0
    for p in files:
        relp = str(p).replace("\\", "/")
        if any(d in relp for d in exempt_dirs):
            exempt_files += 1
            continue
        scanned += 1
        try:
            lines = read_text(p).replace("\r\n", "\n").split("\n")
        except Exception as exc:
            print(f"读取失败：{p}：{exc}")
            return 2
        in_code = False
        section = ""
        for i, line in enumerate(lines, 1):
            st = line.lstrip()
            if st.startswith("```"):
                in_code = not in_code
                continue
            if line.startswith("## ") or line.startswith("# "):
                section = line.lstrip("# ").strip()
            for m in vpat.finditer(line):
                name = _上游名单前名(line[:m.start()], names, nameset)
                if not name:
                    continue
                cls = _上游豁免类(line, section, in_code, rules, line.strip())
                if cls:
                    exempt_counts[cls] += 1
                    continue
                lo = max(0, m.start() - 18)
                hi = min(len(line), m.end() + 16)
                hits.append({"文件": str(p), "行号": i, "文档名": name,
                             "版本字面": m.group(0), "片段": line[lo:hi]})
    ok = not hits
    print(f"上游版本字面：文件 {scanned} 份；名单文档 {len(names)} 个；命中 {len(hits)} 处；"
          f"豁免 {sum(exempt_counts.values())} 处；整件豁免文件 {exempt_files} 份")
    if exempt_counts:
        print("豁免分类：" + "、".join(f"{k} {v}" for k, v in sorted(exempt_counts.items())))
    for h in hits:
        print(f"[FAIL] {h['文件']}:{h['行号']} 文档名 {h['文档名']} 版本字面 {h['版本字面']} | {h['片段']}")
    print("PASS  上游版本字面" if ok else f"FAIL  上游版本字面：命中 {len(hits)} 处")
    if a.out:
        Path(a.out).write_text(json.dumps({
            "检查": "上游版本字面", "通过": ok, "文件数": scanned, "名单文档数": len(names),
            "命中处数": len(hits), "命中": hits, "豁免处数": sum(exempt_counts.values()),
            "豁免分类": dict(exempt_counts), "整件豁免文件数": exempt_files,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if (a.report or ok) else 1


def _main_impl(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {
        "标题形式": (_main_标题形式, "direct"),
        "扫描覆盖": (_main_扫描覆盖, "direct"),
        "停点形式": _main_停点形式,
        "议单形式": _main_议单形式,
        "文风量尺": (_main_文风量尺, "direct"),
        "单字形式": (_main_单字形式, "direct"),
        "单字词性": (_main_单字词性, "direct"),
        "对偶形式": (_main_对偶形式, "direct"),
        "列名形式": _main_列名形式,
        "元信息形式": _main_元信息形式,
        "目的核对": _main_目的核对,
        "主线核对": _main_主线核对,
        "单字扫描": _main_单字扫描,
        "概念覆盖": _main_概念覆盖,
        "数字名候选": _main_数字名候选,
        "命名核对": _main_命名核对,
        "喻体候选": _main_喻体候选,
        "量词指代候选": _main_量词指代候选,
        "重复句候选": _main_重复句候选,
        "形式关": (_main_形式关, "direct"),
        "题名版本": _main_题名版本,
        "上游版本字面": _main_上游版本字面,
    }
    return dispatch_main("用法：07-形式扫描.py <子命令> [参数...]", table, argv, __file__)


def main(argv: list[str] | None = None) -> int:
    return _检查报错.guard("形式扫描", lambda: _main_impl(argv), argv)

if __name__ == "__main__":
    sys.exit(main())
