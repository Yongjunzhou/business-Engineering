# -*- coding: utf-8 -*-
"""校验分路专家产出并装配 11 册系统测试用例（v1.3）。

用法：
  python 装配校验.py 校验 R24            # 只校验一路
  python 装配校验.py 校验 all            # 校验全部 24 路
  python 装配校验.py 装配                # 装配 11 册正本并写检查记录
"""
import re, json, sys, glob
from pathlib import Path

ROOT = Path(r"E:/mywork/business-engineering")
BASE = ROOT / ".ai-agent/work/测试-20261230/测试-系统测试/用例改写"
CASES_DIR = ROOT / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/10-系统测试用例"
CMDS = json.load(open(BASE / "输入" / "命令清单.json", encoding="utf-8"))["commands"]
JUDGE = ["命令执行", "人工核对", "记录抽查"]
BAD_PHRASES = ["示例值", "按场景办一遍", "按验收标准核对", "统计指标读数"]

def parse_route_md(txt):
    blocks = {}
    order = []
    for part in re.split(r"(?=^##\s+TC-)", txt, flags=re.M)[1:]:
        m = re.match(r"^##\s+(TC-[A-Za-z0-9\-]+)\s*$", part, flags=re.M)
        if not m:
            continue
        cid = m.group(1)
        order.append(cid)
        jm = re.search(r"^判定方式：(.+)$", part, flags=re.M)
        judge = jm.group(1).strip() if jm else ""
        sm = re.search(r"^操作步骤：\s*\n(.*)$", part, flags=re.S | re.M)
        steps = sm.group(1).strip() if sm else ""
        blocks[cid] = dict(judge=judge, steps=steps)
    return blocks, order

def check_steps(steps):
    errs = []
    lines = steps.splitlines()
    steps_list = []
    cur = None
    for ln in lines:
        if not ln.strip():
            continue
        m = re.match(r"^(\d+)\.\s+(.+)$", ln)
        if m:
            cur = dict(no=int(m.group(1)), title=m.group(2).strip(), fields={})
            steps_list.append(cur)
            continue
        fm = re.match(r"^\s*-\s*(材料|动作|读数|判据)：(.+)$", ln)
        if fm and cur is not None:
            if fm.group(1) in cur["fields"]:
                errs.append(f"重复{ fm.group(1) }")
            cur["fields"][fm.group(1)] = fm.group(2).strip()
        else:
            errs.append(f"未识别的行: {ln[:30]}")
    if not (3 <= len(steps_list) <= 6):
        errs.append(f"步数 {len(steps_list)} 不在 3 至 6")
    for i, s in enumerate(steps_list, 1):
        if s["no"] != i:
            errs.append(f"步骤编号不连续: {s['no']} at {i}")
        if set(s["fields"]) != {"材料", "动作", "读数", "判据"}:
            errs.append(f"第{i}步四行不全: {sorted(s['fields'])}")
        if re.search(r"[0-9]", s["title"]):
            errs.append(f"第{i}步短题含阿拉伯数字: {s['title']}")
    # 命令引用核查（提示级）
    warn = []
    for name, c in CMDS.items():
        for mm in re.finditer(re.escape(name) + r"\s+([^\s，。；、：）\)\(]+)", steps):
            tok = mm.group(1)
            if tok not in c["subcommands"] and tok not in ("、" ,):
                # 可能是「形式扫描 标题形式」等；只提示
                warn.append(f"{name} {tok}")
    if re.search(r"python\s|\S+\.py\b", steps):
        errs.append("出现程序路径或 python 调用")
    return errs, warn, len(steps_list)

def validate_route(rid, verbose=True):
    inp = json.load(open(BASE / "输入" / f"{rid}.json", encoding="utf-8"))
    out = BASE / "产出" / f"{rid}.md"
    if not out.exists():
        return dict(rid=rid, ok=False, errors=["产出不存在"])
    blocks, order = parse_route_md(out.read_text(encoding="utf-8"))
    want = [c["用例编号"] for c in inp["用例"]]
    errors, warns = [], []
    if order != want:
        missing = [x for x in want if x not in blocks]
        extra = [x for x in order if x not in want]
        errors.append(f"编号不符: 实得 {len(order)} 期望 {len(want)}，缺 {missing[:5]}，多 {extra[:5]}")
    for cid in want:
        if cid not in blocks:
            continue
        b = blocks[cid]
        if b["judge"] not in JUDGE:
            errors.append(f"{cid} 判定方式非三选一: {b['judge']!r}")
        e, w, n = check_steps(b["steps"])
        if e:
            errors.append(f"{cid}: " + "；".join(e[:4]))
        warns += [f"{cid}: 命令疑似 {x}" for x in w]
    txt = out.read_text(encoding="utf-8")
    for p in BAD_PHRASES:
        if p in txt:
            errors.append(f"含禁止词: {p}")
    res = dict(rid=rid, ok=not errors, n=len(order), errors=errors, warns=warns)
    if verbose:
        print(f"{rid}: {'OK' if res['ok'] else 'FAIL'} 条数 {len(order)} 错误 {len(errors)} 提示 {len(warns)}")
        for e in errors[:12]:
            print("   E:", e)
        for w in warns[:8]:
            print("   W:", w)
    return res

