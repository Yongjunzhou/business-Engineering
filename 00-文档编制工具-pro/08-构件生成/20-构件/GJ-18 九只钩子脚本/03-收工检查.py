#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回合门：本步五查不过，不许收工。

收工门按五阶段推进：读迹、机械关、拆分方案、按等级所需审核回执与轮次逐关核。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-07 步骤卡与提示渲染件", "GJ-16 机械检查命令与检查引擎", "GJ-08 开工与批次管理程序"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from _钩子共用 import event_branch, active_state, marker_state, read_payload, run_checks, switched_root  # noqa: E402
from 脚本底座 import (  # noqa: E402
    exempted, execution_discipline_hash, first_unpassed, new_run_id, read_progress,
    read_text, set_progress,
)
from 路径登记 import path_of  # noqa: E402
from 段授权模型 import grade_consistency_problem  # noqa: E402
import 公共底座  # noqa: E402  # 经 IF-37 取 GJ-36 公共底座程序
import 入口渲染 as _入口渲染  # noqa: E402
from 批次共用 import (  # noqa: E402
    auto_continue_next, grade_stop_gate, planned_outputs, save, task_root_from,
)

PRECHECK_FILE = path_of("checks.阶段机械预检")
PRECHECK_STRUCT = _SIB / "GJ-16 机械检查命令与检查引擎" / "06-结构核对.py"
PRECHECK_SCAN = _SIB / "GJ-16 机械检查命令与检查引擎" / "07-形式扫描.py"


