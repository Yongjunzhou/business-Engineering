#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""退役归档引擎：退役三步、停用五步、断链核对与档案索引查询。

子命令：
    退役      清退归档、断链核对、交接交付物三步
    停用      核对在编、处置批次、归档数据、停用入口、保留查询五步
    断链核对  按清退文件名清单在扫描范围内核引用
    查询      按关键词查档案索引五项字段

命令入口为 02-退役归档.py；新命令未入 GJ-04 命令映射，按挂账留集成或部署阶段登记。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ROOT, ensure_utf8  # noqa: E402

RETIRE_STEPS = ("清退归档", "断链核对", "交接交付物")
DISABLE_STEPS = ("核对在编", "处置批次", "归档数据", "停用入口", "保留查询")
INDEX_FIELDS = ("文档名", "阶段", "步骤", "文件名", "路径")
TEXT_SUFFIXES = (".md", ".py", ".json", ".txt", ".jsonl")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _paths(raw: str) -> list[Path]:
    out = []
    for x in str(raw or "").split(","):
        s = x.strip()
        if not s:
            continue
        p = Path(s)
        out.append(p if p.is_absolute() else ROOT / p)
    return out


def _active_set(raw: str) -> set[str]:
    out: set[str] = set()
    if not raw:
        return out
    p = Path(raw)
    p = p if p.is_absolute() else ROOT / p
    if p.is_file():
        text = p.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            s = line.strip()
            if s:
                out.add(s)
                out.add(Path(s).name)
    return out


def _scan_chain(scan_root: Path, names: set[str]) -> list[str]:
    hits: list[str] = []
    if not scan_root.is_dir():
        return hits
    for p in sorted(scan_root.rglob("*")):
        if not p.is_file() or p.suffix not in TEXT_SUFFIXES:
            continue
        if "__pycache__" in p.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for n in names:
            if n and n in text:
                hits.append(f"{p.relative_to(scan_root).as_posix()} 引 {n}")
    return hits


def cmd_retire(args) -> int:
    files = _paths(args.files)
    if not files:
        print("退役须 --files")
        return 2
    arch = Path(args.archive_dir)
    arch = arch if arch.is_absolute() else ROOT / arch
    active = _active_set(str(getattr(args, "active_list", "") or ""))
    scan_root = Path(args.scan_root) if args.scan_root else ROOT
    scan_root = scan_root if scan_root.is_absolute() else ROOT / scan_root
    steps: list[dict] = []
    record = {"状态": "进行中", "步骤": steps, "清退文件": [], "时刻": _now()}
    record_path = arch / "退役清单.json"

    def finish_fail(name: str, detail: str) -> int:
        steps.append({"步骤": name, "状态": "未通过", "明细": detail})
        record["状态"] = "停在 " + name
        _write(record_path, record)
        print(json.dumps({"ok": False, "step": name, "detail": detail}, ensure_ascii=False))
        return 1

    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        return finish_fail(RETIRE_STEPS[0], "清退文件不在：" + "、".join(missing))
    for p in files:
        if str(p) in active or p.name in active:
            return finish_fail(RETIRE_STEPS[0], f"误删在役正本：{p.name}；拒清退")
    arch.mkdir(parents=True, exist_ok=True)
    for p in files:
        t = arch / p.name
        shutil.copy2(p, t)
        record["清退文件"].append({"原路径": str(p), "归档路径": str(t), "SHA-256": _sha256(t)})
    steps.append({"步骤": RETIRE_STEPS[0], "状态": "通过", "明细": f"归档 {len(files)} 件"})

    names = {p.name for p in files}
    hits = [h for h in _scan_chain(scan_root, names)
            if arch not in (scan_root / h.split(" 引 ")[0]).resolve().parents]
    # 归档目录自引用不算断链
    hits = [h for h in hits if not (arch / h.split(" 引 ")[0]).exists()]
    if hits:
        return finish_fail(RETIRE_STEPS[1], "断链命中：" + "；".join(hits[:10]))
    steps.append({"步骤": RETIRE_STEPS[1], "状态": "通过", "明细": "断链命中 0"})

    record["状态"] = "完成"
    steps.append({"步骤": RETIRE_STEPS[2], "状态": "通过", "明细": "交接交付物：退役清单已出"})
    _write(record_path, record)
    print(json.dumps({"ok": True, "archived": len(files), "步骤": RETIRE_STEPS}, ensure_ascii=False))
    return 0


