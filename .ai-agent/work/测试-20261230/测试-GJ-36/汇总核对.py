# -*- coding: utf-8 -*-
"""重做6：由 核对接口清单 的解析与扫描函数输出 核对汇总.json。"""
import importlib.util, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
spec = importlib.util.spec_from_file_location("hxqd", HERE / "核对接口清单.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
md = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-36 公共底座程序/01-公共底座组件接口清单.md"
caps, facade, module_rows = m.parse_list(md)
facade_sites, module_sites, module_imported, _ = m.scan(m.DEFAULT_BASE)
internal_sites = m.scan_internal(m.DEFAULT_BASE / "GJ-36 公共底座程序")
facade_bad = []
for r in facade:
    listed, partial = m.parse_sites(r["sites_raw"])
    actual = facade_sites.get(r["symbol"], set())
    extra = sorted(listed - actual); missing = sorted(actual - listed)
    if extra or (missing and not partial):
        facade_bad.append(r["symbol"])
mod_rows = [r for r in module_rows if not r["internal"]]
bad_cell_rows = [r["line"] for r in module_rows if len(r["cells"]) != 6]
module_bad = []; module_missing = []
for r in mod_rows:
    listed, partial = m.parse_sites(r["sites_raw"])
    actual = module_sites.get((r["module"], r["symbol"]), set())
    internal = internal_sites.get((r["module"], r["symbol"]), set())
    extra = sorted(listed - actual - internal); missing = sorted(actual - listed)
    if extra: module_bad.append(f'{r["module"]}.{r["symbol"]}')
    if missing and not partial: module_missing.append(f'{r["module"]}.{r["symbol"]}')
listed_pairs = {(r["module"], r["symbol"]) for r in mod_rows}
actual_pairs = set(module_sites)
res = {
 "facade_total": len(facade), "facade_exact": len(facade) - len(facade_bad), "facade_bad": facade_bad,
 "module_rows": len(mod_rows), "module_internal_rows": len(module_rows) - len(mod_rows),
 "all_rows_six_cols": not bad_cell_rows, "bad_cell_rows": bad_cell_rows,
 "module_bad": module_bad, "module_missing": module_missing,
 "actual_pairs": len(actual_pairs), "listed_equals_actual": listed_pairs == actual_pairs,
 "unlisted_pairs": len(actual_pairs - listed_pairs), "listed_not_actual": len(listed_pairs - actual_pairs),
 "coverage_pair_pct": round(len(listed_pairs & actual_pairs) / len(actual_pairs) * 100, 2) if actual_pairs else 0.0,
 "cap_rows": len(caps),
}
(HERE / "核对汇总.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False))
