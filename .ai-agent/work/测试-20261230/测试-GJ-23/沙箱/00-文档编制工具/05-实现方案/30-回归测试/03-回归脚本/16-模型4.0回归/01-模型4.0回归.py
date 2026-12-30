#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 4.0 回归：三层颗粒度、46 步来源清单、六类步骤、旧批隔离与负样。

用法：
    python 00-文档编制工具/05-实现方案/30-回归测试/03-回归脚本/16-模型4.0回归/01-模型4.0回归.py
"""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 路径登记 import path_of, rel_path, tool_rel  # noqa: E402
PARSE13 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "01-清单接入.py"
BIND11 = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "11-类型绑定.py"
GUIDE = REPO / "00-文档编制工具" / "02-系统需求" / "00-文档编制作业指南.md"
SRC4 = path_of("steplist.general")
SRC3 = path_of("steplist.legacy_source")
SRC2 = TOOL / "20-判据资料" / "02-步骤清单" / "00-通用清单.json"
BIND_DIR = path_of("binding.dir")
EXEC_ROOT = TOOL / "20-判据资料" / "02-步骤清单"
EXPECTED_PER = [9, 4, 5, 7, 8, 9, 4]
SIX_TYPES = ["内容生成", "过程审查", "文档审查", "规则复核", "决策确认", "机械核对"]
ROLE_ALLOWED = {"主笔", "主笔派助力代理", "读者", "工具与钩子", "独立审查会话"}
SRC4_REL = tool_rel("steplist.general")
SRC3_REL = tool_rel("steplist.legacy_source")
SRC3_FP = "5022317b"
SRC2_FP = "5be6e258"

from 脚本底座 import (  # noqa: E402
    execution_hash_files, manifest_path_for, parse_tables, sha8,
)
import 模型30  # noqa: E402
import 规则集视图 as V  # noqa: E402


def run(args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, **kw)


def _src4() -> dict:
    return json.loads(SRC4.read_text(encoding="utf-8")) if SRC4.is_file() else {}


def _norm_sha8(p: Path) -> str:
    """按 LF 归一后的字节求指纹，换行检出差异不改结果。"""
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]


def _subs(data: dict) -> list[dict]:
    return [s for st in (data.get("steps") or []) for s in (st.get("substeps") or [])]


def _cps(data: dict) -> list[dict]:
    return [cp for st in (data.get("steps") or []) for cp in (st.get("checkpoints") or [])]


def _bad_new_guide_text() -> str:
    """缺检查点列的表C-1，按模型 4.0 解析须拒。"""
    return (
        "# 坏表头夹具\n\n"
        "| 阶段 | 步骤号 | 步骤名称 | 产出与落点 | 判据 |\n"
        "|---|---|---|---|---|\n"
        "| 目的确立 | 1-1 | 内涵与道理 | 题旨与依据·题旨链的内涵与道理表 | 7.1·1-1 |\n"
    )


def case_source_list_47() -> tuple[bool, str]:
    """1 来源清单：7 阶段 46 步 22 检查点，字段齐，一步一产出，非待读依据步骤。"""
    if not SRC4.is_file():
        return False, f"缺 {path_of('steplist.general').name}"
    d = _src4()
    steps = d.get("steps") or []
    subs = _subs(d)
    cps = _cps(d)
    per = [len(st.get("substeps") or []) for st in steps]
    ok = (d.get("model_version") == "4.0" and d.get("count") == 7
          and len(steps) == 7 and len(subs) == 46 and len(cps) == 22
          and per == EXPECTED_PER
          and str((d.get("guide") or {}).get("fp") or "") == sha8(GUIDE)
          and (d.get("guide") or {}).get("lines") == len(GUIDE.read_text(encoding="utf-8").splitlines())
          and bool(str(d.get("confirmed_by") or "").strip()))
    ok = ok and all(
        s.get("id") and s.get("name") and s.get("checkpoint") and s.get("role")
        and s.get("criteria_ref") and isinstance(s.get("outputs"), list)
        for s in subs)
    ok = ok and all(len(s.get("outputs") or []) == 1 for s in subs)
    ok = ok and all("orig_steps" not in s for s in subs)
    ok = ok and all("待读依据" not in str(s.get("name") or "")
                    and s.get("id") not in ("待读依据", "研读记录") for s in subs)
    ok = ok and all(st.get("name") not in ("待读依据", "研读记录") for st in steps)
    ok = ok and len({str(cp.get("id")) for cp in cps}) == 22
    return ok, f"mv={d.get('model_version')} steps={len(steps)} subs={len(subs)} cps={len(cps)} per={per}"


def case_parse_47() -> tuple[bool, str]:
    """2 解析表C-1 产出 7 阶段 46 步 22 检查点；现行 4.0 表显式 3.0 被拒。"""
    tmp = Path(tempfile.mkdtemp(prefix="m40-parse-"))
    try:
        out = tmp / "m.json"
        r = run([PARSE13, "解析", "--guide", GUIDE, "--profile", "doc-authoring",
                 "--confirm", "--confirmer", "测试", "--out", out])
        data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        per = [len(st.get("substeps") or []) for st in (data.get("steps") or [])]
        ok = (r.returncode == 0 and "步数 7" in (r.stdout or "")
              and data.get("model_version") == "4.0"
              and len(data.get("steps") or []) == 7
              and len(_subs(data)) == 46 and len(_cps(data)) == 22
              and per == EXPECTED_PER)
        out3 = tmp / "m3.json"
        r3 = run([PARSE13, "解析", "--guide", GUIDE, "--profile", "doc-authoring",
                  "--model-version", "3.0", "--out", out3])
        ok = ok and r3.returncode != 0 and not out3.exists()
        return ok, f"rc={r.returncode} r3={r3.returncode} subs={len(_subs(data))} cps={len(_cps(data))}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_six_step_types() -> tuple[bool, str]:
    """3 六类步骤表结构、六条统一句式与清单角色归属；待读依据不单列步骤。"""
    text = GUIDE.read_text(encoding="utf-8")
    t60 = None
    for t in parse_tables(text):
        hdr = "".join(t.get("header") or [])
        if "类型" in hdr and "执行角色" in hdr:
            t60 = t
            break
    types = [cells[0].strip() for _, cells in (t60["rows"] if t60 else [])]
    ok = t60 is not None and types == SIX_TYPES
    ok = ok and all(f"{i}. {name}：" in text for i, name in enumerate(SIX_TYPES, 1))
    subs = _subs(_src4())
    by_id = {str(s.get("id")): s for s in subs}
    ok = ok and all(s.get("role") in ROLE_ALLOWED for s in subs)
    ok = ok and (by_id.get("3-3") or {}).get("role") == "工具与钩子" \
        and (by_id.get("1-9") or {}).get("role") == "读者" \
        and (by_id.get("4-7") or {}).get("role") == "独立审查会话" \
        and (by_id.get("5-8") or {}).get("role") == "主笔派助力代理"
    ok = ok and "待读依据不是第七类" not in types and len(types) == 6
    return ok, f"types={types}"


def case_old_lists_kept() -> tuple[bool, str]:
    """4 旧 3.0 与 2.0 清单保留且指纹未变；4.0 清单与旧批哈希集隔离。"""
    ok = SRC3.is_file() and SRC2.is_file()
    d3 = json.loads(SRC3.read_text(encoding="utf-8")) if SRC3.is_file() else {}
    d2 = json.loads(SRC2.read_text(encoding="utf-8")) if SRC2.is_file() else {}
    ok = (ok and d3.get("model_version") == "3.0" and d3.get("count") == 7
          and d2.get("count") == 49 and "model_version" not in d2
          and _norm_sha8(SRC3) == SRC3_FP and _norm_sha8(SRC2) == SRC2_FP)
    f3 = {p.relative_to(TOOL).as_posix() for p in execution_hash_files("3.0")}
    f2 = {p.relative_to(TOOL).as_posix() for p in execution_hash_files("2.0")}
    f4 = {p.relative_to(TOOL).as_posix() for p in execution_hash_files("4.0")}
    ok = (ok and SRC4_REL in f4 and SRC4_REL not in f3 and SRC4_REL not in f2
          and SRC3_REL in f3 and SRC3_REL not in f4 and SRC3_REL not in f2
          and "10-运行程序/02-脚本底座/legacy20.py" in f2
          and "10-运行程序/02-脚本底座/legacy20.py" not in f3
          and "10-运行程序/02-脚本底座/legacy20.py" not in f4
          and manifest_path_for(GUIDE).name == path_of("steplist.general").name
          and 模型30.is_v3({"model_version": "3.0"})
          and 模型30.is_v3({"model_version": "4.0"})
          and not 模型30.is_v3({"model_version": "2.0"}))
    return ok, (f"3.0={_norm_sha8(SRC3) if SRC3.is_file() else '无'} 2.0={_norm_sha8(SRC2) if SRC2.is_file() else '无'} "
                f"sets={len(f3)}/{len(f2)}/{len(f4)}")


def case_audit_admission() -> tuple[bool, str]:
    """5 清单审计零待办；00 作业指南与 10 报告手册执行清单准入通过。"""
    r1 = run([PARSE13, "审计"])
    out1 = r1.stdout or ""
    ok1 = r1.returncode == 0 and "待办 0" in out1 and "现行 12" in out1
    r2 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", SRC4])
    ok2 = r2.returncode == 0 and "准入通过" in (r2.stdout or "")
    m10 = EXEC_ROOT / "10-报告手册" / "03-执行清单.json"
    r3 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", m10])
    ok3 = r3.returncode == 0 and "准入通过" in (r3.stdout or "")
    return ok1 and ok2 and ok3, f"audit={r1.returncode} adm00={r2.returncode} adm10={r3.returncode}"


def case_bindings_and_drift() -> tuple[bool, str]:
    """6 类型绑定 11/11 通过；source_list 版本漂移与缺确认人的负样被拦。"""
    r = run([BIND11, "校验", "--all"])
    out = r.stdout or ""
    ok = r.returncode == 0 and out.count("[通过]") == 11
    b09 = BIND_DIR / "10-报告手册.json"
    d09 = json.loads(b09.read_text(encoding="utf-8")) if b09.is_file() else {}
    ok = ok and str((d09.get("source_list") or {}).get("model_version")) == "3.0"
    tmp = Path(tempfile.mkdtemp(prefix="m40-bind-"))
    try:
        bad = tmp / "10-报告手册.json"
        d = json.loads(b09.read_text(encoding="utf-8"))
        d["source_list"]["model_version"] = "4.0"
        bad.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        rb = run([BIND11, "校验", "--binding", bad])
        ok = ok and rb.returncode != 0 and "model_version" in ((rb.stdout or "") + (rb.stderr or ""))
        import 提示词模型 as PM  # noqa: E402
        guides, fascicles = PM.manual_catalog()
        got00 = PM.resolve_manual("依据 00 号", guides, fascicles) or ("", "")
        got09 = PM.resolve_manual("依据 09 号", guides, fascicles) or ("", "")
        gotgs = PM.resolve_manual("依据概要设计", guides, fascicles) or ("", "")
        got09gs = PM.resolve_manual("依据 09 号概要设计", guides, fascicles) or ("", "")
        res_ok = (got00[0].endswith("/02-系统需求/00-文档编制作业指南.md")
                  and got09[0].endswith("/02-系统需求/09-通用文档内容规定.md")
                  and gotgs[0].endswith("/04-概要设计/00-作业指南概要设计.md")
                  and got09gs[0].endswith("/04-概要设计/09-通用文档内容概要设计.md"))
        ok = ok and res_ok
        return ok, f"all={r.returncode} passed={out.count('[通过]')} drift={rb.returncode} guide_res={res_ok}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_ten_exec_lists() -> tuple[bool, str]:
    """7 十类执行清单均由 4.0 基表重合成，指纹与绑定互认，路径为正斜杠。"""
    ok = True
    details = []
    for b in sorted(BIND_DIR.glob("*.json")):
        bd = json.loads(b.read_text(encoding="utf-8"))
        step_dir = bd.get("step_list_dir") or ""
        ep = TOOL / step_dir / "03-执行清单.json"
        if not ep.is_file():
            ok = False
            details.append(f"缺 {step_dir}")
            continue
        d = json.loads(ep.read_text(encoding="utf-8"))
        tb = d.get("type_binding") or {}
        base = (d.get("binding") or {}).get("base") or {}
        steps_now = d.get("steps") or []
        subs_all = [s for st in steps_now for s in (st.get("substeps") or [])]
        base_subs = [s for s in subs_all if s.get("source_kind") == "通用步骤"]
        spec_subs = [s for s in subs_all if s.get("source_kind") == "特有步骤"]
        want_spec = len(bd.get("placements") or [])
        good = (d.get("model_version") == "4.0"
                and str((d.get("guide") or {}).get("fp") or "") == sha8(GUIDE)
                and base.get("fp") == sha8(GUIDE) and base.get("steps") == 7
                and tb.get("binding_fp") == sha8(b)
                and "\\" not in str(tb.get("binding_path") or "")
                and len(steps_now) == 7
                and [str(st.get("id")) for st in steps_now] == [str(i) for i in range(1, 8)]
                and len(base_subs) == 46
                and all(s.get("criteria_ref") and len(s.get("outputs") or []) == 1 for s in base_subs)
                and len(spec_subs) == want_spec
                and all(s.get("id", "").startswith("T-") and s.get("criteria_ref") for s in spec_subs))
        if not good:
            ok = False
            details.append(step_dir)
    return ok, "ten=" + ("ok" if ok else ",".join(details))


def case_negatives() -> tuple[bool, str]:
    """8 负样：坏表头、旧 3.0 表按 4.0 解析、篡改清单指纹均被拦。"""
    tmp = Path(tempfile.mkdtemp(prefix="m40-neg-"))
    try:
        bad = tmp / "bad.md"
        bad.write_text(_bad_new_guide_text(), encoding="utf-8")
        out1 = tmp / "bad.json"
        r1 = run([PARSE13, "解析", "--guide", bad, "--profile", "doc-authoring", "--out", out1])
        ok1 = r1.returncode != 0 and not out1.exists()
        old = tmp / "old-v3.md"
        old.write_text(
            "# 旧版\n\n| 步 | 步名 | 工序 |\n|---|---|---|\n"
            "| 1 | 目的确立 | 1A 题旨与框架（1.1–1.5） |\n", encoding="utf-8")
        out2 = tmp / "old4.json"
        r2 = run([PARSE13, "解析", "--guide", old, "--profile", "doc-authoring", "--out", out2])
        ok2 = r2.returncode != 0 and not out2.exists()
        tampered = tmp / path_of("steplist.general").name
        d = _src4()
        d["guide"]["fp"] = "deadbeef"
        tampered.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        cl = SRC4.parent / path_of("steplist.checklist").name
        r3 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", tampered, "--checklist", cl])
        ok3 = r3.returncode != 0 and "第七条" in ((r3.stdout or "") + (r3.stderr or ""))
        return ok1 and ok2 and ok3, f"bad={r1.returncode} old4={r2.returncode} tamper={r3.returncode}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_gate_model4_review() -> tuple[bool, str]:
    """9 收口门禁模型 4.0 分支：认本类审查回执与修改处置记录，不要求 reviewer 五查。"""
    import importlib.util as _iu
    p = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "09-收口维护引擎.py"
    spec = _iu.spec_from_file_location("m09_gate", str(p))
    m = _iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    tmp = Path(tempfile.mkdtemp(prefix="m40-gate-"))
    try:
        sd = tmp / "1"
        (sd / "审查回执").mkdir(parents=True)
        receipt = sd / "审查回执" / "C3-R1-审核回执.md"
        receipt.write_text(
            "# 规则复核回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            "| 类别 | 规则复核 |\n| 轮次 | R1 |\n| 路次 | C3 |\n| 结论 | 不合格 |\n",
            encoding="utf-8")
        (sd / "生成说明.md").write_text(
            "修改处置表：\n\n| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n"
            "|---|---|---|---|---|\n| Q1 | C3 | 缺项 | 已补 | 产出行 1 |\n",
            encoding="utf-8")
        st = {"model_version": "4.0", "grade": "优秀",
              "quality_policy_version": 模型30.POLICY_VERSION}
        ok0 = m._model4_step_review_problem(sd, st) == ""
        receipt.unlink()
        ok1 = "无规则复核审核回执" in m._model4_step_review_problem(sd, st)
        receipt.write_text("# 规则复核回执\n\n| 栏目 | 内容 |\n|---|---|\n"
                           "| 类别 | 规则复核 |\n| 轮次 | R1 |\n| 路次 | C3 |\n| 结论 | 不合格 |\n",
                           encoding="utf-8")
        (sd / "生成说明.md").write_text("无修改处置表。\n", encoding="utf-8")
        ok2 = "缺修改处置记录" in m._model4_step_review_problem(sd, st)
        return ok0 and ok1 and ok2, f"ok={ok0}/{ok1}/{ok2}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _stop_fixture(root: Path, agenda: str | None = None) -> tuple[Path, Path]:
    """搭一个模型 4.0 停点现场：批次状态为待答复停点卡，步目录内放结果件与可选议单。"""
    sd = root / "1"
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "内涵一页.md").write_text("# 内涵一页\n\n正文。\n", encoding="utf-8")
    st = {"active": True, "batch": "B", "model_version": "4.0", "current_step": "1",
          "step_dir": str(sd), "work_item": "W-1", "grade": "良好",
          "card_kind": "停点卡", "stop_card_nonce": "abcd1234", "stop_state": "待答复",
          "stop_round": 1, "stop_waiting": True, "stop_type": "中间停点",
          "task_root": str(root)}
    (root / "批次状态.json").write_text(
        json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    if agenda is not None:
        (sd / "停点议单.md").write_text(agenda, encoding="utf-8")
    return root, sd


AGENDA_NO = """# 停点议单

| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |
|---|---|---|---|---|---|---|---|
| — | 无待议，理由：题旨与框架已在步 1-8 自检定过 | | | | | | |

| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |
|---|---|---|---|---|---|
| | | | | | |
"""

AGENDA_ITEM = """# 停点议单

| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |
|---|---|---|---|---|---|---|---|
| P1 | 框架分三块还是两块 | 取舍 | 三块：层次清楚但显散；两块：紧凑但第三块要并入 | 倾向三块，层次顺 | 请定框架分几块 | 待议 | |

| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |
|---|---|---|---|---|---|
| | | | | | |
"""


def _run_batch(*args):
    """调 02-批次管理.py 的子命令，返回完成结果。"""
    return run([TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py", *args])


def _confirm_stop(root: Path, sd: Path, nonce: str = "abcd1234"):
    """按停点签署命令登记确认。"""
    return _run_batch("确认", "--task-root", root, "--step-dir", sd, "--confirmer", "测试员",
                      "--kind", "gate", "--stop-id", "S-1", "--nonce", nonce,
                      "--artifact", "内涵一页.md", "--answer", "同意")


def case_stop_agenda_required() -> tuple[bool, str]:
    """10 停点审议单：缺议单拒签；写无待议并写理由可签，state 记已签，台账记停点闭合。"""
    with tempfile.TemporaryDirectory(prefix="m40-stop1-") as td:
        root, sd = _stop_fixture(Path(td))
        r0 = _confirm_stop(root, sd)
        ok0 = r0.returncode == 2 and "停点议单缺件" in (r0.stdout or "")
        (sd / "停点议单.md").write_text(AGENDA_NO, encoding="utf-8")
        r1 = _confirm_stop(root, sd)
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        led = (root / "停点台账.jsonl").read_text(encoding="utf-8") if (root / "停点台账.jsonl").is_file() else ""
        ok1 = r1.returncode == 0 and st.get("stop_state") == "已签" and "stop_close" in led
        return ok0 and ok1, f"缺={r0.returncode} 签={r1.returncode} state={st.get('stop_state')}"


def case_stop_discussion_rounds() -> tuple[bool, str]:
    """11 停点讨论六步：待议不签、答复转待处置、未处置不回送、回送重出第二轮、二轮签闭。"""
    with tempfile.TemporaryDirectory(prefix="m40-stop2-") as td:
        root, sd = _stop_fixture(Path(td), AGENDA_ITEM)
        r1 = _confirm_stop(root, sd)
        ok1 = r1.returncode == 2 and "待议且未处置" in (r1.stdout or "")
        r2 = _run_batch("答复", "--task-root", root, "--step-dir", sd, "--confirmer", "测试员",
                        "--stop-id", "S-1", "--nonce", "abcd1234",
                        "--answer", "两块，第三块并入第二块")
        st2 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        ok2 = r2.returncode == 0 and st2.get("stop_state") == "待处置"
        r3 = _confirm_stop(root, sd)
        ok3 = r3.returncode == 2 and "待处置" in (r3.stdout or "")
        r4 = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        ok4 = r4.returncode == 2 and "处置未填齐" in (r4.stdout or "")
        txt = (sd / "停点议单.md").read_text(encoding="utf-8").replace(
            "| | | | | | |",
            "| 1 | P1 | 两块，第三块并入第二块 | 照改：按两块重排框架 | 框架与标题.md 行 12 指纹 a1b2c3d4 | 2026-12-20 10:00 |",
            1)
        (sd / "停点议单.md").write_text(txt, encoding="utf-8")
        r5 = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        st5 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        card = (sd / "停点卡.md").read_text(encoding="utf-8") if (sd / "停点卡.md").is_file() else ""
        ok5 = (r5.returncode == 0 and st5.get("stop_round") == 2
               and st5.get("stop_state") == "待签" and "第 2 轮" in card
               and "本轮处置" in card and "P1 照改" in card)
        r6 = _confirm_stop(root, sd, nonce=str(st5.get("stop_card_nonce") or ""))
        st6 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        led = [json.loads(x).get("event") for x in
               (root / "停点台账.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        ok6 = (r6.returncode == 0 and st6.get("stop_state") == "已签"
               and "stop_reply" in led and "stop_reissue" in led and "stop_close" in led)
        ok = ok1 and ok2 and ok3 and ok4 and ok5 and ok6
        return ok, f"1={ok1} 2={ok2} 3={ok3} 4={ok4} 5={ok5} 6={ok6} r5={(r5.stdout or '')[:80]}"


def case_stop_gate_v4_card() -> tuple[bool, str]:
    """12 模型 4.0 停点卡带议单指针、议项数、轮次与停点状态；停点卡按待答复守住。"""
    from 批次共用 import grade_stop_gate
    with tempfile.TemporaryDirectory(prefix="m40-stop3-") as td:
        root, sd = _stop_fixture(Path(td), AGENDA_ITEM)
        st = {"task_root": str(root), "step_dir": str(sd), "current_step": "1",
              "model_version": "4.0", "grade": "良好",
              "stop_set": ["1"], "manifest": "", "work_item": "W-1", "batch": "B"}
        msg = grade_stop_gate(st, {"session_id": "t"})
        card = (sd / "停点卡.md").read_text(encoding="utf-8") if (sd / "停点卡.md").is_file() else ""
        ok1 = ("已发停点卡" in msg and "停点议单.md" in card and "| 议项数 | 1 |" in card
               and "| 本卡轮次 | 第 1 轮 |" in card and "| 停点状态 | 待答复 |" in card
               and st.get("stop_state") == "待答复" and st.get("stop_round") == 1)
        st["stop_state"] = "待处置"
        msg2 = grade_stop_gate(st, {"session_id": "t"})
        ok2 = "待处置" in msg2 and "发卡 回送" in msg2
        return ok1 and ok2, f"1={ok1} 2={ok2} msg={(msg or '')[:60]} msg2={msg2[:60]}"


def case_agenda_form_scan() -> tuple[bool, str]:
    """13 议单形式扫描：正样零违规，坏状态与缺表头各被拦。"""
    scan = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "07-形式扫描.py"
    with tempfile.TemporaryDirectory(prefix="m40-agenda-") as td:
        good = Path(td) / "停点议单.md"
        good.write_text(AGENDA_ITEM, encoding="utf-8")
        r0 = run([scan, "议单形式", good])
        bad = Path(td) / "坏状态.md"
        bad.write_text(AGENDA_ITEM.replace("| 待议 |", "| 待办 |"), encoding="utf-8")
        r1 = run([scan, "议单形式", bad])
        miss = Path(td) / "缺表.md"
        miss.write_text("# 停点议单\n\n空文件。\n", encoding="utf-8")
        r2 = run([scan, "议单形式", miss])
        ok = (r0.returncode == 0 and "0 处违规" in (r0.stdout or "")
              and r1.returncode == 1 and "状态" in (r1.stdout or "")
              and r2.returncode == 1 and "缺栏" in (r2.stdout or ""))
        return ok, f"ok={r0.returncode} bad={r1.returncode} miss={r2.returncode}"


AGENDA_TWO = """# 停点议单

| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |
|---|---|---|---|---|---|---|---|
| P1 | 框架分三块还是两块 | 取舍 | 三块：层次清楚但显散；两块：紧凑但第三块要并入 | 倾向三块，层次顺 | 请定框架分几块 | 待议 | |
| P2 | 案例放正文还是附录 | 请示 | 正文：读者顺手；附录：正文轻 | 倾向附录 | 请定案例位置 | 待议 | |

| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |
|---|---|---|---|---|---|
| | | | | | |
"""

AGENDA_CLOSED_ROW = """# 停点议单

| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |
|---|---|---|---|---|---|---|---|
| — | 无待议，理由：P1 已在第 1 轮照改回送，见讨论记录表第 1 轮与停点台账 | | | | | | |

| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |
|---|---|---|---|---|---|
| 1 | P1 | 两块，第三块并入第二块 | 照改：按两块重排框架 | 框架与标题.md 行 12 指纹 a1b2c3d4 | 2026-12-20 10:00 |
"""


def case_agenda_unclosed_only() -> tuple[bool, str]:
    """26 议单只列未闭议项：处置后移出并写无待议理由，卡议项数写 0（无待议），可签且停点台账记已闭项。"""
    with tempfile.TemporaryDirectory(prefix="m40-stop4-") as td:
        root, sd = _stop_fixture(Path(td), AGENDA_ITEM)
        r2 = _run_batch("答复", "--task-root", root, "--step-dir", sd, "--confirmer", "测试员",
                        "--stop-id", "S-1", "--nonce", "abcd1234",
                        "--answer", "两块，第三块并入第二块")
        (sd / "停点议单.md").write_text(AGENDA_CLOSED_ROW, encoding="utf-8")
        r4 = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        st4 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        card = (sd / "停点卡.md").read_text(encoding="utf-8") if (sd / "停点卡.md").is_file() else ""
        ok4 = (r4.returncode == 0 and st4.get("stop_round") == 2
               and st4.get("stop_state") == "待签"
               and "| 议项数 | 0（无待议） |" in card and "P1 照改" in card)
        r5 = _confirm_stop(root, sd, nonce=str(st4.get("stop_card_nonce") or ""))
        st5 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        closes = [json.loads(x) for x in
                  (root / "停点台账.jsonl").read_text(encoding="utf-8").splitlines()
                  if x.strip() and json.loads(x).get("event") == "stop_close"]
        ok5 = (r5.returncode == 0 and st5.get("stop_state") == "已签"
               and bool(closes) and closes[-1].get("closed_items") == ["P1"]
               and closes[-1].get("items") == [])
        ok = r2.returncode == 0 and ok4 and ok5
        return ok, f"答复={r2.returncode} 回送={ok4} 签={r5.returncode} closed={closes[-1].get('closed_items') if closes else None}"


def case_agenda_unclosed_count() -> tuple[bool, str]:
    """27 议项数只计未闭项：两项一项移出、一项仍待议，卡议项数写 1，未闭未处置拒签。"""
    with tempfile.TemporaryDirectory(prefix="m40-stop5-") as td:
        root, sd = _stop_fixture(Path(td), AGENDA_TWO)
        r2 = _run_batch("答复", "--task-root", root, "--step-dir", sd, "--confirmer", "测试员",
                        "--stop-id", "S-1", "--nonce", "abcd1234",
                        "--answer", "P1 按两块；P2 再看")
        one_left = """# 停点议单

| 项号 | 议项 | 类型 | 可选做法与代价 | 主笔倾向与理由 | 要确认人定的哪一处 | 状态 | 关闭凭据 |
|---|---|---|---|---|---|---|---|
| P2 | 案例放正文还是附录 | 请示 | 正文：读者顺手；附录：正文轻 | 倾向附录 | 请定案例位置 | 待议 | |

| 轮次 | 项号 | 确认人原话 | 主笔处置 | 改动处与指纹 | 时刻 |
|---|---|---|---|---|---|
| 1 | P1 | P1 按两块 | 照改：按两块重排框架 | 框架与标题.md 行 12 指纹 a1b2c3d4 | 2026-12-20 10:00 |
"""
        (sd / "停点议单.md").write_text(one_left, encoding="utf-8")
        r4 = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        st4 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        card = (sd / "停点卡.md").read_text(encoding="utf-8") if (sd / "停点卡.md").is_file() else ""
        ok4 = r4.returncode == 0 and "| 议项数 | 1 |" in card and st4.get("stop_state") == "待签"
        r5 = _confirm_stop(root, sd, nonce=str(st4.get("stop_card_nonce") or ""))
        ok5 = r5.returncode == 2 and "待议且未处置" in (r5.stdout or "")
        ok = r2.returncode == 0 and ok4 and ok5
        return ok, f"答复={r2.returncode} 回送={ok4} 拒签={ok5} r5={(r5.stdout or '')[:80]}"


def _open_fixture(grade: str = "良好", *, drop_risk: bool = False,
                  drop_stop: str = "") -> Path:
    root = Path(tempfile.mkdtemp(prefix="v4-open-")).resolve()
    (root / "10-入口").mkdir()
    fp = hashlib.sha256(GUIDE.read_bytes()).hexdigest()[:8]
    stops = {"良好": ["1", "7"], "优秀": ["1", "3", "7"]}[grade]
    if drop_stop:
        stops = [s for s in stops if s != drop_stop]
    stop_rows = "\n".join(
        f"| {s} | {'最终验收' if s == '7' else '中间停点'} | 停 | | 确认人 | 展示 | 无 | "
        f"停点台账 | {'验收' if s == '7' else '关口'} | | |" for s in stops)
    risk_row = "| 风险登记 | 见下表 风险登记 |\n" if not drop_risk else ""
    risk_sec = "" if drop_risk else (
        "## 风险登记\n\n| 项目 | 内容 |\n|---|---|\n"
        "| 风险级 | 中 |\n| 依据 | 测试 |\n| 确认人 | 测试人 |\n\n")
    (root / "10-入口" / "00-入口文件.md").write_text(
        "# 入口文件\n\n## 表A-1 入口页\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 所写文档 | 测试文档 |\n| 七样参数 | 见下表 七样参数 |\n"
        "| 阶段产出表 | 见下表 阶段产出表 |\n| 依据登记 | 见下表 依据登记 |\n"
        "| 等级登记 | 见下表 等级登记 |\n" + risk_row +
        "| 停点清单 | 见下表 停点清单 |\n"
        f"| 预算与范围 | 可用时间：1 天；可验证步数：7；质量上限：{grade} |\n"
        "| 步骤清单冻结回执 | 见下表 步骤清单冻结回执 |\n\n"
        "## 七样参数\n\n| 参数名称 | 填写内容 |\n|---|---|\n"
        "| 所写文档 | 测试文档 |\n| 上位依据 | 00 号作业指南 |\n"
        "| 原料 | 无 |\n| 结构模板 | 研究报告模板 |\n| 角色 | 主笔、确认人 |\n"
        "| 特有判据 | 无 |\n| 裁剪 | 无 |\n\n"
        "## 阶段产出表\n\n| 阶段 | 交付内容 | 存放位置 | 判定依据 | 证据材料 |\n"
        "|---|---|---|---|---|\n| 1 目的确立 | 题旨与依据 | 工作件 | 6.1 | 展示件 |\n\n"
        "## 依据登记\n\n| 文件名 | 版本 | 指纹 | 登记时间 |\n|---|---|---|---|\n"
        f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | 现行 | {fp} | 2026-12-21 |\n\n"
        "## 等级登记\n\n| 项目 | 内容 |\n|---|---|\n"
        f"| 质量等级 | {grade} |\n| 依据 | 测试 |\n| 确认人 | 测试人 |\n\n" +
        risk_sec +
        "## 停点清单\n\n| 位置 | 类型 | 停点判定 | 停点集合 | 触发条件 | 确认角色 | "
        "展示内容 | 议单 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|\n" + stop_rows + "\n\n"
        "## 步骤清单冻结回执\n\n| 项目 | 内容 |\n|---|---|\n"
        "| 清单 | 02-步骤清单/11-研究报告/03-执行清单.json |\n"
        f"| 清单指纹 | {_norm_sha8(EXEC_ROOT / '11-研究报告' / '03-执行清单.json')} |\n"
        "| 确认人 | 测试人 |\n| 确认日期 | 2026-12-21 |\n", encoding="utf-8")
    return root


def _open_cmd(root: Path, *extra, confirmer: str | None = "用户"):
    cmd = [TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py", "开工",
           "--guide", GUIDE, "--route-row", "研究报告",
           "--binding", path_of("binding.研究报告"), "--profile", "doc-authoring",
           "--batch", "v4open", "--task-root", root,
           "--output", root / "产出文档.md",
           "--manifest", EXEC_ROOT / "11-研究报告" / "03-执行清单.json"]
    if confirmer is not None:
        cmd += ["--confirmer", confirmer]
    return cmd + list(extra)


def case_open_gates_v4() -> tuple[bool, str]:
    """开工关：七件缺件拒、优秀须等级与依据实名确认、确认人实名、必读依据代输入、轻量开工停用。"""
    errs = []
    roots = []
    try:
        r = _open_fixture()
        roots.append(r)
        c1 = _run_batch(*_open_cmd(r)[1:])
        if c1.returncode != 0:
            errs.append(f"良好好七件齐应开工，实际 {c1.returncode} {(c1.stdout or '').strip()[:80]}")
        elif not ((r / "1" / "研读记录.md").is_file() and (r / "1" / "停点议单.md").is_file()):
            errs.append("开工未写首阶段模板骨架或停点议单骨架")

        r2 = _open_fixture(drop_risk=True)
        roots.append(r2)
        c2 = _run_batch(*_open_cmd(r2, "--force")[1:])
        if not (c2.returncode == 1 and "七件缺 风险登记" in (c2.stdout or "")):
            errs.append(f"缺风险登记应拒，实际 {c2.returncode}")

        r3 = _open_fixture(grade="优秀")
        roots.append(r3)
        c3 = _run_batch(*_open_cmd(r3, "--force")[1:])
        if not (c3.returncode == 1 and "等级与依据" in (c3.stdout or "")):
            errs.append(f"优秀无确认应拒，实际 {c3.returncode}")

        r4 = _open_fixture(grade="优秀")
        roots.append(r4)
        entry = r4 / "10-入口" / "00-入口文件.md"
        rc = _run_batch("确认", "--task-root", r4, "--step-dir", entry.parent,
                        "--confirmer", "张三", "--kind", "grade_basis",
                        "--artifact", entry, "--answer", "是", "--note", "等级确认")
        c4 = _run_batch(*_open_cmd(r4, "--force")[1:])
        if not (rc.returncode == 0 and c4.returncode == 0):
            errs.append(f"优秀经确认应开工，确认 {rc.returncode} 开工 {c4.returncode}")

        r5 = _open_fixture()
        roots.append(r5)
        c5 = _run_batch("开工", "--guide", GUIDE, "--batch", "v4open",
                        "--task-root", r5, "--output", r5 / "x.md", "--mode", "编辑型")
        if not (c5.returncode == 2 and "轻量开工已停用" in (c5.stdout or "")):
            errs.append(f"编辑型轻量开工应拒，实际 {c5.returncode}")

        r6 = _open_fixture()
        roots.append(r6)
        c6 = _run_batch(*_open_cmd(r6, "--force", "--steps", "1-2",
                                   "--reason", "返工", confirmer=None)[1:])
        if not (c6.returncode == 2 and "不是实名确认人" in (c6.stdout or "")):
            errs.append(f"返工占位确认人应拒，实际 {c6.returncode}")

        r7 = _open_fixture(grade="优秀")
        roots.append(r7)
        import 提示词模型 as PM  # noqa: E402
        rec = {"guide": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
               "doc_abs": str(r7 / "产出文档.md"), "task_root": str(r7),
               "batch": "v4hook", "level": "优秀", "kind": "编制",
               "route_row": "研究报告", "profile": "doc-authoring",
               "binding": {"binding_path":
                           rel_path("binding.研究报告")}}
        lines = PM.start_batch(rec, "是")
        ev = r7 / "确认事件.jsonl"
        ok7 = (any("开工成功" in x for x in lines) and ev.is_file()
               and "grade_basis" in ev.read_text(encoding="utf-8"))
        if not ok7:
            errs.append(f"钩子路径优秀应登记等级确认并开工，{lines[:1]}")

        r8 = _open_fixture(drop_stop="7")
        roots.append(r8)
        c8 = _run_batch(*_open_cmd(r8, "--force")[1:])
        residue = [p.name for p in r8.rglob("*") if p.is_file()]
        residue = [x for x in residue if x != "00-入口文件.md"]
        if not (c8.returncode == 1 and "停点清单缺" in (c8.stdout or "")
                and not residue):
            errs.append(f"停点清单缺行失败后不应留件，rc={c8.returncode} 残留={residue}")
        return not errs, "; ".join(errs[:4])
    finally:
        for root in roots:
            shutil.rmtree(root, ignore_errors=True)


def case_rule_fixes_v4() -> tuple[bool, str]:
    """批次管理规则修正：route-row 与绑定一致、预算逐项实值、必读行段核、管理命令确认人实名。"""
    errs = []
    roots = []
    try:
        r = _open_fixture()
        roots.append(r)
        cmd = [TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py", "开工",
               "--guide", GUIDE, "--route-row", "其他",
               "--binding", path_of("binding.研究报告"), "--profile", "doc-authoring",
               "--batch", "v4rule", "--task-root", r, "--output", r / "产出文档.md",
               "--manifest", EXEC_ROOT / "11-研究报告" / "03-执行清单.json",
               "--confirmer", "用户", "--force"]
        c1 = run(cmd)
        if not (c1.returncode == 2 and "route-row 与类型绑定不一致" in (c1.stdout or "")):
            errs.append(f"route-row 不一致应拒，实际 {c1.returncode}")

        r2 = _open_fixture()
        roots.append(r2)
        entry = r2 / "10-入口" / "00-入口文件.md"
        txt = entry.read_text(encoding="utf-8").replace(
            "可用时间：1 天；可验证步数：7；质量上限：良好",
            "可用时间：待定；可验证步数：几步；质量上限：待定")
        entry.write_text(txt, encoding="utf-8")
        c2 = _run_batch(*_open_cmd(r2, "--force")[1:])
        if not (c2.returncode == 1 and "预算与范围缺" in (c2.stdout or "")):
            errs.append(f"预算占位应拒，实际 {c2.returncode} {(c2.stdout or '')[:60]}")

        import importlib.util as _iu
        spec = _iu.spec_from_file_location(
            "bm_stale", TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "02-批次管理引擎.py")
        bm = _iu.module_from_spec(spec)
        spec.loader.exec_module(bm)
        stale = bm.stale_steps(
            {"steps": [{"id": "1", "required_reading": [
                {"path": "不存在.md", "start": 1, "end": 2}]}]}, GUIDE)
        stale2 = bm.stale_steps(
            {"steps": [{"id": "1", "required_reading": [
                {"path": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
                 "start": 1, "end": 999999}]}]}, GUIDE)
        if "1" not in stale or "缺 不存在.md" not in stale.get("1", "") \
                or "1" not in stale2 or "越界" not in stale2.get("1", ""):
            errs.append(f"必读行段核未命中：{stale} {stale2}")

        tmp = Path(tempfile.mkdtemp(prefix="v4conf-")).resolve()
        roots.append(tmp)
        c3 = _run_batch("重开", "--task-root", tmp, "--step", "1",
                        "--confirmer", "确认人", "--reason", "测试")
        if not (c3.returncode == 2 and "不是实名确认人" in (c3.stdout or "")):
            errs.append(f"重开占位确认人应拒，实际 {c3.returncode}")
        (tmp / "批次状态.json").write_text(
            json.dumps({"active": True}, ensure_ascii=False), encoding="utf-8")
        c4 = _run_batch("设置", "--task-root", tmp, "--key", "clause_check",
                        "--value", "warn", "--confirmer", "确认人", "--reason", "测试")
        if not (c4.returncode == 2 and "不是实名确认人" in (c4.stdout or "")):
            errs.append(f"设置占位确认人应拒，实际 {c4.returncode}")
        c5 = _run_batch("偏差", "--task-root", tmp, "--confirmer", "确认人")
        if not (c5.returncode == 2 and "偏差须实名确认人" in (c5.stdout or "")):
            errs.append(f"偏差占位确认人应拒，实际 {c5.returncode}")
        return not errs, "; ".join(errs[:4])
    finally:
        for root in roots:
            shutil.rmtree(root, ignore_errors=True)


REGISTRY = path_of("templates.registry")
HOOK03 = TOOL / "10-运行程序" / "03-钩子脚本" / "03-收工检查.py"
HOOK04 = TOOL / "10-运行程序" / "03-钩子脚本" / "04-子代理闸.py"
HOOK05 = TOOL / "10-运行程序" / "03-钩子脚本" / "05-子代理收工.py"


def _hook(script: Path, payload: dict, cwd: Path):
    return run([script], input=json.dumps(payload, ensure_ascii=False), cwd=str(cwd))


def _template_skeleton(code: str) -> str:
    """按模板登记 造一份表头齐、转换声明齐的最小正样，供预检正样用。"""
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    item = next(x for x in reg if x["template"] == code)
    decl = next(x for x in reg if x["template"] == "D-0-1")
    first = decl["tables"][0]["headers"]
    out = [f"# {item['artifact']}", ""]
    if item.get("declaration") == "D-0-1":
        out += ["## 转换单元声明", "",
                "| " + " | ".join(first) + " |",
                "|" + "---|" * len(first),
                "| 测试文档 | 留痕件 | 1 | 本件 |", ""]

    def table(spec):
        hs = spec["headers"] if isinstance(spec, dict) else spec
        out.extend(["| " + " | ".join(hs) + " |", "|" + "---|" * len(hs)])
        rows = spec.get("rows", []) if isinstance(spec, dict) else []
        if rows:
            for r in rows:
                out.append("| " + " | ".join([r] + [""] * (len(hs) - 1)) + " |")
        else:
            out.append("| " + " | ".join(["测试"] + ["测试内容"] * (len(hs) - 1)) + " |")
        out.append("")

    if item.get("sections"):
        for sec in item["sections"]:
            out += [f"## {sec['name']}", ""]
            for tf in sec.get("tables", []):
                table(tf)
    else:
        for tf in item.get("tables", []):
            table(tf)
    return "\n".join(out) + "\n"


def case_stage_precheck_v4() -> tuple[bool, str]:
    """16 审查前阶段机械预检：正样过，模板缺列与标题形式各拦，开关关时不跑。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("hook03_pc", str(HOOK03))
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    st = {"model_version": "4.0", "profile": "doc-authoring",
          "stage_precheck": True, "current_step": "3"}
    with tempfile.TemporaryDirectory(prefix="m40-pre-") as td:
        sd = Path(td) / "3"
        sd.mkdir()
        gen = _template_skeleton("D-5-2")
        plan = _template_skeleton("D-5-5")
        out = _template_skeleton("D-5-8") + "\n本节按模板列出框架条目、标题理解与标题清单，供下一阶段使用。\n"
        (sd / "研读记录.md").write_text(_template_skeleton("D-5-1"), encoding="utf-8")
        (sd / "生成说明.md").write_text(gen, encoding="utf-8")
        (sd / "审查拆分方案.md").write_text(plan, encoding="utf-8")
        (sd / "框架与标题.md").write_text(out, encoding="utf-8")
        p0 = mod._stage_precheck(st, sd, "3")
        ok0 = p0 == []
        # 模板负样：删掉 D-5-8 一列的列名
        bad = out.replace("| 行号 | 章或块 | 必含要素 |", "| 行号 | 章或块 | 必含项 |", 1)
        (sd / "框架与标题.md").write_text(bad, encoding="utf-8")
        p1 = mod._stage_precheck(st, sd, "3")
        ok1 = any("模板核对未过" in x for x in p1)
        # 形式负样：恢复模板，在正式产出里加一个超十五字的标题
        (sd / "框架与标题.md").write_text(
            out + "\n## 这是一个超过十五个汉字的超长章节标题带字样\n", encoding="utf-8")
        p2 = mod._stage_precheck(st, sd, "3")
        ok2 = any("标题形式" in x for x in p2)
        # 开关关：旧批不跑预检
        st_off = {**st, "stage_precheck": False}
        p3 = mod._stage_precheck(st_off, sd, "3")
        ok3 = p3 == []
        return (ok0 and ok1 and ok2 and ok3,
                f"正={p0[:1]} 模板={p1[:1]} 扫描={p2[:1]} 关={p3[:1]}")


