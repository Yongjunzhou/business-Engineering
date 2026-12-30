# -*- coding: utf-8 -*-
"""GJ-18 重做用例步骤 1、2 接收与核对读数：写 检查证据/GJ-18/00-接收与核对-重做2.txt。"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230"
JB = WORK / "测试-GJ-18"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-18 九只钩子脚本"
SAMPLE = JB / "样例-重做2"
OUT = WORK / "检查证据" / "GJ-18" / "00-接收与核对-重做2.txt"

NAMES = [
    "00-会话启动.py", "01-写入前查.py", "02-写入后查.py", "03-收工检查.py",
    "04-子代理闸.py", "05-子代理收工.py", "06-提示词前置.py", "07-首动作锁.py",
    "08-工具前置.py", "_钩子共用.py", "01-钩子挂接说明.md",
    "00-构件说明.md", "60-构件测试规程.md", "61-构件测试用例.md",
]
REQ_FIX = [
    "任务根-活动批次", "任务根-缺清单", "任务根-红牌未闭", "任务根-段授权对不上",
    "任务根-段授权对不上-B", "任务根-段授权对不上-C", "任务根-冻结失效",
    "任务根-停点未签", "子代理任务根", "拆分单-样例.md", "读入样例.md",
    "挂接表-重复.md", "档型-检查失败.json", "副本", "载荷",
]
REQ_PAYLOAD = [
    "会话启动.json", "提示词前置.json", "写入-合规.json", "写入-正本未发布.json",
    "写入后查-检查失败.json", "写入-红牌未闭.json", "写入-段授权对不上.json",
    "写入-停点未签.json", "子代理闸-有效.json", "子代理闸-缺路.json",
    "写入-台账-取证事件-jsonl.json", "写入-台账-批次状态-json.json",
    "写入-台账-红牌台账-jsonl.json", "写入-台账-停点台账-jsonl.json",
    "写入-正本-定稿.json", "写入-正本-正文.json", "写入-正本-正文二稿.json",
    "写入-冻结-批次管理.json", "写入-冻结-五查.json", "写入-冻结-形式扫描.json",
    "写入-合规1.json", "写入-合规2.json", "写入-合规3.json", "写入-合规4.json", "写入-合规5.json",
    "写入-红线1.json", "写入-红线2.json", "写入-红线3.json",
    "写入-越段1.json", "写入-越段2.json", "写入-越段3.json",
    "写入-冻结1.json", "写入-冻结2.json", "写入-冻结3.json",
]


def ver_of(md: Path) -> str:
    text = md.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"版本号\s*[：:]?\s*(v\d+(?:\.\d+)?)", text)
    return m.group(1) if m else ""


def main() -> int:
    lines = []
    lines.append("核对对象：" + str(COMP))
    lines.append("")
    lines.append("一、接收对象（60 §3.2）")
    missing, empty = [], []
    for n in NAMES:
        p = COMP / n
        ok = p.is_file()
        sz = p.stat().st_size if ok else 0
        lines.append(f"{n}：存在={ok}，字节={sz}")
        if not ok:
            missing.append(n)
        elif sz == 0:
            empty.append(n)
    lines.append(f"缺项：{'、'.join(missing) if missing else '无'}；空文件：{'、'.join(empty) if empty else '无'}")
    t61 = (COMP / "61-构件测试用例.md").read_text(encoding="utf-8", errors="replace")
    ids = re.findall(r"用例编号：(TC-GJ-18-(\d+))", t61)
    nums = [int(x[1]) for x in ids]
    lines.append(f"61 用例编号条数：{len(ids)}；连续 01-{len(ids):02d} = {nums == list(range(1, len(ids) + 1))}")
    lines.append("")
    lines.append("二、核对输入与版本（60 §3.3）")
    lines.append(f"00-构件说明 版本号：{ver_of(COMP / '00-构件说明.md')}")
    lines.append(f"61-构件测试用例 版本号：{ver_of(COMP / '61-构件测试用例.md')}")
    for base in ("DF-39", "DF-40", "DF-41", "IF-12", "IF-13", "IF-37"):
        lines.append(f"依据条目：{base}：{'在' if base in t61 else '不在'}")
    cats = {}
    for cat in re.findall(r"用例类别：(\S+)", t61):
        cats[cat] = cats.get(cat, 0) + 1
    lines.append("用例类别计数：" + "；".join(f"{k}={v}" for k, v in cats.items()))
    lines.append("")
    lines.append("三、样例句具（样例-重做2/）")
    lines.append(f"样例根：{SAMPLE}")
    for n in REQ_FIX:
        p = SAMPLE / n
        lines.append(f"夹具 {n}：存在={p.exists()}")
    miss_p = [n for n in REQ_PAYLOAD if not (SAMPLE / "载荷" / n).is_file()]
    lines.append(f"载荷件 {len(REQ_PAYLOAD)} 件：缺项={'、'.join(miss_p) if miss_p else '无'}")
    copy_files = sorted(x.name for x in (SAMPLE / "副本").glob("*.py")) if (SAMPLE / "副本").is_dir() else []
    lines.append(f"副本脚本件数：{len(copy_files)}；含 _钩子共用.py = {'_钩子共用.py' in copy_files}")
    total = sum(1 for p in SAMPLE.rglob("*") if p.is_file())
    lines.append(f"夹具文件总数：{total}")
    text = "\n".join(lines) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
