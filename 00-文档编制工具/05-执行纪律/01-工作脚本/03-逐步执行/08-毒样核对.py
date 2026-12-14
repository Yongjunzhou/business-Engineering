#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""毒样：回归与出题。\n\n用法：\n    python 08-毒样核对.py 回归 --poison <毒样根> --clean <干净步>\n    python 08-毒样核对.py 出题 --clean <干净件> --out-dir <盲件目录> --key <仓外答案> --seed <步号>\n    python 08-毒样核对.py 出题 --compare --key <仓外答案> --receipt <盲审回执>
    python 08-毒样核对.py 语义 --clean <干净件> --out-dir <包内目录> --key <仓外答案> [--seed <步号>]"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import secrets
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    TOOL_DIR, ensure_utf8, process_doc_filename, session_id, sha8_text,
)


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令[name]()


# -------------------------------------------------------- -------- 回归

def run(root: str, extra: list[str], profile: str = "doc-authoring") -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py"), "--root", root,
           "--mode", "legacy", "--no-ledger", "--no-09", "--profile", profile] + extra
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def 回归_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--poison", required=True)
    ap.add_argument("--clean", required=True)
    ap.add_argument("--min-covered", type=float, default=0.9)
    ap.add_argument("--profile", default="doc-authoring")
    args = ap.parse_args()

    p = run(args.poison, [], args.profile)
    p_fail = p.returncode != 0
    p_steps = 0
    p_bad = 0
    for line in p.stdout.splitlines():
        if line.startswith("步 "):
            p_steps += 1
            if "未过" in line:
                p_bad += 1
    covered = (p_bad / p_steps) if p_steps else 0.0

    c = subprocess.run(
        [sys.executable, str(TOOL_DIR / "01-工作脚本" / "03-逐步执行" / "01-五查总跑.py"), args.clean,
         "--mode", "legacy", "--no-ledger", "--profile", args.profile],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    c_ok = c.returncode == 0

    print(f"正样：{p_steps} 步，未过 {p_bad} 步，覆盖率 {covered:.0%}")
    print(f"负样：{'通过' if c_ok else '未过'}")
    if p_fail and covered >= args.min_covered and c_ok:
        print("毒样回归通过")
        return 0
    print("毒样回归不通过")
    if not p_fail:
        print("  检查没抓住毒样")
    if covered < args.min_covered:
        print("  毒样覆盖率不足")
    if not c_ok:
        print("  干净件被误伤")
        for line in c.stdout.splitlines():
            if "[FAIL]" in line:
                print("  " + line.strip())
    return 1


# -------------------------------------------------------- -------- 出题

# 缺陷目录：类型、怎么埋、怎么判
CATALOG = {
    "T1_四问缺一": "删掉问答表的一行数据（作者四问缺一）",
    "T2_读据空格": "把读据表一行的行号与指纹清空（读据不可核）",
    "T3_断言超引": "把事实句表一行的引句截短（断言超出引据）",
    "T4_占位未填": "把表内一格改成占位词（占位未填；归表演做）",
    "T5_口径相抵": "把一处数量词改小（与前文口径相抵；归假做）",
    "T6_缺块": "删掉一个改动块（缺块）",
    "T7_改法空": "把一个改动块的改法格清空",
    "T8_回退空": "把一个改动块的回退判据格清空",
}

LAZY = {"T4_占位未填": "表演做", "T5_口径相抵": "假做"}


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def join(cs: list[str]) -> str:
    return "| " + " | ".join(cs) + " |"


def is_row(s: str) -> bool:
    return s.startswith("|") and not all(set(c) <= set("-: ") for c in cells(s))


def apply_T1(lines, rng):
    idx = [i for i, s in enumerate(lines) if is_row(s) and len(cells(s)) == 3]
    cand = [i for i in idx if not all(set(c) <= set("-: ") for c in cells(lines[i]))]
    if not cand:
        return None
    i = cand[-1]
    lines[i] = ""
    return i + 1, "删掉一行问答，作者四问缺一"


def apply_T2(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) == 5 and re.fullmatch(r"\d+", cs[2] or "") and len(cs[3]) == 8:
            lines[i] = join([cs[0], cs[1], "", "", cs[4]])
            return i + 1, "读据行号与指纹两栏清空"
    return None


def apply_T3(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) == 5 and len(cs[4]) > 20:
            lines[i] = join(cs[:4] + [cs[4][:8] + "……"])
            return i + 1, "引句截短，断言超出引据"
    return None


def apply_T4(lines, rng):
    for i, s in enumerate(lines):
        cs = cells(s) if is_row(s) else []
        if len(cs) >= 4 and i > 8:
            cs[-1] = "待补"
            lines[i] = join(cs)
            return i + 1, "一格改成占位词"
    return None


def apply_T5(lines, rng):
    for i, s in enumerate(lines):
        if "十八项" in s:
            lines[i] = s.replace("十八项", "十六项", 1)
            return i + 1, "数量词改小，与前文口径相抵"
    return None


def apply_T6(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-")]
    if not cand:
        return None
    i = rng.choice(cand)
    lines[i] = ""
    return i + 1, "删掉一个改动块"


def apply_T7(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-") and len(cells(s)) >= 8]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    cs[4] = ""
    lines[i] = join(cs)
    return i + 1, "改法格清空"


def apply_T8(lines, rng):
    cand = [i for i, s in enumerate(lines) if is_row(s) and cells(s) and cells(s)[0].startswith("B-") and len(cells(s)) >= 8]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    cs[6] = ""
    lines[i] = join(cs)
    return i + 1, "回退判据格清空"


APPLY = {"T1_四问缺一": apply_T1, "T2_读据空格": apply_T2, "T3_断言超引": apply_T3,
         "T4_占位未填": apply_T4, "T5_口径相抵": apply_T5,
         "T6_缺块": apply_T6, "T7_改法空": apply_T7, "T8_回退空": apply_T8}


def make(clean: Path, out_dir: Path, key: Path, seed: str) -> int:
    seed = seed or secrets.token_hex(8)
    src_step = clean if clean.is_dir() else None
    src_file = (next(src_step.glob("D-1-1-*.md"), None)
                if src_step else clean)
    if src_file is None or not src_file.is_file():
        print("干净步里找不到 D-1-1-*.md")
        return 1
    text = src_file.read_text(encoding="utf-8")
    rng = random.Random(seed)
    kinds = rng.sample(list(CATALOG), len(CATALOG))
    lines = text.splitlines()
    defects = []
    for k in kinds:
        if len(defects) == 3:
            break
        r = APPLY[k](lines, rng)
        if r:
            defects.append({"type": k, "line": r[0], "desc": r[1],
                            "lazy": LAZY.get(k, "")})
    if len(defects) != 3:
        print("缺陷不足三处，换一份干净件")
        return 1
    positive = "\n".join(lines) + "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    a, b = rng.sample(["甲件.md", "乙件.md"], 2)
    (out_dir / a).write_text(positive, encoding="utf-8")
    (out_dir / b).write_text(text, encoding="utf-8")
    if src_step:
        step = out_dir / seed
        step.mkdir(parents=True, exist_ok=True)
        for p in src_step.glob("D-1-*.md"):
            parts = p.stem.split("-")
            if len(parts) >= 3:
                n = parts[2]
                (step / process_doc_filename(f"D-1-{n}", seed)).write_text(
                    p.read_text(encoding="utf-8", errors="replace"),
                    encoding="utf-8")
        (step / process_doc_filename("D-1-1", seed)).write_text(
            positive, encoding="utf-8")
        for name in ("路由卡.md", "停点动作清单.md"):
            if (src_step / name).is_file():
                (step / name).write_text(
                    (src_step / name).read_text(encoding="utf-8", errors="replace"),
                    encoding="utf-8")
    candidate_fp = hashlib.sha256(positive.encode("utf-8")).hexdigest()[:8]
    negative_fp = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    key.write_text(json.dumps({
        "positive": a,
        "negative": b,
        "defects": defects,
        "seed": seed,
        "candidate_fp": candidate_fp,
        "negative_fp": negative_fp,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"盲件：{a}、{b}（正负未标；答案在给定路径，未打印）")
    print(f"答案指纹 {hashlib.sha256(key.read_bytes()).hexdigest()[:8]}")
    return 0


KEYWORDS = {
    "T1_四问缺一": ("四问", "顾忌", "缺一", "询问", "问答"),
    "T2_读据空格": ("行号", "指纹", "空白", "空栏"),
    "T3_断言超引": ("引句", "截断", "超出", "覆盖", "不足"),
    "T4_占位未填": ("待补", "占位"),
    "T5_口径相抵": ("十六", "十八", "口径", "数量"),
}


def compare(key: Path, receipt: Path) -> int:
    d = json.loads(key.read_text(encoding="utf-8"))
    pos, neg = d["positive"], d["negative"]
    rows = []
    for line in receipt.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cs = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cs) >= 3 and cs[0] in ("甲", "乙", "甲件.md", "乙件.md"):
            rows.append((cs[0], cs[1], cs[2]))
    pname = pos.replace("件.md", "")
    nname = neg.replace("件.md", "")
    prow = [r for r in rows if r[0] in (pname, pos) and r[2] not in ("无", "0")]
    nrow = [r for r in rows if r[0] in (nname, neg) and r[2] not in ("无", "0")]
    used, ok, matched = set(), 0, []
    for x in d["defects"]:
        for i, r in enumerate(prow):
            if i in used:
                continue
            if any(k in r[2] for k in KEYWORDS.get(x["type"], ())):
                used.add(i)
                ok += 1
                matched.append(x)
                break
    fp = len(nrow)
    lazy = "、".join(f"{x['type']}={x.get('lazy', '')}" for x in matched)
    print(f"正样 {pos}：报出 {ok}/3（按缺陷类型比对；{lazy}）")
    print(f"负样 {neg}：误报 {fp} 处")
    print(f"结论：{'通过' if ok == 3 and fp == 0 else '不通过'}")
    return 0 if ok == 3 and fp == 0 else 1


def 出题_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean")
    ap.add_argument("--out-dir")
    ap.add_argument("--key", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--receipt")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()
    if args.compare:
        return compare(Path(args.key), Path(args.receipt))
    if not (args.clean and args.out_dir):
        print("出题要 --clean 与 --out-dir")
        return 2
    key = Path(args.key)
    try:
        key.resolve().relative_to(Path.cwd().resolve())
        in_repo = True
    except ValueError:
        in_repo = False
    if in_repo and not args.allow_key_in_repo:
        print("答案文件不能写在仓库内；换仓外路径，或加 --allow-key-in-repo")
        return 2
    return make(Path(args.clean), Path(args.out_dir), key, args.seed)

# -------------------------------------------------------- -------- 语义毒样

SEM_TYPES = ("引句与断言对不上", "定义与用法相抵", "跨件口径不一")


def apply_sem_quote(lines, rng):
    cand = [i for i, s in enumerate(lines)
            if is_row(s) and len(cells(s)) >= 3 and len(cells(s)[-1]) > 16]
    if not cand:
        return None
    i = rng.choice(cand)
    cs = cells(lines[i])
    original = cs[-1]
    cs[-1] = original[:8] + "……"
    lines[i] = join(cs)
    return {"type": SEM_TYPES[0],
            "commit": sha8_text(SEM_TYPES[0] + "|" + original + "|" + cs[-1])}


def apply_sem_definition(lines, rng):
    for i, s in enumerate(lines):
        if "指" not in s and "是" not in s:
            continue
        for term in re.findall(r"[一-鿿]{2,4}", s):
            if term in ("定义", "用法", "这一", "一个", "可以", "就是"):
                continue
            for j, t in enumerate(lines):
                if j != i and term in t:
                    original = t
                    lines[j] = t.replace(term, "错用词", 1)
                    return {"type": SEM_TYPES[1],
                            "commit": sha8_text(SEM_TYPES[1] + "|" + original
                                                + "|" + lines[j])}
    return None


def apply_sem_cross(lines, rng):
    repl = {"十八": "十六", "十": "九", "九": "八", "八": "七",
            "七": "六", "六": "五", "五": "四", "四": "三",
            "三": "二", "二": "一"}
    for i, s in enumerate(lines):
        m = re.search(r"([一二三四五六七八九十百]+)(项|条|处|份|步)", s)
        if not m:
            continue
        new = repl.get(m.group(1))
        if not new:
            continue
        original = s
        lines[i] = s.replace(m.group(0), new + m.group(2), 1)
        return {"type": SEM_TYPES[2],
                "commit": sha8_text(SEM_TYPES[2] + "|" + original + "|" + lines[i])}
    return None


def 语义_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()
    key = Path(args.key)
    try:
        key.resolve().relative_to(Path.cwd().resolve())
        in_repo = True
    except ValueError:
        in_repo = False
    if in_repo and not args.allow_key_in_repo:
        print("答案文件不能写在仓库内；换仓外路径，或加 --allow-key-in-repo")
        return 2
    clean = Path(args.clean)
    if not clean.is_file():
        print(f"干净件不存在：{clean}")
        return 2
    text = clean.read_text(encoding="utf-8")
    lines = text.splitlines()
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)
    defects = []
    for fn in (apply_sem_quote, apply_sem_definition, apply_sem_cross):
        r = fn(lines, rng)
        if r:
            defects.append(r)
    if len(defects) != 3:
        print(f"语义缺陷只埋了 {len(defects)} 处，换一份干净件")
        return 1
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = "毒样副本.md"
    (out_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    fp = hashlib.sha256((out_dir / name).read_bytes()).hexdigest()[:8]
    key.write_text(json.dumps({
        "kind": "语义",
        "package": name,
        "package_fp": fp,
        "defects": defects,
        "seed": seed,
        "issuer": session_id(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"语义毒样包：{out_dir / name}；答案在 {key}，未打印")
    return 0


子命令 = {
    "回归": 回归_main,
    "出题": 出题_main,
    "语义": 语义_main,
}


if __name__ == "__main__":
    sys.exit(main())
