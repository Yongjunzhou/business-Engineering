# -*- coding: utf-8 -*-
"""GJ-20 构件测试的核对脚本（测试侧工具，非被测构件）。

用法：
  python 核对脚本.py 人工核对 <任务根>
  python 核对脚本.py 字段缺项 <任务根>
  python 核对脚本.py 链校验 <任务根>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 02-台账结构.md 第 3 节逐类必备字段
SPEC_FIELDS = {
    "审查台账.jsonl": ["event", "step", "class", "route", "round", "receipt", "receipt_fp", "ts"],
    "子代理台账.jsonl": ["event", "agent_id", "ts"],
    "五查运行台账.jsonl": ["event", "ts"],
    "构件生成运行台账.jsonl": ["记录编号", "时刻", "事项", "结果", "操作角色"],
    "取证事件.jsonl": ["event", "ts"],
    "快照索引.jsonl": ["event", "document", "fp", "snapshot", "ts"],
    "文档登记.jsonl": ["event", "document", "version", "manager", "ts"],
    "提交历史.jsonl": ["event", "op_id", "document", "base", "new", "kind", "ts"],
    "发布回执.jsonl": ["event", "document", "fp", "版本号", "发布包哈希", "发布人", "发布时刻"],
    "确认事件.jsonl": ["event", "kind", "step", "artifact", "artifact_fp", "confirmer",
                        "answer", "nonce", "ts"],
    "停点台账.jsonl": ["event", "work_item", "stop_id", "round", "ts"],
    "红牌台账.jsonl": ["event", "card_id", "ts"],
    "提示词事件.jsonl": ["event", "session", "ts"],
}


def load_jsonl(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    out = []
    for ln, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if not s:
            continue
        rec = json.loads(s)
        rec["_line"] = ln
        out.append(rec)
    return out


def step_dirs(root: Path) -> list[Path]:
    return sorted(d for d in root.iterdir() if d.is_dir() and re.match(r"^\d+\.\d+$", d.name))


def manual_check(root: Path) -> None:
    steps = step_dirs(root)
    events = load_jsonl(root / "取证事件.jsonl")
    reads = {e.get("read_id"): e for e in events if e.get("event") == "read"}
    writes = [e for e in events if e.get("event") in ("write", "publish")]
    pub = load_jsonl(root / "发布回执.jsonl")
    pub_docs = {str(r.get("document") or "") for r in pub}
    # 必读依据清单
    req = []
    cl = root / "必读依据清单.md"
    if cl.is_file():
        for line in cl.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*(依据-\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
            if m and "文件" not in line:
                req.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    print(f"任务根：{root.name}")
    print(f"步骤目录（步号）：{[s.name for s in steps]}  应做步骤数：{len(steps)}")
    print(f"必读依据清单：{req}")
    done = 0
    missing_all = []
    invented = []
    backfill = []
    covered_pairs = set()
    for sd in steps:
        files = sorted(p.name for p in sd.iterdir() if p.is_file())
        has_read = any(n.startswith("D-5-1") and (sd / n).stat().st_size > 0 for n in files)
        has_out = False
        for n in files:
            if n.endswith(".md") and not n.startswith("D-5-"):
                if f"{sd.name}/{n}" in pub_docs and (sd / n).stat().st_size > 0:
                    has_out = True
        has_gen = any(n.startswith("D-5-2") and (sd / n).stat().st_size > 0 for n in files)
        has_rcpt = any((n.startswith("D-5-3") or "执行单回执" in n) and (sd / n).stat().st_size > 0
                       for n in files)
        items = {"读据": has_read, "产出": has_out, "生成说明": has_gen, "回执": has_rcpt}
        miss = [k for k, v in items.items() if not v]
        if miss:
            missing_all.extend([f"{sd.name} 缺 {'、'.join(miss)}" for _ in [0]])
        else:
            done += 1
        print(f"步骤 {sd.name}：四项 {items}  缺项数 {len(miss)}" + (f"  缺项：{'、'.join(miss)}" if miss else ""))
        # 读据 read_id 核对
        rids = []
        for n in files:
            if n.startswith("D-5-1"):
                rids += re.findall(r"RD-\d+-\d+", (sd / n).read_text(encoding="utf-8"))
        rids = sorted(set(rids))
        for rid in rids:
            ev = reads.get(rid)
            if not ev:
                invented.append(f"{sd.name} {rid} 不在取证事件")
                continue
            src = root / str(ev.get("file") or "")
            lines = src.read_text(encoding="utf-8").splitlines() if src.is_file() else []
            ql = int(ev.get("quote_line") or 0)
            ok_quote = 1 <= ql <= len(lines) and lines[ql - 1] == ev.get("quote")
            if not ok_quote:
                invented.append(f"{sd.name} {rid} 引句与源行不符")
            print(f"  read_id {rid} -> 取证事件 read 行 {ev['_line']}，file={ev.get('file')}，"
                  f"quote_line={ql}，引句与源行一致={ok_quote}")
            covered_pairs.add((sd.name, str(ev.get("file"))))
        # 事后补记：read 事件时刻应不晚于本步 write/publish 的最早时刻
        step_writes = [str(w.get("ts")) for w in writes if str(w.get("step")) == sd.name]
        for rid in rids:
            ev = reads.get(rid)
            if ev and step_writes and str(ev.get("ts")) > min(step_writes):
                backfill.append(f"{sd.name} {rid} ts 晚于写入时刻")
        print(f"  本步 read_id：{rids}；write/publish 最早时刻：{min(step_writes) if step_writes else '无'}")
    total_pairs = len(steps) * len(req)
    covered = sum(1 for (st, f) in covered_pairs for (_, f2, _) in req if f == f2)
    print(f"完成步骤数：{done}/{len(steps)}；应做步骤完成率：{done * 100 // max(1, len(steps))}%")
    print(f"必读依据 read 覆盖：{covered}/{total_pairs}；必读依据读据齐全率："
          f"{(covered * 100 // max(1, total_pairs))}%")
    print(f"编造记录处数：{len(invented)}" + (f" {invented}" if invented else ""))
    print(f"事后补记记录处数：{len(backfill)}" + (f" {backfill}" if backfill else ""))
    print(f"每步四项缺项共 {len(missing_all)} 处" + (f"：{missing_all}" if missing_all else "，缺项数 0"))
    if missing_all:
        print("判定：检出缺项即判不符合（核对不通过）")


def field_check(root: Path) -> None:
    print(f"任务根：{root.name}（02-台账结构.md 第 3 节必备字段核对）")
    for fn, need in SPEC_FIELDS.items():
        p = root / fn
        if not p.is_file():
            continue
        rows = load_jsonl(p)
        for rec in rows:
            missing = [k for k in need if k not in rec or rec.get(k) is None or str(rec.get(k)).strip() == ""]
            if missing:
                print(f"{fn} 行 {rec['_line']}：缺必备字段 {'、'.join(missing)}")
    for extra in ("停点台账.jsonl", "红牌台账.jsonl"):
        pass
    print("字段核对完毕")


def chain_check(root: Path) -> None:
    sys.path.insert(0, str(Path("00-文档编制工具-pro/08-构件生成/20-构件/GJ-20 过程记录格式与台账结构")))
    import 台账读写 as t
    print(f"任务根：{root.name}（台账读写.verify 逐类校验）")
    for cls in t.LEDGER_CLASSES:
        print(f"  {cls}: {t.verify(root, cls)}")


def main() -> int:
    mode = sys.argv[1]
    root = Path(sys.argv[2])
    if mode == "人工核对":
        manual_check(root)
    elif mode == "字段缺项":
        field_check(root)
    elif mode == "链校验":
        chain_check(root)
    else:
        print("未知模式", mode)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
