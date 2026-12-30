#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TC-GJ-36-04 替换后回归用例：对 源 或 替换桩 副本运行同一组回归项并计时。

用法：python 替换回归.py source|stub
输出：一行 JSON（mode、total、passed、failed、elapsed_seconds、failed_items）。
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SRC_BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
SRC_G36 = SRC_BASE / "GJ-36 公共底座程序"
STUB_G36 = HERE / "样例-重做" / "替换桩" / "GJ-36 公共底座程序"
MODS = ["脚本底座", "路径登记", "命令分发", "语法解析", "核查共用", "相似比对", "停点议单", "判据摘录",
        "批次共用", "来源锁", "检测补位", "模板骨架", "段授权模型", "表格回填", "规则集视图", "依赖守卫"]
CALLERS = ["GJ-18/01-写入前查.py", "GJ-18/03-收工检查.py", "GJ-18/04-子代理闸.py",
           "GJ-18/06-提示词前置.py", "GJ-18/07-首动作锁.py"]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def compile_ok(p: Path) -> tuple[bool, str]:
    try:
        compile(p.read_text(encoding="utf-8", errors="replace"), str(p), "exec")
        return True, ""
    except SyntaxError as exc:
        return False, f"{type(exc).__name__}: {exc}"


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "source"
    g36 = STUB_G36 if mode == "stub" else SRC_G36
    t0 = time.perf_counter()
    items: list[tuple[str, bool, str]] = []
    if str(g36) not in sys.path:
        sys.path.insert(0, str(g36))

    # 1 十六模块导入（16）
    for m in MODS:
        try:
            mod = importlib.import_module(m)
            items.append((f"导入 {m}", Path(getattr(mod, "__file__", "")).resolve().is_relative_to(g36.resolve()), ""))
        except Exception as exc:
            items.append((f"导入 {m}", False, f"{type(exc).__name__}: {exc}"))
    # 2 公共底座导入与常量（2）
    try:
        pb = importlib.import_module("公共底座")
        items.append(("导入 公共底座", Path(pb.__file__).resolve().is_relative_to(g36.resolve()), ""))
        items.append(("POLICY_VERSION == 1.3", getattr(pb, "POLICY_VERSION", None) == "1.3",
                      f"实际 {getattr(pb, 'POLICY_VERSION', None)!r}"))
    except Exception as exc:
        pb = None
        items.append(("导入 公共底座", False, f"{type(exc).__name__}: {exc}"))
        items.append(("POLICY_VERSION == 1.3", False, "模块未导入"))

    # 3 纯函数回归（两项模式同期望）
    def check(name, fn, expect):
        try:
            got = fn()
            items.append((name, got == expect, f"期望 {expect!r} 实际 {got!r}"))
        except Exception as exc:
            items.append((name, False, f"{type(exc).__name__}: {exc}"))

    try:
        yf = importlib.import_module("语法解析")
        check("语法解析.split_cells 基本", lambda: yf.split_cells("| a | b |"), ["a", "b"])
        check("语法解析.split_cells 转义竖线", lambda: yf.split_cells("| a \\| b | c |"), ["a | b", "c"])
        check("语法解析.heading_level", lambda: yf.heading_level("### 标题"), 3)
    except Exception as exc:
        items.append(("语法解析回归", False, f"{type(exc).__name__}: {exc}"))
    try:
        hc = importlib.import_module("核查共用")
        check("核查共用.han_count", lambda: hc.han_count("abc 中文 123"), 2)
        check("核查共用.cells_escaped 去竖线", lambda: hc.cells_escaped("| `a` | b |"), ["`a`", "b"])
    except Exception as exc:
        items.append(("核查共用回归", False, f"{type(exc).__name__}: {exc}"))
    try:
        xb = importlib.import_module("相似比对")
        check("相似比对.ratio 相同", lambda: round(float(xb.ratio("abc", "abc")), 6), 1.0)
        check("相似比对.ratio 不同小于 0.6", lambda: xb.ratio("abc", "xyz") < 0.6, True)
    except Exception as exc:
        items.append(("相似比对回归", False, f"{type(exc).__name__}: {exc}"))
    try:
        pc = importlib.import_module("批次共用")
        check("批次共用.confirmer_problem 实名", lambda: pc.confirmer_problem("张三"), "")
        check("批次共用.confirmer_problem 空", lambda: bool(pc.confirmer_problem("")), True)
        check("批次共用.confirmer_problem 泛称", lambda: bool(pc.confirmer_problem("AI")), True)
    except Exception as exc:
        items.append(("批次共用回归", False, f"{type(exc).__name__}: {exc}"))
    try:
        dz = importlib.import_module("段授权模型")
        check("段授权模型.segment_summary 空", lambda: dz.segment_summary({}), "无段授权")
        check("段授权模型.stop_trigger_steps 透传", lambda: dz.stop_trigger_steps({"stop_trigger_steps": {"1": "2"}}), {"1": "2"})
    except Exception as exc:
        items.append(("段授权模型回归", False, f"{type(exc).__name__}: {exc}"))
    if pb is not None:
        check("公共底座.parse_round R2", lambda: pb.parse_round("R2"), 2)
        check("公共底座.parse_round 无数字", lambda: pb.parse_round("无"), None)
        check("公共底座.parse_route_id 规整", lambda: pb.parse_route_id(" c1 "), "C1")
        check("公共底座.is_model_40 真", lambda: pb.is_model_40({"model_version": "4.0"}), True)
        check("公共底座.is_model_40 假", lambda: pb.is_model_40({"model_version": "3.0"}), False)

    # 4 语法编译（不写 pyc）：GJ-36 17 个 + 其余第五批 18 个
    g36_pys = sorted(p for p in g36.glob("*.py"))
    for p in g36_pys:
        ok, err = compile_ok(p)
        items.append((f"编译 GJ-36/{p.name}", ok, err))
    batch5 = []
    for d in sorted(SRC_BASE.iterdir()):
        if d.is_dir() and d.name.startswith("GJ-") and d.name.split()[0] in {f"GJ-{i:02d}" for i in range(23, 36)}:
            batch5 += sorted(p for p in d.rglob("*.py") if "__pycache__" not in p.parts)
    for p in batch5:
        ok, err = compile_ok(p)
        items.append((f"编译 第五批/{p.relative_to(SRC_BASE).as_posix()}", ok, err))

    # 5 调用构件静态核对（5 个文件引用 uses_quality_policy 且文件哈希与扫描基线一致）
    baseline = json.loads((HERE / "替换前哈希.json").read_text(encoding="utf-8"))
    for rel in CALLERS:
        p = SRC_BASE / "GJ-18 九只钩子脚本" / rel.split("/", 1)[1]
        key = p.as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        ref_ok = "uses_quality_policy" in text and "公共底座" in text
        hash_ok = baseline.get(p.resolve().relative_to(ROOT).as_posix()) == sha256(p)
        items.append((f"调用构件 {rel} 引 公共底座.uses_quality_policy 且文件未改", ref_ok and hash_ok,
                      f"ref={ref_ok} hash_unchanged={hash_ok}"))
    # 6 全部构件 .py 未改（与扫描基线比）
    now = {}
    for d in sorted(SRC_BASE.iterdir()):
        if d.is_dir() and d.name.startswith("GJ-"):
            for p in d.rglob("*.py"):
                if "__pycache__" not in p.parts:
                    now[p.resolve().relative_to(ROOT).as_posix()] = sha256(p)
    changed = sorted(k for k in baseline if k in now and baseline[k] != now[k]) + sorted(set(baseline) - set(now)) + sorted(set(now) - set(baseline))
    items.append(("调用构件与源构件 .py 文件未改（与扫描基线比对）", not changed, f"变动 {len(changed)} 个：{changed[:5]}"))

    # 7 替换能力生效核对（不计入回归通过率，另报）
    eff = None
    if pb is not None and hasattr(pb, "uses_quality_policy"):
        try:
            eff = bool(pb.uses_quality_policy({"model_version": "4.0", "quality_policy_version": "1.3"}))
        except Exception as exc:
            eff = f"exception {type(exc).__name__}: {exc}"

    elapsed = time.perf_counter() - t0
    passed = sum(1 for _, ok, _ in items if ok)
    failed = [(n, d) for n, ok, d in items if not ok]
    out = {"mode": mode, "g36_dir": str(g36.relative_to(ROOT)), "total": len(items), "passed": passed,
           "failed": len(failed), "passed_rate": round(passed / len(items) * 100, 2) if items else 0,
           "elapsed_seconds": round(elapsed, 4), "uses_quality_policy_return": eff,
           "failed_items": failed[:20]}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
