#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事件日志与写入协议程序（GJ-37）：只追加事件日志、规范化序列化、哈希链、文件锁、尾行修复与分段归档。

规则以 05 号 §4、§5、§2.3 为准；本模块只做日志与协议原语，命令守卫与事务编排在 GJ-39 命令入口。
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SIB = _HERE.parent
for _d in ("GJ-36 公共底座程序",):
    _p = _SIB / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from 事件核公共 import (  # noqa: E402
    SCHEMA_VERSION, SER_VER, ENGINE_VERSION, GENESIS, atomic_write_bytes, atomic_write_json,
    canonical_bytes, event_hash, fsync_file, genesis_hash, load_json, nfc, sha256_hex,
)
from 事件版本升级器 import event_hash_by_version, supported_versions  # noqa: E402

RECHECK_FAULT_ENV = "EVENTLOG_WRITE_RECHECK_FAULT"
_IN_REPAIR = False

LOG_NAME = "事件日志.jsonl"
LOCK_NAME = "事件日志.lock"
MARKER_NAME = "事件日志.修复标记.json"
TAIL_DIR_REL = "受保护区/代理证据区/修复尾行"
ARCHIVE_DIR_REL = "归档"
PARAMS_FILE = _HERE / "参数缺省.json"
GJ04_PARAMS_FILE = _SIB / "GJ-04 判据参数与登记表" / "20-判定规则" / "05-核心机制参数.json"
TYPES_FILE = _HERE / "事件类型注册表.json"

CONTROL_EVENTS = ("修复", "命令拒绝", "命令意图", "失败", "门禁开立")


class 协议拒绝(Exception):
    """协议层拒绝：不留事件，返回原因码。"""

    def __init__(self, 原因码: str, 说明: str = ""):
        super().__init__(原因码)
        self.原因码 = 原因码
        self.说明 = 说明


class 停下报错(Exception):
    """未知类型、未知 schema、未知 ser_ver、哈希链中断、规则缺失等停下报错。"""

    def __init__(self, 原因码: str, 说明: str = ""):
        super().__init__(原因码)
        self.原因码 = 原因码
        self.说明 = 说明


class 写后失败(Exception):
    """写后复核失败：已转修复流程并记修复事件，返回失败由调用方重试。"""

    def __init__(self, 说明: str = "", 原因码: str = "哈希链中断"):
        super().__init__(说明 or 原因码)
        self.原因码 = 原因码
        self.说明 = 说明


