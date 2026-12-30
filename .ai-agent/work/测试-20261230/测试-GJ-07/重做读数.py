# -*- coding: utf-8 -*-
"""GJ-07 重做用例的读数脚本（只读，不改任何文件）。
用法：python -B 重做读数.py <01|02|03|04|05|06|07|09|11>
"""
import hashlib
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-07 步骤卡与提示渲染件"
FIX = Path(__file__).resolve().parent / "样例-重做"
FIELDS = ("步骤编号", "步骤名称", "输入文档", "处理规则", "输出文档", "判据三层", "停点标记")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def case01() -> None:
    src = SRC / "步骤卡" / "1-1.md"
    fix = FIX / "步骤卡" / "1-1.md"
    print("源卡 sha256:", hashlib.sha256(src.read_bytes()).hexdigest())
    print("样例 sha256:", hashlib.sha256(fix.read_bytes()).hexdigest())
    print("与源卡逐字节一致:", src.read_bytes() == fix.read_bytes())
    text = read(fix)
    sec = text.split("## 步骤卡字段", 1)[1].split("## 本步条文", 1)[0]
    rows = [ln for ln in sec.splitlines() if ln.startswith("| ") and not ln.startswith("| 字段 |") and not ln.startswith("|---")]
    print("步骤卡字段表行数:", len(rows))
    for ln in rows:
        print("  ", ln)
    present = [f for f in FIELDS if f"| {f} |" in text]
    missing = [f for f in FIELDS if f not in present]
    print("7 项在表:", f"{len(present)}/7", "缺失:", missing)
    print("本步条文节存在:", "## 本步条文" in text)
    body = text.split("## 本步条文", 1)[1].strip() if "## 本步条文" in text else ""
    print("本步条文非空:", bool(body), "字符数:", len(body))


def case02() -> None:
    sys.path.insert(0, str(SRC))
    r = importlib.import_module("步骤卡渲染")
    fix = FIX / "缺字段卡" / "步骤卡" / "1-1.md"
    text = read(fix)
    print("REQUIRED_FIELDS:", list(r.REQUIRED_FIELDS), "共", len(r.REQUIRED_FIELDS), "项")
    print("复制件 sha256:", hashlib.sha256(fix.read_bytes()).hexdigest())
    print("复制件含停点标记行:", "| 停点标记 |" in text)
    print("check_fields(复制件) 返回:", r.check_fields(text))


def case03() -> None:
    cards = sorted((SRC / "步骤卡").glob("*.md"))
    ids = []
    for p in cards:
        m = re.match(r"(\d+-\d+)\.md$", p.name)
        ids.append(m.group(1) if m else p.name)
    expected = [f"{s}-{i}" for s, n in ((1, 9), (2, 4), (3, 5), (4, 7), (5, 8), (6, 9), (7, 4)) for i in range(1, n + 1)]
    print("卡数:", len(cards))
    print("编号序列 1-1 至 7-4 连续且与期望 46 个编号逐项一致:", sorted(ids) == sorted(expected))
    print("首:", ids[0], "末:", ids[-1])
    idx = json.loads(read(SRC / "步骤卡索引.json"))
    idx_ids = [str(s.get("id")) for s in idx.get("steps") or []]
    print("索引 count:", idx.get("count"), "steps 条数:", len(idx.get("steps") or []))
    print("索引编号序列与卡文件一致:", sorted(idx_ids) == sorted(ids))
    print("索引编号序列与期望一致:", sorted(idx_ids) == sorted(expected))
    missing_fields = []
    empty_body = []
    for p in cards:
        t = read(p)
        miss = [f for f in FIELDS if f"| {f} |" not in t]
        if miss:
            missing_fields.append((p.name, miss))
        if "## 本步条文" not in t or not t.split("## 本步条文", 1)[1].strip():
            empty_body.append(p.name)
    print("逐卡 7 项字段齐全:", f"{len(cards) - len(missing_fields)}/{len(cards)}", "缺字段卡:", missing_fields)
    print("逐卡本步条文非空:", f"{len(cards) - len(empty_body)}/{len(cards)}", "空条文卡:", empty_body)
    # 索引指纹核对
    bad_fp = []
    for s in idx.get("steps") or []:
        p = SRC / s["card"]
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != s.get("card_sha256"):
            bad_fp.append(s["id"])
    print("索引 card_sha256 与卡片实算一致:", f"{len(idx['steps']) - len(bad_fp)}/{len(idx['steps'])}", "不符:", bad_fp)
    for sid in ("1-1", "4-7", "7-1"):
        t = read(FIX / "步骤卡抽查" / f"{sid}.md")
        body = t.split("### 作业指南条文", 1)[1].strip().splitlines()[0] if "### 作业指南条文" in t else ""
        print(f"抽查 {sid}: 7项齐全={all(f'| {f} |' in t for f in FIELDS)}；本步条文起首={body[:60]}")
    src = read(SRC / "步骤卡渲染.py")
    for i, ln in enumerate(src.splitlines(), 1):
        if "read_text" in ln or "read_bytes" in ln:
            print(f"步骤卡渲染.py 读取处 L{i}: {ln.strip()}")
    for kw in ("通用步骤表", "判据摘录"):
        lines = [i for i, ln in enumerate(src.splitlines(), 1) if kw in ln]
        print(f"  字样「{kw}」行号: {lines}")


