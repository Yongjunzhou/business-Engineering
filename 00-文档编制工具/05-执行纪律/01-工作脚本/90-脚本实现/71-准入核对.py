#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""准入核对：核指南、手册或执行单的八条准入。

第一条与第七条机器判：清单能解析出步子，指南指纹与清单记的一致，确认人已签。
第二条至第六条与第八条按准入清单判，由确认人或审查代理逐条签，缺一条按未查。

用法：
    python 71-准入核对.py --guide <指南> --manifest <冻结清单>
        [--checklist <准入清单.json>] [--json]
退出码：0 八条齐；1 有缺或有不符合；2 用法或读取错误。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "02-脚本底座"))
from 脚本底座 import ensure_utf8, sha8  # noqa: E402

HUMAN_ITEMS = {
    2: "输入可定位",
    3: "产出可落文档",
    4: "判据可判",
    5: "停点与授权写死",
    6: "档型与验收齐",
    8: "分层与引用清",
}
VERDICTS = {"符合", "不适用", "不符合"}


def main() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--checklist", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    guide = Path(args.guide)
    manifest_path = Path(args.manifest)
    if not guide.is_file():
        print(f"指南不存在：{guide}")
        return 2
    if not manifest_path.is_file():
        print(f"冻结清单不存在：{manifest_path}")
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        print("冻结清单不是合法 JSON")
        return 2

    findings: list[dict] = []
    steps = [s for s in (manifest.get("steps") or [])
             if s.get("id") not in ("Start", "End")]
    if not steps:
        findings.append({"item": 1, "detail": "第一条：清单解析不出步子"})
    thin = [s.get("id") for s in steps
            if not (s.get("action") and s.get("outputs") and s.get("criteria"))]
    if thin:
        findings.append({"item": 1,
                         "detail": "第一条：步子缺动作、产出或判据：" + "、".join(map(str, thin[:5]))})

    recorded = str((manifest.get("guide") or {}).get("fp") or "")
    actual = sha8(guide)
    if recorded != actual:
        findings.append({"item": 7,
                         "detail": f"第七条：清单记指南指纹 {recorded or '空'}，现行 {actual}"})
    if not str(manifest.get("confirmed_by") or "").strip():
        findings.append({"item": 7, "detail": "第七条：清单没有确认人"})

    checklist_path = (Path(args.checklist) if args.checklist
                      else manifest_path.parent / "准入清单.json")
    items: dict[int, dict] = {}
    if not checklist_path.is_file():
        findings.append({"item": 0,
                         "detail": f"准入清单不在：{checklist_path.name}；第二至六条与第八条按未查"})
    else:
        try:
            data = json.loads(checklist_path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            print("准入清单不是合法 JSON")
            return 2
        for row in data.get("items") or []:
            try:
                items[int(row.get("no"))] = row
            except (TypeError, ValueError):
                continue
        for no, name in HUMAN_ITEMS.items():
            row = items.get(no)
            if not row:
                findings.append({"item": no, "detail": f"第{no}条「{name}」没签，按未查"})
                continue
            verdict = str(row.get("verdict") or "").strip()
            if verdict not in VERDICTS:
                findings.append({"item": no,
                                 "detail": f"第{no}条「{name}」判定取值不合：{verdict or '空'}"})
            if not str(row.get("judge") or "").strip():
                findings.append({"item": no, "detail": f"第{no}条「{name}」没有判者"})
            if verdict == "不适用" and not str(row.get("note") or "").strip():
                findings.append({"item": no, "detail": f"第{no}条「{name}」判不适用但没写理由"})
            if verdict == "不符合":
                findings.append({"item": no, "detail": f"第{no}条「{name}」判不符合"})

    if args.json:
        print(json.dumps({"guide": str(guide), "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        if not findings:
            print(f"准入通过：八条齐，{len(steps)} 步")
        for f in findings:
            print(f"[第{f['item']}条] {f['detail']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
