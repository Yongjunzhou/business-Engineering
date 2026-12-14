#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把作业指南里的步骤表解析成步骤执行清单，人工确认后冻结。

支持两种表头：
    1. SKILL 型：Step / 名称 / 职责 / 执行模式 / 产出
    2. 手册型：步号 / 步骤名称 / 动作 / 输入 / 产出 / 判据 / 证据落点 /
       角色 / 停点与授权 / 禁读项；缺输入、判据、停点或禁读项即拒解析

用法：
    python 13-清单解析.py --guide <指南路径> --profile <档型> [--out <文件>]
        [--confirm --confirmer <确认人>]

不加 --confirm 只打印，不落盘。
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    ROOT, TOOL_DIR, clause_anchor, ensure_utf8, load_profile, parse_tables,
    read_text, row_get, sha8, step_list_dir, step_table_anchor,
)
from 段授权模型 import stop_info  # noqa: E402

GATE_DEFAULT = (
    "python 00-文档编制工具/05-执行纪律/01-工作脚本/03-逐步执行/01-五查总跑.py "
    "{step_dir} --mode strict --profile {profile} --batch {batch}"
)
MUST_SPLIT = ("代理核对", "代理规程", "派三路", "冷读与对抗")


def split_policy(name: str, action: str) -> str:
    """步骤名或动作含多路代理字样的，标必拆；其余按特征判。"""
    text = f"{name}{action}"
    return "必拆" if any(k in text for k in MUST_SPLIT) else "按特征"


def stop_type_override(stop: str) -> str:
    """旧表用「按 5.4：第某关」指停点，字面没有「停」；这里补成中间停点。"""
    text = str(stop or "")
    if "5.4" in text and "不停" not in text and "验收" not in text:
        return "中间停点"
    return ""


def is_step_table(t: dict) -> bool:
    header = t["header"]
    has_id = any(("步号" in h) or ("步骤编号" in h) or ("Step" in h) for h in header)
    has_name = any("名称" in h for h in header)
    has_action = any(("动作" in h) or ("职责" in h) for h in header)
    has_output = any("产出" in h for h in header)
    return has_id and has_name and has_action and has_output


def is_manual_step_table(t: dict) -> bool:
    """手册型步骤表：有判据、动作、停点或禁读列，按 3.2.1 的七项核列。"""
    header = t["header"]
    return any(k in h for h in header for k in ("判据", "动作", "停点", "禁读"))


def missing_manual_columns(header: list[str]) -> list[str]:
    """手册型表至少七项：步号、动作、输入、产出、判据、停点、禁读项。"""
    required = [
        ("步号", ("步号", "步骤编号", "Step")),
        ("动作", ("动作", "职责")),
        ("输入", ("输入",)),
        ("产出", ("产出",)),
        ("判据", ("判据",)),
        ("停点", ("停点",)),
        ("禁读项", ("禁读",)),
    ]
    return [label for label, names in required
            if not any(n in h for h in header for n in names)]


LOAD_BEARING_REG = (Path(__file__).resolve().parents[2]
                    / "03-判据参数" / "06-承重件类型" / "01-承重件类型.json")


def load_bearing_types(step_id: str) -> list[str]:
    if not LOAD_BEARING_REG.is_file():
        return []
    try:
        reg = json.loads(LOAD_BEARING_REG.read_text(encoding="utf-8"))
    except Exception:
        return []
    names = list(reg.get("always") or [])
    names.extend((reg.get("steps") or {}).get(step_id, []))
    return list(dict.fromkeys(names))


def parse_steps(guide_text: str, source_label: str = "") -> tuple[list[dict], str]:
    tables = [t for t in parse_tables(guide_text) if is_step_table(t)]
    if not tables:
        return [], "未找到步骤表（表头须含 步号、步骤编号或 Step，与 名称）"

    for t in tables:
        if not is_manual_step_table(t):
            continue
        missing = missing_manual_columns(t["header"])
        if missing:
            return [], ("步骤表缺列：" + "、".join(missing)
                        + "；手册型表须含步号、动作、输入、产出、判据、停点、禁读项七项")

    steps = []
    seen = set()
    for t in tables:
        header = t["header"]
        manual = is_manual_step_table(t)
        for ln, cells in t["rows"]:
            sid = (row_get(cells, header, "步号").strip()
                   or row_get(cells, header, "步骤编号").strip()
                   or row_get(cells, header, "Step").strip())
            name = (row_get(cells, header, "步骤名称").strip()
                    or row_get(cells, header, "名称").strip())
            if not sid or not name or sid in ("—", "-", "无") or sid in seen:
                continue
            seen.add(sid)
            action = (row_get(cells, header, "动作").strip()
                      or row_get(cells, header, "职责").strip())
            output = row_get(cells, header, "产出").strip()
            raw_input = row_get(cells, header, "输入").strip()
            inputs = [x.strip() for x in raw_input.replace("；", ";").split(";") if x.strip()]
            criteria_text = row_get(cells, header, "判据").strip()
            criteria = {"line": ln, "quote": name}
            if criteria_text:
                criteria["clause"] = criteria_text
                cids = re.findall(r"\d+(?:\.\d+)+", criteria_text)
                if cids:
                    criteria["anchor"] = clause_anchor(guide_text, cids[0])
                    criteria["refs"] = cids[1:]
                    if not criteria["anchor"]:
                        criteria["anchor_missing"] = True
            work_dir = row_get(cells, header, "工作目录").strip() or sid
            evidence = row_get(cells, header, "证据落点").strip()
            role = row_get(cells, header, "角色").strip()
            stop = (row_get(cells, header, "停点与授权").strip()
                    or row_get(cells, header, "停点").strip() or "无")
            forbidden = (row_get(cells, header, "禁读项").strip()
                         or "全库、别步产出、别路回执")
            override = stop_type_override(stop)
            info = stop_info({"id": sid, "stop": stop,
                              "stop_point": "停" if override else "",
                              "stop_type": override})
            if manual:
                gaps = []
                if not inputs:
                    gaps.append("输入")
                if not criteria_text:
                    gaps.append("判据")
                if not stop:
                    gaps.append("停点")
                if not forbidden:
                    gaps.append("禁读项")
                if gaps:
                    return [], f"步 {sid} 缺列值：{'、'.join(gaps)}；手册型步骤表每项都要写"
            steps.append({
                "id": sid,
                "name": name,
                "action": action,
                "inputs": inputs,
                "outputs": [output] if output else [],
                "load_bearing": load_bearing_types(sid),
                "criteria": criteria,
                "evidence": evidence,
                "role": role,
                "stop": stop,
                "stop_point": "停" if info["point"] else "不停",
                "stop_type": info["type"],
                "stop_id": info["id"],
                "stop_condition": info["condition"],
                "confirm_role": info["confirm_role"],
                "stop_auth": info["auth"],
                "forbidden": forbidden,
                "monitor": "开",
                "split": split_policy(name, action),
                "work_dir": work_dir,
                "gate": [GATE_DEFAULT],
                "source": source_label,
            })
    return steps, ""


