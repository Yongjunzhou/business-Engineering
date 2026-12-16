#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把通用来源清单与本类来源清单按绑定表合成执行清单。

绑定表两类行：
    insert_after  在某个通用步之后插入本类新步；
    overlay       把本类步叠加到某个通用步上，不新增行。

用法：
    python 28-清单合成.py 合成 --base <00 号 01-来源清单.json> --owner <本类 01-来源清单.json> \
        --binding <02-合成绑定表.json> --out <03-执行清单.json> [--confirm --confirmer <名>]
    python 28-清单合成.py 审计 --root 00-文档编制工具/00-指南手册 \
        [--dir 00-文档编制工具/05-执行纪律/04-步骤清单]

退出码：0 通过；1 有发现；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, ensure_utf8, parse_tables, read_text, sha8, step_list_dir,
    step_list_name, step_table_anchor, archived_step_table_anchor,
)

STEP_LIST_DIR = ROOT / "00-文档编制工具" / "05-执行纪律" / "04-步骤清单"
GUIDE_DIR = ROOT / "00-文档编制工具" / "00-指南手册"


def load_json(path: Path) -> dict:
    return json.loads(read_text(path))


def as_list(x) -> list[str]:
    if x is None:
        return []
    if isinstance(x, str):
        return [x]
    return [str(i) for i in x]


def guide_file(entry: dict, label: str) -> Path:
    g = entry.get("guide") or {}
    raw = str(g.get("path", "")).strip()
    if not raw:
        raise ValueError(f"{label} 缺少 guide.path")
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _v2_anchor_ok(guide_path: Path, recorded_anchor: str = "") -> bool:
    """2.0 旧清单指纹与新指南不符时，按步骤表锚兼容。"""
    try:
        cur = step_table_anchor(read_text(guide_path)) or archived_step_table_anchor()
    except Exception:
        return False
    if not cur:
        return False
    if recorded_anchor:
        return recorded_anchor == cur
    # 旧执行清单没记基指南锚：看该指南自己的 2.0 来源清单锚是否仍与现行一致
    sm = step_list_dir(guide_path) / "01-来源清单.json"
    if not sm.is_file():
        return False
    try:
        d = json.loads(sm.read_text(encoding="utf-8"))
    except Exception:
        return False
    old = str((d.get("guide") or {}).get("section_anchor") or "")
    return bool(old and old == cur)


def check_source(entry: dict, label: str) -> tuple[Path, str, list[dict]]:
    p = guide_file(entry, label)
    if not p.is_file():
        raise ValueError(f"{label} 指南不存在：{p}")
    fp = str((entry.get("guide") or {}).get("fp", "")).strip()
    if not fp:
        raise ValueError(f"{label} 缺少 guide.fp")
    now = sha8(p)
    if now != fp:
        mv = str(entry.get("model_version") or "2.0")
        anchor = str((entry.get("guide") or {}).get("section_anchor") or "")
        if mv in ("2.0", "") and _v2_anchor_ok(p, anchor):
            pass  # 指南改版未动 2.0 步骤表：按步骤表锚兼容旧指纹
        else:
            raise ValueError(f"{label} 指纹不符：清单 {fp}，现行 {now}；重跑 13")
    steps = entry.get("steps") or []
    if not steps:
        raise ValueError(f"{label} 没有步骤")
    return p, now, steps


