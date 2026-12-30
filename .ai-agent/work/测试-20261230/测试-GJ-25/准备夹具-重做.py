#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-25 构件测试用例重做夹具准备：按 61-构件测试用例.md 第 2 章备样例，落 样例-重做/。

只写本作业根内文件，不动仓库源文件与旧样例。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

WORK = Path(__file__).resolve().parent
SAMPLE = WORK / "样例-重做"

TOOL_SRC_README = "# 文档编制工具样例源\n\n样例工具说明，供部署测试用。\n"
TOOL_SRC_RUN = 'print("ok")\n'
OLD_ENV = {
    "平台": "Windows",
    "Python 版本": "3.11.0",
    "Node 版本": "18",
    "维护者": "林明",
    "更新时间": "2026-12-28T10:00:00",
    "跨工程配置项": ["环境登记.json"],
}
NEW_ENV = {
    "平台": "未知",
    "Python 版本": "3.10.0",
    "Node 版本": "",
    "维护者": "新版默认",
    "更新时间": "2026-12-30T09:00:00",
    "跨工程配置项": ["环境登记.json"],
}

STUB_OK = '''#!/usr/bin/env python3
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
        Path(log).write_text("回归桩-通过：全量回归不通过项数 0\\n", encoding="utf-8")
    print(json.dumps({"ok": True, "通过项数": 0, "不通过项数": 0, "不通过明细": []},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

STUB_FAIL = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归桩（不过）：全量回归返回不通过项数 2。"""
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
        Path(log).write_text("回归桩-不过：全量回归不通过项数 2\\n", encoding="utf-8")
    print(json.dumps({"ok": False, "通过项数": 0, "不通过项数": 2,
                      "不通过明细": ["样例-1", "样例-2"]}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    sys.exit(main())
'''


def w(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def wj(p: Path, obj) -> None:
    w(p, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    if SAMPLE.exists():
        shutil.rmtree(SAMPLE)
    SAMPLE.mkdir(parents=True)

    # 合规源 工具源/
    w(SAMPLE / "工具源/README.md", TOOL_SRC_README)
    w(SAMPLE / "工具源/工具/运行.py", TOOL_SRC_RUN)
    w(SAMPLE / "工具源/工具/版本.txt", "v1.0\n")

    # 空目录/
    (SAMPLE / "空目录").mkdir(parents=True)

    # 依赖与许可
    w(SAMPLE / "依赖清单.txt", "pyyaml\n")
    w(SAMPLE / "依赖-含许可外.txt", "pyyaml\nrequests\n")
    wj(SAMPLE / "许可清单.json", {"allowed": ["pyyaml"]})

    # 旧版工程三份
    for name in ("旧版工程", "旧版工程-换入失败", "旧版工程-回归失败"):
        d = SAMPLE / name
        w(d / "README.md", "旧版 v1.0\n")
        w(d / "工具/运行.py", 'print("old")\n')
        wj(d / "环境登记.json", OLD_ENV)
        wj(d / "旧版证据.json", {"版本": "v1.0", "交付记录": "2026-12-28", "证据": "旧版交付记录"})

    # 新版工具
    d = SAMPLE / "新版工具"
    w(d / "README.md", "新版 v1.1\n")
    w(d / "工具/运行.py", 'print("new")\n')
    wj(d / "环境登记.json", NEW_ENV)

    # 规则与回归桩
    w(SAMPLE / "规则-01.md", "# 规则清单\n\n- R-01 样例规则\n")
    w(SAMPLE / "回归桩-通过.py", STUB_OK)
    w(SAMPLE / "回归桩-不过.py", STUB_FAIL)

    # 已发布版本（双远端推送成功、版本发布记录可核）
    d = SAMPLE / "已发布版本"
    w(d / "README.md", "已发布 v1.2\n")
    w(d / "工具/运行.py", 'print("released")\n')
    w(d / "工具/版本.txt", "v1.2\n")
    wj(d / "版本发布记录.json", {
        "版本": "v1.2",
        "发布时间": "2026-12-29T18:00:00",
        "提交": "a1b2c3d4",
        "双远端": {"origin": "a1b2c3d4", "gitee": "a1b2c3d4"},
        "推送结果": "成功",
    })

    # 复制失败目标：目录内已有同名普通文件 工具，与来源目录的 工具/ 冲突
    d = SAMPLE / "复制失败目标"
    d.mkdir(parents=True)
    w(d / "工具", "占位普通文件，与来源目录 工具/ 同名\n")

    # 环境登记变异样例（TC-GJ-25-26）
    del_env = dict(OLD_ENV)
    del_env.pop("维护者", None)
    wj(SAMPLE / "环境登记变异-删项.json", del_env)
    chg_env = dict(OLD_ENV)
    chg_env["Python 版本"] = "0.0.0"
    wj(SAMPLE / "环境登记变异-改字段.json", chg_env)

    # 逐步骤交付记录（DF-88 用例）
    rows20 = []
    steps4 = ["目录复制", "依赖安装", "环境登记", "试编核对"]
    for i in range(20):
        rows20.append({"序号": i + 1, "步骤": steps4[i % 4], "一次通过": True,
                       "时刻": f"2026-12-29T10:{i:02d}:00", "记录": "首次部署对照记录"})
    w(SAMPLE / "逐步骤交付记录-20条.jsonl",
      "\n".join(json.dumps(x, ensure_ascii=False) for x in rows20) + "\n")

    rows_low = []
    for i in range(20):
        rows_low.append({"序号": i + 1, "步骤": "试编核对", "一次通过": i < 18,
                         "时刻": f"2026-12-29T11:{i:02d}:00", "记录": "18 次一次通过，2 次重做"})
    w(SAMPLE / "逐步骤交付记录-低于门槛.jsonl",
      "\n".join(json.dumps(x, ensure_ascii=False) for x in rows_low) + "\n")

    rows_miss = []
    for i in range(17):
        rows_miss.append({"序号": i + 1, "步骤": "依赖安装", "一次通过": True,
                          "时刻": f"2026-12-29T12:{i:02d}:00", "记录": "缺第 18 至 20 条"})
    w(SAMPLE / "逐步骤交付记录-缺3条.jsonl",
      "\n".join(json.dumps(x, ensure_ascii=False) for x in rows_miss) + "\n")

    steps9 = ["目录复制", "依赖安装", "环境登记", "试编核对",
              "备份旧版", "换入新版", "派生件重出", "配置迁移", "全量回归"]
    rows_full = []
    n = 0
    for st in steps9:
        for i in range(20):
            n += 1
            rows_full.append({"序号": n, "步骤": st, "一次通过": True,
                              "时刻": "2026-12-29T13:00:00", "记录": "试运行全量记录"})
    w(SAMPLE / "试运行交付记录-全量.jsonl",
      "\n".join(json.dumps(x, ensure_ascii=False) for x in rows_full) + "\n")

    print(json.dumps({"sample": str(SAMPLE), "ok": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
