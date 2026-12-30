#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-04 重做用例核对脚本（只读扫描；输出到标准输出）。"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
BASE = COMP / "GJ-04 判据参数与登记表"
SAMPLE = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-04" / "样例-重做"


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def base_rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def readme_rows():
    readme = (BASE / "README.md").read_text(encoding="utf-8")
    m = re.search(r"表1：九类判据参数表\s*\n+\|.*?\n\|[-| ]+\n((?:\|.*\n)+)", readme)
    rows = re.findall(r"^\|([^|]+)\|([^|]+)\|", m.group(1), re.M)
    out = []
    for cls, loc in rows:
        mm = re.match(r"`([^`]+)`", loc.strip())
        out.append((cls.strip(), mm.group(1) if mm else loc.strip()))
    return out


def tc01():
    print("== TC-GJ-04-01 参数表类别清点 ==")
    rows = readme_rows()
    entries = read_json(BASE / "00-路径登记表.json")["paths"]
    print(f"README 表1 类别数 {len(rows)}：{'、'.join(c for c, _ in rows)}")
    for cls, rel in rows:
        full = base_rel(BASE / rel)
        exists = (BASE / rel).exists()
        exact = [k for k, v in entries.items() if v["path"].rstrip("/") == full.rstrip("/")]
        child = [k for k, v in entries.items()
                 if v["path"].rstrip("/").startswith(full.rstrip("/") + "/")]
        print(f"  {cls} | {rel} | 存在={exists} | 精确登记={exact or '无'}"
              + (f" | 子条目 {len(child)} 条" if child else ""))
    self_entries = [k for k, v in entries.items() if v["path"].endswith("00-路径登记表.json")]
    print(f"paths 条目数 {len(entries)}；指向 00-路径登记表.json 自身条目 {self_entries or '无'}")
    return 0


def tc02():
    print("== TC-GJ-04-02 参数表缺类被列出（样例 登记缺项） ==")
    rows = readme_rows()
    cur = read_json(BASE / "00-路径登记表.json")["paths"]
    fix = read_json(SAMPLE / "登记缺项" / "00-路径登记表.json")["paths"]
    print(f"现行表 paths {len(cur)} 条；样例表 paths {len(fix)} 条；删去逻辑名 {sorted(set(cur) - set(fix))}")
    missing = []
    for cls, rel in rows:
        full = base_rel(BASE / rel)
        if cls == "路径登记":
            ok = (SAMPLE / "登记缺项" / "00-路径登记表.json").exists()
        else:
            keys = [k for k, v in cur.items() if v["path"].rstrip("/") == full.rstrip("/")]
            ok = all(k in fix for k in keys) and bool(keys)
        print(f"  {cls} | 样例登记存在={ok}")
        if not ok:
            missing.append(cls)
    print(f"按九类清点并核逻辑名条目，缺 {len(missing)} 类：{'、'.join(missing) or '无'}")
    print("结论：缺类时列出缺项，核对不通过" if missing else "结论：未见缺项，核对通过")
    return 0


def multi_book(path):
    d = read_json(path)
    rows = d.get("rows") or []
    m = {}
    for r in rows:
        m.setdefault(str(r.get("动作编号") or "").strip(), set()).add(str(r.get("来源") or "").strip())
    return rows, {k: sorted(v) for k, v in m.items() if len(v) > 1}


def tc03():
    print("== TC-GJ-04-03 判据撞册被列出（样例 归属撞册） ==")
    for label, p in (("现行表", BASE / "20-判定规则" / "02-判据归属表.json"),
                     ("样例", SAMPLE / "归属撞册" / "02-判据归属表.json")):
        rows, multi = multi_book(p)
        print(f"  {label}：行 {len(rows)}；动作编号 {len({str(r.get('动作编号')).strip() for r in rows})} 个；归两册及以上 {len(multi)} 处 {multi}")
    return 0


CALL_PAT = re.compile(r"(?<![A-Za-z0-9_./])(path_of|rel_path|tool_rel)\s*\(")


