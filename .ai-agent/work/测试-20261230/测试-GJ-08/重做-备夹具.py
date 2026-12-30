#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GJ-08 构件测试用例重做（2026-12-30）：在 样例-重做/ 下重备全部夹具。

只写 .ai-agent/work/测试-20261230/测试-GJ-08/样例-重做/ 与共享 占用.json；
不改任何源文件。夹具批次状态 owner 一律用 会话甲/会话乙，非当前会话。
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = REPO / ".ai-agent" / "work" / "测试-20261230" / "测试-GJ-08"
NEW = WORK / "样例-重做"
OLD = WORK / "样例"
SRC_COMP = REPO / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
GJ08 = SRC_COMP / "GJ-08 开工与批次管理程序"
GJ36 = SRC_COMP / "GJ-36 公共底座程序"
GJ04 = SRC_COMP / "GJ-04 判据参数与登记表"
GJ05 = SRC_COMP / "GJ-05 类型模板与配套件" / "02-步骤清单"
MANIFEST4 = GJ05 / "09-通用文档内容规定" / "03-执行清单.json"
ENTRY_OK = OLD / "正常开工" / "入口文件.md"
ENTRY_NOBUDGET = OLD / "缺入口文件" / "入口文件.md"
MANIFEST3 = OLD / "旧版清单" / "清单" / "执行清单.json"
STATE_TMPL = OLD / "占用中" / "批次状态.json"

sys.path.insert(0, str(GJ36))
import 脚本底座 as SB  # noqa: E402


