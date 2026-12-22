#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行期封闭回归：静态扫描零命中；隔离正本后走完建卡、读写、五查、收工与门禁。

静态扫描：运行期命令、钩子、底座与十二本清单的必读依据不得出现 01 至 04 设计正本路径。
隔离样例：临时把 01 至 04 四层设计正本改名藏起，用模型 4.0 夹具跑 开工、取引句、写产出、
五查、收工检查与门禁门；断言不因缺正本报错，且门禁的规则模型与追溯锚两项闭合。
退出码：0 全过；1 有不符合。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
import 判据摘录  # noqa: E402

DESIGN_LAYERS = ("01-相关方需求", "02-系统需求", "03-系统架构", "04-概要设计")
FORBIDDEN = ("00-指南手册",) + DESIGN_LAYERS
HIDDEN_SUFFIX = ".__closure_hidden__"
GUIDE = REPO / "00-文档编制工具" / "02-系统需求" / "00-文档编制作业指南.md"
CMD = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
ENGINE = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现"
EXEC_ROOT = TOOL / "20-判据资料" / "04-步骤清单"
BIND = TOOL / "20-判据资料" / "03-判据参数" / "13-类型绑定" / "01-研究报告.json"
EXEC_MANIFEST = EXEC_ROOT / "11-研究报告" / "03-执行清单.json"
SRC4 = EXEC_ROOT / "00-作业指南" / "03-来源清单-模型4.0.json"

RUNTIME_ENGINES = [
    "02-批次管理引擎.py", "03-取证发布引擎.py", "04-五查总跑引擎.py",
    "05-证据核对引擎.py", "06-结构核对引擎.py", "07-形式扫描引擎.py",
    "08-审查抽检引擎.py", "09-收口维护引擎.py", "10-发布代理引擎.py",
    "11-承重核对引擎.py", "12-过程主张引擎.py", "15-工作项引擎.py",
    "16-确认登记引擎.py", "17-提交文档引擎.py",
]


def _env() -> dict:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    return env


def _run(args, *, cwd: Path | None = None, input_text: str | None = None,
         timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable] + [str(x) for x in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_env(), cwd=str(cwd) if cwd else None, input=input_text,
        timeout=timeout,
    )


def _out(r: subprocess.CompletedProcess) -> str:
    return (r.stdout or "") + "\n" + (r.stderr or "")