def load_params() -> dict:
    raw = load_json(PARAMS_FILE, {}) or {}
    out = {"锁超时": 10.0, "租约时长": 28800, "时钟偏差容忍": 300, "归档事件数": 500, "归档字节": 1048576,
           "确认决期限天": 7, "nonce有效期小时": 24, "熔断阈值": 3}
    v = (raw.get("param.lock_timeout") or {}).get("缺省值")
    if isinstance(v, (int, float)):
        out["锁超时"] = float(v)
    v = (raw.get("param.lease_duration") or {}).get("缺省值")
    if isinstance(v, int):
        out["租约时长"] = v
    v = (raw.get("param.clock_skew_tolerance") or {}).get("缺省值")
    if isinstance(v, int):
        out["时钟偏差容忍"] = v
    seg = raw.get("param.archive_segment_threshold") or {}
    if isinstance(seg.get("事件数"), int):
        out["归档事件数"] = seg["事件数"]
    if isinstance(seg.get("字节"), int):
        out["归档字节"] = seg["字节"]
    v = (raw.get("param.confirm_decision_deadline") or {}).get("缺省值")
    if isinstance(v, int):
        out["确认决期限天"] = v
    v = (raw.get("param.nonce_ttl") or {}).get("缺省值")
    if isinstance(v, int):
        out["nonce有效期小时"] = v
    v = (raw.get("param.circuit_breaker_threshold") or {}).get("缺省值")
    if isinstance(v, int):
        out["熔断阈值"] = v
    # 批四并入 GJ-04 核心机制参数表，正本按逻辑名 core.params 取；缺文件时保留参数缺省.json 回退
    gj = _gj04_params()
    if gj:
        def _v(name):
            e = gj.get(name)
            return e.get("值") if isinstance(e, dict) else None

        def _u(name):
            e = gj.get(name)
            return str(e.get("单位") or "") if isinstance(e, dict) else ""

        v = _v("param.lock_timeout")
        if isinstance(v, (int, float)):
            out["锁超时"] = float(v)
        v = _v("param.lease_duration")
        if isinstance(v, (int, float)):
            out["租约时长"] = int(v * 3600) if "小时" in _u("param.lease_duration") else int(v)
        v = _v("param.clock_skew_tolerance")
        if isinstance(v, (int, float)):
            out["时钟偏差容忍"] = int(v * 60) if "分钟" in _u("param.clock_skew_tolerance") else int(v)
        v = _v("param.archive_segment_threshold")
        if isinstance(v, dict):
            if isinstance(v.get("事件数"), int):
                out["归档事件数"] = v["事件数"]
            if isinstance(v.get("字节"), int):
                out["归档字节"] = v["字节"]
        v = _v("param.confirm_decision_deadline")
        if isinstance(v, (int, float)):
            out["确认决期限天"] = int(v)
        v = _v("param.nonce_ttl")
        if isinstance(v, (int, float)):
            out["nonce有效期小时"] = int(v)
        v = _v("param.circuit_breaker_threshold")
        if isinstance(v, (int, float)):
            out["熔断阈值"] = int(v)
        v = _v("param.anchor_interval")
        if isinstance(v, (int, float)):
            out["锚点间隔"] = int(v)
        v = _v("param.redo_threshold")
        if isinstance(v, (int, float)):
            out["重做阈值"] = float(v) / 100.0 if float(v) > 1 else float(v)
    return out


def _gj04_params() -> dict:
    """读 GJ-04 核心机制参数表；文件缺失或不可读时返回空字典。"""
    try:
        raw = load_json(GJ04_PARAMS_FILE, {}) or {}
    except Exception:
        return {}
    p = raw.get("参数") if isinstance(raw, dict) else None
    return p if isinstance(p, dict) else {}


def load_event_types() -> dict:
    data = load_json(TYPES_FILE)
    if not isinstance(data, dict) or not isinstance(data.get("事件类型"), dict):
        raise 停下报错("规则缺失", "事件类型注册表读不了")
    return data["事件类型"]


def log_path(root: str | Path) -> Path:
    return Path(root) / LOG_NAME


def marker_path(root: str | Path) -> Path:
    return Path(root) / MARKER_NAME


def _acquire(handle, timeout: float) -> bool:
    end = time.time() + max(0.0, timeout)
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.time() >= end:
                return False
            time.sleep(0.02)


def _release(handle) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


class 日志锁:
    """事件日志文件锁：独占；取锁超时抛协议拒绝「锁超时」。"""

    def __init__(self, root: str | Path, timeout: float | None = None):
        self.root = Path(root)
        self.timeout = float(timeout if timeout is not None else load_params()["锁超时"])
        self._fh = None

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=True)
        lp = self.root / LOCK_NAME
        self._fh = open(lp, "a+b")
        try:
            self._fh.seek(0, os.SEEK_END)
            if self._fh.tell() == 0:
                self._fh.write(b"\0")
                self._fh.flush()
        except OSError:
            pass
        if not _acquire(self._fh, self.timeout):
            self._fh.close()
            self._fh = None
            raise 协议拒绝("锁超时")
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._fh is not None:
            _release(self._fh)
            self._fh.close()
            self._fh = None
        return False


def _parse_line(raw: bytes):
    """解析并核验一行：UTF-8、JSON 对象、规范化字节一致、哈希正确。返回事件或 None。

    解析出的对象带未登记 ser_ver 时停下报错「未知 ser_ver」，不按尾行损坏吞掉。
    """
    try:
        text = raw.decode("utf-8")
        obj = json.loads(text)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    if "ser_ver" in obj and obj.get("ser_ver") not in supported_versions():
        raise 停下报错("未知 ser_ver", "序列化版本未登记：%r" % (obj.get("ser_ver"),))
    try:
        if canonical_bytes(obj) != raw:
            return None
        if obj.get("hash") != event_hash_by_version(obj):
            return None
    except KeyError:
        raise 停下报错("未知 ser_ver", "序列化版本未登记：%r" % (obj.get("ser_ver"),))
    except Exception:
        return None
    return obj