def wjson(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def wtext(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def make_state(root: Path, batch: str, work_item: str, *, sid: str = "会话甲",
               active: bool = True, released: dict | None = None,
               current_step: str = "1", grade: str = "良好",
               manifest: Path | None = None,
               extra: dict | None = None) -> dict:
    st = json.loads(STATE_TMPL.read_text(encoding="utf-8"))
    st.update({
        "active": active,
        "owner": {"session_id": sid, "pid": 0, "started_at": "2026-12-30 09:00"},
        "batch": batch,
        "work_item": work_item,
        "focus": work_item,
        "current_step": current_step,
        "judgment_class_step": current_step,
        "manifest": str(manifest or (root / "清单" / "执行清单.json")),
        "task_root": str(root),
        "step_dir": str(root / current_step),
        "work_dir": str(root / current_step),
        "work_dir_rel": current_step,
        "stop_list": str(root / "90-停点清单" / "停点清单.json"),
        "grade": grade,
        "stop_set": ["1", "7"],
        "allowed_outputs": ["产出文档.md"],
        "phase": "待读依据",
        "issued_at": "2026-12-30 09:00",
    })
    if released is not None:
        st["released"] = released
    else:
        st.pop("released", None)
    if extra:
        st.update(extra)
    return st


def make_wi(root: Path, batch: str, work_item: str, *, sid: str = "会话甲",
            status: str = "active", doc: str = "产出文档.md") -> dict:
    return {
        "work_items": {
            work_item: {
                "work_item": work_item,
                "document": doc,
                "mode": "编制型",
                "batch": batch,
                "status": status,
                "author_session": sid,
                "source_session": sid,
                "execution_session": sid,
                "focus": status == "active",
                "created_at": "2026-12-30 09:00:00",
                "segment_auth": None,
                "events": [
                    {"event": "open", "mode": "编制型", "session": sid,
                     "ts": "2026-12-30 09:00:00"}
                ],
            }
        },
        "focus": work_item if status == "active" else "",
    }


def add_batch(root: Path, batch: str, work_item: str, *, sid: str = "会话甲",
              active: bool = True, released: dict | None = None,
              current_step: str = "1", manifest: Path | None = None,
              extra: dict | None = None, progress: dict | None = None,
              manifest_src: Path = MANIFEST4, entry: Path = ENTRY_OK,
              wi_status: str | None = None) -> None:
    root.mkdir(parents=True, exist_ok=True)
    wtext(root / "入口文件.md", entry.read_text(encoding="utf-8"))
    if manifest is None:
        m_dst = root / "清单" / "执行清单.json"
        m_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(manifest_src, m_dst)
        manifest = m_dst
    wjson(root / "批次状态.json", make_state(
        root, batch, work_item, sid=sid, active=active, released=released,
        current_step=current_step, manifest=manifest, extra=extra))
    if wi_status is None:
        wi_status = "active" if active else "released"
    wjson(root / "工作项状态.json", make_wi(root, batch, work_item, sid=sid, status=wi_status))
    wjson(root / "步骤进度.json", progress or {"steps": {}})


def clean_new() -> None:
    if NEW.exists():
        shutil.rmtree(NEW)
    NEW.mkdir(parents=True, exist_ok=True)


def main() -> int:
    clean_new()

    # 1 正常开工：七件齐全且清单已签的任务根（清单取 GJ-05 现行 4.0 清单，经 其他 绑定解析）
    (NEW / "正常开工").mkdir()
    wtext(NEW / "正常开工" / "入口文件.md", ENTRY_OK.read_text(encoding="utf-8"))

    # 2 占用中：会话甲已占用同一文档（B-99）
    add_batch(NEW / "占用中", "B-99", "B-99-1")

    # 3 状态损坏：批次状态.json 损坏
    add_batch(NEW / "状态损坏", "B-03", "B-03-1")
    wtext(NEW / "状态损坏" / "批次状态.json",
          '{"active": true, "batch": "B-03", "owner": {"session_id": "会话甲", "pid": 0, '
          '"started_at": "2026-12-30 09:00"}, "task_root": "E:/mywork/business-engineering/'
          '.ai-agent/work/测试-20261230/测试-GJ-08/样例-重做/状态损坏"')

    # 4 断点：第 1 步 passed、第 2 步中断，断点记录四项
    add_batch(NEW / "断点", "B-04", "B-04-1", current_step="2", progress={
        "steps": {
            "1": {
                "status": "passed",
                "at": "2026-12-30T08:10:00",
                "batch": "B-04",
                "step_dir": str(NEW / "断点" / "1"),
                "run_id": "20261230T081000-aaaa11",
            }
        }
    })
    wtext(NEW / "断点" / "1" / "产出-步骤1.md", "步骤 1 产出（夹具）\n")
    wjson(NEW / "断点" / "断点记录.json", {
        "已做步骤": ["步骤 1 目的确立"],
        "下一件": "步骤 2 原料选取",
        "证据路径": str(NEW / "断点" / "1" / "产出-步骤1.md"),
        "核对基线": "20261230T081000-aaaa11",
    })

    # 5 恢复演练：故障注入——批次状态 manifest 指向不存在的清单；同根放真实清单
    r = NEW / "恢复演练"
    add_batch(r, "B-01", "B-01-1",
              manifest=r / "清单" / "故障中-执行清单.json")
    (r / "清单").mkdir(parents=True, exist_ok=True)
    shutil.copy2(MANIFEST4, r / "清单" / "执行清单.json")

    # 6 跨会话接手：会话甲持有批次 B-08
    add_batch(NEW / "跨会话接手", "B-08", "B-08-1")

    # 7 活动批次（TC-15 缺确认人释放被拒）与 活动批次-释放（TC-13 释放留档）
    add_batch(NEW / "活动批次", "B-98", "B-98-1")
    add_batch(NEW / "活动批次-释放", "B-97", "B-97-1")

    # 8 已释放：B-01 已释放，带 release 留档
    add_batch(NEW / "已释放", "B-01", "B-01-1", active=False,
              released={"by": "张工", "reason": "阶段完成释放",
                        "at": "2026-12-30 09:00:00", "session": "会话甲"})
    wtext(NEW / "已释放" / "开关台账.jsonl", json.dumps({
        "event": "release", "batch": "B-01", "confirmer": "张工",
        "reason": "阶段完成释放", "session": "会话甲", "documents_removed": 0,
        "ts": "2026-12-30 09:00:00"}, ensure_ascii=False) + "\n")

    # 9 提交完成 / 提交未完成
    add_batch(NEW / "提交完成", "B-06", "B-06-1")
    wtext(NEW / "提交完成" / "提交历史.jsonl", json.dumps({
        "event": "commit", "status": "done", "work_item": "B-06-1",
        "document": "产出文档.md", "base": "aaaaaaaa", "new": "bbbbbbbb",
        "kind": "whole", "ts": "2026-12-30 09:10:00"}, ensure_ascii=False) + "\n")
    add_batch(NEW / "提交未完成", "B-07", "B-07-1")
    wtext(NEW / "提交未完成" / "提交历史.jsonl", json.dumps({
        "event": "commit_begin", "status": "pending", "work_item": "B-07-1",
        "document": "产出文档.md", "base": "aaaaaaaa", "kind": "whole",
        "ts": "2026-12-30 09:10:00"}, ensure_ascii=False) + "\n")

    # 10 旧版清单：本任务根 清单/执行清单.json 模型版本 3.0
    r = NEW / "旧版清单"
    add_batch(r, "B-05", "B-05-1", manifest_src=MANIFEST3)

    # 11 缺入口文件：表A-1 缺预算与范围栏
    (NEW / "缺入口文件").mkdir()
    wtext(NEW / "缺入口文件" / "入口文件.md", ENTRY_NOBUDGET.read_text(encoding="utf-8"))

    # 12 批次状态四态：未占用、占用中、已释放、已接管
    bs = NEW / "批次状态"
    (bs / "未占用").mkdir(parents=True)
    wtext(bs / "未占用" / "入口文件.md", ENTRY_OK.read_text(encoding="utf-8"))
    add_batch(bs / "占用中", "B-C2", "B-C2-1")
    add_batch(bs / "已释放", "B-C3", "B-C3-1", active=False,
              released={"by": "张工", "reason": "阶段完成释放",
                        "at": "2026-12-30 09:00:00", "session": "会话甲"})
    add_batch(bs / "已接管", "B-C4", "B-C4-1", sid="会话乙")
    wtext(bs / "已接管" / "开关台账.jsonl", json.dumps({
        "event": "takeover", "batch": "B-C4", "session": "会话乙",
        "conflicts": ["任务根已有活动批次｜会话 会话甲｜批次 B-C4｜步 1"],
        "confirmer": "张工", "reason": "换手接管", "ts": "2026-12-30 09:00"},
        ensure_ascii=False) + "\n")

    # 13 跟踪文档 100 份
    add_batch(NEW / "跟踪文档100", "B-T100", "B-T100-1")

    # 14 并发占用：TC-04 并发开工 50 次（会话甲占用同一文档）
    add_batch(NEW / "并发占用", "B-99", "B-99-1")

    # 15 量测释放 10 份（TC-16）
    for i in range(1, 11):
        b = f"B-R{i:02d}"
        add_batch(NEW / f"量测释放-{i:02d}", b, f"{b}-1")

    # 16 接口缺失：GJ-08 副本，15-工作项引擎.py 改错名
    fx = NEW / "接口缺失" / "00-文档编制工具-pro" / "08-构件生成" / "20-构件"
    (fx / "GJ-04 判据参数与登记表" / "30-运行约定").mkdir(parents=True)
    shutil.copy2(GJ04 / "00-路径登记表.json", fx / "GJ-04 判据参数与登记表" / "00-路径登记表.json")
    shutil.copy2(GJ04 / "30-运行约定" / "02-命令映射.json",
                 fx / "GJ-04 判据参数与登记表" / "30-运行约定" / "02-命令映射.json")
    shutil.copytree(GJ36, fx / "GJ-36 公共底座程序",
                    ignore=shutil.ignore_patterns("__pycache__"))
    d8 = fx / "GJ-08 开工与批次管理程序"
    d8.mkdir(parents=True)
    for n in ("02-批次管理.py", "02-批次管理引擎.py", "18-开工备料.py",
              "01-命令路由约定.md", "00-构件说明.md"):
        shutil.copy2(GJ08 / n, d8 / n)
    shutil.copy2(GJ08 / "15-工作项引擎.py", d8 / "15-工作项引擎-错名.py")

    # 17 共享占用.json 登记（活占用：占用中、并发占用、跟踪文档100×100）
    claims_path = SB.claims_path(NEW)
    with SB.文件锁(claims_path.parent / "占用.lock"):
        d = SB.read_claims(NEW)
        docs = {k: v for k, v in (d.get("documents") or {}).items() if SB.live_claim(v)}
        def claim(root: Path, batch: str, sid: str, doc_name: str) -> None:
            doc = str((root / doc_name).resolve())
            docs[doc] = {"task_root": str(root.resolve()), "session_id": sid,
                         "batch": batch, "since": "2026-12-30 09:00:00"}
        claim(NEW / "占用中", "B-99", "会话甲", "产出文档.md")
        claim(NEW / "并发占用", "B-99", "会话甲", "产出文档.md")
        for i in range(1, 101):
            claim(NEW / "跟踪文档100", "B-T100", "会话甲", f"文档-{i:03d}.md")
        # 状态损坏夹具：登记一条既有写者记录（状态损坏，非活动）
        doc = str((NEW / "状态损坏" / "产出文档.md").resolve())
        docs[doc] = {"task_root": str((NEW / "状态损坏").resolve()), "session_id": "会话甲",
                     "batch": "B-03", "since": "2026-12-30 09:00:00"}
        d["documents"] = docs
        SB.write_claims(d, NEW)

    print("夹具已备：", NEW)
    print("顶层目录：", sorted(p.name for p in NEW.iterdir()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
