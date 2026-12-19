#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型 4.0 回归：三层颗粒度、47 步来源清单、六类步骤、旧批隔离与负样。

用法：
    python 00-文档编制工具/05-执行纪律/06-试样回归/22-模型4.0回归/01-模型4.0回归.py
"""
from __future__ import annotations

import json
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[1]
REPO = TOOL.parents[1]
PARSE13 = TOOL / "01-工作脚本" / "01-命令入口" / "01-清单接入.py"
BIND11 = TOOL / "01-工作脚本" / "01-命令入口" / "11-类型绑定.py"
GUIDE = REPO / "00-文档编制工具" / "00-指南手册" / "00-文档编制通用指南.md"
SRC4 = TOOL / "04-步骤清单" / "00-通用指南" / "03-来源清单-模型4.0.json"
SRC3 = TOOL / "04-步骤清单" / "00-通用指南" / "01-来源清单-模型3.0.json"
SRC2 = TOOL / "04-步骤清单" / "00-通用清单.json"
BIND_DIR = TOOL / "03-判据参数" / "13-类型绑定"
EXEC_ROOT = TOOL / "04-步骤清单"
EXPECTED_PER = [9, 4, 5, 8, 8, 9, 4]
SIX_TYPES = ["内容生成", "过程审查", "文档审查", "规则复核", "决策确认", "机械核对"]
ROLE_ALLOWED = {"主笔", "主笔派助力代理", "读者", "工具与钩子", "独立审查会话"}
SRC4_REL = "04-步骤清单/00-通用指南/03-来源清单-模型4.0.json"
SRC3_REL = "04-步骤清单/00-通用指南/01-来源清单-模型3.0.json"
SRC3_FP = "f3314efb"
SRC2_FP = "4a0ff9f1"

sys.path.insert(0, str(TOOL / "02-脚本底座"))
from 脚本底座 import (  # noqa: E402
    execution_hash_files, manifest_path_for, parse_tables, sha8,
)
import 模型30  # noqa: E402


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
    """1 来源清单：7 阶段 47 步 22 检查点，字段齐，一步一产出，非待读依据步骤。"""
    if not SRC4.is_file():
        return False, "缺 03-来源清单-模型4.0.json"
    d = _src4()
    steps = d.get("steps") or []
    subs = _subs(d)
    cps = _cps(d)
    per = [len(st.get("substeps") or []) for st in steps]
    ok = (d.get("model_version") == "4.0" and d.get("count") == 7
          and len(steps) == 7 and len(subs) == 47 and len(cps) == 22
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
    """2 解析表C-1 产出 7 阶段 47 步 22 检查点；现行 4.0 表显式 3.0 被拒。"""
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
              and len(_subs(data)) == 47 and len(_cps(data)) == 22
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
        and (by_id.get("4-8") or {}).get("role") == "独立审查会话" \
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
          and "02-脚本底座/legacy20.py" in f2
          and "02-脚本底座/legacy20.py" not in f3
          and "02-脚本底座/legacy20.py" not in f4
          and manifest_path_for(GUIDE).name == "03-来源清单-模型4.0.json"
          and 模型30.is_v3({"model_version": "3.0"})
          and 模型30.is_v3({"model_version": "4.0"})
          and not 模型30.is_v3({"model_version": "2.0"}))
    return ok, (f"3.0={_norm_sha8(SRC3) if SRC3.is_file() else '无'} 2.0={_norm_sha8(SRC2) if SRC2.is_file() else '无'} "
                f"sets={len(f3)}/{len(f2)}/{len(f4)}")


def case_audit_admission() -> tuple[bool, str]:
    """5 清单审计零待办；00 通用指南与 10 报告手册执行清单准入通过。"""
    r1 = run([PARSE13, "审计"])
    out1 = r1.stdout or ""
    ok1 = r1.returncode == 0 and "待办 0" in out1 and "现行 11" in out1
    r2 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", SRC4])
    ok2 = r2.returncode == 0 and "准入通过" in (r2.stdout or "")
    m10 = EXEC_ROOT / "10-报告手册" / "03-执行清单.json"
    r3 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", m10])
    ok3 = r3.returncode == 0 and "准入通过" in (r3.stdout or "")
    return ok1 and ok2 and ok3, f"audit={r1.returncode} adm00={r2.returncode} adm10={r3.returncode}"


def case_bindings_and_drift() -> tuple[bool, str]:
    """6 类型绑定 10/10 通过；source_list 版本漂移与缺确认人的负样被拦。"""
    r = run([BIND11, "校验", "--all"])
    out = r.stdout or ""
    ok = r.returncode == 0 and out.count("[通过]") == 10
    b09 = BIND_DIR / "09-报告手册.json"
    d09 = json.loads(b09.read_text(encoding="utf-8")) if b09.is_file() else {}
    ok = ok and str((d09.get("source_list") or {}).get("model_version")) == "3.0"
    tmp = Path(tempfile.mkdtemp(prefix="m40-bind-"))
    try:
        bad = tmp / "09-报告手册.json"
        d = json.loads(b09.read_text(encoding="utf-8"))
        d["source_list"]["model_version"] = "4.0"
        bad.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        rb = run([BIND11, "校验", "--binding", bad])
        ok = ok and rb.returncode != 0 and "model_version" in ((rb.stdout or "") + (rb.stderr or ""))
        return ok, f"all={r.returncode} passed={out.count('[通过]')} drift={rb.returncode}"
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
        base_subs = [s for st in (d.get("steps") or []) if str(st.get("id")) in {str(i) for i in range(1, 8)}
                     for s in (st.get("substeps") or [])]
        good = (d.get("model_version") == "4.0"
                and str((d.get("guide") or {}).get("fp") or "") == sha8(GUIDE)
                and base.get("fp") == sha8(GUIDE) and base.get("steps") == 7
                and tb.get("binding_fp") == sha8(b)
                and "\\" not in str(tb.get("binding_path") or "")
                and len(base_subs) == 47
                and all(s.get("criteria_ref") and len(s.get("outputs") or []) == 1 for s in base_subs))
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
        tampered = tmp / "03-来源清单-模型4.0.json"
        d = _src4()
        d["guide"]["fp"] = "deadbeef"
        tampered.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        cl = SRC4.parent / "准入清单.json"
        r3 = run([PARSE13, "准入", "--guide", GUIDE, "--manifest", tampered, "--checklist", cl])
        ok3 = r3.returncode != 0 and "第七条" in ((r3.stdout or "") + (r3.stderr or ""))
        return ok1 and ok2 and ok3, f"bad={r1.returncode} old4={r2.returncode} tamper={r3.returncode}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_gate_model4_review() -> tuple[bool, str]:
    """9 收口门禁模型 4.0 分支：认本类审查回执与修改处置记录，不要求 reviewer 五查。"""
    import importlib.util as _iu
    p = TOOL / "01-工作脚本" / "02-脚本实现" / "09-收口维护引擎.py"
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
        st = {"model_version": "4.0", "grade": "良好"}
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


def main() -> int:
    cases = [
        ("1 来源清单 7 阶段 47 步 22 检查点、字段与一步一产出", case_source_list_47),
        ("2 解析表C-1 产出 7 阶段 47 步 22 检查点且拒 3.0 强解析", case_parse_47),
        ("3 六类步骤表、统一句式与角色归属，待读依据不单列", case_six_step_types),
        ("4 旧 3.0 与 2.0 清单保留，4.0 与旧批哈希集隔离", case_old_lists_kept),
        ("5 审计零待办，00 与 10 号准入通过", case_audit_admission),
        ("6 类型绑定 10/10 通过，版本漂移负样被拦", case_bindings_and_drift),
        ("7 十类执行清单由 4.0 基表重合成且路径规范", case_ten_exec_lists),
        ("8 坏表头、旧表误按 4.0 解析、篡改清单均被拦", case_negatives),
        ("9 收口门禁模型 4.0 分支认回执与修改处置记录", case_gate_model4_review),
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
