# -*- coding: utf-8 -*-
"""生成执行单：从规则集第二部分按视图抽出提示词块、动作表与回执表，写成一份可直接交给 agent 的单子。
新版规则集（B.1 至 B.4）用 --view 视图号；旧版规则集（A.1 与 A.2）省略 --view 走整表模式。

用法：
  python 生成-执行单.py <规则集.md> <件名> <受审文件> [输出.md] [--note "补充参数"]

  --note 可以写本轮特有的一行参数，例如「文档类型：研究报告；相关方：主笔、评审、读者」。

输出：
  一份 Markdown，含四节：提示词、动作表、执行回执、核对记录。
  回执表已经把动作原文预先填好，其他列留空；agent 只填后半。

退出码：生成成功 0；读不到动作表或回执表 1；用法错 2。
"""
import hashlib
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "10-运行程序" / "02-脚本底座"))
import 规则集视图  # noqa: E402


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
        num = column(header, ('序号',))
        action = column(header, ('执行动作', '这一条查什么'))
        if num is not None and action is not None:
            return header, rows, num, action
    return None


def find_receipt_header(tables):
    for header, _ in tables:
        if column(header, ('动作原文',)) is not None and column(header, ('证据位置',)) is not None:
            return header
    return None


def fingerprint(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest()[:8]


def table_ranges(path):
    """返回动作表与回执表的起止行，供首页行段备注。"""
    lines = io.open(path, encoding='utf-8').read().splitlines()
    out = {}
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('|') and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if re.match(r'^\|[\s:\-|]+\|$', sep):
                header = cells(line)
                j = i + 2
                while j < len(lines) and lines[j].strip().startswith('|'):
                    j += 1
                if column(header, ('序号',)) is not None and column(header, ('执行动作', '这一条查什么')) is not None:
                    out['action'] = (i + 1, j)
                if column(header, ('动作原文',)) is not None and column(header, ('证据位置',)) is not None:
                    out['receipt'] = (i + 1, j)
                i = j
                continue
        i += 1
    return out


def table_line(values):
    return '| ' + ' | '.join(values) + ' |'


def view_mode(rule_path, view_id, piece, target, output, note):
    """视图模式：按规则集与视图号从新版第二部分组装四节执行单。"""
    if not os.path.exists(rule_path):
        print('读不到规则集：%s' % rule_path)
        return 2
    if not os.path.exists(target):
        print('读不到受审文件：%s' % target)
        return 2
    rule = 规则集视图.parse_rule_set(rule_path)
    v = (rule.get("views") or {}).get(view_id.strip())
    if v is None:
        print('规则集里找不到视图：%s' % view_id)
        return 1
    title = io.open(rule_path, encoding='utf-8').read().splitlines()[0].strip().lstrip('# ').strip()
    rng = 规则集视图.view_source_range(rule_path, view_id)
    fp = 规则集视图.view_fingerprint(rule_path, view_id)
    tmpl = rule.get("prompt_template") or ""
    action_md = 规则集视图.action_table_lines(rule_path, view_id)
    receipt_md = 规则集视图.receipt_table_lines(rule_path, view_id)
    lines = []
    lines.append('# 执行单 · %s' % piece)
    lines.append('')
    lines.append('- 规则集：%s（%s）' % (title, rule.get("sha8") or ''))
    lines.append('- 规则集路径：%s' % Path(rule_path).as_posix())
    lines.append('- 视图：%s（使用角色 %s；适用环节 %s）' % (view_id, v.get("role"), v.get("stage")))
    if rng:
        lines.append('- 规则集行段：%s' % rng)
    lines.append('- 视图内容指纹：%s' % fp)
    lines.append('- 动作数：%d' % len(v.get("action_ids") or []))
    lines.append('- 受审文件：%s（%s）' % (target, fingerprint(target)))
    lines.append('- 回执：本文件第三节')
    lines.append('- 状态：待执行')
    lines.append('')
    lines.append('## 一、提示词')
    lines.append('')
    lines.append('本轮对象：%s。受审文件：%s。' % (piece, target))
    if note:
        lines.append(note)
    lines.append('')
    lines.append(tmpl)
    lines.append('')
    lines.append('## 二、动作表')
    lines.append('')
    lines.extend(action_md)
    lines.append('')
    lines.append('## 三、执行回执')
    lines.append('')
    lines.extend(receipt_md)
    lines.append('')
    lines.append('## 四、核对记录')
    lines.append('')
    lines.append('（待核对）')
    lines.append('')
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    io.open(output, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print(output)
    return 0


def main(argv):
    note = ''
    view_id = ''
    if '--note' in argv:
        i = argv.index('--note')
        if i + 1 >= len(argv):
            print('--note 后面要跟一句参数。')
            return 2
        note = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if '--view' in argv:
        i = argv.index('--view')
        if i + 1 >= len(argv):
            print('--view 后面要跟视图号。')
            return 2
        view_id = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2

    rule_path, piece, target = argv[0], argv[1], argv[2]
    output = argv[3] if len(argv) == 4 else os.path.splitext(target)[0] + '-执行单.md'
    if view_id:
        return view_mode(rule_path, view_id, piece, target, output, note)

    if not os.path.exists(rule_path):
        print('读不到规则集：%s' % rule_path)
        return 2
    if not os.path.exists(target):
        print('读不到受审文件：%s' % target)
        return 2

    title_line = io.open(rule_path, encoding='utf-8').read().splitlines()[0].strip()
    title = title_line.lstrip('# ').strip()
    tables = parse_tables(rule_path)
    action_table = find_action_table(tables)
    if action_table is None:
        print('规则集里找不到第二部分 A.1 动作表：%s' % rule_path)
        return 1
    header, rows, num_col, action_col = action_table
    actions = []
    for row in rows:
        if len(row) <= max(num_col, action_col):
            continue
        number = row[num_col].strip()
        if not number.isdigit():
            continue
        actions.append((int(number), row[action_col].strip()))
    actions.sort()
    if not actions:
        print('A.1 动作表里没有可用行。')
        return 1

    receipt_header = find_receipt_header(tables)
    if receipt_header is None:
        print('规则集里找不到第二部分 A.2 执行回执表头：%s' % rule_path)
        return 1
    # 标准六列；如果规则集的表头缺列，按标准补。
    want = ['序号', '动作原文', '适用判定', '证据位置', '不适用理由', '发现与处置']
    receipt_cols = [name for name in want]
    # 以规则集表头为底，按标准列名对齐；缺的补上，多的不要。
    header_names = [h for h in receipt_header]
    for name in want:
        if name not in header_names:
            header_names.append(name)
    receipt_cols = want

    action_table_md = [table_line(header)]
    action_table_md.append('|' + '---|' * len(header))
    for row in rows:
        if len(row) < len(header):
            row = row + [''] * (len(header) - len(row))
        action_table_md.append(table_line(row[:len(header)]))

    receipt_md = [table_line(receipt_cols)]
    receipt_md.append('|' + '---|' * len(receipt_cols))
    for number, text in actions:
        receipt_md.append(table_line([str(number), text, '', '', '', '']))

    lines = []
    lines.append('# 执行单 · %s' % piece)
    lines.append('')
    lines.append('- 规则集：%s（%s）' % (title, fingerprint(rule_path)))
    ranges = table_ranges(rule_path)
    if ranges:
        parts = []
        if ranges.get('action'):
            parts.append('动作表 A.1 第 %d-%d 行' % ranges['action'])
        if ranges.get('receipt'):
            parts.append('回执 A.2 第 %d-%d 行' % ranges['receipt'])
        if parts:
            lines.append('- 规则集行段：%s' % '；'.join(parts))
    lines.append('- 行段备注：按规则集标称行段执行；受审文件路径与指纹见上行')
    lines.append('- 适用条款：3.2.1 第一、四、七、八条适用；第二条部分适用；第三、五、六条不适用')
    lines.append('- 动作数：%d' % len(actions))
    lines.append('- 受审文件：%s（%s）' % (target, fingerprint(target)))
    lines.append('- 回执：本文件第三节')
    lines.append('- 状态：待执行')
    lines.append('')
    lines.append('## 一、提示词')
    lines.append('')
    lines.append('你是这份执行单的执行者。只按《%s》第一部分工作：不另立标准，不代笔，不改动受审文件，不替确认人点头。' % title)
    lines.append('本轮对象：%s。' % piece)
    if note:
        lines.append(note)
    lines.append('')
    lines.append('第一步：核对本文件第二节的 %d 行动作与第三节回执的行数、序号、动作原文；不对就停下。' % len(actions))
    lines.append('第二步：逐行填写第三节：适用判定、证据位置、不适用理由、发现与处置。')
    lines.append('第三步：交回本文件；不要改写第二节。')
    lines.append('')
    lines.append('动作原文从第二节逐字照抄，不合并行、不改写。只有勾选没有证据的，按没有执行处理。')
    lines.append('')
    lines.append('## 二、动作表')
    lines.append('')
    lines.extend(action_table_md)
    lines.append('')
    lines.append('## 三、执行回执')
    lines.append('')
    lines.extend(receipt_md)
    lines.append('')
    lines.append('## 四、核对记录')
    lines.append('')
    lines.append('（待核对）')
    lines.append('')

    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    io.open(output, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print(output)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