def _transition_fixture(step: str, precheck: bool = False) -> tuple[Path, Path]:
    """搭一个模型 4.0 的步现场：读迹、研读记录、产出、生成说明、拆分方案齐，供收工转待审查。"""
    root = Path(tempfile.mkdtemp(prefix=f"m40-tr{step}-")).resolve()
    (root / "入口文件.md").write_text(
        "# 入口文件\n\n| 栏目 | 内容 |\n|---|---|\n"
        "| 预算与范围 | 可用时间：2小时；可验证步数：7；质量上限：良好 |\n"
        "| 质量等级 | 良好 |\n", encoding="utf-8")
    (root / "依据").mkdir()
    (root / "依据" / "规则.md").write_text(
        "".join(f"规则第 {i} 行：必遵要点。\n" for i in range(1, 21)), encoding="utf-8")
    sd = root / step
    sd.mkdir()
    (sd / "路由卡.md").write_text(
        "# 路由卡 3\n\n| 栏目 | 内容 |\n|---|---|\n| 步号 | 3 |\n"
        "| 本步产出将接受独立审查 | 本步产出须通过过程符合性审查与文档质量审查两类独立子代理审查。 |\n",
        encoding="utf-8")
    manifest = {
        "kind": "来源清单", "model_version": "4.0", "profile": "doc-authoring",
        "mode": "base", "guide": {"path": "00-文档编制工具/02-系统需求/00-文档编制作业指南.md",
                                  "fp": "00000000", "section_anchor": ""},
        "confirmed_by": "用户", "confirmed_at": "2026-12-16T09:00:00", "count": 1,
        "steps": [{
            "id": step, "name": "阶段过渡", "stage": "阶段过渡", "action": "测试",
            "outputs": ["内涵一页"], "substeps": [{"id": f"{step}-1", "name": "测试", "outputs": ["内涵一页"]}],
            "required_reading": [{"kind": "规则", "path": "依据/规则.md", "start": 1, "end": 10,
                                  "purpose": "本步判据"}],
            "generation_note": True, "max_rounds": 3, "work_dir": step, "stop": "按等级停点",
        }],
    }
    (root / "执行清单.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    state = {
        "active": True, "batch": "b", "work_item": "b-1", "focus": "b-1",
        "owner": {"session_id": "test", "pid": 0, "started_at": "2026-12-16 09:00"},
        "profile": "doc-authoring", "grade": "良好", "model_version": "4.0",
        "task_root": str(root), "manifest": str(root / "执行清单.json"),
        "current_step": step, "step_dir": str(sd), "work_dir": str(sd),
        "allowed_outputs": [], "exec_hash": "", "phase": "可产出", "review_round": 0,
        "review_plan": "", "snapshot_fp": "", "final_receipts": [], "read_requirements": [],
        "stop_attempts": 0, "passed": False, "issued_at": "2026-12-16 09:00",
        "segment_required": False, "allowed_agent_ids": [], "target_files": [],
        "stage_precheck": precheck,
    }
    (root / "批次状态.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    (root / "取证事件.jsonl").write_text(json.dumps({
        "event": "read", "step": step, "read_id": "r-1a-001", "file": "依据/规则.md",
        "lines": [1, 10], "quote": "规则第 1 行：必遵要点。", "fp": "abcd1234",
        "intent": "读必读依据", "ts": "2026-12-16 10:00"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    (sd / "研读记录.md").write_text(
        "# 研读记录\n\n| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
        "|---|---|---|---|---|---|\n| 规则 | 依据/规则.md | 1-10 | 按判据写 | 内涵一页 | r-1a-001 |\n\n"
        "理解摘要：\n\n| 序号 | 摘要 |\n|---|---|\n| 1 | 必读规则已读全并留读迹。 |\n",
        encoding="utf-8")
    (sd / "内涵一页.md").write_text(
        "# 内涵一页\n\n本步把本阶段要立的要点写到结构层，讲清对象由哪些部分组成、各部分之间怎样相互支撑，"
        "以及为什么这样组织才把目的立住。\n", encoding="utf-8")
    (sd / "生成说明.md").write_text(
        "# 生成说明\n\n## 转换单元声明\n\n| 文档标识 | 转换类型 | 单元数 | 单元表指针 |\n"
        "|---|---|---|---|\n| 测试文档 | 留痕件 | 1 | 本件 |\n\n"
        "| 产出位置 | 依据类别 | 依据来源（文件与行段、模板栏或范例落点） | 落实方式 | 取舍与未落项 | 待确认 |\n"
        "|---|---|---|---|---|---|\n| 内涵一页 | 规则 | 依据/规则.md 行 1-10 | 按必读规则逐条落实 | 无 | 无 |\n",
        encoding="utf-8")
    rows = "\n".join(
        f"| {rid} | {cls} | R1 | 内涵一页.md:1-40 | 本路判据 | 3 | 审查回执/{rid}-R1.md |"
        for rid, cls in (("P1", "过程符合性审查"), ("P2", "过程符合性审查"),
                         ("Q1", "文档质量审查"), ("Q2", "文档质量审查")))
    (sd / "审查拆分方案.md").write_text(
        "# 审查拆分方案\n\n## 转换单元声明\n\n| 文档标识 | 转换类型 | 单元数 | 单元表指针 |\n"
        "|---|---|---|---|\n| 测试文档 | 留痕件 | 1 | 本件 |\n\n"
        "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n"
        "|---|---|---|---|---|---|---|\n" + rows + "\n\n"
        "覆盖清单：\n\n| 产出件或章节 | 覆盖路次 |\n|---|---|\n| 内涵一页 | P1、P2、Q1、Q2 |\n",
        encoding="utf-8")
    return root, sd


def case_stop_transition_steps345_v4() -> tuple[bool, str]:
    """17 步 3、4、5 的可产出到待审查：收工检查正常推进，预检开时未过被拦。"""
    payload = {"cwd": "", "session_id": "test", "hook_event_name": "Stop"}
    details = []
    ok = True
    for step in ("3", "4", "5"):
        root, sd = _transition_fixture(step, precheck=False)
        try:
            r = run([HOOK03], input=json.dumps({**payload, "cwd": str(root)}),
                    cwd=str(root))
            st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
            one = (r.returncode == 2 and st.get("phase") == "待审查"
                   and st.get("review_round") == 1 and "下一路审查调用" in (r.stderr or "")
                   and "同批待起审查 4 路" in (r.stderr or "")
                   and "路次 P1" in (r.stderr or "") and "路次 Q2" in (r.stderr or ""))
            # 四路均已起子代理待回执时，收工检查放行本轮，不重复催派也不锁死回合
            led = root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl"
            led.parent.mkdir(parents=True, exist_ok=True)
            led.write_text("".join(json.dumps({
                "event": "start", "route": rt, "round": 1, "mode": "单件",
                "task_root": str(root), "agent_id": f"a-{rt}", "ts": "2026-12-22 10:00:00"},
                ensure_ascii=False) + "\n" for rt in ("P1", "P2", "Q1", "Q2")),
                encoding="utf-8")
            r_in = run([HOOK03], input=json.dumps({**payload, "cwd": str(root)}),
                       cwd=str(root))
            two = (r_in.returncode == 0 and "后台运行" in (r_in.stderr or "")
                   and "P1" in (r_in.stderr or ""))
            ok = ok and one and two
            details.append(f"{step}:{r.returncode}/{st.get('phase')}/{r_in.returncode}")
        finally:
            shutil.rmtree(root, ignore_errors=True)
    root, sd = _transition_fixture("3", precheck=True)
    try:
        r = run([HOOK03], input=json.dumps({**payload, "cwd": str(root)}),
                cwd=str(root))
        ok2 = r.returncode == 2 and "阶段机械预检未过" in (r.stderr or "")
        details.append(f"预检:{r.returncode}/{'hit' if ok2 else (r.stderr or '')[:60]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return ok and ok2, "; ".join(details)


def case_template_skeleton_v4() -> tuple[bool, str]:
    """18 模板骨架：按登记表头铺骨架，模板核对全过；无 --force 不覆盖已有件。"""
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-skel-") as td:
        sd = Path(td) / "3"
        r0 = run([cmd, "模板骨架", sd, "--step", "3", "--profile", "doc-authoring"])
        names = sorted(p.name for p in sd.glob("*.md")) if sd.is_dir() else []
        ok0 = (r0.returncode == 0 and names == sorted(["研读记录.md", "生成说明.md", "审查拆分方案.md", "框架与标题.md"]))
        r1 = run([cmd, "模板核对", sd, "--profile", "doc-authoring", "--mode", "strict",
                  "--only", "D-5-1,D-5-2,D-5-5,D-5-8"])
        ok1 = r1.returncode == 0 and "PASS 4" in (r1.stdout or "")
        (sd / "生成说明.md").write_text("作者手写内容。\n", encoding="utf-8")
        r2 = run([cmd, "模板骨架", sd, "--step", "3", "--profile", "doc-authoring"])
        kept = (sd / "生成说明.md").read_text(encoding="utf-8") == "作者手写内容。\n"
        ok2 = r2.returncode == 0 and kept and "无可写骨架" in (r2.stdout or "")
        return ok0 and ok1 and ok2, f"0={r0.returncode}/{names} 1={r1.returncode} 2={ok2}"


def _reuse_fixture() -> tuple[Path, Path]:
    root = Path(tempfile.mkdtemp(prefix="m40-reuse-")).resolve()
    (root / "依据").mkdir()
    src = root / "依据" / "规则.md"
    src.write_text("".join(f"规则第 {i} 行：必遵要点。\n" for i in range(1, 21)), encoding="utf-8")
    sd = root / "2"
    sd.mkdir()
    (sd / "路由卡.md").write_text(
        "# 路由卡 2\n\n| 栏目 | 内容 |\n|---|---|\n| 步号 | 2 |\n"
        "| 发卡时间 | 2026-12-16 09:00 |\n", encoding="utf-8")
    manifest = {
        "kind": "来源清单", "model_version": "4.0", "profile": "doc-authoring",
        "mode": "base", "confirmed_by": "用户", "confirmed_at": "2026-12-16T09:00:00",
        "count": 1, "steps": [{
            "id": "2", "name": "原料选取", "stage": "原料选取", "action": "测试",
            "outputs": ["原料与承重句"], "required_reading": [
                {"kind": "规则", "path": "依据/规则.md", "start": 1, "end": 10, "purpose": "本步判据"}],
            "generation_note": True, "work_dir": "2",
        }],
    }
    mp = root / "执行清单.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    state = {"task_root": str(root), "step_dir": str(sd), "current_step": "2",
             "issued_at": "2026-12-16 09:00", "manifest": str(mp),
             "model_version": "4.0", "profile": "doc-authoring"}
    return root, state


def case_read_reuse_v4() -> tuple[bool, str]:
    """19 读据跨阶段复用：同文件同指纹可沿用上一步 read_id；源文件改指纹即失效。"""
    root, state = _reuse_fixture()
    try:
        src = root / "依据" / "规则.md"
        fp = sha8(src)
        sd = Path(state["step_dir"])
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "read", "step": "1", "read_id": "r-old-001", "file": "依据/规则.md",
            "lines": [1, 10], "quote": "规则第 1 行：必遵要点。", "fp": fp,
            "intent": "读必读依据", "ts": "2026-12-16 08:30", "session": "s1",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        (sd / "研读记录.md").write_text(
            "# 研读记录\n\n| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
            "|---|---|---|---|---|---|\n| 规则 | 依据/规则.md | 1-10 | 照规则写 | 本步产出 | r-old-001 |\n\n"
            "理解摘要：\n\n| 序号 | 摘要 |\n|---|---|\n| 1 | 已读。 |\n", encoding="utf-8")
        res0 = 模型30.check_read_gate(state)
        ok0 = bool(res0.get("ok")) and "r-old-001" in (res0.get("read_ids") or [])
        src.write_text(src.read_text(encoding="utf-8") + "改过一行。\n", encoding="utf-8")
        res1 = 模型30.check_read_gate(state)
        ok1 = not res1.get("ok")
        fp2 = sha8(src)
        with open(root / "取证事件.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "event": "read", "step": "2", "read_id": "r-new-002",
                "file": "依据/规则.md", "lines": [1, 10],
                "quote": "规则第 1 行：必遵要点。", "fp": fp2,
                "intent": "读必读依据", "ts": "2026-12-16 10:00", "session": "s2",
            }, ensure_ascii=False) + "\n")
        note = (sd / "研读记录.md").read_text(encoding="utf-8").replace(
            "| r-old-001 |", "| r-new-002 |")
        (sd / "研读记录.md").write_text(note, encoding="utf-8")
        res2 = 模型30.check_read_gate(state)
        ok2 = bool(res2.get("ok"))
        return ok0 and ok1 and ok2, f"0={ok0} 1={ok1} 2={ok2} missing={(res1.get('missing') or [None])[0]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_shared_snapshot_v4() -> tuple[bool, str]:
    """20 读据快照共享：取引句写任务根共用快照，五查快照回溯能按指纹找到。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("m04_snap", str(TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "04-五查总跑引擎.py"))
    m04 = _iu.module_from_spec(spec)
    spec.loader.exec_module(m04)
    root = Path(tempfile.mkdtemp(prefix="m40-snap-")).resolve()
    try:
        (root / "入口文件.md").write_text("# 入口文件\n", encoding="utf-8")
        (root / "依据").mkdir()
        src = root / "依据" / "规则.md"
        src.write_text("".join(f"规则第 {i} 行：必遵要点。\n" for i in range(1, 21)), encoding="utf-8")
        sd = root / "1"
        sd.mkdir()
        cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
        r = run([cmd, "取引句", "--task-root", root, "--step", "1",
                 "--file", "依据/规则.md", "--lines", "1-10", "--for", "读必读依据"])
        fp = sha8(src)
        shared = root / "读据快照"
        files = sorted(shared.glob(f"*{fp}*.md")) if shared.is_dir() else []
        step_snap = sd / "读据快照"
        ok0 = r.returncode == 0 and bool(files) and not step_snap.exists()
        found = m04.snapshot_for(src, fp, sd)
        ok1 = found is not None and sha8(found).lower() == fp.lower()
        return ok0 and ok1, f"rc={r.returncode} shared={len(files)} found={bool(found)}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_prefill_review_plan_v4() -> tuple[bool, str]:
    """21 审查拆分方案预填：按阶段视图预填规则复核路与覆盖清单，拆分校验通过。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("tpl_skel", str(TOOL / "10-运行程序" / "02-脚本底座" / "模板骨架.py"))
    ts = _iu.module_from_spec(spec)
    spec.loader.exec_module(ts)
    with tempfile.TemporaryDirectory(prefix="m40-plan-") as td:
        root = Path(td)
        sd = root / "3"
        sd.mkdir()
        mp = root / "执行清单.json"
        manifest = {"model_version": "4.0", "steps": [{"id": "3", "outputs": ["框架与标题"]}]}
        mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        state = {"current_step": "3", "step_dir": str(sd), "task_root": str(root),
                 "profile": "doc-authoring", "model_version": "4.0", "grade": "优秀",
                 "quality_policy_version": 模型30.POLICY_VERSION, "manifest": str(mp), "rule_views": True}
        ts.write_stage_skeletons(sd, "3", None, state=state, manifest=manifest)
        txt = (sd / "审查拆分方案.md").read_text(encoding="utf-8")
        ok0 = ("| C1 | 规则复核 |" in txt and "01-R1a；" in txt
               and "| C11 | 规则复核 |" in txt and "03-R1c；" in txt
               and "| 框架与标题 | C1、C2、C3、C4、C5、C9、C10、C11 |" in txt)
        errs = 模型30.validate_review_plan(state, manifest=manifest)
        ok1 = errs == []
        return ok0 and ok1, f"prefill={ok0} errs={errs[:2]}"
    return False, "unexpected"


def case_mechanical_render_v4() -> tuple[bool, str]:
    """22 机械列工具渲染：生成说明预填产出位置，读据行按研读记录格式出三列。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("tpl_skel2", str(TOOL / "10-运行程序" / "02-脚本底座" / "模板骨架.py"))
    ts = _iu.module_from_spec(spec)
    spec.loader.exec_module(ts)
    with tempfile.TemporaryDirectory(prefix="m40-render-") as td:
        root = Path(td)
        sd = root / "1"
        sd.mkdir()
        manifest = {"model_version": "4.0", "steps": [{
            "id": "1", "outputs": ["题旨与依据·题旨链的内涵与道理表", "题旨与依据·术语清单节"]}]}
        state = {"current_step": "1", "step_dir": str(sd), "task_root": str(root),
                 "profile": "doc-authoring", "model_version": "4.0", "grade": "良好",
                 "quality_policy_version": 模型30.POLICY_VERSION, "rule_views": True}
        ts.write_stage_skeletons(sd, "1", None, state=state, manifest=manifest)
        gen = (sd / "生成说明.md").read_text(encoding="utf-8")
        ok0 = ("| 题旨与依据·题旨链的内涵与道理表 |  |  |  |  |  |" in gen
               and "| 题旨与依据·术语清单节 |  |  |  |  |  |" in gen)
        (root / "入口文件.md").write_text("# 入口文件\n", encoding="utf-8")
        (root / "依据").mkdir()
        src = root / "依据" / "规则.md"
        src.write_text("".join(f"规则第 {i} 行：必遵要点。\n" for i in range(1, 21)), encoding="utf-8")
        fp = sha8(src)
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "read", "step": "1", "read_id": "r-render-001", "file": "依据/规则.md",
            "lines": [1, 10], "quote": "规则第 1 行：必遵要点。", "fp": fp,
            "intent": "读必读依据", "ts": "2026-12-16 10:00", "session": "s1",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "03-取证发布.py"
        r = run([cmd, "读据行", "--task-root", root, "--read-id", "r-render-001",
                 "--format", "研读记录"])
        out = r.stdout or ""
        ok1 = (r.returncode == 0 and "| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |" in out
               and "|  | 依据/规则.md | 1-10 |  |  | r-render-001 |" in out)
        return ok0 and ok1, f"gen={ok0} 读据行={ok1} out={out[:80]}"


def case_hege_scope_v4() -> tuple[bool, str]:
    """23 合格级纳入：发卡写骨架不写拆分方案；预检对合格不收 D-5-5，坏模板被拦。"""
    import importlib.util as _iu
    ts_spec = _iu.spec_from_file_location("tpl_skel3", str(TOOL / "10-运行程序" / "02-脚本底座" / "模板骨架.py"))
    ts = _iu.module_from_spec(ts_spec)
    ts_spec.loader.exec_module(ts)
    hk_spec = _iu.spec_from_file_location("hook03_hg", str(HOOK03))
    hk = _iu.module_from_spec(hk_spec)
    hk_spec.loader.exec_module(hk)
    with tempfile.TemporaryDirectory(prefix="m40-hg-") as td:
        root = Path(td)
        sd = root / "1"
        sd.mkdir()
        state = {"current_step": "1", "step_dir": str(sd), "task_root": str(root),
                 "profile": "doc-authoring", "model_version": "4.0", "grade": "合格",
                 "quality_policy_version": 模型30.POLICY_VERSION, "stage_precheck": True}
        manifest = {"steps": [{"id": "1", "outputs": ["题旨与依据"]}]}
        ts.write_stage_skeletons(sd, "1", None, state=state, manifest=manifest)
        names = sorted(p.name for p in sd.glob("*.md"))
        ok0 = ("审查拆分方案.md" not in names and "生成说明.md" in names
               and "题旨与依据.md" in names and "研读记录.md" in names)
        p0 = hk._stage_precheck(state, sd, "1")
        ok1 = p0 == []
        bad = (sd / "题旨与依据.md").read_text(encoding="utf-8").replace(
            "| 内涵项目名称 | 填写内容 | 依据条款 |", "| 项目名称 | 填写内容 | 依据 |", 1)
        (sd / "题旨与依据.md").write_text(bad, encoding="utf-8")
        p1 = hk._stage_precheck(state, sd, "1")
        ok2 = any("模板核对未过" in x for x in p1)
        return ok0 and ok1 and ok2, f"names={names} 正={p0[:1]} 负={p1[:1]}"


def case_entry_render_v4() -> tuple[bool, str]:
    """24 入口工具渲染块：按状态与进度渲染产出登记，重复刷新原位替换不重复追加。"""
    with tempfile.TemporaryDirectory(prefix="m40-entry-") as td:
        root = Path(td)
        (root / "10-入口").mkdir()
        entry = root / "10-入口" / "00-入口文件.md"
        entry.write_text("# 入口文件\n\n作者写说明。\n", encoding="utf-8")
        sd = root / "1"
        sd.mkdir()
        (sd / "题旨与依据.md").write_text("# 题旨与依据\n\n正文内容。\n", encoding="utf-8")
        (root / "执行清单.json").write_text(json.dumps({
            "steps": [{"id": "1", "name": "目的确立"}]}, ensure_ascii=False), encoding="utf-8")
        (root / "步骤进度.json").write_text(json.dumps({"steps": {
            "1": {"status": "passed", "step_dir": str(sd)}}}, ensure_ascii=False), encoding="utf-8")
        state = {"batch": "b1", "work_item": "b1-1", "current_step": "1",
                 "phase": "已通过", "manifest": str(root / "执行清单.json"),
                 "model_version": "4.0", "stage_precheck": True}
        (root / "批次状态.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py"
        r1 = run([cmd, "刷新入口", "--task-root", root])
        txt1 = entry.read_text(encoding="utf-8")
        fp = sha8(sd / "题旨与依据.md")
        ok0 = (r1.returncode == 0 and "入口工具渲染" in txt1
               and "| 1 | 题旨与依据.md | 1/题旨与依据.md | " + fp + " |" in txt1
               and "当前状态 | 已通过" in txt1 and "1 目的确立" in txt1)
        sd2 = root / "2"
        sd2.mkdir()
        (sd2 / "原料与承重句.md").write_text("# 原料与承重句\n\n正文内容。\n", encoding="utf-8")
        (root / "步骤进度.json").write_text(json.dumps({"steps": {
            "1": {"status": "passed", "step_dir": str(sd)},
            "2": {"status": "passed", "step_dir": str(sd2)}}}, ensure_ascii=False), encoding="utf-8")
        r2 = run([cmd, "刷新入口", "--task-root", root])
        txt2 = entry.read_text(encoding="utf-8")
        ok1 = (r2.returncode == 0 and txt2.count("<!-- 入口工具渲染开始") == 1
               and "| 2 | 原料与承重句.md | 2/原料与承重句.md |" in txt2
               and "作者写说明" in txt2)
        return ok0 and ok1, f"1={ok0} 2={ok1} rc={r1.returncode}/{r2.returncode}"


def case_table_structure_v4() -> tuple[bool, str]:
    """25 第二关表结构核对：预检按规格跑，正样过，判定理由留空被拦。"""
    import importlib.util as _iu
    ts_spec = _iu.spec_from_file_location("tpl_skel4", str(TOOL / "10-运行程序" / "02-脚本底座" / "模板骨架.py"))
    ts = _iu.module_from_spec(ts_spec)
    ts_spec.loader.exec_module(ts)
    hk_spec = _iu.spec_from_file_location("hook03_ts", str(HOOK03))
    hk = _iu.module_from_spec(hk_spec)
    hk_spec.loader.exec_module(hk)
    valid = """# 原料与承重句

## 转换单元声明

| 文档标识 | 转换类型 | 单元数 | 单元表指针 |
|---|---|---|---|
| 测试 | 留痕件 | 1 | 本件 |

## 点检表

| 项目编号 | 材料名称 | 文件版本 | 文件路径 | 判定档次 | 判定理由 | 使用用途 |
|---|---|---|---|---|---|---|
| P-01 | 甲 | v1 | 甲.md | 底本或权威文本 | 正本 | 底本 |

## 料单与回查

| 项目编号 | 原料名称 | 文件版本 | 材料位置 | 文档用法 |
|---|---|---|---|---|
| L-01 | 甲 | v1 | 甲.md | 引用 |

| 项目编号 | 回查项目 | 料单位置 | 第一关出处 | 核对结果 | 处置办法 |
|---|---|---|---|---|---|
| R-01 | 缺口 | L-01 | 题旨行 1 | 核过 | 不改 |
| R-02 | 边界 | L-01 | 题旨行 2 | 核过 | 不改 |
| R-03 | 不可替代 | L-01 | 题旨行 3 | 核过 | 不改 |

## 承重句表

