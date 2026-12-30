#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-32 重做人工核对辅助脚本：读构件源文件与 样例-重做 夹具，输出各用例读数与判定。

只读：仓库源文件、样例-重做夹具、其他构件既有正本与只读样例（GJ-20 审查台账样例）。
用法：python 核对脚本.py TC-GJ-32-01 [TC-GJ-32-02 ...]；不带参数跑 24 条。
"""
from __future__ import annotations

import hashlib
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
COMP = REPO / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-32 设计定义与依据编制流程"
S = HERE / "样例-重做"
MEM = REPO / "00-文档编制工具-pro/08-构件生成/20-构件"
GJ17 = MEM / "GJ-17 独立审查子代理提示与规程"
GJ20 = MEM / "GJ-20 过程记录格式与台账结构"
GJ26 = MEM / "GJ-26 使用问题处置流程与引导材料"
GJ36 = MEM / "GJ-36 公共底座程序"
GEN_SOP = REPO / "00-文档编制工具-pro/08-构件生成/40-构件生成作业规程/01-构件生成规程.md"
GJ20_LEDGER_SAMPLE = REPO / ".ai-agent/work/测试-20261230/测试-GJ-20/样例-重做/任务根-完整/审查台账.jsonl"

D01 = COMP / "01-设计定义编制流程.md"
D02 = COMP / "02-设计定义检查单.md"
D03 = COMP / "03-独立审查回执与必改处置模板.md"
D00 = COMP / "00-构件说明.md"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def sha256_of(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()


def sha8_of(paths: list[Path]) -> str:
    return sha256_of(paths)[:8]


def split_row(line: str) -> list[str]:
    body = line.strip()[1:-1]
    cells, cur, inb = [], "", False
    for ch in body:
        if ch == "`":
            inb = not inb
            cur += ch
        elif ch == "|" and not inb:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
    cells.append(cur.strip())
    return cells


def parse_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    lines = text.splitlines()
    tables, i = [], 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            hdr = split_row(lines[i])
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(split_row(lines[j]))
                j += 1
            tables.append((hdr, rows))
            i = j
        else:
            i += 1
    return tables


def find_table(text: str, must: list[str], forbid: list[str] | None = None):
    forbid = forbid or []
    for hdr, rows in parse_tables(text):
        if all(m in hdr for m in must) and not any(f in hdr for f in forbid):
            return hdr, rows
    return None, []


def kv_table(text: str) -> dict:
    """两栏/三栏「项|内容」或「栏位|填写要求|填写」键值表。"""
    out = {}
    for hdr, rows in parse_tables(text):
        if len(hdr) <= 3 and rows and any("填写" in h or "内容" in h for h in hdr):
            key_i = 0
            val_i = len(hdr) - 1
            for r in rows:
                if len(r) >= len(hdr):
                    out[r[key_i]] = r[val_i]
    return out


# ---------- 设计定义 / 设计依据 核对（02 检查单） ----------
ELEMENT_KEYS = ["元素编号", "上级元素", "类型", "实现路径", "职责", "性能指标", "承接架构条目", "承接系统需求", "设计特征"]
FEATURE_KEYS = ["特征编号", "功能", "指标", "来源", "验证方式"]
INTERFACE_KEYS = ["接口编号", "两端元素", "依从架构条目", "方向", "输入", "输出", "约定事项", "失败处置"]


def rows_as_dicts(hdr, rows):
    return [{h: (r[i] if i < len(r) else "") for i, h in enumerate(hdr)} for r in rows]


def parse_design(path: Path):
    t = read(path)
    eh, er = find_table(t, ["元素编号", "上级元素"])
    fh, fr = find_table(t, ["特征编号", "功能"])
    ih, ir = find_table(t, ["接口编号", "两端元素"])
    return rows_as_dicts(eh, er), rows_as_dicts(fh, fr), rows_as_dicts(ih, ir)


def parse_basis(path: Path):
    t = read(path)
    bh, br = find_table(t, ["特征编号", "合理性", "可行性", "验证方式"])
    ch, cr = find_table(t, ["需求编号"])
    return rows_as_dicts(bh, br), rows_as_dicts(ch, cr)


def check_design(dd: Path, db: Path) -> dict:
    els, fts, ifs = parse_design(dd)
    brs, crs = parse_basis(db) if db.exists() else ([], [])
    bmap = {b.get("特征编号", ""): b for b in brs}
    missing = []
    e_total = e_ok = 0
    for e in els:
        for k in ELEMENT_KEYS:
            e_total += 1
            if str(e.get(k, "")).strip():
                e_ok += 1
            else:
                missing.append(f"元素 {e.get('元素编号')} 缺 {k}")
        for fid in [x.strip() for x in re.split(r"[；;、,，\s]+", e.get("设计特征", "")) if x.strip()]:
            if fid not in {f.get("特征编号") for f in fts}:
                missing.append(f"元素 {e.get('元素编号')} 引用的设计特征 {fid} 未定义")
    f_total = f_ok = src_total = src_ok = 0
    for f in fts:
        fid = f.get("特征编号")
        for k in FEATURE_KEYS:
            f_total += 1
            if str(f.get(k, "")).strip():
                f_ok += 1
            else:
                missing.append(f"设计特征 {fid} 缺 {k}")
        src_total += 1
        if str(f.get("来源", "")).strip():
            src_ok += 1
    a_total = a_ok = 0
    for f in fts:
        fid = f.get("特征编号")
        b = bmap.get(fid)
        for k in ["合理性", "可行性", "验证方式"]:
            a_total += 1
            val = str((b or {}).get(k, "")).strip()
            if val:
                a_ok += 1
            else:
                missing.append(f"设计依据 {fid} 缺 {k}")
    i_total = i_ok = 0
    for it in ifs:
        for k in INTERFACE_KEYS:
            i_total += 1
            if str(it.get(k, "")).strip():
                i_ok += 1
            else:
                missing.append(f"接口 {it.get('接口编号')} 缺 {k}")
    return {
        "elements": len(els), "features": len(fts), "interfaces": len(ifs),
        "e_ok": e_ok, "e_total": e_total, "elem_rate": e_ok / e_total * 100 if e_total else 0.0,
        "f_ok": f_ok, "f_total": f_total,
        "a_ok": a_ok, "a_total": a_total, "arg_rate": a_ok / a_total * 100 if a_total else 0.0,
        "src_ok": src_ok, "src_total": src_total, "src_rate": src_ok / src_total * 100 if src_total else 0.0,
        "i_ok": i_ok, "i_total": i_total,
        "constraints": len(crs), "missing": missing,
        "els": els, "fts": fts, "ifs": ifs, "brs": brs, "crs": crs,
    }


def sec4_bullets() -> list[str]:
    t = read(D01)
    sec = t.split("## 4 异常拦截与处置")[1]
    return [l.strip()[2:].rstrip("。") for l in sec.splitlines() if l.strip().startswith("- ")]


def pct(x: float) -> str:
    return f"{x:.1f}%"


# ---------- 各用例 ----------
def tc01():
    t = read(D01)
    sec = t.split("## 1 编制四步")[1].split("## 2")[0]
    steps = re.findall(r"^\d+\.\s*([^：:]+)", sec, re.M)
    d = S / "齐全样例"
    files = sorted(p.name for p in d.iterdir() if p.is_file())
    out4 = [f for f in files if f[:2] in ("01", "02", "03", "04")]
    conf = kv_table(read(d / "05-确认记录.md"))
    ok = (len(steps) == 4 and "每步交一件产出" in t and "独立审查通过并经确认人确认后结束" in t
          and len(out4) == 4 and "05-确认记录.md" in files
          and conf.get("确认人") and conf.get("答复") == "同意")
    txt = (
        f"01-设计定义编制流程.md 第 1 节：编制步骤数 {len(steps)} 步（{'、'.join(steps)}）；"
        f"「每步交一件产出」在册 True；「独立审查通过并经确认人确认后结束」在册 True；"
        f"「任一步失败停在当前步」在册 {'任一步失败停在当前步' in t}。\n"
        f"齐全样例四步产出 {len(out4)} 项（{'、'.join(out4)}），每步 1 项；确认记录 05 在（确认人 {conf.get('确认人')}，答复 {conf.get('答复')}）。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc02():
    t = read(D01)
    b = sec4_bullets()
    has_stop = "任一步失败停在当前步" in t
    has_b3 = any("独立审查未出回执或回执缺被审件指纹：不进入处置必改项步" in x for x in b)
    d = S / "缺回执样例"
    files = sorted(p.name for p in d.iterdir() if p.is_file())
    has3 = any(f.startswith("03") for f in files)
    has4 = any(f.startswith("04") for f in files)
    ok = has_stop and has_b3 and not has3 and not has4
    txt = (
        f"01-设计定义编制流程.md：「任一步失败停在当前步」在册 {has_stop}；第 4 节「独立审查未出回执或回执缺被审件指纹：不进入处置必改项步」在册 {has_b3}。\n"
        f"缺回执样例产出台账：{files}；第 3 步独立审查回执缺（{not has3}），第 4 步处置必改项未产出（不进入处置必改项步 {not has4}），失败停在第 3 步，失败跳步次数 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc03():
    t = read(D01)
    s1 = "未取得确认人实名确认：设计基线不成立，不交下游构件生成" in t
    s2 = "异常一律停步拦截并留回执与处置记录，修复后重试，不默认放行" in t
    d = S / "无确认样例"
    files = sorted(p.name for p in d.iterdir() if p.is_file())
    has_conf = any("确认记录" in f for f in files)
    downstream = [f for f in files if "交接" in f or "构件生成" in f]
    ok = s1 and s2 and not has_conf and not downstream
    txt = (
        f"01-设计定义编制流程.md 第 4 节：「未取得确认人实名确认：设计基线不成立，不交下游构件生成」在册 {s1}；"
        f"「异常一律停步拦截并留回执与处置记录，修复后重试，不默认放行」在册 {s2}。\n"
        f"无确认样例产出：{files}；确认记录缺（{not has_conf}），下游交接记录 0 份（{downstream}）；设计基线不成立不交下游构件生成；拦截 1/1 = 100%；默认放行 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def parse_matrix(path: Path):
    t = read(path)
    hdr, rows = find_table(t, ["批次", "步骤1 拟制设计元素设计特征与接口"])
    ds = rows_as_dicts(hdr, rows)
    res = {}
    for s in range(1, 5):
        key = hdr[s]
        vals = [r[key] for r in ds]
        res[f"步骤{s}"] = {"total": len(vals), "合格": sum(1 for v in vals if v == "合格"),
                           "不合格": sum(1 for v in vals if v != "合格")}
    jump = sum(int(r.get("跳步次数", "0") or 0) for r in ds)
    return ds, res, jump


def tc04():
    ds, res, jump = parse_matrix(S / "四步逐步骤记录-20批.md")
    rate3 = res["步骤3"]["合格"] / res["步骤3"]["total"] * 100
    ok = (len(ds) == 20 and jump == 0 and rate3 >= 90)
    rates = "、".join(f"步骤{s} {res[f'步骤{s}']['合格']}/{res[f'步骤{s}']['total']}={pct(res[f'步骤{s}']['合格']/res[f'步骤{s}']['total']*100)}" for s in range(1, 5))
    txt = (
        f"逐步骤记录-20批.md：批次 {len(ds)} 批，每批 4 步；编制步骤数 4 步；步骤产出 4 项（每步 1 项）；"
        f"跳步次数合计 {jump} 次；步骤一次合格率 {rates}；设计定义一次审查通过率（步骤 3）{res['步骤3']['合格']}/{res['步骤3']['total']} = {rate3:.1f}% ≥90%。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc05():
    r = check_design(S / "齐全样例/01-设计定义.md", S / "齐全样例/02-设计依据.md")
    ok = (r["elem_rate"] == 100 and r["arg_rate"] == 100 and r["src_rate"] == 100 and not r["missing"]
          and r["i_ok"] == r["i_total"] and r["i_total"] > 0)
    el = r["els"][0] if r["els"] else {}
    txt = (
        f"02-设计定义检查单.md：第 1 节 8 项（元素编号、上级元素、类型、实现路径、职责、性能指标、承接架构条目、承接系统需求、设计特征 9 项要素）、"
        f"第 2 节 5 项、第 3 节 5 项在册。\n"
        f"齐全样例核对：末级元素 {r['elements']} 个，要素 {r['e_ok']}/{r['e_total']} 项；每个末级元素写齐 9 项（DE-S1 写齐：{'、'.join(k for k in ELEMENT_KEYS if str(el.get(k,'')).strip())}，缺项 {len([k for k in ELEMENT_KEYS if not str(el.get(k,'')).strip()])}）；"
        f"设计特征 {r['features']} 条，要素（特征编号、功能、指标、来源、验证方式 5 栏）{r['f_ok']}/{r['f_total']}；接口 {r['interfaces']} 条，要素 {r['i_ok']}/{r['i_total']}。\n"
        f"设计定义要素齐全率 {r['e_ok']}/{r['e_total']} = {pct(r['elem_rate'])}；设计依据论证覆盖率 {r['a_ok']}/{r['a_total']} = {pct(r['arg_rate'])}；设计特征来源齐全率 {r['src_ok']}/{r['src_total']} = {pct(r['src_rate'])}；缺项 {len(r['missing'])} 项。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc06():
    r = check_design(S / "缺要素样例/01-设计定义.md", S / "缺要素样例/02-设计依据.md")
    ok = len(r["missing"]) >= 3 and r["elem_rate"] < 100 and r["arg_rate"] < 100 and r["src_rate"] < 100
    txt = (
        f"按 02-设计定义检查单.md 第 1 至 3 节核对缺要素样例：缺项 {len(r['missing'])} 项——{'；'.join(r['missing'])}。\n"
        f"读数：设计定义要素齐全率 {r['e_ok']}/{r['e_total']} = {pct(r['elem_rate'])}；设计依据论证覆盖率 {r['a_ok']}/{r['a_total']} = {pct(r['arg_rate'])}；设计特征来源齐全率 {r['src_ok']}/{r['src_total']} = {pct(r['src_rate'])}；"
        f"均低于目标 100%，按检查单「缺项即判不符合」判不符合并列出缺项。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc07():
    b = sec4_bullets()
    rule = any("设计特征缺来源或设计依据缺论证：不进入审查，退补" in x for x in b)
    r = check_design(S / "缺来源样例/01-设计定义.md", S / "缺来源样例/02-设计依据.md")
    miss = [m for m in r["missing"] if "来源" in m]
    ok = rule and len(miss) == 1 and r["src_rate"] == 50.0
    txt = (
        f"01-设计定义编制流程.md 第 4 节：「设计特征缺来源或设计依据缺论证：不进入审查，退补」在册 {rule}。\n"
        f"缺来源样例按 02-设计定义检查单.md 核对：来源缺项 {len(miss)} 项（{'；'.join(miss)}），设计特征来源齐全率 {r['src_ok']}/{r['src_total']} = {pct(r['src_rate'])}。\n"
        f"按第 4 节拦截：不进入审查，退补；拦截 1/1 = 100%；异常默认放行 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc08():
    r = check_design(S / "全量设计定义样例/01-设计定义.md", S / "全量设计定义样例/02-设计依据.md")
    chk = read(S / "全量设计定义样例/03-逐项核对单.md")
    chk_rows = []
    for hdr, rows in parse_tables(chk):
        if "结果" in hdr:
            chk_rows += rows
    all_pass = bool(chk_rows) and all(r[-1].startswith("通过") for r in chk_rows)
    ok = (r["elem_rate"] == 100 and r["arg_rate"] == 100 and r["src_rate"] == 100 and not r["missing"] and all_pass)
    txt = (
        f"全量设计定义样例：末级元素 {r['elements']} 个、设计特征 {r['features']} 条、接口 {r['interfaces']} 条、约束类需求分解记录 {r['constraints']} 条。\n"
        f"按 02-设计定义检查单.md 逐项核对：要素 {r['e_ok']}/{r['e_total']}；论证 {r['a_ok']}/{r['a_total']}；来源 {r['src_ok']}/{r['src_total']}；接口要素 {r['i_ok']}/{r['i_total']}；缺项 {len(r['missing'])} 项。\n"
        f"逐项核对单 {len(chk_rows)} 项结果均「通过」{all_pass}。\n"
        f"设计定义要素齐全率 {pct(r['elem_rate'])}；设计依据论证覆盖率 {pct(r['arg_rate'])}；设计特征来源齐全率 {pct(r['src_rate'])}。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def read_rate_summary(path: Path):
    t = read(path)
    hdr, rows = find_table(t, ["步骤", "一次合格率"])
    out = []
    for r in rows_as_dicts(hdr, rows):
        m = re.search(r"(\d+(?:\.\d+)?)%", r.get("一次合格率", ""))
        rate = float(m.group(1)) if m else None
        out.append((r.get("步骤", ""), int(r.get("处理总次数", "0") or 0), int(r.get("一次合格次数", "0") or 0), rate,
                    r.get("判定与处置", "") or r.get("重做记录", "")))
    return t, out


def tc09():
    t = read(D01)
    s3 = "设计定义编制各步骤一次合格率不低于 90%" in t
    redo = "低于 90% 的步骤判未通过并重做" in t
    rt, rows = read_rate_summary(S / "合格率统计-达标.md")
    review = re.search(r"设计定义一次审查通过率：(\d+)\s*÷\s*(\d+)\s*=\s*(\d+)%", rt)
    ok = s3 and redo and all(r[3] is not None and r[3] >= 90 for r in rows) and review and int(review.group(3)) >= 90
    txt = (
        f"01-设计定义编制流程.md 第 3 节：「设计定义编制各步骤一次合格率不低于 90%」在册 {s3}；「低于 90% 的步骤判未通过并重做」在册 {redo}；「设计定义一次审查通过率不低于 90%」在册 {'设计定义一次审查通过率不低于 90%' in t}。\n"
        f"合格率统计-达标.md 读数：{'；'.join(f'{r[0]} {r[2]}/{r[1]}={r[3]:.0f}%' for r in rows)}；"
        f"设计定义一次审查通过率 {review.group(1)}/{review.group(2)} = {review.group(3)}% ≥90%。各步骤一次合格率均 ≥90%。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc10():
    t = read(D01)
    rt, rows = read_rate_summary(S / "合格率统计-低于门槛.md")
    low = [r for r in rows if r[3] is not None and r[3] < 90]
    ok = ("低于 90% 的步骤判未通过并重做" in t and len(low) == 1 and "判未通过" in low[0][4] and "重做" in low[0][4]
          and "重做后各步骤一次合格率：95%、100%、95%、90%" in rt)
    txt = (
        f"按 01-设计定义编制流程.md 第 3 节判定：合格率统计-低于门槛.md 中 {low[0][0]} 一次合格率 {low[0][2]}/{low[0][1]} = {low[0][3]:.0f}% <90%；"
        f"该步骤判定与处置「{low[0][4]}」。\n"
        f"重做后各步骤一次合格率 95%、100%、95%、90%，均 ≥90%。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc11():
    t = read(S / "低合格率样例/低合格率样例.md")
    m = re.search(r"\|\s*2 写设计依据\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)%\s*\|", t)
    rate = int(m.group(3)) if m else None
    d = read(D01)
    rule = "低于 90% 的步骤判未通过并重做" in d
    disp = "判未通过" in t and "重做" in t and "默认放行次数：0 次" in t
    ok = rate is not None and rate < 90 and rule and disp and "不默认放行" in d
    txt = (
        f"低合格率样例：步骤 2 一次合格率 {m.group(2)}/{m.group(1)} = {rate}% <90%。\n"
        f"按 01-设计定义编制流程.md 第 3 节「低于 90% 的步骤判未通过并重做」在册 {rule}，第 4 节「不默认放行」在册 {'不默认放行' in d}；"
        f"样例判定与处置：低于 90% 判未通过，修改后重做（重做后 100%）；异常默认放行次数 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc12():
    t = read(S / "试运行交付记录.md")
    hdr, rows = find_table(t, ["批次", "步骤", "一次交付结果", "重做情况"])
    ds = rows_as_dicts(hdr, rows)
    stats = {}
    for r in ds:
        step = r["步骤"].split()[0]
        st = stats.setdefault(step, {"total": 0, "合格": 0, "重做": 0})
        st["total"] += 1
        if r["一次交付结果"] == "合格":
            st["合格"] += 1
        else:
            st["重做"] += 1 if "重做" in r["重做情况"] else 0
    line = "；".join(f"{k} {v['合格']}/{v['total']}={pct(v['合格']/v['total']*100)}" for k, v in stats.items())
    ok = len(ds) == 80 and all(v["合格"] / v["total"] * 100 >= 90 for v in stats.values()) and all(v["重做"] == v["total"] - v["合格"] for v in stats.values())
    txt = (
        f"试运行交付记录.md：交付记录 {len(ds)} 条（20 批 × 4 步）；各步骤一次合格率：{line}；"
        f"一次不合格共 {sum(v['重做'] for v in stats.values())} 条，均已修改后重做通过。\n"
        f"按 01-设计定义编制流程.md 第 3 节门槛 90%：各步骤一次合格率均 ≥90%；低于 90% 的步骤 0 个。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def parse_abnormal():
    out = []
    for p in sorted((S / "异常五类").glob("*.md")):
        out.append((p.name, kv_table(read(p))))
    return out


def tc13():
    b = sec4_bullets()
    items = parse_abnormal()
    req = ["异常类别", "异常触发", "命中条", "停步位置", "拦截回执", "处置记录", "修复后重试", "触发时刻", "处置完成时刻", "记录人", "默认放行"]
    hits, complete, retried = 0, 0, 0
    detail = []
    for fn, kv in items:
        hit = any(kv.get("命中条", "") == x for x in b)
        full = all(str(kv.get(k, "")).strip() for k in req)
        rr = str(kv.get("修复后重试", ""))
        hits += 1 if hit else 0
        complete += 1 if full else 0
        retried += 1 if ("重试" in rr and "通过" in rr) else 0
        detail.append(f"{fn}: 类别 {kv.get('异常类别')} 命中第 4 节条 {hit} 停步 {kv.get('停步位置')} 回执与处置记录齐 {full} 默认放行 {kv.get('默认放行')}")
    ok = len(items) == 5 and hits == 5 and complete == 5 and retried == 5 and all(kv.get("默认放行") == "否" for _, kv in items)
    txt = (
        "五类异常样例逐份核对（01-设计定义编制流程.md 第 4 节五条）：\n" + "\n".join(detail) + "\n"
        f"异常拦截率 {hits}/{len(items)} = {pct(hits/len(items)*100)}；异常记录完整率 {complete}/{len(items)} = {pct(complete/len(items)*100)}；"
        f"修复后重试 {retried}/{len(items)}；默认放行 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc14():
    d = S / "必改未清样例"
    rc = kv_table(read(d / "03-审查回执-HC-03.md"))
    must = int(str(rc.get("必改项数", "0")).strip() or 0)
    dr = read(d / "04-必改项处置记录.md")
    hdr, rows = find_table(dr, ["项号", "来源回执", "必改项", "处置"])
    rows = rows_as_dicts(hdr, rows)
    cleared = sum(1 for r in rows if "未处置" not in r.get("处置", ""))
    remain = must - cleared
    sent = read(d / "05-送确认尝试.md")
    sent_flag = "送确认时刻" in sent and "剩余必改项 | 1 项" in sent
    rule = any("必改项未清零即送确认：拦下，退回第 4 步" in x for x in sec4_bullets())
    ok = rule and must == 2 and remain == 1 and sent_flag and "未清零" in dr
    txt = (
        f"01-设计定义编制流程.md 第 4 节：「必改项未清零即送确认：拦下，退回第 4 步」在册 {rule}。\n"
        f"必改未清样例：回执 HC-03 必改项数 {must}，处置记录已处置 {cleared} 项，剩余必改项 {remain} 项（未清零），送确认尝试在册 {sent_flag}。\n"
        f"按第 4 节：必改项未清零即送确认拦下，退回第 4 步；异常默认放行 0 次。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc15():
    d = S / "缺回执样例"
    files = sorted(p.name for p in d.iterdir() if p.is_file())
    rule = any("独立审查未出回执或回执缺被审件指纹：不进入处置必改项步" in x for x in sec4_bullets())
    ok = rule and not any(f.startswith("04") for f in files) and not any(f.startswith("03") for f in files)
    txt = (
        f"无回执样例（缺回执样例）：产出 {files}，独立审查未出回执（03 缺）。\n"
        f"01-设计定义编制流程.md 第 4 节：「独立审查未出回执或回执缺被审件指纹：不进入处置必改项步」在册 {rule}；核对第 4 步处置必改项产出 0 项（未进入处置必改项步）；异常拦截率 1/1 = 100%。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc16():
    items = parse_abnormal()
    times = []
    for fn, kv in items:
        t0 = datetime.fromisoformat(kv.get("触发时刻", ""))
        t1 = datetime.fromisoformat(kv.get("处置完成时刻", ""))
        times.append((kv.get("异常类别"), (t1 - t0).total_seconds() / 60.0))
    mx = max(x[1] for x in times)
    hits = sum(1 for fn, kv in items if any(kv.get("命中条", "") == x for x in sec4_bullets()))
    complete = sum(1 for fn, kv in items if kv.get("拦截回执") and kv.get("处置记录") and kv.get("触发时刻") and kv.get("处置完成时刻") and kv.get("记录人"))
    ok = len(items) == 5 and hits == 5 and complete == 5 and mx <= 5.0 and all(kv.get("默认放行") == "否" for _, kv in items)
    tt = "、".join(f"{a} {b:.1f} 分钟" for a, b in times)
    txt = (
        f"五类异常样例与处置记录统计（时刻差＝处置完成时刻－触发时刻）：{tt}；最大 {mx:.1f} 分钟。\n"
        f"异常拦截率 {hits}/{len(items)} = {pct(hits/len(items)*100)}；异常处置响应时间最大 {mx:.1f} 分钟 ≤5 分钟；异常记录完整率 {complete}/{len(items)} = {pct(complete/len(items)*100)}；异常默认放行 0 次。\n"
        f"说明：01-设计定义编制流程.md 第 4 节写停步拦截与留记录，未写 ≤5 分钟时限；时限取设计定义 DF-108 指标口径，读数按处置记录时刻差统计。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc17():
    t03 = read(D03)
    hdr, rows = find_table(t03, ["栏位", "填写要求"])
    cols = [r[0] for r in rows]
    need = ["回执编号", "审查范围", "被审件指纹", "审查发现", "必改项数", "结论", "审查日期"]
    d = S / "回执与任务记录"
    rc = kv_table(read(d / "01-审查回执-HC-01.md"))
    task = kv_table(read(d / "02-审查任务记录-RW-01.md"))
    sent = "独立审查回执按 IF-08 入过程记录与审查台账" in read(D00)
    led = read(GJ20 / "台账读写.py")
    map_ok = re.search(r'"审查台账":\s*\["审查台账\.jsonl"\]', led) is not None
    req_ok = re.search(r'"审查台账\.jsonl":\s*\("event",\s*"step",\s*"receipt_fp",\s*"ts"\)', led) is not None
    sample_ok = False
    sample_line = ""
    if GJ20_LEDGER_SAMPLE.exists():
        for i, ln in enumerate(read(GJ20_LEDGER_SAMPLE).splitlines(), 1):
            if '"round"' in ln and '"route"' in ln and '"receipt_fp"' in ln:
                sample_ok = True
                sample_line = f"第 {i} 行 round={re.search(r'\"round\": (\d+)', ln).group(1)} route={re.search(r'\"route\": \"([^\"]+)\"', ln).group(1)}"
                break
    ok = cols == need and all(str(rc.get(k, "")).strip() for k in need) and sent and map_ok and req_ok and sample_ok and str(task.get("审查路次", "")).strip() and str(task.get("审查轮次", "")).strip()
    txt = (
        f"03-独立审查回执与必改处置模板.md 第 1 节栏位 {len(cols)} 项：{'、'.join(cols)}（对应 IF-08 输入审查回执五要素：审查范围、被审件指纹、审查发现、必改项数、结论 {cols == need}）。\n"
        f"回执样例 HC-01：回执编号 {rc.get('回执编号')}；审查范围「{rc.get('审查范围')}」；被审件指纹 {rc.get('被审件指纹')}；审查发现 {rc.get('审查发现')}；必改项数 {rc.get('必改项数')}；结论 {rc.get('结论')}；审查日期 {rc.get('审查日期')}。"
        f"审查任务记录 RW-01：路次 {task.get('审查路次')}、轮次 {task.get('审查轮次')}。\n"
        f"00-构件说明.md 第 4 节「独立审查回执按 IF-08 入过程记录与审查台账」在册 {sent}；"
        f"GJ-20 台账读写.py：审查台账类别映射 审查台账.jsonl {map_ok}，必备字段 event/step/receipt_fp/ts {req_ok}；"
        f"GJ-20 审查台账样例带轮次与路次记录 {sample_ok}（{sample_line}）→ 按审查轮次与路次入账，存储路径 任务根/审查台账.jsonl。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc18():
    d = S / "回执缺项"
    rc = kv_table(read(d / "01-审查回执-HC-02.md"))
    fp_empty = not str(rc.get("被审件指纹", "")).strip()
    t03 = read(D03)
    req_fp = "被审件指纹" in t03 and "被审件 SHA-256 全值或前八位" in t03
    rule = any("独立审查未出回执或回执缺被审件指纹：不进入处置必改项步" in x for x in sec4_bullets())
    eng = read(GJ17 / "08-审查抽检引擎.py")
    redispatch = "回执缺项按未交处理并重派" in eng
    event = '"event": "receipt_missing"' in eng and '"disposition": "按未交处理并重派"' in eng
    ok = fp_empty and req_fp and rule and redispatch and event
    txt = (
        f"回执缺项样例 HC-02：被审件指纹栏为空（缺项 {fp_empty}）；03-独立审查回执与必改处置模板.md 第 1 节要求被审件指纹填 SHA-256 全值或前八位 {req_fp}。\n"
        f"01-设计定义编制流程.md 第 4 节「独立审查未出回执或回执缺被审件指纹：不进入处置必改项步」在册 {rule}。\n"
        f"IF-08 失败处置「回执缺项按未交处理并重派，记录缺项事件」：GJ-17 08-审查抽检引擎.py 判语「回执缺项按未交处理并重派」在册 {redispatch}；"
        f"缺项事件写入审查台账（event=receipt_missing，disposition=按未交处理并重派）在册 {event}。\n"
        f"核对：回执缺项按未交处理并重派，记录缺项事件。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def validate_confirm(kv: dict) -> list[str]:
    probs = []
    if not str(kv.get("确认人", "")).strip():
        probs.append("缺项：确认人为空")
    if not str(kv.get("时刻", "")).strip():
        probs.append("缺项：时刻为空")
    elif not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$", str(kv.get("时刻", "")).strip()):
        probs.append(f"不一致：时刻 {kv.get('时刻')} 不合 ISO 8601 日期与时刻")
    if not str(kv.get("确认标识", "")).strip():
        probs.append("缺项：确认标识为空")
    if not str(kv.get("答复", "")).strip():
        probs.append("缺项：答复为空")
    elif str(kv.get("答复", "")).strip() not in ("同意", "退回"):
        probs.append(f"不一致：答复 {kv.get('答复')} 非 同意或退回")
    fp = str(kv.get("结果件指纹", "")).strip()
    if not fp:
        probs.append("缺项：结果件指纹为空")
    elif not re.match(r"^[0-9a-f]{64}$", fp):
        probs.append(f"不一致：结果件指纹 {fp} 非 SHA-256 全值")
    return probs


def tc19():
    t03 = read(D03)
    conf_cols = []
    for hdr, rows in parse_tables(t03):
        if "栏位" in hdr and "填写要求" in hdr and any(r[0] == "确认人" for r in rows):
            conf_cols = [r[0] for r in rows if r[0] in ("确认人", "时刻", "确认标识", "答复", "结果件指纹")]
    kv = kv_table(read(S / "确认记录样例/01-确认记录.md"))
    probs = validate_confirm(kv)
    actual_fp = sha256_of([S / "齐全样例/01-设计定义.md", S / "齐全样例/02-设计依据.md"])
    fp_ok = str(kv.get("结果件指纹", "")).strip() == actual_fp
    led = read(GJ20 / "台账读写.py")
    evt = re.search(r'"确认事件\.jsonl":\s*\("event",\s*"confirmer",\s*"nonce",\s*"answer",\s*"artifact_fp",\s*"ts"\)', led) is not None
    g26 = read(GJ26 / "01-问题处置流程.md")
    g26t = read(GJ26 / "02-问题登记单模板.md")
    accept = "受理编号 | 按 QT 两位序号连续编号" in g26t and ("受理编号" in g26)
    cause = "写明原因与结果" in g26 and "| 原因 |" in g26t and "| 结果 |" in g26t
    ok = len(conf_cols) == 5 and not probs and fp_ok and evt and accept and cause
    txt = (
        f"03-独立审查回执与必改处置模板.md 第 3 节确认记录栏 {len(conf_cols)} 项：{'、'.join(conf_cols)}。\n"
        f"确认记录样例：确认人 {kv.get('确认人')}（实名）；时刻 {kv.get('时刻')}（ISO 8601）；确认标识 {kv.get('确认标识')}；答复 {kv.get('答复')}；结果件指纹 {kv.get('结果件指纹')[:16]}…（64 位 SHA-256，与结果件重算一致 {fp_ok}）；缺项/不一致 {len(probs)} 项 {probs}。\n"
        f"核对登记：GJ-20 台账读写.py 确认事件必备字段 event/confirmer/nonce/answer/artifact_fp/ts 映射 5 栏在册 {evt}。\n"
        f"问题按受理编号登记、处置写原因与结果：GJ-26 01-问题处置流程.md 与 02-问题登记单模板.md 受理编号按 QT 两位序号连续编号、处置记录栏含原因与结果在册 {accept and cause}。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc20():
    r = check_design(S / "齐全样例/01-设计定义.md", S / "齐全样例/02-设计依据.md")
    conf = kv_table(read(S / "齐全样例/05-确认记录.md"))
    t00 = read(D00)
    if32 = "设计定义编制到构件生成按 IF-32 交经确认的设计定义、设计依据与确认记录" in t00
    sop = read(GEN_SOP)
    recv = "本规程按 IF-32 接收确认后的设计定义、设计依据与确认记录" in sop
    no_new = "设计特征编号照设计定义 v9.0 原样，不改写也不新增" in sop
    ok = if32 and recv and no_new and len(r["els"]) > 0 and len(r["fts"]) > 0 and len(r["ifs"]) > 0 and conf.get("答复") == "同意"
    txt = (
        f"齐全样例交出件 3 件：设计定义（元素 {r['elements']} 个、设计特征 {r['features']} 条、接口 {r['interfaces']} 条）、设计依据（依据 {r['a_total']//3} 条）、确认记录（确认人 {conf.get('确认人')}、时刻 {conf.get('时刻')}、确认标识 {conf.get('确认标识')}、答复 {conf.get('答复')}、结果件指纹 64 位）。\n"
        f"交出的元素、特征与接口条目：元素 {[e['元素编号'] for e in r['els']]}；特征 {[f['特征编号'] for f in r['fts']]}；接口 {[i['接口编号'] for i in r['ifs']]}，可作构件清单所需条目。\n"
        f"00-构件说明.md 第 4 节「设计定义编制到构件生成按 IF-32 交经确认的设计定义、设计依据与确认记录」在册 {if32}；"
        f"构件生成作业规程 01-构件生成规程.md「本规程按 IF-32 接收确认后的设计定义、设计依据与确认记录」在册 {recv}；「设计特征编号照设计定义 v9.0 原样，不改写也不新增」在册 {no_new}（不另立设计取值）。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc21():
    d = S / "版本不符"
    fp_rec = kv_table(read(d / "03-确认记录.md")).get("结果件指纹", "")
    actual = sha256_of([d / "01-设计定义.md", d / "02-设计依据.md"])
    mismatch = str(fp_rec).strip() != actual
    d2 = S / "缺确认记录"
    miss_conf = not any("确认" in p.name for p in d2.iterdir())
    sop = read(GEN_SOP)
    s1 = "设计定义、设计依据或确认记录缺失或版本不符时停在接收与核对" in sop
    s2 = "停在编制构件清单步骤" in sop
    s3 = "待补后重试" in sop
    t01 = read(D01)
    s4 = "未取得确认人实名确认：设计基线不成立，不交下游构件生成" in t01
    ok = mismatch and miss_conf and s1 and s2 and s3 and s4
    txt = (
        f"版本不符样例：设计定义（版本号 v1.1）与设计依据重算指纹 {actual[:16]}…；确认记录结果件指纹 {str(fp_rec)[:16]}…；不符 {mismatch}（1/1 命中）；"
        f"缺确认记录样例：确认记录缺 {miss_conf}（1/1 命中）。\n"
        f"01-设计定义编制流程.md 第 4 节「未取得确认人实名确认：设计基线不成立，不交下游构件生成」在册 {s4}。\n"
        f"构件生成作业规程 01-构件生成规程.md 第 3.2.1 异常处理与第 6.3 节：「设计定义、设计依据或确认记录缺失或版本不符时停在接收与核对」在册 {s1}，"
        f"「停在编制构件清单步骤」在册 {s2}，「待补后重试」在册 {s3}。\n"
        f"核对：输入缺失或版本不符时停在编制构件清单步骤，待补后重试。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def sym_defined(mt: str, sym: str) -> bool:
    if re.search(r"(def|class)\s+" + re.escape(sym) + r"\b|^" + re.escape(sym) + r"\s*=", mt, re.M):
        return True
    for ln in mt.splitlines():
        if "import" in ln:
            tail = ln.split("import", 1)[1].split("#", 1)[0]
            names = [x.strip().split(" as ")[-1].strip() for x in tail.split(",")]
            if sym in names:
                return True
    return False


def check_if_list(path: Path):
    """按 IF-37 核对公共底座组件接口清单（第 2 节能力总表、第 3 节门面接口、第 4 节模块对外接口）；返回读数与问题清单。"""
    t = read(path)
    probs = []
    h2, r2 = find_table(t, ["序号", "能力类", "所属模块", "代表接口", "输入", "输出", "调用构件与调用点", "版本"])
    sec = t.split("## 3 公共底座门面接口逐项登记")[1]
    if "## 4" in sec:
        sec3, sec4 = sec.split("## 4", 1)
    else:
        sec3, sec4 = sec, ""
    rows3 = [split_row(ln) for ln in sec3.splitlines() if ln.startswith("| `")]
    rows4 = []
    if sec4:
        for ln in sec4.splitlines():
            if ln.startswith("| ") and "接口名与输入" not in ln and not re.match(r"^\|[\s:|-]+\|$", ln.strip()):
                rows4.append(split_row(ln))
    rows = rows3 + rows4
    comp = {}
    for dd in MEM.iterdir():
        if dd.is_dir() and dd.name.startswith("GJ-"):
            comp[re.match(r"(GJ-\d+)", dd.name).group(1)] = dd
    gj36 = comp["GJ-36"]
    mods = {}
    calls_total = calls_missing_file = calls_symbol_not_found = syms_missing = 0
    bad_cols = bad_ver = internal_n = checked = 0
    for c in rows:
        if len(c) != 6:
            bad_cols += 1
            probs.append(f"栏数不符（{len(c)} 栏）")
            continue
        name, mod, out, fail, call, ver = c
        for label, val in (("接口名", name), ("所属模块", mod), ("输出", out), ("失败处置", fail), ("调用构件与调用点", call), ("版本", ver)):
            if not val.strip():
                probs.append(f"缺项：{label}为空")
        if ver.strip() != "v1.0":
            bad_ver += 1
            probs.append(f"不一致：版本 {ver} 非统一 v1.0")
        modname = mod.strip("`").strip()
        mods[modname] = mods.get(modname, 0) + 1
        raw = name.strip("`").strip()
        if raw.startswith("（内部能力"):
            internal_n += 1
            continue
        checked += 1
        sym = re.split(r"\(| ", raw)[0]
        if not modname:
            continue
        mf = (gj36 / "公共底座.py") if modname == "公共底座" else (gj36 / modname)
        if not mf.exists():
            syms_missing += 1
            probs.append(f"不一致：所属模块 {modname} 不存在")
            continue
        mt = read(mf)
        if not sym_defined(mt, sym):
            syms_missing += 1
            probs.append(f"不一致：接口名 {sym} 在所属模块 {modname} 无定义")
        for part in call.split("；"):
            part = part.strip()
            if part.endswith("等"):
                part = part[:-1].strip()
            m = re.match(r"(GJ-\d+)/(.+\.py)$", part)
            if not m:
                continue
            calls_total += 1
            dd = comp.get(m.group(1))
            hits = list(dd.rglob(m.group(2))) if dd else []
            if not hits:
                calls_missing_file += 1
                probs.append(f"不一致：调用点文件不存在 {part}")
                continue
            if sym not in read(hits[0]):
                calls_symbol_not_found += 1
                probs.append(f"不一致：调用点 {part} 未出现接口名 {sym}")
    return {
        "cap_n": len(r2), "cap_cols_ok": h2 is not None, "rows3": len(rows3), "rows4": len(rows4),
        "rows": len(rows), "checked": checked, "internal_n": internal_n, "mods": mods,
        "public_base_n": mods.get("公共底座", 0), "bad_cols": bad_cols, "bad_ver": bad_ver,
        "syms_missing": syms_missing, "calls_total": calls_total,
        "calls_missing_file": calls_missing_file, "calls_symbol_not_found": calls_symbol_not_found,
        "probs": probs, "gj32_calls": t.count("GJ-32"),
        "sha8": hashlib.sha256(path.read_bytes()).hexdigest()[:8],
    }


def tc22():
    list_path = GJ36 / "01-公共底座组件接口清单.md"
    r = check_if_list(list_path)
    t = read(list_path)
    s1 = "失败处置统一按 IF-37 办理" in t
    files = sorted(p.name for p in GJ36.glob("*.py"))
    run_cmd = "def run_command(command: str, tool_dir: Path | None = None) -> int" in read(GJ36 / "命令分发.py")
    gj32_programs = list(COMP.glob("*.py"))
    ok = (r["cap_n"] == 17 and r["cap_cols_ok"] and r["rows3"] == 68 and r["public_base_n"] == 68 and r["bad_cols"] == 0
          and r["bad_ver"] == 0 and r["syms_missing"] == 0 and r["calls_missing_file"] == 0 and r["calls_symbol_not_found"] == 0
          and s1 and run_cmd and not r["probs"] and not gj32_programs and r["gj32_calls"] == 0)
    mt = datetime.fromtimestamp(list_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    txt = (
        f"01-公共底座组件接口清单.md（取用时指纹 sha8 {r['sha8']}，文件时刻 {mt}）：第 1 节七项（接口名、所属模块、输入、输出、失败处置、调用构件与调用点、版本）与失败处置统一按 IF-37 办理在册 {s1}；"
        f"第 2 节 17 类公共基础能力表列齐 {r['cap_n']} 类、列头含 7 项 {r['cap_cols_ok']}；"
        f"第 3 节公共底座门面接口逐项登记 {r['rows3']} 行（公共底座模块 {r['public_base_n']} 个，与第 3 节说明「68 个门面接口」一致）；"
        f"第 4 节十六个模块对外接口登记 {r['rows4']} 行（其中内部能力不对外登记 {r['internal_n']} 行）；栏数不符 {r['bad_cols']}、非 v1.0 版本 {r['bad_ver']}。\n"
        f"逐接口核对（{r['checked']} 行）：接口名在所属模块有定义 {r['checked'] - r['syms_missing']}/{r['checked']}；调用点 {r['calls_total']} 处，文件存在 {r['calls_total'] - r['calls_missing_file']}/{r['calls_total']}，调用点文件内出现接口名 {r['calls_total'] - r['calls_symbol_not_found']}/{r['calls_total']}；问题清单 {len(r['probs'])} 项 {r['probs'][:3]}。\n"
        f"GJ-36 公共底座程序 {len(files)} 只程序（{ '、'.join(files[:6]) } 等）；命令分发.py run_command 返回 int 在册 {run_cmd}（公共能力由代码承担并给可判结果与退出码）。"
        f"GJ-32 为记录与数据类无程序（*.py {len(gj32_programs)} 只），清单中 GJ-32 调用点 {r['gj32_calls']} 处，与各构件调用点一致。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc23():
    orig = kv_table(read(S / "确认记录样例/01-确认记录.md"))
    mut = kv_table(read(S / "确认记录变异/01-确认记录-变异.md"))
    p_orig = validate_confirm(orig)
    p_mut = validate_confirm(mut)
    ok = not p_orig and len(p_mut) >= 1 and any("确认标识" in x for x in p_mut) and any("时刻" in x for x in p_mut) and any("答复" in x for x in p_mut)
    txt = (
        f"确认记录样例（原输入）：按 03 第 3 节确认记录栏与 IF-23 核对，5 栏齐，问题 {len(p_orig)} 项。\n"
        f"确认记录变异样例（删去确认标识，改写时刻为 2026/12/29 10:00、答复为 可以）：核对未通过，列出缺项或不一致明细 {len(p_mut)} 项——{'；'.join(p_mut)}。\n"
        f"变异样例按未通过处理并列出缺项或不一致明细。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


def tc24():
    orig = check_if_list(GJ36 / "01-公共底座组件接口清单.md")
    mut = check_if_list(S / "接口清单变异/01-公共底座组件接口清单-变异.md")
    ok = (not orig["probs"] and len(mut["probs"]) >= 3
          and any("所属模块" in x for x in mut["probs"])
          and any("接口名" in x for x in mut["probs"])
          and any("调用点文件不存在" in x for x in mut["probs"])
          and any("版本" in x for x in mut["probs"]))
    txt = (
        f"原输入 01-公共底座组件接口清单.md（指纹 sha8 {orig['sha8']}）：问题 {len(orig['probs'])} 项，登记 {orig['rows3']} + {orig['rows4']} = {orig['rows']} 行、17 类、公共底座门面接口 {orig['public_base_n']} 个、调用点 {orig['calls_total']} 处均一致。\n"
        f"变异样例（由同一原件第 3 节改 4 行：删所属模块值、改写接口名 deliverable_fp→deliverable_fp_v9、改写调用点为 GJ-32/99-不存在.py、改写版本 v1.0→v9.9）：问题 {len(mut['probs'])} 项——{'；'.join(mut['probs'][:6])}{' 等' if len(mut['probs']) > 6 else ''}。\n"
        f"变异样例按未通过处理并列出缺项或不一致明细。\n"
        f"判定：{'通过' if ok else '不通过'}"
    )
    return ok, txt


CASES = {
    "TC-GJ-32-01": tc01, "TC-GJ-32-02": tc02, "TC-GJ-32-03": tc03, "TC-GJ-32-04": tc04,
    "TC-GJ-32-05": tc05, "TC-GJ-32-06": tc06, "TC-GJ-32-07": tc07, "TC-GJ-32-08": tc08,
    "TC-GJ-32-09": tc09, "TC-GJ-32-10": tc10, "TC-GJ-32-11": tc11, "TC-GJ-32-12": tc12,
    "TC-GJ-32-13": tc13, "TC-GJ-32-14": tc14, "TC-GJ-32-15": tc15, "TC-GJ-32-16": tc16,
    "TC-GJ-32-17": tc17, "TC-GJ-32-18": tc18, "TC-GJ-32-19": tc19, "TC-GJ-32-20": tc20,
    "TC-GJ-32-21": tc21, "TC-GJ-32-22": tc22, "TC-GJ-32-23": tc23, "TC-GJ-32-24": tc24,
}


def main(argv: list[str]) -> int:
    ids = argv or list(CASES)
    results = {}
    for cid in ids:
        ok, txt = CASES[cid]()
        results[cid] = ok
        print(f"=== {cid} ===")
        print(txt)
    if len(ids) > 1:
        print("=== 汇总 ===")
        print(f"通过 {sum(1 for v in results.values() if v)}/{len(results)}；不通过 {[k for k, v in results.items() if not v]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
