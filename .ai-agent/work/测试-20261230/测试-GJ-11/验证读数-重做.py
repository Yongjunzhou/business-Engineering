# -*- coding: utf-8 -*-
"""GJ-11 重做夹具读数核对（只读，不写仓库文件）。在仓库根运行。"""
import io, os, re, glob

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
SRC = os.path.join(ROOT, '00-文档编制工具-pro', '08-构件生成', '20-构件', 'GJ-11 阶段三执行规程与阶段表')
GJ07 = os.path.join(ROOT, '00-文档编制工具-pro', '08-构件生成', '20-构件', 'GJ-07 步骤卡与提示渲染件', '步骤卡')
WORK = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(WORK, '样例-重做')

def read(p):
    return io.open(p, encoding='utf-8').read()

def rows(path, heading):
    t = read(path).split('\n')
    out, on, hdr = [], False, None
    for i, line in enumerate(t, 1):
        if line.startswith('## '):
            if on:
                break
            on = (line.strip() == '## ' + heading)
            continue
        if not on:
            continue
        if line.strip().startswith('|'):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if hdr is None:
                hdr = cells
            elif all(set(c) <= set('-: ') for c in cells):
                continue
            else:
                out.append((i, dict(zip(hdr, cells))))
        elif out:
            break
    return out

print('== 阶段三-通过/框架与标题.md ==')
p = os.path.join(FIX, '阶段三-通过', '框架与标题.md')
sr = rows(p, '步骤记录')
print('步骤记录', [(i, d['步骤编号'], d['步骤名称'], d['状态']) for i, d in sr])
tl = rows(p, '标题清单')
print('标题清单', len(tl), [(d['项目编号'], d['题面文字'], d['形式关结果']) for _, d in tl])
xk = rows(p, '形式关回执')
print('形式关回执', len(xk), [(d['题面编号'], d['形式关结果']) for _, d in xk])
print()

print('== 阶段三-退回/框架与标题.md ==')
p = os.path.join(FIX, '阶段三-退回', '框架与标题.md')
sr = rows(p, '步骤记录')
print('步骤记录', [(d['步骤编号'], d['状态']) for _, d in sr])
tl = rows(p, '标题清单')
res = [d['形式关结果'] for _, d in tl]
print('标题清单', len(tl), [(d['项目编号'], d['题面文字'], d['形式关结果']) for _, d in tl], '通过', res.count('通过'), '不通过', res.count('不通过'))
th = rows(p, '退回修订记录')
print('退回修订记录', len(th), th)
for line_no, line in enumerate(read(p).split('\n'), 1):
    if '形式关不通过题面数' in line:
        print('行', line_no, line)
print()

print('== 阶段三-通过/步骤记录.md ==')
p = os.path.join(FIX, '阶段三-通过', '步骤记录.md')
for i, line in enumerate(read(p).split('\n'), 1):
    if line.startswith('| 3-') or line.startswith('| 合计') or '各步骤一次合格率' in line:
        print(i, line)
print('== 交付记录台账 ==')
p = os.path.join(WORK, '交付记录台账')
for i, line in enumerate(read(p).split('\n'), 1):
    if line.startswith('| 3-') or line.startswith('| 合计'):
        print(i, line)
print()

print('== 阶段三-退回/步骤记录.md ==')
p = os.path.join(FIX, '阶段三-退回', '步骤记录.md')
for i, line in enumerate(read(p).split('\n'), 1):
    if line.startswith('| 3-') or '低于门槛步骤' in line:
        print(i, line)
print()

print('== 阶段三-异常 ==')
ad = os.path.join(FIX, '阶段三-异常')
recs = sorted(glob.glob(os.path.join(ad, '异常处置记录-*.md')))
print('正本处置记录份数', len(recs))
elems = ['异常编号', '发生步骤', '异常现象', '拦截记录', '处置响应时刻', '修复后重试结果']
mins = {}
for r in recs:
    t = read(r)
    miss = [e for e in elems if ('| ' + e + ' |') not in t]
    m = re.search(r'响应 (\d+) 分钟', t)
    mins[os.path.basename(r)] = int(m.group(1)) if m else None
    default_no = '默认放行：否' in t
    blocked = '停步拦截' in t
    print(os.path.basename(r), '缺要素', miss, '响应分钟', mins[os.path.basename(r)], '停步拦截', blocked, '默认放行否', default_no)
print('缺项副本：', end='')
q = os.path.join(ad, '缺项副本', '异常处置记录-06-缺项.md')
tq = read(q)
print('缺要素', [e for e in elems if ('| ' + e + ' |') not in tq])
print('== 异常台账 ==')
p = os.path.join(WORK, '异常台账')
for i, line in enumerate(read(p).split('\n'), 1):
    if line.startswith('| YC-') or line.startswith('合计'):
        print(i, line)
print()

print('== 步骤卡 ==')
cards = sorted(os.path.basename(x) for x in glob.glob(os.path.join(FIX, '步骤卡', '*.md')))
print('样例-重做/步骤卡:', cards)
src_cards = sorted(os.path.basename(x) for x in glob.glob(os.path.join(GJ07, '3-*.md')))
print('GJ-07 源步骤卡:', src_cards)
print()

print('== 01 源文关键行 ==')
for i, line in enumerate(read(os.path.join(SRC, '01-阶段三执行规程.md')).split('\n'), 1):
    if i in (9, 20, 26, 30, 31, 32, 33, 34, 38, 42, 46, 50, 54, 55, 56, 57, 58, 59, 61):
        print(i, line)
print('== 00/60/61 版本行 ==')
for f in ('00-构件说明.md', '60-构件测试规程.md', '61-构件测试用例.md', '02-阶段表模板.md'):
    for line in read(os.path.join(SRC, f)).split('\n'):
        if '起止与版本' in line:
            print(f, line.strip())
