#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《架构师是个怎样的物种？》章级配比与四项基线量尺（口径 v3；红线按章长分 v3/v4）

用途：章级语体配比、红线自查与四项基线。**这是本书配比数字的单一量尺**——写作方与审查方共用，
     口径变更必须先改本文件并在 `21-风格范例-架构师书稿` §3.3 留痕（"量法本身就是判据"）。

口径 v3（2026-09-26 定；块边界与归类规则自 v2 起未变）
- 计量单位：汉字 `[\\u4e00-\\u9fff]`；**分母＝章主体**（剔除「参考文献」「版本变更记录」；
  自查＋练习外移附录 E 落地后，同步从分母剔除）。
- 块边界：**下一个任意级标题**（`##` 或 `###`）——案例进展块常插在幕中间，只认 `##` 会把
  紧随的论证节误并进"叙事"（v1 曾因此虚高 ch2 22.1／ch8 23.8／ch11 33 个百分点）。
- 归类：章首（标题含"误解现场"）／案例进展（含"案例进展"）／论证（其余正文块）／
  章末核心件（概念总图＋认知反转）／章末可压件（概念总图＋认知反转＋自查＋练习＋小结）。
  本章判据块已于半长化撤除，`criteria` 仅兼容旧章。
- 三口径：A＝旧表（含判据）／B＝可压件（总图＋认知反转＋自查＋练习＋小结）／
  C＝再外移"自查＋练习"。
- 红线：未半长化章按 v3（章首 4／案例 12／论证 60／可压件 22／反转 800·1000）；
  半长化章按 v4（章首 8／案例 15／论证 55／可压件 25／反转 500·600）。半长化判定＝章主体 ≤11,000 汉字。
- 四项基线（§3.4）：段长中位、句长中位（只以「。」断句）、明喻密度、术语化比喻密度。
- 硬门＝同一概念点不得两处各讲一遍（人工判读）。

