#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标题形式关：章题、节题、表题的病类机扫。只报不判。

凭什么：《文风优化规则集》§6.1 形式关十项、§6.2 自足判法、§6.3 表题写法。
        判读仍在人：报出来的是"这个题面是那种形"，改不改按第 2 章判。

层级（按 H2 的编号形状认，不必指定）：
  书稿式　H1 第N章｜H2 N.M 块题｜H3 N.M.K 节题
  文档式　H1 文档题名｜H2 N 块题｜H3 N.M 节题｜H4 N.M.K 子节
  无编号的 H3 按节题认（产品数据的「取用与留下的资产」这类）；
  书稿式下无编号的 H2、H3（「C 自查 · …」这类）不认作题面，跳过。

查什么：
  题面层　四问名收尾（块题）｜问名扩展收尾（块题）｜阿拉伯数字｜顿号并列
          问号｜指代（它这那此）｜超十五个汉字｜带「的」｜汉字数字作代称
          与本级题面撞句｜与上级题面只差虚词的形近复述｜题面在本节首句原样复现
  表题层　带阿拉伯数字｜带「取值」「一览」「说明」这类空话｜超十五个汉字｜带「的」

另报（不计入退出码）：题面带「的」与表题带「的」。「四处题面都不出现『的』」出自
  《文风优化规则集》v1.1 题面六条新规，书稿与产品数据多成于该条之前；先报出清账，
  不作门槛。加 --de 展开另报的行，默认只报条数。

不收三样（书稿专有，仍在 `03-架构师是个怎样的物种/00-标题-量尺.py`）：
  目录与正文逐字差异、案例题入目录、模板题跳过（本脚本在书稿式下按模板名单跳过判读）。
  与本级题面撞句、与上级题面只差虚词的形近复述，只在书稿式下查（规则 6.1 第 ⑧ 项是
  教材书的要求，其他文档这一项不判）。

用法：
  python 19-标题形式.py <md 文件或目录> [...]       # 目录取该层 *.md
  python 19-标题形式.py <文件> --book                # 强制书稿式
  python 19-标题形式.py <文件> --doc                 # 强制文档式
  python 19-标题形式.py <文件> --json                # 行明细另出 JSON
  python 19-标题形式.py <文件> --de                  # 展开另报（带「的」）的行

退出码：0 零命中；1 有命中；2 用法不对。
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 核查共用 import han_count as han  # noqa: E402

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

HAN = re.compile(r'[\u4e00-\u9fff]')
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


def main(argv):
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


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