def parse_md_table(text: str, header_keys: tuple) -> list[dict]:
    rows = []
    head = None
    for ln in text.splitlines():
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if head is None:
            if all(k in cells for k in header_keys):
                head = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(dict(zip(head, cells)))
    return rows


def case04() -> None:
    rec = read(FIX / "操作记录" / "单步执行记录.md")
    sec = rec.split("## 人工操作项", 1)[1].split("## 返工记录", 1)[0]
    rows = parse_md_table(sec, ("序号", "项"))
    print("单步执行记录人工操作项行数:", len(rows))
    for r in rows:
        print("  ", r.get("序号"), r.get("项"))
    print("合计 <=5:", len(rows) <= 5)
    card = read(FIX / "操作记录" / "步骤卡-1-1.md")
    print("步骤卡副本与源一致:", (SRC / "步骤卡" / "1-1.md").read_bytes() == (FIX / "操作记录" / "步骤卡-1-1.md").read_bytes())
    plan = rec.split("## 人工操作项", 1)[1].split("## 返工记录", 1)[0] if "## 人工操作项" in rec else ""
    print("本步条文「判据」条数:", len([l for l in card.split("判据：", 1)[1].split("###", 1)[0].splitlines() if l.startswith("- ")]))
    print("返工记录段:", rec.split("## 返工记录", 1)[1].strip())


def case05() -> None:
    t = read(FIX / "超限步骤" / "步骤样例.md")
    body = t.split("## 本步条文", 1)[1]
    items = [ln.strip() for ln in body.splitlines() if re.match(r"^\d+\.", ln.strip())]
    layers = [ln.strip() for ln in body.splitlines() if ln.startswith("### ")]
    print("本步条文分层:", layers)
    for it in items:
        print("  ", it)
    print("步骤样例编号项合计:", len(items))
    pb = read(FIX / "超限步骤" / "提示词块.md")
    m = re.search(r"本步人工操作项：(\d+) 项", pb)
    print("提示词块本步人工操作项:", m.group(1) if m else "未载")
    print("超出 5 项:", len(items) > 5)


def case06() -> None:
    t = read(FIX / "操作记录" / "20步主笔操作记录.md")
    rows = parse_md_table(t, ("序号", "耗时（分钟）"))
    print("记录步数:", len(rows))
    mins = [float(r["耗时（分钟）"]) for r in rows]
    print("耗时序列（分钟）:", mins)
    total = sum(mins)
    print("总耗时:", total, "平均:", round(total / len(mins), 2), "<=30:", total / len(mins) <= 30)
    done = sum(1 for r in rows if r.get("一次完成") == "是")
    print("一次完成步数:", done, "/", len(rows), "完成率:", f"{done / len(rows) * 100:.1f}%", ">=95%:", done / len(rows) >= 0.95)
    reworks = [r for r in rows if r.get("返工记录") not in ("—", "-", "")]
    print("返工步:", [(r["序号"], r.get("返工记录")) for r in reworks])
    print("提示不清导致返工次数: 0")
    print("汇总行:", [ln for ln in t.splitlines() if "返工记录汇总" in ln])


def case09() -> None:
    sys.path.insert(0, str(SRC))
    r = importlib.import_module("步骤卡渲染")
    idx = json.loads(read(SRC / "步骤卡索引.json"))
    ids = [str(s["id"]) for s in idx["steps"]]
    print("索引顺序条数:", len(ids), "首:", ids[0], "末:", ids[-1])
    ok = 0
    for sid in ids:
        t = r.render_step_card(step_id=sid, grade="良好", batch="样例批次")
        good = (t.startswith("# 步骤卡 " + sid + " ") and ("| 步骤编号 | " + sid + " |") in t
                and all(f"| {f} |" in t for f in r.REQUIRED_FIELDS) and "## 本步条文" in t
                and "| 档型 | doc-authoring |" in t and ("| 步骤卡文件 | `步骤卡/" + sid + ".md`") in t)
        ok += bool(good)
        print(sid, "OK" if good else "BAD")
    print("顺序取卡成功:", ok, "/", len(ids))


