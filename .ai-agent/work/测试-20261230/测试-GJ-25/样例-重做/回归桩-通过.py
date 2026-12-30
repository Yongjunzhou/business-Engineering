#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归桩（通过）：全量回归返回不通过项数 0。"""
import json
import sys
from pathlib import Path


sys.stdout.reconfigure(encoding="utf-8")


def main():
    argv = sys.argv[1:]
    log = ""
    if "--log" in argv:
        i = argv.index("--log")
        if i + 1 < len(argv):
            log = argv[i + 1]
    if log:
        Path(log).write_text("回归桩-通过：全量回归不通过项数 0\n", encoding="utf-8")
    print(json.dumps({"ok": True, "通过项数": 0, "不通过项数": 0, "不通过明细": []},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