def backfill_stop(path: Path) -> int:
    """给旧清单补六个停点字段；stop 原文、步号与确认人不动。"""
    if not path.is_file():
        print(f"清单不存在：{path}")
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"清单读不了：{exc}")
        return 2
    steps = data.get("steps") or []
    if not steps:
        print("清单没有步骤")
        return 1
    for s in steps:
        base = {k: v for k, v in s.items()
                if k not in ("stop_point", "stop_type", "stop_id",
                             "stop_condition", "confirm_role", "stop_auth")}
        override = stop_type_override(str(s.get("stop") or ""))
        info = stop_info({**base,
                          "stop_point": "停" if override else "",
                          "stop_type": override})
        s["stop_point"] = "停" if info["point"] else "不停"
        s["stop_type"] = info["type"]
        s["stop_id"] = info["id"]
        s["stop_condition"] = info["condition"]
        s["confirm_role"] = info["confirm_role"]
        s["stop_auth"] = info["auth"]
    data["stop_schema"] = 1
    data["stop_backfilled_at"] = datetime.now().isoformat(timespec="seconds")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(f"已回填 {len(steps)} 步：{path}")
    return 0


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--backfill-stop", default="",
                    help="给旧清单补六个停点字段；只增字段，不改步与确认人")
    args = ap.parse_args()

    if args.backfill_stop:
        return backfill_stop(Path(args.backfill_stop))
    if not (args.guide and args.profile):
        print("解析清单须 --guide 与 --profile；补字段用 --backfill-stop <清单>")
        return 2

    guide = Path(args.guide)
    if not guide.is_absolute():
        guide = ROOT / guide
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2

    profile = load_profile(args.profile)
    source_label = (str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide))
    guide_text = read_text(guide)
    steps, err = parse_steps(guide_text, source_label)
    if err:
        print(err)
        return 1
    if not steps:
        print("步骤表没有行")
        return 1

    gate_default = profile.get("gate_default") or [GATE_DEFAULT]
    step_gates = profile.get("step_gates") or {}
    split_steps = set(profile.get("split_steps") or [])
    split_default = profile.get("split_default", "按特征")
    for s in steps:
        s["gate"] = list(gate_default)
        for pattern, cmds in step_gates.items():
            if fnmatch.fnmatch(s["id"], pattern):
                s["gate"] = list(cmds)
                break
        if s["id"] in split_steps:
            s["split"] = "必拆"
        elif s["split"] != "必拆":
            s["split"] = split_default

    fp = sha8(guide)
    print(f"指南 {guide}")
    print(f"指纹 {fp}")
    print(f"步数 {len(steps)}")
    print("")
    print("| 步号 | 名称 | 动作 | 产出 | 判据 | 拆分 | 工作目录 |")
    print("|---|---|---|---|---|---|---|")
    for s in steps:
        crit = s["criteria"].get("clause") or s["criteria"]["line"]
        print(f"| {s['id']} | {s['name']} | {s['action']} | "
              f"{'；'.join(s['outputs'])} | {crit} | {s['split']} | {s['work_dir']} |")

    if not args.confirm:
        print("\n未加 --confirm，只打印，不落盘。")
        return 0

    manifest = {
        "guide": {
            "path": str(guide.relative_to(ROOT)).replace("\\", "/")
                    if guide.is_relative_to(ROOT) else str(guide),
            "fp": fp,
            "lines": len(guide_text.splitlines()),
            "section_anchor": step_table_anchor(guide_text),
        },
        "profile": profile.get("name", args.profile),
        "mode": profile.get("mode", "base"),
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed_by": args.confirmer.strip(),
        "kind": "来源清单",
        "count": len(steps),
        "steps": steps,
    }
    out = Path(args.out) if args.out else (
        step_list_dir(guide) / "01-来源清单.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n步骤执行清单已冻结：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
# F4 停点字段与回填：2026-12-14 定稿
