#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""确认登记引擎：确认与答复。

命令入口为 GJ-08 开工与批次管理程序的 02-批次管理.py；
本模块由命令分发按命令映射调入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import (  # noqa: E402
    EXEMPT_FILE, ROOT, approved, dispatch_main, ensure_utf8, find_process_doc,
    prompt_event_ok, read_json_file, session_id, stop_event,
)
from 批次共用 import confirmer_problem as _confirmer_problem, write_json as _write_json  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 停点议单  # noqa: E402

VETO_WORDS = ("否决", "不同意", "不通过", "不认可", "不接受", "拒绝", "驳回",
              "不行", "不可以", "不准", "不批准")
FIVE_FIELDS = (("确认人姓名", "confirmer"), ("时刻", "ts"), ("确认标识", "nonce"),
               ("答复", "answer"), ("结果件指纹", "artifact_fp"))


def _parse_carried_list(raw: str):
    """沿用清单：逐条列原确认记录编号、条目编号与指纹三栏；空清单视为无沿用。"""
    s = str(raw or "").strip()
    if not s:
        return [], ""
    if s[0] in "[{":
        try:
            v = json.loads(s)
        except Exception:
            return None, "沿用清单不是合法 JSON"
        if isinstance(v, dict):
            v = v.get("沿用清单") or []
        items = v
    else:
        items = []
        for seg in re.split(r"[；;]\s*", s):
            seg = seg.strip()
            if not seg:
                continue
            item = {}
            for k, pat in (("原确认记录编号", r"原确认记录编号\s*[=:：]\s*([^,，;；|]+)"),
                           ("条目编号", r"条目编号\s*[=:：]\s*([^,，;；|]+)"),
                           ("指纹", r"指纹\s*[=:：]\s*([^,，;；|]+)")):
                m = re.search(pat, seg)
                item[k] = (m.group(1).strip() if m else "")
            items.append(item)
    if not isinstance(items, list):
        return None, "沿用清单须为列表"
    out = []
    for it in items:
        if not isinstance(it, dict):
            return None, "沿用清单每项须为对象"
        a = str(it.get("原确认记录编号", "") or "").strip()
        b = str(it.get("条目编号", "") or "").strip()
        c = str(it.get("指纹", "") or "").strip()
        if not (a and b and c):
            return None, "沿用清单每条须列原确认记录编号、条目编号与指纹三栏"
        out.append({"原确认记录编号": a, "条目编号": b, "指纹": c})
    return out, ""


def _veto_answer(answer: str) -> bool:
    s = str(answer or "").strip().lower()
    return bool(s) and any(w in s for w in VETO_WORDS)


def _missing_five(rec: dict) -> list[str]:
    return [label for label, key in FIVE_FIELDS if not str(rec.get(key) or "").strip()]


def _main_答复() -> int:
    """登记确认人对停点议单的答复：原话入停点台账，状态转待处置，不写确认事件。"""
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", default="")
    ap.add_argument("--confirmer", required=True)
    ap.add_argument("--answer", required=True)
    ap.add_argument("--stop-id", default="")
    ap.add_argument("--nonce", required=True, help="当前停点卡的 nonce")
    ap.add_argument("--source", default="用户消息")
    args = ap.parse_args()

    task_root = Path(args.task_root)
    state_path = task_root / "批次状态.json"
    if not state_path.is_file():
        print("缺批次状态：先开工")
        return 2
    st = read_json_file(state_path)
    if str(st.get("model_version") or "") != "4.0":
        print("停点答复只受理模型 4.0 批次；版本不符不受理")
        return 2
    confirmer = args.confirmer.strip()
    problem = _confirmer_problem(confirmer)
    if problem:
        print(problem)
        return 2
    answer = args.answer.strip()
    if not answer:
        print("答复为空；确认人未答，不登记")
        return 2
    if str(st.get("card_kind") or "") != "停点卡":
        print("当前不在停点卡状态；停点答复只在停点处登记")
        return 2
    stop_state = str(st.get("stop_state") or "")
    if stop_state not in ("待答复", "待签"):
        print(f"当前停点状态是{stop_state or '未记'}，不在待答复或待签，不受理答复")
        return 2
    cur = str(st.get("current_step") or "")
    sid = f"S-{cur}"
    if args.stop_id.strip() and args.stop_id.strip() != sid:
        print(f"停点号不符：当前停点 {sid}，来件 {args.stop_id.strip()}")
        return 2
    if str(st.get("stop_card_nonce") or "") != args.nonce.strip():
        print("nonce 与当前停点卡不符；答复不登记")
        return 2

    round_no = int(st.get("stop_round") or 1)
    step_dir = Path(args.step_dir) if args.step_dir else Path(str(st.get("step_dir") or ""))
    seg = st.get("segment") or {}
    stop_event(task_root, "stop_reply",
               work_item=st.get("work_item", ""), session=session_id(), turn=0,
               segment=str(seg.get("id") or ""), start_step="", end_step=cur,
               cursor=cur, stop_judge="停", exception="无",
               reason="确认人答复有意见", release="阻断",
               next_action="主笔按停点议单处置后 批次管理 发卡 回送",
               evidence=args.nonce.strip(), round=round_no, stop_id=sid,
               confirmer=confirmer, answer=answer,
               source=args.source.strip(), step_dir=str(step_dir))
    st["stop_state"] = "待处置"
    st["stop_reply_round"] = round_no
    _write_json(state_path, st)
    print(f"已登记停点答复：{sid} 第 {round_no} 轮｜确认人 {confirmer}；"
          f"原话入停点台账，未签。主笔按停点议单逐条处置后运行 批次管理 发卡 回送。")
    return 0


