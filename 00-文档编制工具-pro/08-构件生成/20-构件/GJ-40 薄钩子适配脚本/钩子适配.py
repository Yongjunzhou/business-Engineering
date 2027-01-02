#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""薄钩子适配脚本（GJ-40）：九只钩子归入读投影、登记回执、拦截直接写三类的薄适配。

规则以 02 号方案 §3.11、04 号 T10 与 06 号 §5 至 §9 为准。钩子只认原因码，不解析展示文本，
不自判业务状态；读投影经命令入口只读命令取任务状态简报与派生视图，登记经命令入口与单写者协议。
钩子超时或异常写可观测错误台账，不阻断成死循环；Stop 在 stop_hook_active 为真时不再拦。
"""

from __future__ import annotations

import json
import re
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_COMP = _HERE.parent
for _d in ("GJ-36 公共底座程序", "GJ-37 事件日志与写入协议程序", "GJ-38 状态投影与派生视图程序",
           "GJ-39 统一命令入口程序", "GJ-41 受保护区程序"):
    _p = _COMP / _d
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import 命令入口 as E  # noqa: E402
from 事件核公共 import file_fp_v1  # noqa: E402
from 事件日志 import load_params  # noqa: E402
import 受保护区 as 受保护区模块  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
MAPPING_FILE = _HERE / "钩子映射.json"
LOG_NAME = "事件日志.jsonl"
ERROR_LEDGER = "钩子运行记录.jsonl"
PROTECTED_STATE_FILES = ("事件日志.jsonl", "事件日志.lock", "事件日志.修复标记.json")
PROTECTED_PREFIXES = ("受保护区/受保护写入区/",)
STRUCTURED_KEYS = ("角色", "子代理会话编号", "所审版本指纹", "结论", "证据与回执路径", "sha256", "规则版本")
HOOK_NAMES = ("会话启动", "写入前查", "写入后查", "收工检查", "子代理闸", "子代理收工", "提示词前置", "首动作锁", "工具前置")
BLOCKED_ALLOW_COMMANDS = ("看状态", "校验链", "对账", "预演", "重建视图", "收口判定",
                          "签发确认卡", "确认签署", "停点答复", "确认人裁定", "变更确认人", "更正",
                          "暂停", "取消", "释放任务", "重开任务", "重开一步", "交接", "迁移规则",
                          "发布", "占用", "接管", "释放占用", "登记子代理事件", "登记拦截", "登记熔断",
                          "登记漂移", "写入登记", "恢复")


def load_mapping() -> dict:
    try:
        d = json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _now() -> str:
    return datetime.now(TZ8).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _switched_root(anc: Path) -> bool:
    """已过切换门判据：事件日志含新核开工事件；已导入未切换与已退回旧核按旧路。"""
    p = anc / LOG_NAME
    if not p.is_file():
        return False
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if isinstance(ev, dict) and ev.get("type") == "开工":
                return True
    except OSError:
        return False
    return False


def find_event_root(start: str | Path | None) -> Path | None:
    """从给定路径或当前目录向上找已过切换门的任务根；未切换返回 None。"""
    if start is None:
        return None
    p = Path(start)
    try:
        p = p.resolve()
    except Exception:
        return None
    if p.is_file():
        p = p.parent
    for anc in [p] + list(p.parents):
        try:
            if _switched_root(anc):
                return anc
        except OSError:
            continue
    return None


def _cwd(data: dict) -> Path:
    try:
        return Path(str(data.get("cwd") or ".")).resolve()
    except Exception:
        return Path(".").resolve()


def _session(data: dict) -> str:
    return str(data.get("session_id") or data.get("session") or "会话-钩子")


def _tool_paths(data: dict) -> list[Path]:
    inp = data.get("tool_input") or {}
    outs = []
    for k in ("file_path", "notebook_path", "path"):
        v = inp.get(k)
        if v:
            try:
                outs.append(Path(str(v)).resolve())
            except Exception:
                pass
    return outs


def root_for(data: dict, prefer_target: bool = False) -> Path | None:
    """按显式 task_root、目标路径祖先或 cwd 祖先定位新核任务根。"""
    if data.get("task_root"):
        r = find_event_root(data.get("task_root"))
        if r is not None:
            return r
    if prefer_target:
        for p in _tool_paths(data):
            r = find_event_root(p if p.is_dir() else p.parent)
            if r is not None:
                return r
    return find_event_root(_cwd(data))


def record_hook_error(root: Path, hook: str, session: str, kind: str, detail: str, elapsed: float = 0.0) -> None:
    """钩子超时或异常按可观测错误记录，派生留证不进事件日志。"""
    try:
        rec = {"时刻": _now(), "钩子": hook, "会话": session, "异常类": kind,
               "说明": str(detail)[:500], "耗时秒": round(float(elapsed), 4), "处置": "放行并记录"}
        p = Path(root) / ERROR_LEDGER
        with open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _call(root: Path, command: str, params: dict, session: str, cid_prefix: str, expect: int | None = None):
    cid = "%s-%s" % (cid_prefix, secrets.token_hex(6))
    try:
        return E.执行(root, command, params, 角色="钩子", 会话=session, 命令编号=cid, 期望序号=expect)
    except Exception as exc:  # 钩子调用异常返回空结果由调用方记可观测错误
        return {"结论": "停下报错", "原因码": "状态组合非法", "说明": str(exc)}


def read_brief(root: Path) -> tuple[dict, dict]:
    r = E.执行(root, "看状态", {})
    res = r.get("结果") or {}
    return r, (res.get("状态简报") or {})


def _is_blocked(brief: dict) -> bool:
    if brief.get("任务态") == "已阻塞":
        return True
    for x in brief.get("阻塞项") or []:
        if not isinstance(x, dict):
            continue
        if x.get("来源") == "熔断" or x.get("类别") == "熔断后允许停":
            return True
        ic = x.get("拦截命令集")
        if x.get("门禁类型") == "阻断" and isinstance(ic, list) and ic == ["全部改写命令"]:
            return True
    return False


def _bash_targets(cmd_text: str) -> list[str]:
    """Bash 写文件目标解析：重定向、tee、复制、改名、touch、open 写模式与受保护区字面路径。"""
    text = cmd_text or ""
    out: list[str] = []
    pats = [
        r"(?:>>?|1>>?|2>>?)\s*(['\"]?)([^\s'\"|;&]+)\1",
        r"\btee\s+(?:-a\s+)?(['\"]?)([^\s'\"|;&]+)\1",
        r"\b(?:cp|mv|copy|move)\s+[^\s]+\s+(['\"]?)([^\s'\"|;&]+)\1",
        r"\btouch\s+(['\"]?)([^\s'\"|;&]+)\1",
        r"open\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"][wax]",
        r"['\"]([^'\"]*受保护区[^'\"]*)['\"]",
    ]
    for pat in pats:
        for m in re.finditer(pat, text):
            v = m.group(m.lastindex or m.lastindex - 1) if m.lastindex else m.group(0)
            v = (v or "").strip()
            if v and not v.startswith("-") and v not in out:
                out.append(v)
    return out


def _registered_paths(root: Path) -> dict:
    """registered paths from 展示件清单 view (path -> fingerprint)."""
    out: dict = {}
    try:
        rv = E.执行(root, "重建视图", {"写视图": False})
        views = rv.get("结果") or {}
        for row in (views.get("展示件清单") or []):
            if isinstance(row, dict) and row.get("路径"):
                out[str(row.get("路径", ""))] = str(row.get("内容指纹", "") or "")
    except Exception:
        pass
    return out


def _is_check_command(cmd_text: str) -> bool:
    t = cmd_text or ""
    return ("04-五查总跑.py" in t or "五查总跑" in t or "机械检查" in t)


def _tool_failed(data: dict) -> bool:
    resp = data.get("tool_response")
    if isinstance(resp, dict):
        for k in ("exitCode", "exit_code", "returncode"):
            if k in resp:
                try:
                    if int(resp.get(k) or 0) != 0:
                        return True
                except Exception:
                    pass
        if resp.get("is_error") or resp.get("interrupted"):
            return True
        txt = str(resp.get("stderr", "") or "") + str(resp.get("stdout", "") or "")
        if "[FAIL]" in txt or "Traceback" in txt:
            return True
    txt2 = str(data.get("stderr", "") or "")
    return "[FAIL]" in txt2


def register_intercept(root: Path, session: str, code: str, event_seq: int = 0, params_fp: str = "") -> dict:
    """登记拦截并按阈值尝试登记熔断；跨轮计数由事件日志持久。"""
    cid = "HK-INT-%s" % secrets.token_hex(6)
    r_int = _call(root, "登记拦截", {
        "拦截实例编号": cid, "原因码": code, "会话": session,
        "事件序号": int(event_seq or 0), "参数指纹": params_fp or code,
    }, session, "HK-INT")
    threshold = int(load_params().get("熔断阈值", 3) or 3)
    r_st = E.执行(root, "看状态", {})
    counts = (r_st.get("结果") or {}).get("拦截计数") or {}
    rounds = (r_st.get("结果") or {}).get("熔断轮次") or {}
    count = int(counts.get(code, 0) or 0)
    round_no = int(rounds.get("%s|%s" % (code, session), 0) or 0) + 1
    r_cb = {"结论": "未达阈值", "原因码": "阈值未达", "待裁定编号": ""}
    if count >= threshold:
        r_cb = _call(root, "登记熔断", {"原因码": code, "会话": session, "熔断轮次": round_no}, session, "HK-CB")
    fused = r_cb.get("结论") == "成功"
    if not fused:
        _r, brief = read_brief(root)
        if brief.get("任务态") == "已阻塞" and r_cb.get("原因码") == "状态组合非法":
            fused = True
    return {"拦截登记": r_int, "登记熔断": r_cb, "已熔断": fused,
            "拦截登记结论": r_int.get("结论"), "拦截登记原因码": r_int.get("原因码", ""),
            "熔断结论": r_cb.get("结论"), "熔断原因码": r_cb.get("原因码", ""),
            "待裁定编号": r_cb.get("待裁定编号", "")}


def _deny_pre(msg: str) -> int:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }, ensure_ascii=False))
    return 2


def _deny_stderr(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


# ------------------------------------------------------------------ 九只钩子适配函数

def h_会话启动(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data)
    if root is None:
        return 0
    r, brief = read_brief(root)
    print("任务状态简报（投影视图，只读）")
    if r.get("结论") != "成功":
        print("原因码：%s" % (r.get("原因码") or "规则缺失"))
        return 0
    print("任务态：%s｜占用态：%s｜当前步：%s｜步骤相位：%s" % (
        brief.get("任务态", ""), brief.get("占用态", ""), brief.get("当前步", ""), brief.get("步骤相位", "")))
    blocked = "、".join(str(x.get("项编号", "")) for x in (brief.get("阻塞项") or []) if isinstance(x, dict)) or "无"
    pend = "、".join(str(x) for x in (brief.get("待裁定编号") or [])) or "无"
    print("阻塞项：%s｜待裁定编号：%s｜下一步可执行命令：%s" % (
        blocked, pend, "、".join(brief.get("下一步可执行命令") or [])))
    print("最后事件序号：%s｜头哈希：%s" % (brief.get("最后事件序号", 0), brief.get("头哈希", "")))
    res_all = r.get("结果") or {}
    print("生成序号：%s｜规则表版本：%s" % (brief.get("最后事件序号", 0), res_all.get("规则表版本", "") or "未固定"))
    overdue = brief.get("超期项") or []
    if overdue:
        print("超期项：%s" % json.dumps(overdue, ensure_ascii=False))
    if r.get("原因码"):
        print("原因码：%s" % r.get("原因码"))
    return 0


def h_提示词前置(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data)
    if root is None:
        return 0
    r, brief = read_brief(root)
    if r.get("结论") != "成功":
        print("投影视图：原因码 %s，只读报告" % (r.get("原因码") or "规则缺失"))
        return 0
    blocked = "、".join(str(x.get("项编号", "")) for x in (brief.get("阻塞项") or []) if isinstance(x, dict)) or "无"
    pend = "、".join(str(x) for x in (brief.get("待裁定编号") or [])) or "无"
    print("投影视图（只读）：任务态 %s｜步骤相位 %s｜阻塞项 %s｜待裁定编号 %s｜原因码 %s" % (
        brief.get("任务态", ""), brief.get("步骤相位", ""), blocked, pend, r.get("原因码", "") or "无"))
    print("提示：钩子只贴投影视图，不判语义；下一步可执行命令：%s" % "、".join(brief.get("下一步可执行命令") or []))
    return 0


def h_写入前查(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data, prefer_target=True)
    if root is None:
        return 0
    session = _session(data)
    tool = str(data.get("tool_name") or "")
    targets = list(_tool_paths(data))
    if tool == "Bash":
        cmd_text = str((data.get("tool_input") or {}).get("command") or "")
        for t in _bash_targets(cmd_text):
            p = Path(t)
            if not p.is_absolute():
                p = _cwd(data) / p
            try:
                targets.append(p.resolve())
            except Exception:
                pass
        for t in (data.get("_bash_write_targets") or []):
            try:
                targets.append(Path(str(t)).resolve())
            except Exception:
                pass
    in_root: list[dict] = []
    for t in targets:
        info = 受保护区模块.classify_write_target(root, t)
        if not info.get("在任务根内"):
            continue
        rel = info["相对路径"]
        try:
            if str(_HERE.parent / "GJ-42 旧状态导入器与切换适配程序") not in sys.path:
                sys.path.insert(0, str(_HERE.parent / "GJ-42 旧状态导入器与切换适配程序"))
            import 切换适配 as _SW  # noqa: E402
            if _SW.旧状态文件(root, rel):
                register_intercept(root, session, "状态组合非法", params_fp=rel)
                return _deny_pre("写入前查：已切换任务根的旧状态文件只读（原因码 状态组合非法）；"
                                 "状态只经新核命令入口写入。")
        except Exception:
            pass
        if info.get("受保护路径禁止直接写"):
            register_intercept(root, session, "受保护路径禁止直接写", params_fp=rel)
            return _deny_pre("写入前查：受保护路径禁止直接写（原因码 受保护路径禁止直接写）；"
                             "受保护写入区与事件日志只经命令入口写入。")
        if info.get("代理证据区"):
            register_intercept(root, session, "状态组合非法", params_fp=rel)
            return _deny_pre("写入前查：代理证据区不经命令直接写被拒（原因码 状态组合非法）；"
                             "证据原件只经命令写入代理证据区。")
        in_root.append(info)
    # 受管文件走预演；未登记文件只在熔断或已阻塞时封阻
    registered = _registered_paths(root)
    for info in in_root:
        rel = info["相对路径"]
        if rel in registered:
            pr = E.执行(root, "预演", {"目标命令": "覆盖", "路径": rel}, 角色="钩子", 会话=session)
            concl = str(pr.get("结论") or "")
            code = str(pr.get("原因码") or "")
            if concl != "放行":
                if code and code not in ("尾行不完整待修复",):
                    register_intercept(root, session, code, params_fp=rel)
                tid = str(pr.get("待裁定编号") or "")
                msg = "写入前查：预演 覆盖 结论 %s，原因码 %s" % (concl or "拒绝", code or "状态组合非法")
                if tid:
                    msg += "；待裁定编号 %s" % tid
                return _deny_pre(msg)
            continue
        _r, brief = read_brief(root)
        if _is_blocked(brief):
            out = register_intercept(root, session, "状态组合非法", params_fp="写入前查")
            msg = "写入前查：任务已阻塞，全部改写命令被阻断项拦截（原因码 状态组合非法）"
            if out.get("待裁定编号"):
                msg += "；待裁定编号 %s" % out["待裁定编号"]
            return _deny_pre(msg)
    if not in_root:
        _r, brief = read_brief(root)
        if _is_blocked(brief):
            out = register_intercept(root, session, "状态组合非法", params_fp="写入前查")
            msg = "写入前查：任务已阻塞，全部改写命令被阻断项拦截（原因码 状态组合非法）"
            if out.get("待裁定编号"):
                msg += "；待裁定编号 %s" % out["待裁定编号"]
            return _deny_pre(msg)
    return 0


def h_写入后查(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data, prefer_target=True)
    if root is None:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool not in ("Write", "Edit", "NotebookEdit", "Bash"):
        return 0
    session = _session(data)
    if tool == "Bash":
        cmd_text = str((data.get("tool_input") or {}).get("command") or "")
        if _is_check_command(cmd_text) and _tool_failed(data):
            out = register_intercept(root, session, "状态组合非法", params_fp="写入后查检查失败")
            tid = out.get("待裁定编号") or ""
            return _deny_stderr("写入后查：检查命令非零退出，已记拦截并计数（原因码 状态组合非法）"
                                + ("；待裁定编号 %s" % tid if tid else ""))
        paths = []
        for t in _bash_targets(cmd_text):
            p = Path(t)
            if not p.is_absolute():
                p = _cwd(data) / p
            try:
                paths.append(p.resolve())
            except Exception:
                pass
        for t in (data.get("_bash_write_targets") or []):
            try:
                paths.append(Path(str(t)).resolve())
            except Exception:
                pass
    else:
        paths = _tool_paths(data)
    if not paths:
        return 0
    registered_map = _registered_paths(root)
    last_rc = None
    last_diff = False
    last_tid = ""
    for t in paths:
        info = 受保护区模块.classify_write_target(root, t)
        if not info.get("在任务根内"):
            continue
        rel = info["相对路径"]
        if not t.is_file():
            continue
        try:
            fp_after = file_fp_v1(t)
        except Exception as exc:
            record_hook_error(root, "写入后查", session, type(exc).__name__, str(exc))
            return 0
        if info["区域"] in (受保护区模块.REGION_EVIDENCE, 受保护区模块.REGION_WRITE):
            # 绕过命令写入受保护区：经登记漂移事后发现
            r = _call(root, "登记漂移", {
                "文件路径": rel, "现行指纹": fp_after, "判定来源": "写入后查",
                "区域": "代理证据区" if info["区域"] == 受保护区模块.REGION_EVIDENCE else "受保护写入区",
            }, session, "HK-EV")
            if r.get("结论") == "成功":
                last_rc = 2
                last_diff = True
                last_tid = str(r.get("待裁定编号", "") or "")
            continue
        registered = str(registered_map.get(rel, "") or "")
        diff = bool(registered) and registered != fp_after
        result = "差异" if diff else "一致"
        r = _call(root, "写入登记", {
            "文件路径": rel, "写后指纹": fp_after, "写入前登记指纹": registered,
            "会话": session, "工具": tool, "漂移检查结果": result,
        }, session, "HK-WR")
        if r.get("结论") != "成功":
            record_hook_error(root, "写入后查", session, "登记失败", str(r.get("原因码", "")))
            last_rc = 2
            continue
        if diff:
            last_rc = 2
            last_diff = True
            last_tid = str(r.get("待裁定编号", "") or "")
    if last_rc == 2:
        return _deny_stderr("写入后查：写后指纹与登记不符，已登记漂移并开立阻断项与待裁定项；待裁定编号 %s"
                            % (last_tid or "见状态简报"))
    return 0


def h_收工检查(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data)
    if root is None:
        return 0
    if bool(data.get("stop_hook_active")):
        return 0
    session = _session(data)
    r = E.执行(root, "收口判定", {})
    if r.get("结论") == "可停":
        return 0
    _r, brief = read_brief(root)
    if brief.get("任务态") == "已阻塞":
        return 0
    code = str(r.get("原因码") or "门禁项未闭合")
    out = register_intercept(root, session, code, event_seq=int(brief.get("最后事件序号", 0) or 0),
                             params_fp="收口判定")
    if out.get("已熔断"):
        print("收工检查：同一原因码重复拦截达阈值，已登记熔断并转待裁定，允许本轮停止；待裁定编号 %s"
              % (out.get("待裁定编号", "") or "见状态简报"))
        return 0
    print("收工检查：不可停，原因码 %s；下一步命令：%s" % (code, r.get("下一步命令") or "看状态"),
          file=sys.stderr)
    return 2


def h_子代理闸(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data)
    if root is None:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool and tool not in ("Agent", "Task"):
        return 0
    _r, brief = read_brief(root)
    if _r.get("结论") != "成功":
        return _deny_pre("子代理闸：投影读取失败（原因码 %s），不派发子代理" % (_r.get("原因码") or "规则缺失"))
    if brief.get("任务态") == "已取消":
        return _deny_pre("子代理闸：任务已取消，不派发子代理（原因码 状态组合非法）")
    session = _session(data)
    sub_id = str(data.get("子代理编号") or data.get("agent_id") or "A-01")
    sub_sess = str(data.get("子代理会话编号") or data.get("subagent_session_id")
                   or ("SUB-%s" % secrets.token_hex(3)))
    route = str(data.get("路次") or "A")
    round_no = int(data.get("轮次") or 1)
    r = _call(root, "登记子代理事件", {
        "事件类": "子代理派发", "子代理编号": sub_id, "子代理会话编号": sub_sess,
        "父会话编号": session, "路次": route, "轮次": round_no,
    }, session, "HK-SD")
    if r.get("结论") != "成功":
        return _deny_pre("子代理闸：派发记录登记被拒（原因码 %s）" % (r.get("原因码") or "状态组合非法"))
    return 0


def _receipt_missing(text: str) -> list[str]:
    miss = []
    for key in STRUCTURED_KEYS:
        import re
        m = re.search(r"^\s*[|\-]?\s*" + re.escape(key) + r"\s*[:：|]\s*(.+?)\s*\|?\s*$", text, re.M)
        val = (m.group(1) if m else "").strip()
        if not val or val in ("|", "空"):
            miss.append(key)
    return miss


def h_子代理收工(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data)
    if root is None:
        return 0
    session = _session(data)
    receipt = str(data.get("回执路径") or "")
    if not receipt:
        return _deny_stderr("子代理收工：缺结构化回执路径，不记收工")
    rp = Path(receipt)
    if not rp.is_absolute():
        rp = root / rp
    if not rp.is_file():
        return _deny_stderr("子代理收工：回执不存在，不记收工")
    try:
        text = rp.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        record_hook_error(root, "子代理收工", session, type(exc).__name__, str(exc))
        return 0
    miss = _receipt_missing(text)
    if miss:
        return _deny_stderr("子代理收工：结构化回执缺字段 %s，不记收工" % "、".join(miss))
    sub_id = str(data.get("子代理编号") or data.get("agent_id") or "A-01")
    sub_sess = str(data.get("子代理会话编号") or data.get("session_id") or session)
    route = str(data.get("路次") or "A")
    round_no = int(data.get("轮次") or 1)
    r = _call(root, "登记子代理事件", {
        "事件类": "子代理收工", "子代理编号": sub_id, "子代理会话编号": sub_sess,
        "父会话编号": str(data.get("父会话编号") or session), "路次": route, "轮次": round_no,
    }, session, "HK-SF")
    if r.get("结论") != "成功":
        return _deny_stderr("子代理收工：收工登记被拒（原因码 %s）" % (r.get("原因码") or "状态组合非法"))
    return 0


def h_首动作锁(data: dict, root: Path | None = None) -> int:
    root = root or root_for(data, prefer_target=True)
    if root is None:
        return 0
    session = _session(data)
    tool = str(data.get("tool_name") or "")
    if tool in ("Read", "Glob", "Grep"):
        return 0
    _r, brief = read_brief(root)
    if _is_blocked(brief):
        inp = data.get("tool_input") or {}
        cmd_text = str(inp.get("command") or inp.get("cmd") or "")
        if tool == "Bash" and any(name in cmd_text for name in BLOCKED_ALLOW_COMMANDS):
            return 0
        register_intercept(root, session, "状态组合非法", event_seq=int(brief.get("最后事件序号", 0) or 0),
                           params_fp="首动作锁")
        return _deny_pre("首动作锁：任务已阻塞，只允许只读命令、受保护通道命令与钩子登记命令；改写命令被阻断项拦截（原因码 状态组合非法）")
    return 0


def h_工具前置(data: dict, root: Path | None = None) -> int:
    """工具前置只作入口分派，不持业务状态：Agent/Task 交子代理闸，其余交首动作锁与写入前查。"""
    root = root or root_for(data, prefer_target=True)
    if root is None:
        return 0
    tool = str(data.get("tool_name") or "")
    if tool in ("Agent", "Task"):
        return h_子代理闸(data, root)
    if tool in ("Write", "Edit", "NotebookEdit", "Bash"):
        rc = h_首动作锁(data, root)
        if rc != 0:
            return rc
        return h_写入前查(data, root)
    return 0


HANDLERS = {
    "会话启动": h_会话启动, "提示词前置": h_提示词前置, "写入前查": h_写入前查, "写入后查": h_写入后查,
    "收工检查": h_收工检查, "子代理闸": h_子代理闸, "子代理收工": h_子代理收工,
    "首动作锁": h_首动作锁, "工具前置": h_工具前置,
}


def dispatch(name: str, data: dict) -> int:
    """钩子薄适配分支入口：按钩子名调用适配函数，异常记可观测错误不阻断成死循环。"""
    t0 = time.time()
    root = root_for(data, prefer_target=name in ("写入前查", "写入后查", "首动作锁", "工具前置"))
    if root is None:
        return 0
    try:
        fn = HANDLERS.get(name)
        if fn is None:
            return 0
        return int(fn(data, root))
    except Exception as exc:
        record_hook_error(root, name, _session(data), type(exc).__name__, str(exc), time.time() - t0)
        return 0
