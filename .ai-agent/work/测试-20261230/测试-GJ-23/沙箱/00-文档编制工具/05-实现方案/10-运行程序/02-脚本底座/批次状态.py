#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次状态构造单一来源：开工、发卡、停点卡与重开的状态字典统一在此构造。

本模块只拼装字典，不读写文件；引擎取得字典后用 批次共用.write_json 写入。
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 脚本底座 import execution_discipline_hash, process_doc_path, sha8  # noqa: E402
import 模型30  # noqa: E402
import 规则集视图  # noqa: E402


def open_state(*, args, task_root: Path, guide: Path, profile_path_rel: str,
               has_type_binding: bool, manifest: dict, manifest_path: Path,
               step: dict, step_dir: Path, profile: dict, budget: str, grade: str,
               step_monitor: str, stop_set: list, stop_list_path: str,
               base_versions: dict, step_views_info: list, segment: dict | None,
               segment_required: bool, work_item_id: str, rework_range: list,
               nonce: str, mv: str, sid: str, now: str) -> dict:
    """开工的新批次状态，对应 02-批次管理引擎._main_开工。"""
    owner = {"session_id": sid, "pid": os.getpid(), "started_at": now}
    return {
        "active": True,
        "owner": owner,
        "batch": args.batch,
        "work_item": work_item_id,
        "focus": work_item_id,
        "mode": args.mode,
        "profile": profile_path_rel,
        "guide": str(guide),
        "type_binding": manifest.get("type_binding") if has_type_binding else None,
        "fingerprints": {
            "guide_fp": str((manifest.get("guide") or {}).get("fp") or ""),
            "manual_fp": str((manifest.get("type_binding") or {}).get("manual_fp") or ""),
            "binding_fp": str((manifest.get("type_binding") or {}).get("binding_fp") or ""),
            "profile_fp": str((manifest.get("effective_profile") or {}).get("fp") or "") if has_type_binding else "",
            "manifest_fp": sha8(manifest_path),
        },
        "budget": budget,
        "judgment_class": args.judgment_class.strip() or "判断件",
        "judgment_class_step": str(step["id"]),
        "manifest": str(manifest_path),
        "task_root": str(task_root),
        "current_step": str(step["id"]),
        "draft_step": str(profile.get("draft_step") or step.get("draft_step") or "4.4"),
        "monitor": step_monitor,
        "monitor_mode": "strict" if step_monitor == "开" else "",
        "monitor_required": bool(profile.get("monitor_required")),
        "laziness_types": list(profile.get("laziness_types") or []),
        "poison_kind": str(profile.get("poison_kind") or ""),
        "poison_count": int(profile.get("poison_count") or 0),
        "review_role": str(profile.get("review_role") or ""),
        "allowed_agent_ids": list(profile.get("allowed_agent_ids") or []),
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or step["id"]),
        "split": step.get("split", "按特征"),
        "split_sheet": "",
        "routes": [],
        "rework_range": rework_range,
        "manifest_kind": manifest.get("kind", ""),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "segment": segment,
        "segment_required": segment_required,
        "write_precheck": bool(profile.get("write_precheck")),
        "read_before_write": bool(profile.get("read_before_write")),
        "source_lock": bool(profile.get("source_lock")),
        "grade": grade,
        "light_mode": grade == "一般",
        "stop_set": stop_set,
        "stop_list": stop_list_path,
        "turn_seq": 0,
        "early_stop_streak": 0,
        "early_stop_cursor": "",
        "allowed_outputs": [args.output],
        "base_versions": base_versions,
        "target_files": list(profile.get("target_files") or step.get("target_files") or []),
        "stop_attempts": 0,
        "model_version": mv,
        "quality_policy_version": (模型30.POLICY_VERSION if mv in ("3.0", "4.0") else ""),
        "rule_views": mv in ("3.0", "4.0"),
        "stage_precheck": mv == "4.0",
        "step_views": step_views_info if mv in ("3.0", "4.0") else [],
        "phase": "待读依据" if mv in ("3.0", "4.0") else "",
        "final_review_phase": ("未开始" if mv in ("3.0", "4.0") else ""),
        "final_review_round": 0,
        "final_review_plan": {},
        "review_round": 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [],
        "read_requirements": [],
        "exec_hash": execution_discipline_hash(mv),
        "semantic_review_required": bool(args.semantic_review or step.get("semantic_items")),
        "reader_receipt_required": bool(step.get("reader_receipt_required")),
        "reader_test": bool(profile.get("reader_test") or step.get("reader_test")),
        "agent_events": bool(profile.get("agent_events") or step.get("agent_events")),
        "reader_min_routes": int(profile.get("reader_min_routes") or step.get("reader_min_routes") or 2),
        "reader_source": str(profile.get("reader_source") or step.get("reader_source") or ""),
        "reader_backfill_step": str(profile.get("reader_backfill_step") or step.get("reader_backfill_step") or ""),
        "reader_form_artifact": str(profile.get("reader_form_artifact") or step.get("reader_form_artifact") or ""),
        "evidence_required": bool(profile.get("evidence_required") or step.get("evidence_required")),
        "independent_review_required": bool(profile.get("independent_review_required") or step.get("independent_review_required")),
        "pilot": bool(profile.get("pilot")),
        "passed": False,
        "issued_at": now,
    }


