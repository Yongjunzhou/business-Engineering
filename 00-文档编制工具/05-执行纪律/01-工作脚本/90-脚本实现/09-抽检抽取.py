#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽检：按风险取样、随机抽取与抽查毒样。\n\n用法：\n    python 09-抽检抽取.py 风险 --report <五查报告.json> [--out-dir <目录>]\n    python 09-抽检抽取.py 随机 --dir <关目录> [--dir <步目录> ...] --n 3 --out <抽检单> [--ledger <抽检台账>]\n    python 09-抽检抽取.py 毒样 --file <稿件> --poison-file <毒样库> --out <抽检单> --answer-out <答案.json>\n    python 09-抽检抽取.py 毒样核对 --answer <答案.json> --report <确认人报出>"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    FAIL, ROOT, TOOL_DIR, ensure_utf8, process_doc_filename,
)


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in 子命令:
        print(__doc__)
        return 0 if "--help" in sys.argv else 2
    name = sys.argv.pop(1)
    return 子命令[name]()


# -------------------------------------------------------- -------- 风险

CONTROL = 1


def 风险_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--percent", type=float, default=0.10)
    ap.add_argument("--min-random", type=int, default=3)
    args = ap.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    steps = {k: v for k, v in report.get("steps", {}).items() if k != "批次"}
    if not steps:
        print("报告里没有步")
        return 2

    root = Path(report.get("root") or ".")
    out_dir = Path(args.out_dir) if args.out_dir else root / "抽检单"
    out_dir.mkdir(parents=True, exist_ok=True)

    ranked = sorted(steps, key=lambda s: (-steps[s]["risk"], s))
    picked = list(ranked[:3])

    batch = report.get("batch") or "batch"
    seed = int(hashlib.sha256(batch.encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    pool = [s for s in ranked if s not in picked]
    k = max(args.min_random, int(round(len(steps) * args.percent)))
    k = min(k, len(pool))
    picked += rng.sample(pool, k)

    lowest = ranked[-1]
    if lowest not in picked:
        picked.append(lowest)

    picked = sorted(set(picked), key=ranked.index)
    lines = ["# 抽检名单", "",
             f"批次 {batch}｜种子 {seed:08x}｜共 {len(steps)} 步，抽 {len(picked)} 步",
             "", "| 步号 | 风险分 | 选中理由 |", "|---|---|---|"]
    reasons = {s: "风险前 3" for s in ranked[:3]}
    for s in picked:
        if s not in reasons:
            reasons[s] = "随机" if s != lowest else "最低风险对照"
        lines.append(f"| {s} | {steps[s]['risk']} | {reasons[s]} |")
    (out_dir / "抽检名单.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for s in picked:
        fs = steps[s]["findings"]
        fails = [f for f in fs if f["severity"] == FAIL][:12]
        step_dir = report.get("step_dirs", {}).get(s, "")
        cmd = (f'python "00-文档编制工具/05-执行纪律/01-工作脚本/05-现行命令/04-五查总跑.py" '
               f'总跑 "{step_dir}" --mode strict --role reviewer --batch {batch} '
               f'--profile {report.get("profile", "doc-authoring")}')
        body = [
            f"# 抽检单 {s}",
            "",
            f"批次 {batch}｜风险分 {steps[s]['risk']}｜"
            f"FAIL {steps[s]['fail']} / WARN {steps[s]['warn']}",
            "",
            "## 一 这一步的断言",
            "",
            f"见 `{step_dir}/路由卡.md` 与 `D-1-1` 首段。",
            "",
            "## 二 源证",
            "",
            f"打开 `{step_dir}/{process_doc_filename('D-1-1', s)}` 的读据表；"
            "逐行核对引句、行号、指纹。",
            "",
            "## 三 果证",
            "",
            f"打开 `{step_dir}/{process_doc_filename('D-1-5', s)}` 与产出落点；"
            "核对摘句与指纹。",
            "",
            "## 四 复跑",
            "",
            "```bash",
            cmd,
            "```",
            "",
            "## 五 三问三答",
            "",
            "| 问题 | 过 | 不过 |",
            "|---|---|---|",
            "| 引句在标称行段内，且与这一步有关？ |  |  |",
            "| 产出落在标称位置，且不是模板话？ |  |  |",
            "| 复跑结果与回执一致？ |  |  |",
            "",
            "## 六 本步已报发现（供对照，不替代亲核）",
            "",
        ]
        if fails:
            body.append("| 查 | 规则 | 说明 |")
            body.append("|---|---|---|")
            for f in fails:
                body.append(f"| {f['check']} | {f['rule']} | {f['detail']} |")
        else:
            body.append("无 FAIL。")
        body.append("")
        body.append("结论：______（过／不过；不过即红牌）")
        (out_dir / f"{s}.md").write_text("\n".join(body) + "\n", encoding="utf-8")

    print(f"抽检 {len(picked)} 步：{'、'.join(picked)}")
    print(f"单据目录 {out_dir}")
    return 0


# -------------------------------------------------------- -------- 随机

SKIP = ("抽检单", "抽检候选", "抽检台账")


def enumerate_md(dirs: list[Path]) -> list[Path]:
    out = []
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            if any(k in p.name for k in SKIP):
                continue
            out.append(p)
    return out


def 随机_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", action="append", required=True)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default="")
    ap.add_argument("--reason", default="首签")
    args = ap.parse_args()

    dirs = [Path(d) for d in args.dir]
    pool = enumerate_md(dirs)
    if len(pool) < args.n:
        print(f"候选只有 {len(pool)} 件，不够抽 {args.n} 件")
        return 2

    listing = "\n".join(str(p).replace("\\", "/") for p in pool)
    pool_fp = hashlib.sha256(listing.encode("utf-8")).hexdigest()[:8]
    seed = secrets.token_hex(8)
    picked = sorted(secrets.SystemRandom().sample(pool, args.n))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [f"# 抽检单（脚本随机抽取）", "",
             f"抽取时刻 {now}；候选 {len(pool)} 件，候选清单指纹 `{pool_fp}`；随机种子 `{seed}`；本签性质：{args.reason}。", "",
             "## 一 候选清单", "",
             "| 序号 | 件 |", "|---|---|"]
    for i, p in enumerate(pool, 1):
        lines.append(f"| {i} | {p.name} |")
    lines += ["", "## 二 抽中三件", "", "| 序 | 件 | 路径 |", "|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} | {str(p).replace(chr(92), '/')} |")
    lines += ["", "## 三 确认人签", "", "| 序 | 件 | 结论 | 签字 | 日期 |", "|---|---|---|---|---|"]
    for i, p in enumerate(picked, 1):
        lines.append(f"| {i} | {p.name} |  |  |  |")
    lines += ["", "结论只写符合或不符合。抽签由脚本定，结论与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    rec = {"event": "draw", "at": now, "pool": len(pool), "pool_fp": pool_fp,
           "seed": seed, "n": args.n, "picked": [p.name for p in picked],
           "out": str(out).replace("\\", "/"), "reason": args.reason}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"候选 {len(pool)} 件，清单指纹 {pool_fp}，种子 {seed}")
    for p in picked:
        print(f"  抽中 {p.name}")
    print(f"抽检单 {out}")
    return 0

# -------------------------------------------------------- -------- 条目

SEP = re.compile(r"^\|?[\s:|-]+\|?$")
LIST = re.compile(r"^([-*+]|\d+\.)\s+(.*)$")


def esc(text: str) -> str:
    return text.replace("|", "\\|")


def iter_items(path: Path) -> list[dict]:
    """把一份 Markdown 拆成可判条目：表行、列表项与段首断言。

    表行跳过表头与分隔行；列表项逐条算；段首断言取每段第一个句号、分号、叹号或问号前的话。
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    items: list[dict] = []
    section = ""
    i = 0
    in_code = False
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code or not s:
            i += 1
            continue
        if s.startswith("|"):
            j = i
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append((j + 1, lines[j]))
                j += 1
            data = block[2:] if len(block) >= 2 and SEP.match(block[1][1].strip()) else block[1:]
            for ln, row in data:
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                if any(cells):
                    items.append({"kind": "表行", "line": ln, "text": "；".join(cells)[:80],
                                  "section": section})
            i = j
            continue
        m = LIST.match(s)
        if m:
            items.append({"kind": "列表项", "line": i + 1, "text": m.group(2).strip()[:80],
                          "section": section})
            i += 1
            continue
        if s.startswith("#"):
            section = s.lstrip("#").strip()
            i += 1
            continue
        if s.startswith((">", "![", "---")):
            i += 1
            continue
        j = i
        para = []
        while j < len(lines):
            t = lines[j].strip()
            if not t or t.startswith(("#", "|", ">", "```")) or LIST.match(t):
                break
            para.append(t)
            j += 1
        text = " ".join(para).strip()
        if text:
            first = re.split(r"[。；！？]", text)[0].strip()
            if first:
                items.append({"kind": "段首", "line": i + 1, "text": first[:80],
                              "section": section})
        i = j if j > i else i + 1
    return items


def 条目_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default="")
    ap.add_argument("--percent", type=float, default=0.20)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--per-section", type=int, default=1)
    ap.add_argument("--seed", default="")
    ap.add_argument("--reason", default="首签")
    args = ap.parse_args()

    pool: list[dict] = []
    for f in [Path(x) for x in args.file]:
        if not f.is_file():
            print(f"文件不存在：{f}")
            return 2
        for it in iter_items(f):
            it["file"] = str(f).replace("\\", "/")
            it["id"] = f"A{len(pool) + 1:03d}"
            pool.append(it)
    if not pool:
        print("没有可判条目")
        return 2

    n = max(args.min, math.ceil(len(pool) * args.percent))
    n = min(n, args.max, len(pool))
    per = max(1, args.per_section)
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = {}
    for it in pool:
        groups.setdefault(it.get("section", ""), []).append(it)
    picked: list[dict] = []
    for group in groups.values():
        picked.extend(rng.sample(group, min(per, len(group))))
    if len(picked) > n:
        picked = rng.sample(picked, n)
    elif len(picked) < n:
        picked_ids = {x["id"] for x in picked}
        remain = [x for x in pool if x["id"] not in picked_ids]
        picked.extend(rng.sample(remain, min(n - len(picked), len(remain))))
    picked.sort(key=lambda x: (x["file"], x["line"]))
    picked_ids = {x["id"] for x in picked}
    uncovered_sections = [sec for sec, group in groups.items()
                          if not any(x["id"] in picked_ids for x in group)]
    uncovered = len(uncovered_sections)
    listing = "\n".join(f'{it["id"]}\t{it["file"]}\t{it["line"]}' for it in pool)
    pool_fp = hashlib.sha256(listing.encode("utf-8")).hexdigest()[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = ["# 抽检单（条目随机抽取）", "",
             f"抽取时刻 {now}；条目 {len(pool)} 条，抽 {n} 条"
             f"（{args.percent:.0%}，向上取整，最少 {args.min} 最多 {args.max}）；"
             f"分层按节，每节至少 {per} 条；未覆盖节 {uncovered}；"
             f"候选清单指纹 `{pool_fp}`；随机种子 `{seed}`；本签性质：{args.reason}。", "",
             "## 一 抽中条目", "",
             "| 序 | 条目号 | 类型 | 位置 | 原文摘句 | 稿里对不对 | 回执报没报 | 缺陷类型 | 证据 | 处置 | 签字 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, it in enumerate(picked, 1):
        lines.append(f'| {k} | {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} '
                     f'| {esc(it["text"])} |  |  |  |  |  |  |')
    lines += ["", "## 二 退回告警", "",
              "| 条目号 | 缺陷类型 | 证据 | 改法 | 下一轮起跑前读 |", "|---|---|---|---|---|",
              "|  |  |  |  |  |",
              "", "## 三 候选条目", "",
              "| 条目号 | 类型 | 位置 | 原文摘句 |", "|---|---|---|---|"]
    for it in pool:
        lines.append(f'| {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} | {esc(it["text"])} |')
    lines += ["", "## 四 未覆盖节", ""]
    for sec in uncovered_sections:
        lines.append(f"- {sec or '（无节标题）'}")
    lines += ["", "结论只写符合或不符合。抽号由脚本定，判与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    rec = {"event": "draw_items", "at": now, "pool": len(pool), "pool_fp": pool_fp,
           "seed": seed, "n": n, "picked": [it["id"] for it in picked],
           "out": str(out).replace("\\", "/"), "reason": args.reason}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"条目 {len(pool)} 条，抽 {n} 条，清单指纹 {pool_fp}，种子 {seed}")
    print("、".join(it["id"] for it in picked))
    print(f"抽检单 {out}")
    return 0


def read_poison(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "|" in s:
            typ, text = s.split("|", 1)
        elif "：" in s:
            typ, text = s.split("：", 1)
        else:
            typ, text = "缺陷", s
        out.append({"type": typ.strip() or "缺陷", "text": text.strip()})
    return out


def 毒样_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--poison-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--answer-out", required=True)
    ap.add_argument("--poison", type=int, default=2)
    ap.add_argument("--percent", type=float, default=0.20)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--seed", default="")
    ap.add_argument("--ledger", default="")
    ap.add_argument("--allow-key-in-repo", action="store_true")
    args = ap.parse_args()

    answer_path = Path(args.answer_out).resolve()
    if answer_path.is_relative_to(ROOT) and not args.allow_key_in_repo:
        print(f"答案文件落在仓内：{answer_path}；换到仓外，或显式加 --allow-key-in-repo")
        return 2

    pool: list[dict] = []
    for f in [Path(x) for x in args.file]:
        if not f.is_file():
            print(f"文件不存在：{f}")
            return 2
        for it in iter_items(f):
            it["file"] = str(f).replace("\\", "/")
            pool.append(it)
    if not pool:
        print("没有可判条目")
        return 2

    poisons = read_poison(Path(args.poison_file))
    if not poisons:
        print("毒样库为空")
        return 2
    seed = args.seed or secrets.token_hex(8)
    rng = random.Random(seed)

    n = max(args.min, math.ceil(len(pool) * args.percent))
    n = min(n, args.max, len(pool))
    picked = rng.sample(pool, n)
    poison_n = min(max(1, args.poison), len(poisons))
    chosen_poison = rng.sample(poisons, poison_n)

    mixed: list[dict] = []
    for i, it in enumerate(picked, 1):
        mixed.append({"id": f"A{i:03d}", "kind": it["kind"], "file": it["file"],
                      "line": it["line"], "text": it["text"]})
    answer = []
    for i, p in enumerate(chosen_poison, 1):
        loc = rng.choice(pool)
        pid = f"A{len(picked) + i:03d}"
        mixed.append({"id": pid, "kind": "段首", "file": loc["file"],
                      "line": loc["line"], "text": p["text"]})
        answer.append({"id": pid, "type": p["type"], "text": p["text"],
                       "file": loc["file"], "line": loc["line"]})
    mixed.sort(key=lambda x: (x["file"], x["line"], x["id"]))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 抽检单（含毒样）", "",
             f"抽取时刻 {now}；正常条目 {len(picked)} 条，混入 {len(answer)} 条；"
             f"随机种子 `{seed}`。确认人报出全部毒样，该次抽检才算有效；"
             "少一处，作废重抽。回报时在表内「报出毒样」列写是，"
             "或在表前单写一行「报出毒样：A001、A002」。", "",
             "## 一 抽中条目", "",
             "| 序 | 条目号 | 类型 | 位置 | 原文摘句 | 稿里对不对 | 报出毒样 | 缺陷类型 | 证据 | 处置 | 签字 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, it in enumerate(mixed, 1):
        lines.append(f'| {k} | {it["id"]} | {it["kind"]} | {it["file"]}:{it["line"]} '
                     f'| {esc(it["text"])} |  |  |  |  |  |  |')
    lines += ["", "结论只写符合或不符合。抽号与毒样由脚本定，判与签字由确认人给。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    poison_ids = {a["id"] for a in answer}
    answer_payload = {"seed": seed, "out": str(out), "poison": answer,
                      "normal": [x["id"] for x in mixed if x["id"] not in poison_ids]}
    answer_path.parent.mkdir(parents=True, exist_ok=True)
    answer_path.write_text(json.dumps(answer_payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    answer_fp = hashlib.sha256(answer_path.read_bytes()).hexdigest()[:8]

    rec = {"event": "draw_poison", "at": now, "pool": len(pool), "seed": seed,
           "normal": len(picked), "poison": len(answer), "answer_fp": answer_fp,
           "out": str(out).replace("\\", "/"), "answer": str(answer_path)}
    if args.ledger:
        lp = Path(args.ledger)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"正常 {len(picked)} 条，混入毒样 {len(answer)} 条，种子 {seed}")
    print(f"抽检单 {out}")
    print(f"答案 {answer_path}（仓外）")
    return 0


def 毒样核对_main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--answer", required=True)
    ap.add_argument("--report", required=True)
    args = ap.parse_args()
    answer = json.loads(Path(args.answer).read_text(encoding="utf-8"))
    expected = {p["id"] for p in answer.get("poison") or []}
    text = Path(args.report).read_text(encoding="utf-8", errors="replace")
    got: set[str] = set()
    header: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if header is None and any("报出毒样" in c for c in cells):
                header = cells
                continue
            if header is not None and len(cells) >= len(header):
                if ("条目号" in header and "报出毒样" in header):
                    id_i = header.index("条目号")
                    rep_i = header.index("报出毒样")
                    rep = cells[rep_i]
                    if rep and rep not in ("否", "无", "—", "-", ""):
                        got.update(re.findall(r"A\d{3}", cells[id_i] + " " + rep))
            continue
        if "报出毒样" in line:
            got.update(re.findall(r"A\d{3}", line))
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    print(f"毒样 {len(expected)} 处；报出 {len(got)} 处")
    if missing:
        print("少报：" + "、".join(missing) + "；该次抽检作废，重抽")
    if extra:
        print("多报：" + "、".join(extra) + "（不计入有效报出）")
    if not missing and not extra:
        print("全部报出，该次抽检有效")
    return 1 if missing else 0


子命令 = {
    "风险": 风险_main,
    "随机": 随机_main,
    "条目": 条目_main,
    "毒样": 毒样_main,
    "毒样核对": 毒样核对_main,
}


if __name__ == "__main__":
    sys.exit(main())
