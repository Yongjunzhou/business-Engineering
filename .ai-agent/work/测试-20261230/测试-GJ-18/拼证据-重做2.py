# -*- coding: utf-8 -*-
"""把 读数/<用例编号>.md 的读数段追加到 检查证据/GJ-18/<用例编号>-重做.txt 末尾（同一读数不重复追加）。

用法：python 拼证据-重做.py TC-GJ-18-nn
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
JB = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-18"
EV = ROOT / ".ai-agent" / "work" / "测试-20261230" / "检查证据" / "GJ-18"


def main() -> int:
    case = sys.argv[1]
    read_file = JB / "读数2" / f"{case}.md"
    ev_file = EV / f"{case}-重做2.txt"
    text = read_file.read_text(encoding="utf-8").rstrip("\n")
    cur = ev_file.read_text(encoding="utf-8") if ev_file.is_file() else ""
    marker = f"【{case} 读数】"
    if marker in cur:
        head = cur.split(marker)[0].rstrip("\n")
        ev_file.write_text(head + "\n\n" + marker + "\n" + text + "\n", encoding="utf-8")
    else:
        ev_file.write_text(cur.rstrip("\n") + "\n\n" + marker + "\n" + text + "\n", encoding="utf-8")
    print(f"已拼入 {ev_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