用法：在本目录下 `python 00-风格参考-量尺.py`；`--pron 10` 出第10章指代逐条清单。
"""
import os
import re
import glob
import statistics
import sys

if hasattr(sys.stdout, 'reconfigure'):      # Windows 控制台按 UTF-8 输出，防乱码
    sys.stdout.reconfigure(encoding='utf-8')

BOOK = os.path.dirname(os.path.abspath(__file__))
HAN = re.compile(r'[\u4e00-\u9fff]')
SKIP = ['参考文献', '版本变更记录']
KEYS = ['open', 'case', 'argue', 'map', 'reversal', 'criteria', 'selfcheck', 'exercise', 'summary']


def han(s):
    return len(HAN.findall(s))


def kind(h):
    """按标题归类；顺序即优先级。"""
    if any(k in h for k in SKIP):
        return 'skip'
    if '误解现场' in h:
        return 'open'
    if '案例进展' in h or '案例回场' in h:
        return 'case'          # 2026-09-27：第1章（双线章）的案例块用「案例回场」，与「案例进展」同类计量
    if '概念总图' in h or '能力级' in h:
        return 'map'          # 2026-09-26：「本章的能力级」升为独立节（### B），与总图同归 map 类
    if '认知反转' in h:
        return 'reversal'
    if '本章判据' in h:
        return 'criteria'
    if '自查' in h:
        return 'selfcheck'
    if '练习' in h:
        return 'exercise'
    if '小结' in h:
        return 'summary'
    return 'argue'


def chapters(root):
    for f in sorted(glob.glob(os.path.join(root, '*.md'))):
        n = os.path.basename(f)
        if re.match(r'\d\d-第\d+章', n) and '从教材到问题分析' not in n:
            yield n[:2], f


LEAD = re.compile(r'^\*\*([^*]{1,40})\*\*')   # 段首小标：`**小标。**正文`／独立行 `**A 概念总图**`


def blocks(path):
    """按任意级标题切块，返回 [(标题, 正文)]。

    **2026-10-21 增「段首小标」也作块边界**（半长化改定：章内三级标题压到 1/3，改用
    `**小标。**正文` 承接）；不认它，章首「误解现场」与「案例进展」就统计不到，
    配比口径会整体失真（当日 ch10 首测即误报 论证 94.7%）。
    **跳过态**：进了「参考文献」块之后，块内的粗体小标（标准／经典文献）不再切块——
    否则参考文献会被拆成一堆 argue 块、混进分母（首测全书各章虚高 200~500 汉字）。
    """
    out, cur_h, cur, in_skip = [], None, [], False
    txt = open(path, encoding='utf-8').read()
    # 过渡期开关（2026-10-21）：章内已改用「段首小标」的章才认小标为块边界；
    # 尚未迁移的章仍按标题切块——保证同一把尺在迁移前后对**未改的章**读数一字不变。
    # 2026-10-23 补：加粗收尾规则改后（句读移出加粗），小标写作 `**误解现场**。`
    # 两种形态都认，否则 inline_mode 判否、整章退化成"论证 100%"。判例 4：锚点一动，全库脚本同批改。
    inline_mode = ('**误解现场。**' in txt) or ('**误解现场**。' in txt)

    def flush():
        if cur_h is not None:
            out.append((cur_h, '\n'.join(cur)))

    for ln in txt.split('\n'):
        if re.match(r'^#{2,3} ', ln):
            flush()
            cur_h, cur = re.sub(r'^#+\s*', '', ln).strip(), []
            in_skip = '参考文献' in cur_h
            continue
        m = LEAD.match(ln) if inline_mode else None
        if m and not in_skip:
            flush()
            cur_h = m.group(1).strip().rstrip('。｜ ')
            rest = ln[m.end():].lstrip('。｜ ').strip()
            cur = [rest] if rest else []
            in_skip = '参考文献' in cur_h
            continue
        cur.append(ln)
    flush()
    return out


pc = lambda v, d: 100.0 * v / d if d else 0.0

rows = []
for ch, path in chapters(BOOK):
    a = dict.fromkeys(KEYS, 0)
    big = []
    case_sizes = []
    for h, body in blocks(path):
        k = kind(h)
        if k == 'skip':
            continue
        v = han(body)
        a[k] += v
        if k == 'case':
            case_sizes.append(v)
        if k == 'case' and v > 700:
            big.append(v)
    # 2026-10-23 改：半长化判定按**章长**，不再认「段首小标」锚点。
    # 起因＝第1章重排把 `**误解现场。**` 改成 `### 1.1.1 误解现场`，锚点判否 → 被当成 v3 章
    # （章首线 4%）而误报红线；第3章同日改法，早已同此病。口径见 21-风格范例-架构师书稿 §6.1
    # 「占比线必须随章长缩放」——半长化章 8,370~10,230 汉字，其余章 ≥14,598，阈值 11,000 分得干净。
    tot = sum(a.values())
    rows.append(dict(ch=ch, tot=tot, big=big, case_n=len(case_sizes),
                     case_max=max(case_sizes) if case_sizes else 0,
                     half=(tot <= 11000), **a))

print('=== ① 逐章语体配比（口径 v3） ===')
print('章   总汉字  章首%  案例%  叙事%  论证%  核心尾%  可压件%(B)  认知反转  案例块>700')
for r in rows:
    core = r['map'] + r['reversal'] + r['criteria']
    press = r['map'] + r['reversal'] + r['selfcheck'] + r['exercise'] + r['summary']
    narr = r['open'] + r['case']
    print('{}  {:>6}  {:>5.1f}  {:>5.1f}  {:>5.1f}  {:>5.1f}  {:>7.1f}  {:>10.1f}  {:>8}  {}'.format(
        r['ch'], r['tot'], pc(r['open'], r['tot']), pc(r['case'], r['tot']), pc(narr, r['tot']),
        pc(r['argue'], r['tot']), pc(core, r['tot']), pc(press, r['tot']), r['reversal'],
        '、'.join(str(v) for v in r['big']) or '—'))

med = lambda k: round(statistics.median([pc(r[k], r['tot']) for r in rows]), 1)
print('—' * 96)
print('中位：章首 {}%  案例 {}%  叙事 {}%  论证 {}%  核心尾件 {}%  可压件%(B) {}%  认知反转 {} 汉字'.format(
    med('open'), med('case'), med('open') and round(statistics.median(
        [pc(r['open'] + r['case'], r['tot']) for r in rows]), 1), med('argue'),
    round(statistics.median([pc(r['map'] + r['reversal'] + r['criteria'], r['tot']) for r in rows]), 1),
    round(statistics.median([pc(r['map'] + r['reversal'] + r['selfcheck'] + r['exercise'] + r['summary'],
                                r['tot']) for r in rows]), 1),
    int(statistics.median([r['reversal'] for r in rows]))))

print()
print('=== ② 三口径下的「章末件占比」 ===')
print('口径 A＝旧表（含判据；判据块已撤，记 0）｜B＝可压件（总图＋认知反转＋自查＋练习＋小结）｜C＝再外移自查＋练习')
print('章    A(旧)     B(现)     C(外移后)')
press_line = lambda r: 25 if r.get('half') else 22
over_b, over_c = [], []
for r in rows:
    moved = r['selfcheck'] + r['exercise']
    newtot = r['tot'] - moved
    a = pc(r['map'] + r['reversal'] + r['criteria'] + r['selfcheck'] + r['exercise'] + r['summary'], r['tot'])
    b = pc(r['map'] + r['reversal'] + r['selfcheck'] + r['exercise'] + r['summary'], r['tot'])
    c = pc(r['map'] + r['reversal'] + r['summary'], newtot)
    if b > press_line(r):
        over_b.append('ch%s %.1f%%（线 %d）' % (r['ch'], b, press_line(r)))
    if c > press_line(r):
        over_c.append('ch%s %.1f%%（线 %d）' % (r['ch'], c, press_line(r)))
    print('{}  {:>6.1f}%  {:>7.1f}%  {:>9.1f}%{}'.format(r['ch'], a, b, c, '  ←B 超线' if b > press_line(r) else ''))
print('口径B 超可压件线：', '、'.join(over_b) if over_b else '无')
print('口径C 超可压件线：', '、'.join(over_c) if over_c else '无')

print()
print('=== ③ 红线自查（超线项汇总） ===')
print('口径：未半长化章按 v3（章首 4／案例 12／论证 60／可压件 22／反转 800·1000）；'
      '半长化章（章主体 ≤11,000 汉字）按 v4（章首 8／案例 15／论证 55／可压件 25／反转 500·600）'
      '——**占比线必须随章长缩放**：同一段 600 字的开场，在 1.8 万的章里是 3.3%、在 9,300 的章里是 6.5%，'
      '不缩放就会把“成书后的正常章”误报成退步（2026-10-21 半长化改定，见 21-风格范例-架构师书稿 §6.1）')
th = lambda r: (8, 15, 55, press_line(r), 500, 600) if r.get('half') else (4, 12, 60, press_line(r), 800, 1000)
print('章首 >口径：', '、'.join('ch%s %.1f%%（线 %d）' % (r['ch'], pc(r['open'], r['tot']), th(r)[0])
                            for r in rows if pc(r['open'], r['tot']) > th(r)[0]) or '无')
print('案例合计 >口径：', '、'.join('ch%s %.1f%%（线 %d）' % (r['ch'], pc(r['case'], r['tot']), th(r)[1])
                              for r in rows if pc(r['case'], r['tot']) > th(r)[1]) or '无')
print('论证 <口径：', '、'.join('ch%s %.1f%%（线 %d）' % (r['ch'], pc(r['argue'], r['tot']), th(r)[2])
                            for r in rows if pc(r['argue'], r['tot']) < th(r)[2]) or '无')
press = lambda r: pc(r['map'] + r['reversal'] + r['selfcheck'] + r['exercise'] + r['summary'], r['tot'])
print('可压件 >口径（口径B）：', '、'.join('ch%s %.1f%%（线 %d）' % (r['ch'], press(r), th(r)[3])
                                     for r in rows if press(r) > th(r)[3]) or '无')
print('认知反转 >硬线：', '、'.join('ch%s %d（线 %d）' % (r['ch'], r['reversal'], th(r)[5]) for r in rows
                              if r['reversal'] > th(r)[5]) or '无')
print('认知反转 >提示线：', '、'.join('ch%s %d（线 %d）' % (r['ch'], r['reversal'], th(r)[4]) for r in rows
                               if r['reversal'] > th(r)[4]) or '无')
print('案例单块 >700：', '、'.join('ch%s %s' % (r['ch'], '／'.join(str(v) for v in r['big']))
                              for r in rows if r['big']) or '无')
print()
print('注：硬门「同一概念点不得两处各讲一遍」为人工判读，本脚本不判；')
print('    处置顺序＝改口径 → 外移自查＋练习 → 压认知反转 → 去重复 → 才轮到叙事（见 21-风格范例-架构师书稿 §6.1）。')

print()
print('=== ④ §3.3 表行（口径 v3；可直接粘贴进 21-风格范例-架构师书稿 §3.3） ===')
print('| 章 | 总汉字 | 章首% | 案例% | 叙事合计% | 论证% | 核心尾件% | 附属尾件% | 案例块数 | 案例单块最大 |')
print('|---|---|---|---|---|---|---|---|---|---|')
for r in rows:
    core = r['map'] + r['reversal'] + r['criteria']
    tail = r['selfcheck'] + r['exercise'] + r['summary']
    print('| {} | {} | {:.1f} | {:.1f} | {:.1f} | {:.1f} | {:.1f} | {:.1f} | {} | {} |'.format(
        r['ch'], r['tot'], pc(r['open'], r['tot']), pc(r['case'], r['tot']),
        pc(r['open'] + r['case'], r['tot']), pc(r['argue'], r['tot']), pc(core, r['tot']),
        pc(tail, r['tot']), r['case_n'], r['case_max'] or '—'))

# ─────────────────────────────────────────────────────────────────────
# ⑤ 酣畅三查（断点代理；2026-10-23 立，判据见 21-风格范例-架构师书稿 §6.17）
#    性质＝只报不判——断点是读者的事，脚本只把"可能停下来的地方"点出来。
# ─────────────────────────────────────────────────────────────────────


def prose_paras(body):
    """把块正文切成散文段：剔代码块／表格／引用块／列表项（与量尺其余各项同口径）。"""
    out, buf, infence = [], [], False
    for ln in body.split('\n'):
        s = ln.strip()
        if s.startswith('```'):
            infence = not infence
            if buf:
                out.append(' '.join(buf))
                buf = []
            continue
        if infence:
            continue
        head = (not s or s.startswith('|') or s.startswith('>') or s.startswith('- ')
                or s.startswith('* ') or re.match(r'^\d+[.、] ', s))
        if head:
            if buf:
                out.append(' '.join(buf))
                buf = []
            continue
        buf.append(s)
    if buf:
        out.append(' '.join(buf))
    return out


def sentences(p):
    return [x for x in re.split(r'(?<=[。！？])', p) if han(x)]


print()
print('=== ⑤ 酣畅三查（断点代理；只报不判，判据见 21-风格范例-架构师书稿 §6.17） ===')
print('章  跨块重复句  最长长段连排(>100汉字)')
dup_detail = []
for ch, path in chapters(BOOK):
    blks = [(h, prose_paras(b)) for h, b in blocks(path)]
    seen, dups = {}, []
    for bi, (h, ps) in enumerate(blks):
        for p in ps:
            for s in sentences(p):
                key = re.sub(r'[^\u4e00-\u9fff]', '', s)
                if len(key) < 8:
                    continue
                if key in seen and seen[key][0] != bi:
                    dups.append((key, seen[key][1], h))
                seen.setdefault(key, (bi, h))
    cnt = {}
    for key, _, _ in dups:
        cnt[key] = cnt.get(key, 0) + 1
    # 只留"恰好两次"的：出现三次及以上，多是清单里逐条重复的同一问句（结构性，不属重读）
    dups = [d for d in dups if cnt[d[0]] == 1]
    lens = [han(p) for _, ps in blks for p in ps]
    run = best = 0
    for v in lens:
        run = run + 1 if v > 100 else 0
        best = max(best, run)
    print('{}  {:>10}  {:>18}'.format(ch, len(dups), best))
    dup_detail.append((ch, dups))

print()
print('跨块重复句（同一句 ≥8 汉字、恰好出现两次、分属两块）——改法＝删一处，或让它升级为递进：')
found = False
for ch, dups in dup_detail:
    if not dups:
        continue
    found = True
    print('  ch{}'.format(ch))
    for key, a, b in dups[:6]:
        print('    「{}」  {} ↔ {}'.format(key[:28], a[:24], b[:24]))
    if len(dups) > 6:
        print('    ……另有 {} 条'.format(len(dups) - 6))
if not found:
    print('  无')
print()
print('注：长段连排只报不判（各章语体不同）；短段占比自 2026-11-25 起废弃，不再报（段落长度只守 200，见《文风优化规则集》第 5 章）。')
print('    断点五型的诊断与处方见 §6.17，本脚本只覆盖其中两型（重读的跨块重复、断线的节奏）。')

# ─────────────────────────────────────────────────────────────────────
# ⑥ 指代三查（只报不判；2026-10-28 立，判据见 21-风格范例-架构师书稿 §6.19）
#    A 一句里"它／其"≥2（两个候选）｜B 段首句以"它／这／那／该／此"起头（疑跨段承指、无先行）
#    C 同一段里"这／那＋量词"出现两种以上量词（疑一物多量）
#    三查全是候选：A 有可能是并列陈述，B 有可能紧接上一句，C 有可能是两组不同的东西。
# ─────────────────────────────────────────────────────────────────────

PRON = re.compile(r'[它其]')
# ★ 2026-10-28 补丁（表达优化轮第一步·指代）：计数前先剔"其"作复合词素的九词——
#   其他／其余／其中／其实／其次／尤其／与其／及其／极其。它们不是代词，算进去会把 A 型虚高
#   （实测全书 A 203→183 左右，章内最大落差 ch08 6→3）。口径变更留痕见 `21-风格范例-架构师书稿` §6.19。
PRON_STRIP = re.compile(r'(其他|其它|其余|其中|其实|其次|尤其|与其|及其|极其|其一|其二|其三|其四|其五)')
# B 只认"它／其／该"与"这·那＋本书固定量词"起头；"这天／这一章／这种人"这类时间与处所指称不算
#   口径 v3（2026-10-28）：① 去掉"此"字支——"此消彼长／此外／此时"里"此"是词语的一半，不是代词；
#   ② "这·那＋量词"只在**量词后不接名词**时才算（"这一份"是承指，"这份数据模型""这件事""那张单子"
#   中心词都在，是正常指示语）。ch12 实测：11 条里 6 条是这两类假警报。
#   口径 v4（2026-10-28）：补上**数词**——"这三处／那两条／这两种"里数词夹在指示词与量词之间，
#   旧码只认"这+量词"紧挨，全书漏报一大类（ch16 的"这三处还解释一个常见现象"即漏网）。
HEAD_PRON = re.compile(r'^(它|其)|^[这那][一二三四五六七八九十百千几两0-9]?[份件条张处套](?=[的了。，；：、？！是也不才就还只行做说给算是有无])')
# C 只数本书固定量词（件份条张处套）；"这个／那种／这组"是通量词，不承重，不计
MEAS = re.compile(r'[这那][份件条张处套]')

print()
print('=== ⑥ 指代三查（只报不判，判据见 21-风格范例-架构师书稿 §6.19） ===')
print('章   A一句两候选  B段首承指  C段内两种量词')
pron_detail = []
for ch, path in chapters(BOOK):
    a_cnt = b_cnt = 0
    a_samp, b_samp, c_samp = [], [], []
    for _h, body in blocks(path):
        for p in prose_paras(body):
            # ★ 口径 v5（2026-10-28）：C 数的是**量词本身**，不是"这X／那X"两个字符串。
            #   "这份…那份"同是一个"份"，旧码按字符串集合算成两种，ch15 两处全是这一类假警报。
            ms = set(m[-1] for m in MEAS.findall(p))
            if len(ms) >= 2:
                c_samp.append((len(ms), ''.join(sorted(ms)), p))
            for si, s in enumerate(sentences(p)):
                t0 = s.strip()
                t = PRON_STRIP.sub('', t0)      # 剔复合词素后再数，见 PRON_STRIP 注释
                if len(PRON.findall(t)) >= 2:
                    a_cnt += 1
                    if len(a_samp) < 4:
                        a_samp.append(t0)
                # ★ 2026-10-28 口径 v2：B 只查**段首句**（判法原话即"只读这一段第一句"）。
                #   旧码对每句都查，段中间的"它"本有前件，全成假警报（全书 294→约百句）。
                if si == 0 and HEAD_PRON.match(t):
                    b_cnt += 1
                    if len(b_samp) < 4:
                        b_samp.append(t0)
    print('{}  {:>12}  {:>12}  {:>16}'.format(ch, a_cnt, b_cnt, len(c_samp)))
    pron_detail.append((ch, a_samp, b_samp, c_samp))

print()
print('候选逐条（每型每章最多 4 条；C 型最多 3 条）——改法＝代回名字、按量词表归一、断成两句：')
any_hit = False
for ch, a_samp, b_samp, c_samp in pron_detail:
    if not (a_samp or b_samp or c_samp):
        continue
    any_hit = True
    print('  ch{}'.format(ch))
    for s in a_samp:
        print('    A 两个候选：「{}」'.format(s[:44]))
    for s in b_samp:
        print('    B 段首承指：「{}」'.format(s[:44]))
    for n, ms, p in c_samp[:3]:
        print('    C 段内 {} 种量词（{}）：「{}」'.format(n, ms, p[:40]))
if not any_hit:
    print('  无')
print()
print('注：三查只把"可能让读者停下来算这是哪一个"的地方点出来，判不判在人；')
print('    四型、固定量词表与三条判法（回指法／换量词法／数词检验）见 §6.19。')
print('    B 型最宽（段首以"它／其／这·那＋量词"起头的句子都算候选）——逐条过时只问一句：')
print('    只读这一段第一句，读者知不知道"它"是什么；知道就过，不知道才改。')

# ─────────────────────────────────────────────────────────────────────
# ⑥-detail 逐条清单（2026-10-28 加，供表达优化轮第一步施工）
#   用法：`python 00-风格参考-量尺.py --pron 10`
#   与 ⑥ 同一套正则、同一套散文段口径；差别只是**不截断**：按节列全，带节题。
#   清单仍是"候选"——判不判在人，判法见 §6.19 三条。
# ─────────────────────────────────────────────────────────────────────
if '--pron' in sys.argv:
    i = sys.argv.index('--pron')
    want = sys.argv[i + 1].strip() if len(sys.argv) > i + 1 else ''
    target = None
    for _ch, _path in chapters(BOOK):
        if _ch == want.zfill(2):
            target = (_ch, _path)
    print()
    if not target:
        print('--pron 用法：--pron 10（两位章号）；未找到该章，候选清单未出。')
    else:
        _ch, _path = target
        n_a = n_b = n_c = 0
        print('=== ⑥-detail ch{} 指代候选逐条（按节；A 一句两候选／B 段首承指／C 段内两种量词） ==='.format(_ch))
        for _title, _body in blocks(_path):
            _hits = []
            for _p in prose_paras(_body):
                _ms = set(m[-1] for m in MEAS.findall(_p))
                if len(_ms) >= 2:
                    n_c += 1
                    _hits.append(('C', ''.join(sorted(_ms)), _p))
                for _si, _s in enumerate(sentences(_p)):
                    _t0 = _s.strip()
                    _t = PRON_STRIP.sub('', _t0)
                    if len(PRON.findall(_t)) >= 2:
                        n_a += 1
                        _hits.append(('A', '', _t0))
                    if _si == 0 and HEAD_PRON.match(_t):
                        n_b += 1
                        _hits.append(('B', '', _t0))
            if _hits:
                print()
                print('【{}】'.format(_title.strip() or '（无题）'))
                for _typ, _ms, _s in _hits:
                    _tag = '[{}]'.format(_typ) + ('（{}）'.format(_ms) if _ms else '')
                    print('  {} {}'.format(_tag, _s[:150]))
        print()
        print('ch{} 合计：A {} 句｜B {} 句｜C {} 段（与 ⑥ 同口径，未截断）'.format(_ch, n_a, n_b, n_c))


# ─────────────────────────────────────────────────────────────────────
# ⑦ 四项基线（§3.4）与术语化比喻（§3.5）——2026-12-06 补，口径见 21 号 §二
#    段长／句长／带人带例／破折号：直接复用同目录 00-四项对表.py 的 analyse()，
#    与手册尺同一口径；句只以「。」断。
#    明喻：像／如同／好比／好像／仿佛／犹如／宛如／相当于／无异于／恰似／就像／似的；
#          "像"作图像／想象等词素时不计。术语化比喻：§3.5 的 39 词表。
#    密度分母＝章主体汉字（同 ①，剔参考文献与版本变更记录）。
# ─────────────────────────────────────────────────────────────────────
import importlib.util

_spec = importlib.util.spec_from_file_location('four', os.path.join(BOOK, '00-四项对表.py'))
_four = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_four)

SIM = ['如同', '好比', '好像', '仿佛', '犹如', '宛如', '相当于', '无异于', '恰似', '就像', '似的', '像']
SIM_SKIP = ['图像', '想象', '印象', '像素', '影像', '镜像', '偶像', '头像', '肖像', '画像',
            '录像', '摄像', '像样', '像话', '不像话']
TERMS = ('尺子 标尺 地基 基座 承重柱 闸门 免疫系统 流水线 工位 工件 法庭 地图 枢纽 锚点 '
         '投影 抽屉 骨架 枝干 枝梢 叶节点 接缝 过滤器 门槛 镜照 杠杆 方向盘 承重件 '
         '看门人 试金石 冰山 菜谱 掌舵 划桨 力量倍增器 磨边 分形 传送带 里程桩 收费站').split()


def sim_count(t):
    x = t
    for w in SIM_SKIP:
        x = x.replace(w, '')
    return sum(x.count(w) for w in SIM)


def term_count(t):
    return sum(len(re.findall(w, t)) for w in TERMS)


print()
print('=== ⑦ 四项基线（§3.4）与术语化比喻（§3.5；段长／句长／带人／破折同 00-四项对表.py） ===')
print('章  段中位  句中位  破折‰  明喻‰  术语化‰  带人例%')
base_rows = []
term_word_total = {w: 0 for w in TERMS}
term_chapter_sets = []
for ch, path in chapters(BOOK):
    bodies = []
    for h, body in blocks(path):
        if any(k in h for k in SKIP):
            continue
        bodies.append(body)
    body = '\n'.join(bodies)
    total = han(body)
    fr = _four.analyse(path)
    simd = sim_count(body) / total * 1000 if total else 0
    termd = term_count(body) / total * 1000 if total else 0
    person = 100.0 * fr['hit'] / max(1, fr['n'])
    dash = 1000.0 * fr['dash'] / max(1, fr['total'])
    base_rows.append(dict(ch=ch, pmed=fr['p_med'], smed=fr['s_med'],
                          dash=dash, simd=simd, termd=termd, person=person,
                          total=total, term=term_count(body)))
    cnt = 0
    for w in TERMS:
        c = len(re.findall(w, body))
        term_word_total[w] += c
        if c >= 3:
            cnt += 1
    term_chapter_sets.append((ch, cnt))
    print('{}  {:>5d}  {:>6d}  {:>5.2f}  {:>5.2f}  {:>7.2f}  {:>6.0f}'.format(
        ch, fr['p_med'], fr['s_med'], dash, simd, termd, person))

bmed = lambda k: statistics.median([r[k] for r in base_rows])
print('—' * 62)
print('中位：段长 {:.0f}｜句长 {:.0f}｜破折 {:.2f}‰｜明喻 {:.2f}‰｜术语化 {:.2f}‰｜带人例 {:.0f}%'.format(
    bmed('pmed'), bmed('smed'), bmed('dash'), bmed('simd'), bmed('termd'), bmed('person')))
print('区间：段长 {:.0f}～{:.0f}｜句长 {:.0f}～{:.0f}｜破折 {:.2f}～{:.2f}‰｜明喻 {:.2f}～{:.2f}‰｜术语化 {:.2f}～{:.2f}‰｜带人例 {:.0f}～{:.0f}%'.format(
    min(r['pmed'] for r in base_rows), max(r['pmed'] for r in base_rows),
    min(r['smed'] for r in base_rows), max(r['smed'] for r in base_rows),
    min(r['dash'] for r in base_rows), max(r['dash'] for r in base_rows),
    min(r['simd'] for r in base_rows), max(r['simd'] for r in base_rows),
    min(r['termd'] for r in base_rows), max(r['termd'] for r in base_rows),
    min(r['person'] for r in base_rows), max(r['person'] for r in base_rows)))
print('术语化比喻：命中 {} 次｜章主体汉字 {}｜全书密度 {:.2f}‰｜中位 {:.2f}‰'.format(
    sum(r['term'] for r in base_rows), sum(r['total'] for r in base_rows),
    sum(r['term'] for r in base_rows) / sum(r['total'] for r in base_rows) * 1000,
    bmed('termd')))
print('命中 ≥10 次的词：{} 个；单章并用 ≥3 次最多：{}'.format(
    sum(1 for v in term_word_total.values() if v >= 10),
    '／'.join('ch{} {} 套'.format(ch, n) for ch, n in sorted(term_chapter_sets, key=lambda x: -x[1])[:3])))
print('词频前十五：' + '、'.join('{} {}'.format(w, c) for w, c in
                              sorted(term_word_total.items(), key=lambda x: -x[1])[:15] if c))