def index_steps(steps: list[dict], label: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in steps:
        sid = str(s.get("id", "")).strip()
        if not sid:
            raise ValueError(f"{label} 有步骤缺 id")
        if sid in out:
            raise ValueError(f"{label} 步号重复：{sid}")
        out[sid] = s
    return out


def compose(base: dict, owner: dict, binding: dict) -> tuple[list[dict], dict]:
    base_path, base_fp, base_steps = check_source(base, "base")
    owner_path, owner_fp, owner_steps = check_source(owner, "owner")
    base_map = index_steps(base_steps, "base")
    owner_map = index_steps(owner_steps, "owner")

    insert_after = {k: as_list(v) for k, v in (binding.get("insert_after") or {}).items()}
    overlay = {k: as_list(v) for k, v in (binding.get("overlay") or {}).items()}
    # 同号叠加：owner 步号与 base 步号相同，且绑定表 overlay 明确把该号叠到自身，属有意叠加。
    allowed_same = {oid for base_id, ids in overlay.items()
                    for oid in ids if oid == base_id}
    both = set(base_map) & set(owner_map) - allowed_same
    if both:
        raise ValueError("两套来源步号相撞：" + "、".join(sorted(both)))

    placements: dict[str, list[tuple[str, str]]] = {}
    for base_id, ids in insert_after.items():
        if base_id not in base_map:
            raise ValueError(f"insert_after 的锚点不在通用步里：{base_id}")
        for oid in ids:
            if oid not in owner_map:
                raise ValueError(f"insert_after 引用的本类步不存在：{oid}")
            placements.setdefault(oid, []).append(("insert", base_id))
    for base_id, ids in overlay.items():
        if base_id not in base_map:
            raise ValueError(f"overlay 的锚点不在通用步里：{base_id}")
        for oid in ids:
            if oid not in owner_map:
                raise ValueError(f"overlay 引用的本类步不存在：{oid}")
            placements.setdefault(oid, []).append(("overlay", base_id))

    missing = sorted(set(owner_map) - set(placements))
    if missing:
        raise ValueError("本类步未落位：" + "、".join(missing))
    dup = sorted(k for k, v in placements.items() if len(v) > 1)
    if dup:
        raise ValueError("本类步落了多处：" + "、".join(dup))

    base_source = str((base.get("guide") or {}).get("path", ""))
    owner_source = str((owner.get("guide") or {}).get("path", ""))
    composed: list[dict] = []
    inserted = 0
    for b in base_steps:
        step = dict(b)
        step["source"] = base_source
        ovs = overlay.get(str(b["id"]), [])
        if ovs:
            overlays = []
            for oid in ovs:
                ov = dict(owner_map[oid])
                ov["source"] = owner_source
                overlays.append(ov)
                step["outputs"] = list(dict.fromkeys(
                    list(step.get("outputs") or []) + list(ov.get("outputs") or [])))
                step["gate"] = list(step.get("gate") or []) + list(ov.get("gate") or [])
                if ov.get("split") == "必拆":
                    step["split"] = "必拆"
            step["overlays"] = overlays
        composed.append(step)
        for oid in insert_after.get(str(b["id"]), []):
            ins = dict(owner_map[oid])
            ins["source"] = owner_source
            ins["insert_after"] = str(b["id"])
            composed.append(ins)
            inserted += 1

    expected = len(base_steps) + inserted
    if len(composed) != expected:
        raise ValueError(f"合成步数 {len(composed)}，应为 {expected}")
    stats = {
        "base_steps": len(base_steps),
        "owner_steps": len(owner_steps),
        "inserted": inserted,
        "overlays": sum(len(v) for v in overlay.values()),
        "composed": len(composed),
        "base": {"path": base_source, "fp": base_fp, "steps": len(base_steps),
                 "section_anchor": str((base.get("guide") or {}).get("section_anchor") or "")},
        "owner": {"path": owner_source, "fp": owner_fp, "steps": len(owner_steps),
                  "section_anchor": str((owner.get("guide") or {}).get("section_anchor") or "")},
    }
    return composed, stats


def cmd_compose(args) -> int:
    base = load_json(Path(args.base))
    owner = load_json(Path(args.owner))
    owner_stem = step_list_name(Path(str((owner.get("guide") or {}).get("path", ""))))
    binding_path = (Path(args.binding) if args.binding
                    else STEP_LIST_DIR / owner_stem / "02-合成绑定表.json")
    out_path = (Path(args.out) if args.out
                else STEP_LIST_DIR / owner_stem / "03-执行清单.json")
    binding = load_json(binding_path)
    mode = str(binding.get("mode", "extend")).strip()
    if mode != "extend":
        print(f"绑定表模式 {mode}；28 只办 extend，base 与 replace 不合成")
        return 2
    try:
        steps, stats = compose(base, owner, binding)
    except ValueError as exc:
        print(str(exc))
        return 1

    base_mv = str(base.get("model_version") or "2.0")
    owner_mv = str(owner.get("model_version") or base_mv)
    if base_mv != owner_mv:
        print(f"版本不符：base model_version={base_mv}，owner model_version={owner_mv}")
        return 1
    payload = {
        "kind": "执行清单",
        "mode": mode,
        "model_version": owner_mv,
        "guide": owner.get("guide") or {},
        "profile": owner.get("profile") or base.get("profile") or "",
        "binding": {
            "base": stats["base"],
            "owner": stats["owner"],
            "insert_after": binding.get("insert_after") or {},
            "overlay": binding.get("overlay") or {},
        },
        "count": len(steps),
        "confirmed_at": "",
        "confirmed_by": "",
        "steps": steps,
    }
    if args.confirm:
        payload["confirmed_at"] = datetime.now().isoformat(timespec="seconds")
        payload["confirmed_by"] = args.confirmer.strip()
    out = out_path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"通用 {stats['base_steps']} 步；本类 {stats['owner_steps']} 步；"
          f"插入 {stats['inserted']}；叠加 {stats['overlays']}；合成 {stats['composed']} 步")
    print(f"通用指纹 {stats['base']['fp']}；本类指纹 {stats['owner']['fp']}")
    print(f"已写 {out}")
    if not args.confirm:
        print("未加 --confirm，清单未冻结；11 不认。")
    return 0


