#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""十一命令直调回归：不经旧入口壳，直接调现行命令与子命令。

用法：python 01-命令直调回归.py
退出码：0 全过；1 有不符合。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOOL = BASE.parents[2]
REPO = TOOL.parents[1]
sys.path.insert(0, str(TOOL / "10-运行程序" / "02-脚本底座"))
from 路径登记 import path_of  # noqa: E402
CMD_DIR = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口"
BROKER = TOOL / "10-运行程序" / "01-工作脚本" / "01-命令入口" / "10-发布代理.py"
DOC = TOOL / "00-说明文档.md"
MAPPING = path_of("mapping.commands")

COMMANDS = [
    "01-清单接入.py", "02-批次管理.py", "03-取证发布.py", "04-五查总跑.py",
    "05-证据核对.py", "06-结构核对.py", "07-形式扫描.py", "08-审查抽检.py",
    "09-收口维护.py", "11-类型绑定.py",
]
OLD_DIRS = [
    TOOL / "10-运行程序" / "01-工作脚本" / "01-接入准备",
    TOOL / "10-运行程序" / "01-工作脚本" / "02-开工发卡",
    TOOL / "10-运行程序" / "01-工作脚本" / "03-逐步执行",
    TOOL / "10-运行程序" / "01-工作脚本" / "04-收口交付",
]
OLD_PUBLISH_DIR = TOOL / "08-发布代理"