def _stage_precheck(st: dict, step_dir: Path, step: str) -> list[str]:
    """模型 4.0 审查前阶段机械预检：按阶段调模板核对与形式扫描，不新增判据。"""
    if not st.get("stage_precheck"):
        return []
    try:
        data = json.loads(read_text(PRECHECK_FILE))
    except Exception as exc:
        return [f"阶段机械预检表读不了：{exc}"]
    if str(st.get("model_version") or "") not in (data.get("versions") or []):
        return []
    cfg = (data.get("stages") or {}).get(str(step)) or {}
    problems: list[str] = []
    templates = [str(x) for x in (cfg.get("templates") or []) if str(x).strip()]
    grade_s = str(st.get("grade") or "").strip()
    no_plan = grade_s == "合格" or (公共底座.uses_quality_policy(st)
                                   and not 公共底座.stage_review_classes(st))
    if no_plan:
        templates = [t for t in templates if t != "D-5-5"]
    profile = str(st.get("profile") or "doc-authoring")
    if templates:
        try:
            r = subprocess.run(
                [sys.executable, str(PRECHECK_STRUCT), "模板核对", str(step_dir),
                 "--profile", profile, "--mode", "strict", "--only", ",".join(templates)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=90)
        except Exception as exc:
            return [f"模板核对执行出错：{exc}"]
        if r.returncode != 0:
            lines = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
            fails = [x for x in lines if "| FAIL |" in x or x.startswith("FAIL")]
            detail = "\n".join((fails or lines[-8:])[:12])
            problems.append("模板核对未过（" + "、".join(templates) + "）：\n" + detail)
    specs = [str(x) for x in (cfg.get("table_specs") or []) if str(x).strip()]
    for spec_name in specs:
        spec_p = path_of("checks.dir") / spec_name
        try:
            r = subprocess.run(
                [sys.executable, str(PRECHECK_STRUCT), "表结构核对",
                 "--spec", str(spec_p), "--base", str(step_dir)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=90)
        except Exception as exc:
            problems.append(f"表结构核对执行出错：{exc}")
            continue
        if r.returncode != 0:
            lines = [x.strip() for x in (r.stdout or r.stderr or "").splitlines() if x.strip()]
            fails = [x for x in lines if x.startswith("[FAIL]")]
            detail = "\n".join((fails or lines[-8:])[:12])
            problems.append("表结构核对未过（" + spec_name + "）：\n" + detail)
    scans = [str(x) for x in (cfg.get("scans") or []) if str(x).strip()]
    if scans:
        primary = [str(step_dir / str(x)) for x in (cfg.get("scan_files") or [])
                   if (step_dir / str(x)).is_file()]
        files = primary or [str(p) for p in 公共底座.formal_outputs(step_dir) if p.is_file()]
        if not files:
            problems.append("形式扫描未跑：本步没有正式产出文件")
        else:
            for scan in scans:
                batches = [[f] for f in files] if scan == "列名形式" else [files]
                for batch in batches:
                    try:
                        r = subprocess.run(
                            [sys.executable, str(PRECHECK_SCAN), scan, *batch],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=90)
                    except Exception as exc:
                        problems.append(f"形式扫描 {scan} 执行出错：{exc}")
                        continue
                    if r.returncode != 0:
                        lines = [x.strip() for x in (r.stdout or r.stderr or "").splitlines()
                                 if x.strip()]
                        problems.append(f"形式扫描 {scan} 未过：\n" + "\n".join(lines[-8:]))
    for gate in (cfg.get("candidate_gates") or []):
        gate_name = str(gate.get("scan") if isinstance(gate, dict) else gate)
        if gate_name != "单字词性":
            continue
        formal = [p for p in 公共底座.formal_outputs(step_dir) if p.is_file()]
        table_p = None
        for p in formal:
            txt = read_text(p)
            if "候选字词" in txt and "处置办法" in txt:
                table_p = p
                break
        if table_p is None:
            problems.append("单字候选处置门未跑：缺定稿与逐段处理表的单字与量词指代清单")
            continue
        docs = []
        try:
            docs = [Path(x) for x in 公共底座.deliverable_targets(st) if Path(x).is_file()]
        except Exception:
            docs = []
        if not docs:
            cands = [p for p in formal if p != table_p]
            pref = [p for p in cands if "正文" in p.name or "定稿" in p.name]
            docs = pref[:1] or cands[:1]
        if not docs:
            problems.append("单字候选处置门未跑：缺正文文件")
            continue
        try:
            r = subprocess.run(
                [sys.executable, str(PRECHECK_STRUCT), "覆盖核对", "单字",
                 "--doc", str(docs[0]), "--table", str(table_p)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120)
        except Exception as exc:
            problems.append(f"单字候选处置门执行出错：{exc}")
            continue
        if r.returncode != 0:
            lines = [x.strip() for x in (r.stdout or r.stderr or "").splitlines() if x.strip()]
            problems.append("单字候选处置门未过（有候选未处置）：\n" + "\n".join(lines[:8]))
    return problems


def closeout_check(st: dict, state_path: Path, data: dict) -> int:
    """收工门：按五阶段推进；读迹、机械关、拆分方案、按等级所需审核回执与轮次逐关核。"""
    task_root = Path(str(st.get("task_root") or ""))
    step_dir = Path(str(st.get("step_dir") or ""))
    step = str(st.get("current_step") or "")
    phase = str(st.get("phase") or "待读依据")
    new_policy = 公共底座.uses_quality_policy(st)
    limit = 公共底座.review_round_limit(st)

    def block(msg: str) -> int:
        st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
        save(state_path, st)
        print(msg, file=sys.stderr)
        return 2

    def allow(msg: str = "") -> int:
        save(state_path, st)
        if msg:
            print(msg, file=sys.stderr)
        return 0

    in_final_pending = (公共底座.uses_quality_policy(st)
                        and str(st.get("final_review_phase") or "")
                        in ("过程末待审查", "过程末待修改", "过程末待复核"))
    if not in_final_pending:
        ev_problems = 公共底座.evidence_consistency_problems(task_root)
        if ev_problems:
            return block("证据对账不符：\n- " + "\n- ".join(ev_problems[:20]))
        dep_problems = 公共底座.dependency_problems(task_root)
        if dep_problems:
            return block("依赖核对未过（过期或断链）：\n- " + "\n- ".join(dep_problems[:20]))
        if 公共底座.is_model_40(st):
            try:
                import 检测补位
                hook_probs: list[str] = []
                hook_probs.extend("时序：" + x for x in 检测补位.timing_problems(task_root, step))
                hook_probs.extend(检测补位.temp_display_problems(task_root, step_dir))
                hook_probs.extend(检测补位.agent_write_problems(task_root, step_dir))
                if hook_probs:
                    return block("检测补位未过：\n- " + "\n- ".join(hook_probs[:20]))
            except Exception as exc:
                return block(f"检测补位执行出错：{exc}")

    def pass_dependency_problem() -> str:
        if not 公共底座.is_model_40(st):
            return ""
        auto = 公共底座.auto_register_step_dependencies(st)
        probs = list(auto.get("problems") or [])
        probs.extend(公共底座.dependency_problems(task_root))
        seen, out = set(), []
        for x in probs:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return "\n- ".join(out[:20])

    def handle_final_review(prefix: str = ""):
        """过程末文档质量审核：未闭合时进入/推进过程末待审查或待修改；闭合返回 None。"""
        res = 公共底座.final_review_closure(st)
        if res.get("closed"):
            if st.get("final_review_phase") != "已闭合":
                st["final_review_phase"] = "已闭合"
                save(state_path, st)
            return None
        if not any(p.is_file() for p in 公共底座.deliverable_targets(st)):
            return block("过程末文档质量审核前缺整份交付文档：先产出交付文档再收工。")
        prp = Path(str(st.get("task_root") or "")) / "发布回执.jsonl"
        pubs = []
        if prp.is_file():
            for line in prp.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r0 = json.loads(line)
                except Exception:
                    continue
                if r0.get("event") == "publish":
                    pubs.append(r0)
        import hashlib as _hl
        for t in 公共底座.deliverable_targets(st):
            tp = Path(t)
            if not tp.is_file():
                continue
            cur = _hl.sha256(tp.read_bytes()).hexdigest()[:8]
            if not any(Path(str(r0.get("document") or "")).resolve() == tp.resolve()
                       and str(r0.get("fp") or "") == cur for r0 in pubs):
                return block("过程末文档质量审核前整份交付文档缺发布回执或指纹不符：先用 发布 命令发布再送审。")
        fr_phase = str(st.get("final_review_phase") or "")
        if fr_phase in ("", "未开始", "已闭合"):
            st["final_review_phase"] = "过程末待审查"
            st["final_review_round"] = 1
            st["final_review_plan"] = {
                "route": "F1", "round": 1,
                "targets": [p.name for p in 公共底座.deliverable_targets(st)],
                "target_fp": 公共底座.deliverable_fp(st),
            }
            save(state_path, st)
            return block(公共底座.final_review_instruction(
                st, prefix=(prefix or "五级过程末文档质量审核未闭合，进入过程末待审查。").strip()))
        if fr_phase == "过程末待审查":
            rp = 公共底座.final_review_receipt_path(st)
            if rp.is_file():
                pr = 公共底座.parse_receipt_text(read_text(rp))
                rprobs = 公共底座.receipt_problems(pr)
                spec = 公共底座.final_review_spec()
                want_cls = str(spec.get("class") or "文档质量审查")
                want_route = str(spec.get("route") or "F1").upper()
                want_round = int(spec.get("round") or 1)
                if pr.get("class") and pr["class"] != want_cls:
                    rprobs.append(f"回执类别 {pr['class']} 与过程末审核 {want_cls} 不符")
                if pr.get("route") and pr["route"].upper() != want_route:
                    rprobs.append(f"回执路次 {pr['route']} 与过程末审核 {want_route} 不符")
                if pr.get("round") and pr["round"] != want_round:
                    rprobs.append(f"回执轮次 R{pr['round']} 与过程末审核 R{want_round} 不符")
                if rprobs:
                    return block("过程末文档质量审核回执未过：\n- " + "\n- ".join(rprobs))
                if pr.get("conclusion") == "不合格" or int(pr.get("must_fix") or 0) > 0:
                    st["final_review_phase"] = "过程末待修改"
                    save(state_path, st)
                    return block(
                        "过程末文档质量审核有必改项或结论不合格，转过程末待修改："
                        "按回执修改交付文档，写 过程末审核/过程末修改处置表.md 并附整份交付文档指纹变化后收工。")
                by = ("回执指纹与现行交付文档不符或台账未齐" if not res.get("closed") else "")
                return block("过程末文档质量审核尚未闭合：\n- "
                             + "\n- ".join(res.get("problems") or ["回执或台账未闭合"])
                             + (f"（{by}）" if by else ""))
            if data.get("stop_hook_active"):
                save(state_path, st)
                print("过程末文档质量审核子代理仍在后台运行，先放行本轮；回执到达后自动继续复核。",
                      file=sys.stderr)
                return 0
            return block(公共底座.final_review_instruction(st, prefix="过程末待审查未闭合："))
        if fr_phase == "过程末待修改":
            if 公共底座.is_model_40(st) and res.get("disposition_ok"):
                st["final_review_phase"] = "过程末待复核"
                st["final_recheck_round"] = int(st.get("final_recheck_round") or 0) + 1
                save(state_path, st)
                return block(公共底座.narrow_recheck_instruction(
                    st,
                    prefix=(f"过程末修改处置表已过，进入过程末必改复核"
                            f"（第 {st['final_recheck_round']} 轮）；必改清零前不闭合。"),
                    final=True))
            tail = ""
            if res.get("problems"):
                tail = "\n- " + "\n- ".join(res["problems"][:10])
            return block("过程末文档质量审核待修改：按回执修改交付文档，写 过程末审核/过程末修改处置表.md "
                         "并附整份交付文档指纹变化后收工。" + tail)
        if fr_phase == "过程末待复核":
            rc = 公共底座.narrow_recheck_closure(st, final=True)
            if rc["closed"]:
                st["final_review_phase"] = "已闭合"
                save(state_path, st)
                return None
            if rc["invalid"]:
                return block("过程末必改复核回执未过：\n- " + "\n- ".join(rc["problems"]))
            if rc["uncleared"]:
                items_txt = "；".join(x for p in rc["uncleared"] for x in p["uncleared"])
                if int(st.get("final_recheck_round") or 1) >= 2:
                    return block("过程末必改复核已两轮仍有未清零项（" + items_txt
                                 + "）；转确认人裁定，不再自动重起。")
                st["final_review_phase"] = "过程末待修改"
                save(state_path, st)
                return block("过程末必改复核有未清零项：" + items_txt
                             + "；按回执修改交付文档并更新 过程末审核/过程末修改处置表.md 后收工。")
            if data.get("stop_hook_active"):
                save(state_path, st)
                print("过程末必改复核子代理仍在后台运行，先放行本轮；复核回执到达后自动继续。",
                      file=sys.stderr)
                return 0
            return block(公共底座.narrow_recheck_instruction(
                st, prefix="过程末待必改复核未闭合：", final=True))
        return block("过程末文档质量审核状态不合：" + fr_phase)

    def finish_turn(msg: str = "") -> int:
        if new_policy and 公共底座.final_review_due(st):
            rc = handle_final_review()
            if rc is not None:
                return rc
        hold = grade_stop_gate(st, data)
        if hold:
            save(state_path, st)
            print(hold, file=sys.stderr)
            return 0
        if msg:
            print(msg, file=sys.stderr)
        return send_next_card()

    if st.get("light_mode"):
        if new_policy:
            res = 公共底座.final_review_closure(st)
            if res.get("closed"):
                if st.get("final_review_phase") != "已闭合":
                    st["final_review_phase"] = "已闭合"
                    save(state_path, st)
                return 0
            if not any(p.is_file() for p in 公共底座.deliverable_targets(st)):
                return 0
            rc = handle_final_review("一般轻量流程过程末文档质量审核未闭合，进入过程末待审查。")
            return rc if rc is not None else 0
        return 0

    def finish_pass(receipts=None, cap_closure=None) -> None:
        """过步收尾：标 passed、清返工字段、存状态。"""
        set_progress(str(task_root), step, "passed",
                     batch=str(st.get("batch") or ""), step_dir=str(step_dir),
                     run_id=new_run_id(), outputs=planned_outputs(st))
        st["phase"] = "已通过"
        st["passed"] = True
        st["stop_attempts"] = 0
        if receipts is not None:
            st["final_receipts"] = receipts
        if cap_closure is not None:
            st["cap_closure"] = cap_closure
        for k in ("rework_reason", "rework_from_fp", "rework_round", "rework_items",
                  "recheck_round"):
            st.pop(k, None)
        save(state_path, st)
        if st.get("stage_precheck"):
            try:
                _入口渲染.refresh_entry(task_root, st)
            except Exception:
                pass

    gproblem = grade_consistency_problem(st)
    if gproblem:
        return block(f"步 {step} 等级或停点集合核对未过：{gproblem}；要求确认人重签。")

    def send_next_card() -> int:
        """过步后发下一步卡；到末步或清单读不了时退回续跑提示或放行。"""
        mp = Path(str(st.get("manifest") or ""))
        if not mp.is_absolute():
            mp = task_root / mp
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
        except Exception:
            manifest = {}
        steps = [s for s in manifest.get("steps", []) if s.get("id") not in ("Start", "End")]
        nxt = first_unpassed(steps, read_progress(task_root)) if steps else None
        if nxt:
            wi = f"{st.get('batch', '')}-{nxt.get('id', '')}"
            if switched_root(task_root):
                cmd = [sys.executable,
                       str(_SIB / "GJ-39 统一命令入口程序" / "命令入口.py"),
                       "发卡",
                       "--任务根", str(task_root),
                       "--角色", "主笔",
                       "--会话", str(data.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""),
                       "--步号", str(nxt.get("id", ""))]
            else:
                cmd = [sys.executable,
                       str(_SIB / "GJ-08 开工与批次管理程序" / "02-批次管理.py"),
                       "发卡",
                       "--task-root", str(task_root), "--batch", str(st.get("batch", "")),
                       "--work-item", wi, "--manifest", str(mp)]
            env = dict(os.environ)
            env["CLAUDE_CODE_SESSION_ID"] = str(data.get("session_id") or "")
            try:
                cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", env=env, timeout=120)
                if cp.returncode == 0:
                    print("已自动发下一步卡：\n" + (cp.stdout or "").strip(), file=sys.stderr)
                    return 2
                print("自动发卡失败：\n" + ((cp.stdout or "") + (cp.stderr or "")).strip()[-400:],
                      file=sys.stderr)
            except Exception as exc:
                print(f"自动发卡未跑：{exc}", file=sys.stderr)
            return 2
        cont = auto_continue_next(st)
        if cont:
            print(cont, file=sys.stderr)
            return 2
        return 0

    card = step_dir / "路由卡.md"
    if not card.is_file():
        return block(f"步 {step} 缺路由卡；先按 开工 或 发卡")
    card_text = read_text(card)
    cprob = 公共底座.review_card_problem(st, card_text)
    if cprob:
        return block(f"步 {step} {cprob}；按 00 号 5.8 重发步骤卡")

    if phase == "已通过":
        if new_policy and 公共底座.final_review_due(st):
            res = 公共底座.final_review_closure(st)
            if not res.get("closed"):
                rc = handle_final_review()
                if rc is not None:
                    return rc
            if st.get("final_review_phase") != "已闭合":
                st["final_review_phase"] = "已闭合"
                save(state_path, st)
            if not st.get("stop_waiting"):
                hold = grade_stop_gate(st, data)
                if hold:
                    save(state_path, st)
                    print(hold, file=sys.stderr)
                    return 0
        if st.get("stop_waiting"):
            hold = grade_stop_gate(st, data)
            if hold:
                save(state_path, st)
                print(hold, file=sys.stderr)
                return 0
            st.pop("stop_waiting", None)
            st.pop("card_kind", None)
            save(state_path, st)
        cont = auto_continue_next(st)
        if cont:
            print(cont, file=sys.stderr)
            return 2
        return 0

    if phase not in ("待读依据", "可产出", "待审查", "待修改", "待复核"):
        return block(f"步 {step} 阶段写法不合：{phase}；应为 待读依据/可产出/待审查/待修改/待复核/已通过")

    if phase in ("待读依据", "可产出"):
        res = 公共底座.check_read_gate(st)
        if not res.get("ok"):
            return block(f"步 {step} 必读依据读迹未齐：\n"
                         + 公共底座.format_read_missing(res)
                         + "\n先按路由卡必读依据清单用 登记读据 留读迹与 read_id，"
                           "写研读记录后再收工。")
        if phase == "待读依据" and 公共底座.advance_read_phase(st):
            return allow(f"步 {step} 必读依据读迹与研读记录齐；阶段转 可产出。")

    if phase in ("可产出", "待修改"):
        r = run_checks(str(step_dir), mode="strict", ledger=True, role="writer",
                       batch=str(st.get("batch") or ""),
                       profile=str(st.get("profile") or "doc-authoring"))
        if r.returncode != 0:
            tail = [x for x in (r.stdout or r.stderr or "").splitlines() if x.strip()][-8:]
            return block("步 %s 五查未过，先改再收工：\n%s" % (step, "\n".join(tail)))
        grade_now = str(st.get("grade") or "").strip()
        if new_policy:
            no_independent = not 公共底座.stage_review_classes(st)
            script_due = 公共底座.script_review_required(st)
        else:
            no_independent = grade_now in ("一般", "合格")
            script_due = grade_now == "合格"
        if no_independent:
            if script_due:
                pre = _stage_precheck(st, step_dir, step)
                if pre:
                    return block(f"步 {step} 基于脚本的规则复核未过，先改再收工：\n" + "\n".join(pre))
            gp = 公共底座.reader_gate_problem(st)
            if gp:
                return block(gp)
            dprob = pass_dependency_problem()
            if dprob:
                return block("依赖核对未过（过期或断链）：\n- " + dprob)
            finish_pass()
            return finish_turn(f"步 {step} 等级{grade_now}不设阶段独立审查，机械关已过，进入下一阶段。")
        pre = _stage_precheck(st, step_dir, step)
        if pre:
            return block(f"步 {step} 阶段机械预检未过，先改再收工：\n" + "\n".join(pre))
        plan = 公共底座.review_plan_path(st)
        if plan is None:
            return block(f"步 {step} 缺审查拆分方案（模板 D-5-5）；先写审查拆分方案并随快照冻结再收工。")
        perr = 公共底座.validate_review_plan(st)
        if perr:
            return block(f"步 {step} 审查拆分方案未过：\n- " + "\n- ".join(perr))
        limit = 公共底座.review_round_limit(st)
        if phase == "待修改":
            reason = str(st.get("rework_reason") or "")
            at_cap = int(st.get("review_round") or 0) >= limit
            if at_cap and reason != "快照失效":
                # 达本等级审查轮次上限：须按回执修改审核问题、冻结快照已变、
                # 修改处置表逐条覆盖本轮必改项，修改完成后进入下一阶段，不再复审。
                items = st.get("rework_items") or 公共底座.cap_rework_items(st)
                if not items:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "但未找到本轮必改项记录；不能按上限放行。")
                prev_fp = str(st.get("rework_from_fp") or st.get("snapshot_fp") or "")
                cur_fp = 公共底座.compute_snapshot_fp(st)
                if prev_fp and cur_fp == prev_fp:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "冻结快照未变化：未见按回执修改审核问题；"
                                 "修改产出或生成说明并在生成说明内补写修改处置表分节后再收工。")
                rerr = 公共底座.validate_cap_rework(st, items)
                if rerr:
                    return block(f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                                 "修改处置表未过：\n- " + "\n- ".join(rerr))
                if 公共底座.is_narrow_policy_state(st):
                    st["phase"] = "待复核"
                    st["recheck_round"] = int(st.get("recheck_round") or 0) + 1
                    save(state_path, st)
                    return block(公共底座.narrow_recheck_instruction(
                        st,
                        prefix=(f"步 {step} 必改项修改处置表已过，进入必改复核"
                                f"（第 {st['recheck_round']} 轮）；必改清零前不过步、不发下一卡。")))
                rp = 公共底座.rework_table_path(step_dir)
                finish_pass(cap_closure={
                    "round": int(st.get("review_round") or 0),
                    "items": len(items),
                    "rework_table": str(rp) if rp else "",
                    "from_fp": prev_fp,
                    "to_fp": cur_fp,
                })
                return finish_turn(
                    f"步 {step} 达本等级审查轮次上限（{limit} 轮），"
                    f"已按回执修改审核问题（{len(items)} 项）并附修改处置表，进入下一阶段。")
            next_round = int(st.get("review_round") or 1) + 1
        else:
            next_round = max(1, int(st.get("review_round") or 0))
        round_problem = 公共底座.plan_round_problem(st, next_round)
        if round_problem:
            return block(f"步 {step} {round_problem}")
        st["review_round"] = next_round
        st["snapshot_fp"] = 公共底座.compute_snapshot_fp(st)
        st["review_plan"] = str(plan)
        st["phase"] = "待审查"
        for k in ("rework_reason", "rework_from_fp", "rework_round", "rework_items",
                  "recheck_round"):
            st.pop(k, None)
        save(state_path, st)
        return block(公共底座.next_review_instruction(
            st,
            prefix=(f"步 {step} 机械关已过，冻结快照 {st['snapshot_fp']}，"
                    f"进入待审查（第 {st['review_round']} 轮）。")))

    if phase == "待审查":
        if st.get("snapshot_fp") and st["snapshot_fp"] != 公共底座.compute_snapshot_fp(st):
            st["phase"] = "待修改"
            st["rework_reason"] = "快照失效"
            st["rework_from_fp"] = st.get("snapshot_fp", "")
            return block(f"步 {step} 冻结快照与现行产出或生成说明不符：审查期间改动过产出；"
                         "旧回执作废，回待修改重冻再审。")
        summary = 公共底座.review_closure(st)
        if summary["plan_errors"]:
            return block(f"步 {step} 审查未闭合，拆分方案未过：\n- "
                         + "\n- ".join(summary["plan_errors"]))
        if summary["pending"]:
            lines = []
            for s in summary["pending"]:
                lines.append(f"- {s['route']}（{s['class']}）：{'；'.join(s['problems'])}")
            inflight = 公共底座.review_inflight_routes(st, summary["routes"],
                                                    int(st.get("review_round") or 1))
            pending_routes = {str(s.get("route") or "").upper() for s in summary["pending"]}
            if data.get("stop_hook_active") or (
                    inflight and pending_routes and pending_routes <= inflight):
                note = ("审查子代理仍在后台运行（" + "、".join(sorted(inflight)) + "），"
                        if inflight else "审查子代理仍在后台运行，")
                return allow(f"步 {step} 待审查未闭合：{note}先放行本轮；"
                             "回执到达后自动继续复核。")
            return block(f"步 {step} 待审查未闭合：\n" + "\n".join(lines) + "\n"
                         + 公共底座.next_review_instruction(st))
        if summary["fails"]:
            detail = "\n".join(
                f"- {s['route']}（{s['class']}）：{'；'.join(s['problems'])}"
                for s in summary["fails"])
            st["phase"] = "待修改"
            st["rework_reason"] = "审查必改"
            st["rework_from_fp"] = st.get("snapshot_fp", "")
            st["rework_round"] = int(st.get("review_round") or 1)
            st["rework_items"] = 公共底座.cap_rework_items(st)
            if int(st.get("review_round") or 1) >= limit:
                save(state_path, st)
                nitems = len(st["rework_items"])
                how = ("收工核过进入必改复核，必改清零后才过步"
                       if 公共底座.is_narrow_policy_state(st)
                       else "收工核过即进入下一阶段，不再复审")
                return block(f"步 {step} 第 {st.get('review_round')} 轮审查有不合格或必改项：\n"
                             + detail
                             + f"\n达本等级审查轮次上限（{limit} 轮），转待修改；按回执逐条修改审核问题"
                               f"（必改项 {nitems} 项），在生成说明内写修改处置表分节，{how}。")
            save(state_path, st)
            return block(f"步 {step} 审查有不合格或必改项，转待修改：\n" + detail
                         + "\n按回执修改并同步生成说明，重跑机械关后收工进入下一轮复审。")
        if not summary["closed"]:
            return block(f"步 {step} 审查未闭合：缺路或无有效回执。\n"
                         + 公共底座.next_review_instruction(st))
        gp = 公共底座.reader_gate_problem(st)
        if gp:
            return block(gp)
        dprob = pass_dependency_problem()
        if dprob:
            return block("依赖核对未过（过期或断链）：\n- " + dprob)
        finish_pass(receipts=summary["receipts"])
        return finish_turn()

    if phase == "待复核":
        rc = 公共底座.narrow_recheck_closure(st)
        if rc["closed"]:
            gp = 公共底座.reader_gate_problem(st)
            if gp:
                return block(gp)
            dprob = pass_dependency_problem()
            if dprob:
                return block("依赖核对未过（过期或断链）：\n- " + dprob)
            finish_pass()
            return finish_turn()
        if rc["invalid"]:
            return block(f"步 {step} 必改复核回执未过：\n- " + "\n- ".join(rc["problems"]))
        if rc["uncleared"]:
            items_txt = "；".join(x for p in rc["uncleared"] for x in p["uncleared"])
            rno = int(st.get("recheck_round") or 1)
            if rno >= 2:
                return block(f"步 {step} 必改复核已两轮仍有未清零项（{items_txt}）；"
                             "转确认人裁定，不再自动重起。")
            st["phase"] = "待修改"
            st["rework_reason"] = "窄复核未清零"
            save(state_path, st)
            return block(f"步 {step} 必改复核有未清零项：{items_txt}；"
                         f"按回执修改并更新生成说明内修改处置表后收工，再起第 {rno + 1} 轮必改复核。")
        pending_routes = {str(p["route"]).upper() for p in rc["missing"]}
        if pending_routes:
            root = Path(str(st.get("task_root") or ""))
            started, done = set(), set()
            for r in 公共底座.subagent_ledger_rows(root):
                route = str(r.get("route") or "").upper()
                if route not in pending_routes or str(r.get("review_class") or "") != 公共底座.NARROW_REVIEW_CLASS:
                    continue
                if r.get("event") == "start":
                    started.add(route)
                elif r.get("event") == "done":
                    done.add(route)
            inflight = started - done
            if data.get("stop_hook_active") or (inflight and pending_routes <= inflight):
                save(state_path, st)
                print("必改复核子代理仍在后台运行，先放行本轮；复核回执到达后自动继续复核。",
                      file=sys.stderr)
                return 0
        return block(公共底座.narrow_recheck_instruction(
            st, prefix=f"步 {step} 待必改复核未闭合："))
    return 0


def main() -> int:
    data = read_payload()
    _eb = event_branch(data, '收工检查')
    if _eb is not None:
        return _eb
    if not data:
        print("收工检查未接钩子输入（cwd、session_id）；本次结果不作收工凭证。",
              file=sys.stderr)
        return 3
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()
    sid = str(data.get("session_id") or "").strip()
    state_path, st = active_state(anchor=cwd, session_id=sid, fallback_single=True)
    if not st:
        mp, _ = marker_state(anchor=cwd, session_id=sid)
        if mp:
            print("作业指南已开工但批次未激活；先跑 开工", file=sys.stderr)
            return 2
        if exempted(cwd):
            return 0
        task_root = task_root_from(cwd)
        if task_root and not (task_root / "批次状态.json").is_file():
            print("有入口文件但无活动批次；先跑 开工；"
                  "要按次豁免，请确认人答同意、好、OK 或继续。", file=sys.stderr)
            return 2
        from 提示词模型 import (
            ROOT as _ROOT, mechanism_enabled, read_approved_list,
            read_workspace_baseline, workspace_snapshot, write_workspace_baseline,
        )
        if not mechanism_enabled(sid):
            return 0
        base = read_workspace_baseline()
        if not base or str(base.get("session_id") or "") != sid:
            return 0
        cur = workspace_snapshot()
        approved = {str(Path(x).resolve()) for x in (read_approved_list().get("files") or [])}
        base_files = base.get("files") or {}
        bad = []
        for rel, digest in cur.items():
            ap = Path(rel)
            ap = ap if ap.is_absolute() else _ROOT / ap
            if str(ap.resolve()) in approved:
                continue
            if base_files.get(rel) == digest:
                continue
            bad.append(rel)
        if bad:
            print("收工对账未过：以下改动不在已批准清单：\n- " + "\n- ".join(sorted(bad))
                  + "\n先按新方案拟案/申请并请用户答「是」，或撤回这些改动。", file=sys.stderr)
            return 2
        return 0

    if st.get("exec_hash") and execution_discipline_hash(st.get("model_version")) != str(st.get("exec_hash")):
        print("实现方案文件哈希已变：冻结值不符，收工拒；停批等确认人", file=sys.stderr)
        return 2
    if str(st.get("model_version") or "") != "4.0":
        print("批次版本不是 4.0，收工拒；只认模型 4.0 批次", file=sys.stderr)
        return 2
    return closeout_check(st, state_path, data)


if __name__ == "__main__":
    sys.exit(main())
# F2 段位置核：2026-12-14 定稿