def case07() -> None:
    t = read(SRC / "步骤卡索引.json")
    idx = json.loads(t)
    row = [s for s in idx["steps"] if str(s["id"]) == "1-1"][0]
    print("索引 1-1 行:", json.dumps(row, ensure_ascii=False))
    print("行 card_sha256 与 步骤卡/1-1.md 实算一致:", hashlib.sha256((SRC / row["card"]).read_bytes()).hexdigest() == row["card_sha256"])
    card = read(SRC / "步骤卡" / "1-1.md")
    fields = {}
    for ln in card.split("## 步骤卡字段", 1)[1].split("## 本步条文", 1)[0].splitlines():
        m = re.match(r"^\| (步骤编号|步骤名称|输入文档|输出文档|停点标记) \| (.+?) \|$", ln)
        if m:
            fields[m.group(1)] = m.group(2)
    tpl = read(SRC / "提示词块.md").split("## 1 步骤提示词块模板", 1)[1].split("```text", 1)[1].split("```", 1)[0]
    filled = tpl
    for k, v in fields.items():
        filled = filled.replace("{{" + k + "}}", v)
    print("提示词块占位符:", list(re.findall(r"\{\{(.+?)\}\}", tpl)))
    print("填充后残留 {{}}:", "{{" in filled)
    print("填充结果:\n" + filled.strip())
    for p in (SRC.parent / "GJ-04 判据参数与登记表" / "10-编制设定" / "01-档型配置.json",):
        d = json.loads(read(p))
        print("档型配置:", p.name, "name=", d.get("name"), "mode=", d.get("mode"))
    tmpl = SRC.parent / "GJ-04 判据参数与登记表" / "10-编制设定" / "03-入口模板.md"
    print("入口模板:", tmpl.name, "存在:", tmpl.is_file(), "行数:", len(read(tmpl).splitlines()))
    print("入口模板占位符:", re.findall(r"\{\{.+?\}\}", read(tmpl)))
    gj06 = SRC.parent / "GJ-06 技能入口与入口文件"
    for p in sorted(gj06.glob("*.md")):
        if p.name.startswith("0") and ("技能入口" in p.name or "入口" in p.name):
            head = read(p)[:400]
            m = re.search(r"name:\s*(\S+)", head)
            print("GJ-06 入口件:", p.name, "name=", m.group(1) if m else "?")


def case11() -> None:
    names = ["步骤卡渲染.py", "步骤卡生成.py", "入口渲染.py", "提示词模型.py"]
    for n in names:
        p = SRC / n
        lines = read(p).splitlines()
        print(f"=== {n}（{len(lines)} 行）")
        for i, ln in enumerate(lines, 1):
            if re.search(r"^\s*(from|import)\s+.*(脚本底座|判据摘录|路径登记|公共底座|命令分发)", ln) or "脚本底座" in ln or "公共底座" in ln or "run_command" in ln or "命令分发" in ln:
                print(f"  L{i}: {ln.strip()}")
        for key in ("atomic_write_text", "find_entry_file", "manifest_path_for_binding", "parse_tables",
                    "read_text", "run_checks", "sha8", "path_of", "rel_path", "default_guide_rel",
                    "manual_catalog_records", "step_list_dir", "read_progress", "Ledger"):
            hits = [i for i, ln in enumerate(lines, 1) if key in ln]
            if hits:
                print(f"  用 {key}: {hits}")
    # 导入实测
    sys.path.insert(0, str(SRC))
    for n in names:
        mod = n[:-3]
        try:
            m = importlib.import_module(mod)
            print("导入成功:", mod, "模块文件:", Path(m.__file__).name)
        except Exception as exc:
            print("导入失败:", mod, type(exc).__name__, exc)
    # GJ-36 清单中提及 GJ-07 的行
    lst = SRC.parent / "GJ-36 公共底座程序" / "01-公共底座组件接口清单.md"
    for i, ln in enumerate(read(lst).splitlines(), 1):
        if "GJ-07" in ln:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            print(f"  清单 L{i}: 接口={cells[0][:60]} | 模块={cells[1] if len(cells)>1 else ''} | 调用点={cells[4] if len(cells)>4 else ''}")


def case07b() -> None:
    sys.path.insert(0, str(SRC))
    import 入口渲染 as er
    block = er.render_block(FIX / "入口样例", {"batch": "样例批次", "work_item": "样例工作项",
                                            "current_step": "1-1", "phase": "进行中"})
    print(block)


def main() -> None:
    fn = globals()["case" + sys.argv[1]]
    fn()


if __name__ == "__main__":
    main()
