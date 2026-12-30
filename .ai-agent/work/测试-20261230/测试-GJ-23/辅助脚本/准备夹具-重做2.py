# -*- coding: utf-8 -*-
"""TC-GJ-23 重做2夹具准备：按 61-构件测试用例.md 第 2 章备 样例-重做2/。"""
from pathlib import Path

SH = Path(__file__).resolve().parent.parent
S = SH / "样例-重做2"
for d in (S, S / "派生件", S / "派生件-缺1", S / "空目录"):
    d.mkdir(parents=True, exist_ok=True)

(S / "规则-01.md").write_text(
    "# 规则-01 规则正本样例\n\n"
    "| 项目 | 内容 |\n|---|---|\n"
    "| 规则编号 | RULE-01 |\n"
    "| 规则版本 | v1.0 |\n"
    "| 生效日期 | 2026-12-29 |\n\n"
    "- R-01 文档正文只写现在是什么。\n"
    "- R-02 交叉引用不作主干谓语。\n",
    encoding="utf-8", newline="\n")

# TC-GJ-23-22 变异样例：改写 1 处约定字段（规则版本 v1.0 → v1.0-变异）
(S / "规则-01-变异.md").write_text(
    "# 规则-01 规则正本样例（变异）\n\n"
    "| 项目 | 内容 |\n|---|---|\n"
    "| 规则编号 | RULE-01 |\n"
    "| 规则版本 | v1.0-变异 |\n"
    "| 生效日期 | 2026-12-29 |\n\n"
    "- R-01 文档正文只写现在是什么。\n"
    "- R-02 交叉引用不作主干谓语。\n",
    encoding="utf-8", newline="\n")

(S / "派生件" / "派生件-A.md").write_text("# 派生件 A\n\n第一份派生件样例。\n", encoding="utf-8", newline="\n")
(S / "派生件" / "派生件-B.md").write_text("# 派生件 B\n\n第二份派生件样例。\n", encoding="utf-8", newline="\n")
(S / "派生件-缺1" / "派生件-A.md").write_text("# 派生件 A\n\n第一份派生件样例。\n", encoding="utf-8", newline="\n")

STUB_HEAD = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量回归桩（{kind}）：按 61 第 2 章，输出含通过项数、不通过项数与不通过明细的 JSON。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]


def opt(name: str) -> str:
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else ""


batch = opt("--batch")
rules = opt("--rules")
log = opt("--log")
data = {json.dumps(passed, ensure_ascii=False)} if False else {payload}
if log:
    p = Path(log)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(LOG_TEXT, encoding="utf-8", newline="\\n")
    # 记下收到的请求参数，供 TC-GJ-23-17/18 证据核对
    with open(p.parent / "回归桩调用记录.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"桩": "{kind}", "argv": args}, ensure_ascii=False) + "\\n")
print(json.dumps(data, ensure_ascii=False))
sys.exit({code})
'''

payload_pass = ('{"通过项数": 44, "不通过项数": 0, "不通过明细": [], "回归日志路径": log, '
                '"日志路径": log, "退出码": 0}')
payload_fail = ('{"通过项数": 42, "不通过项数": 2, '
                '"不通过明细": [{"用例": "TC-失败-01", "说明": "回归桩-不过 故意失败 1"}, '
                '{"用例": "TC-失败-02", "说明": "回归桩-不过 故意失败 2"}], '
                '"回归日志路径": log, "日志路径": log, "退出码": 1}')

log_pass = ('"全量回归日志（回归桩-通过）\\n"\n    "批次：" + batch + "；规则清单：" + rules + "\\n"\n'
            '    "通过 44 项，不通过 0 项\\n"')
log_fail = ('"全量回归日志（回归桩-不过）\\n"\n    "批次：" + batch + "；规则清单：" + rules + "\\n"\n'
            '"通过 42 项，不通过 2 项；不通过明细：TC-失败-01、TC-失败-02\\n"')

for kind, payload, log_text, code in (
    ("通过", payload_pass, log_pass, 0),
    ("不过", payload_fail, log_fail, 1),
):
    src = STUB_HEAD.replace("{kind}", kind).replace("{payload}", payload) \
        .replace("{code}", str(code)).replace("LOG_TEXT", log_text) \
        .replace("data = {json.dumps(passed, ensure_ascii=False)} if False else ", "data = ")
    (S / f"回归桩-{kind}.py").write_text(src, encoding="utf-8", newline="\n")
print("夹具已备：", S)
