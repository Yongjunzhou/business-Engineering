# -*- coding: utf-8 -*-
"""运行一条用例命令并把命令、退出码、标准输出与标准错误写入证据文件。
用法：python 跑用例.py <证据文件> -- <命令及参数...>
多条命令追加到同一证据文件时，每次调用写一段。
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    ev = Path(sys.argv[1])
    rest = sys.argv[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    ev.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.run(rest, cwd=str(ROOT), capture_output=True, env=env)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    n = 1
    if ev.is_file():
        n = ev.read_text(encoding="utf-8").count("命令1：") + ev.read_text(encoding="utf-8").count("命令2：") + 1
        n = max(1, sum(1 for i in range(1, 20) if f"命令{i}：" in ev.read_text(encoding="utf-8")) + 1)
    block = (
        f"命令{n}：{' '.join(rest)}\n"
        f"退出码：{proc.returncode}\n"
        f"---STDOUT---\n{out}\n"
        f"---STDERR---\n{err}\n"
    )
    with ev.open("a", encoding="utf-8") as f:
        f.write(block + "\n")
    def safe(s: str) -> str:
        return s.encode(sys.stdout.encoding or "utf-8", errors="replace").decode(sys.stdout.encoding or "utf-8")
    print(safe(f"退出码：{proc.returncode}"))
    if out:
        print(safe(out[:1200]))
    if err:
        print(safe("STDERR: " + err[:800]))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
