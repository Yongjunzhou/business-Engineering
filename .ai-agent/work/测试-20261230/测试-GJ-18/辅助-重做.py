# -*- coding: utf-8 -*-
"""GJ-18 重做用例辅助核对脚本。

子命令：
  快照 <目录> <输出json>                 逐文件记相对路径、字节数与 sha256
  比快照 <前json> <后json>               打印新增、改动、删除文件，并列出新增文件内容首行
  台账快照 <jsonl路径> <输出json>         记行数与逐行原文
  台账比 <前json> <后json> [关键词]        打印前后行数、新增行；给关键词时标注命中新增行
  挂接表 <md文件>                        解析第 1 节挂接表：数据行数、钩子文件、重复处数
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_snapshot(d: Path, out: Path) -> None:
    data = {}
    for p in sorted(d.rglob("*")):
        if p.is_file():
            rel = p.relative_to(d).as_posix()
            data[rel] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"快照目录：{d}")
    print(f"文件数：{len(data)}")
    for k in data:
        print(f"  {k}  bytes={data[k]['bytes']}  sha256[:16]={data[k]['sha256'][:16]}")


def cmd_diff(a: Path, b: Path) -> None:
    A = json.loads(a.read_text(encoding="utf-8"))
    B = json.loads(b.read_text(encoding="utf-8"))
    added = sorted(set(B) - set(A))
    removed = sorted(set(A) - set(B))
    changed = sorted(k for k in set(A) & set(B) if A[k]["sha256"] != B[k]["sha256"])
    base = None
    for p in (a, b):
        for cand in (Path(json.loads(p.read_text(encoding="utf-8")).get("__dir__", "")) if False else None,):
            pass
    print(f"前文件数：{len(A)}；后文件数：{len(B)}")
    print(f"新增：{len(added)} 个 {added}")
    print(f"改动：{len(changed)} 个 {changed}")
    print(f"删除：{len(removed)} 个 {removed}")
    for k in added:
        print(f"  新增文件 {k}（bytes={B[k]['bytes']}）")
    for k in changed:
        print(f"  改动文件 {k}：sha256[:16] {A[k]['sha256'][:16]} → {B[k]['sha256'][:16]}")
    if not added and not removed and not changed:
        print("前后全部一致")


def cmd_ledger_snapshot(p: Path, out: Path) -> None:
    lines = []
    if p.is_file():
        lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    out.write_text(json.dumps({"path": str(p), "count": len(lines), "lines": lines},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"台账：{p}")
    print(f"行数：{len(lines)}")


def cmd_ledger_diff(a: Path, b: Path, keyword: str = "") -> None:
    A = json.loads(a.read_text(encoding="utf-8"))
    B = json.loads(b.read_text(encoding="utf-8"))
    print(f"台账：{B.get('path')}")
    print(f"行数：{A['count']} → {B['count']}（新增 {B['count'] - A['count']} 行）")
    old = A["lines"]
    new = B["lines"]
    added = new[len(old):] if new[:len(old)] == old else [x for x in new if x not in old]
    for i, ln in enumerate(added, 1):
        tag = f"  [命中关键词：{keyword}]" if keyword and keyword in ln else ""
        print(f"  新增行 {i}：{ln}{tag}")
    if keyword:
        hits = [ln for ln in new if keyword in ln]
        print(f"含关键词「{keyword}」的现台账行数：{len(hits)}")
    if not added:
        print("无新增行")


def cmd_hook_table(md: Path) -> None:
    text = md.read_text(encoding="utf-8")
    m = re.search(r"^## 1[^\n]*\n(.*?)(?=^## 2|\Z)", text, flags=re.M | re.S)
    seg = m.group(1) if m else text
    rows = []
    for ln in seg.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not cells or not re.fullmatch(r"\d+", cells[0]):
            continue
        fm = re.search(r"`([^`]+\.py)`", cells[1]) if len(cells) > 1 else None
        if fm:
            rows.append({"序号": cells[0], "钩子文件": fm.group(1),
                         "会话事件": cells[2] if len(cells) > 2 else ""})
    names = [r["钩子文件"] for r in rows]
    dup = {}
    for n in names:
        dup[n] = dup.get(n, 0) + 1
    dups = {k: v for k, v in dup.items() if v > 1}
    dup_places = sum(v - 1 for v in dups.values())
    print(f"挂接表：{md}")
    print(f"数据行数：{len(rows)}")
    for r in rows:
        print(f"  {r['序号']} | {r['钩子文件']} | {r['会话事件']}")
    print(f"不同钩子数：{len(set(names))}")
    print(f"重复钩子文件：{dups if dups else '无'}")
    print(f"重复挂接处数：{dup_places}")


def cmd_grep_lines(p: Path, pattern: str) -> None:
    text = p.read_text(encoding="utf-8", errors="replace")
    rx = re.compile(pattern)
    print(f"文件：{p}")
    hits = 0
    for i, ln in enumerate(text.splitlines(), 1):
        if rx.search(ln):
            hits += 1
            print(f"  {p.name}:{i}: {ln}")
    print(f"命中行数：{hits}")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "快照":
        cmd_snapshot(Path(sys.argv[2]), Path(sys.argv[3]))
    elif cmd == "比快照":
        cmd_diff(Path(sys.argv[2]), Path(sys.argv[3]))
    elif cmd == "台账快照":
        cmd_ledger_snapshot(Path(sys.argv[2]), Path(sys.argv[3]))
    elif cmd == "台账比":
        cmd_ledger_diff(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "")
    elif cmd == "挂接表":
        cmd_hook_table(Path(sys.argv[2]))
    elif cmd == "行匹配":
        cmd_grep_lines(Path(sys.argv[2]), sys.argv[3])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