def scan_paths():
    print("== TC-GJ-04-04 按名取值与归属唯一量测 ==")
    files = sorted(p for p in COMP.rglob("*.py") if "__pycache__" not in p.parts)
    call_total = 0
    call_files = []
    for p in files:
        t = p.read_text(encoding="utf-8", errors="replace")
        n = 0
        for ln in t.splitlines():
            s = ln.strip()
            if s.startswith("#"):
                continue
            for m in CALL_PAT.finditer(ln):
                before = ln[:m.start()].strip()
                if before.endswith("def"):
                    continue
                n += 1
        if n:
            call_total += n
            call_files.append((str(p.relative_to(COMP)), n))
    print(f"扫描构件脚本 {len(files)} 只（*.py，排 __pycache__）；按名取路径调用（path_of/rel_path/tool_rel）文件 {len(call_files)} 只，调用 {call_total} 处")
    # 写死路径候选：字面构造的构件/注册资源路径（非运行态、非旧工具目录）
    pats = [
        re.compile(r'"(GJ-\d{2} [^"]+)"'),
        re.compile(r'"(00-文档编制工具-pro/[^"]*)"'),
    ]
    print("写死构件路径候选（逐行检出，按文件计）：")
    cand = []
    for p in files:
        rel = str(p.relative_to(COMP))
        if "GJ-18 九只钩子脚本" in rel:
            continue  # 钩子运行态约束按 GJ-18 自身约定另核
        for i, ln in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            s = ln.strip()
            if s.startswith("#"):
                continue
            for pat in pats:
                for m in pat.finditer(ln):
                    if re.match(r"^\d+$", m.group(1)) or m.group(1).startswith("GJ-04 判据参数与登记表/00-路径登记表.json") and "路径登记.py" in rel:
                        continue
                    cand.append((rel, i, m.group(1), s[:110]))
    seen = set()
    for rel, i, lit, s in cand:
        key = (rel, i)
        if key in seen:
            continue
        seen.add(key)
        print(f"  {rel}:{i} | {lit} | {s}")
    print(f"候选命中 {len(seen)} 行")
    rows, multi = multi_book(BASE / "20-判定规则" / "02-判据归属表.json")
    print(f"判据归属表：行 {len(rows)}；归多册 {len(multi)} 条")
    return 0


def norm_sha(p):
    return hashlib.sha256(Path(p).read_text(encoding="utf-8").encode("utf-8")).hexdigest()[:8]


def raw_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:8]


def tc0507():
    print("== TC-GJ-04-05/07 派生件与指纹 ==")
    idx = read_json(BASE / "50-判据摘录" / "索引.json")
    sources = idx["sources"]
    blocks = sum(len(v.get("blocks", [])) for v in sources.values())
    print(f"50-判据摘录 索引：来源 {len(sources)} 份；摘录块 {blocks} 块；generated_at {idx.get('generated_at')}")
    raw_bad, norm_bad, block_bad = [], [], []
    for src, info in sources.items():
        p = ROOT / src
        if not p.is_file():
            norm_bad.append((src, "missing")); continue
        if raw_sha(p) != info["fp"]:
            raw_bad.append((src, info["fp"], raw_sha(p), norm_sha(p), p.read_bytes().count(b"\r\n")))
        if norm_sha(p) != info["fp"]:
            norm_bad.append((src, info["fp"], norm_sha(p)))
        lines = p.read_text(encoding="utf-8").splitlines()
        if len(lines) != int(info.get("lines", 0)):
            block_bad.append(f"{src} 行数 {len(lines)} 记 {info.get('lines')}")
        for b in info.get("blocks", []):
            fp = ROOT / b["path"]
            if not fp.is_file():
                block_bad.append("缺摘录文件 " + b["path"]); continue
            tl = fp.read_text(encoding="utf-8").splitlines()
            want = lines[int(b["start"]) - 1:int(b["end"])]
            got = tl[int(b["body_start"]) - 1:int(b["body_end"])]
            if got != want:
                block_bad.append("正文不符 " + b["path"])
    print(f"来源指纹按原始字节核不符 {len(raw_bad)} 份：")
    for src, rec, raw, norm, cr in raw_bad:
        print(f"  {src} | 记 {rec} | 原始字节 {raw} | 归一换行 {norm} | 与记录{'一致' if rec == norm else '不一致'} | CRLF 行 {cr}")
    print(f"来源指纹按归一换行核不符 {len(norm_bad)} 份；摘录正文/行数不符 {len(block_bad)} 处")
    bdir = BASE / "40-类型接入"
    bfs = sorted(bdir.glob("*.json"))
    badb = []
    for f in bfs:
        d = read_json(f)
        for key in ("manual", "binding_source", "source_list"):
            v = d.get(key)
            if isinstance(v, dict) and v.get("path"):
                p = ROOT / v["path"]
                if not p.is_file():
                    badb.append((f.name, key, "missing"))
                elif norm_sha(p) != v.get("fp"):
                    badb.append((f.name, key, f"记 {v.get('fp')} 归一 {norm_sha(p)} 原始 {raw_sha(p)}"))
    print(f"40-类型接入 绑定件 {len(bfs)} 份；来源指纹按归一换行核对不符 {len(badb)} 处")
    for x in badb:
        print("  ", x)
    return 0