| 项目编号 | 权威条款 | 落点节次 | 拟写句子 | 定稿句子 |
|---|---|---|---|---|
| S-01 | 甲 v1 §1 | 第 1 节 | 甲句 | 拟 |
"""
    with tempfile.TemporaryDirectory(prefix="m40-ts-") as td:
        root = Path(td)
        sd = root / "2"
        sd.mkdir()
        state = {"current_step": "2", "step_dir": str(sd), "task_root": str(root),
                 "profile": "doc-authoring", "model_version": "4.0", "grade": "良好",
                 "quality_policy_version": 模型30.POLICY_VERSION, "stage_precheck": True, "rule_views": True}
        manifest = {"steps": [{"id": "2", "outputs": ["原料与承重句·点检表", "原料与承重句·承重句表"]}]}
        ts.write_stage_skeletons(sd, "2", None, state=state, manifest=manifest)
        (sd / "原料与承重句.md").write_text(valid, encoding="utf-8")
        p0 = hk._stage_precheck(state, sd, "2")
        ok0 = p0 == []
        bad = valid.replace("| 底本或权威文本 | 正本 | 底本 |", "| 底本或权威文本 |  | 底本 |", 1)
        (sd / "原料与承重句.md").write_text(bad, encoding="utf-8")
        p1 = hk._stage_precheck(state, sd, "2")
        ok1 = any("表结构核对未过" in x for x in p1)
        return ok0 and ok1, f"正={p0[:1]} 负={p1[:1]}"


def case_spot_check_v4() -> tuple[bool, str]:
    """28 抽点三段：三类声称各抽一处出单，缺类被拒。"""
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    with tempfile.TemporaryDirectory(prefix="m40-spot-") as td:
        root = Path(td)
        claims = root / "claims.json"
        claims.write_text(json.dumps({
            "findings": [{"location": "a.md:1", "claim": "此处发现一处错误", "source": "C1"}],
            "bodies": [{"location": "a.md:2", "claim": "本段无问题"}],
            "readings": [{"location": "b.md:3", "claim": "读数为 12", "source": "cmd"}],
        }, ensure_ascii=False), encoding="utf-8")
        out = root / "抽点单.md"
        r = run([tool, "抽检", "抽点", "--claims", claims, "--out", out, "--seed", "s1"])
        text = out.read_text(encoding="utf-8") if out.is_file() else ""
        ok1 = (r.returncode == 0 and "| 1 | 发现 |" in text and "| 2 | 正文 |" in text
               and "| 3 | 读数 |" in text and "复现了" in text and "确认人判与签" in text)
        bad = root / "bad.json"
        bad.write_text(json.dumps({"findings": [{"claim": "x"}], "bodies": [{"claim": "y"}]},
                                  ensure_ascii=False), encoding="utf-8")
        r2 = run([tool, "抽检", "抽点", "--claims", bad, "--out", root / "bad.md", "--seed", "s1"])
        return ok1 and r2.returncode == 2, f"正样 {ok1}，缺类 rc={r2.returncode}"


def case_poison_category_v4() -> tuple[bool, str]:
    """29 毒样出题按类别取目录：改动清单只抽 T6 至 T8，非法类别拒。"""
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    with tempfile.TemporaryDirectory(prefix="m40-pcat-") as td:
        root = Path(td)
        clean = root / "D-1-1-clean.md"
        clean.write_text(
            "# 件\n\n| 编号 | 项 | 项 | 改法 | 项 | 项 | 回退判据 | 项 |\n"
            "|---|---|---|---|---|---|---|---|\n"
            "| B-01 | a | b | c | d | e | f | g |\n"
            "| B-02 | a | b | c | d | e | f | g |\n"
            "| B-03 | a | b | c | d | e | f | g |\n", encoding="utf-8")
        key = root / "key.json"
        out = root / "out"
        r = run([tool, "毒样", "出题", "--clean", clean, "--out-dir", out, "--key", key,
                 "--category", "改动清单", "--seed", "s1"])
        ok1 = False
        if r.returncode == 0 and key.is_file():
            d = json.loads(key.read_text(encoding="utf-8"))
            types = {x.get("type") for x in (d.get("defects") or [])}
            ok1 = len(types) == 3 and types <= {"T6_缺块", "T7_改法空", "T8_回退空"}
        r2 = run([tool, "毒样", "出题", "--clean", clean, "--out-dir", out,
                  "--key", key, "--category", "不存在", "--seed", "s1"])
        return ok1 and r2.returncode == 2, f"正样 {ok1}，非法类别 rc={r2.returncode}"


def case_poison_credential_v4() -> tuple[bool, str]:
    """30 模型 4.0 毒样凭证：D-5-3 回执正样过，篡改毒样包被拦。"""
    tool = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    with tempfile.TemporaryDirectory(prefix="m40-pcred-") as td:
        root = Path(td)
        step = root / "3"
        pdir = step / "语义毒样"
        pdir.mkdir(parents=True)
        clean = root / "clean.md"
        clean.write_text(
            "# 稿\n\n苹果，指一种水果。\n\n苹果，可食。\n\n本件共三项：甲、乙、丙。\n\n"
            "| 编号 | 项 | 引句 |\n|---|---|---|\n"
            "| 1 | 甲 | 这是一条足够长的引句用于埋点测试。 |\n", encoding="utf-8")
        key = pdir / "毒样凭证.json"
        rg = run([tool, "毒样", "语义", "--clean", clean, "--out-dir", pdir, "--key", key])
        if rg.returncode != 0 or not key.is_file():
            return False, "语义毒样生成失败"
        rec = step / "C1-R1-审核回执.md"
        rec.write_text(
            "# 审核回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            "| 类别 | 过程质量审核 |\n| 轮次 | R1 |\n| 路次 | C1 |\n"
            "| 被审范围与输入行段 | 正文 1-10 |\n| 被审件指纹 | abcd1234 |\n"
            "| agent_id | reviewer-1 |\n| 审查会话号与父会话号 | s1 / p1 |\n"
            "| 结论 | 合格 |\n| 毒样报出情况 | 三处全报 |\n| 读迹覆盖 | 1-10 |\n\n"
            "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
            "| 01-01 | 查 | 判 | 证据 | 通过 |\n\n"
            "发现清单：\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
            "|---|---|---|---|---|\n| F1 | 建议 | a.md:1 | 问题 | 建议 |\n", encoding="utf-8")
        cmd = [tool, "回执核对", rec, "--task-root", root, "--poison-key", key,
               "--poison-dir", pdir, "--require-poison-key"]
        r1 = run(cmd)
        state = {"step_dir": str(step), "task_root": str(root),
                 "semantic_review_required": True}
        p0 = 模型30.poison_credential_problems(state, rec)
        d = json.loads(key.read_text(encoding="utf-8"))
        pkg = pdir / d["package"]
        pkg.write_text(pkg.read_text(encoding="utf-8") + "改", encoding="utf-8")
        r2 = run(cmd)
        p1 = 模型30.poison_credential_problems(state, rec)
        ok = (r1.returncode == 0 and r2.returncode != 0
              and not p0 and bool(p1))
        return ok, f"正样 rc={r1.returncode}，篡改 rc={r2.returncode}，模型30 {len(p1)} 条"


def case_reading_merge_gate_v4() -> tuple[bool, str]:
    """31 必读并段：同文件重叠、相邻与相差 5 行以内行段并成一段，并段后读迹闸全过。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("m01_dedupe", str(TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "01-清单接入引擎.py"))
    m01 = _iu.module_from_spec(spec)
    spec.loader.exec_module(m01)
    with tempfile.TemporaryDirectory(prefix="m40-merge-") as td:
        root = Path(td)
        (root / "依据").mkdir()
        src = root / "依据" / "规则.md"
        src.write_text("".join(f"规则第 {i} 行。\n" for i in range(1, 31)), encoding="utf-8")
        entries = [
            {"kind": "规则", "path": "依据/规则.md", "start": 1, "end": 5, "purpose": "甲"},
            {"kind": "规则", "path": "依据/规则.md", "start": 4, "end": 8, "purpose": "乙"},
            {"kind": "规则", "path": "依据/规则.md", "start": 13, "end": 16, "purpose": "丙"},
            {"kind": "规则", "path": "依据/规则.md", "start": 25, "end": 28, "purpose": "丁"},
        ]
        merged = m01._dedupe_reading(entries)
        ok0 = (len(merged) == 2 and merged[0]["start"] == 1 and merged[0]["end"] == 16
               and merged[1]["start"] == 25 and merged[1]["end"] == 28)
        fp = sha8(src)
        (root / "取证事件.jsonl").write_text(
            json.dumps({"event": "read", "step": "1", "read_id": "r-m-001",
                        "file": "依据/规则.md", "lines": [1, 16],
                        "quote": "规则第 1 行。", "fp": fp, "intent": "读必读依据",
                        "ts": "2026-12-22 10:00"}, ensure_ascii=False) + "\n" +
            json.dumps({"event": "read", "step": "1", "read_id": "r-m-002",
                        "file": "依据/规则.md", "lines": [25, 28],
                        "quote": "规则第 25 行。", "fp": fp, "intent": "读必读依据",
                        "ts": "2026-12-22 10:01"}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        sd = root / "1"
        sd.mkdir()
        (sd / "研读记录.md").write_text(
            "# 研读记录\n\n| 依据类型 | 文件路径 | 行段 | 必遵要点 | 拟落实位置 | read_id |\n"
            "|---|---|---|---|---|---|\n"
            "| 规则 | 依据/规则.md | 1-16 | 甲 | 产出 | r-m-001 |\n"
            "| 规则 | 依据/规则.md | 25-28 | 丁 | 产出 | r-m-002 |\n\n"
            "理解摘要：\n\n| 序号 | 摘要 |\n|---|---|\n| 1 | 已读。 |\n", encoding="utf-8")
        manifest = {"model_version": "4.0", "steps": [{"id": "1", "required_reading": merged}]}
        mp = root / "执行清单.json"
        mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        state = {"task_root": str(root), "step_dir": str(sd), "current_step": "1",
                 "manifest": str(mp), "model_version": "4.0", "issued_at": "2026-12-22 09:00"}
        res = 模型30.check_read_gate(state)
        ok1 = bool(res.get("ok"))
        return ok0 and ok1, (f"merged={[(x['start'], x['end']) for x in merged]} "
                             f"gate={res.get('ok')} missing={(res.get('missing') or [None])[0]}")


def _stop_issue_fixture() -> tuple[Path, Path]:
    """模型 4.0 已通过、到良好级阶段 1 停点，尚无停点卡与议单的现场。"""
    root = Path(tempfile.mkdtemp(prefix="m40-stopissue-")).resolve()
    sd = root / "1"
    sd.mkdir()
    (sd / "内涵一页.md").write_text("# 内涵一页\n\n正文。\n", encoding="utf-8")
    manifest = {"model_version": "4.0", "steps": [
        {"id": "1", "name": "目的确立", "outputs": ["内涵一页"], "work_dir": "1"},
        {"id": "2", "name": "原料选取", "outputs": ["原料与承重句"], "work_dir": "2"}]}
    mp = root / "执行清单.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    st = {"active": True, "batch": "B", "model_version": "4.0",
          "quality_policy_version": 模型30.POLICY_VERSION, "grade": "良好",
          "current_step": "1", "step_dir": str(sd), "task_root": str(root),
          "manifest": str(mp), "phase": "已通过", "passed": True, "work_item": "W-1",
          "issued_at": "2026-12-22 09:00"}
    (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "步骤进度.json").write_text(
        json.dumps({"steps": {"1": {"status": "passed"}}}, ensure_ascii=False), encoding="utf-8")
    return root, sd


def case_stop_no_agenda_no_card_v4() -> tuple[bool, str]:
    """32 停点先交议单：议单缺件时不写停点卡、不置停点状态，提示先写议单再发卡。"""
    root, sd = _stop_issue_fixture()
    try:
        r = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        ok = (r.returncode == 2 and not (sd / "停点卡.md").exists()
              and not st.get("stop_state") and not st.get("stop_waiting")
              and not st.get("card_kind")
              and "停点议单.md" in (r.stdout or "")
              and "批次管理 发卡" in (r.stdout or ""))
        return ok, (f"rc={r.returncode} card={(sd / '停点卡.md').exists()} "
                    f"state={st.get('stop_state')} out={(r.stdout or '')[:120]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_stop_agenda_then_card_v4() -> tuple[bool, str]:
    """33 写议单后发卡：发卡在已通过、到停点且无卡时首出停点卡，状态记待答复。"""
    root, sd = _stop_issue_fixture()
    try:
        (sd / "停点议单.md").write_text(AGENDA_NO, encoding="utf-8")
        r = _run_batch("发卡", "--task-root", root, "--batch", "B", "--work-item", "W-1")
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        card = (sd / "停点卡.md").read_text(encoding="utf-8") if (sd / "停点卡.md").is_file() else ""
        ok = (r.returncode == 0 and bool(card) and "| 议单指针 |" in card
              and "| 议项数 | 0（无待议） |" in card
              and st.get("stop_state") == "待答复" and st.get("stop_round") == 1
              and st.get("stop_waiting") is True and st.get("card_kind") == "停点卡")
        return ok, (f"rc={r.returncode} card={bool(card)} state={st.get('stop_state')} "
                    f"out={(r.stdout or '')[:100]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _jsonl_append(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _narrow_receipt_text(receipt_class: str, route: str, round_txt: int, fp: str,
                         agent: str, *, conclusion: str = "合格",
                         items: list[tuple[str, str]] | None = None) -> str:
    rows = "".join(
        f"| {key} | 必改项 {key} 是否改到位 | 原审查回执 | 内涵一页.md 行 3 | {res} |\n"
        for key, res in (items or []))
    return (
        "# 审查回执\n\n| 栏目 | 内容 |\n|---|---|\n"
        f"| 类别 | {receipt_class} |\n| 轮次 | R{round_txt} |\n| 路次 | {route} |\n"
        "| 被审范围与输入行段 | 内涵一页.md:1-40 |\n"
        f"| 被审件指纹 | {fp} |\n| agent_id | {agent} |\n"
        "| 审查会话号与父会话号 | child-1 / parent-1 |\n"
        f"| 结论 | {conclusion} |\n| 毒样报出情况 | 无 |\n| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
        "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
        + rows
        + "\n发现清单：\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
          "|---|---|---|---|---|\n| 无 | 建议 | — | 无 | — |\n")


def _final_f1_receipt_text(fp: str, agent: str) -> str:
    return (
        "# 审查回执\n\n| 栏目 | 内容 |\n|---|---|\n"
        "| 类别 | 文档质量审核 |\n| 轮次 | R1 |\n| 路次 | F1 |\n"
        "| 被审范围与输入行段 | out.md:1-10 |\n"
        f"| 被审件指纹 | {fp} |\n| agent_id | {agent} |\n"
        "| 审查会话号与父会话号 | child-1 / parent-1 |\n"
        "| 结论 | 合格 |\n| 毒样报出情况 | 无 |\n| 读迹覆盖 | out.md 1-10 |\n\n"
        "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
        "| 质量01 | 质量维度 | 判据 | 正文 | 通过 |\n"
        "\n发现清单：\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
        "|---|---|---|---|---|\n| F1 | 必改 | 行 3 | 缺一处 | 补齐 |\n")


def _narrow_fixture(step: str = "5") -> tuple[Path, Path]:
    root, sd = _transition_fixture(step, precheck=False)
    ep = root / "入口文件.md"
    ep.write_text(ep.read_text(encoding="utf-8").replace("| 质量等级 | 良好 |", "| 质量等级 | 优秀 |"),
                  encoding="utf-8")
    (sd / "路由卡.md").write_text(
        f"# 路由卡 {step}\n\n| 栏目 | 内容 |\n|---|---|\n| 步号 | {step} |\n"
        "| 本阶段产出将接受基于语义的规则复核 | 本阶段末由主笔运行脚本做基于脚本的规则复核一轮并记读数，"
        "不起独立子代理；第七阶段末将做文档质量审核一轮（过程末审核/F1-R1-审核回执.md）；"
        "未闭合不得进最终交付确认或收口。 |\n", encoding="utf-8")
    st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
    st.update({
        "phase": "待复核", "review_round": 1, "recheck_round": 1,
        "quality_policy_version": 模型30.POLICY_VERSION, "grade": "优秀",
        "final_review_phase": "未开始", "nonce": "n1", "issued_at": "2026-12-23 09:00",
        "card_invalid": False,
        "rework_items": [{"route": "C1", "finding_id": "F1", "problem": "缺一处"}],
    })
    st["snapshot_fp"] = 模型30.compute_snapshot_fp(st)
    (root / "批次状态.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return root, sd


def _add_narrow_evidence(root: Path, sd: Path, receipt: Path, route: str, round_no: int,
                         agent: str, fp: str) -> None:
    _jsonl_append(root / "审查台账.jsonl", [{
        "event": "review", "batch": "b", "step": sd.name, "class": "必改复核",
        "route": route, "round": round_no, "receipt": str(receipt),
        "receipt_fp": fp, "agent_id": agent, "conclusion": "合格", "must_fix": 0,
    }])
    _jsonl_append(root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl", [{
        "event": "done", "mode": "单件", "route": route, "review_class": "必改复核",
        "round": round_no, "task_root": str(root), "receipt": str(receipt),
        "receipt_fp": fp, "agent_id": agent, "conclusion": "合格", "must_fix": 0,
    }])


def case_narrow_recheck_v4() -> tuple[bool, str]:
    """34 必改未复核不过步：待复核缺 R2 回执被拦，复核已清零后过步。"""
    root, sd = _narrow_fixture("5")
    payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
    try:
        r1 = run([HOOK03], input=json.dumps(payload), cwd=str(root))
        st1 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        blocked = (r1.returncode == 2 and not st1.get("passed")
                   and st1.get("phase") == "待复核"
                   and "待必改复核未闭合" in (r1.stderr or ""))
        snap = st1.get("snapshot_fp") or ""
        rec = sd / "审查回执" / "C1-R2-复核回执.md"
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(_narrow_receipt_text("必改复核", "C1", 1, snap, "a-r2",
                                            items=[("C1-F1", "已清零")]), encoding="utf-8")
        _add_narrow_evidence(root, sd, rec, "C1", 1, "a-r2", sha8(rec))
        r2 = run([HOOK03], input=json.dumps(payload), cwd=str(root))
        st2 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        progressed = bool(st2.get("passed")) and st2.get("phase") == "已通过"
        return blocked and progressed, f"r1={r1.returncode}/{st1.get('phase')} r2={r2.returncode}/{st2.get('phase')}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_reader_gap_gate_v4() -> tuple[bool, str]:
    """35 读者缺口无授权不过步：缺真读者且无授权被拦，登记豁免授权后过步。"""
    root, sd = _narrow_fixture("3")
    payload = {"cwd": str(root), "session_id": "test", "hook_event_name": "Stop"}
    try:
        snap = 模型30.compute_snapshot_fp(json.loads(
            (root / "批次状态.json").read_text(encoding="utf-8")))
        rec = sd / "审查回执" / "C1-R2-复核回执.md"
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(_narrow_receipt_text("必改复核", "C1", 1, snap, "a-r2",
                                            items=[("C1-F1", "已清零")]), encoding="utf-8")
        _add_narrow_evidence(root, sd, rec, "C1", 1, "a-r2", sha8(rec))
        r1 = run([HOOK03], input=json.dumps(payload), cwd=str(root))
        st1 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        blocked = (r1.returncode == 2 and not st1.get("passed")
                   and "读者试读缺真读者" in (r1.stderr or ""))
        rc = run([TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py",
                  "确认", "--task-root", str(root), "--step-dir", str(sd),
                  "--confirmer", "用户", "--kind", "reader_gap", "--answer", "同意",
                  "--artifact", "路由卡.md", "--note", "读者缺口授权"])
        r2 = run([HOOK03], input=json.dumps(payload), cwd=str(root))
        st2 = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        passed = bool(st2.get("passed")) and st2.get("phase") == "已通过"
        return (blocked and rc.returncode == 0 and passed,
                f"blocked={blocked} confirm={rc.returncode} passed={passed}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_final_recheck_fingerprint_v4() -> tuple[bool, str]:
    """36 过程末审核必改：缺 R2 复核不闭合，已清零闭合，复核后改稿指纹不符不闭合。"""
    root = Path(tempfile.mkdtemp(prefix="m40-f1r-")).resolve()
    try:
        (root / "过程末审核").mkdir()
        doc = root / "out.md"
        doc.write_text("v1 正文\n", encoding="utf-8")
        fp1 = sha8(doc)
        state = {
            "active": True, "batch": "b", "work_item": "b-1", "focus": "b-1",
            "owner": {"session_id": "test", "pid": 0, "started_at": "2026-12-23 09:00"},
            "model_version": "4.0", "quality_policy_version": 模型30.POLICY_VERSION,
            "grade": "良好", "task_root": str(root), "step_dir": str(root),
            "current_step": "6", "allowed_outputs": [str(doc)],
            "phase": "已通过", "final_review_phase": "过程末待修改",
            "final_review_round": 1, "final_recheck_round": 1, "review_round": 1,
            "manifest": "", "issued_at": "2026-12-23 09:00", "nonce": "n1",
            "card_invalid": False,
        }
        rp = 模型30.final_review_receipt_path(state)
        rp.write_text(_final_f1_receipt_text(fp1, "a-f1"), encoding="utf-8")
        _jsonl_append(root / "审查台账.jsonl", [{
            "event": "review", "batch": "b", "step": "过程末", "class": "文档质量审查",
            "route": "F1", "round": 1, "receipt": str(rp), "receipt_fp": sha8(rp),
            "agent_id": "a-f1", "conclusion": "合格", "must_fix": 1,
        }])
        _jsonl_append(root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl", [{
            "event": "done", "mode": "单件", "route": "F1", "review_class": "文档质量审查",
            "round": 1, "task_root": str(root), "receipt": str(rp),
            "receipt_fp": sha8(rp), "agent_id": "a-f1", "conclusion": "合格", "must_fix": 1,
        }])
        _jsonl_append(root / "取证事件.jsonl", [{
            "event": "final_review_receipt", "file": "过程末审核/F1-R1-审核回执.md",
            "fp": sha8(rp), "step": "过程末", "agent_id": "a-f1",
        }])
        doc.write_text("v2 正文\n", encoding="utf-8")
        fp2 = sha8(doc)
        dp = 模型30.final_review_disposition_path(state)
        dp.write_text(
            "# 过程末修改处置表\n\n| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n"
            "|---|---|---|---|---|\n| F1-F1 | F1 | 缺一处 | 补齐并复算 | 行 3 |\n\n"
            f"指纹 {fp1} -> {fp2}\n", encoding="utf-8")
        _jsonl_append(root / "取证事件.jsonl", [{
            "event": "write", "file": "过程末审核/过程末修改处置表.md",
            "fp": sha8(dp), "step": "过程末",
        }])
        c0 = 模型30.final_review_closure(state)["closed"]
        rec = 模型30.narrow_receipt_path(state, "F1", 1, final=True)
        rec.write_text(_narrow_receipt_text("必改复核", "F1", 1, fp2, "a-f1-r2",
                                            items=[("F1-F1", "已清零")]), encoding="utf-8")
        _jsonl_append(root / "审查台账.jsonl", [{
            "event": "review", "batch": "b", "step": "过程末", "class": "必改复核",
            "route": "F1", "round": 1, "receipt": str(rec), "receipt_fp": sha8(rec),
            "agent_id": "a-f1-r2", "conclusion": "合格", "must_fix": 0,
        }])
        _jsonl_append(root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl", [{
            "event": "done", "mode": "单件", "route": "F1", "review_class": "必改复核",
            "round": 1, "task_root": str(root), "receipt": str(rec),
            "receipt_fp": sha8(rec), "agent_id": "a-f1-r2", "conclusion": "合格", "must_fix": 0,
        }])
        c1 = 模型30.final_review_closure(state)["closed"]
        doc.write_text("v3 正文改动\n", encoding="utf-8")
        res2 = 模型30.final_review_closure(state)
        c2 = res2["closed"]
        return (not c0) and c1 and (not c2), f"缺复核={c0} 闭合={c1} 改稿后={c2} {res2.get('problems', [])[:1]}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_precheck_expanded_v4() -> tuple[bool, str]:
    """37 阶段预检扩充：模板骨架新扫描正样过，列名超长与元信息并段负样被拦。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("hook03_px", str(HOOK03))
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    st = {"model_version": "4.0", "profile": "doc-authoring",
          "stage_precheck": True, "current_step": "1"}
    with tempfile.TemporaryDirectory(prefix="m40-pre2-") as td:
        sd = Path(td) / "1"
        sd.mkdir()
        (sd / "研读记录.md").write_text(_template_skeleton("D-5-1"), encoding="utf-8")
        (sd / "生成说明.md").write_text(_template_skeleton("D-5-2"), encoding="utf-8")
        (sd / "审查拆分方案.md").write_text(_template_skeleton("D-5-5"), encoding="utf-8")
        out = _template_skeleton("D-5-6")
        (sd / "题旨与依据.md").write_text(out, encoding="utf-8")
        p0 = mod._stage_precheck(st, sd, "1")
        ok0 = p0 == []
        bad_col = out + "\n| 这一栏名字特别长不合格 | 测试 |\n|---|---|\n| 值 | 值 |\n"
        (sd / "题旨与依据.md").write_text(bad_col, encoding="utf-8")
        p1 = mod._stage_precheck(st, sd, "1")
        ok1 = any("列名形式" in x for x in p1)
        bad_meta = out.replace("# 题旨与依据\n\n", "# 题旨与依据\n\n> 第一段说明文字。\n> 第二段说明文字。\n\n", 1)
        (sd / "题旨与依据.md").write_text(bad_meta, encoding="utf-8")
        p2 = mod._stage_precheck(st, sd, "1")
        ok2 = any("元信息形式" in x for x in p2)
        return ok0 and ok1 and ok2, f"正={p0[:1]} 列名={p1[:1]} 元信息={p2[:1]}"


def case_single_char_gate_v4() -> tuple[bool, str]:
    """38 单字候选处置门：候选逐处有处置则过，缺处置或未填处置被拦并报覆盖率。"""
    with tempfile.TemporaryDirectory(prefix="m40-dz-") as td:
        d = Path(td)
        doc = d / "正文.md"
        doc.write_text("本报告列出鞋与脚。\n", encoding="utf-8")
        tbl = d / "定稿与逐段处理表.md"
        head = ("| 项目编号 | 行号 | 候选字词 | 原句文字 | 词素判定 | 处置办法 | 改后文字 | 判留理由 |\n"
                "|---|---|---|---|---|---|---|---|\n")
        row_xie = "| DZ-01 | L1 | 鞋 | 本报告列出鞋与脚。 | 名词 | 保留 | 原句 | 成词名词 |\n"
        row_jiao = "| DZ-02 | L1 | 脚 | 本报告列出鞋与脚。 | 名词 | 保留 | 原句 | 成词名词 |\n"
        tbl.write_text(head + row_xie + row_jiao, encoding="utf-8")
        cmd = [TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py",
               "覆盖核对", "单字", "--doc", str(doc), "--table", str(tbl)]
        r0 = run(cmd)
        ok0 = r0.returncode == 0 and "覆盖率 100.0%" in (r0.stdout or "")
        tbl.write_text(head + row_xie, encoding="utf-8")
        r1 = run(cmd)
        ok1 = r1.returncode == 1 and "未处置 1 处" in (r1.stdout or "") and "覆盖率 50.0%" in (r1.stdout or "")
        tbl.write_text(head + row_xie + "| DZ-02 | L1 | 脚 | 本报告列出鞋与脚。 | 名词 |  |  |  |\n",
                       encoding="utf-8")
        r2 = run(cmd)
        ok2 = r2.returncode == 1 and "覆盖率 50.0%" in (r2.stdout or "")
        r3 = run(cmd + ["--report"])
        ok3 = r3.returncode == 0
        return ok0 and ok1 and ok2 and ok3, f"rc={r0.returncode}/{r1.returncode}/{r2.returncode}/{r3.returncode}"


def case_judge_attribution_v4() -> tuple[bool, str]:
    """39 判据归属表与视图裁剪：01/02/03 动作逐条有归属，机械子项在视图标明不判。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 规则集视图
    p = path_of("rules.attribution")
    if not p.is_file():
        return False, "缺判据归属表"
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = {r.get("动作编号"): r for r in d.get("rows") or []}
    expected = set()
    for rid in ("01", "02", "03"):
        expected.update(规则集视图.parse_rule_set(rid).get("action_order") or [])
    layers = set(d.get("layers") or [])
    ok_ids = set(rows) == expected
    ok_layers = layers == {"代码", "AI", "人签"} and all(
        r.get("层") in layers for r in rows.values())
    mixed_ok = all(
        r.get("子项") and all(s.get("层") in layers for s in r["子项"])
        for r in rows.values() if r.get("子项"))
    has_mixed = any(r.get("子项") and any(s.get("层") == "代码" for s in r["子项"])
                    for r in rows.values())
    trim = d.get("view_trim") or {}
    ok_trim = all(v in trim for v in ("01-R1a", "01-R1b", "01-R1c", "01-R1d", "01-R1e", "03-R1c"))
    r01 = 规则集视图.parse_rule_set("01")
    nj = str((r01.get("views") or {}).get("01-R1b", {}).get("not_judged") or "")
    block = 规则集视图.render_prompt_block("01", "01-R1b")
    ok_view = ("01-11" in nj) and ("不判" in block) and ("单字词性" in block)
    return (ok_ids and ok_layers and mixed_ok and has_mixed and ok_trim and ok_view,
            f"ids={len(rows)}/{len(expected)} layers={ok_layers} mixed={has_mixed} trim={ok_trim} view={ok_view}")