def read_valid(root: str | Path) -> tuple[list[dict], dict]:
    """读有效事件与尾行状态。只读命令遇尾行不完整以最后有效事件为准。

    返回 (events, tail)；tail 字段：修复需要、截断位置、尾行原文、前有效序号、前有效哈希、错型、事件数。
    中间行损坏或序号不连续抛停下报错「哈希链中断」。
    """
    root = Path(root)
    p = log_path(root)
    data = p.read_bytes() if p.is_file() else b""
    events: list[dict] = []
    tail = {"修复需要": False, "截断位置": len(data), "尾行原文": b"", "前有效序号": 0,
            "前有效哈希": GENESIS, "错型": "", "事件数": 0}
    if not data:
        if marker_path(root).is_file():
            tail["修复需要"] = True
            tail["错型"] = "存在修复标记"
        return events, tail
    lines = data.split(b"\n")
    if data.endswith(b"\n"):
        complete = lines[:-1]
        partial = b""
    else:
        complete = lines[:-1]
        partial = lines[-1]
    offset = 0
    n = len(complete)
    for i, raw in enumerate(complete):
        ev = _parse_line(raw)
        is_last = (i == n - 1)
        if ev is None:
            if is_last and not partial_excluded(ev):
                # 末行可归为不完整尾行：截断到本行起点
                tail.update({"修复需要": True, "截断位置": offset, "尾行原文": raw + partial,
                             "错型": "末行校验不符", "事件数": len(events)})
                return events, tail
            raise 停下报错("哈希链中断", "第 %d 条完整行解析或哈希不符" % (i + 1))
        if ev.get("seq") != i + 1:
            if is_last and not partial:
                tail.update({"修复需要": True, "截断位置": offset, "尾行原文": raw,
                             "错型": "末行序号不连续", "事件数": len(events)})
                return events, tail
            raise 停下报错("哈希链中断", "第 %d 条事件序号不连续" % (i + 1))
        expect_prev = events[-1]["hash"] if events else GENESIS
        if ev.get("prev_hash") != expect_prev:
            if is_last and not partial:
                tail.update({"修复需要": True, "截断位置": offset, "尾行原文": raw,
                             "错型": "末行前序哈希不符", "事件数": len(events)})
                return events, tail
            raise 停下报错("哈希链中断", "第 %d 条事件前序哈希不符" % (i + 1))
        events.append(ev)
        offset += len(raw) + 1
    if partial:
        tail.update({"修复需要": True, "截断位置": offset, "尾行原文": partial,
                     "错型": "尾行半写", "事件数": len(events)})
    if marker_path(root).is_file():
        tail["修复需要"] = True
        tail["错型"] = tail["错型"] or "存在修复标记"
    tail["前有效序号"] = events[-1]["seq"] if events else 0
    tail["前有效哈希"] = events[-1]["hash"] if events else GENESIS
    tail["事件数"] = len(events)
    return events, tail


def partial_excluded(_ev) -> bool:
    return False


def task_root_id_of(events: list[dict]) -> str:
    for ev in events:
        if ev.get("type") in ("基线导入", "开工"):
            v = str((ev.get("payload") or {}).get("任务根编号") or "")
            if v:
                return v
    return ""


def _fields(seq: int, task_root_id: str, prev_hash: str, *, command_id: str, idem_key: str,
            causation: str, actor: dict, step: str, etype: str, payload: dict) -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "ser_ver": SER_VER,
        "seq": seq,
        "evt_id": "%s-E%d" % (task_root_id, seq),
        "command_id": command_id,
        "idem_key": idem_key,
        "causation": causation,
        "actor": actor,
        "step": step,
        "type": etype,
        "payload": payload,
        "prev_hash": prev_hash,
    }


