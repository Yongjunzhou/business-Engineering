# -*- coding: utf-8 -*-
"""源构件目录与装配体副本逐字节核对：排除 __pycache__ 与 .pyc，比较文件清单与每个文件字节。"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
WORK = Path(__file__).resolve().parent
ASSEMBLY = WORK / "装配体"


def files_of(d: Path) -> dict[str, str]:
    out = {}
    if not d.is_dir():
        return out
    for p in sorted(d.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(d)
        if "__pycache__" in rel.parts or p.suffix == ".pyc":
            continue
        out[rel.as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main() -> int:
    layer = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else str(WORK / "检查证据" / f"{layer}-逐字节核对.txt")
    layer_dir = ASSEMBLY / layer
    rec = json.loads((layer_dir / "集成记录.json").read_text(encoding="utf-8"))
    lines = []
    all_ok = True
    for item in rec["构件落点"]:
        folder = item["落点"].rstrip("/")
        src = files_of(SRC / folder)
        dst = files_of(layer_dir / folder)
        only_src = sorted(set(src) - set(dst))
        only_dst = sorted(set(dst) - set(src))
        diff = sorted(k for k in set(src) & set(dst) if src[k] != dst[k])
        ok = not (only_src or only_dst or diff)
        all_ok = all_ok and ok
        msg = f"{item['构件编号']} 源目录与装配副本逐字节一致：{ok}（{len(src)} 件）"
        if not ok:
            msg += f"；仅源有 {only_src}；仅装配有 {only_dst}；内容不同 {diff}"
        lines.append(msg)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("总体：", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
