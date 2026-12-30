# -*- coding: utf-8 -*-
"""按 61 各用例人工核对动作读取夹具与构件文本并打印读数。用法：python 核算.py <tc编号>"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
JOB = Path(__file__).resolve().parent
SAMPLE = JOB / "样例-重做"
COMP = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-09 阶段一执行规程与阶段表"
GJ07 = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-07 步骤卡与提示渲染件"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def split_tables(text: str):
    """返回 [(节名, 表头列表, 数据行数)]，节名取最近的 # 标题。"""
    tables = []
    section = ""
    cur = None
    for line in text.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip()
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(c and set(c) <= set("-: ") for c in cells):
                continue
            if cur is None:
                cur = (section, cells, 0)
            else:
                cur = (cur[0], cur[1], cur[2] + 1)
        else:
            if cur is not None:
                tables.append(cur)
                cur = None
    if cur is not None:
        tables.append(cur)
    return tables


def tc01():
    text = read(COMP / "01-阶段一执行规程.md")
    rows = [l for l in text.splitlines() if re.match(r"^\| 1-\d ", l)]
    ids = [r.split("|")[1].strip() for r in rows]
    print("第2节步骤表行数：", len(rows))
    print("步骤编号：", "、".join(ids))
    for r in rows:
        cells = [c.strip() for c in r.strip("|").split("|")]
        print(f"  {cells[0]} {cells[1]}：输入文档「{cells[4]}」/ 输出文档「{cells[5]}」非空={bool(cells[4] and cells[5])}")
    print("编号连续 1-1 至 1-9：", ids == [f"1-{i}" for i in range(1, 10)])
    m = re.search(r"步骤范围 \| ([^|]+)\|", text)
    print("第1节步骤范围：", m.group(1).strip() if m else "未找到")
    print("正文含 EP-02：", "EP-02" in text, "；含 修订：", "修订" in text)


def parse_exec(path: Path):
    text = read(path)
    parts = re.split(r"^## 步骤 ", text, flags=re.M)[1:]
    out = []
    for part in parts:
        head = part.splitlines()[0].strip()
        sid = head.split()[0]
        segs = [l for l in part.splitlines() if l.startswith("- ") and l.split("：")[0][2:] in
                ("输入接收", "处理与内容生成", "结果记录回执")]
        out.append((sid, segs))
    return out


def tc02():
    rec = parse_exec(SAMPLE / "跳步记录/阶段一执行记录.md")
    print("跳步样例步骤数：", len(rec))
    print("步骤编号：", "、".join(s for s, _ in rec))
    expect = [f"1-{i}" for i in range(1, 10)]
    have = [s for s, _ in rec]
    missing = [s for s in expect if s not in have]
    print("缺失步骤：", "、".join(missing) if missing else "无")
    for s, segs in rec:
        names = [l[2:].split("：")[0] for l in segs]
        print(f"  步骤 {s} 段数 {len(segs)}：{'、'.join(names)}")
    short = [s for s, segs in rec if len(segs) != 3]
    print("段数不足 3 段的步骤：", "、".join(short) if short else "无")
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第2节载三段处理：", "输入接收、处理与内容生成、结果记录回执三段处理" in src)
    print("规程第4节载跳步次数：", "跳步次数 0 次" in src)


def tc03():
    rec = parse_exec(SAMPLE / "合规执行记录/阶段一执行记录.md")
    print("合规样例步骤数：", len(rec))
    print("步骤编号：", "、".join(s for s, _ in rec))
    print("编号连续 1-1 至 1-9：", [s for s, _ in rec] == [f"1-{i}" for i in range(1, 10)])
    total_seg = sum(len(segs) for _, segs in rec)
    print("各步段数：", "、".join(f"{s}={len(segs)}" for s, segs in rec))
    print("总段数：", total_seg, "；跳步次数：", 0 if [s for s, _ in rec] == [f"1-{i}" for i in range(1, 10)] else 1)


def tc04():
    all_tpl = split_tables(read(COMP / "02-阶段表模板.md"))
    tpl = all_tpl[:15]
    print("模板 02 共", len(all_tpl), "张表：模板 D-5-6 产出模板 15 张，第 2 节读据记录表 1 张")
    out = split_tables(read(SAMPLE / "题旨与依据/题旨与依据.md"))
    print("D-5-6 模板表数：", len(tpl), "；产出样例表数：", len(out))
    bad = 0
    for i, (a, b) in enumerate(zip(tpl, out), 1):
        same = a[0] == b[0] and a[1] == b[1]
        if not same:
            bad += 1
        print(f"表{i} 节「{a[0]}」列数{len(a[1])} 表头一致={same}")
        if not same:
            print("  模板：", a[0], a[1])
            print("  样例：", b[0], b[1])
    print("表头不一致表数：", bad)
    print("题旨链各表列名：")
    for i, (sec, head, n) in enumerate(tpl[:8], 1):
        print(f"  T{i} {sec}：{' | '.join(head)}（模板数据行数 {n}）")