def write_event_locked(root: str | Path, task_root_id: str, seq: int, prev_hash: str, *,
                       command_id: str, idem_key: str, causation: str = "", actor: dict | None = None,
                       step: str = "", etype: str, payload: dict) -> dict:
    """在已持锁、已修复的前提下追加一条事件并 fsync，写后复读尾行核序号与哈希。"""
    root = Path(root)
    ev = _fields(seq, task_root_id, prev_hash, command_id=command_id, idem_key=idem_key,
                 causation=causation, actor=actor or {"kind": "会话", "role": "写者会话", "session": ""},
                 step=step, etype=etype, payload=payload)
    ev["hash"] = event_hash(ev)
    line = canonical_bytes(ev) + b"\n"
    p = log_path(root)
    with open(p, "ab") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())
    # 写后复核（可注入故障用于验收写后复核失败转修复）
    global _IN_REPAIR
    if not _IN_REPAIR and os.environ.get(RECHECK_FAULT_ENV) == "1":
        os.environ.pop(RECHECK_FAULT_ENV, None)
        with open(p, "ab") as fh:
            fh.write(b'{"partial":')
            fh.flush()
            os.fsync(fh.fileno())
    data = p.read_bytes()
    tail_line = data.rsplit(b"\n", 2)[-2] if data.endswith(b"\n") else b""
    try:
        back = _parse_line(tail_line)
    except 停下报错:
        back = None
    if not back or back.get("seq") != seq or back.get("hash") != ev["hash"]:
        if _IN_REPAIR:
            raise 停下报错("哈希链中断", "写尾行复核失败：seq=%d" % seq)
        # 05 号 §5.2 第 10 步与 §5.6：转修复流程并记修复事件，返回失败由调用方重试
        _IN_REPAIR = True
        try:
            repair_locked(root, task_root_id, actor or {"kind": "会话", "role": "写者会话", "session": ""}, "")
        except 停下报错:
            raise
        finally:
            _IN_REPAIR = False
        raise 写后失败("写尾行复核失败已转修复，seq=%d" % seq)
    return ev


def _repair_event_fields(marker: dict) -> dict:
    return {
        "截断位置": marker["截断位置"],
        "被截断尾行摘要": marker["被截断尾行摘要"],
        "留存位置": marker["留存位置"],
        "原尾行长度": marker["原尾行长度"],
        "前有效序号": marker["前有效序号"],
        "前有效哈希": marker["前有效哈希"],
    }


def _append_repair(root: Path, task_root_id: str, marker: dict, actor: dict, now: str) -> dict:
    seq = int(marker["前有效序号"]) + 1
    prev_hash = str(marker["前有效哈希"])
    return write_event_locked(
        root, task_root_id, seq, prev_hash,
        command_id="修复-%d" % seq, idem_key="修复-%s-%d" % (str(marker["被截断尾行摘要"])[:8], seq),
        causation="", actor=actor, step="", etype="修复", payload=_repair_event_fields(marker))


def _save_tail(root: Path, marker: dict, tail_bytes: bytes) -> None:
    rel = str(marker["留存位置"]).replace("\\", "/")
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(p, tail_bytes)