def step_table(path: Path):
    for t in parse_tables(read_text(path)):
        header = t["header"]
        has_id = any(("步号" in h) or ("步骤编号" in h) or ("Step" in h) for h in header)
        has_name = any("名称" in h for h in header)
        has_action = any(("动作" in h) or ("职责" in h) for h in header)
        has_output = any("产出" in h for h in header)
        if has_id and has_name and has_action and has_output:
            return t
    return None


def audit_status(guide: Path, check_dir: Path) -> tuple[str, str]:
    stem = step_list_name(guide)
    d = check_dir / stem
    composed = d / "03-执行清单.json"
    source = d / "01-来源清单.json"
    if not d.is_dir():
        composed = check_dir / f"{stem}-执行清单.json"
        source = check_dir / f"{stem}.json"
    if composed.is_file():
        try:
            d = load_json(composed)
        except Exception as exc:
            return "读不了", str(exc)
        if d.get("kind") != "执行清单":
            return "不是执行清单", ""
        if not d.get("confirmed_by"):
            return "未签", ""
        if str((d.get("guide") or {}).get("fp", "")) != sha8(guide):
            g = d.get("guide") or {}
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(guide, str(g.get("section_anchor") or ""))):
                return "本类指纹过期", ""
        b = (d.get("binding") or {}).get("base") or {}
        bp = Path(str(b.get("path", "")))
        bp = bp if bp.is_absolute() else ROOT / bp
        if not bp.is_file():
            return "通用指南不在", str(bp)
        if str(b.get("fp", "")) != sha8(bp):
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(bp, str(b.get("section_anchor") or ""))):
                return "通用指纹过期", ""
        return "现行", str(composed)
    if source.is_file():
        try:
            d = load_json(source)
        except Exception as exc:
            return "读不了", str(exc)
        if str((d.get("guide") or {}).get("fp", "")) != sha8(guide):
            g = d.get("guide") or {}
            if not (str(d.get("model_version") or "2.0") in ("2.0", "")
                    and _v2_anchor_ok(guide, str(g.get("section_anchor") or ""))):
                return "来源过期", str(source)
        if not d.get("confirmed_by"):
            return "来源未签", str(source)
        if str(d.get("mode") or "base") == "extend":
            return "缺执行清单", str(source)
        return "来源现行", str(source)
    return "未接入", ""


def cmd_audit(args) -> int:
    root = Path(args.root)
    root = root if root.is_absolute() else ROOT / root
    check_dir = Path(args.dir)
    check_dir = check_dir if check_dir.is_absolute() else ROOT / check_dir
    skip = {"README.md", "02-通用指南架构清单.md",
            "01-文档编制路由说明.md", "04-分层与调用接口.md"}
    rows = []
    for p in sorted(root.glob("*.md")):
        if p.name in skip:
            continue
        if step_table(p) is None:
            continue
        status, evidence = audit_status(p, check_dir)
        rows.append((p.stem, status, evidence))
    print("| 指南 | 状态 | 证据 |")
    print("|---|---|---|")
    for name, status, evidence in rows:
        print(f"| {name} | {status} | {evidence} |")
    bad = [r for r in rows if r[1] not in ("现行", "来源现行")]
    print("")
    print(f"共 {len(rows)} 本；现行 {len(rows) - len(bad)}；待办 {len(bad)}")

    rule = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
            / "03-逐步执行" / "60-规则对账.py")
    if rule.is_file():
        rr = subprocess.run(
            [sys.executable, str(rule)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )
        print("")
        if rr.returncode != 0:
            tail = [x for x in (rr.stdout or "").splitlines() if x.strip()]
            print("规则模型未闭合：")
            for line in tail[-12:]:
                print("  " + line)
            return 1
        print("规则模型闭合")

    trace = (ROOT / "00-文档编制工具" / "05-执行纪律" / "01-工作脚本"
             / "03-逐步执行" / "64-追溯核对.py")
    if trace.is_file():
        rr = subprocess.run(
            [sys.executable, str(trace), "核对"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        print("")
        if rr.returncode != 0:
            tail = [x for x in (rr.stdout or "").splitlines() if x.strip()]
            print("追溯边表未闭合：")
            for line in tail[-12:]:
                print("  " + line)
            return 1
        print("追溯边表闭合")
    return 0 if not bad else 1


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("合成")
    p1.add_argument("--base", required=True)
    p1.add_argument("--owner", required=True)
    p1.add_argument("--binding", default="")
    p1.add_argument("--out", default="")
    p1.add_argument("--confirm", action="store_true")
    p1.add_argument("--confirmer", default="")
    p2 = sub.add_parser("审计")
    p2.add_argument("--root", default=str(GUIDE_DIR))
    p2.add_argument("--dir", default=str(STEP_LIST_DIR))
    args = ap.parse_args()
    if args.cmd == "合成":
        if args.confirm and not args.confirmer.strip():
            print("加 --confirm 必须给 --confirmer")
            return 2
        return cmd_compose(args)
    return cmd_audit(args)


if __name__ == "__main__":
    sys.exit(main())
