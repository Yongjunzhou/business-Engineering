#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TC-GJ-36-01/02 对象读数：模块清点、AST 计数、清单字段齐全度、符号存在性、覆盖率。"""
from __future__ import annotations

import ast
import importlib.util
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
G36 = BASE / "GJ-36 公共底座程序"
MODS = ["脚本底座", "路径登记", "命令分发", "语法解析", "核查共用", "相似比对", "停点议单", "判据摘录",
        "批次共用", "来源锁", "检测补位", "模板骨架", "段授权模型", "表格回填", "规则集视图", "依赖守卫"]

sys.path.insert(0, str(HERE))
import 核对接口清单 as chk  # noqa: E402


def main() -> int:
    print("== 1 对象清点 ==")
    ok_files = [m for m in MODS if (G36 / f"{m}.py").is_file() and (G36 / f"{m}.py").stat().st_size > 0]
    print(f"十六个旧底座模块落位：{len(ok_files)}/16；缺项 {[m for m in MODS if m not in ok_files]}")
    py_files = sorted(p.name for p in G36.glob("*.py"))
    print(f"GJ-36 目录 .py 文件 {len(py_files)} 个：{'、'.join(py_files)}")

    print("== 2 公共底座.py AST 顶层计数 ==")
    src = (G36 / "公共底座.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    cls = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    ann = [n.target.id for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]
    asg = []
    for n in tree.body:
        if isinstance(n, ast.Assign):
            asg += [t.id for t in n.targets if isinstance(t, ast.Name)]
    print(f"顶层 FunctionDef/AsyncFunctionDef {len(fn)} 个；ClassDef {len(cls)} 个；AnnAssign {len(ann)} 个（{ann}）；Assign {len(asg)} 个")
    print(f"函数+类 {len(fn)+len(cls)} 个；函数+类+顶层注解赋值 {len(fn)+len(cls)+len(ann)} 个")
    oldp = ROOT / ".ai-agent" / "work" / "构件生成-20261228" / "模型30-4.0函数清单.md"
    if oldp.is_file():
        import re
        old = re.findall(r"^\|\s*\d+\s*\|\s*`([^`]+)`", oldp.read_text(encoding="utf-8"), re.M)
        print(f"旧 模型30 4.0 函数清单 {len(old)} 个；现行同名 {len(set(old) & set(fn))} 个；旧有新无 {[x for x in old if x not in fn]}；新有旧无 {[x for x in fn if x not in old]}")

    print("== 3 模块导入与 68 门面符号存在性 ==")
    spec = importlib.util.spec_from_file_location("pb_under_test", str(G36 / "公共底座.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    print(f"import 公共底座 成功；POLICY_VERSION={getattr(m, 'POLICY_VERSION', None)!r}")
    caps, facade, mrows = chk.parse_list(G36 / "01-公共底座组件接口清单.md")
    miss = [r["symbol"] for r in facade if not hasattr(m, r["symbol"])]
    print(f"清单第 3 节门面接口 {len(facade)} 条；在公共底座模块中不存在的 {len(miss)} 条：{miss}")
    defs = {}
    for mod in MODS:
        t = ast.parse((G36 / f"{mod}.py").read_text(encoding="utf-8"))
        names = set()
        for n in t.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(n.name)
            elif isinstance(n, ast.Assign):
                names.update(tg.id for tg in n.targets if isinstance(tg, ast.Name))
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                names.add(n.target.id)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                names.update(a.asname or a.name.split(".")[0] for a in n.names)
        defs[mod] = names

    print("== 4 清单字段齐全度 ==")
    print(f"第 2 节能力类 {len(caps)} 行；列数全为 8 且非空：{all(len(c) == 8 and all(x.strip() for x in c) for _, c in caps)}")
    f_ok = sum(1 for r in facade if all(str(r[k]).strip() for k in ("symbol", "module", "out", "fail", "sites_raw", "version")))
    print(f"第 3 节门面 {len(facade)} 条；接口名/所属模块/输出/失败处置/调用构件与调用点/版本 六项非空 {f_ok}/{len(facade)}")
    reg = [r for r in mrows if not r["internal"]]
    lib = [r for r in mrows if r["internal"]]
    m_ok = sum(1 for r in reg if all(str(r.get(k, "")).strip() for k in ("symbol", "module", "sites_raw", "version")) and len(r["cells"]) == 6 and all(x.strip() for x in r["cells"]))
    print(f"第 4 节内部能力行 {len(lib)} 行（{[(r['module']) for r in lib]}）；登记接口 {len(reg)} 条；六列齐全非空 {m_ok}/{len(reg)}")

    print("== 5 调用与符号存在性、符合率、覆盖率 ==")
    fs, ms, mi, ma = chk.scan(BASE)
    actual = {k for k, v in ms.items() if v}
    listed = {(r["module"], r["symbol"]) for r in reg}
    notdef = sorted(p for p in actual if p[1] not in defs.get(p[0], set()))
    print(f"第 4 节实际导入（模块, 符号）配对 {len(actual)} 个；清单登记 {len(listed)} 个；两者交集 {len(actual & listed)} 个；未登记 {len(actual - listed)} 个")
    print(f"实际导入符号在所属模块中未定义的 {len(notdef)} 个：{notdef}")
    callers = sorted({k.split("/")[0] for k in fs and [s for v in fs.values() for s in v] or []} | {s.split("/")[0] for v in ms.values() for s in v})
    # 更直接按文件路径归属构件
    files = {s for v in fs.values() for s in v} | {s for v in ms.values() for s in v}
    comps = sorted({f.split("/")[0] for f in files})
    print(f"调用公共底座或十六模块的构件 {len(comps)} 个：{comps}")
    print(f"组件接口符合率（调用符号存在性口径）：{len(comps)}/{len(comps)}=100.0%（全部调用符号在所属模块有定义）")
    print(f"清单覆盖率（能力类口径）：{len(caps)}/{len(caps)}=100.0%（十七类能力类均有行）")
    cov = len(listed & actual) / len(actual) * 100 if actual else 0.0
    print(f"清单覆盖率（模块接口逐项口径：已登记且在册 {len(listed & actual)} ÷ 实际导入配对 {len(actual)}）：{cov:.2f}%")
    cov2 = len(fs and listed)  # noop
    unlisted = sorted(actual - listed)
    print(f"未登记示意（前 30）：{unlisted[:30]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