def repair_locked(root: str | Path, task_root_id: str, actor: dict, now: str) -> dict | None:
    """在已持锁内遇尾行不完整或修复标记时按 05 号 §4.5 四步修复或重做；返回修复事件或 None。"""
    root = Path(root)
    p = log_path(root)
    mp = marker_path(root)
    # 一、存在修复标记：按标记幂等重做
    if mp.is_file():
        marker = load_json(mp)
        if not isinstance(marker, dict):
            raise 停下报错("哈希链中断", "修复标记损坏")
        tail_bytes = p.read_bytes()[int(marker["截断位置"]):] if p.is_file() else b""
        save_p = root / str(marker["留存位置"]).replace("\\", "/")
        if not save_p.is_file():
            if sha256_hex(tail_bytes[: int(marker["原尾行长度"])]) == marker["被截断尾行摘要"] and tail_bytes:
                _save_tail(root, marker, tail_bytes[: int(marker["原尾行长度"])])
            else:
                raise 停下报错("哈希链中断", "修复标记所记留存文件缺失且尾行原文不符")
        # 核尾行是否已是与标记一致的修复事件
        events, tail = read_valid(root)
        for ev in events:
            pass
        last = events[-1] if events else None
        ok_last = False
        if last is not None and last.get("type") == "修复" and last.get("seq") == int(marker["前有效序号"]) + 1:
            if last.get("payload") == _repair_event_fields(marker):
                ok_last = True
        if ok_last:
            mp.unlink(missing_ok=True)
            return last
        # 否则截断到前有效序号，追加修复事件并移除标记
        data = p.read_bytes()
        cut = int(marker["截断位置"])
        if len(data) < cut:
            raise 停下报错("哈希链中断", "日志长度小于修复标记所记截断位置")
        with open(p, "r+b") as fh:
            fh.truncate(cut)
        ev = _append_repair(root, task_root_id, marker, actor, now)
        fsync_file(p)
        mp.unlink(missing_ok=True)
        return ev
    # 二、无标记但尾行不完整：四步修复
    events, tail = read_valid(root)
    if not tail.get("修复需要"):
        return None
    cut = int(tail["截断位置"])
    raw = bytes(tail["尾行原文"])
    if not raw:
        return None
    digest = sha256_hex(raw)
    rel = "%s/修复尾行-%d-%s.txt" % (TAIL_DIR_REL, len(events) + 1, digest[:8])
    marker = {
        "截断位置": cut,
        "被截断尾行摘要": digest,
        "留存位置": rel,
        "原尾行长度": len(raw),
        "前有效序号": int(tail["前有效序号"]),
        "前有效哈希": str(tail["前有效哈希"]),
    }
    # 第 1 步：先写修复标记并 fsync；写失败不得截断
    atomic_write_json(mp, marker)
    # 第 2 步：被截断尾行原文留存
    _save_tail(root, marker, raw)
    # 第 3 步：截断到上一有效事件边界
    with open(p, "r+b") as fh:
        fh.truncate(cut)
        fh.flush()
        os.fsync(fh.fileno())
    # 第 4 步：追加修复事件并移除修复标记
    ev = _append_repair(root, task_root_id, marker, actor, now)
    fsync_file(p)
    mp.unlink(missing_ok=True)
    return ev


def verify_chain(root: str | Path, params: dict | None = None, anchor_check: bool = True) -> dict:
    """校验链（只读）：哈希链、序号连续性、尾行完整性与锚点比对分项结果。锚点异常只报告三子码。"""
    root = Path(root)
    out = {
        "命令": "校验链",
        "哈希链": "通过",
        "序号连续性": "通过",
        "尾行完整": "通过",
        "修复标记": "无",
        "事件数": 0,
        "头序号": 0,
        "头哈希": "",
        "锚点比对": {"结论": "", "子码": []},
        "结论": "通过",
        "原因码": "",
        "诊断": [],
    }
    try:
        events, tail = read_valid(root)
    except 停下报错 as exc:
        out.update({"哈希链": "不通过", "结论": "停下报错", "原因码": exc.原因码,
                    "诊断": [exc.说明 or exc.原因码]})
        return out
    # 逐条复算规范化字节与哈希
    bad = None
    prev = GENESIS
    for i, ev in enumerate(events):
        try:
            h = event_hash_by_version(ev)
        except Exception:
            h = ""
        if ev.get("hash") != h or ev.get("prev_hash") != prev or ev.get("seq") != i + 1:
            bad = i + 1
            break
        prev = ev.get("hash")
    if bad is not None:
        out.update({"哈希链": "不通过", "结论": "停下报错", "原因码": "哈希链中断",
                    "诊断": ["第 %d 条事件复算不符" % bad]})
    out["事件数"] = len(events)
    out["头序号"] = events[-1]["seq"] if events else 0
    out["头哈希"] = events[-1]["hash"] if events else GENESIS
    if tail.get("修复需要"):
        out["尾行完整"] = "不完整"
        out["原因码"] = out.get("原因码") or "尾行不完整待修复"
        out["结论"] = "发现异常" if out["结论"] == "通过" else out["结论"]
    if marker_path(root).is_file():
        out["修复标记"] = "存在"
    if anchor_check:
        if bad is not None:
            out["锚点比对"] = {"结论": "未比对", "子码": [], "说明": "哈希链不通过，锚点不改写只报告"}
        else:
            try:
                if str(_SIB / "GJ-41 受保护区程序") not in sys.path:
                    sys.path.insert(0, str(_SIB / "GJ-41 受保护区程序"))
                from 锚点 import check_anchors
                ac = check_anchors(root, events, out["头序号"], out["头哈希"])
            except Exception as exc:  # 锚点读取异常只读报告，不写事件
                ac = {"结论": "发现异常", "子码": ["锚点缺失"], "诊断": ["锚点读取失败：%s" % exc],
                      "锚点数": 0, "最新锚点序号": 0, "头序号": out["头序号"], "外部可达": False,
                      "外部位置": ""}
            out["锚点比对"] = ac
            if ac.get("子码"):
                out["结论"] = "发现异常" if out["结论"] == "通过" else out["结论"]
                out["原因码"] = out.get("原因码") or "；".join(ac["子码"])
                out["诊断"] = list(out.get("诊断") or []) + list(ac.get("诊断") or [])
                out["告警"] = list(ac["子码"])
    return out