def tc05():
    tpl = split_tables(read(COMP / "02-阶段表模板.md"))[:15]
    out = split_tables(read(SAMPLE / "缺读据/题旨与依据.md"))
    print("模板 D-5-6 表数：", len(tpl), "；缺读据产出表数：", len(out))
    sec_tpl = sorted(set(t[0] for t in tpl))
    sec_out = sorted(set(t[0] for t in out))
    print("模板节名：", "、".join(sec_tpl))
    print("样例节名：", "、".join(sec_out))
    ren = [s for s in sec_tpl if s not in sec_out]
    print("节名（表名）改名：", len(ren), "处：", "、".join(f"「{s}」改为「{'题旨链表' if s == '题旨链' else '?'}」" for s in ren))
    col_diffs = []
    for i, (a, b) in enumerate(zip(tpl, out), 1):
        if a[1] != b[1]:
            col_diffs.append(f"表{i} 表头列名不符：模板 {a[1]} 样例 {b[1]}")
    print("列名差异：", len(col_diffs), "处")
    for d in col_diffs:
        print("  " + d)
    indiff = sum(1 for a, b in zip(tpl, out) if a[0] != b[0] or a[1] != b[1])
    print("受影响表数：", indiff)
    rec = split_tables(read(SAMPLE / "缺读据/读据记录表.md"))
    print("缺读据记录表表头：", rec[0][1])
    head = rec[0][1]
    need = ["步骤编号", "文件路径", "行段起止", "读入句数"]
    miss = [c for c in need if c not in head]
    print("缺读据项：", "、".join(miss) if miss else "无")
    print("模板读据记录表表头：", split_tables(read(COMP / "02-阶段表模板.md"))[-1][1])


def tc06():
    tbl = split_tables(read(SAMPLE / "读据记录/读据记录表.md"))[0]
    head, n = tbl[1], tbl[2]
    print("读据记录表表头：", head, "；数据行数：", n)
    rows = []
    in_tbl = False
    for line in read(SAMPLE / "读据记录/读据记录表.md").splitlines():
        if line.startswith("|---"):
            in_tbl = True
            continue
        if in_tbl and line.startswith("|"):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    ok = 0
    for r in rows:
        complete = len(r) == 4 and all(r)
        ok += 1 if complete else 0
        print(f"  {r[0]}：路径「{r[1]}」行段「{r[2]}」读入句数「{r[3]}」齐全={complete}")
    print(f"三项齐全份数：{ok}/{len(rows)}；齐全率={ok}/{len(rows)}")
    print("规程第3节载读据 3 项：", "文件路径、行段起止与读入句数 3 项" in read(COMP / "01-阶段一执行规程.md"))


def tc07():
    rows = [json.loads(l) for l in read(SAMPLE / "交付记录/试运行20步交付记录.jsonl").splitlines() if l.strip()]
    total = len(rows)
    ok = sum(1 for r in rows if r["一次合格"])
    rate = ok * 100.0 / total
    print(f"试运行交付记录 {total} 条；一次合格 {ok} 条；一次合格率 {rate:.1f}%")
    print("门槛 ≥95%：", rate >= 95.0, "；判定：", "通过" if rate >= 95.0 else "未通过，修改后重做")


def tc08():
    rows = [json.loads(l) for l in read(SAMPLE / "合格率不足/交付记录.jsonl").splitlines() if l.strip()]
    total = len(rows)
    ok = sum(1 for r in rows if r["一次合格"])
    rate = ok * 100.0 / total
    print(f"步骤 1-3 交付记录 {total} 条；一次合格 {ok} 条；一次合格率 {rate:.1f}%")
    print("门槛 ≥95%：", rate >= 95.0, "；按规程第5节判定：", "未通过，修改后重做" if rate < 95.0 else "通过")
    t = read(SAMPLE / "合格率不足/判定与重做记录.md")
    print("样例判定与重做记录含「判未通过」：", "判未通过" in t, "；含「重做」：", "重做" in t)
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第5节原文：", [l for l in src.splitlines() if l.startswith("本阶段各步骤一次合格率")][0])


