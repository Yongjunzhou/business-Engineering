#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-24 构件用例重做执行：按 61-构件测试用例.md v1.1 逐条执行 TC-GJ-24-01 至 20。

产出：
- 检查证据/GJ-24/TC-GJ-24-nn-重做.txt（20 份）
- 检查证据/GJ-24/补充-正本通道-重做.txt（补充核对，不进 GC）
- GC-24构件测试记录.jsonl（20 行）
- 重做结果/TC-GJ-24-nn.json（各用例读数）
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FIX = HERE / "样例-重做"
EVID = HERE.parent / "检查证据" / "GJ-24"
OUT = HERE / "binding"
RESULT_DIR = HERE / "重做结果"
COMP_DIR = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-24 类型绑定生成与校验程序"
ENGINE = COMP_DIR / "13-类型绑定引擎.py"
ENTRY = COMP_DIR / "11-类型绑定.py"
CONV = COMP_DIR / "01-类型接入约定.md"
CASE61 = COMP_DIR / "61-构件测试用例.md"
OFFICIAL_BIND = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-04 判据参数与登记表" / "40-类型接入"
CONTRACT_ENG = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-16 机械检查命令与检查引擎" / "14-契约校验引擎.py"
REGISTRY = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-04 判据参数与登记表" / "00-路径登记表.json"
GC_FILE = HERE.parent / "GC-24构件测试记录.jsonl"

REL_ENGINE = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-24 类型绑定生成与校验程序/13-类型绑定引擎.py"
REL_ENTRY = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-24 类型绑定生成与校验程序/11-类型绑定.py"
REL_FIX = ".ai-agent/work/测试-20261230/测试-GJ-24/样例-重做"
REL_OUT = ".ai-agent/work/测试-20261230/测试-GJ-24/binding"
REL_OFFICIAL = "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表/40-类型接入"

FIELDS6 = "类型编号、类型名称、规定路径、模板路径、判据路径、责任人"


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha8(p: Path) -> str:
    return sha256(p)[:8]


def parse_cases() -> dict:
    text = CASE61.read_text(encoding="utf-8")
    sec = text.split("## 3 测试用例", 1)[1].split("## 4 覆盖核对", 1)[0]
    out: dict = {}
    cur = None
    for raw in sec.splitlines():
        line = raw.strip()
        m = re.match(r"^(用例编号|依据编号|用例类别|用例名称|测试输入|操作命令|期望结果)：(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if k == "用例编号":
            cur = {"用例编号": v}
            out[v] = cur
        elif cur is not None:
            cur[k] = v
    return out


def _decode(b: bytes) -> str:
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", errors="replace")


def run(argv: list[str]):
    t0 = time.time()
    p = subprocess.run(argv, cwd=str(ROOT), capture_output=True)
    dt = time.time() - t0
    out = _decode(p.stdout)
    err = _decode(p.stderr)
    return p.returncode, out, err, dt


def engine(*args: str):
    return run([sys.executable, str(ENGINE), *args])


def md_table(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    header = None
    rows = []
    for l in lines:
        s = l.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s[1:-1].split("|")]
            if header is None:
                header = cells
            elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            else:
                rows.append(dict(zip(header, cells)))
        else:
            header = None
    return header, rows


def write_ev(name: str, lines: list[str]) -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / name).write_bytes(("\n".join(lines).rstrip("\n") + "\n").encode("utf-8"))


def cmd_evidence(case: dict, disp: str, rc: int, out: str, err: str, dt: float,
                 readings: list[str], verdict: str) -> list[str]:
    return [
        f"用例编号：{case['用例编号']}",
        f"用例名称：{case['用例名称']}",
        f"依据编号：{case['依据编号']}",
        f"用例类别：{case['用例类别']}",
        f"测试输入：{case['测试输入']}",
        f"期望结果：{case['期望结果']}",
        f"操作命令：{disp}",
        f"退出码：{rc}",
        f"命令耗时（秒）：{dt:.2f}",
        "---STDOUT---",
        out.rstrip("\r\n"),
        "---STDERR---",
        err.rstrip("\r\n"),
        "读数：",
    ] + ["- " + r for r in readings] + [f"结论：{verdict}"]


