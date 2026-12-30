# -*- coding: utf-8 -*-
"""执行回执核对：查行数、序号、动作原文、证据与理由。只报不改。

判据：41／42／43 附录 A.2。回执一行一动作；动作原文照抄表A-1；适用行填证据位置；
不适用行填理由。缺行、跳号、改写动作原文、证据空着或者只写“已查”的，按没有执行处理。

用法：
  python 核对-执行回执.py <规则集.md> <回执.md>
  python 核对-执行回执.py <执行单.md>
  python 核对-执行回执.py <执行单.md> --structure-only
  python 核对-执行回执.py --help

  --structure-only 只核行数、序号、动作原文；用于开工时先交空表的那一步。

退出码：全过 0；有硬伤 1；用法错 2。
"""
import io
import re
import sys
import difflib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "10-运行程序" / "02-脚本底座"))
import 规则集视图  # noqa: E402

ACTION_COLS = ('执行动作', '这一条查什么')
RECEIPT_COLS = ('动作原文', '证据位置')
EMPTY_EVIDENCE = {'无', '无问题', '已查', '已核对', '无异常', '—', '-', '/'}


def cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def parse_tables(path):
    lines = io.open(path, encoding='utf-8').read().splitlines()
    tables = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('|') and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if re.match(r'^\|[\s:\-|]+\|$', sep):
                header = cells(line)
                rows = []
                i += 2
                while i < len(lines) and lines[i].strip().startswith('|'):
                    rows.append(cells(lines[i]))
                    i += 1
                tables.append((header, rows))
                continue
        i += 1
    return tables


def column(header, names):
    for idx, name in enumerate(header):
        for want in names:
            if want in name:
                return idx
    return None


def find_action_table(tables):
    for header, rows in tables:
        if column(header, ('序号',)) is None:
            continue
        action = column(header, ACTION_COLS)
        if action is not None:
            return header, rows, column(header, ('序号',)), action
    return None


def find_receipt_table(tables):
    for header, rows in tables:
        if column(header, RECEIPT_COLS) is not None and column(header, ('适用判定',)) is not None:
            return header, rows
    return None


def norm(text):
    text = text.replace('**', '').replace('`', '')
    text = re.sub(r'\s+', '', text)
    return text