def tc06():
    print("== TC-GJ-04-06 变更遗漏被列出（样例 变更遗漏） ==")
    d = read_json(SAMPLE / "变更遗漏" / "派生件清单.json")
    have = set(d.get("实有") or [])
    should = d.get("应有") or []
    missing = [x for x in should if x not in have]
    print(f"应有 {len(should)} 份；实有 {len(have)} 份；漏重出 {len(missing)} 份：{missing}")
    fd = read_json(SAMPLE / "变更遗漏" / "派生件指纹登记.json")
    names = [e.get("名") for e in fd.get("派生件", [])]
    print(f"指纹登记 {len(names)} 条；缺登记 {[x for x in should if x not in names]}")
    print("结论：漏 1 项时列出，核对不通过" if missing else "结论：无遗漏")
    return 0


def tc08():
    print("== TC-GJ-04-08 核查参数与归属 ==")
    adir = BASE / "20-判定规则" / "04-核查参数"
    fs = sorted(adir.glob("*.json"))
    print(f"04-核查参数 JSON {len(fs)} 份：{'、'.join(f.name for f in fs)}")
    d = read_json(BASE / "20-判定规则" / "02-判据归属表.json")
    hits = []
    for r in d["rows"]:
        for s in r.get("子项") or []:
            if isinstance(s, dict) and "命名核对" in str(s.get("落点") or ""):
                hits.append((r["动作编号"], s.get("子项"), s.get("落点")))
    print(f"归属表含 命名核对 落点的行：{hits}")
    return 0


def tc09():
    print("== TC-GJ-04-09 核查参数缺项（样例） ==")
    adir = BASE / "20-判定规则" / "04-核查参数"
    have = sorted(f.name for f in adir.glob("*.json"))
    sd = read_json(SAMPLE / "核查参数缺项" / "参数清单.json")
    missing = [x for x in sd.get("应有", []) if x not in sd.get("实有", [])]
    print(f"现行实有 {len(have)} 份；样例应有 {len(sd.get('应有', []))} 份 实有 {len(sd.get('实有', []))} 份；缺 {missing}")
    rec = read_json(SAMPLE / "核查参数缺项" / "判据查取记录.json")
    print("判据查取记录：", json.dumps(rec, ensure_ascii=False))
    return 0


def tc1011():
    print("== TC-GJ-04-10/11 规则改版五步与样例 ==")
    conv = (COMP / "GJ-23 规则改版维护流程与回归入口" / "01-规则改版流程约定.md").read_text(encoding="utf-8")
    for ln in conv.splitlines():
        s = ln.strip()
        if re.match(r"^\d\. ", s):
            print("  " + s[:130])
    for name in ("改版合规样例", "改版不一致"):
        p = SAMPLE / name / "改版批次记录.json"
        d = read_json(p)
        print(f"  {name}：批次状态 {d.get('批次状态')}；旧版保留 {d.get('旧版保留')}；步骤 {[(s['步'], s['名称'], s['状态']) for s in d.get('步骤', [])]}")
    return 0


def main():
    for fn in (tc01, tc02, tc03, scan_paths, tc0507, tc06, tc08, tc09, tc1011):
        fn()
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
