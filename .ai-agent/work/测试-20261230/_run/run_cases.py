# -*- coding: utf-8 -*-
"""按构件执行 61-构件测试用例.md 中操作命令含 python 的用例，保留实际退出码与输出。"""
import json, re, subprocess, sys, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[4]
TESTROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = json.load(open(TESTROOT / "_all_cases.json", encoding="utf-8"))
LAYERS = {
    "GJ-04": "JZ-01", "GJ-30": "JZ-01", "GJ-36": "JZ-01",
    "GJ-01": "JZ-02", "GJ-02": "JZ-02", "GJ-03": "JZ-02", "GJ-05": "JZ-02", "GJ-24": "JZ-02",
    "GJ-20": "JZ-03", "GJ-21": "JZ-03", "GJ-22": "JZ-03",
    "GJ-06": "JZ-04", "GJ-07": "JZ-04", "GJ-08": "JZ-04", "GJ-09": "JZ-04", "GJ-10": "JZ-04",
    "GJ-11": "JZ-04", "GJ-12": "JZ-04", "GJ-13": "JZ-04", "GJ-14": "JZ-04", "GJ-15": "JZ-04",
    "GJ-16": "JZ-05", "GJ-17": "JZ-05", "GJ-18": "JZ-05", "GJ-19": "JZ-05",
    "GJ-23": "JZ-06", "GJ-25": "JZ-06", "GJ-26": "JZ-06", "GJ-27": "JZ-06", "GJ-28": "JZ-06",
    "GJ-29": "JZ-06", "GJ-31": "JZ-06", "GJ-32": "JZ-06", "GJ-33": "JZ-06", "GJ-34": "JZ-06",
    "GJ-35": "JZ-06",
}

def rel(p):
    return pathlib.Path(os.path.relpath(p, ROOT)).as_posix()

def comp_dir(gj):
    layer = LAYERS[gj]
    base = TESTROOT / "装配体" / layer
    for p in base.iterdir():
        if p.is_dir() and p.name.startswith(gj + " "):
            return p
    raise SystemExit("构件目录不在: " + gj)

def extract_commands(raw):
    segs = re.findall(r"`([^`]+)`", raw)
    pys = [s.strip() for s in segs if "python" in s]
    if pys:
        return pys
    s = raw.strip()
    if "python" in s:
        return [s]
    return []

def expected_codes(expect):
    return [int(x) for x in re.findall(r"退出码\s*([012])", expect)]

def run_one(cmd):
    r = subprocess.run(["bash", "-c", cmd], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return r

def main(gj, only=None):
    cdir = comp_dir(gj)
    wroot = TESTROOT / ("测试-" + gj)
    samples = wroot / "样例"
    evidence = TESTROOT / "检查证据" / gj
    samples.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)
    outfile = TESTROOT / "_run" / (gj + "-cmd-results.json")
    prev = {}
    if outfile.exists():
        prev = json.load(open(outfile, encoding="utf-8"))
    for c in CASES:
        if c[0] != gj: continue
        cid = c[1]
        if only and cid not in only: continue
        raw = c[5]
        if "python" not in raw and "python" not in c[4]: continue
        cmds = extract_commands(raw)
        if not cmds: continue
        runs = []
        for cmd in cmds:
            real = (cmd.replace("<构件根>", rel(cdir))
                       .replace("<作业根>", rel(wroot))
                       .replace("<样例根>", rel(samples))
                       .replace("<任务根>", rel(wroot)))
            r = run_one(real)
            runs.append({"命令": real, "退出码": r.returncode, "stdout": r.stdout, "stderr": r.stderr})
        ev = evidence / (cid + ".txt")
        text = ""
        for i, run in enumerate(runs):
            text += f"命令{i+1}：{run['命令']}\n退出码：{run['退出码']}\n---STDOUT---\n{run['stdout']}\n---STDERR---\n{run['stderr']}\n"
        ev.write_text(text, encoding="utf-8")
        want = expected_codes(c[6])
        prev[cid] = {"命令": [x["命令"] for x in runs], "退出码": [x["退出码"] for x in runs],
                     "期望退出码": want, "证据": ev.relative_to(TESTROOT).as_posix()}
    outfile.write_text(json.dumps(prev, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = fail = nocode = 0
    for c in CASES:
        if c[0] != gj: continue
        cid = c[1]
        if cid not in prev: continue
        w = prev[cid]["期望退出码"]; rc = prev[cid]["退出码"]
        if not w: nocode += 1
        elif rc and rc[-1] in w: ok += 1
        else: fail += 1
    n = sum(1 for c in CASES if c[0]==gj and c[1] in prev)
    print(f"{gj}: 执行 {n} 条；按期望退出码命中 {ok}，未命中 {fail}，期望未写退出码 {nocode}")
    for c in CASES:
        if c[0] != gj: continue
        cid = c[1]
        if cid in prev and prev[cid]["期望退出码"] and prev[cid]["退出码"][-1] not in prev[cid]["期望退出码"]:
            print("  MISMATCH", cid, "期望", prev[cid]["期望退出码"], "实际", prev[cid]["退出码"])

if __name__ == "__main__":
    main(sys.argv[1], set(sys.argv[2:]) or None)