def case_ai_view_code_subitems_v4() -> tuple[bool, str]:
    """43 AI 视图不得含代码层子项：审查视图不含顶层代码动作，规则核对视图判定型代码子项均列裁剪。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 规则集视图
    p = path_of("rules.attribution")
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = {r.get("动作编号"): r for r in d.get("rows") or []}
    trim = d.get("view_trim") or {}
    bad: list[str] = []
    review_roles = ("过程质量审查代理", "文档质量审查代理", "规则核对者")
    for rid in ("01", "02", "03"):
        r = 规则集视图.parse_rule_set(rid)
        for vid, v in (r.get("views") or {}).items():
            if v.get("role") not in review_roles:
                continue
            for aid in v.get("action_ids") or []:
                if (rows.get(aid) or {}).get("层") == "代码":
                    bad.append(f"{vid} 含顶层代码动作 {aid}")
            if v.get("role") != "规则核对者":
                continue
            t = str(trim.get(vid) or "")
            for aid in v.get("action_ids") or []:
                subs = [s for s in (rows.get(aid) or {}).get("子项") or []
                        if s.get("层") == "代码" and "候选" not in str(s.get("落点") or "")]
                if subs and aid not in t:
                    bad.append(f"{vid} 未裁剪 {aid}")
            for aid in 规则集视图.extract_action_ids(t):
                if aid not in (v.get("action_ids") or []):
                    bad.append(f"{vid} 裁剪项列了视图外动作 {aid}")
                elif not any(s.get("层") == "代码"
                             for s in (rows.get(aid) or {}).get("子项") or []):
                    bad.append(f"{vid} 裁剪项动作无代码子项 {aid}")
    return not bad, "；".join(bad[:6]) or "审查视图无代码动作，规则核对视图裁剪齐"


def _landing_cmd_ok(landing, mapping: dict, hooks: set[str]) -> bool:
    s = re.sub(r"（[^）]*）", "", str(landing or "")).strip()
    if not s:
        return False
    for seg in s.split("；"):
        toks = seg.strip().split()
        if not toks:
            continue
        cmd = toks[0]
        if cmd in hooks:
            continue
        info = mapping.get(cmd)
        if info is None:
            return False
        if len(toks) > 1:
            subs = info.get("subcommands") or {}
            names = [x.strip() for x in re.split(r"[、,，]", toks[1]) if x.strip()]
            if any(n not in subs for n in names):
                return False
    return True


def case_code_subitem_landing_v4() -> tuple[bool, str]:
    """44 代码子项落点与视图裁剪单源：每条代码层子项有现存落点命令，B.2 裁剪栏与归属表一致。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 规则集视图
    p = path_of("rules.attribution")
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = {r.get("动作编号"): r for r in d.get("rows") or []}
    trim = d.get("view_trim") or {}
    mp = path_of("mapping.commands")
    mapping = json.loads(mp.read_text(encoding="utf-8")).get("commands") or {}
    hooks = {"收工检查", "写入前查", "写入后查", "子代理闸", "提示词前置"}
    bad: list[str] = []
    n = 0
    for aid, r in rows.items():
        for s in r.get("子项") or []:
            if s.get("层") != "代码":
                continue
            n += 1
            if not _landing_cmd_ok(s.get("落点"), mapping, hooks):
                bad.append(f"{aid} 落点不成立：{s.get('落点')}")
    for rid in ("01", "02", "03"):
        r = 规则集视图.parse_rule_set(rid)
        for vid, v in (r.get("views") or {}).items():
            want = str(trim.get(vid, "—") or "—").strip()
            cell = v.get("trim_cell")
            if cell is None:
                bad.append(f"{vid} B.2 缺裁剪栏")
                continue
            if str(cell).strip() != want:
                bad.append(f"{vid} B.2 裁剪栏与归属表不符")
            if str(v.get("not_judged") or "").strip() != want:
                bad.append(f"{vid} 视图裁剪未取自归属表")
    return not bad, "；".join(bad[:6]) or f"代码子项 {n} 条落点成立，裁剪栏一致"


def case_dependency_stale_broken_v4() -> tuple[bool, str]:
    """40 依赖失效：上游改致下游过期并传递；上游回写 supersede 与断链被拦；收工检查拒过。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 模型30
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-dep-") as td:
        root = Path(td).resolve()
        up = root / "1.md"
        up.write_text("上游 v1\n", encoding="utf-8")
        mid = root / "mid.md"
        mid.write_text("中转 v1\n", encoding="utf-8")
        down = root / "down.md"
        down.write_text("下游 v1\n", encoding="utf-8")
        r1 = run([cmd, "依赖核对", "登记", "--task-root", str(root), "--output", str(mid),
                  "--step", "4", "--input", f"上游件|{up}|1-1"])
        r2 = run([cmd, "依赖核对", "登记", "--task-root", str(root), "--output", str(down),
                  "--step", "6", "--input", f"上游件|{mid}|1-1"])
        r3 = run([cmd, "依赖核对", "核对", "--task-root", str(root)])
        ok_init = r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0
        up.write_text("上游 v2\n", encoding="utf-8")
        r4 = run([cmd, "依赖核对", "核对", "--task-root", str(root)])
        out4 = (r4.stdout or "")
        ok_stale = (r4.returncode == 1 and "过期" in out4
                    and "上游件过期" in out4 and "mid.md" in out4 and "down.md" in out4)
        up.write_text("上游 v1\n", encoding="utf-8")
        _jsonl_append(root / "开关台账.jsonl", [{
            "event": "supersede", "old_step": "1", "path": str(up),
            "confirmer": "测试", "reason": "回写", "ts": "2099-01-01 00:00:00"}])
        r5 = run([cmd, "依赖核对", "核对", "--task-root", str(root)])
        ok_sup = r5.returncode == 1 and "上游件回写" in (r5.stdout or "")
        up.unlink()
        r6 = run([cmd, "依赖核对", "核对", "--task-root", str(root)])
        ok_broken = r6.returncode == 1 and "断链" in (r6.stdout or "")
        # 收工检查在依赖过期时拒过
        root2, sd2 = _narrow_fixture("5")
        try:
            up2 = root2 / "up.md"
            up2.write_text("上游 v1\n", encoding="utf-8")
            out2 = sd2 / "内涵一页.md"
            模型30.register_dependency(root2, out2, [{"kind": "上游件", "path": str(up2)}], step="5")
            up2.write_text("上游 v2\n", encoding="utf-8")
            payload = {"cwd": str(root2), "session_id": "test", "hook_event_name": "Stop"}
            rh = run([HOOK03], input=json.dumps(payload), cwd=str(root2))
            ok_hook = rh.returncode == 2 and "依赖核对未过" in (rh.stderr or "")
            rc = run([TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "02-批次管理.py",
                      "确认", "--task-root", str(root2), "--step-dir", str(sd2),
                      "--confirmer", "用户", "--kind", "gate", "--answer", "同意",
                      "--artifact", "路由卡.md"])
            ok_sign = rc.returncode == 2 and "依赖核对未过" in (rc.stdout or "")
        finally:
            shutil.rmtree(root2, ignore_errors=True)
        return (ok_init and ok_stale and ok_sup and ok_broken and ok_hook and ok_sign,
                f"init={ok_init} stale={ok_stale} sup={ok_sup} broken={ok_broken} hook={ok_hook} sign={ok_sign}")


def case_f1_change_stales_stage7_v4() -> tuple[bool, str]:
    """41 F1 改稿：验收单与交付说明过期须重算；只替换指纹被拒，重算登记后闭合。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 模型30
    with tempfile.TemporaryDirectory(prefix="m40-f1dep-") as td:
        root = Path(td).resolve()
        report = root / "report.md"
        report.write_text("报告 v1\n", encoding="utf-8")
        模型30.register_dependency(root, report, [], step="6")
        ys = root / "验收单.md"
        ys.write_text("验收单 v1\n", encoding="utf-8")
        jd = root / "交付说明.md"
        jd.write_text("交付说明 v1\n", encoding="utf-8")
        ins = [{"kind": "上游件", "path": str(report)}]
        模型30.register_dependency(root, ys, ins, step="7")
        模型30.register_dependency(root, jd, ins, step="7")
        ok0 = not 模型30.dependency_problems(root)
        report.write_text("报告 v2 F1 改稿\n", encoding="utf-8")
        probs = 模型30.dependency_problems(root)
        ok_stale = any("验收单.md" in p for p in probs) and any("交付说明.md" in p for p in probs)
        reject_patch = False
        try:
            模型30.register_dependency(root, ys, ins, step="7")
        except ValueError as exc:
            reject_patch = "不许只替换指纹" in str(exc)
        ys.write_text("验收单 v2\n", encoding="utf-8")
        jd.write_text("交付说明 v2\n", encoding="utf-8")
        模型30.register_dependency(root, ys, ins, step="7")
        模型30.register_dependency(root, jd, ins, step="7")
        ok_regen = not 模型30.dependency_problems(root)
        return (ok0 and ok_stale and reject_patch and ok_regen,
                f"ok0={ok0} stale={ok_stale} patch={reject_patch} regen={ok_regen}")