def tc09():
    rows = [json.loads(l) for l in read(SAMPLE / "交付记录/阶段一各步骤交付记录.jsonl").splitlines() if l.strip()]
    groups = {}
    for r in rows:
        groups.setdefault(r["步骤编号"], []).append(r["一次合格"])
    below = []
    for sid in sorted(groups):
        vals = groups[sid]
        ok = sum(1 for v in vals if v)
        rate = ok * 100.0 / len(vals)
        flag = rate < 95.0
        if flag:
            below.append(sid)
        print(f"  步骤 {sid}：一次合格 {ok}/{len(vals)} = {rate:.1f}% {'低于门槛，判未通过重做' if flag else '达标'}")
    print("低于门槛步数：", len(below), "：", "、".join(below) if below else "无")


def tc12():
    rows = [json.loads(l) for l in read(SAMPLE / "异常记录/异常记录10次.jsonl").splitlines() if l.strip()]
    total = len(rows)
    inter = sum(1 for r in rows if r["拦截"])
    complete = sum(1 for r in rows if r["记录完整"])
    default_pass = sum(1 for r in rows if r["默认放行"])
    resp = [r["响应分钟"] for r in rows]
    print(f"异常记录 {total} 条；拦截 {inter} 条，拦截率 {inter * 100.0 / total:.1f}%")
    print(f"记录完整 {complete} 条，完整率 {complete * 100.0 / total:.1f}%")
    print(f"响应分钟：{resp}；最大响应 {max(resp)} 分钟，≤5 分钟：{max(resp) <= 5}")
    print(f"默认放行 {default_pass} 次")


def tc13():
    print("GJ-07 阶段一步骤卡 1-1 至 1-9 核对：")
    for i in range(1, 10):
        p = GJ07 / "步骤卡" / f"1-{i}.md"
        print(f"  1-{i}.md 存在={p.is_file()}")
    print("GJ-07 步骤卡索引步数：", json.loads(read(GJ07 / "步骤卡索引.json"))["count"])
    idx = json.loads(read(GJ07 / "步骤卡索引.json"))
    s1 = [s["id"] for s in idx["steps"] if s["stage"] == "1"]
    print("索引阶段一步骤编号：", "、".join(s1))
    src = read(COMP / "01-阶段一执行规程.md").splitlines()
    print("规程第2节第26行：", src[25])
    print("规程第7节第59行：", src[58])


def tc14():
    cards = SAMPLE / "缺卡/步骤卡"
    print("缺卡样例步骤卡文件数：", len(list(cards.glob("*.md"))))
    miss = [f"1-{i}.md" for i in range(1,10) if not (cards / f"1-{i}.md").is_file()]
    print("阶段一 1-1 至 1-9 缺卡：", "、".join(miss) if miss else "无")
    print("其余阶段卡 1-9 之外在册：", sum(1 for p in cards.glob("*.md") if p.stem != "1-9"))
    print("规程第7节第59行：", read(COMP / "01-阶段一执行规程.md").splitlines()[58])


def _line(no: int) -> str:
    return read(COMP / "01-阶段一执行规程.md").splitlines()[no - 1]


def _kw(text: str, words):
    return "；".join(f"「{w}」{text.count(w)} 次" for w in words)


def tc10():
    t = read(SAMPLE / "异常记录/异常处置记录.md")
    print("样例异常处置记录字段：")
    for l in t.splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第55行原文：", _line(55))
    print("规程检索：", _kw(src, ["停步拦截", "修复后重试", "不默认放行", "拦截率 100%", "记录完整率 100%"]))


def tc11():
    t = read(SAMPLE / "默认放行/异常处置记录.md")
    print("样例默认放行记录字段：")
    for l in t.splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第55行原文：", _line(55))
    print("规程检索：", _kw(src, ["默认放行次数 0 次", "不默认放行"]))
    print("检出默认放行次数：", t.count("| 是否默认放行 | 是 |"))


def tc15():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第60行原文：", _line(60))
    print("含「同一文档同一时间只放行一个写者」：", "同一文档同一时间只放行一个写者" in src)
    print("样例批次占用状态：", read(SAMPLE / "批次放行/批次占用状态.json").replace("\n", " "))
    print("样例放行与占用回执：")
    for l in read(SAMPLE / "批次放行/放行与占用回执.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc16():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第60行原文：", _line(60))
    print("含「批次被占用时拒绝写入并提示占用者，记录拒绝事件」：", "批次被占用时拒绝写入并提示占用者，记录拒绝事件" in src)
    print("规程检索：", _kw(src, ["拒绝写入", "提示占用者", "拒绝事件"]))
    print("样例批次占用状态：", read(SAMPLE / "占用中/批次占用状态.json").replace("\n", " "))
    print("样例写入请求：")
    for l in read(SAMPLE / "占用中/写入请求.md").splitlines():
        if l.startswith("- "):
            print("  " + l)


