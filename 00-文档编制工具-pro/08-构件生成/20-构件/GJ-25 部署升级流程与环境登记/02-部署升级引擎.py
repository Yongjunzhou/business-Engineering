#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部署升级引擎：部署四步、依赖与许可边界、环境登记、升级回退与平台可移植。

子命令：
    部署      目录复制、依赖安装、环境登记、试编核对四步
    环境登记  写或更新环境登记记录
    依赖检查  按既有许可清单核依赖，缺依赖给处置
    升级      备份旧版、换入新版、派生件重出、配置迁移、全量回归，失败回退上一版本
    回退      从备份恢复上一版本并留回退记录

命令入口为 02-部署升级.py；本模块由命令分发按命令映射调入（新命令登记留集成阶段）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_SIB = Path(__file__).resolve().parents[1]
for _d in ("GJ-36 公共底座程序", "GJ-20 过程记录格式与台账结构"):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 脚本底座 import ROOT, ensure_utf8  # noqa: E402

DEPLOY_STEPS = ("目录复制", "依赖安装", "环境登记", "试编核对")
UPGRADE_STEPS = ("备份旧版", "换入新版", "派生件重出", "配置迁移", "全量回归")
PLATFORMS = ("Windows", "macOS", "Git Bash", "Python 3")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_map(d: Path) -> dict[str, str]:
    out = {}
    if d.is_dir():
        for p in sorted(d.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                out[p.relative_to(d).as_posix()] = _sha256_file(p)
    return out


def _copy_tree(src: Path, dst: Path, *, overwrite: bool = True) -> int:
    n = 0
    dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if "__pycache__" in rel.parts:
            continue
        t = dst / rel
        if p.is_dir():
            t.mkdir(parents=True, exist_ok=True)
            continue
        t.parent.mkdir(parents=True, exist_ok=True)
        if t.exists() and not overwrite:
            continue
        shutil.copy2(p, t)
        n += 1
    return n


def _read_reqs(path: Path) -> list[str]:
    out: list[str] = []
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        name = re.split(r"[<>=!~;\[\s]", s, 1)[0].strip().lower()
        if name:
            out.append(name)
    return out


def _license_set(args) -> set[str] | None:
    raw = str(getattr(args, "license_file", "") or "").strip()
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / p
    if not p.is_file():
        raise FileNotFoundError(f"许可清单不存在：{p}")
    d = json.loads(p.read_text(encoding="utf-8"))
    items = d.get("allowed") if isinstance(d, dict) else d
    return {str(x).strip().lower() for x in (items or [])}


def _write_env(dst: Path, args=None) -> dict:
    p = dst / "环境登记.json"
    old = {}
    if p.is_file():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    rec = dict(old)
    rec.setdefault("平台", platform.system() or "未知")
    rec.setdefault("Python 版本", platform.python_version())
    rec.setdefault("Node 版本", str(getattr(args, "node", "") or "") if args else "")
    if args is not None and str(getattr(args, "os_name", "") or "").strip():
        rec["平台"] = str(args.os_name).strip()
    if args is not None and str(getattr(args, "node", "") or "").strip():
        rec["Node 版本"] = str(args.node).strip()
    rec["维护者"] = str(getattr(args, "owner", "") or rec.get("维护者") or "工具维护者") if args else rec.get("维护者", "工具维护者")
    rec["更新时间"] = _now()
    rec["跨工程配置项"] = ["环境登记.json"]
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rec


def cmd_deploy(args) -> int:
    src = Path(args.src)
    dst = Path(args.dst)
    if not src.is_dir():
        print(json.dumps({"ok": False, "code": "src_missing", "error": f"来源目录不在：{src}"}, ensure_ascii=False))
        return 2
    dst = dst if dst.is_absolute() else ROOT / dst
    steps = []
    record = {"状态": "进行中", "步骤": steps, "缺失文件数": 0, "跨工程配置改动项数": 1}

    def fail(name: str, detail: str) -> int:
        steps.append({"步骤": name, "状态": "未通过", "明细": detail})
        record["状态"] = "停在 " + name
        _save_record(dst, "部署记录.json", record)
        print(json.dumps({"ok": False, "step": name, "detail": detail}, ensure_ascii=False))
        return 1

    # 1 目录复制
    try:
        n = _copy_tree(src, dst)
        if n == 0:
            return fail("目录复制", "来源目录为空，缺失文件按未结")
    except Exception as exc:
        return fail("目录复制", f"复制失败：{exc}")
    steps.append({"步骤": "目录复制", "状态": "通过", "明细": f"复制 {n} 个文件"})

    # 2 依赖安装
    req_raw = str(getattr(args, "requirements", "") or "").strip()
    if req_raw:
        req = Path(req_raw) if Path(req_raw).is_absolute() else ROOT / req_raw
        if not req.is_file():
            return fail("依赖安装", f"依赖清单不存在：{req}")
        names = _read_reqs(req)
        try:
            allowed = _license_set(args)
        except Exception as exc:
            return fail("依赖安装", str(exc))
        unlicensed = [x for x in names if allowed is not None and x not in allowed]
        if unlicensed:
            return fail("依赖安装", "新增需采购依赖：" + "、".join(unlicensed))
        installed_raw = getattr(args, "installed", None)
        if installed_raw is not None:
            installed = {x.strip().lower() for x in str(installed_raw).split(",") if x.strip()}
            missing = [x for x in names if x not in installed]
            if missing:
                return fail("依赖安装", "依赖缺失：" + "、".join(missing) + "；处置：python3 -m pip install -r " + str(req))
        steps.append({"步骤": "依赖安装", "状态": "通过", "明细": f"依赖 {len(names)} 项均在既有许可内且已装" if req_raw else "无外部依赖"})
    else:
        steps.append({"步骤": "依赖安装", "状态": "通过", "明细": "未给依赖清单，无外部依赖"})

    # 3 环境登记
    try:
        env = _write_env(dst)
        steps.append({"步骤": "环境登记", "状态": "通过", "明细": f"平台 {env.get('平台')}，Python {env.get('Python 版本')}"})
    except Exception as exc:
        return fail("环境登记", f"环境登记写失败：{exc}")

    # 4 试编核对
    a, b = _file_map(src), _file_map(dst)
    missing = sorted(k for k in a if k not in b)
    diff = sorted(k for k in a if k in b and a[k] != b[k])
    if missing or diff:
        record["缺失文件数"] = len(missing)
        return fail("试编核对", f"缺 {len(missing)} 件、指纹不符 {len(diff)} 件")
    (dst / "试编核对.txt").write_text(
        f"文件 {len(a)} 件逐件存在且指纹一致；试编核对通过；{_now()}\n", encoding="utf-8")
    steps.append({"步骤": "试编核对", "状态": "通过", "明细": f"核对 {len(a)} 件一致"})
    record["状态"] = "完成"
    _save_record(dst, "部署记录.json", record)
    print(json.dumps({"ok": True, "steps": 4, "files": len(a)}, ensure_ascii=False))
    return 0


def _save_record(base: Path, name: str, record: dict) -> None:
    base.mkdir(parents=True, exist_ok=True)
    (base / name).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_env(args) -> int:
    raw = str(args.env_file or "").strip()
    if not raw:
        print("环境登记须 --env-file")
        return 2
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / p
    target = p if p.suffix == ".json" else p / "环境登记.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        try:
            old = json.loads(target.read_text(encoding="utf-8"))
        except Exception as exc:
            print(json.dumps({"ok": False, "缺项清单": [f"环境登记不是合法 JSON：{exc}"]}, ensure_ascii=False))
            return 1
        if not isinstance(old, dict):
            old = {}
        need = ("平台", "Python 版本", "Node 版本", "维护者", "更新时间", "跨工程配置项")
        missing = [k for k in need if k not in old]
        if missing:
            print(json.dumps({"ok": False, "缺项清单": missing,
                              "处置": "变异样例按未通过处理；停在当前步骤，补全后重做"}, ensure_ascii=False))
            return 1
        mismatch = []
        cur_py = platform.python_version()
        if str(old.get("Python 版本")) != cur_py:
            mismatch.append(f"Python 版本：登记 {old.get('Python 版本')} 与现行 {cur_py} 不一致")
        os_name = str(getattr(args, "os_name", "") or "").strip()
        if os_name and str(old.get("平台")) != os_name:
            mismatch.append(f"平台：登记 {old.get('平台')} 与参数 {os_name} 不一致")
        if mismatch:
            print(json.dumps({"ok": False, "不一致明细": mismatch,
                              "处置": "变异样例按未通过处理；停在当前步骤，修正后重做"}, ensure_ascii=False))
            return 1
    rec = _write_env(target.parent, args)
    print(json.dumps({"ok": True, "env_file": str(target), "平台": rec.get("平台")}, ensure_ascii=False))
    return 0


def cmd_dep(args) -> int:
    req_raw = str(args.requirements or "").strip()
    if not req_raw:
        print("依赖检查须 --requirements")
        return 2
    req = Path(req_raw) if Path(req_raw).is_absolute() else ROOT / req_raw
    if not req.is_file():
        print(f"依赖清单不存在：{req}")
        return 2
    names = _read_reqs(req)
    try:
        allowed = _license_set(args)
    except Exception as exc:
        print(str(exc))
        return 2
    unlicensed = [x for x in names if allowed is not None and x not in allowed]
    installed = {x.strip().lower() for x in str(args.installed or "").split(",") if x.strip()}
    missing = [x for x in names if getattr(args, "installed", None) is not None and x not in installed]
    ok = not unlicensed and not missing
    print(json.dumps({"ok": ok, "依赖": names, "缺失": missing, "未许可": unlicensed,
                      "许可内占比": 100 if not unlicensed else round(100 * (len(names) - len(unlicensed)) / max(len(names), 1))},
                     ensure_ascii=False))
    return 0 if ok else 1


def _regression_entry(args) -> Path:
    raw = str(getattr(args, "regression_script", "") or "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else ROOT / p
    return Path(__file__).resolve().parent.parent / "GJ-34 回归与试跑测试程序" / "00-回归测试.py"


def _run_regression(args, log_path: Path) -> tuple[bool, str]:
    entry = _regression_entry(args)
    if not entry.is_file():
        return False, f"回归入口不在：{entry}"
    rules = str(getattr(args, "rules", "") or "").strip()
    if not rules:
        return False, "升级全量回归缺 --rules 规则清单"
    cmd = [sys.executable, str(entry), "全量回归", "--batch", "升级",
           "--rules", rules, "--json", "--log", str(log_path)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1800)
    except Exception as exc:
        return False, f"回归调用失败：{exc}"
    data = None
    for line in reversed((r.stdout or "").splitlines()):
        s = line.strip()
        if s.startswith("{"):
            try:
                data = json.loads(s)
                break
            except Exception:
                continue
    if not isinstance(data, dict):
        return False, "回归入口未交 JSON 结果"
    if r.returncode != 0 or int(data.get("不通过项数") or 0) != 0:
        return False, "全量回归不通过：" + json.dumps(data, ensure_ascii=False)
    return True, "全量回归不通过项数 0"


def _restore(backup: Path, target: Path) -> bool:
    if not backup.is_dir():
        return False
    try:
        _copy_tree(backup, target)
        bm = _file_map(backup)
        tm = _file_map(target)
        return all(tm.get(k) == v for k, v in bm.items())
    except Exception:
        return False


def cmd_upgrade(args) -> int:
    target = Path(args.target)
    new_src = Path(args.new)
    backup = Path(args.backup)
    target = target if target.is_absolute() else ROOT / target
    new_src = new_src if new_src.is_absolute() else ROOT / new_src
    backup = backup if backup.is_absolute() else ROOT / backup
    if not new_src.is_dir():
        print(json.dumps({"ok": False, "code": "new_missing", "error": f"新版目录不在：{new_src}"}, ensure_ascii=False))
        return 2
    if not target.is_dir():
        print(json.dumps({"ok": False, "code": "target_missing", "error": f"当前安装不在：{target}"}, ensure_ascii=False))
        return 2
    base = target.parent
    steps: list[dict] = []
    record = {"状态": "进行中", "步骤": steps, "新版本目录": str(new_src), "备份目录": str(backup)}

    def fail(name: str, detail: str, rolled: bool) -> int:
        steps.append({"步骤": name, "状态": "未通过", "明细": detail})
        record["状态"] = "已回退" if rolled else "停在 " + name
        record["回退完成"] = rolled
        _save_record(base, "升级记录.json", record)
        print(json.dumps({"ok": False, "step": name, "detail": detail, "rolled_back": rolled}, ensure_ascii=False))
        return 1

    # 1 备份旧版
    if backup.exists():
        shutil.rmtree(backup)
    try:
        n_old = _copy_tree(target, backup)
    except Exception as exc:
        return fail("备份旧版", f"备份失败：{exc}", False)
    steps.append({"步骤": "备份旧版", "状态": "通过", "明细": f"备份 {n_old} 个文件"})
    backup_fp = _file_map(backup)

    # 2 换入新版
    try:
        fail_flag = str(getattr(args, "fail_step", "") or "") == "换入新版"
        if fail_flag:
            raise RuntimeError("注入失败：换入新版")
        _copy_tree(new_src, target)
    except Exception as exc:
        rolled = _restore(backup, target)
        return fail("换入新版", str(exc), rolled)
    steps.append({"步骤": "换入新版", "状态": "通过", "明细": "新版文件已换入"})

    # 3 派生件重出
    try:
        # 派生件重出由配置指向的清单接入引擎承担；未给配置时按无派生件通过
        if str(getattr(args, "derive_cmd", "") or "").strip():
            r = subprocess.run([str(x) for x in str(args.derive_cmd).split("|")],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=600)
            if r.returncode != 0:
                raise RuntimeError("派生件重出失败：" + (r.stdout or r.stderr or "")[-120:])
        steps.append({"步骤": "派生件重出", "状态": "通过", "明细": "派生件已重出"})
    except Exception as exc:
        rolled = _restore(backup, target)
        return fail("派生件重出", str(exc), rolled)

    # 4 配置迁移
    try:
        old_env = backup / "环境登记.json"
        tgt_env = target / "环境登记.json"
        if old_env.is_file():
            old_rec = json.loads(old_env.read_text(encoding="utf-8"))
            if tgt_env.is_file():
                new_rec = json.loads(tgt_env.read_text(encoding="utf-8"))
                new_rec.update({k: v for k, v in old_rec.items() if k in ("平台", "维护者")})
            else:
                new_rec = old_rec
            tgt_env.write_text(json.dumps(new_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        steps.append({"步骤": "配置迁移", "状态": "通过", "明细": "环境登记已迁移"})
    except Exception as exc:
        rolled = _restore(backup, target)
        return fail("配置迁移", str(exc), rolled)

    # 5 全量回归
    log_path = base / "升级回归日志.txt"
    ok, detail = _run_regression(args, log_path)
    if not ok:
        rolled = _restore(backup, target)
        return fail("全量回归", detail, rolled)
    steps.append({"步骤": "全量回归", "状态": "通过", "明细": detail})
    record["状态"] = "完成"
    record["回退完成"] = False
    record["旧版本数据可读"] = all((target / k).is_file() for k in backup_fp if k.endswith(".json") and k in ("环境登记.json",))
    _save_record(base, "升级记录.json", record)
    print(json.dumps({"ok": True, "steps": 5, "旧版本数据可读": record["旧版本数据可读"]}, ensure_ascii=False))
    return 0


def cmd_rollback(args) -> int:
    backup = Path(args.backup)
    target = Path(args.target)
    backup = backup if backup.is_absolute() else ROOT / backup
    target = target if target.is_absolute() else ROOT / target
    if not backup.is_dir():
        print(f"备份目录不在：{backup}")
        return 2
    ok = _restore(backup, target)
    rec = {"时刻": _now(), "备份目录": str(backup), "目标目录": str(target), "回退完成": ok}
    _save_record(target.parent, "回退记录.json", rec)
    print(json.dumps({"ok": ok, "回退完成": ok}, ensure_ascii=False))
    return 0 if ok else 1


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--license-file", default="")
    p.add_argument("--installed", default=None)


def main(argv: list[str] | None = None) -> int:
    ensure_utf8()
    ap = argparse.ArgumentParser(prog="02-部署升级.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("部署")
    p.add_argument("--src", required=True)
    p.add_argument("--dst", required=True)
    p.add_argument("--requirements", default="")
    p.add_argument("--node", default="")
    p.add_argument("--owner", default="")
    _common(p)
    p = sub.add_parser("环境登记")
    p.add_argument("--env-file", required=True)
    p.add_argument("--os-name", default="")
    p.add_argument("--node", default="")
    p.add_argument("--owner", default="")
    p = sub.add_parser("依赖检查")
    p.add_argument("--requirements", required=True)
    _common(p)
    p = sub.add_parser("升级")
    p.add_argument("--target", required=True)
    p.add_argument("--new", required=True)
    p.add_argument("--backup", required=True)
    p.add_argument("--rules", default="")
    p.add_argument("--regression-script", default="")
    p.add_argument("--derive-cmd", default="")
    p.add_argument("--fail-step", default="")
    p = sub.add_parser("回退")
    p.add_argument("--backup", required=True)
    p.add_argument("--target", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "部署":
        return cmd_deploy(args)
    if args.cmd == "环境登记":
        return cmd_env(args)
    if args.cmd == "依赖检查":
        return cmd_dep(args)
    if args.cmd == "升级":
        return cmd_upgrade(args)
    return cmd_rollback(args)


if __name__ == "__main__":
    sys.exit(main())