def _main_确认() -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-root", required=True)
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--confirmer", required=True)
    ap.add_argument("--kind", default="gate",
                    choices=["gate", "reader", "sampling", "red_card", "after_fact",
                             "exemption", "acceptance", "grade_basis", "delete_merge",
                             "single_route", "reader_gap", "change_package", "import_switch"])
    ap.add_argument("--template", default="")
    ap.add_argument("--answer", default="")
    ap.add_argument("--source", default="用户消息")
    ap.add_argument("--note", default="")
    ap.add_argument("--nonce", default="")
    ap.add_argument("--stop-id", default="",
                    help="停点号，如 S-7.4；停点签署时与 nonce 一起绑定")
    ap.add_argument("--segment", default="",
                    help="段号；停点签署时可选")
    ap.add_argument("--artifact", default="",
                    help="结果件；非步类事件可指入口文件或其他确认件")
    ap.add_argument("--exemption-target", default="",
                    help="豁免对象；--kind exemption 时必填，路径相对仓根")
    ap.add_argument("--exemption-expires", default="",
                    help="豁免到期日；--kind exemption 时必填，形如 2026-12-20")
    ap.add_argument("--exemption-dir", action="store_true",
                    help="豁免对象是目录，写入 grants.dirs；缺省写入 grants.paths")
    ap.add_argument("--prompt-nonce", default="",
                    help="豁免请求的提示词事件号；--kind exemption 时必填，由 06 提示词前置钩子写入")
    ap.add_argument("--review-opinion", default="",
                    help="确认人复查意见；记入确认记录 review_opinion 字段")
    ap.add_argument("--padding-count", type=int, default=0,
                    help="确认人复查凑数处数；记入确认记录 padding_count 字段，默认 0 处")
    ap.add_argument("--change-package-id", default="", help="变更包编号；--kind change_package 时必填")
    ap.add_argument("--change-list-fp", default="", help="变更清单指纹；--kind change_package 时必填")
    ap.add_argument("--carried-list", default="", help="沿用清单摘要；--kind change_package 时记入确认记录")
    ap.add_argument("--baseline-event", default="", help="基线事件编号；--kind import_switch 时必填")
    ap.add_argument("--source-root-id", default="", help="来源任务根编号；--kind import_switch 时必填")
    ap.add_argument("--reconcile-summary", default="", help="对账摘要；--kind import_switch 时记入确认记录")
    args = ap.parse_args()

    task_root = Path(args.task_root)
    step_dir = Path(args.step_dir)
    step = step_dir.name
    d3 = find_process_doc(step_dir, "D-1-3", step)
    if not d3.is_file():
        if args.artifact:
            d3 = Path(args.artifact)
            if not d3.is_absolute():
                d3 = step_dir / d3
        elif args.kind in ("grade_basis", "acceptance"):
            for cand in (task_root / "10-入口" / "00-入口文件.md",
                         task_root / "入口文件.md"):
                if cand.is_file():
                    d3 = cand
                    break
        elif args.kind == "reader_gap":
            cand = step_dir / "路由卡.md"
            if cand.is_file():
                d3 = cand
        if not d3.is_file():
            print(f"缺结果件：{d3}；非步类事件用 --artifact 或入口文件")
            return 2
    confirmer = args.confirmer.strip()
    problem = _confirmer_problem(confirmer)
    if problem:
        print(problem)
        return 2
    if not args.answer.strip():
        print("答复为空；确认人未答，不登记")
        return 2
    veto = _veto_answer(args.answer)

    # 停点签署：模型 4.0 在停点处签字前核议单闭合（00 号 7.3，《作业指南概要设计》§3.2）；
    # 确认人否决时不查议项闭合，直接落否决记录并停在当前关口。
    stop_close_pending = False
    agenda: dict = {}
    agenda_fp = ""
    stop_round = 0
    st4: dict = {}
    state_path = task_root / "批次状态.json"
    is_stop_sign = bool(args.stop_id.strip()) and args.kind in ("gate", "acceptance")
    stop_v4 = False
    if is_stop_sign and state_path.is_file():
        st4 = read_json_file(state_path)
    if is_stop_sign and str(st4.get("model_version") or "") == "4.0":
        stop_v4 = True
        cur = str(st4.get("current_step") or "")
        sid = f"S-{cur}"
        if str(st4.get("card_kind") or "") != "停点卡":
            print("当前不在停点卡状态；停点签署先在停点处发卡")
            return 2
        if args.stop_id.strip() != sid:
            print(f"停点号不符：当前停点 {sid}，来件 {args.stop_id.strip()}")
            return 2
        if str(st4.get("stop_card_nonce") or "") and args.nonce.strip() \
                and args.nonce.strip() != str(st4.get("stop_card_nonce")):
            print("nonce 与当前停点卡不符；签署不登记")
            return 2
        stop_state = str(st4.get("stop_state") or "")
        if stop_state == "已签":
            print("停点已签，不重复登记")
            return 2
        stop_round = int(st4.get("stop_round") or 1)
        if veto:
            stop_close_pending = False
        else:
            if stop_state == "待处置":
                print("停点议项待处置：先按停点议单逐条处置并回送，未闭不签")
                return 2
            agenda = 停点议单.parse_agenda(停点议单.agenda_path(step_dir))
            probs = 停点议单.closure_problems(agenda)
            if probs:
                print("停点议项未闭，不签：\n- " + "\n- ".join(probs))
                return 2
            agenda_fp = str(agenda.get("fp") or "")
            stop_close_pending = True
    fp = hashlib.sha256(d3.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
    rec = {
        "event": "veto" if veto else "confirm",
        "kind": args.kind,
        "step": step,
        "artifact": d3.name,
        "artifact_fp": fp,
        "artifact_wfp": 公共底座.signed_artifact_whitelist_fp(d3),
        "confirmer": confirmer,
        "answer": args.answer.strip(),
        "source": args.source.strip(),
        "note": args.note.strip(),
        "nonce": args.nonce.strip() or uuid.uuid4().hex[:8],
        "stop_id": args.stop_id.strip(),
        "segment": args.segment.strip(),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "review_opinion": args.review_opinion.strip(),
        "padding_count": int(args.padding_count or 0),
        "签认范围": "本次确认",
        "专有栏": {},
    }
    if args.template:
        tp = Path(args.template)
        if not tp.is_file():
            print(f"人签件不存在：{tp}")
            return 2
        rec["template"] = tp.name
        rec["template_fp"] = hashlib.sha256(tp.read_bytes()).hexdigest()[:8]
    missing = _missing_five(rec)
    if missing:
        print("确认记录五栏不齐，不登记：" + "、".join(missing))
        return 2
    if veto:
        with (task_root / "确认事件.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if stop_v4:
            stop_event(task_root, "stop_veto",
                       work_item=st4.get("work_item", ""), step=step,
                       stop_id=args.stop_id.strip(), round_no=stop_round,
                       confirmer=rec["confirmer"], answer=rec["answer"],
                       evidence=rec["nonce"])
        print(f"确认人否决：{step} {fp} 确认人 {rec['confirmer']}；"
              f"停当前关口，按意见修改或关闭业务后再签。")
        return 0
    if args.kind == "reader_gap":
        if not approved(rec["answer"]):
            print("确认人答复不是肯定语；读者缺口授权不登记")
            return 2
        rec["kind"] = "exemption"
        rec["subtype"] = "reader_gap"
        rec["target"] = f"读者缺口:{step}"
        if not rec.get("note"):
            rec["note"] = f"读者缺口授权（步 {step}）"
    if args.kind == "change_package":
        if not args.change_package_id.strip() or not args.change_list_fp.strip():
            print("变更包签认缺 --change-package-id 或 --change-list-fp")
            return 2
        carried, err = _parse_carried_list(args.carried_list)
        if err:
            print(err)
            return 2
        rec["签认范围"] = "本次变更包与沿用清单"
        rec["专有栏"] = {"变更包编号": args.change_package_id.strip(),
                     "变更清单指纹": args.change_list_fp.strip(),
                     "沿用清单": carried}
    if args.kind == "import_switch":
        if not args.baseline_event.strip() or not args.source_root_id.strip():
            print("导入切换确认缺 --baseline-event 或 --source-root-id")
            return 2
        rec["签认范围"] = "本次导入切换"
        rec["专有栏"] = {"基线事件编号": args.baseline_event.strip(),
                     "来源任务根编号": args.source_root_id.strip(),
                     "对账摘要": args.reconcile_summary.strip()}
    if args.kind == "exemption":
        if not args.exemption_target or not args.exemption_expires:
            print("豁免登记缺 --exemption-target 或 --exemption-expires")
            return 2
        if not approved(rec["answer"]):
            print("确认人答复不是肯定语；豁免不登记")
            return 2
        if not prompt_event_ok(args.prompt_nonce):
            print("豁免登记缺有效的提示词事件：--prompt-nonce 指不回 06 钩子记下的肯定豁免请求")
            return 2
    dep = 公共底座.dependency_problems(task_root)
    if dep:
        print("依赖核对未过，不能签：\n- " + "\n- ".join(dep[:10]))
        return 2
    with (task_root / "确认事件.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if stop_close_pending:
        # 签署后议项随签闭合：停点状态记已签，停点台账记停点闭合事件。
        st4["stop_state"] = "已签"
        st4["stop_signed_nonce"] = rec["nonce"]
        st4["stop_agenda_fp"] = agenda_fp
        _write_json(state_path, st4)
        open_items = [it["项号"] for it in 停点议单.unclosed_items(agenda)]
        closed_items = sorted(
            ({it["项号"] for it in (agenda.get("items") or []) if it.get("状态") == "已闭"}
             | {str(x.get("项号") or "").strip() for x in (agenda.get("records") or [])
                if str(x.get("处置") or "") in ("照改", "不改", "转裁定")})
            - {""})
        stop_event(task_root, "stop_close",
                   work_item=st4.get("work_item", ""), step=step,
                   stop_id=args.stop_id.strip(), round_no=stop_round,
                   confirmer=rec["confirmer"], answer=rec["answer"],
                   evidence=rec["nonce"], agenda_fp=agenda_fp,
                   items=open_items, closed_items=closed_items,
                   no_agenda=bool(agenda.get("no_agenda")))
    if args.kind == "exemption":
        ep = Path(ROOT) / EXEMPT_FILE
        data = {}
        if ep.is_file():
            try:
                data = json.loads(ep.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data.setdefault("confirmer", rec["confirmer"])
        data.setdefault("reason", rec["note"] or "确认人显性要求豁免")
        data.setdefault("expires", args.exemption_expires)
        data.setdefault("dirs", [])
        data.setdefault("grants", [])
        grant = {
            "target": args.exemption_target,
            "gate": "写入前查",
            "reason": rec["note"],
            "answer": rec["answer"],
            "confirmer": rec["confirmer"],
            "issued_by": rec["confirmer"],
            "nonce": rec["nonce"],
            "prompt_nonce": args.prompt_nonce.strip(),
            "expires": args.exemption_expires,
        }
        if args.exemption_dir:
            grant["dirs"] = [args.exemption_target]
        else:
            grant["paths"] = [args.exemption_target]
        data["grants"].append(grant)
        ep.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"已登记豁免：{args.exemption_target} 到期 {args.exemption_expires} nonce {rec['nonce']}")
    print(f"已登记确认：{step} {fp} 确认人 {rec['confirmer']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    table = {"确认": _main_确认, "答复": _main_答复}
    return dispatch_main("用法：批次管理 确认/答复 [参数...]", table, argv, __file__)


if __name__ == "__main__":
    sys.exit(main())