def run(args, **kw):
    env = {**os.environ, "PYTHONUTF8": "1"}
    env.update(kw.pop("env", None) or {})
    return subprocess.run([sys.executable] + [str(x) for x in args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, env=env, **kw)


def main() -> int:
    bad = 0
    files = [CMD_DIR / c for c in COMMANDS] + [BROKER]
    for f in files:
        r = run([str(f), "--help"])
        ok = r.returncode == 0 and "子命令" in (r.stdout or "")
        print(("PASS  " if ok else "FAIL  ") + f"直调帮助 {f.name}")
        if not ok:
            bad += 1
    old_left = [str(p.relative_to(TOOL)) for d in OLD_DIRS if d.exists()
                for p in d.rglob("*.py")]
    if OLD_PUBLISH_DIR.exists():
        old_left.append(str(OLD_PUBLISH_DIR.relative_to(TOOL)))
    ok_old = not old_left
    print(("PASS  " if ok_old else "FAIL  ") + "旧入口路径已退场")
    if not ok_old:
        bad += 1
        print("    残留：" + "、".join(old_left[:5]))
    mapping = json.loads(MAPPING.read_text(encoding="utf-8"))
    ok_map = "old_entries" not in mapping and len(mapping.get("commands") or {}) == 11
    print(("PASS  " if ok_map else "FAIL  ") + "命令映射只含十一命令")
    if not ok_map:
        bad += 1
    impl_dir = TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现"
    # main(argv) 型：形式扫描 文风量尺 直调与实现模块输出一致
    r_new = run([str(CMD_DIR / "07-形式扫描.py"), "文风量尺", str(DOC)])
    r_impl = run([str(impl_dir / "07-形式扫描引擎.py"), "文风量尺", str(DOC)])
    ok = (r_new.returncode == r_impl.returncode == 0 and r_new.stdout == r_impl.stdout)
    print(("PASS  " if ok else "FAIL  ") + "直调 main(argv) 形式扫描 文风量尺")
    if not ok:
        bad += 1
    # main() 型：证据核对 读据核对 直调与实现模块退出码一致
    r_new2 = run([str(CMD_DIR / "05-证据核对.py"), "读据核对", str(DOC)])
    r_impl2 = run([str(impl_dir / "05-证据核对引擎.py"), "读据核对", str(DOC)])
    ok2 = (r_new2.returncode == r_impl2.returncode
           and "Traceback" not in ((r_new2.stdout or "") + (r_new2.stderr or "")))
    print(("PASS  " if ok2 else "FAIL  ") + "直调 main() 证据核对 读据核对")
    if not ok2:
        bad += 1
    # stdin 型：发布代理 正本 空载荷不抛栈，与实现模块退出码一致
    payload = "{}\n"
    rb = run([str(BROKER), "正本"], input=payload)
    ri = run([str(TOOL / "10-运行程序" / "01-工作脚本" / "02-脚本实现" / "10-发布代理引擎.py"), "正本"], input=payload)
    ok3 = (rb.returncode == ri.returncode
           and "Traceback" not in ((rb.stdout or "") + (rb.stderr or "")))
    print(("PASS  " if ok3 else "FAIL  ") + "直调 stdin 发布代理 正本")
    if not ok3:
        bad += 1
    # 文风量尺：内部证据标注（取证行号与档位名）必拦，干净散文必过
    with tempfile.TemporaryDirectory(prefix="internal-ref-") as td:
        bad_md = Path(td) / "01-带内部引注.md"
        bad_md.write_text("这是测试段落。原料 01 号第 25、27 行，二手。走路有好处。\n", encoding="utf-8")
        good_md = Path(td) / "02-干净散文.md"
        good_md.write_text("这是测试段落。走路有好处，日常可以坚持。\n", encoding="utf-8")
        r_bad = run([str(CMD_DIR / "07-形式扫描.py"), "文风量尺", str(bad_md)])
        r_good = run([str(CMD_DIR / "07-形式扫描.py"), "文风量尺", str(good_md)])
    ok_ref = (r_bad.returncode == 1 and "内部证据标注" in r_bad.stdout
              and "破线" in r_bad.stdout
              and r_good.returncode == 0 and "内部证据标注" in r_good.stdout)
    print(("PASS  " if ok_ref else "FAIL  ") + "文风量尺 内部证据标注 检出与放行")
    if not ok_ref:
        bad += 1
    # 拟案：语义由主模型判，不再拿句式正则拦原话；类型说法校验绑定，未知类型必拒
    r_prop = run([CMD_DIR / "02-批次管理.py", "拟案", "--dry-run",
                  "--type", "15-问题方案报告", "--level", "良好",
                  "--doc", "x.md", "--prompt", "依据作业指南编制测试文档"])
    r_prop_bad = run([CMD_DIR / "02-批次管理.py", "拟案", "--dry-run",
                      "--type", "不存在的类型", "--level", "良好",
                      "--doc", "x.md", "--prompt", "依据作业指南编制测试文档"])
    r_prop_off = run([CMD_DIR / "02-批次管理.py", "拟案", "--dry-run",
                      "--type", "15-问题方案报告", "--level", "良好",
                      "--doc", "x.md", "--prompt", "使用文档编制作业指南，编制一份测试文档"])
    ok_prop = (r_prop.returncode == 0
               and "入口预检：检测到依据指南编制文档的任务" in r_prop.stdout
               and "类型绑定：15-问题方案报告" in r_prop.stdout
               and r_prop_bad.returncode == 2
               and "找不到类型绑定" in r_prop_bad.stdout
               and r_prop_off.returncode == 0
               and "入口预检：检测到依据指南编制文档的任务" in r_prop_off.stdout)
    print(("PASS  " if ok_prop else "FAIL  ") + "批次管理 拟案 校验与出卡")
    if not ok_prop:
        bad += 1
    # 单字词性：候选召回取、判、写、列、记、核、填、看、查九字；缺 jieba 退 2
    with tempfile.TemporaryDirectory(prefix="pos-scan-") as td:
        sample = Path(td) / "01-单字词性样例.md"
        sample.write_text(
            "主笔取原料行 59 的数字。\n"
            "本路判这条为必改。\n"
            "目录列三条常见说法。\n"
            "审查回执记一行待裁。\n"
            "收口核回执与指纹。\n"
            "主笔填一行理由。\n"
            "读者看这一段是否明白。\n"
            "审查代理查引文出处。\n"
            "这一件要写全编号。\n", encoding="utf-8")
        r_pos = run([str(CMD_DIR / "07-形式扫描.py"), "单字词性", str(sample)])
        out_pos = r_pos.stdout or ""
        chars = "取判写列记核填看查"
        missing_pos = [ch for ch in chars
                       if not __import__("re").search(r"%s \[[nv][a-z]?\]" % ch, out_pos)]
        ok_pos = (r_pos.returncode == 1 and "候选" in out_pos and not missing_pos)
        print(("PASS  " if ok_pos else "FAIL  ")
              + "单字词性 候选召回九个单字" + ("；漏 " + "、".join(missing_pos) if missing_pos else ""))
        if not ok_pos:
            bad += 1
        fake = Path(td) / "fake_lib"
        fake.mkdir()
        (fake / "jieba.py").write_text("raise ImportError('模拟缺 jieba')\n", encoding="utf-8")
        r_no = run([str(CMD_DIR / "07-形式扫描.py"), "单字词性", str(sample)],
                   env={"PYTHONPATH": str(fake)})
        ok_no = (r_no.returncode == 2 and "pip install jieba" in ((r_no.stdout or "") + (r_no.stderr or "")))
        print(("PASS  " if ok_no else "FAIL  ") + "单字词性 缺 jieba 退 2 并提示安装")
        if not ok_no:
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