def card_state(*, old_state: dict, args, task_root: Path, manifest: dict,
               manifest_path: Path, step: dict, step_dir: Path,
               judgment_class: str, monitor: str, segment: dict | None,
               sid: str, now: str, nonce: str) -> dict:
    """发卡的新步骤状态，对应 02-批次管理引擎._main_发卡。"""
    return {
        **old_state,
        "active": True,
        "owner": old_state.get("owner") or {
            "session_id": sid, "pid": os.getpid(), "started_at": now,
        },
        "batch": args.batch,
        "profile": old_state.get("profile") or args.profile,
        "task_root": str(task_root),
        "manifest": str(manifest_path) if manifest_path.is_file() else old_state.get("manifest", ""),
        "current_step": args.step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or step.get("work_dir") or args.step),
        "split": step.get("split", old_state.get("split", "按特征")),
        "judgment_class": judgment_class,
        "judgment_class_step": str(args.step),
        "split_sheet": "",
        "routes": [],
        "monitor": monitor,
        "monitor_mode": "strict" if monitor == "开" else "",
        "manifest_kind": manifest.get("kind", old_state.get("manifest_kind", "")),
        "nonce": nonce,
        "token_expires": (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S"),
        "allowed_outputs": [args.output],
        "segment": segment,
        "write_precheck": bool(old_state.get("write_precheck")),
        "source_lock": bool(old_state.get("source_lock")),
        "card_kind": "步骤卡",
        "card_invalid": False,
        "model_version": old_state.get("model_version") or "2.0",
        "rule_views": bool(old_state.get("rule_views")) or str(old_state.get("model_version") or "") in ("3.0", "4.0"),
        "step_views": (规则集视图.step_views(str(args.step))
                       if str(old_state.get("model_version") or "") in ("3.0", "4.0") else []),
        "phase": ("待读依据" if str(old_state.get("model_version") or "") in ("3.0", "4.0")
                  else old_state.get("phase", "")),
        "review_round": 0,
        "review_plan": "",
        "snapshot_fp": "",
        "final_receipts": [],
        "read_requirements": [],
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }


def issue_stop_card_state(*, old_state: dict, batch: str, step_id: str,
                          step_dir: Path, end_step: dict, segment: dict,
                          nonce: str, now: str) -> dict:
    """段终点停点卡状态，对应 02-批次管理引擎.issue_stop_card。"""
    return {
        **old_state,
        "active": True,
        "batch": batch,
        "current_step": step_id,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(end_step.get("work_dir") or step_id),
        "allowed_outputs": old_state.get("allowed_outputs") or [],
        "segment": segment,
        "card_kind": "停点卡",
        "stop_card_nonce": nonce,
        "stop_attempts": 0,
        "passed": False,
        "issued_at": now,
    }


def reissue_stop_card_state(*, old_state: dict, new_round: int, nonce: str,
                            agenda_fp: str, now: str) -> dict:
    """停点答复回送后的新一轮停点卡状态，对应 02-批次管理引擎.reissue_stop_card。"""
    return {**old_state, "stop_state": "待签", "stop_round": new_round,
            "stop_card_nonce": nonce,
            "stop_agenda_fp": str(agenda_fp or ""),
            "card_kind": "停点卡", "stop_waiting": True, "issued_at": now}


def reopen_update(*, args, step: str, step_dir: Path, target: dict, sid: str,
                  now: str, output: str, work_item: str, from_status: str) -> dict:
    """重开一步时写入批次状态的字段，对应 15-工作项引擎.重开。"""
    return {
        "active": True,
        "owner": {"session_id": sid, "pid": os.getpid(), "started_at": now},
        "work_item": work_item,
        "focus": work_item,
        "current_step": step,
        "step_dir": str(step_dir),
        "work_dir": str(step_dir),
        "work_dir_rel": str(args.work_dir or target.get("work_dir") or step),
        "allowed_outputs": [output] + [
            str(process_doc_path(step_dir, f"D-1-{n}", step)) for n in (3, 4, 5, 6)
        ],
        "passed": False,
        "card_invalid": True,
        "stop_attempts": 0,
        "early_stop_streak": 0,
        "early_stop_cursor": "",
        "issued_at": now,
        "final_review_phase": "未开始",
        "final_review_round": 0,
        "final_review_plan": {},
        "reopened": {"by": args.confirmer.strip(), "reason": args.reason.strip(),
                     "at": now, "from": from_status},
    }