def assemble():
    report = []
    total = 0
    for f in sorted(CASES_DIR.glob("*.md")):
        bid = f.name[:2]
        routes = [json.load(open(p, encoding="utf-8")) for p in sorted((BASE / "输入").glob("R*.json"), key=lambda x: int(x.stem[1:])) if json.load(open(p, encoding="utf-8"))["册文件"] == f.name]
        old = f.read_text(encoding="utf-8")
        head = old.split("\n### 3.1 ")[0].rstrip("\n")
        # 册头更新
        head = head.replace("《文档编制工具系统需求》v3.0", "《文档编制工具系统需求》v3.1")
        head = head.replace("《测试方案编制说明》v1.2", "《测试方案编制说明》v1.3")
        head = head.replace("《文档编制工具测试方案》v3.5", "《文档编制工具测试方案》v3.7")
        head = head.replace("2026-12-29 至 2026-12-29｜版本号 v1.2。", "2026-12-29 至 2026-12-30｜版本号 v1.3。")
        head = head.replace("覆盖核对归 `20-覆盖核对表.md`。", "通用办理序列归 `01-系统测试规程.md` v1.3 第 3.7 节，样板归 `30-样板用例.md` v1.1，覆盖核对归 `20-覆盖核对表.md`。")
        old3 = "本册按系统需求条目逐条写用例。每条用例写用例编号、系统需求编号、用例名称、测试输入、操作步骤、期望结果、判定方式与对应记录八项。"
        new3 = "本册按系统需求条目逐条写用例。每条用例写用例编号、系统需求编号、用例名称、测试输入、操作步骤、期望结果、判定方式与对应记录八项。操作步骤每步另起一块，按材料、动作、读数、判据四项分行写，一步一事；期望结果照抄系统需求 v3.1 原文，分性能指标、验收标准两块写；通用办理序列与命令全路径见 `01-系统测试规程.md` v1.3 第 3.7 节办理细则，样板见 `30-样板用例.md` v1.1。"
        assert old3 in head, f.name
        head = head.replace(old3, new3)
        blocks_out = []
        for r in routes:
            inp = r
            md = (BASE / "产出" / f"{r['路由']}.md").read_text(encoding="utf-8")
            blocks, order = parse_route_md(md)
            for c in inp["用例"]:
                cid = c["用例编号"]
                b = blocks[cid]
                assert b["judge"] in JUDGE, cid
                block = "\n".join([
                    f"### {c.get('段号', '')} {c['用例名称']}".replace("###  ", "### "),
                    "",
                    f"用例编号：{cid}",
                    "",
                    f"系统需求编号：{c['系统需求编号']}",
                    "",
                    f"用例名称：{c['用例名称']}",
                    "",
                    f"测试输入：{c['测试输入']}",
                    "",
                    "操作步骤：",
                    "",
                    b["steps"].strip(),
                    "",
                    "期望结果：",
                    "",
                    f"性能指标：{c['性能指标']}",
                    "",
                    f"验收标准：{c['验收标准']}",
                    "",
                    f"判定方式：{b['judge']}",
                    "",
                    f"对应记录：系统测试记录 CS 两位序号；证据落 `<作业根>/检查证据/系统测试/{cid}/`。",
                ])
                blocks_out.append(block)
                total += 1
        new_txt = head + "\n\n" + "\n\n".join(blocks_out) + "\n"
        f.write_bytes(new_txt.replace("\r\n", "\n").encode("utf-8"))
        report.append((f.name, len(blocks_out)))
        print("装配", f.name, len(blocks_out))
    print("合计", total)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "校验"
    arg = sys.argv[2] if len(sys.argv) > 2 else "all"
    if cmd == "校验":
        rids = sorted([p.stem for p in (BASE / "输入").glob("R*.json")]) if arg == "all" else [arg]
        bad = 0
        for rid in rids:
            r = validate_route(rid)
            if not r["ok"]:
                bad += 1
        print("FAIL 路由数:", bad)
    elif cmd == "装配":
        assemble()
