# -*- coding: utf-8 -*-
"""TC-GJ-36-04 注入计时重测（重做6）：临时目录复制并替换，实测注入耗时与影响面。"""
import hashlib, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
G36 = BASE / "GJ-36 公共底座程序"
G04 = BASE / "GJ-04 判据参数与登记表"

def hash_all():
    h = {}
    for d in sorted(BASE.iterdir()):
        if d.is_dir() and d.name.startswith("GJ-"):
            for p in d.rglob("*.py"):
                if "__pycache__" not in p.parts:
                    h[p.resolve().relative_to(ROOT).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return h

before = hash_all()
tmp = Path(tempfile.mkdtemp(prefix="gj36-inject-"))
try:
    t0 = time.perf_counter()
    ig = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(G36, tmp / G36.name, ignore=ig)
    shutil.copytree(G04, tmp / G04.name, ignore=ig)
    p = tmp / G36.name / "公共底座.py"
    text = p.read_text(encoding="utf-8").splitlines(keepends=True)
    start = next(i for i, l in enumerate(text) if l.startswith("def uses_quality_policy("))
    end = len(text)
    for j in range(start + 1, len(text)):
        l = text[j]
        if l and not l[0].isspace():
            end = j
            break
    p.write_text("".join(text[:start]) + "def uses_quality_policy(state):\n    return False\n\n\n" + "".join(text[end:]), encoding="utf-8", newline="\n")
    elapsed = time.perf_counter() - t0
    code = ("import sys; sys.path.insert(0, " + repr(str(tmp / G36.name)) + "); import 公共底座 as m; "
            "print(m.uses_quality_policy({'model_version':'4.0','quality_policy_version':'1.3'}))")
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True)
    after = hash_all()
    changed = sum(1 for k in before if before[k] != after.get(k)) + len(set(after) - set(before))
    out = {"注入方式": "复制 GJ-36 公共底座程序与 GJ-04 判据参数与登记表（去 __pycache__）并文本替换 公共底座.uses_quality_policy 函数体为 return False，临时目录",
           "注入耗时秒": round(elapsed, 4), "注入后桩返回": r.stdout.strip(), "注入后返回码": r.returncode,
           "替换影响面_文件数": 0, "调用构件源文件哈希变动": changed}
    print(json.dumps(out, ensure_ascii=False))
    (Path(__file__).resolve().parent / "计时注入-输出.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
