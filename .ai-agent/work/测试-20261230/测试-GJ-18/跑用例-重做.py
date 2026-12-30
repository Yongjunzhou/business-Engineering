# -*- coding: utf-8 -*-
"""运行一条用例命令并把命令、退出码、标准输出与标准错误写入证据文件。

用法：
  python 跑用例-重做.py <证据文件> [--stdin <载荷文件>] -- <命令及参数...>

在仓库根目录运行；多条命令追加到同一证据文件时，每次调用写一段（命令号自动顺排）。
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def main() -> int:
    ev = Path(sys.argv[1])
    rest = sys.argv[2:]
    stdin_file = None
    if rest and rest[0] == "--stdin":
        stdin_file = Path(rest[1])
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    ev.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    fin = open(stdin_file, "rb") if stdin_file else None
    try:
        proc = subprocess.run(rest, cwd=str(ROOT), stdin=fin, capture_output=True, env=env)
    finally:
        if fin:
            fin.close()
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    n = 1
    if ev.is_file():
        txt = ev.read_text(encoding="utf-8")
        n = max([int(i) for i in range(1, 40) if f"命令{i}：" in txt] + [0]) + 1
    cmd_txt = subprocess.list2cmdline(rest)
    if stdin_file:
        cmd_txt = f"{cmd_txt}   （标准输入重定向自 {stdin_file.as_posix()}）"
    block = (
        f"命令{n}：{cmd_txt}\n"
        f"退出码：{proc.returncode}\n"
        f"---STDOUT---\n{out}\n"
        f"---STDERR---\n{err}\n"
    )
    with ev.open("a", encoding="utf-8") as f:
        f.write(block + "\n")
    print(f"退出码：{proc.returncode}")
    if out:
        print("STDOUT: " + out[:1500])
    if err:
        print("STDERR: " + err[:1000])
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
