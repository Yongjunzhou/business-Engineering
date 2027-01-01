#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""受保护区程序（GJ-41）：受保护写入区与代理证据区两区目录、部署配置、区域判定与路径归一。

规则以 05 号 §2.1、§3.3、§11 与 06 号 §3.1 为准：受保护区只存证据原件与链头检查点，不存第二份事件；
受保护写入区存确认人实名映射、签发记录、检查点、发布回执与发布快照；代理证据区存审查回执、
读据快照、检查证据、版本快照原件、修复尾行留存、导入快照与导入旧台账复制。
"""

from __future__ import annotations

import json
import os
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import atomic_write_json, load_json, nfc, sha256_text  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
PROTECTED_ROOT = "受保护区"
WRITE_REGION = "受保护区/受保护写入区"
EVIDENCE_REGION = "受保护区/代理证据区"
CHECKPOINT_SUB = "检查点"
RELEASE_RECEIPT_SUB = "发布回执"
RELEASE_SNAPSHOT_SUB = "发布快照"
CONFIRMER_SUB = "确认人"
ISSUE_RECORD_SUB = "签发记录"
DEPLOY_CONFIG_REL = WRITE_REGION + "/部署配置.json"
WRITE_DEPLOY = WRITE_REGION
WRITE_SUBDIRS = (CHECKPOINT_SUB, RELEASE_RECEIPT_SUB, RELEASE_SNAPSHOT_SUB, CONFIRMER_SUB, ISSUE_RECORD_SUB)
EVIDENCE_SUBDIRS = ("审查回执", "读据快照", "检查证据", "版本快照", "修复尾行", "导入快照", "导入旧台账复制")
PROFILES = ("同账户档", "分账户档")
PROTECTED_STATE_FILES = ("事件日志.jsonl", "事件日志.lock", "事件日志.修复标记.json")
REGION_WRITE = "受保护写入区"
REGION_EVIDENCE = "代理证据区"
REGION_OUTSIDE = "受保护区外"


def _now(now: str | None = None) -> str:
    if now:
        return str(now)
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def region_of_rel(rel: str) -> str:
    r = nfc(str(rel or "").replace("\\", "/")).lstrip("./")
    if r == WRITE_REGION or r.startswith(WRITE_REGION + "/"):
        return REGION_WRITE
    if r == EVIDENCE_REGION or r.startswith(EVIDENCE_REGION + "/"):
        return REGION_EVIDENCE
    return REGION_OUTSIDE


def normalize_rel(root: str | Path, path: str | Path) -> dict:
    """解析真实路径并归一化：仓库相对 POSIX 路径、NFC、登记大小写一致核对。"""
    root = Path(root).resolve()
    p = Path(path)
    if not p.is_absolute():
        p = root / p
    try:
        real = p.resolve()
    except OSError:
        real = p
    in_root = False
    rel = ""
    try:
        rel = real.relative_to(root).as_posix()
        in_root = True
    except ValueError:
        rel = str(path).replace("\\", "/")
    norm = nfc(rel)
    return {"在任务根内": in_root, "相对路径": rel, "归一化路径": norm, "真实路径": str(real),
            "登记大小写一致": rel == norm, "区域": region_of_rel(norm)}


def is_protected_write_rel(rel: str) -> bool:
    r = nfc(str(rel or "").replace("\\", "/")).lstrip("./")
    base = r.rsplit("/", 1)[-1]
    if "/" not in r and base in PROTECTED_STATE_FILES:
        return True
    return region_of_rel(r) == REGION_WRITE


def is_evidence_rel(rel: str) -> bool:
    return region_of_rel(rel) == REGION_EVIDENCE


def subdir_rel(region: str, sub: str) -> str:
    return ("%s/%s" % (WRITE_REGION if region == REGION_WRITE else EVIDENCE_REGION, sub))


def ensure_dirs(root: str | Path) -> list[str]:
    root = Path(root)
    made = []
    dirs = [WRITE_REGION, EVIDENCE_REGION]
    dirs += ["%s/%s" % (WRITE_REGION, s) for s in WRITE_SUBDIRS]
    dirs += ["%s/%s" % (EVIDENCE_REGION, s) for s in EVIDENCE_SUBDIRS]
    for rel in dirs:
        p = root / rel
        if not p.is_dir():
            p.mkdir(parents=True, exist_ok=True)
            made.append(rel)
    return made


def default_external_dir(root: str | Path) -> str:
    r = Path(root).resolve()
    return str((r.parent / (r.name + "-外部锚点")).resolve())


def deploy_config_path(root: str | Path) -> Path:
    return Path(root) / DEPLOY_CONFIG_REL


def load_config(root: str | Path) -> dict | None:
    p = deploy_config_path(root)
    if not p.is_file():
        return None
    d = load_json(p)
    return d if isinstance(d, dict) else None


def external_anchor_dir(root: str | Path) -> Path | None:
    cfg = load_config(root)
    if not cfg:
        return None
    ext = str(cfg.get("外部锚点位置", "") or "").strip()
    if not ext:
        return None
    p = Path(ext)
    if not p.is_absolute():
        p = Path(root) / p
    return p


def _probe_write_denied(root: Path) -> dict:
    """权限探测：在受保护写入区建临时文件并打开部署配置文件写句柄，任一失败视为不可写。"""
    wd = root / WRITE_REGION
    out = {"建文件": False, "改已有文件": False, "说明": ""}
    if not wd.is_dir():
        out["说明"] = "受保护写入区目录不存在"
        return out
    tmp = wd / (".权限探测-%s.tmp" % os.getpid())
    try:
        with open(tmp, "wb") as fh:
            fh.write(b"probe")
        out["建文件"] = True
        try:
            tmp.unlink()
        except OSError:
            pass
    except OSError as exc:
        out["说明"] = "建文件被拒：%s" % exc.__class__.__name__
    cfg = deploy_config_path(root)
    try:
        with open(cfg, "ab"):
            pass
        out["改已有文件"] = True
    except OSError as exc:
        out["说明"] = (out["说明"] + "；" if out["说明"] else "") + "改已有文件被拒：%s" % exc.__class__.__name__
    return out


def verify_permissions(root: str | Path) -> dict:
    root = Path(root)
    cfg = load_config(root)
    missing = []
    for rel in ([WRITE_REGION, EVIDENCE_REGION]
                + ["%s/%s" % (WRITE_REGION, s) for s in WRITE_SUBDIRS]
                + ["%s/%s" % (EVIDENCE_REGION, s) for s in EVIDENCE_SUBDIRS]):
        if not (root / rel).is_dir():
            missing.append(rel)
    profile = str((cfg or {}).get("档位", ""))
    ext = external_anchor_dir(root)
    ext_ok = bool(ext and ext.is_dir())
    probe = _probe_write_denied(root)
    writable = probe["建文件"] and probe["改已有文件"]
    if profile == "分账户档":
        conclusion = "操作系统写权限边界生效" if not writable else "操作系统写权限边界未生效"
    elif profile == "同账户档":
        conclusion = "无操作系统边界，按编辑纪律加事后对账"
    else:
        conclusion = "档位未登记"
    return {
        "档位": profile, "两区齐全": not missing, "缺目录": missing,
        "外部锚点位置": str(ext) if ext else "", "外部锚点目录存在": ext_ok,
        "受保护写入区可写": writable, "探测": probe, "结论": conclusion,
        "权限核验时刻": _now(),
    }


def init_task_root(root: str | Path, *, profile: str = "同账户档", external_anchor: str = "",
                   now: str | None = None, writer: str = "部署者") -> dict:
    """初始化受保护区两区与部署配置；不改事件日志。"""
    root = Path(root)
    if profile not in PROFILES:
        raise ValueError("档位取同账户档或分账户档")
    made = ensure_dirs(root)
    ext = str(external_anchor or "").strip() or default_external_dir(root)
    ext_p = Path(ext)
    if not ext_p.is_absolute():
        ext_p = root / ext_p
    ext_p.mkdir(parents=True, exist_ok=True)
    cfg = {
        "档位": profile, "受保护写入区": WRITE_REGION + "/", "代理证据区": EVIDENCE_REGION + "/",
        "外部锚点位置": str(ext_p.resolve()), "初始化时刻": _now(now), "初始化方": writer,
        "说明": ("同账户档：目录权限与钩子属编辑纪律，对账与锚点比对事后可查" if profile == "同账户档"
                else "分账户档：受保护写入区只给签批者账户写权限，代理账户不可写"),
    }
    atomic_write_json(deploy_config_path(root), cfg)
    cfg["权限核验结果"] = verify_permissions(root)
    cfg["新建目录"] = made
    return cfg


def save_permission_check(root: str | Path, now: str | None = None) -> dict:
    root = Path(root)
    cfg = load_config(root)
    if cfg is None:
        raise FileNotFoundError("部署配置不存在，先初始化受保护区")
    res = verify_permissions(root)
    cfg["权限核验结果"] = res
    cfg["权限核验时刻"] = _now(now)
    atomic_write_json(deploy_config_path(root), cfg)
    return res


def classify_write_target(root: str | Path, path: str | Path) -> dict:
    info = normalize_rel(root, path)
    rel = info["归一化路径"]
    return {
        "区域": info["区域"], "相对路径": rel, "在任务根内": info["在任务根内"],
        "受保护路径禁止直接写": is_protected_write_rel(rel),
        "代理证据区": is_evidence_rel(rel),
    }


def region_table() -> dict:
    return {
        REGION_WRITE: {"根": WRITE_REGION + "/", "子目录": list(WRITE_SUBDIRS),
                     "存": ["确认人实名映射", "签发记录", "检查点", "发布回执", "发布快照", "部署配置"]},
        REGION_EVIDENCE: {"根": EVIDENCE_REGION + "/", "子目录": list(EVIDENCE_SUBDIRS),
                        "存": ["审查回执", "读据快照", "检查证据", "版本快照原件", "修复尾行留存",
                              "导入快照", "导入旧台账复制"]},
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("用法：受保护区.py 初始化|状态|权限核验 --任务根 <路径> [--档位 同账户档|分账户档] [--外部锚点 <路径>]")
        return 2
    command = argv[0]
    args: dict = {}
    i = 1
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv):
            args[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    root = args.get("任务根", "")
    if not root:
        print(json.dumps({"结论": "停下报错", "原因码": "状态组合非法", "说明": "缺 --任务根"}, ensure_ascii=False))
        return 2
    if command == "初始化":
        res = init_task_root(root, profile=args.get("档位", "同账户档"), external_anchor=args.get("外部锚点", ""))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if command == "状态":
        cfg = load_config(root)
        print(json.dumps({"部署配置": cfg, "区域": region_table()}, ensure_ascii=False, indent=2))
        return 0
    if command == "权限核验":
        res = save_permission_check(root)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("两区齐全") else 1
    print(json.dumps({"结论": "停下报错", "原因码": "状态组合非法", "说明": "未知子命令"}, ensure_ascii=False))
    return 2


if __name__ == "__main__":
    sys.exit(main())