def similar(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


APPLICABLE = ('一', '二', '三', '四', '五', '六', '七', '八')


def check_applicable(path, problems):
    """首页「适用条款」行要逐条标八条；缺一条记硬伤。"""
    text = io.open(path, encoding='utf-8').read()
    m = re.search(r'^- 适用条款：(.+)$', text, re.M)
    if not m:
        problems.append('首页缺「适用条款」行，3.2.1 八条没有逐条标。')
        return
    line = m.group(1)
    missing = [n for n in APPLICABLE if n not in line]
    if missing:
        problems.append('适用条款未逐条标：缺第 %s 条。' % '、'.join(missing))


def detect_view(text):
    for line in str(text or '').splitlines():
        s = line.strip()
        m = re.match(r'^[-*]?\s*视图\s*[:：]\s*(\d{2}-[A-Za-z]\d+)', s)
        if m:
            return m.group(1)
        m = re.match(r'^#\s*执行单回执\s*·\s*(\d{2}-[A-Za-z]\d+)', s)
        if m:
            return m.group(1)
    return ''


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 2 if argv else 0
    args = list(argv)
    structure_only = False
    if '--structure-only' in args:
        structure_only = True
        args.remove('--structure-only')
    view_arg = ''
    if '--view' in args:
        i = args.index('--view')
        if i + 1 >= len(args):
            print('--view 后面要跟视图号。')
            return 2
        view_arg = args[i + 1]
        args = args[:i] + args[i + 2:]
    if len(args) not in (1, 2):
        print(__doc__)
        return 2
    view_id = view_arg
    if len(args) == 2:
        rule_path, receipt_path = args
    else:
        rule_path = receipt_path = args[0]
        try:
            txt = io.open(receipt_path, encoding='utf-8', errors='replace').read()
        except OSError as exc:
            print('读不到文件：%s' % exc)
            return 2
        if not view_id:
            view_id = detect_view(txt)
        if view_id:
            rule_path = str(规则集视图.resolve_path(view_id[:2]))
    if view_id:
        if not view_id or 规则集视图.get_view(view_id[:2], view_id) is None:
            print('未知视图：%s' % view_id)
            return 1
        probs = 规则集视图.check_receipt(view_id[:2], view_id, receipt_path,
                                        structure_only=structure_only)
        print('=' * 70)
        print('规则集：%s' % rule_path)
        print('视图：%s' % view_id)
        print('回执：%s' % receipt_path)
        for x in probs:
            print('  [硬伤] %s' % x)
        if not probs:
            print('结论：%s。' % ('结构核对全过' if structure_only else '全过'))
            return 0
        print('结论：有 %d 处硬伤，回执退回。' % len(probs))
        return 1
    try:
        rule_tables = parse_tables(rule_path)
        receipt_tables = parse_tables(receipt_path)
    except OSError as exc:
        print('读不到文件：%s' % exc)
        return 2

    action_table = find_action_table(rule_tables)
    if action_table is None:
        print('规则集里找不到附录 A.1 动作表：%s' % rule_path)
        return 1
    _, action_rows, num_col, action_col = action_table
    expected = {}
    for row in action_rows:
        if len(row) <= max(num_col, action_col):
            continue
        number = row[num_col].strip()
        if not number.isdigit():
            continue
        expected[int(number)] = row[action_col].strip()

    receipt_table = find_receipt_table(receipt_tables)
    if receipt_table is None:
        print('回执里找不到执行回执表（需有“动作原文”“证据位置”“适用判定”三列）：%s' % receipt_path)
        return 1
    header, rows = receipt_table
    num_c = column(header, ('序号',))
    act_c = column(header, ('动作原文',))
    use_c = column(header, ('适用判定',))
    ev_c = column(header, ('证据位置',))
    reason_c = column(header, ('不适用理由',))
    find_c = column(header, ('发现与处置',))
    missing = [name for name, idx in (('序号', num_c), ('动作原文', act_c), ('适用判定', use_c),
                                      ('证据位置', ev_c), ('不适用理由', reason_c),
                                      ('发现与处置', find_c)) if idx is None]
    if missing:
        print('回执表缺列：%s' % '、'.join(missing))
        return 1

    problems = []
    warnings = []
    numbers = []
    for row in rows:
        if len(row) <= max(num_c, act_c, use_c, ev_c, reason_c, find_c):
            row = row + [''] * (max(num_c, act_c, use_c, ev_c, reason_c, find_c) + 1 - len(row))
        raw_num = row[num_c].strip()
        if not raw_num.isdigit():
            continue
        number = int(raw_num)
        numbers.append(number)
        if number not in expected:
            problems.append('第 %s 行：序号超出表A-1 的范围。' % raw_num)
            continue
        got = norm(row[act_c])
        want = norm(expected[number])
        if got != want:
            ratio = similar(got, want)
            problems.append('第 %d 行：动作原文与表A-1 不一致（相似度 %.2f），按改写处理。' % (number, ratio))
        if not structure_only:
            verdict = row[use_c].strip()
            if verdict not in ('适用', '不适用'):
                problems.append('第 %d 行：适用判定应填“适用”或“不适用”，实为“%s”。' % (number, verdict))
                continue
            if verdict == '适用':
                evidence = row[ev_c].strip()
                if not evidence or evidence in EMPTY_EVIDENCE:
                    problems.append('第 %d 行：适用行缺证据位置，按没有执行处理。' % number)
                elif not re.search(r'[§第]?\d|[章节段表行页]|L\d', evidence):
                    warnings.append('第 %d 行：证据位置看不出章、节、段、表、行或页，请复核。' % number)
            else:
                if not row[reason_c].strip():
                    problems.append('第 %d 行：不适用行缺理由。' % number)
            finding = row[find_c].strip()
            if finding and finding != '无' and '处置' not in finding and '→' not in finding:
                warnings.append('第 %d 行：发现与处置没有写处置，请复核。' % number)

    if not structure_only:
        check_applicable(receipt_path, problems)

    total = len(expected)
    if len(numbers) != total:
        problems.append('行数不对：表A-1 有 %d 条，回执有 %d 条。' % (total, len(numbers)))
    missing_numbers = sorted(set(expected) - set(numbers))
    if missing_numbers:
        problems.append('缺行：%s。' % '、'.join(str(n) for n in missing_numbers))
    extra_numbers = sorted(set(numbers) - set(expected))
    if extra_numbers:
        problems.append('多出行：%s。' % '、'.join(str(n) for n in extra_numbers))
    if len(numbers) != len(set(numbers)):
        dup = sorted(n for n in set(numbers) if numbers.count(n) > 1)
        problems.append('重号：%s。' % '、'.join(str(n) for n in dup))

    print('=' * 70)
    print('规则集：%s' % rule_path)
    print('回执：%s' % receipt_path)
    print('表A-1 动作 %d 条；回执 %d 行。' % (total, len(numbers)))
    for item in problems:
        print('  [硬伤] %s' % item)
    for item in warnings:
        print('  [提醒] %s' % item)
    if not problems:
        print('结论：%s。' % ('结构核对全过' if structure_only else '全过'))
        return 0
    print('结论：有 %d 处硬伤，回执退回。' % len(problems))
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