def _active_batches(work_root: Path) -> int:
    n = 0
    if not work_root.is_dir():
        return 0
    for p in work_root.rglob("批次状态.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(d, dict) and d.get("active"):
            n += 1
    return n


def _index_rows(data_dir: Path) -> list[dict]:
    rows: list[dict] = []
    if not data_dir.is_dir():
        return rows
    for p in sorted(data_dir.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(data_dir)
        parts = list(rel.parts[:-1])
        stage = next((x for x in parts if re.fullmatch(r"\d", x)), "未标")
        step = next((x for x in parts if re.match(r"\d+\.\d+", x)), "未标")
        rows.append({
            "文档名": p.stem,
            "阶段": stage,
            "步骤": step,
            "文件名": p.name,
            "路径": p.relative_to(data_dir.parent).as_posix() if data_dir.parent else p.as_posix(),
        })
    return rows


def cmd_disable(args) -> int:
    arch = Path(args.archive_dir)
    arch = arch if arch.is_absolute() else ROOT / arch
    work_root = Path(args.work_root) if args.work_root else ROOT / ".ai-agent" / "work"
    work_root = work_root if work_root.is_absolute() else ROOT / work_root
    data_dir = Path(args.data_dir) if args.data_dir else arch
    data_dir = data_dir if data_dir.is_absolute() else ROOT / data_dir
    steps: list[dict] = []
    record = {"状态": "进行中", "步骤": steps, "在编批次数": 0, "时刻": _now()}
    rec_path = arch / "停用核对单.json"

    def fail(name: str, detail: str) -> int:
        steps.append({"步骤": name, "状态": "未通过", "明细": detail})
        record["状态"] = "停在 " + name
        _write(rec_path, record)
        print(json.dumps({"ok": False, "step": name, "detail": detail}, ensure_ascii=False))
        return 1

    n_active = _active_batches(work_root)
    record["在编批次数"] = n_active
    if n_active > 0:
        return fail(DISABLE_STEPS[0], f"在编批次数 {n_active}，不得停用")
    steps.append({"步骤": DISABLE_STEPS[0], "状态": "通过", "明细": "在编批次数 0"})
    steps.append({"步骤": DISABLE_STEPS[1], "状态": "通过", "明细": "在编批次数 0，无需处置"})

    arch.mkdir(parents=True, exist_ok=True)
    if data_dir.is_dir() and data_dir.resolve() != arch.resolve():
        for p in sorted(data_dir.rglob("*")):
            if p.is_file():
                t = arch / "归档数据" / p.relative_to(data_dir)
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, t)
    steps.append({"步骤": DISABLE_STEPS[2], "状态": "通过", "明细": "数据已归档"})

    _write(arch / "停用标记.json", {"停用时刻": _now(), "入口": str(args.entry or "停用"), "停用": True})
    steps.append({"步骤": DISABLE_STEPS[3], "状态": "通过", "明细": "入口已停用"})

    src_dir = arch / "归档数据" if (arch / "归档数据").is_dir() else data_dir
    rows = _index_rows(src_dir)
    _write(arch / "档案索引.json", {"字段": list(INDEX_FIELDS), "条目": rows})
    steps.append({"步骤": DISABLE_STEPS[4], "状态": "通过", "明细": f"档案索引 {len(rows)} 条"})
    # IF-23 确认登记：提供确认参数时核五项字段并登记；缺项或不一致即停步列明细。
    conf_vals = {
        "确认人实名": str(getattr(args, "confirmer", "") or "").strip(),
        "时刻": _now(),
        "确认标识": str(getattr(args, "confirm_id", "") or "").strip(),
        "答复": str(getattr(args, "answer", "") or "").strip(),
        "结果件指纹": str(getattr(args, "result_fp", "") or "").strip(),
    }
    if any(conf_vals[k] for k in ("确认人实名", "确认标识", "答复", "结果件指纹")):
        need = ("确认人实名", "确认标识", "答复", "结果件指纹")
        missing = [k for k in need if not conf_vals[k]]
        if missing:
            record["状态"] = "停在确认登记"
            steps.append({"步骤": "确认登记", "状态": "未通过", "明细": "缺项：" + "、".join(missing)})
            _write(rec_path, record)
            print(json.dumps({"ok": False, "缺项清单": missing,
                              "处置": "缺项按未通过处理；停在当前步骤，补全后重做"}, ensure_ascii=False))
            return 1
        old_conf_path = arch / "确认登记.json"
        mismatch = []
        if old_conf_path.is_file():
            try:
                old_conf = json.loads(old_conf_path.read_text(encoding="utf-8"))
            except Exception:
                old_conf = {}
            for k in ("确认人实名", "时刻", "确认标识", "答复", "结果件指纹"):
                if k not in old_conf:
                    missing.append(k)
            if str(old_conf.get("确认标识") or "") and old_conf.get("确认标识") != conf_vals["确认标识"]:
                mismatch.append(f"确认标识：登记 {old_conf.get('确认标识')} 与参数 {conf_vals['确认标识']} 不一致")
            if str(old_conf.get("结果件指纹") or "") and old_conf.get("结果件指纹") != conf_vals["结果件指纹"]:
                mismatch.append(f"结果件指纹：登记 {old_conf.get('结果件指纹')} 与参数 {conf_vals['结果件指纹']} 不一致")
        if missing or mismatch:
            record["状态"] = "停在确认登记"
            steps.append({"步骤": "确认登记", "状态": "未通过", "明细": "缺项或不一致"})
            _write(rec_path, record)
            print(json.dumps({"ok": False, "缺项清单": missing, "不一致明细": mismatch,
                              "处置": "变异样例按未通过处理；停在当前步骤，修正后重做"}, ensure_ascii=False))
            return 1
        _write(arch / "确认登记.json", conf_vals)
        steps.append({"步骤": "确认登记", "状态": "通过", "明细": "确认登记五项齐全"})
    record["状态"] = "完成"
    _write(rec_path, record)
    print(json.dumps({"ok": True, "索引条数": len(rows), "步骤": DISABLE_STEPS}, ensure_ascii=False))
    return 0


def cmd_chain(args) -> int:
    scan_root = Path(args.scan_root) if args.scan_root else ROOT
    scan_root = scan_root if scan_root.is_absolute() else ROOT / scan_root
    names = {x.strip() for x in str(args.names or "").split(",") if x.strip()}
    if not names:
        print("断链核对须 --names")
        return 2
    hits = _scan_chain(scan_root, names)
    print(json.dumps({"ok": not hits, "命中": hits}, ensure_ascii=False))
    return 0 if not hits else 1


def cmd_query(args) -> int:
    arch = Path(args.archive_dir)
    arch = arch if arch.is_absolute() else ROOT / arch
    idx = arch / "档案索引.json"
    if not idx.is_file():
        print(f"档案索引不存在：{idx}")
        return 2
    try:
        data = json.loads(idx.read_text(encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"ok": False, "不一致明细": [f"档案索引不是合法 JSON：{exc}"]}, ensure_ascii=False))
        return 1
    missing: list[str] = []
    mismatch: list[str] = []
    fields = [str(x) for x in (data.get("字段") or [])]
    for k in INDEX_FIELDS:
        if k not in fields:
            missing.append(f"档案索引字段缺 {k}")
    for i, r in enumerate(data.get("条目") or [], 1):
        for k in INDEX_FIELDS:
            if not str(r.get(k) or "").strip():
                missing.append(f"档案索引第 {i} 条缺 {k}")
    mark_path = arch / "停用标记.json"
    if mark_path.is_file():
        try:
            mark = json.loads(mark_path.read_text(encoding="utf-8"))
        except Exception:
            mark = {}
        for k in ("停用时刻", "入口", "停用"):
            if k not in mark:
                missing.append(f"停用标记缺 {k}")
        if "停用" in mark and mark.get("停用") is not True:
            mismatch.append(f"停用标记状态不是已停用：{mark.get('停用')}")
    else:
        missing.append("停用标记.json 不在")
    conf_path = arch / "确认登记.json"
    if conf_path.is_file():
        try:
            conf = json.loads(conf_path.read_text(encoding="utf-8"))
        except Exception:
            conf = {}
        for k in ("确认人实名", "时刻", "确认标识", "答复", "结果件指纹"):
            if not str(conf.get(k) or "").strip():
                missing.append(f"确认登记缺 {k}")
    if missing or mismatch:
        print(json.dumps({"ok": False, "缺项清单": missing, "不一致明细": mismatch,
                          "处置": "变异样例按未通过处理；列出缺项或不一致明细"}, ensure_ascii=False))
        return 1
    kw = str(args.keyword or "").strip()
    rows = [r for r in (data.get("条目") or []) if not kw or any(kw in str(v) for v in r.values())]
    print(json.dumps({"命中": len(rows), "条目": rows}, ensure_ascii=False))
    return 0 if rows else 1


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-退役归档.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("退役")
    p.add_argument("--files", required=True)
    p.add_argument("--archive-dir", required=True)
    p.add_argument("--active-list", default="")
    p.add_argument("--scan-root", default="")
    p = sub.add_parser("停用")
    p.add_argument("--archive-dir", required=True)
    p.add_argument("--work-root", default="")
    p.add_argument("--data-dir", default="")
    p.add_argument("--entry", default="")
    p.add_argument("--confirmer", default="")
    p.add_argument("--answer", default="")
    p.add_argument("--confirm-id", default="")
    p.add_argument("--result-fp", default="")
    p = sub.add_parser("断链核对")
    p.add_argument("--names", required=True)
    p.add_argument("--scan-root", default="")
    p = sub.add_parser("查询")
    p.add_argument("--archive-dir", required=True)
    p.add_argument("--keyword", default="")
    args = ap.parse_args(argv)
    if args.cmd == "退役":
        return cmd_retire(args)
    if args.cmd == "停用":
        return cmd_disable(args)
    if args.cmd == "断链核对":
        return cmd_chain(args)
    return cmd_query(args)


if __name__ == "__main__":
    sys.exit(main())