def archive_if_needed(root: str | Path, params: dict | None = None, now: str | None = None) -> dict | None:
    """分段归档：按每 500 条事件或 1 MB 先到切段，复制成段并落校验清单；不删除原始事件。"""
    root = Path(root)
    pr = load_params()
    if params:
        pr.update(params)
    events, tail = read_valid(root)
    if not events:
        return None
    arch_dir = root / ARCHIVE_DIR_REL
    last_end = 0
    if arch_dir.is_dir():
        for f in arch_dir.glob("校验清单-*.json"):
            item = load_json(f)
            if isinstance(item, dict) and isinstance(item.get("止序号"), int):
                last_end = max(last_end, item["止序号"])
    pending = [ev for ev in events if ev["seq"] > last_end]
    if not pending:
        return None
    data = log_path(root).read_bytes()
    lines = [ln for ln in data.split(b"\n") if ln.strip()]
    max_n = int(pr["归档事件数"])
    max_b = int(pr["归档字节"])
    seg_events = []
    seg_bytes = 0
    cut_by_bytes = False
    for ev in pending:
        raw = lines[int(ev["seq"]) - 1]
        if seg_events and (len(seg_events) >= max_n or seg_bytes + len(raw) + 1 > max_b):
            cut_by_bytes = seg_bytes + len(raw) + 1 > max_b
            break
        seg_events.append((ev, raw))
        seg_bytes += len(raw) + 1
        if len(seg_events) >= max_n or seg_bytes >= max_b:
            break
    if len(seg_events) < max_n and seg_bytes < max_b and not cut_by_bytes:
        return None
    seg_lines = [raw for _ev, raw in seg_events]
    start, end = seg_events[0][0]["seq"], seg_events[-1][0]["seq"]
    arch_dir.mkdir(parents=True, exist_ok=True)
    seg_file = arch_dir / ("事件-%d-%d.jsonl" % (start, end))
    seg_data = b"\n".join(seg_lines) + b"\n"
    atomic_write_bytes(seg_file, seg_data)
    manifest = {
        "起序号": start,
        "止序号": end,
        "起哈希": seg_events[0][0]["hash"],
        "止哈希": seg_events[-1][0]["hash"],
        "段sha256": sha256_hex(seg_data),
        "切段时刻": now or datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "事件数": len(seg_events),
        "段字节": len(seg_data),
    }
    atomic_write_json(arch_dir / ("校验清单-%d-%d.json" % (start, end)), manifest)
    return manifest


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="GJ-37 事件日志校验链命令行（只读）")
    ap.add_argument("命令", choices=["校验链"])
    ap.add_argument("--任务根", required=True)
    a = ap.parse_args()
    print(json.dumps(verify_chain(a.任务根), ensure_ascii=False, indent=2))