def tc17():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第61行原文：", _line(61))
    print("含「检查读数、退出码与检查回执」：", "检查读数、退出码与检查回执" in src)
    print("含「退出码 0 通过、1 有命中或拦截、2 参数或运行错误」：", "退出码 0 通过、1 有命中或拦截、2 参数或运行错误" in src)
    print("样例检查项与判据参数：", read(SAMPLE / "通过态/检查项与判据参数.json").replace("\n", " "))
    print("样例检查回执：")
    for l in read(SAMPLE / "通过态/检查回执.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc18():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第61行原文：", _line(61))
    print("含「有命中或报错按未通过停在当前步骤，主笔修复后重试」：", "有命中或报错按未通过停在当前步骤，主笔修复后重试" in src)
    print("含「1 有命中或拦截」：", "1 有命中或拦截" in src)
    t = read(SAMPLE / "命中态/阶段一产出.md")
    print("样例阶段一产出空主题名称行数：", t.count("| 主题名称 |  | 1-1 |"))
    print("样例检查回执：")
    for l in read(SAMPLE / "命中态/检查回执.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc19():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第63行原文：", _line(63))
    print("含「独立审查回执、发现项与必改项」：", "独立审查回执、发现项与必改项" in src)
    print("含「回执五要素齐全；作者不参与审查」：", "回执五要素齐全；作者不参与审查" in src)
    d = SAMPLE / "审查齐全"
    for name in ["版本冻结正文.md", "生成说明.md", "改前备份.md", "判据清单.md", "过程件.md", "独立审查回执.md"]:
        print(f"  样例 {name} 存在={(d / name).is_file()}")
    print("样例独立审查回执：")
    for l in read(d / "独立审查回执.md").splitlines():
        if l.startswith("| ") and "---" not in l and "要素" not in l:
            print("  " + l)
        if l.startswith("- 作者"):
            print("  " + l)


def tc20():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第63行原文：", _line(63))
    print("含「缺回执或必改项未清零时停在当前步骤」：", "缺回执或必改项未清零时停在当前步骤" in src)
    print("规程检索：", _kw(src, ["必改项", "清零", "停在当前步骤"]))
    print("样例独立审查回执：")
    for l in read(SAMPLE / "审查缺项/独立审查回执.md").splitlines():
        if l.startswith("| ") and "---" not in l and "要素" not in l:
            print("  " + l)


def tc21():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第62行原文：", _line(62))
    print("含「写入确认与存储路径」：", "写入确认与存储路径" in src)
    print("含「按文档、阶段、步骤三级索引存放」：", "按文档、阶段、步骤三级索引存放" in src)
    print("规程第66行原文：", _line(66))
    print("样例写入确认与存储路径：")
    for l in read(SAMPLE / "过程记录/写入确认与存储路径.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc22():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第62行原文：", _line(62))
    print("含「写入失败时停在当前步骤并保留临时文件」：", "写入失败时停在当前步骤并保留临时文件" in src)
    print("规程检索：", _kw(src, ["写入失败", "保留临时文件", "临时文件"]))
    print("样例写入失败记录：")
    for l in read(SAMPLE / "写入失败/写入失败记录.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc23():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第64行原文：", _line(64))
    print("含「输出确认记录与答复状态」：", "确认记录与答复状态" in src)
    print("含「确认人实名与五项字段齐全」：", "确认人实名与五项字段齐全" in src)
    print("样例确认记录：")
    for l in read(SAMPLE / "确认齐全/确认记录.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def tc24():
    src = read(COMP / "01-阶段一执行规程.md")
    print("规程第64行原文：", _line(64))
    print("含「无确认或确认人否决时停在当前关口」：", "无确认或确认人否决时停在当前关口" in src)
    print("规程检索：", _kw(src, ["否决", "停在当前关口"]))
    print("样例确认记录：")
    for l in read(SAMPLE / "无确认/确认记录.md").splitlines():
        if l.startswith("| ") and "---" not in l and "字段" not in l:
            print("  " + l)


def main() -> None:
    fn = {"tc01": tc01, "tc02": tc02, "tc03": tc03, "tc04": tc04, "tc05": tc05,
          "tc06": tc06, "tc07": tc07, "tc08": tc08, "tc09": tc09, "tc10": tc10,
          "tc11": tc11, "tc12": tc12, "tc13": tc13, "tc14": tc14, "tc15": tc15,
          "tc16": tc16, "tc17": tc17, "tc18": tc18, "tc19": tc19, "tc20": tc20,
          "tc21": tc21, "tc22": tc22, "tc23": tc23, "tc24": tc24}[sys.argv[1]]
    fn()


if __name__ == "__main__":
    main()
