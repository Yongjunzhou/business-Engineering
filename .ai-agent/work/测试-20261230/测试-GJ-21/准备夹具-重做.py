# -*- coding: utf-8 -*-
"""准备 GJ-21 构件测试用例重做（2026-12-30）的样例夹具。

落点：<作业根>/样例-重做/ 与 <作业根>/样例-重做-输出/。
旧 样例/ 不动。命令在仓库根运行。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-21"
SAMPLE = WORK / "样例-重做"
OUT = WORK / "样例-重做-输出"
COMP = ROOT / "00-文档编制工具-pro" / "08-构件生成" / "20-构件" / "GJ-21 发布打包与推送核对程序"
ENGINE = COMP / "10-发布代理引擎.py"
SUBMIT = COMP / "17-提交文档引擎.py"


def sha8(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def sha256full(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def wjson(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def wjsonl(p: Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def rmtree(p: Path) -> None:
    if not p.exists():
        return

    def onerror(func, path, exc):
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except Exception:
            pass

    shutil.rmtree(p, onerror=onerror)


def absposix(p: Path) -> str:
    return Path(p).resolve().as_posix()


def run(args: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)


def template_task_root(dest: Path, allowed: list[str] | None = None) -> None:
    """任务根-发布 模板：活动工作项 W-01、当前步 4.2、白名单含终稿、读事件在册。"""
    rmtree(dest)
    allowed = allowed or ["产出/终稿.md"]
    out = dest / "产出" / "终稿.md"
    wjson(dest / "工作项状态.json", {
        "work_items": {
            "W-01": {
                "work_item": "W-01",
                "document": out.as_posix(),
                "mode": "编制型",
                "batch": "B-01",
                "status": "active",
                "execution_session": "",
                "author_session": "",
                "source_session": "",
                "focus": True,
                "created_at": "2026-12-30 09:00:00",
            }
        },
        "focus": "W-01",
    })
    wjson(dest / "批次状态.json", {
        "active": True,
        "batch": "B-01",
        "work_item": "W-01",
        "current_step": "4.2",
        "allowed_outputs": allowed,
        "read_before_write": False,
        "light_mode": False,
        "issued_at": "2026-12-30 00:00:00",
        "step_dir": (dest / "4.2").as_posix(),
    })
    wjsonl(dest / "取证事件.jsonl", [{
        "event": "read", "step": "4.2", "read_id": "R-0001",
        "file": "样例/依据.md", "lines": [1, 3], "fp": "a1b2c3d4",
        "ts": "2026-12-30 09:00:00", "run_id": "run-read-0001",
    }])
    (dest / "产出").mkdir(parents=True, exist_ok=True)
    (dest / "当前正文.md").write_text("文档编制工具测试样例正文 v1.0\n", encoding="utf-8")
    (dest / "交付说明.md").write_text("# 交付说明\n\n测试样例交付说明，终稿一份、入口文件一份。\n", encoding="utf-8")
    (dest / "10-入口").mkdir(parents=True, exist_ok=True)
    (dest / "10-入口" / "00-入口文件.md").write_text(
        "# 入口文件\n\n类型：研究报告\n目录位置：产出/终稿.md\n", encoding="utf-8")


def reset_publish_root() -> None:
    """重出 任务根-发布（TC-05 前与 TC-23 前各用一次，均为初始态）。"""
    template_task_root(SAMPLE / "任务根-发布")


def build_five_step() -> None:
    tr = SAMPLE / "任务根-五步齐"
    template_task_root(tr)
    doc_abs = absposix(tr / "产出" / "终稿.md")
    cmds = [
        [sys.executable, str(ENGINE), "发布记录", "--task-root", tr.relative_to(ROOT).as_posix(),
         "--step", "4.2", "--from", absposix(SAMPLE / "暂存稿.md"), "--out", doc_abs,
         "--publisher", "林明", "--version-no", "v1.0"],
        [sys.executable, str(SUBMIT), "提交", "--task-root", tr.relative_to(ROOT).as_posix(),
         "--work-item", "W-01", "--document", (tr / "产出" / "终稿.md").relative_to(ROOT).as_posix(),
         "--message", "提交终稿", "--whole"],
        [sys.executable, str(ENGINE), "提交号补记", "--task-root", tr.relative_to(ROOT).as_posix(),
         "--commit", "3f2a1b0", "--document", doc_abs, "--remote-hash", "3f2a1b0"],
        [sys.executable, str(ENGINE), "推送核对", "--task-root", tr.relative_to(ROOT).as_posix(),
         "--document", doc_abs, "--local", "3f2a1b0",
         "--remote", "origin=3f2a1b0", "--remote", "gitee=3f2a1b0"],
        [sys.executable, str(ENGINE), "发布打包", "--task-root", tr.relative_to(ROOT).as_posix(),
         "--out", (SAMPLE / "发布包").relative_to(ROOT).as_posix(),
         "--version", "1", "--machine", "PC-01", "--work-item", "W-01", "--publisher", "林明"],
    ]
    for c in cmds:
        r = run(c)
        if r.returncode != 0:
            print("构建 五步齐 出错：", c, "\n", r.stdout, "\n", r.stderr)
            raise SystemExit(1)
    print("五步齐 已构建")


def build_missing_commit_no() -> None:
    src = SAMPLE / "任务根-五步齐"
    dst = SAMPLE / "任务根-缺补记"
    rmtree(dst)
    shutil.copytree(src, dst)
    for p in dst.rglob("*"):
        if p.is_file():
            try:
                os.chmod(p, 0o644)
            except OSError:
                pass
            try:
                txt = p.read_text(encoding="utf-8")
            except Exception:
                continue
            if "任务根-五步齐" in txt:
                p.write_text(txt.replace("任务根-五步齐", "任务根-缺补记"), encoding="utf-8")
    hist = dst / "提交历史.jsonl"
    rows = [json.loads(line) for line in hist.read_text(encoding="utf-8").splitlines() if line.strip()]
    keep = [r for r in rows if r.get("event") != "commit_no"]
    hist.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in keep),
                    encoding="utf-8")
    print("缺补记 已构建：提交历史行数", len(keep))


def build_static() -> None:
    (SAMPLE / "暂存稿.md").write_text(
        "# 终稿\n\n测试样例终稿正文，版本 v1.0。\n\n本段用于发布记录样例。\n", encoding="utf-8")

    # 任务根-红牌
    template_task_root(SAMPLE / "任务根-红牌")
    wjsonl(SAMPLE / "任务根-红牌" / "红牌台账.jsonl", [{
        "event": "issue", "card_id": "RP-01", "rule": "D-1",
        "reason": "未闭合红牌测试样例", "evidence": "样例",
        "ts": "2026-12-30 09:00:00", "run_id": "run-rp-01",
    }])
    # 任务根-无回执
    template_task_root(SAMPLE / "任务根-无回执")
    (SAMPLE / "任务根-无回执" / "产出" / "终稿.md").write_text(
        "# 终稿\n\n无回执样例正文。\n", encoding="utf-8")
    # 任务根-推送
    rmtree(SAMPLE / "任务根-推送")
    (SAMPLE / "任务根-推送" / "产出").mkdir(parents=True, exist_ok=True)
    (SAMPLE / "任务根-推送" / "产出" / "终稿.md").write_text(
        "# 终稿\n\n推送样例正文。\n", encoding="utf-8")
    # 任务根-回执只读
    tro = SAMPLE / "任务根-回执只读"
    template_task_root(tro, ["产出/终稿.md", "产出/终稿-2.md"])
    (tro / "产出" / "终稿.md").write_text("# 终稿\n\n回执只读样例已有终稿。\n", encoding="utf-8")
    old_fp = sha8(tro / "产出" / "终稿.md")
    wjsonl(tro / "发布回执.jsonl", [{
        "ok": True, "event": "publish", "step": "4.2",
        "document": absposix(tro / "产出" / "终稿.md"),
        "work_item": "W-01", "version": old_fp, "fp": old_fp,
        "版本号": "v0.9", "发布包哈希": "0" * 64, "发布人": "林明",
        "发布时刻": "2026-12-30 09:00:00", "stage": 2, "stage_name": "内容",
        "ts": "2026-12-30 09:00:00",
    }])
    os.chmod(tro / "发布回执.jsonl", 0o444)

    # 发布包-哈希不符
    pkg = SAMPLE / "发布包-哈希不符"
    rmtree(pkg)
    pkg.mkdir(parents=True)
    body = pkg / "当前正文.md"
    body.write_text("哈希不符样例正文\n", encoding="utf-8")
    wjson(pkg / "包清单.json", {
        "version": 1, "work_item": "W-01", "machine_id": "PC-01", "publisher": "林明",
        "created_at": "2026-12-30 09:00:00", "body": "当前正文.md",
        "hash": "deadbeef", "files": [], "dirs": [],
    })

    # 交付清单 齐 / 缺件
    wjson(SAMPLE / "交付清单齐.json", {
        "items": ["产出/终稿.md", "交付说明.md", "10-入口/00-入口文件.md"]
    })
    wjson(SAMPLE / "交付清单缺件.json", {
        "items": ["产出/终稿.md", "交付说明.md", "附录-不存在.md"]
    })

    # 公开仓库样例与敏感材料清单
    clean = SAMPLE / "仓库" / "干净样例"
    rmtree(clean)
    clean.mkdir(parents=True)
    (clean / "说明.md").write_text("公开仓库干净样例说明。\n", encoding="utf-8")
    (clean / "目录").mkdir(exist_ok=True)
    (clean / "目录" / "普通文件.txt").write_text("普通内容\n", encoding="utf-8")
    hit = SAMPLE / "仓库" / "命中样例"
    rmtree(hit)
    hit.mkdir(parents=True)
    (hit / "普通.md").write_text("普通说明。\n", encoding="utf-8")
    (hit / "薪酬测算-内部.md").write_text("薪酬测算内部样例。\n", encoding="utf-8")
    (SAMPLE / "敏感材料.txt").write_text("薪酬\n身份证号\n内部账号\n", encoding="utf-8")

    # 暂存缺件（缺 D-1 流程文档）
    st = SAMPLE / "暂存缺件"
    rmtree(st)
    st.mkdir(parents=True)
    (st / "说明.md").write_text("暂存缺件样例，仅有非过程件一份。\n", encoding="utf-8")

    # 量测样例：10 次交付记录
    steps = ["发布打包", "发布记录", "版本提交", "提交号补记", "推送核对"]
    rows10 = []
    for i in range(1, 11):
        for s in steps:
            rows10.append({
                "交付序号": f"D-{i:02d}", "步骤": s, "产出数": 1,
                "跳步": False, "人工投入人日": 0.08,
            })
    wjsonl(SAMPLE / "交付记录-10次.jsonl", rows10)

    # 20 次逐步骤交付记录（一次通过）
    rows20 = []
    for i in range(1, 21):
        for s in steps:
            passed = not (s == "发布记录" and i == 20)
            rows20.append({
                "交付序号": f"D-{i:02d}", "步骤": s,
                "一次通过": passed, "一次合格": passed,
            })
    wjsonl(SAMPLE / "交付记录-20条.jsonl", rows20)

    # 低于门槛：版本提交 20 次中 18 次一次通过
    rows_low = []
    for i in range(1, 21):
        for s in steps:
            passed = not (s == "版本提交" and i in (19, 20))
            rows_low.append({
                "交付序号": f"D-{i:02d}", "步骤": s,
                "一次通过": passed, "一次合格": passed,
            })
    wjsonl(SAMPLE / "交付记录-低于门槛.jsonl", rows_low)

    # 缺 3 条：推送核对只有 17 条
    rows_miss = []
    for i in range(1, 21):
        for s in steps:
            if s == "推送核对" and i > 17:
                continue
            rows_miss.append({
                "交付序号": f"D-{i:02d}", "步骤": s,
                "一次通过": True, "一次合格": True,
            })
    wjsonl(SAMPLE / "交付记录-缺3条.jsonl", rows_miss)

    # 20 次首次交付记录
    rows_first = []
    for i in range(1, 21):
        rows_first.append({
            "交付序号": f"D-{i:02d}", "交付清单完整": True,
            "首次交付成功": i != 13, "交付后缺件补交": False,
            "公开仓库敏感材料残留处数": 0,
        })
    wjsonl(SAMPLE / "交付记录-首次交付20次.jsonl", rows_first)

    # 发布回执 10 次与推送核对 10 次（带真实正文文件与哈希）
    pubdir = SAMPLE / "发布样例"
    rmtree(pubdir)
    pubdir.mkdir(parents=True)
    receipts, pushes = [], []
    hashes = ["a1b2c3d", "b2c3d4e", "c3d4e5f", "d4e5f6a", "e5f6a7b",
              "f6a7b8c", "a7b8c9d", "b8c9d0e", "c9d0e1f", "d0e1f2a"]
    for i in range(1, 11):
        f = pubdir / f"正文-{i:02d}.md"
        f.write_text(f"# 发布样例正文 {i:02d}\n\n第 {i} 份样例正文内容。\n", encoding="utf-8")
        receipts.append({
            "event": "publish", "document": f.as_posix(),
            "fp": sha8(f), "版本号": "v1.0", "发布包哈希": sha256full(f),
            "发布人": "林明", "发布时刻": f"2026-12-30 09:{i:02d}:00",
        })
        pushes.append({
            "event": "push_check", "document": f.as_posix(),
            "local": hashes[i - 1],
            "remotes": {"origin": hashes[i - 1], "gitee": hashes[i - 1]},
            "equal": True, "ts": f"2026-12-30 09:{i:02d}:30",
        })
    wjsonl(SAMPLE / "发布回执-10次.jsonl", receipts)
    wjsonl(SAMPLE / "推送核对-10次.jsonl", pushes)


def main() -> None:
    rmtree(SAMPLE)
    rmtree(OUT)
    SAMPLE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    build_static()
    build_five_step()
    build_missing_commit_no()
    reset_publish_root()
    print("夹具重做准备完成：", SAMPLE)


if __name__ == "__main__":
    main()