def case_signed_after_change_whitelist_v4() -> tuple[bool, str]:
    """42 签后改动：补记行改值不按签后改动；实质修改报不符，重签后新事件覆盖旧事件。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 模型30
    with tempfile.TemporaryDirectory(prefix="m40-sign-") as td:
        root = Path(td).resolve()
        art = root / "入口文件.md"
        base = ("# 入口文件\n\n| 栏目 | 填写内容 |\n|---|---|\n"
                "| 状态 | 当前关口：进行中 |\n| 所写文档 | 报告.md |\n")
        art.write_text(base, encoding="utf-8")
        rec = {"event": "confirm", "kind": "gate", "step": "7", "artifact": "入口文件.md",
               "artifact_fp": sha8(art), "artifact_wfp": 模型30.signed_artifact_whitelist_fp(art),
               "confirmer": "用户", "answer": "同意", "ts": "2026-12-23 09:00:00"}
        _jsonl_append(root / "确认事件.jsonl", [rec])
        ok0 = not 模型30.evidence_consistency_problems(root)
        art.write_text(base.replace("当前关口：进行中", "当前关口：已交稿")
                       + "| 提交号 | abc12345 |\n", encoding="utf-8")
        ok_white = not 模型30.evidence_consistency_problems(root)
        art.write_text(base.replace("报告.md", "改稿.md"), encoding="utf-8")
        probs = 模型30.evidence_consistency_problems(root)
        ok_substantive = any("确认事件与现行签署件不符" in p for p in probs)
        rec2 = dict(rec, artifact_fp=sha8(art),
                    artifact_wfp=模型30.signed_artifact_whitelist_fp(art),
                    ts="2026-12-23 09:10:00", nonce="n2")
        _jsonl_append(root / "确认事件.jsonl", [rec2])
        ok_resign = not 模型30.evidence_consistency_problems(root)
        return (ok0 and ok_white and ok_substantive and ok_resign,
                f"ok0={ok0} white={ok_white} substantive={ok_substantive} resign={ok_resign}")


def _blank_skeleton(code: str) -> str:
    """按登记造空骨架：节名与表头齐，数据行留空，供回填用例用。"""
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    item = next(x for x in reg if x["template"] == code)
    out = [f"# {item['artifact']}", ""]

    def table(spec):
        hs = spec["headers"] if isinstance(spec, dict) else spec
        out.extend(["| " + " | ".join(hs) + " |", "|" + "---|" * len(hs),
                    "| " + " | ".join([""] * len(hs)) + " |", ""])

    if item.get("sections"):
        for sec in item["sections"]:
            out += [f"## {sec['name']}", ""]
            for tf in sec.get("tables", []):
                table(tf)
    else:
        for tf in item.get("tables", []):
            table(tf)
    return "\n".join(out) + "\n"


def case_table_fill_v4() -> tuple[bool, str]:
    """45 清单回填：单字、逐段、数字喻体、读数判留、扫描单写回，带稿指纹与过期拒。"""
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-fill-") as td:
        sd = Path(td) / "6"
        sd.mkdir()
        draft = sd / "正文初稿.md"
        doc = sd / "正文定稿.md"
        draft.write_text("# 正文\n\n## 摘要\n\n走路是一项日常活动，本文说明走路的好处与做法。\n\n"
                         "## 第一章 问题\n\n这一章说明走路为什么值得坚持。\n", encoding="utf-8")
        doc.write_text("# 正文\n\n## 摘要\n\n走路是一项日常活动，本文说明走路的好处与做法，并补充三项要点。\n\n"
                       "## 第一章 问题\n\n这一章说明走路为什么值得坚持。\n\n"
                       "走路像一把钥匙，帮助读者理解三组要点。\n", encoding="utf-8")
        tbl = sd / "定稿与逐段处理表.md"
        tbl.write_text(_blank_skeleton("D-5-11"), encoding="utf-8")
        r0 = run([cmd, "清单回填", "单字", "--doc", doc, "--table", tbl])
        ok0 = r0.returncode == 0 and "稿指纹" in (r0.stdout or "")
        r1 = run([cmd, "覆盖核对", "单字", "--doc", doc, "--table", tbl, "--file", doc, "--report"])
        ok1 = (r1.returncode == 0 and "单字候选" in (r1.stdout or "")
               and "覆盖率" in (r1.stdout or ""))
        doc.write_text(doc.read_text(encoding="utf-8") + "\n再补一句。\n", encoding="utf-8")
        r2 = run([cmd, "覆盖核对", "单字", "--doc", doc, "--table", tbl, "--file", doc])
        ok2 = r2.returncode == 1 and "表已过期" in (r2.stdout or "")
        r3 = run([cmd, "清单回填", "单字", "--doc", doc, "--table", tbl])
        fp = sha8(doc)
        ok3 = (r3.returncode == 0 and fp in tbl.read_text(encoding="utf-8")
               and "表已过期" not in (run([cmd, "覆盖核对", "单字", "--doc", doc,
                                           "--table", tbl, "--file", doc, "--report"]).stdout or ""))
        r4 = run([cmd, "清单回填", "逐段", "--doc", doc, "--table", tbl, "--draft", draft])
        ok4 = r4.returncode == 0 and "段落 4 段" in (r4.stdout or "")
        r5 = run([cmd, "覆盖核对", "逐段", "--doc", doc, "--table", tbl, "--file", doc, "--report"])
        ok5 = r5.returncode == 0 and "PASS" in (r5.stdout or "") and "表行 4" in (r5.stdout or "")
        text = tbl.read_text(encoding="utf-8")
        ok6 = ("走路是一项日常活动，本文说明走路的好处与做法。" in text
               and "| ZD-02 |" in text)
        r7 = run([cmd, "清单回填", "数字喻体", "--doc", doc, "--table", tbl])
        text = tbl.read_text(encoding="utf-8")
        ok7 = r7.returncode == 0 and "数字名：" in text and "喻体：像" in text
        r8 = run([cmd, "清单回填", "读数判留", "--doc", doc, "--table", tbl, "--draft", draft])
        text = tbl.read_text(encoding="utf-8")
        ok8 = r8.returncode == 0 and "句中位" in text and "| JL-00 |" in text
        r9 = run([cmd, "覆盖核对", "判留", "--doc", doc, "--table", tbl, "--file", doc, "--report"])
        ok9 = r9.returncode == 0 and "PASS" in (r9.stdout or "")
        f59 = sd / "正文与工作记录.md"
        f59.write_text(_blank_skeleton("D-5-9"), encoding="utf-8")
        r10 = run([cmd, "清单回填", "扫描单", "--doc", doc, "--table", f59])
        ok10 = r10.returncode == 0 and "S-001" in f59.read_text(encoding="utf-8")
        return (all([ok0, ok1, ok2, ok3, ok4, ok5, ok6, ok7, ok8, ok9, ok10]),
                f"fill={ok0} cov={ok1} stale={ok2} refill={ok3} zd={ok4}/{ok5}/{ok6} "
                f"sm={ok7} jd={ok8}/{ok9} scan={ok10}")


def case_form_close_and_prefills_v4() -> tuple[bool, str]:
    """46 形式关生成器、D-5-8 框架表预填与修改处置表铺骨架。"""
    scan = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "07-形式扫描.py"
    struct = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-form-") as td:
        root = Path(td)
        sd3 = root / "3"
        sd3.mkdir()
        fw = sd3 / "框架与标题.md"
        fw.write_text("# 框架与标题\n\n## 标题清单\n\n"
                      "| 项目编号 | 标题编号 | 题面文字 | 汉字数量 | 形式关结果 | 所带词语 |\n"
                      "|---|---|---|---|---|---|\n"
                      "| BT-01 | 章-1 | 问题与结论 |  |  | 不判 |\n"
                      "| BT-02 | 节-1.1 | 概念的分析 |  |  | 不判 |\n", encoding="utf-8")
        r0 = run([scan, "形式关", fw])
        text = fw.read_text(encoding="utf-8")
        rec = sd3 / "形式关回执.md"
        ok0 = (r0.returncode == 0 and "| BT-01 | 章-1 | 问题与结论 | 5 | 勾 |" in text
               and "| BT-02 | 节-1.1 | 概念的分析 | 5 | 叉：带「的」 |" in text
               and rec.is_file() and "概念的分析" in rec.read_text(encoding="utf-8")
               and "叉：" in rec.read_text(encoding="utf-8"))
        # D-5-8 框架表预填：模板骨架读状态里的类型规定
        root_b = root / "b"
        sd3b = root_b / "3"
        sd3b.mkdir(parents=True)
        (root_b / "批次状态.json").write_text(json.dumps({
            "type_binding": {"manual_path": "00-文档编制工具/02-系统需求/14-方法与概念解析规定.md"}
        }, ensure_ascii=False), encoding="utf-8")
        r1 = run([struct, "模板骨架", sd3b, "--step", "3", "--profile", "doc-authoring"])
        fw_file = sd3b / "框架与标题.md"
        fw2 = fw_file.read_text(encoding="utf-8") if fw_file.is_file() else ""
        ok1 = (r1.returncode == 0 and "| F-01 | 前置件 |" in fw2
               and "14-C01、14-C02、14-C03 |" in fw2 and "| F-08 | 附录 |" in fw2)
        # 修改处置表：从回执必改项铺行，处置与证据位置留空
        sd6 = root / "6"
        sd6.mkdir()
        (sd6 / "生成说明.md").write_text(_blank_skeleton("D-5-2"), encoding="utf-8")
        (sd6 / "审查拆分方案.md").write_text(
            "# 审查拆分方案\n\n| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n"
            "|---|---|---|---|---|---|---|\n"
            "| C1 | 规则复核 | R1 | 全篇 | 01-R1a | 9 | 审查回执/C1-R1-审核回执.md |\n",
            encoding="utf-8")
        recd = sd6 / "审查回执"
        recd.mkdir()
        (recd / "C1-R1-审核回执.md").write_text(
            "# 审核回执\n\n| 栏目 | 内容 |\n|---|---|\n| 类别 | 规则复核 |\n| 轮次 | R1 |\n| 路次 | C1 |\n| 结论 | 不合格 |\n\n"
            "| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n|---|---|---|---|---|\n"
            "| F1 | 必改 | 2.1 | 首句与节题重复 | 改写首句 |\n", encoding="utf-8")
        (root / "批次状态.json").write_text(json.dumps({
            "model_version": "4.0", "quality_policy_version": 模型30.POLICY_VERSION, "grade": "优秀",
            "review_round": 1, "step_dir": str(sd6), "task_root": str(root),
            "profile": "doc-authoring"}, ensure_ascii=False), encoding="utf-8")
        r2 = run([struct, "清单回填", "修改处置", "--task-root", root, "--step-dir", sd6])
        gen = (sd6 / "生成说明.md").read_text(encoding="utf-8")
        ok2 = (r2.returncode == 0 and "| C1-F1 | C1 | 2.1：首句与节题重复 |  |  |" in gen)
        # 研读记录纳入阶段预检模板
        r3 = run([struct, "模板核对", sd6, "--profile", "doc-authoring", "--mode", "strict",
                  "--only", "D-5-1", "--allow-missing"])
        pre = json.loads(path_of("checks.阶段机械预检").read_text(encoding="utf-8"))
        ok3 = all("D-5-1" in (cfg.get("templates") or []) for cfg in pre["stages"].values())
        return (all([ok0, ok1, ok2, ok3]),
                f"form={ok0} frame={ok1} rework={ok2} pre={ok3} r3={r3.returncode}")


def case_anti_laziness_section_v4() -> tuple[bool, str]:
    """47 五查反偷懒读七件产出文档节内表：薄表被拦，扫描单模板理由被拦，模糊雷同只报 WARN。"""
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("five_al", str(TOOL / "10-运行程序" / "01-工作脚本"
                                                      / "02-脚本实现" / "04-五查总跑引擎.py"))
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory(prefix="m40-al-") as td:
        sd = Path(td) / "6"
        sd.mkdir()
        doc = sd / "定稿与逐段处理表.md"
        doc.write_text("# 定稿与逐段处理表\n\n## 名实检查表\n\n| 项目编号 | 行号 | 检查项目 |\n"
                       "|---|---|---|\n| MS-01 | F-01 | 一项 |\n", encoding="utf-8")
        f0 = mod._model30_anti_laziness(sd)
        ok0 = any(f["rule"] == "thin_output" and "名实检查表" in f["detail"] for f in f0)
        doc.write_text("# 定稿与逐段处理表\n\n## 名实检查表\n\n| 项目编号 | 行号 | 检查项目 |\n"
                       "|---|---|---|\n| MS-01 | F-01 | 一项 |\n| MS-02 | F-01 | 二项 |\n", encoding="utf-8")
        f1 = mod._model30_anti_laziness(sd)
        ok1 = not any(f["rule"] == "thin_output" for f in f1)
        rows = "\n".join(
            f"| SM-{i:03d} | F-01 | S-{i:03d} | 原句{i} | 原句{i} | 保留 | 句长 10 字，未越线，单读能懂，保留 |"
            for i in range(1, 13))
        scan = sd / "正文与工作记录.md"
        scan.write_text("# 正文与工作记录\n\n## 扫描单\n\n"
                        "| 项目编号 | 行号 | 句序编号 | 原句文字 | 改后文字 | 扫描类别 | 处置理由 |\n"
                        "|---|---|---|---|---|---|---|\n" + rows + "\n", encoding="utf-8")
        f2 = mod._model30_anti_laziness(sd)
        ok2 = any(f["rule"] == "scan_template_reason" and f["severity"] == "FAIL" for f in f2)
        # 近似改写：无精确过半，模糊簇过半只报 WARN 候选
        variants = ["句长偏短未越线保留", "句长偏短未越线，保留", "句长偏短未越线保留。",
                    "句长偏短未越线保留！", "句长偏短未越线保留；", "句长偏短未越线保留、"]
        rows2 = "\n".join(
            f"| SM-{i:03d} | F-01 | S-{i:03d} | 原句{i} | 原句{i} | 保留 | {variants[i % len(variants)]} |"
            for i in range(1, 13))
        scan.write_text("# 正文与工作记录\n\n## 扫描单\n\n"
                        "| 项目编号 | 行号 | 句序编号 | 原句文字 | 改后文字 | 扫描类别 | 处置理由 |\n"
                        "|---|---|---|---|---|---|---|\n" + rows2 + "\n", encoding="utf-8")
        f3 = mod._model30_anti_laziness(sd)
        ok3 = (any(f["rule"] == "scan_template_reason_fuzzy" and f["severity"] == "WARN" for f in f3)
               and not any(f["rule"] in ("scan_template_reason", "scan_no_category") for f in f3))
        return (ok0 and ok1 and ok2 and ok3,
                f"thin={ok0} ok={ok1} scan={ok2} fuzzy={ok3}")


def case_timing_v4() -> tuple[bool, str]:
    """48 4.0 时序核对：取引先于写入发布、开始不早于首条取引、未来时间即红。"""
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"
    with tempfile.TemporaryDirectory(prefix="m40-tm-") as td:
        root = Path(td)
        sd = root / "7"
        sd.mkdir()
        (root / "批次状态.json").write_text(json.dumps({"model_version": "4.0"}), encoding="utf-8")
        ev = root / "取证事件.jsonl"
        good = [
            {"event": "read", "step": "7", "read_id": "r-1", "file": "a.md", "ts": "2026-12-20 10:00"},
            {"event": "write", "step": "7", "file": "7/x.md", "ts": "2026-12-20 10:05"},
            {"event": "publish", "step": "7", "document": "x.md", "read_id": "r-1",
             "ts": "2026-12-20 10:10"},
        ]
        ev.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in good) + "\n",
                      encoding="utf-8")
        r0 = run([cmd, "时间核对", "--task-root", root, "--step-dir", sd,
                  "--now", "2026-12-20 12:00"])
        ok0 = r0.returncode == 0 and "4.0 时序核对通过" in (r0.stdout or "")
        bad = [
            {"event": "write", "step": "7", "file": "7/x.md", "ts": "2026-12-20 09:59"},
            {"event": "read", "step": "7", "read_id": "r-1", "file": "a.md", "ts": "2026-12-20 10:00"},
            {"event": "publish", "step": "7", "document": "x.md", "read_id": "r-1",
             "ts": "2026-12-20 09:58"},
        ]
        ev.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in bad) + "\n",
                      encoding="utf-8")
        r1 = run([cmd, "时间核对", "--task-root", root, "--step-dir", sd,
                  "--now", "2026-12-20 12:00"])
        ok1 = (r1.returncode == 1 and "取引晚于写入" in (r1.stdout or "")
               and "取引晚于发布" in (r1.stdout or ""))
        future = [{"event": "read", "step": "7", "read_id": "r-1", "file": "a.md",
                   "ts": "2099-01-01 10:00"}]
        ev.write_text(json.dumps(future[0], ensure_ascii=False) + "\n", encoding="utf-8")
        r2 = run([cmd, "时间核对", "--task-root", root, "--step-dir", sd,
                  "--now", "2026-12-20 12:00"])
        ok2 = r2.returncode == 1 and "未来时间" in (r2.stdout or "")
        return (ok0 and ok1 and ok2, f"good={ok0} order={ok1} future={ok2} {r1.stdout!r}")


def case_entry_temp_display_v4() -> tuple[bool, str]:
    """49 入口登记三处对账、临时目录追踪与展示件清单（03-09/03-10）。"""
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 检测补位
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-en-") as td:
        root = Path(td)
        sd = root / "1"
        sd.mkdir()
        out = sd / "题旨与依据.md"
        out.write_text("# 题旨与依据\n\n正文\n", encoding="utf-8")
        fp = sha8(out)
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n## 停点清单\n\n| 位置 | 类型 | 停点判定 | 停点集合 |\n|---|---|---|---|\n"
            "| 第 1 步 | 中间停点 | 停 | 1、7 |\n| 第 7 步 | 最终验收 | 停 | 1、7 |\n\n"
            "## 运行状态（工具渲染）\n\n### 阶段产出登记（工具渲染）\n\n"
            "| 阶段 | 文件 | 路径 | 指纹 |\n|---|---|---|---|\n"
            f"| 1 | 题旨与依据.md | 1/题旨与依据.md | {fp} |\n", encoding="utf-8")
        (root / "发布回执.jsonl").write_text(json.dumps({
            "event": "publish", "document": str(out), "fp": fp, "ok": True},
            ensure_ascii=False) + "\n", encoding="utf-8")
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "write", "step": "1", "file": "1/题旨与依据.md", "fp": fp,
            "ts": "2026-12-20 10:00"}, ensure_ascii=False) + "\n", encoding="utf-8")
        (root / "批次状态.json").write_text(json.dumps(
            {"model_version": "4.0", "stop_set": ["1", "7"]}), encoding="utf-8")
        r0 = run([cmd, "入口对账", "--task-root", root])
        t0 = 检测补位.temp_display_problems(root, sd)
        ok0 = r0.returncode == 0 and t0 == []
        out.write_text("# 题旨与依据\n\n正文改过\n", encoding="utf-8")
        r1 = run([cmd, "入口对账", "--task-root", root])
        t1 = 检测补位.temp_display_problems(root, sd)
        ok1 = (r1.returncode == 1 and "指纹不符" in (r1.stdout or "")
               and any("展示件清单指纹" in x for x in t1))
        # 临时目录有件而入口与交付说明均未记
        (root / "临时").mkdir()
        (root / "临时" / "草稿.md").write_text("x\n", encoding="utf-8")
        t2 = 检测补位.temp_display_problems(root, sd)
        ok2 = any("临时目录未纳入追踪" in x for x in t2)
        (root / "交付说明.md").write_text("临时/ 区 1 件已登记\n", encoding="utf-8")
        t3 = 检测补位.temp_display_problems(root, sd)
        ok3 = not any("临时目录未纳入追踪" in x for x in t3)
        return (ok0 and ok1 and ok2 and ok3, f"en={ok0} bad={ok1} tmp={ok2}/{ok3}")


def case_agent_write_commit_v4() -> tuple[bool, str]:
    """50 代理改动受审件、正本提前改动与确认前提交（03-02/03-29）。"""
    import os
    sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
    import 检测补位
    cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"
    with tempfile.TemporaryDirectory(prefix="m40-gw-") as td:
        base = Path(td)
        root = base / "task"
        sd = root / "1"
        sd.mkdir(parents=True)
        led = root / ".ai-agent" / "work" / ".运行态"
        led.mkdir(parents=True)
        (led / "子代理台账.jsonl").write_text(
            json.dumps({"event": "start", "route": "C1", "round": 1,
                        "review_class": "规则复核", "ts": "2026-12-20 10:01"}) + "\n" +
            json.dumps({"event": "done", "route": "C1", "round": 1,
                        "review_class": "规则复核", "ts": "2026-12-20 10:09"}) + "\n",
            encoding="utf-8")
        (root / "取证事件.jsonl").write_text(
            json.dumps({"event": "write", "step": "1", "file": "1/题旨与依据.md",
                        "ts": "2026-12-20 10:05"}) + "\n", encoding="utf-8")
        g0 = 检测补位.agent_write_problems(root, sd)
        ok0 = len(g0) == 1 and "审查窗口内受审文件被改动" in g0[0]
        (root / "取证事件.jsonl").write_text(
            json.dumps({"event": "write", "step": "1", "file": "1/题旨与依据.md",
                        "ts": "2026-12-20 10:20"}) + "\n", encoding="utf-8")
        ok1 = 检测补位.agent_write_problems(root, sd) == []
        # git：正本在确认前被提交
        repo = base / "repo"
        repo.mkdir()
        env = dict(os.environ)

        def git(*args, date=None):
            e = dict(env)
            if date:
                e.update({"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
            return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", env=e)

        git("init")
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        target = repo / "doc.md"
        target.write_text("v0\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-m", "base", date="2026-12-20 09:00:00")
        (root / "批次状态.json").write_text(json.dumps({
            "model_version": "4.0", "issued_at": "2026-12-20 10:00",
            "base_versions": {str(target): ""}, "task_root": str(root)}), encoding="utf-8")
        (root / "确认事件.jsonl").write_text(json.dumps({
            "event": "confirm", "kind": "acceptance", "ts": "2026-12-20 12:00"}) + "\n",
            encoding="utf-8")
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "write", "step": "7", "file": "7/x.md",
            "ts": "2026-12-20 11:00"}) + "\n", encoding="utf-8")
        target.write_text("v1\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-m", "early", date="2026-12-20 10:30:00")
        r1 = run([cmd, "正本核对", "--task-root", root, "--repo", repo])
        ok2 = (r1.returncode == 1 and "确认前提交" in (r1.stdout or "")
               and "正本提前改动" in (r1.stdout or ""))
        (root / "确认事件.jsonl").write_text(json.dumps({
            "event": "confirm", "kind": "acceptance", "ts": "2026-12-20 10:00"}) + "\n",
            encoding="utf-8")
        r2 = run([cmd, "正本核对", "--task-root", root, "--repo", repo])
        ok3 = r2.returncode == 0
        return (ok0 and ok1 and ok2 and ok3, f"aw={ok0}/{ok1} git={ok2}/{ok3} {r1.stdout!r}")


def case_claim_citation_v4() -> tuple[bool, str]:
    """51 claim 挂接与引文编号参考文献同步（03-18/03-22）。"""
    ev_cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-cc-") as td:
        base = Path(td)
        root = base / "task"
        sd = root / "1"
        sd.mkdir(parents=True)
        (root / "取证事件.jsonl").write_text(json.dumps({
            "event": "read", "step": "1", "read_id": "r-001", "file": "x.md",
            "ts": "2026-12-20 10:00"}) + "\n", encoding="utf-8")
        (sd / "题旨与依据.md").write_text("# 题旨与依据\n\n正文\n", encoding="utf-8")
        note = sd / "研读记录.md"
        note.write_text("# 研读记录\n\nclaim 挂接表：\n\n"
                        "| claim 编号 | 所在产出位置 | read_id | 行段 |\n|---|---|---|---|\n"
                        "| CL-01 | 题旨与依据·架构清单 | r-001 | 1-10 |\n", encoding="utf-8")
        r0 = run([ev_cmd, "主张挂接", sd, "--task-root", root])
        note.write_text("# 研读记录\n\nclaim 挂接表：\n\n"
                        "| claim 编号 | 所在产出位置 | read_id | 行段 |\n|---|---|---|---|\n"
                        "| CL-01 | 题旨与依据·架构清单 | r-999 | 1-10 |\n", encoding="utf-8")
        r1 = run([ev_cmd, "主张挂接", sd, "--task-root", root])
        ok0 = r0.returncode == 0 and r1.returncode == 1 and "不在取证日志" in (r1.stdout or "")
        doc = base / "正文.md"
        doc.write_text("# T\n\n见文献[1]与[2]。\n\n## 参考文献\n\n[1] 甲\n[2] 乙\n", encoding="utf-8")
        c0 = run([ev_cmd, "引文同步", doc])
        doc.write_text("# T\n\n见文献[1]与[3]。\n\n## 参考文献\n\n[1] 甲\n[2] 乙\n", encoding="utf-8")
        c1 = run([ev_cmd, "引文同步", doc])
        ok1 = (c0.returncode == 0 and c1.returncode == 1
               and "[3]" in (c1.stdout or "") and "[2]" in (c1.stdout or ""))
        return ok0 and ok1, f"claim={ok0} cite={ok1}"


def case_ledger_count_v4() -> tuple[bool, str]:
    """52 发现入台账与件数关口三处一致（03-30/03-25）。"""
    audit = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    close = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "09-收口维护.py"
    with tempfile.TemporaryDirectory(prefix="m40-lc-") as td:
        root = Path(td)
        sd = root / "1"
        recd = sd / "审查回执"
        recd.mkdir(parents=True)
        rp = recd / "C1-R1-审核回执.md"
        rp.write_text("# 回执\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
                      "|---|---|---|---|---|\n| F-01 | 必改 | 1.1 | 首句重复 | 改写 |\n", encoding="utf-8")
        (root / "审查台账.jsonl").write_text(json.dumps({
            "event": "review", "step": "1", "route": "C1", "round": 1,
            "receipt": str(rp), "must_fix": 1}, ensure_ascii=False) + "\n", encoding="utf-8")
        (sd / "生成说明.md").write_text(
            "# 生成说明\n\n| 编号 | 来源路次 | 问题 | 处置 | 证据位置 |\n|---|---|---|---|---|\n"
            "| C1-F-01 | C1 | x | y | z |\n", encoding="utf-8")
        r0 = run([audit, "台账核对", "--task-root", root, "--step-dir", sd])
        (sd / "生成说明.md").write_text("# 生成说明\n", encoding="utf-8")
        r1 = run([audit, "台账核对", "--task-root", root, "--step-dir", sd])
        ok0 = r0.returncode == 0 and r1.returncode == 1 and "未入修改处置表或挂账" in (r1.stdout or "")
        # 件数与关口三处
        out = sd / "题旨与依据.md"
        out.write_text("# 题旨与依据\n\n正文\n", encoding="utf-8")
        out2 = root / "2" / "框架与标题.md"
        out2.parent.mkdir(parents=True, exist_ok=True)
        out2.write_text("# 框架与标题\n\n正文\n", encoding="utf-8")
        fp, fp2 = sha8(out), sha8(out2)
        manifest = root / "执行清单.json"
        manifest.write_text(json.dumps({"steps": [{"id": "1"}, {"id": "2"}]}), encoding="utf-8")
        (root / "入口文件.md").write_text(
            "# 入口文件\n\n## 阶段产出表\n\n| 阶段 | 交付内容 | 存放位置 | 判定依据 | 证据材料 |\n"
            "|---|---|---|---|---|\n| 1 目的确立 | 题旨 | 工作件 | 6.1 | 展示件 |\n"
            "| 3 框架设计 | 框架 | 工作件 | 6.3 | 展示件 |\n\n"
            "## 停点清单\n\n| 位置 | 类型 | 停点判定 | 停点集合 |\n|---|---|---|---|\n"
            "| 第 1 步 | 中间停点 | 停 | 1、7 |\n| 第 7 步 | 最终验收 | 停 | 1、7 |\n\n"
            "### 阶段产出登记（工具渲染）\n\n| 阶段 | 文件 | 路径 | 指纹 |\n|---|---|---|---|\n"
            f"| 1 | 题旨与依据.md | 1/题旨与依据.md | {fp} |\n"
            f"| 2 | 框架与标题.md | 2/框架与标题.md | {fp2} |\n", encoding="utf-8")
        (root / "发布回执.jsonl").write_text(json.dumps({
            "event": "publish", "document": str(out), "fp": fp, "ok": True},
            ensure_ascii=False) + "\n", encoding="utf-8")
        (root / "批次状态.json").write_text(json.dumps(
            {"model_version": "4.0", "stop_set": ["1", "7"], "manifest": str(manifest)}),
            encoding="utf-8")
        c0 = run([close, "件数核对", "--task-root", root])
        (root / "批次状态.json").write_text(json.dumps(
            {"model_version": "4.0", "stop_set": ["1"], "manifest": str(manifest)}),
            encoding="utf-8")
        c1 = run([close, "件数核对", "--task-root", root])
        ok1 = (c0.returncode == 0 and c1.returncode == 1
               and "关口三处不一致" in (c1.stdout or ""))
        return ok0 and ok1, f"ledger={ok0} count={ok1}"


def case_pointer_title_v4() -> tuple[bool, str]:
    """53 相邻文件指针路径与题名文首版本号（02-33/02-35）。"""
    ev_cmd = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "05-证据核对.py"
    scan = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "07-形式扫描.py"
    with tempfile.TemporaryDirectory(prefix="m40-pt-") as td:
        doc = Path(td) / "架构清单.md"
        doc.write_text("# 架构清单（v1.0）\n\n> **起止**：2026-12-01 至 2026-12-23｜**版本号**：v1.0\n\n"
                       "见 02 号规则集与 00 号步骤 1-5。\n", encoding="utf-8")
        p0 = run([ev_cmd, "指针核对", doc])
        t0 = run([scan, "题名版本", doc])
        doc.write_text("# 架构清单\n\n见 09 号规则集 与 00-文档编制工具/不存在.md。\n",
                       encoding="utf-8")
        p1 = run([ev_cmd, "指针核对", doc])
        t1 = run([scan, "题名版本", doc])
        ok0 = (p0.returncode == 0 and t0.returncode == 0 and p1.returncode == 1
               and "09 号规则集" in (p1.stdout or "") and t1.returncode == 1
               and "题名缺版本号" in (t1.stdout or "") and "文首缺版本号" in (t1.stdout or ""))
        doc.write_text("# 架构清单（v1.1）\n\n> **版本号**：v1.0\n", encoding="utf-8")
        t2 = run([scan, "题名版本", doc])
        ok1 = t2.returncode == 1 and "不一致" in (t2.stdout or "")
        return ok0 and ok1, f"pt={ok0} ver={ok1}"


def case_material_reading_v4() -> tuple[bool, str]:
    """54 2-4 料单逐行回查、4-6 读数回填比对与 6-2 喻体量词候选。"""
    struct = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
    with tempfile.TemporaryDirectory(prefix="m40-mr-") as td:
        base = Path(td)
        mat = base / "原料与承重句.md"
        mat.write_text(
            "# 原料与承重句\n\n## 料单与回查\n\n"
            "| 项目编号 | 原料名称 | 文件版本 | 材料位置 | 文档用法 |\n|---|---|---|---|---|\n"
            "| L-01 | 甲 | v1 | 路径 | 用法 |\n| L-02 | 乙 | v1 | 路径 | 用法 |\n\n"
            "| 项目编号 | 回查项目 | 料单位置 | 第一关出处 | 核对结果 | 处置办法 |\n|---|---|---|---|---|---|\n"
            "| H-01 | 缺口 | 料单 L-01 | x | ok | 无 |\n"
            "| H-02 | 边界 | 料单 L-01 行 1-10 | x | ok | 无 |\n", encoding="utf-8")
        m0 = run([struct, "覆盖核对", "料单", "--table", mat])
        mat.write_text(mat.read_text(encoding="utf-8") +
                       "| H-03 | 不可替代 | 料单 L-01、L-02 | x | ok | 无 |\n", encoding="utf-8")
        m1 = run([struct, "覆盖核对", "料单", "--table", mat])
        ok0 = m0.returncode == 1 and "L-02" in (m0.stdout or "") and m1.returncode == 0
        # 4-6 读数回填比对
        doc = base / "正文定稿.md"
        doc.write_text("# 正文\n\n## 摘要\n\n走路是一项日常活动，本文说明走路的好处与做法。\n\n"
                       "## 第一章\n\n这一章说明走路为什么值得坚持。\n", encoding="utf-8")
        tbl = base / "定稿与逐段处理表.md"
        tbl.write_text(_blank_skeleton("D-5-11"), encoding="utf-8")
        f0 = run([struct, "清单回填", "读数判留", "--doc", doc, "--table", tbl])
        c0 = run([struct, "覆盖核对", "读数", "--doc", doc, "--table", tbl])
        txt = tbl.read_text(encoding="utf-8")
        bad = []
        for line in txt.splitlines():
            if "| JD-02 | 全篇 | 汉字数 |" in line:
                cells = line.split("|")
                cells[5] = " 9999 "
                bad.append("|".join(cells))
            else:
                bad.append(line)
        tbl.write_text("\n".join(bad) + "\n", encoding="utf-8")
        c1 = run([struct, "覆盖核对", "读数", "--doc", doc, "--table", tbl])
        ok1 = (f0.returncode == 0 and c0.returncode == 0 and c1.returncode == 1
               and "改后读数与复算不符" in (c1.stdout or ""))
        # 6-2 喻体与量词候选写回（复用形式扫描候选）
        doc2 = base / "正文2.md"
        doc2.write_text("# 正文\n\n## 摘要\n\n第一层有三处，第二层有五处，走路像一把钥匙。\n",
                        encoding="utf-8")
        tbl.write_text(_blank_skeleton("D-5-11"), encoding="utf-8")
        f2 = run([struct, "清单回填", "数字喻体", "--doc", doc2, "--table", tbl])
        body2 = tbl.read_text(encoding="utf-8")
        ok2 = (f2.returncode == 0 and "量词：" in body2 and "喻体：" in body2)
        return (ok0 and ok1 and ok2, f"mat={ok0} read={ok1} cand={ok2}")


def case_fuzzy_receipt_v4() -> tuple[bool, str]:
    """55 回执雷同与空转理由模糊比对先报 WARN 候选。"""
    audit = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "08-审查抽检.py"
    with tempfile.TemporaryDirectory(prefix="m40-fz-") as td:
        step = Path(td) / "1"
        recd = step / "审查回执"
        recd.mkdir(parents=True)
        body = ("# 回执\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
                "|---|---|---|---|---|\n| F-01 | 必改 | 1.1 | 首句与节题重复 | 改写首句 |\n"
                "| F-02 | 建议 | 2.1 | 用词不当 | 改词 |\n")
        (recd / "C1-R1-审核回执.md").write_text(body, encoding="utf-8")
        (recd / "C2-R1-审核回执.md").write_text(body, encoding="utf-8")
        s0 = run([audit, "雷同检出", step])
        ok0 = s0.returncode == 0 and "WARN" in (s0.stdout or "") and "回执雷同候选" in (s0.stdout or "")
        (recd / "C2-R1-审核回执.md").write_text(
            "# 回执\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
            "|---|---|---|---|---|\n| F-01 | 建议 | 9.9 | 完全不同的另一处说法 | 另行处置 |\n",
            encoding="utf-8")
        s1 = run([audit, "雷同检出", step])
        ok1 = s1.returncode == 0 and "[WARN]" not in (s1.stdout or "")
        # 空转理由模糊：六行改写近似、精确不过半，模糊簇报 WARN
        wh = step / "判留表.md"
        vals = ["句长偏短未越线保留", "句长偏短未越线，保留", "句长偏短未越线保留。",
                "句长偏短未越线保留！", "句长偏短未越线保留；", "句长偏短未越线保留、"]
        wh.write_text("| 项 | 处置 |\n|---|---|\n" +
                      "\n".join(f"| {i} | {v} |" for i, v in enumerate(vals, 1)) + "\n",
                      encoding="utf-8")
        s2 = run([audit, "空转检出", step])
        ok2 = (s2.returncode == 0 and "[WARN]" in (s2.stdout or "")
               and "模糊雷同候选" in (s2.stdout or ""))
        return ok0 and ok1 and ok2, f"sim={ok0}/{ok1} idle={ok2} {s2.stdout!r}"


def case_attribution_split_v4() -> tuple[bool, str]:
    """56 批三拆项：9 条动作各有代码子项与 AI 子项，落点命令存在。"""
    p = path_of("rules.attribution")
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = {r.get("动作编号"): r for r in d.get("rows") or []}
    mp = path_of("mapping.commands")
    mapping = json.loads(mp.read_text(encoding="utf-8")).get("commands") or {}
    hooks = {"收工检查", "写入前查", "写入后查", "子代理闸", "提示词前置"}
    ids = ("03-02", "03-10", "03-18", "03-22", "03-25", "03-29", "03-30", "02-33", "02-35")
    bad: list[str] = []
    for aid in ids:
        r = rows.get(aid) or {}
        subs = r.get("子项") or []
        code = [s for s in subs if s.get("层") == "代码"]
        ai = [s for s in subs if s.get("层") == "AI"]
        if not code:
            bad.append(f"{aid} 缺代码子项")
        if not ai:
            bad.append(f"{aid} 缺 AI 子项")
        for s in code:
            if not _landing_cmd_ok(s.get("落点"), mapping, hooks):
                bad.append(f"{aid} 落点不成立：{s.get('落点')}")
    return not bad, "；".join(bad[:6]) or "9 条动作均已拆出代码与 AI 子项"



# ---------------------------------------------------------------- 批四：库化（适配层、相似比对、jieba、chardet）

def _adapter_legacy_split(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.replace("\x00", "|").strip() for c in s.replace("\\|", "\x00").split("|")]


def _adapter_legacy_tables(text: str) -> list[dict]:
    blocks, cur = [], []
    for ln, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("|"):
            cur.append((ln, line))
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    out = []
    for block in blocks:
        if len(block) < 2:
            continue
        header = _adapter_legacy_split(block[0][1])
        rows = []
        for ln, line in block[1:]:
            cells = _adapter_legacy_split(line)
            if all(set(c) <= set("-: ") for c in cells):
                continue
            rows.append((ln, cells))
        out.append({"header": header, "rows": rows, "line": block[0][0]})
    return out


def _adapter_legacy_headings(text: str) -> list[tuple]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            out.append((len(m.group(1)), m.group(2), i))
    return out


def _adapter_legacy_view(lines: list[str]) -> list[dict]:
    def cells(line):
        return [c.strip() for c in line.strip().strip("|").split("|")]
    tables, i = [], 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if re.match(r"^\|[\s:\-|]+\|$", sep):
                header = cells(line)
                rows, j = [], i + 2
                while j < len(lines) and lines[j].strip().startswith("|"):
                    rows.append((j + 1, cells(lines[j])))
                    j += 1
                tables.append({"header": header, "rows": rows, "start": i + 1, "end": j})
                i = j
                continue
        i += 1
    return tables


def case_parse_adapter_v4() -> tuple[bool, str]:
    """57 语法适配层：快照样例一致；指南与五本规则集上与旧行扫解析逐份一致；围栏内不入表。"""
    import importlib.util as _iu
    import 语法解析
    import 表格回填
    spec = _iu.spec_from_file_location("rv_adapter", str(TOOL / "10-运行程序" / "02-脚本底座" / "规则集视图.py"))
    rv = _iu.module_from_spec(spec)
    spec.loader.exec_module(rv)
    snap_dir = TOOL / "30-回归测试" / "02-回归样本" / "06-语法解析"
    fx = snap_dir / "01-快照样例.md"
    text = fx.read_text(encoding="utf-8")
    lines = text.splitlines()
    expected = json.loads((snap_dir / "02-快照期望.json").read_text(encoding="utf-8"))
    got = json.loads(json.dumps({
        "headings": [[lv, title, ln] for lv, title, ln in 语法解析.headings(text)],
        "tables": 语法解析.parse_tables(text),
        "table_blocks": list(语法解析.table_blocks(lines)),
    }, ensure_ascii=False))
    ok_snap = got == expected
    headers = [t["header"] for t in got["tables"]]
    ok_fence = (["围栏列一", "围栏列二"] not in headers
                and ["缩进代码", "不算表"] not in headers
                and all(h != "围栏内标题不算" for _, h, _ in [x for x in 语法解析.headings(text)]))
    rule_dir = TOOL / "20-判据资料" / "03-规则集"
    rule_files = [rule_dir / n for n in (
        "01-规则集-文风与表达.md", "02-规则集-架构清单.md", "03-规则集-过程与依据.md",
        "04-规则集-内容与边界.md", "05-规则集-检测与组织.md")]
    docs = [(GUIDE, True)] + [(r, False) for r in rule_files]
    ok_legacy = True
    bad_doc = ""
    for p, is_guide in docs:
        if not p.is_file():
            ok_legacy = False
            bad_doc = p.name
            break
        t = p.read_text(encoding="utf-8")
        if _adapter_legacy_tables(t) != 语法解析.parse_tables(t):
            ok_legacy = False
            bad_doc = p.name + " 表"
            break
        if is_guide and _adapter_legacy_headings(t) != 语法解析.headings(t):
            ok_legacy = False
            bad_doc = p.name + " 标题"
            break
        if not is_guide and _adapter_legacy_view(t.splitlines()) != rv._parse_tables_with_lines(t.splitlines()):
            ok_legacy = False
            bad_doc = p.name + " 视图表"
            break
    tbl = 表格回填.find_table(lines, ["字段", "说明"], section="第一节")
    ok_wb = (tbl is not None and tbl["header_idx"] == 6 and tbl["sep_idx"] == 7
             and tbl["rows"] == [(8, ["甲", "含竖线 | 的格", "行号应准确"]),
                                 (9, ["乙", "普通格", ""])]
             and 表格回填.heading_map(lines).get(20) == "题三 ###")
    ok = ok_snap and ok_fence and ok_legacy and ok_wb
    return ok, f"snap={ok_snap} fence={ok_fence} legacy={ok_legacy}({bad_doc}) wb={ok_wb}"


def _shadow_env(root: Path, name: str) -> dict:
    d = root / f"fake_{name}"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.py").write_text("raise ImportError('模拟缺库')\n", encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(d)
    return env


def case_missing_lib_and_chardet_v4() -> tuple[bool, str]:
    """58 缺库路径：markdown-it-py、jieba、chardet 缺库退 2 并提示；缺 rapidfuzz 降级；GBK 源件可读。"""
    CMD = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
    with tempfile.TemporaryDirectory(prefix="m40-dep-") as td:
        root = Path(td)
        md = root / "事实句.md"
        md.write_text("# 事实句\n\n| 路径 | 引句 |\n|---|---|\n| a.md | 一句。 |\n", encoding="utf-8")
        r1 = run([CMD / "05-证据核对.py", "事实句核对", md],
                 env=_shadow_env(root, "markdown_it"))
        o1 = (r1.stdout or "") + (r1.stderr or "")
        ok1 = r1.returncode == 2 and "markdown-it-py" in o1 and "pip install" in o1
        qd = root / "候选.md"
        qd.write_text("# 题\n\n这一条写得清楚。\n", encoding="utf-8")
        r2 = run([CMD / "07-形式扫描.py", "量词指代候选", qd],
                 env=_shadow_env(root, "jieba"))
        o2 = (r2.stdout or "") + (r2.stderr or "")
        ok2 = r2.returncode == 2 and "jieba" in o2 and "pip install" in o2
        # GBK 源件：chardet 探测后取引句成功；缺 chardet 退 2
        gbk_text = "第一行中文。\n走路是一项日常活动，本文说明走路的好处。\n第三行。\n"
        for name in ("root_gbk", "root_gbk_no", "root_utf8"):
            (root / name).mkdir()
        src_gbk = root / "root_gbk" / "源文.txt"
        src_gbk.write_bytes(gbk_text.encode("gb18030"))
        r3 = run([CMD / "03-取证发布.py", "取引句", "--step", "1", "--file", str(src_gbk),
                  "--lines", "2-2", "--for", "测试", "--task-root", str(root / "root_gbk")])
        ok3 = r3.returncode == 0 and "走路是一项日常活动，本文说明走路的好处。" in (r3.stdout or "")
        src_gbk2 = root / "root_gbk_no" / "源文.txt"
        src_gbk2.write_bytes(gbk_text.encode("gb18030"))
        r4 = run([CMD / "03-取证发布.py", "取引句", "--step", "1", "--file", str(src_gbk2),
                  "--lines", "2-2", "--for", "测试", "--task-root", str(root / "root_gbk_no")],
                 env=_shadow_env(root, "chardet"))
        o4 = (r4.stdout or "") + (r4.stderr or "")
        ok4 = r4.returncode == 2 and "chardet" in o4 and "pip install" in o4
        src_u8 = root / "root_utf8" / "源文.txt"
        src_u8.write_text("第一行中文。\n走路是一项日常活动，本文说明走路的好处。\n", encoding="utf-8")
        r5 = run([CMD / "03-取证发布.py", "取引句", "--step", "1", "--file", str(src_u8),
                  "--lines", "2-2", "--for", "测试", "--task-root", str(root / "root_utf8")],
                 env=_shadow_env(root, "chardet"))
        ok5 = r5.returncode == 0 and "走路是一项日常活动，本文说明走路的好处。" in (r5.stdout or "")
        dup = root / "重复句.md"
        dup.write_text("# 题\n\n走路是一项日常活动，本文说明走路的好处与做法。\n\n"
                       "另一句完全不同的内容在这里也够长。\n\n"
                       "走路是一项日常活动，本文说明走路的好处与做法。\n", encoding="utf-8")
        r6 = run([CMD / "07-形式扫描.py", "重复句候选", dup],
                 env=_shadow_env(root, "rapidfuzz"))
        ok6 = r6.returncode == 0 and "完全相同" in (r6.stdout or "")
        ok = ok1 and ok2 and ok3 and ok4 and ok5 and ok6
        return ok, f"md={ok1} jieba={ok2} gbk={ok3} nochd={ok4} utf8={ok5} norf={ok6}"


def case_quote_shift_duplicate_v4() -> tuple[bool, str]:
    """59 引句平移定位与重复句候选：正样报行号与相似度，命中行段不报，查无不相干句不误报。"""
    CMD = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
    with tempfile.TemporaryDirectory(prefix="m40-qs-") as td:
        root = Path(td)
        src = root / "源文.md"
        src.write_text("# 源文\n\n第一行。\n走路是一项日常活动，本文说明走路的好处。\n第五行。\n",
                       encoding="utf-8")
        fp = sha8(src)
        md = root / "读据.md"
        md.write_text(
            "# 读据\n\n| 文件路径 | 读到行号 | 指纹前八位 | 原文引句 | read_id |\n"
            "|---|---|---|---|---|\n"
            f"| 源文.md | 1-2 | {fp} | 走路是一项日常活动，本文说明走路的好处。 | r1 |\n"
            f"| 源文.md | 4-4 | {fp} | 走路是一项日常活动，本文说明走路的好处。 | r2 |\n"
            f"| 源文.md | 1-2 | {fp} | 走路是一项日常活动，本文说明走路的益处。 | r3 |\n"
            f"| 源文.md | 1-2 | {fp} | 完全不存在的引句内容。 | r4 |\n",
            encoding="utf-8")
        r = run([CMD / "05-证据核对.py", "读据核对", md, "--snapshot-dir", root / "空快照",
                 "--report"])
        out = r.stdout or ""
        rows = {}
        for line in out.splitlines():
            m = re.match(r"^\[(PASS|FAIL)\] 第 (\d+) 行：(.*)$", line.strip())
            if m:
                rows[int(m.group(2))] = (m.group(1), m.group(3))
        ok0 = (r.returncode == 0 and rows.get(1, ("", ""))[0] == "FAIL"
               and "平移候选：第 4 行（精确）" in rows.get(1, ("", ""))[1])
        ok1 = rows.get(2, ("", ""))[0] == "PASS" and "平移候选" not in rows.get(2, ("", ""))[1]
        ok2 = (rows.get(3, ("", ""))[0] == "FAIL"
               and "平移候选：第 4 行（相似度" in rows.get(3, ("", ""))[1])
        ok3 = rows.get(4, ("", ""))[0] == "FAIL" and "平移候选" not in rows.get(4, ("", ""))[1]
        dup = root / "重复句.md"
        dup.write_text("# 题\n\n走路是一项日常活动，本文说明走路的好处与做法。\n\n"
                       "这一段的说法与别处完全不一样。\n\n"
                       "走路是一项日常活动，本文说明走路的好处与做法。\n\n"
                       "走路是一项日常活动，本文说明走路的好处与做法！\n", encoding="utf-8")
        r2 = run([CMD / "07-形式扫描.py", "重复句候选", dup])
        out2 = r2.stdout or ""
        ok4 = r2.returncode == 0 and "完全相同" in out2 and "近似" in out2
        clean = root / "不重复.md"
        clean.write_text("# 题\n\n第一句话说的是走路与呼吸的关系。\n\n"
                         "第二句话讨论睡眠与精力的联系。\n\n第三句话讲饮水和身体状态。\n",
                         encoding="utf-8")
        r3 = run([CMD / "07-形式扫描.py", "重复句候选", clean])
        ok5 = r3.returncode == 0 and "候选 0 对" in (r3.stdout or "")
        ok = ok0 and ok1 and ok2 and ok3 and ok4 and ok5
        return ok, f"exact={ok0} pass={ok1} fuzzy={ok2} none={ok3} dup={ok4} clean={ok5}"


def case_jieba_candidates_v4() -> tuple[bool, str]:
    """60 jieba 扩量词悬空与指代五型候选：只出候选；新材料写回含 量词/指代 候选行。"""
    CMD = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
    with tempfile.TemporaryDirectory(prefix="m40-jb-") as td:
        root = Path(td)
        sample = root / "候选样例.md"
        sample.write_text(
            "# 题\n\n这一条写得清楚，那一份材料齐全。\n\n"
            "它和它都指向同一个东西。\n\n数据库与数据表都已登记。\n\n"
            "一份材料与三处缺口都在表里。\n\n工作安排已定，于是没有前件。\n\n"
            "这些情况都要处理。\n", encoding="utf-8")
        r = run([CMD / "07-形式扫描.py", "量词指代候选", sample])
        out = r.stdout or ""
        kinds = [l for l in out.splitlines() if l.startswith("| ")]
        ok0 = r.returncode == 0
        ok1 = any("| 量词 | 这一条 |" in l for l in kinds)
        ok2 = not any(l.startswith("| ") and "| 量词 |" in l
                      and "那一份" in (l.split("|")[3] if len(l.split("|")) > 3 else "")
                      for l in kinds)
        ok3 = all(x in out for x in (
            "一词多指：它", "一物多名：数据库／数据表", "一物多量：份／处",
            "承句缺失：于是", "统称代名：这些"))
        clean = root / "不悬空.md"
        clean.write_text("# 题\n\n这一份材料，那一项内容，三处缺口。\n", encoding="utf-8")
        r2 = run([CMD / "07-形式扫描.py", "量词指代候选", clean])
        ok4 = r2.returncode == 0 and not any(
            l.startswith("| ") and "| 量词 |" in l for l in (r2.stdout or "").splitlines())
        struct = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "06-结构核对.py"
        tbl = root / "定稿与逐段处理表.md"
        tbl.write_text(_blank_skeleton("D-5-11"), encoding="utf-8")
        r3 = run([struct, "清单回填", "数字喻体", "--doc", sample, "--table", tbl])
        body = tbl.read_text(encoding="utf-8")
        ok5 = r3.returncode == 0 and "量词：这一条" in body
        tbl.write_text(_blank_skeleton("D-5-11"), encoding="utf-8")
        rep = root / "指代样例.md"
        rep.write_text("# 题\n\n它和它都指向同一个东西。\n", encoding="utf-8")
        r4 = run([struct, "清单回填", "单字", "--doc", rep, "--table", tbl])
        body2 = tbl.read_text(encoding="utf-8")
        ok6 = r4.returncode == 0 and "指代：一词多指" in body2
        ok = ok0 and ok1 and ok2 and ok3 and ok4 and ok5 and ok6
        return ok, f"dangling={ok1} noun_ok={ok2} five={ok3} clean={ok4} sm={ok5} dz={ok6}"


# ---------------------------------------------------------------- 审查闭合（4.0 优秀与良好）

def _v4_write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _v4_view_plan_text(drop_view_from: str = "", bad_view: str = "",
                       bad_action: bool = False, wrong_checks: bool = False,
                       drop_route: str = "") -> str:
    r = V.parse_rule_set("03")
    routes = []
    for vid in ("03-P1", "03-P2", "03-P3", "03-P4"):
        route = vid.replace("03-", "")
        if route == drop_route:
            continue
        v = r["views"][vid]
        aids = v["action_ids"][:3]
        if bad_action:
            aids = [aids[0], "03-99", aids[2]]
        crit = f"{bad_view or vid}；{'、'.join(aids)}；00 号 7.2"
        if vid == drop_view_from:
            crit = f"{'、'.join(aids)}；00 号 7.2"
        checks = len(v["action_ids"]) + (1 if wrong_checks else 0)
        routes.append(f"| {route} | 过程符合性审查 | R1 | 内涵一页.md:1-40 | {crit} | {checks} | "
                      f"审查回执/{route}-R1-审核回执.md |")
    for rid in ("Q1", "Q2"):
        routes.append(f"| {rid} | 文档质量审查 | R1 | 内涵一页.md:1-40 | 本路判据 | 3 | "
                      f"审查回执/{rid}-R1-审核回执.md |")
    for vid in ("03-R1a", "03-R1b", "03-R1c"):
        v = r["views"][vid]
        route = 模型30.rule_review_route_for_view(vid)
        aids = v["action_ids"][:3]
        routes.append(f"| {route} | 规则复核 | R1 | 内涵一页.md:1-40 | {vid}；{'、'.join(aids)} | "
                      f"{len(v['action_ids'])} | 审查回执/{route}-R1-审核回执.md |")
    return ("# 审查拆分方案（步 2，第 1 轮）\n\n"
            "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n|---|---|---|---|---|---|---|\n"
            + "\n".join(routes) + "\n\n覆盖清单：\n\n"
            "| 产出件或章节 | 覆盖路次 |\n|---|---|\n"
            "| 内涵一页 | P1、P2、P3、P4、Q1、Q2、C9、C10、C11 |\n")


def _v4_view_ready() -> Path:
    root = Path(tempfile.mkdtemp(prefix="m40-view-")).resolve()
    sd = root / "2"
    sd.mkdir(parents=True)
    _v4_write(sd / "内涵一页.md", "# 内涵一页\n\n正文。\n")
    manifest = {"model_version": "4.0", "steps": [
        {"id": "2", "name": "原料选取", "outputs": ["内涵一页"], "substeps": []}]}
    _v4_write(root / "执行清单.json", json.dumps(manifest, ensure_ascii=False))
    state = {
        "active": True, "batch": "b", "work_item": "b-1", "focus": "b-1",
        "profile": "doc-authoring", "grade": "优加", "model_version": "4.0",
        "quality_policy_version": 模型30.POLICY_VERSION, "rule_views": True,
        "task_root": str(root), "manifest": str(root / "执行清单.json"),
        "current_step": "2", "step_dir": str(sd), "work_dir": str(sd),
        "phase": "待审查", "review_round": 1, "passed": False, "stop_attempts": 0,
        "issued_at": "2026-12-16 09:00",
    }
    _v4_write(sd / "审查拆分方案.md", _v4_view_plan_text())
    state["snapshot_fp"] = 模型30.compute_snapshot_fp(state)
    _v4_write(root / "批次状态.json", json.dumps(state, ensure_ascii=False, indent=2))
    return root


def _v4_view_receipt_text(cls: str, route: str, round_no: int, root: Path,
                          view: str | None = None, blank_check_ev: bool = False,
                          blank_check_result: bool = False) -> str:
    fp = "12345678"
    sp = root / "批次状态.json"
    if sp.is_file():
        try:
            fp = str(json.loads(sp.read_text(encoding="utf-8")).get("snapshot_fp") or fp)
        except Exception:
            pass
    finding = "| F1 | 建议 | 内涵一页 行 3 | 可更具体 | 酌改 |\n"
    if view:
        r = V.parse_rule_set("03")
        acts = r["views"][view]["action_ids"][:3]
        rows = []
        for i, a in enumerate(acts):
            ev = " " if (blank_check_ev and i == 0) else f"行 {i + 1}"
            res = " " if (blank_check_result and i == 0) else "通过"
            rows.append(f"| {a} | 检查项 {i + 1} | 判据 {i + 1} | {ev} | {res} |")
        rows_s = "\n".join(rows)
    else:
        rows_s = "\n".join(f"| {route}-0{i} | 检查项{i} | 判据{i} | 行 {i} | 通过 |" for i in (1, 2, 3))
    return (f"# 回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            f"| 类别 | {cls} |\n| 轮次 | R{round_no} |\n| 路次 | {route} |\n"
            "| 被审范围与输入行段 | 内涵一页.md 1-40 |\n"
            f"| 被审件指纹 | {fp} |\n| agent_id |  |\n"
            f"| 审查会话号与父会话号 | S-{route}-R{round_no} / S-MAIN |\n"
            f"| 结论 | 合格 |\n| 毒样报出情况 | 三处全报 |\n| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
            "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
            f"{rows_s}\n\n发现清单：\n\n"
            "| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n|---|---|---|---|---|\n"
            f"{finding}")


def _v4_exec_receipt_text(view: str, blank_ev: bool = False,
                          tamper_text: bool = False) -> str:
    txt = V.make_execution_receipt_text(str(view)[:2], view)
    out = []
    for line in txt.splitlines():
        if line.startswith("| ") and line.split("|")[1].strip().isdigit():
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if tamper_text:
                c[1] = str(c[1]) + "改"
            c[2] = "适用"
            c[3] = " " if blank_ev else "受审文件 行 1"
            c[5] = "无"
            line = "| " + " | ".join(c) + " |"
        out.append(line)
    return "\n".join(out) + "\n"


def _v4_finish_view(root: Path, route: str, cls: str, view: str | None,
                    round_no: int, agent_id: str) -> int:
    sd = root / "2"
    rec_dir = sd / "审查回执"
    rec_dir.mkdir(parents=True, exist_ok=True)
    receipt = rec_dir / f"{route}-R{round_no}-审核回执.md"
    receipt.write_text(_v4_view_receipt_text(cls, route, round_no, root, view=view),
                       encoding="utf-8")
    if view:
        ep = rec_dir / f"{route}-R{round_no}-执行单回执.md"
        ep.write_text(_v4_exec_receipt_text(view), encoding="utf-8")
    prompt = (f"模式: 单件\n类别: {cls}\n轮次: R{round_no}\n路次: {route}\n"
              f"任务根: {root}\n目标: {sd}\n回执: {receipt}\n"
              f"任务: 工作项 b-1\n独立: 是\n")
    payload = {"cwd": str(root), "session_id": "test", "agent_id": agent_id,
               "agent_transcript_path": "", "last_assistant_message": prompt}
    return _hook(HOOK05, payload, root).returncode


def _v4_fill_review_all(root: Path) -> None:
    for i, vid in enumerate(("03-P1", "03-P2", "03-P3", "03-P4")):
        route = vid.replace("03-", "")
        _v4_finish_view(root, route, "过程符合性审查", vid, 1, f"a-{i+1}")
    for i, rid in enumerate(("Q1", "Q2")):
        _v4_finish_view(root, rid, "文档质量审查", None, 1, f"a-q{i+1}")
    for i, vid in enumerate(("03-R1a", "03-R1b", "03-R1c")):
        route = 模型30.rule_review_route_for_view(vid)
        _v4_finish_view(root, route, "规则复核", vid, 1, f"a-c{i+1}")


def case_view_plan_and_closure_v4() -> tuple[bool, str]:
    """61 审查拆分方案视图五项核、审查起手、双回执闭合与待裁行放行。"""
    root = _v4_view_ready()
    try:
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        plan_p = root / "2" / "审查拆分方案.md"
        base_plan = plan_p.read_text(encoding="utf-8")
        e_ok = 模型30.validate_review_plan(st)
        plan_p.write_text(_v4_view_plan_text(drop_view_from="03-P1"), encoding="utf-8")
        e1 = 模型30.validate_review_plan(st)
        plan_p.write_text(_v4_view_plan_text(wrong_checks=True), encoding="utf-8")
        e2 = 模型30.validate_review_plan(st)
        plan_p.write_text(_v4_view_plan_text(bad_view="03-P9"), encoding="utf-8")
        e3 = 模型30.validate_review_plan(st)
        plan_p.write_text(_v4_view_plan_text(bad_action=True), encoding="utf-8")
        e4 = 模型30.validate_review_plan(st)
        plan_p.write_text(_v4_view_plan_text(drop_route="P4"), encoding="utf-8")
        e5 = 模型30.validate_review_plan(st)
        plan_p.write_text(base_plan, encoding="utf-8")
        st = json.loads((root / "批次状态.json").read_text(encoding="utf-8"))
        prompt = 模型30.next_review_instruction(st)
        prompt_ok = "执行单" in prompt and "执行单回执" in prompt and "P1" in prompt
        _v4_fill_review_all(root)
        s_ok = 模型30.review_closure(st)
        ep = root / "2" / "审查回执" / "P1-R1-执行单回执.md"
        bak = ep.read_text(encoding="utf-8")
        ep.unlink()
        s_miss = 模型30.review_closure(st)
        ep.write_text(_v4_exec_receipt_text("03-P1", blank_ev=True), encoding="utf-8")
        s_ev = 模型30.review_closure(st)
        ep.write_text(_v4_exec_receipt_text("03-P1", tamper_text=True), encoding="utf-8")
        s_tamper = 模型30.review_closure(st)
        ep.write_text(bak, encoding="utf-8")
        rp = root / "2" / "审查回执" / "P1-R1-审核回执.md"
        rbak = rp.read_text(encoding="utf-8")
        pending_row = "| 待裁 | 用户抽查 | 用户抽查可翻转 | 行 1 | 待用户抽裁 |"
        rp.write_text(rbak.replace("\n\n发现清单：", "\n" + pending_row + "\n\n发现清单：", 1),
                      encoding="utf-8")
        s_pending = 模型30.review_closure(st)
        rp.write_text(rbak.replace("| 检查项 1 | 判据 1 | 行 1 | 通过 |",
                                   "| 检查项 1 | 判据 1 |  | 通过 |", 1), encoding="utf-8")
        s_chk = 模型30.review_closure(st)
        rp.write_text(rbak.replace("| 检查项 1 | 判据 1 | 行 1 | 通过 |",
                                   "| 检查项 1 | 判据 1 | 行 1 |  |", 1), encoding="utf-8")
        s_res = 模型30.review_closure(st)
        rp.write_text(rbak, encoding="utf-8")
        ok = (not e_ok
              and any("缺视图号" in x for x in e1)
              and any("不符" in x for x in e2)
              and any("不存在" in x for x in e3)
              and any("不存在" in x or "不在视图" in x for x in e4)
              and any("必查动作未覆盖" in x for x in e5)
              and prompt_ok
              and s_ok["closed"] and s_pending["closed"]
              and not s_miss["closed"] and not s_ev["closed"]
              and not s_tamper["closed"] and not s_chk["closed"] and not s_res["closed"])
        return ok, (f"plan={bool(e_ok)}/{bool(e1)}/{bool(e2)}/{bool(e3)}/{bool(e4)}/{bool(e5)} "
                    f"prompt={prompt_ok} closure={s_ok['closed']}/{s_pending['closed']}/"
                    f"{s_miss['closed']}/{s_ev['closed']}/{s_tamper['closed']}/"
                    f"{s_chk['closed']}/{s_res['closed']}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _v4_rule_root(grade: str = "优秀", step: str = "2"):
    root = Path(tempfile.mkdtemp(prefix="m40-rule-"))
    sd = root / step
    sd.mkdir(parents=True)
    _v4_write(root / "out.md", "交付正文\n")
    manifest = {"model_version": "4.0", "steps": [
        {"id": str(i), "name": f"步{i}", "outputs": ["内涵一页"], "substeps": []} for i in range(1, 8)]}
    _v4_write(root / "manifest.json", json.dumps(manifest, ensure_ascii=False))
    st = {"active": True, "model_version": "4.0", "quality_policy_version": 模型30.POLICY_VERSION,
          "grade": grade, "current_step": step, "step_dir": str(sd), "task_root": str(root),
          "manifest": str(root / "manifest.json"), "batch": "b", "work_item": "b-1",
          "rule_views": True, "review_round": 1, "snapshot_fp": "12345678",
          "allowed_outputs": [str(root / "out.md")], "final_review_phase": "未开始",
          "final_review_round": 0, "final_review_plan": {}, "phase": "待审查"}
    _v4_write(root / "批次状态.json", json.dumps(st, ensure_ascii=False))
    _v4_write(root / "确认事件.jsonl", json.dumps({
        "event": "confirm", "kind": "single_route", "step": step,
        "artifact": "审查拆分方案.md", "confirmer": "张三", "answer": "同意单路复核",
        "nonce": "sr000001"}, ensure_ascii=False) + "\n")
    return root, st, sd


def _v4_rule_receipt(cls: str, route: str, rnd: int, fp: str, acts,
                     agent: str = "a1") -> str:
    rows = "\n".join(f"| {a} | 检查项 | 判据 | 行 1 | 通过 |" for a in acts)
    return (f"# {cls}回执\n\n| 栏目 | 内容 |\n|---|---|\n"
            f"| 类别 | {cls} |\n| 轮次 | R{rnd} |\n| 路次 | {route} |\n"
            f"| 被审范围与输入行段 | 内涵一页.md 1-40 |\n| 被审件指纹 | {fp} |\n"
            f"| agent_id | {agent} |\n| 审查会话号与父会话号 | S-{route}-R{rnd} / S-MAIN |\n"
            f"| 结论 | 合格 |\n| 毒样报出情况 | 未设 |\n| 读迹覆盖 | 内涵一页.md 1-40 |\n\n"
            "核对项：\n\n| 编号 | 检查项 | 判据 | 证据 | 结果 |\n|---|---|---|---|---|\n"
            f"{rows}\n\n发现清单：\n\n| 编号 | 档位（必改 / 建议） | 位置 | 问题 | 处置建议 |\n"
            "|---|---|---|---|---|\n| F1 | 建议 | 内涵一页 行 3 | 可更具体 | 酌改 |\n")


def _v4_rule_exec_receipt(view: str) -> str:
    txt = V.make_execution_receipt_text(str(view)[:2], view)
    out = []
    for line in txt.splitlines():
        if line.startswith("| ") and line.split("|")[1].strip().isdigit():
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            c[2] = "适用"
            c[3] = "受审文件 行 1"
            c[5] = "无"
            line = "| " + " | ".join(c) + " |"
        out.append(line)
    return "\n".join(out) + "\n"


def case_rule_review_plan_and_closure_v4() -> tuple[bool, str]:
    """62 规则复核视图分路不变量、三路方案校验与闭合、T 步视图。"""
    expected = {
        "01": ([f"01-{i:02d}" for i in range(1, 36)] + ["01-40", "01-41", "01-42", "01-43", "01-44"]),
        "02": ([f"02-{i:02d}" for i in range(1, 30)] + ["02-31", "02-32", "02-33", "02-34", "02-35"]),
        "03": ([f"03-{i:02d}" for i in list(range(1, 3)) + list(range(4, 34))]
               + ["03-37"]),
    }
    inv_errs = []
    for rid, acts in expected.items():
        rset = V.parse_rule_set(rid)
        checks = [v for v in rset["views"].values() if v["role"] == "规则核对者"]
        union: set[str] = set()
        for v in checks:
            s = set(v["action_ids"])
            if union & s:
                inv_errs.append(f"{rid} 视图相交 {v['view_id']}")
            union |= s
        if union != set(acts):
            inv_errs.append(f"{rid} 并集差 {len(union ^ set(acts))} 条")
    root, st, sd = _v4_rule_root()
    try:
        r = V.parse_rule_set("03")
        va, vb, vc = (r["views"][x] for x in ("03-R1a", "03-R1b", "03-R1c"))
        rows = (
            f"| C9 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1a；03-04、03-17、03-19 | {len(va['action_ids'])} | 审查回执/C9-R1-审核回执.md |\n"
            f"| C10 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1b；03-23、03-24、03-26 | {len(vb['action_ids'])} | 审查回执/C10-R1-审核回执.md |\n"
            f"| C11 | 规则复核 | R1 | 内涵一页.md:1-40 | 03-R1c；03-28、03-31、03-37 | {len(vc['action_ids'])} | 审查回执/C11-R1-审核回执.md |\n"
        )
        plan = ("# 审查拆分方案（步 2，第 1 轮）\n\n"
                "| 路次 | 类别 | 轮次 | 输入行段 | 判据 | 检查项数 | 回执路径 |\n"
                "|---|---|---|---|---|---|---|\n" + rows + "\n"
                "覆盖清单：\n\n| 产出件或章节 | 覆盖路次 |\n|---|---|\n| 内涵一页 | C9、C10、C11 |\n")
        _v4_write(sd / "审查拆分方案.md", plan)
        e_ok = 模型30.validate_review_plan(st, require_coverage=True)
        _v4_write(sd / "审查拆分方案.md", plan.replace("03-R1a", "01-R1a"))
        e_bad = 模型30.validate_review_plan(st, require_coverage=True)
        _v4_write(sd / "审查拆分方案.md", plan)
        rec = sd / "审查回执"
        rec.mkdir(parents=True, exist_ok=True)
        led, revs = [], []
        for route, view, acts, aid in (
                ("C9", "03-R1a", ["03-04", "03-17", "03-19"], "a1"),
                ("C10", "03-R1b", ["03-23", "03-24", "03-26"], "a2"),
                ("C11", "03-R1c", ["03-28", "03-31", "03-37"], "a3")):
            _v4_write(rec / f"{route}-R1-执行单回执.md", _v4_rule_exec_receipt(view))
            _v4_write(rec / f"{route}-R1-审核回执.md",
                      _v4_rule_receipt("规则复核", route, 1, "12345678", acts, agent=aid))
            led.append({"event": "done", "agent_id": aid, "route": route, "round": 1,
                        "review_class": "规则复核",
                        "receipt": str(rec / f"{route}-R1-审核回执.md")})
            revs.append({"event": "review", "step": "2", "class": "规则复核",
                         "route": route, "round": 1, "agent_id": aid})
        _v4_write(root / ".ai-agent" / "work" / ".运行态" / "子代理台账.jsonl",
                  "\n".join(json.dumps(x, ensure_ascii=False) for x in led) + "\n")
        _v4_write(root / "审查台账.jsonl",
                  "\n".join(json.dumps(x, ensure_ascii=False) for x in revs) + "\n")
        s_ok = 模型30.review_closure(st)
        (rec / "C11-R1-执行单回执.md").unlink()
        s_miss = 模型30.review_closure(st)
        tmanifest = {"model_version": "4.0", "stage_blocks": {"4": ["4", "T-01"]},
                     "steps": [{"id": "T-01", "stage": "正文编写", "outputs": ["内涵一页"]}]}
        _v4_write(root / "manifest.json", json.dumps(tmanifest, ensure_ascii=False))
        tst = {**st, "current_step": "T-01", "step_dir": str(sd)}
        tviews = 模型30.rule_review_views_for_step("T-01", state=tst)
        expect_views = ["01-R1a", "01-R1b", "01-R1c", "01-R1d", "01-R1e",
                        "03-R1a", "03-R1b", "03-R1c"]
        ok = (not inv_errs and not e_ok and bool(e_bad) and s_ok["closed"]
              and not s_miss["closed"] and tviews == expect_views)
        return ok, f"inv={inv_errs[:2]} plan={bool(e_ok)}/{bool(e_bad)} closure={s_ok['closed']}/{s_miss['closed']} tviews={tviews}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    cases = [
        ("1 来源清单 7 阶段 46 步 22 检查点、字段与一步一产出", case_source_list_47),
        ("2 解析表C-1 产出 7 阶段 46 步 22 检查点且拒 3.0 强解析", case_parse_47),
        ("3 六类步骤表、统一句式与角色归属，待读依据不单列", case_six_step_types),
        ("4 旧 3.0 与 2.0 清单保留，4.0 与旧批哈希集隔离", case_old_lists_kept),
        ("5 审计零待办，00 与 10 号准入通过", case_audit_admission),
        ("6 类型绑定 11/11 通过，版本漂移负样被拦", case_bindings_and_drift),
        ("7 十类执行清单由 4.0 基表重合成且路径规范", case_ten_exec_lists),
        ("8 坏表头、旧表误按 4.0 解析、篡改清单均被拦", case_negatives),
        ("9 收口门禁模型 4.0 分支认回执与修改处置记录", case_gate_model4_review),
        ("10 停点审议单：缺议单拒签，无待议写理由可签", case_stop_agenda_required),
        ("11 停点讨论六步：待议不签、答复、回送第二轮、签闭", case_stop_discussion_rounds),
        ("12 模型 4.0 停点卡带议单指针、议项数、轮次与状态", case_stop_gate_v4_card),
        ("13 议单形式扫描：正样过，坏状态与缺表被拦", case_agenda_form_scan),
        ("14 开工关：七件缺件、优秀授权、确认人实名、必读依据代输入、轻量开工停用", case_open_gates_v4),
        ("15 规则修正：route-row 一致、预算实值、必读行段核、管理命令实名", case_rule_fixes_v4),
        ("16 审查前阶段机械预检：正样过，模板缺列与标题形式拦，开关关不跑", case_stage_precheck_v4),
        ("17 步 3、4、5 的可产出到待审查正常推进，预检开时未过被拦", case_stop_transition_steps345_v4),
        ("18 模板骨架：表头与转换声明按登记铺设，模板核对全过且不覆盖已有件", case_template_skeleton_v4),
        ("19 读据跨阶段复用：同指纹沿用旧 read_id，源文件改动即失效", case_read_reuse_v4),
        ("20 读据快照共享：取引句写任务根共用快照，五查按指纹可回溯", case_shared_snapshot_v4),
        ("21 审查拆分方案预填：规则复核路与覆盖清单按视图预填，拆分校验通过", case_prefill_review_plan_v4),
        ("22 机械列工具渲染：生成说明预填产出位置，读据行按研读记录格式出三列", case_mechanical_render_v4),
        ("23 合格级纳入：发卡写骨架不写拆分方案，预检对合格不收 D-5-5", case_hege_scope_v4),
        ("24 入口工具渲染块：按状态与进度渲染产出登记，重复刷新原位替换不重复追加", case_entry_render_v4),
        ("25 第二关表结构核对：预检按规格跑，正样过，判定理由留空被拦", case_table_structure_v4),
        ("26 议单只列未闭议项：移出写无待议理由，卡议项数 0（无待议），签记 closed_items", case_agenda_unclosed_only),
        ("27 议项数只计未闭项：一项移出、一项待议，卡计数 1，未闭未处置拒签", case_agenda_unclosed_count),
        ("28 抽点三段：三类声称各抽一处出单，缺类被拒", case_spot_check_v4),
        ("29 毒样出题按类别取目录：改动清单只抽 T6 至 T8，非法类别拒", case_poison_category_v4),
        ("30 模型 4.0 毒样凭证：D-5-3 回执正样过，篡改毒样包被拦", case_poison_credential_v4),
        ("31 必读并段：同文件重叠、相邻与相差 5 行以内并段，并段后读迹闸全过", case_reading_merge_gate_v4),
        ("32 停点先交议单：议单缺件不发停点卡、不置停点状态，提示先写议单再发卡", case_stop_no_agenda_no_card_v4),
        ("33 写议单后发卡：已通过、到停点且无卡时首出停点卡，状态记待答复", case_stop_agenda_then_card_v4),
        ("34 必改未复核不过步：待复核缺 R2 回执被拦，复核已清零后过步", case_narrow_recheck_v4),
        ("35 读者缺口无授权不过步：缺真读者无授权被拦，豁免授权后过步", case_reader_gap_gate_v4),
        ("36 过程末必改复核：缺 R2 不闭合，已清零闭合，复核后改稿指纹不符不闭合", case_final_recheck_fingerprint_v4),
        ("37 阶段预检扩充：模板骨架新扫描正样过，列名超长与元信息并段被拦", case_precheck_expanded_v4),
        ("38 单字候选处置门：候选有处置则过，缺处置或未填被拦并报覆盖率", case_single_char_gate_v4),
        ("39 判据归属表与视图裁剪：01/02/03 动作逐条有归属，机械子项标明不判", case_judge_attribution_v4),
        ("40 依赖失效：上游改致下游过期并传递，上游回写与断链被拦，收工检查拒过", case_dependency_stale_broken_v4),
        ("41 F1 改稿：验收单与交付说明过期须重算，只替换指纹被拒", case_f1_change_stales_stage7_v4),
        ("42 签后改动：补记白名单放行，实质修改报不符，重签新事件覆盖旧事件", case_signed_after_change_whitelist_v4),
        ("43 AI 视图与代码子项：审查视图不含顶层代码动作，规则核对视图判定型代码子项均已裁剪", case_ai_view_code_subitems_v4),
        ("44 代码子项落点与视图裁剪单源：每条代码层子项有现存落点命令，B.2 裁剪栏与归属表一致", case_code_subitem_landing_v4),
        ("45 清单回填：单字、逐段、数字喻体、读数判留、扫描单写回带稿指纹，稿改后过期拒", case_table_fill_v4),
        ("46 形式关生成器、D-5-8 框架表预填、修改处置表铺骨架与研读记录入预检", case_form_close_and_prefills_v4),
        ("47 五查反偷懒读节内表：薄表与模板理由被拦，模糊雷同只报 WARN", case_anti_laziness_section_v4),
        ("48 4.0 时序核对：取引先于写入发布、开始不早于首条取引、未来时间即红", case_timing_v4),
        ("49 入口登记三处对账、临时目录追踪与展示件清单", case_entry_temp_display_v4),
        ("50 代理改动受审件、正本提前改动与确认前提交", case_agent_write_commit_v4),
        ("51 claim 挂接与引文编号参考文献同步", case_claim_citation_v4),
        ("52 发现入台账与件数关口三处一致", case_ledger_count_v4),
        ("53 相邻文件指针路径与题名文首版本号", case_pointer_title_v4),
        ("54 2-4 料单逐行回查、4-6 读数回填比对与 6-2 喻体量词候选", case_material_reading_v4),
        ("55 回执雷同与空转理由模糊比对先报 WARN 候选", case_fuzzy_receipt_v4),
        ("56 批三拆项：9 条动作各有代码与 AI 子项，落点命令存在", case_attribution_split_v4),
        ("57 语法适配层：快照样例与旧解析逐份一致，围栏内不入表", case_parse_adapter_v4),
        ("58 缺库路径与降级：三库缺库退 2 提示，缺 rapidfuzz 降级，GBK 源件可读", case_missing_lib_and_chardet_v4),
        ("59 引句平移定位与重复句候选：精确与近似报候选，命中与不相干不误报", case_quote_shift_duplicate_v4),
        ("60 jieba 量词悬空与指代五型候选：只出候选，写回清单带候选行", case_jieba_candidates_v4),
        ("61 审查拆分方案视图五项核、审查起手、双回执闭合与待裁行放行", case_view_plan_and_closure_v4),
        ("62 规则复核视图分路不变量、三路方案校验与闭合、T 步视图", case_rule_review_plan_and_closure_v4),
    ]
    bad = 0
    for name, fn in cases:
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, f"异常 {exc}"
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok:
            print("      " + str(detail)[:300])
            bad += 1
    print(f"合计 {len(cases)} 项，通过 {len(cases) - bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