def _walk_required(obj, out: list[dict]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "required_reading" and isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        out.append(item)
            else:
                _walk_required(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_required(v, out)


def check_static_scan() -> tuple[bool, str]:
    """运行期代码零命中；十二本清单必读依据均指实现方案内摘录且行段有效。"""
    hits: list[str] = []
    files = (list((TOOL / "10-运行程序" / "02-脚本底座").glob("*.py"))
             + list((TOOL / "10-运行程序" / "05-钩子脚本").glob("*.py"))
             + [ENGINE / n for n in RUNTIME_ENGINES])
    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except Exception:
            continue
        if any(x in text for x in FORBIDDEN):
            hits.append(f.name)
    manifests = [SRC4] + sorted(EXEC_ROOT.glob("*/03-执行清单.json"))
    bad_paths: list[str] = []
    bad_ranges: list[str] = []
    total = 0
    for mp in manifests:
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            bad_paths.append(f"{mp.name}:读不了")
            continue
        reqs: list[dict] = []
        _walk_required(data, reqs)
        for req in reqs:
            total += 1
            rel = str(req.get("path") or "").replace("\\", "/")
            if any(x in rel for x in FORBIDDEN) or not rel.startswith("00-文档编制工具/05-实现方案/"):
                bad_paths.append(f"{mp.parent.name}:{rel}")
                continue
            p = REPO / rel
            if not p.is_file():
                bad_paths.append(f"{mp.parent.name}:缺 {rel}")
                continue
            try:
                n = len(p.read_text(encoding="utf-8").splitlines())
                a, b = int(req.get("start")), int(req.get("end"))
            except (TypeError, ValueError):
                bad_ranges.append(f"{mp.parent.name}:{rel}")
                continue
            if not (1 <= a <= b <= n):
                bad_ranges.append(f"{mp.parent.name}:{rel} {a}-{b}/{n}")
    ok = not hits and not bad_paths and not bad_ranges and total > 0
    detail = f"code_hits={hits[:3]} paths={bad_paths[:2]} ranges={bad_ranges[:2]} readings={total}"
    return ok, detail


def _entry_fixture() -> Path:
    """造模型 4.0 开工夹具；依据登记指纹取摘录索引，不读设计正本。"""
    root = Path(tempfile.mkdtemp(prefix="closure-")).resolve()
    (root / "10-入口").mkdir()
    rec = 判据摘录.source_record(GUIDE)
    fp = str((rec or {}).get("fp") or "")
    stop_rows = "\n".join(
        f"| {s} | {'最终验收' if s == '7' else '中间停点'} | 停 | | 确认人 | 展示 | 无 | "
        f"停点台账 | {'验收' if s == '7' else '关口'} | | |" for s in ("1", "7"))
    manifest_fp = hashlib.sha256(
        EXEC_MANIFEST.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
    (root / "10-入口" / "00-入口文件.md").write_text(
        "# 入口文件\n\n## 表A-1 入口页\n\n| 栏目 | 填写内容 |\n|---|---|\n"
        "| 所写文档 | 测试文档 |\n| 七样参数 | 见下表 七样参数 |\n"
        "| 阶段产出表 | 见下表 阶段产出表 |\n| 依据登记 | 见下表 依据登记 |\n"
        "| 等级登记 | 见下表 等级登记 |\n| 风险登记 | 见下表 风险登记 |\n"
        "| 停点清单 | 见下表 停点清单 |\n"
        "| 预算与范围 | 可用时间：1 天；可验证步数：7；质量上限：良好 |\n"
        "| 步骤清单冻结回执 | 见下表 步骤清单冻结回执 |\n\n"
        "## 七样参数\n\n| 参数名称 | 填写内容 |\n|---|---|\n"
        "| 所写文档 | 测试文档 |\n| 上位依据 | 00 号作业指南 |\n"
        "| 原料 | 无 |\n| 结构模板 | 研究报告模板 |\n"
        "| 角色 | 主笔、确认人 |\n| 特有判据 | 无 |\n| 裁剪 | 无 |\n\n"
        "## 阶段产出表\n\n| 阶段 | 交付内容 | 存放位置 | 判定依据 | 证据材料 |\n"
        "|---|---|---|---|---|\n| 1 目的确立 | 题旨与依据 | 工作件 | 6.1 | 展示件 |\n\n"
        "## 依据登记\n\n| 文件名 | 版本 | 指纹 | 登记时间 |\n|---|---|---|---|\n"
        f"| 00-文档编制工具/02-系统需求/00-文档编制作业指南.md | 现行 | {fp} | 2026-12-22 |\n\n"
        "## 等级登记\n\n| 项目 | 内容 |\n|---|---|\n"
        "| 质量等级 | 良好 |\n| 依据 | 测试 |\n| 确认人 | 测试人 |\n\n"
        "## 风险登记\n\n| 项目 | 内容 |\n|---|---|\n"
        "| 风险级 | 中 |\n| 依据 | 测试 |\n| 确认人 | 测试人 |\n\n"
        "## 停点清单\n\n| 位置 | 类型 | 停点判定 | 停点集合 | 触发条件 | 确认角色 | "
        "展示内容 | 议单 | 记录落点 | 授权事件 | 实名记录 | 结果件指纹 |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|\n" + stop_rows + "\n\n"
        "## 步骤清单冻结回执\n\n| 项目 | 内容 |\n|---|---|\n"
        "| 清单 | 04-步骤清单/11-研究报告/03-执行清单.json |\n"
        f"| 清单指纹 | {manifest_fp} |\n"
        "| 确认人 | 测试人 |\n| 确认日期 | 2026-12-22 |\n",
        encoding="utf-8")
    return root


def check_isolated_flow() -> tuple[bool, str]:
    """藏起 01 至 04 四层设计正本，跑通开工、读据、写产出、五查、收工与门禁。"""
    design_root = REPO / "00-文档编制工具"
    moved: list[tuple[Path, Path]] = []
    for name in DESIGN_LAYERS:
        src, dst = design_root / name, design_root / (name + HIDDEN_SUFFIX)
        if dst.exists() and not src.exists():
            dst.rename(src)
    root = _entry_fixture()
    try:
        for name in DESIGN_LAYERS:
            src, dst = design_root / name, design_root / (name + HIDDEN_SUFFIX)
            if src.exists():
                src.rename(dst)
                moved.append((src, dst))
        r_open = _run([CMD / "02-批次管理.py", "开工",
                       "--guide", GUIDE, "--route-row", "研究报告",
                       "--binding", BIND, "--profile", "doc-authoring",
                       "--batch", "closure", "--task-root", root,
                       "--output", root / "产出文档.md", "--manifest", EXEC_MANIFEST,
                       "--confirmer", "用户"])
        state_p = root / "批次状态.json"
        state = json.loads(state_p.read_text(encoding="utf-8")) if state_p.is_file() else {}
        step_dir = Path(str(state.get("step_dir") or ""))
        ok_open = (r_open.returncode == 0 and bool(state.get("active"))
                   and (step_dir / "路由卡.md").is_file()
                   and "Traceback" not in _out(r_open))
        if not ok_open or not step_dir.is_dir():
            return False, f"open={r_open.returncode} {_out(r_open).strip()[-200:]}"
        # 读：对第一步全部必读依据取引句留读迹
        manifest = json.loads(EXEC_MANIFEST.read_text(encoding="utf-8"))
        step1 = next((s for s in manifest.get("steps", []) if str(s.get("id")) == "1"), {})
        reads_ok = True
        read_detail = ""
        for req in step1.get("required_reading") or []:
            rel = str(req.get("path") or "")
            lines = f"{req.get('start')}-{req.get('end')}"
            rr = _run([CMD / "03-取证发布.py", "取引句", "--step", "1",
                       "--file", rel, "--lines", lines,
                       "--for", str(req.get("purpose") or "必读"),
                       "--task-root", root])
            if rr.returncode != 0:
                reads_ok = False
                read_detail = f"{rel}:{lines} rc={rr.returncode} {_out(rr).strip()[-120:]}"
                break
        events_p = root / "取证事件.jsonl"
        has_read = events_p.is_file() and '"event": "read"' in events_p.read_text(encoding="utf-8")
        # 写产出
        if step_dir.is_dir():
            (step_dir / "题旨与依据.md").write_text(
                "# 题旨与依据\n\n无正本隔离样例的试写产出。\n", encoding="utf-8")
        wrote = (step_dir / "题旨与依据.md").is_file()
        # 五查
        r_five = _run([CMD / "04-五查总跑.py", "总跑", step_dir,
                       "--mode", "strict", "--profile", "doc-authoring",
                       "--batch", "closure", "--no-09"])
        out_five = _out(r_five)
        ok_five = ("批次合计" in out_five and "Traceback" not in out_five
                   and not any(x in out_five for x in FORBIDDEN) and "指南不存在" not in out_five)
        # 收工检查（Stop 钩子）
        payload = json.dumps({"session_id": "test", "cwd": str(root),
                              "hook_event_name": "Stop"}, ensure_ascii=False)
        r_stop = _run([TOOL / "10-运行程序" / "05-钩子脚本" / "03-收工检查.py"],
                      cwd=root, input_text=payload)
        out_stop = _out(r_stop)
        ok_stop = (r_stop.returncode != 3 and "Traceback" not in out_stop
                   and "指南不存在" not in out_stop
                   and not any(x in out_stop for x in FORBIDDEN))
        # 门禁
        r_gate = _run([CMD / "09-收口维护.py", "门禁", "--task-root", root,
                       "--batch", "closure", "--manifest", EXEC_MANIFEST], timeout=180)
        out_gate = _out(r_gate)
        ok_gate = ("Traceback" not in out_gate and "指南不存在" not in out_gate
                   and not any(x in out_gate for x in FORBIDDEN)
                   and "规则模型未闭合" not in out_gate
                   and "追溯锚未闭合" not in out_gate
                   and ("门禁未通过" in out_gate or "门禁通过" in out_gate
                        or r_gate.returncode in (0, 1)))
        ok = (ok_open and reads_ok and has_read and wrote and ok_five and ok_stop and ok_gate)
        detail = (f"open={r_open.returncode} reads={reads_ok}{('['+read_detail+']') if read_detail else ''} "
                  f"read_evt={has_read} wrote={wrote} five={r_five.returncode} "
                  f"stop={r_stop.returncode} gate={r_gate.returncode}")
        return ok, detail
    finally:
        for src, dst in reversed(moved):
            if dst.exists() and not src.exists():
                dst.rename(src)
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    bad = 0
    ok1, detail1 = check_static_scan()
    print(f"{'PASS' if ok1 else 'FAIL'}  静态扫描  {detail1}")
    if not ok1:
        bad += 1
    ok2, detail2 = check_isolated_flow()
    print(f"{'PASS' if ok2 else 'FAIL'}  隔离样例走完  {detail2}")
    if not ok2:
        bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