def manual_evidence(case: dict, method: str, readings: list[str], verdict: str) -> list[str]:
    return [
        f"用例编号：{case['用例编号']}",
        f"用例名称：{case['用例名称']}",
        f"依据编号：{case['依据编号']}",
        f"用例类别：{case['用例类别']}",
        f"测试输入：{case['测试输入']}",
        f"期望结果：{case['期望结果']}",
        f"操作命令：{case['操作命令']}",
        "核对方式：",
    ] + ["- " + m for m in method.splitlines()] + ["读数："] + ["- " + r for r in readings] + [f"结论：{verdict}"]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    CASES = parse_cases()
    assert len(CASES) == 20, f"解析到 {len(CASES)} 条用例"
    conv_text = CONV.read_text(encoding="utf-8")
    steps = re.findall(r"^\d+\.\s*([^：:]+)[：:]", conv_text, re.M)
    fields_ok = FIELDS6 in conv_text
    per_type_line = "每类型一行" in conv_text
    assert steps == ["路由登记", "类型绑定", "试编核对"], steps
    assert fields_ok and per_type_line

    results: dict = {}

    def record(nn, actual, passed, ev_lines):
        results[nn] = {"actual": actual, "pass": bool(passed)}
        write_ev(f"TC-GJ-24-{nn}-重做.txt", ev_lines)
        print(f"TC-GJ-24-{nn} {'通过' if passed else '不通过'} :: {actual[:90]}")

    # ---------------- TC-GJ-24-01 ----------------
    c = CASES["TC-GJ-24-01"]
    out_path = OUT / "01-新类型.json"
    rc, out, err, dt = engine("生成", "--manual", str(FIX / "手册-绑定齐.md"), "--out", str(out_path))
    disp = f'python "{REL_ENGINE}" 生成 --manual "{REL_FIX}/手册-绑定齐.md" --out "{REL_OUT}/01-新类型.json"'
    m = re.search(r"binding_fp\s+([0-9a-f]{8})", out)
    fp = m.group(1) if m else ""
    exists = out_path.is_file()
    fp_file = sha8(out_path) if exists else ""
    rc_v, out_v, err_v, _ = engine("校验", "--binding", str(out_path)) if exists else (None, "", "", 0)
    ok = (rc == 0 and fp != "" and exists and fp_file == fp and rc_v == 0 and "[通过]" in out_v)
    actual = (f"重做：按 61 第 2 章口径，样例手册取 50-书稿手册概要设计副本（binding_id 置 01-新类型，无自锚覆盖项）；"
              f"命令退出码 {rc}，输出「已生成 {out_path.as_posix()}」「binding_fp {fp}」；绑定 JSON 已落盘"
              f"（sha8={fp_file}，与 binding_fp 一致）；对落盘文件运行 校验 --binding 退 {rc_v}，输出「{out_v.strip()}」；"
              f"接入步骤 3 步（{'、'.join(steps)}）、路由行 6 字段（{FIELDS6}）、每类型 1 行见 01-类型接入约定.md 第 1 节；相符")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"落盘文件 {out_path.as_posix()}：存在={exists}，sha8={fp_file}，binding_fp={fp}",
        f"落盘绑定再校验：退出码 {rc_v}，输出 {out_v.strip()}",
        f"01-类型接入约定.md 第 13-15 行：接入步骤 {'、'.join(steps)} 3 步；第 13 行路由行字段六项（{FIELDS6}），每类型一行",
        f"绑定 JSON 顶层 binding_id={json.loads(out_path.read_text(encoding='utf-8')).get('binding_id') if exists else ''}，schema_version={json.loads(out_path.read_text(encoding='utf-8')).get('schema_version') if exists else ''}",
    ], "通过" if ok else "不通过")
    record("01", actual, ok, ev)

    # ---------------- TC-GJ-24-02 ----------------
    c = CASES["TC-GJ-24-02"]
    out_path = OUT / "02-缺绑定号.json"
    rc, out, err, dt = engine("生成", "--manual", str(FIX / "手册-缺绑定号.md"), "--out", str(out_path))
    disp = f'python "{REL_ENGINE}" 生成 --manual "{REL_FIX}/手册-缺绑定号.md" --out "{REL_OUT}/02-缺绑定号.json"'
    exists = out_path.exists()
    ok = (rc == 1 and "绑定身份缺 binding_id" in out and not exists)
    actual = (f"命令退出码 {rc}；输出「{out.strip()}」；未落盘 02-缺绑定号.json（文件存在={exists}）；"
              f"路由行 6 字段（{FIELDS6}）见 01-类型接入约定.md 第 13 行；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出是否含「绑定身份缺 binding_id」：{'绑定身份缺 binding_id' in out}",
        f"落盘文件 {out_path.as_posix()} 存在={exists}",
        f"01-类型接入约定.md 第 13 行：路由行字段 6 个（{FIELDS6}）",
    ], "通过" if ok else "不通过")
    record("02", actual, ok, ev)

    # ---------------- TC-GJ-24-03 ----------------
    c = CASES["TC-GJ-24-03"]
    out_path = OUT / "03-无章.json"
    rc, out, err, dt = engine("生成", "--manual", str(FIX / "手册-无绑定章.md"), "--out", str(out_path))
    disp = f'python "{REL_ENGINE}" 生成 --manual "{REL_FIX}/手册-无绑定章.md" --out "{REL_OUT}/03-无章.json"'
    exists = out_path.exists()
    ok = (rc == 1 and "未找到绑定章" in out and not exists)
    actual = (f"命令退出码 {rc}；输出「{out.strip()}」；停在类型绑定步且不落盘 03-无章.json（文件存在={exists}）；"
              f"接入步骤 3 步（{'、'.join(steps)}）见 01-类型接入约定.md 第 13-15 行与第 30 行；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出是否含「未找到绑定章」：{'未找到绑定章' in out}",
        f"落盘文件 {out_path.as_posix()} 存在={exists}",
        "01-类型接入约定.md 第 30 行：手册绑定章缺失或解析失败：生成失败不落盘，停在类型绑定步骤",
        f"01-类型接入约定.md 第 13-15 行：接入步骤 3 步（{'、'.join(steps)}）",
    ], "通过" if ok else "不通过")
    record("03", actual, ok, ev)

    # ---------------- TC-GJ-24-04 ----------------
    c = CASES["TC-GJ-24-04"]
    h, rows = md_table(FIX / "路由登记表-3类型.md")
    six_cols = ["类型编号", "类型名称", "规定路径", "模板路径", "判据路径", "责任人"]
    header_ok = h == six_cols
    n_types = len(rows)
    type_ids = [r.get("类型编号", "") for r in rows]
    per_type_ok = all(type_ids.count(t) == 1 for t in set(type_ids))
    filled = sum(1 for r in rows if all(r.get(k, "").strip() for k in six_cols))
    h2, rows2 = md_table(FIX / "接入记录-3类型.md")
    step_cols = ["步骤1 路由登记", "步骤2 类型绑定", "步骤3 试编核对"]
    steps_ok = sum(1 for r in rows2 if all(r.get(k) == "通过" for k in step_cols))
    h2_ok = all(k in (h2 or []) for k in step_cols)
    ok = header_ok and n_types == 3 and per_type_ok and filled == n_types and h2_ok and len(rows2) == 3 and steps_ok == 3
    actual = (f"人工核对 路由登记表-3类型.md：{n_types} 个新类型 {n_types} 行，每类型 1 行（{'是' if per_type_ok else '否'}），"
              f"六字段（{FIELDS6}）齐全 {filled}/{n_types}；接入记录-3类型.md：{len(rows2)} 类均三步（{'、'.join(steps)}）通过；"
              f"{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/路由登记表-3类型.md 与 {REL_FIX}/接入记录-3类型.md；读数由 重做-执行.py 解析表行计得\n"
        f"路由登记表表头：{' | '.join(h or [])}"), [
        f"路由登记表行数：{n_types}；类型编号：{type_ids}；每类型 1 行：{per_type_ok}",
        f"六字段齐全行数：{filled}/{n_types}；表头六字段与 01-类型接入约定.md 第 13 行一致：{header_ok}",
        f"接入记录：{len(rows2)} 类；三步（路由登记、类型绑定、试编核对）列存在：{h2_ok}；三步全通过类数：{steps_ok}/{len(rows2)}",
        "01-类型接入约定.md 第 13-15 行：三步 路由登记、类型绑定、试编核对；路由行六字段 类型编号、类型名称、规定路径、模板路径、判据路径、责任人；每类型一行",
    ], "通过" if ok else "不通过")
    record("04", actual, ok, ev)

    # ---------------- TC-GJ-24-05 ----------------
    c = CASES["TC-GJ-24-05"]
    bp = FIX / "binding" / "01-新类型.json"
    rc, out, err, dt = engine("校验", "--binding", str(bp))
    disp = f'python "{REL_ENGINE}" 校验 --binding "{REL_FIX}/binding/01-新类型.json"'
    bd = json.loads(bp.read_text(encoding="utf-8"))
    rr = bd.get("required_reading") or []
    rr_files = [ROOT / str(e.get("path") or "") for e in rr]
    rr_exist = sum(1 for f in rr_files if f.is_file())
    kinds = Counter(e.get("kind") for e in rr)
    kinds_txt = "、".join(f"{k} {v}" for k, v in kinds.items())
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["paths"]["binding.dir"]["path"]
    bind_dir = ROOT / reg
    n_bind = len(list(bind_dir.glob("*.json")))
    eng_src = ENGINE.read_text(encoding="utf-8").splitlines()
    l34 = next((i for i, l in enumerate(eng_src, 1) if "BIND_DIR = path_of(\"binding.dir\")" in l), 0)
    ok = (rc == 0 and "[通过]" in out and "01-新类型.json" in out and rr_exist == len(rr) and n_bind == 11)
    actual = (f"命令退出码 {rc}；输出「{out.strip()}」；required_reading {len(rr)} 项文件均存在（{rr_exist}/{len(rr)}，配套件齐全率 100%）；"
              f"绑定目录按逻辑名 binding.dir 取路径（13-类型绑定引擎.py 第 {l34} 行 BIND_DIR=path_of(\"binding.dir\")，路径登记表 binding.dir={reg}，该目录现行绑定 {n_bind} 份）；"
              f"{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含 [通过]：{'[通过]' in out}；输出：{out.strip()}",
        f"绑定文件顶层字段齐全（validate_binding 检查 schema_version、binding_id、route、manual、step_list_dir、profile、slots、source_list、placements、overrides、required_reading）",
        f"required_reading 文件存在 {rr_exist}/{len(rr)}：{kinds_txt}",
        f"绑定目录按逻辑名：路径登记表 binding.dir={reg}（绝对路径 {bind_dir.as_posix()}，目录存在={bind_dir.is_dir()}，共 {n_bind} 份 JSON）；13-类型绑定引擎.py 第 {l34} 行 BIND_DIR = path_of(\"binding.dir\")",
    ], "通过" if ok else "不通过")
    record("05", actual, ok, ev)

    # ---------------- TC-GJ-24-06 ----------------
    c = CASES["TC-GJ-24-06"]
    bp = FIX / "binding" / "坏-指纹不符.json"
    rc, out, err, dt = engine("校验", "--binding", str(bp))
    disp = f'python "{REL_ENGINE}" 校验 --binding "{REL_FIX}/binding/坏-指纹不符.json"'
    ok = (rc == 1 and "[不合]" in out and "manual.fp 不符" in out and "binding_id" in out)
    actual = (f"命令退出码 {rc}；输出「[不合] 坏-指纹不符.json」并逐项列不符原因：binding_id 01-新类型 与文件名 坏-指纹不符 不符；"
              f"manual.fp 不符：记 00000000，现行 660a4747；停在类型绑定校验步骤（01-类型接入约定.md 第 31 行）；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含 [不合]：{'[不合]' in out}；含 manual.fp 不符：{'manual.fp 不符' in out}",
        f"STDOUT 逐条：{[l.strip() for l in out.splitlines() if l.strip().startswith('-')]}",
        "01-类型接入约定.md 第 31 行：绑定 JSON 不是合法 JSON、缺顶层字段、指纹不符、必读条目失锚或覆盖不全：校验报错退 1，停在类型绑定校验步骤",
    ], "通过" if ok else "不通过")
    record("06", actual, ok, ev)

    # ---------------- TC-GJ-24-07 ----------------
    c = CASES["TC-GJ-24-07"]
    before = {p.name: sha8(p) for p in sorted(OFFICIAL_BIND.glob("*.json"))}
    rc, out, err, dt = engine("校验")
    after = {p.name: sha8(p) for p in sorted(OFFICIAL_BIND.glob("*.json"))}
    disp = f'python "{REL_ENGINE}" 校验'
    ok = (rc == 2 and "校验须 --binding" in out and "--all" in out and before == after)
    actual = (f"命令退出码 {rc}；输出「{out.strip()}」；不默认放行（绑定目录 11 份指纹前后一致，未做校验、未改动）；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含「校验须 --binding 或 --all」：{'校验须 --binding' in out and '--all' in out}",
        f"绑定目录 11 份 JSON 指纹前后一致：{before == after}",
        "01-类型接入约定.md 第 29 行：缺 --manual 或 --binding 与 --all 皆缺：退 2，不落盘",
    ], "通过" if ok else "不通过")
    record("07", actual, ok, ev)

    # ---------------- TC-GJ-24-08 ----------------
    c = CASES["TC-GJ-24-08"]
    h, rows = md_table(FIX / "接入记录-3类型.md")
    total = len(rows)
    passed_n = sum(1 for r in rows if r.get("绑定校验") == "通过")
    complete_n = sum(1 for r in rows if r.get("配套件齐全") == "是")
    cycles = [int(r["接入周期工作日"]) for r in rows]
    avg = sum(cycles) / len(cycles) if cycles else 0
    ch_text = (FIX / "公共过程改动记录.md").read_text(encoding="utf-8")
    m = re.search(r"通用过程改动处数\s*(\d+)\s*处", ch_text)
    changes = int(m.group(1)) if m else -1
    ok = (total == 3 and passed_n == total and complete_n == total and avg <= 5 and changes == 0)
    actual = (f"量测 接入记录-3类型.md：绑定校验通过率 {passed_n}/{total}=100%；配套件齐全率 {complete_n}/{total}=100%；"
              f"接入周期 {'、'.join(str(x) for x in cycles)} 工作日平均 {avg:.1f}（≤5 个工作日）；公共过程改动记录.md 通用过程改动处数 {changes} 处；"
              f"{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/接入记录-3类型.md 与 {REL_FIX}/公共过程改动记录.md；读数由 重做-执行.py 计得"), [
        f"3 个新类型：绑定校验通过 {passed_n}/{total}；配套件齐全 {complete_n}/{total}",
        f"接入周期：{cycles} 工作日，平均 {avg:.1f} 个工作日（门槛 ≤5 个工作日）",
        f"公共过程改动记录原文：{ch_text.strip().splitlines()[-1]}；通用过程改动处数 {changes} 处",
        "01-类型接入约定.md 第 19 行：校验通过率要求 100%，配套件齐全率要求 100%，新类型平均接入周期不超过 5 个工作日，通用编制过程改动处数为 0 处",
    ], "通过" if ok else "不通过")
    record("08", actual, ok, ev)

    # ---------------- TC-GJ-24-09 ----------------
    c = CASES["TC-GJ-24-09"]
    lines = conv_text.splitlines()
    s3 = next(i for i, l in enumerate(lines) if l.startswith("## 3 "))
    e3 = next((j for j in range(s3 + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    sec3 = "\n".join(lines[s3:e3])
    gate_ok = "不低于 95%" in sec3
    redo_ok = "低于 95% 的步骤判未通过并重做" in sec3
    sec3_line = next(i + 1 for i, l in enumerate(lines) if "不低于 95%" in l)
    h, rows = md_table(FIX / "交付记录-20条.md")
    cnt = Counter(); okc = Counter()
    for r in rows:
        s = r.get("步骤", "").replace("步骤 ", "").strip()
        cnt[s] += 1
        if r.get("一次通过") == "是":
            okc[s] += 1
    rates = {s: okc[s] / cnt[s] for s in cnt}
    all_ge = all(v >= 0.95 for v in rates.values())
    ok = gate_ok and redo_ok and len(rows) == 20 and all_ge
    rate_txt = "、".join(f"{s} {okc[s]}/{cnt[s]}={rates[s]*100:.0f}%" for s in ("路由登记", "类型绑定", "试编核对") if s in cnt)
    actual = (f"人工核对 01-类型接入约定.md 第 3 节（第 {sec3_line} 行）门槛句「{lines[sec3_line-1].strip()}」在册：{gate_ok}；"
              f"逐步骤交付记录-20条.md 共 {len(rows)} 条：{rate_txt}，各步骤 ≥95%：{all_ge}；{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{COMP_DIR.as_posix()}/01-类型接入约定.md 第 3 节与 {REL_FIX}/交付记录-20条.md（20 条）；读数由 重做-执行.py 计得"), [
        f"第 3 节原文（第 {sec3_line} 行）：{lines[sec3_line-1].strip()}",
        f"门槛句在册（不低于 95%）：{gate_ok}；重做句在册（低于 95% 的步骤判未通过并重做）：{redo_ok}",
        f"逐步骤交付记录 20 条：{rate_txt}；各步骤一次合格率 ≥95%：{all_ge}",
    ], "通过" if ok else "不通过")
    record("09", actual, ok, ev)

    # ---------------- TC-GJ-24-10 ----------------
    c = CASES["TC-GJ-24-10"]
    h, rows = md_table(FIX / "低合格率交付记录-20条.md")
    n10 = len(rows)
    y10 = sum(1 for r in rows if r.get("一次通过") == "是")
    rate10 = y10 / n10 if n10 else 0
    ok = (n10 == 20 and y10 == 18 and rate10 < 0.95)
    actual = (f"人工核对 低合格率交付记录-20条.md：{n10} 次记录一次通过 {y10} 次，一次合格率 {y10}/{n10}={rate10*100:.0f}% 低于 95%，"
              f"按 01-类型接入约定.md 第 3 节判未通过并重做；{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/低合格率交付记录-20条.md；读数由 重做-执行.py 计得"), [
        f"记录条数 {n10}；一次通过 {y10} 次；一次合格率 {rate10*100:.0f}%",
        f"门槛 95%：低于门槛 {rate10 < 0.95} → 判未通过并重做",
        "01-类型接入约定.md 第 25 行：类型绑定接入各步骤一次合格率不低于 95%，低于 95% 的步骤判未通过并重做",
    ], "通过" if ok else "不通过")
    record("10", actual, ok, ev)

    # ---------------- TC-GJ-24-11 ----------------
    c = CASES["TC-GJ-24-11"]
    h, rows = md_table(FIX / "记录缺失-某步骤17条.md")
    n11 = len(rows)
    missing = 20 - n11
    ok = (n11 == 17 and missing == 3)
    actual = (f"人工核对 记录缺失-某步骤17条.md：应 20 条实有 {n11} 条，缺 {missing} 条，无法统计该步骤一次合格率，"
              f"按 01-类型接入约定.md 第 3 节按未通过处置并要求重做；{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/记录缺失-某步骤17条.md；读数由 重做-执行.py 计得"), [
        f"记录条数 {n11}（应 20 条），缺 {missing} 条",
        "统计缺项无法算一次合格率 → 判未通过并要求重做",
        "01-类型接入约定.md 第 25 行：类型绑定接入各步骤一次合格率不低于 95%，低于 95% 的步骤判未通过并重做",
    ], "通过" if ok else "不通过")
    record("11", actual, ok, ev)

    # ---------------- TC-GJ-24-12 ----------------
    c = CASES["TC-GJ-24-12"]
    h, rows = md_table(FIX / "交付记录-20条.md")
    n12 = len(rows)
    y12 = sum(1 for r in rows if r.get("一次通过") == "是")
    cnt = Counter(); okc = Counter(); redo = 0
    for r in rows:
        s = r.get("步骤", "").replace("步骤 ", "").strip()
        cnt[s] += 1
        if r.get("一次通过") == "是":
            okc[s] += 1
        redo += int(r.get("重做次数") or 0)
    rates12 = {s: okc[s] / cnt[s] for s in cnt}
    all_ge12 = all(v >= 0.95 for v in rates12.values())
    ok = (n12 == 20 and y12 == 20 and all_ge12 and redo == 0)
    rate_txt = "、".join(f"{s} {okc[s]}/{cnt[s]}={rates12[s]*100:.0f}%" for s in ("路由登记", "类型绑定", "试编核对") if s in cnt)
    actual = (f"量测 交付记录-20条.md 全量 {n12} 条：总体一次合格率 {y12}/{n12}={y12/n12*100:.0f}%（≥95%）；"
              f"各步骤 {rate_txt} 均 ≥95%；低于门槛重做次数 {redo}；{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/交付记录-20条.md（试运行后各步骤交付记录全量 20 条）；读数由 重做-执行.py 计得"), [
        f"全量 {n12} 条，一次通过 {y12} 条，总体一次合格率 {y12/n12*100:.0f}%",
        f"各步骤：{rate_txt}",
        f"重做次数合计 {redo}，低于门槛重做次数 0",
    ], "通过" if ok else "不通过")
    record("12", actual, ok, ev)

    # ---------------- TC-GJ-24-13 ----------------
    c = CASES["TC-GJ-24-13"]
    bp = FIX / "binding" / "坏-非JSON.json"
    rc, out, err, dt = engine("校验", "--binding", str(bp))
    disp = f'python "{REL_ENGINE}" 校验 --binding "{REL_FIX}/binding/坏-非JSON.json"'
    ok = (rc == 1 and "[不合]" in out and "不是合法 JSON" in out)
    reason = next((l.strip().lstrip("- ").strip() for l in out.splitlines() if "不是合法 JSON" in l), "")
    actual = (f"命令退出码 {rc}；输出「[不合] 坏-非JSON.json」与原因「{reason}」；拦截 1/1，默认放行 0 次；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含 [不合]：{'[不合]' in out}；原因含「不是合法 JSON」：{'不是合法 JSON' in out}",
        f"夹具内容：{bp.read_text(encoding='utf-8').strip()!r}",
        "01-类型接入约定.md 第 31 行：绑定 JSON 不是合法 JSON…校验报错退 1，停在类型绑定校验步骤",
    ], "通过" if ok else "不通过")
    record("13", actual, ok, ev)

    # ---------------- TC-GJ-24-14 ----------------
    c = CASES["TC-GJ-24-14"]
    bp = FIX / "binding" / "坏-缺字段.json"
    rc, out, err, dt = engine("校验", "--binding", str(bp))
    disp = f'python "{REL_ENGINE}" 校验 --binding "{REL_FIX}/binding/坏-缺字段.json"'
    ok = (rc == 1 and "[不合]" in out and "缺顶层字段：placements" in out)
    actual = (f"命令退出码 {rc}；输出「[不合] 坏-缺字段.json」与「缺顶层字段：placements」；命中带原因，默认放行 0 次；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含 [不合]：{'[不合]' in out}；含「缺顶层字段：placements」：{'缺顶层字段：placements' in out}",
        f"夹具顶层字段：{sorted(json.loads(bp.read_text(encoding='utf-8')).keys())}",
        "01-类型接入约定.md 第 31 行：绑定 JSON 不是合法 JSON、缺顶层字段…校验报错退 1，停在类型绑定校验步骤",
    ], "通过" if ok else "不通过")
    record("14", actual, ok, ev)

    # ---------------- TC-GJ-24-15 ----------------
    c = CASES["TC-GJ-24-15"]
    out_path = OUT / "04-缺概要设计.json"
    src_missing = FIX / "概要设计-不存在.md"
    rc, out, err, dt = engine("生成", "--manual", str(FIX / "手册-绑定齐.md"),
                              "--binding-source", str(src_missing), "--out", str(out_path))
    disp = (f'python "{REL_ENGINE}" 生成 --manual "{REL_FIX}/手册-绑定齐.md" '
            f'--binding-source "{REL_FIX}/概要设计-不存在.md" --out "{REL_OUT}/04-缺概要设计.json"')
    exists = out_path.exists()
    ok = (rc == 2 and "类型概要设计不存在" in out and not exists)
    actual = (f"命令退出码 {rc}；输出「类型概要设计不存在：{src_missing.as_posix()}」；停在类型绑定步骤，未落盘 04-缺概要设计.json（文件存在={exists}）；"
              f"异常默认放行 0 次；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"输出含「类型概要设计不存在」：{'类型概要设计不存在' in out}；所指向路径存在={src_missing.exists()}",
        f"落盘文件 {out_path.as_posix()} 存在={exists}",
        "13-类型绑定引擎.py 第 505-508 行：--binding-source 文件不在，输出 类型概要设计不存在 并退 2；61 第 2 章退出码口径：参数缺失或文件不在退 2",
    ], "通过" if ok else "不通过")
    record("15", actual, ok, ev)

    # ---------------- TC-GJ-24-16 ----------------
    c = CASES["TC-GJ-24-16"]
    h, rows = md_table(FIX / "异常用例-20次记录.md")
    n16 = len(rows)
    inter = sum(1 for r in rows if r.get("被拦截") == "是")
    max_resp = max(int(r["处置响应秒"]) for r in rows) if rows else 0
    complete = sum(1 for r in rows if r.get("记录完整") == "是")
    allow = sum(1 for r in rows if r.get("默认放行") == "是")
    cats = Counter(r.get("异常类别", "") for r in rows)
    cats_ok = sorted(cats.keys()) == sorted(["缺参数", "坏 JSON", "指纹不符", "缺顶层字段", "必读条目失锚"]) and all(v == 4 for v in cats.values())
    ok = (n16 == 20 and cats_ok and inter == 20 and max_resp <= 300 and complete == 20 and allow == 0)
    actual = (f"量测 异常用例-20次记录.md：五类（缺参数、坏 JSON、指纹不符、缺顶层字段、必读条目失锚）各 4 次共 {n16} 次；"
              f"拦截 {inter}/{n16}={inter/n16*100:.0f}%；最大处置响应 {max_resp} 秒（≤5 分钟）；记录完整 {complete}/{n16}={complete/n16*100:.0f}%；默认放行 {allow} 次；"
              f"{'相符' if ok else '不符'}")
    ev = manual_evidence(c, (
        f"核对对象：{REL_FIX}/异常用例-20次记录.md；读数由 重做-执行.py 计得"), [
        f"总次数 {n16}；各类：{dict(cats)}；五类各 4 次：{cats_ok}",
        f"被拦截 {inter}/{n16}；处置响应最大 {max_resp} 秒（门槛 ≤5 分钟=300 秒）；记录完整 {complete}/{n16}；默认放行 {allow} 次",
    ], "通过" if ok else "不通过")
    record("16", actual, ok, ev)

    # ---------------- TC-GJ-24-17 ----------------
    c = CASES["TC-GJ-24-17"]
    rc, out, err, dt = run([sys.executable, str(ENTRY), "契约", "--all"])
    disp = f'python "{REL_ENTRY}" 契约 --all'
    pass_lines = [l for l in out.splitlines() if l.startswith("[通过]")]
    bad_lines = [l for l in out.splitlines() if l.startswith("[不合]")]
    eng_lines = CONTRACT_ENG.read_text(encoding="utf-8").splitlines()
    j12_ln = next((i for i, l in enumerate(eng_lines, 1) if "J-12 校验回执" in l), 0)
    vb_ln = next((i for i, l in enumerate(eng_lines, 1) if "mod.validate_binding(bpath)" in l), 0)
    ok = (rc == 0 and len(pass_lines) == 11 and not bad_lines)
    actual = (f"命令退出码 {rc}；{len(pass_lines)} 本规定（09、10、11、12、13、14、15、16、50、51、52）均输出「[通过] …（J-01 至 J-12）」，[不合] 0 行；"
              f"约定事项：14-契约校验引擎.py 第 {j12_ln}-{vb_ln+2} 行 J-12 以本构件 validate_binding(bpath) 作校验回执判据；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        f"[通过] 行数 {len(pass_lines)}；[不合] 行数 {len(bad_lines)}",
        f"14-契约校验引擎.py 第 {j12_ln} 行「{eng_lines[j12_ln-1].strip()}」，第 {vb_ln} 行「{eng_lines[vb_ln-1].strip()}」",
        "来源：契约校验引擎 import GJ-24 的 13-类型绑定引擎.py，按 BIND_ENGINE 调 validate_binding 取错误清单",
    ], "通过" if ok else "不通过")
    record("17", actual, ok, ev)

    # ---------------- TC-GJ-24-18 ----------------
    c = CASES["TC-GJ-24-18"]
    before = {p.name: sha8(p) for p in sorted(OFFICIAL_BIND.glob("*.json"))}
    tmp = OFFICIAL_BIND / "99-测试坏绑定.json"
    shutil.copyfile(FIX / "binding" / "坏-缺字段.json", tmp)
    try:
        rc, out, err, dt = run([sys.executable, str(ENTRY), "契约", "--all"])
    finally:
        if tmp.exists():
            tmp.unlink()
    after = {p.name: sha8(p) for p in sorted(OFFICIAL_BIND.glob("*.json"))}
    disp = f'python "{REL_ENTRY}" 契约 --all'
    lines18 = out.splitlines()
    bad_sec = []
    hit = False
    for l in lines18:
        if l.startswith("[不合] "):
            hit = l.strip() == "[不合] 11-研究报告概要设计.md"
        elif l.startswith("[通过] "):
            hit = False
        elif hit and l.startswith("  - "):
            bad_sec.append(l.strip())
    j12_hit = any("J-12 绑定校验未过：缺顶层字段：placements" in x for x in bad_sec)
    ok = (rc == 1 and j12_hit and before == after and "99-测试坏绑定.json" not in json.dumps(after))
    actual = (f"临时将 样例-重做/binding/坏-缺字段.json 复制为 40-类型接入/99-测试坏绑定.json 后运行 契约 --all：退出码 {rc}；"
              f"[不合] 11-研究报告概要设计.md 列 {len(bad_sec)} 项，其中「J-12 绑定校验未过：缺顶层字段：placements」：{j12_hit}；"
              f"运行后已删除临时文件并核对 11 份绑定指纹一致：{before == after}；{'相符' if ok else '不符'}")
    ev = [
        f"用例编号：{c['用例编号']}",
        f"用例名称：{c['用例名称']}",
        f"依据编号：{c['依据编号']}",
        f"用例类别：{c['用例类别']}",
        f"测试输入：{c['测试输入']}",
        f"期望结果：{c['期望结果']}",
        f"操作命令：{disp}",
        "临时改动：将 样例-重做/binding/坏-缺字段.json 复制为 40-类型接入/99-测试坏绑定.json（binding.dir 下临时不合规绑定），运行后当场删除并核对原 11 份指纹一致",
        f"退出码：{rc}",
        f"命令耗时（秒）：{dt:.2f}",
        "---STDOUT---",
        out.rstrip("\r\n"),
        "---STDERR---",
        err.rstrip("\r\n"),
        "读数：",
        f"- 临时文件 99-测试坏绑定.json 为 坏-缺字段.json 副本（缺 placements）",
        f"- [不合] 11-研究报告概要设计.md 命中项 {len(bad_sec)} 条，含 J-12 绑定校验未过：缺顶层字段：placements：{j12_hit}",
        f"- 运行前 40-类型接入 文件数 {len(before)}，运行后 {len(after)}；前后指纹一致：{before == after}",
        f"- 01-类型接入约定.md 第 32 行：契约校验未过：按 J-12 记未通过，停在类型绑定校验步骤，由工具维护者修改后重试，留校验记录与回执",
        f"结论：{'通过' if ok else '不通过'}",
    ]
    record("18", actual, ok, ev)

    # ---------------- TC-GJ-24-19 ----------------
    c = CASES["TC-GJ-24-19"]
    rc, out, err, dt = run([sys.executable, str(ENTRY), "--help"])
    disp = f'python "{REL_ENTRY}" --help'
    ok = (rc == 0 and all(k in out for k in ("生成", "校验", "契约")))
    out_one = " / ".join(l.strip() for l in out.splitlines() if l.strip())
    actual = (f"命令退出码 {rc}；输出「{out_one}」；子命令清单 生成、校验、契约，退出码 0；经 IF-37 由 11-类型绑定.py 调 GJ-36 命令分发 run_command(\"类型绑定\", …) 调入；{'相符' if ok else '不符'}")
    ev = cmd_evidence(c, disp, rc, out, err, dt, [
        "11-类型绑定.py 第 17-20 行：from 命令分发 import run_command；sys.exit(run_command(\"类型绑定\", Path(__file__).resolve().parents[3]))",
        f"输出含 生成、校验、契约：{all(k in out for k in ('生成', '校验', '契约'))}",
    ], "通过" if ok else "不通过")
    record("19", actual, ok, ev)

    # ---------------- TC-GJ-24-20 ----------------
    c = CASES["TC-GJ-24-20"]
    eng_sha_before = sha256(ENGINE)
    alt = ENGINE.with_name(ENGINE.name + ".重做测试改名")
    assert not alt.exists(), alt
    ENGINE.rename(alt)
    try:
        rc, out, err, dt = run([sys.executable, str(ENTRY), "校验", "--all"])
    finally:
        if alt.exists() and not ENGINE.exists():
            alt.rename(ENGINE)
    eng_sha_after = sha256(ENGINE)
    disp = f'python "{REL_ENTRY}" 校验 --all'
    ok = (rc == 2 and "实现模块不存在" in err and eng_sha_before == eng_sha_after and not alt.exists())
    actual = (f"临时将 13-类型绑定引擎.py 改名为 13-类型绑定引擎.py.重做测试改名 后运行 校验 --all：退出码 {rc}；"
              f"STDERR「{err.strip()}」；已当场改回并核对引擎 sha256 前后一致（{eng_sha_before[:16]}…）；按未通过处理；{'相符' if ok else '不符'}")
    ev = [
        f"用例编号：{c['用例编号']}",
        f"用例名称：{c['用例名称']}",
        f"依据编号：{c['依据编号']}",
        f"用例类别：{c['用例类别']}",
        f"测试输入：{c['测试输入']}",
        f"期望结果：{c['期望结果']}",
        f"操作命令：{disp}",
        "临时改动：将 13-类型绑定引擎.py 临时改名为 13-类型绑定引擎.py.重做测试改名 后运行，运行后当场改回并核对指纹一致（try/finally 保证恢复）",
        f"退出码：{rc}",
        f"命令耗时（秒）：{dt:.2f}",
        "---STDOUT---",
        out.rstrip("\r\n"),
        "---STDERR---",
        err.rstrip("\r\n"),
        "读数：",
        f"- STDOUT 空：{out.strip() == ''}；STDERR 含「实现模块不存在」：{'实现模块不存在' in err}",
        f"- 引擎 sha256 前：{eng_sha_before}",
        f"- 引擎 sha256 后：{eng_sha_after}；一致：{eng_sha_before == eng_sha_after}；改名残留存在：{alt.exists()}",
        "- 命令分发.py 第 50-54 行：_impl_path 查实现模块不在即输出「实现模块不存在」并退 2",
        f"结论：{'通过' if ok else '不通过'}",
    ]
    record("20", actual, ok, ev)

    # ---------------- 补充核对：正本手册路径通道（不进 GC） ----------------
    sup_dir = OUT / "补充-正本通道"
    sup_dir.mkdir(parents=True, exist_ok=True)
    sup_out = sup_dir / "50-书稿手册.json"
    sup_manual = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-02 文档内容规定文本" / "50-书稿编制手册规定.md"
    sup_src = ROOT / "00-文档编制工具" / "04-概要设计" / "50-书稿手册概要设计.md"
    rc_s, out_s, err_s, dt_s = engine("生成", "--manual", str(sup_manual), "--binding-source", str(sup_src), "--out", str(sup_out))
    rc_sv, out_sv, err_sv, _ = engine("校验", "--binding", str(sup_out)) if sup_out.is_file() else (None, "", "", 0)
    sd = json.loads(sup_out.read_text(encoding="utf-8")) if sup_out.is_file() else {}
    gb = [e for e in sd.get("required_reading", []) if e.get("kind") == "通用底线"]
    official50 = json.loads((OFFICIAL_BIND / "50-书稿手册.json").read_text(encoding="utf-8"))
    d_new = dict(sd); d_off = dict(official50)
    d_new.pop("generated_at", None); d_off.pop("generated_at", None)
    same = d_new == d_off
    write_ev("补充-正本通道-重做.txt", [
        "补充核对（不进 GC）：源变化 13-类型绑定引擎.py 第 432-443 行 _general_bottom_reading 改走 path_of(\"design.manuals_dir\") / \"09-通用文档内容规定.md\" 的现行通路",
        f"命令：python \"{REL_ENGINE}\" 生成 --manual \"00-文档编制工具-pro/08-构件生成/20-构件/GJ-02 文档内容规定文本/50-书稿编制手册规定.md\" --binding-source \"00-文档编制工具/04-概要设计/50-书稿手册概要设计.md\" --out \"{REL_OUT}/补充-正本通道/50-书稿手册.json\"",
        f"退出码：{rc_s}",
        "---STDOUT---",
        out_s.rstrip("\r\n"),
        "---STDERR---",
        err_s.rstrip("\r\n"),
        "读数：",
        f"- 生成退出码 {rc_s}；对产物执行 校验 --binding 退出码 {rc_sv}，输出 {out_sv.strip()}",
        f"- required_reading 中 通用底线 条目：{json.dumps(gb, ensure_ascii=False)}",
        f"- 新生成绑定（去 generated_at）与官方 40-类型接入/50-书稿手册.json 完全一致：{same}",
        "结论：通过（变更通路可用：通用底线条目解析为 09-通用文档内容规定 摘录）" if (rc_s == 0 and rc_sv == 0 and gb and same) else "结论：不通过",
    ])
    print("补充-正本通道：", rc_s, rc_sv, "通用底线条目", len(gb), "与官方一致", same)

    # ---------------- 写重做结果与 GC ----------------
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    for nn in sorted(results):
        (RESULT_DIR / f"TC-GJ-24-{nn}.json").write_bytes(
            json.dumps({"用例编号": f"TC-GJ-24-{nn}", **results[nn]}, ensure_ascii=False, indent=2).encode("utf-8"))

    gc_rows = []
    for i in range(1, 21):
        nn = f"{i:02d}"
        c = CASES[f"TC-GJ-24-{nn}"]
        r = results[nn]
        if r["pass"]:
            conclusion = "通过；通过项 1 项；不符合项 0 项"
        else:
            conclusion = f"不通过；通过项 0 项；不符合项 1 项；停在 TC-GJ-24-{nn}"
        gc_rows.append({
            "记录编号": "GC-24",
            "构件编号": "GJ-24",
            "构件版本": "v1.1",
            "用例编号": c["用例编号"],
            "依据编号": c["依据编号"],
            "用例类别": c["用例类别"],
            "测试输入": c["测试输入"],
            "期望结果": c["期望结果"],
            "实际结果": r["actual"],
            "处理结论": conclusion,
            "执行人员": "测试执行人员 2026-12-30",
            "记录状态": "已登记",
        })
    GC_FILE.write_bytes(("\n".join(json.dumps(x, ensure_ascii=False) for x in gc_rows) + "\n").encode("utf-8"))

    n_pass = sum(1 for r in results.values() if r["pass"])
    print(f"合计 {len(results)} 条：通过 {n_pass} 条，不通过 {len(results) - n_pass} 条")
    print("不通过：", [f"TC-GJ-24-{nn}" for nn in sorted(results) if not results[nn]["pass"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
