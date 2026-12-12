---
name: pending-multi-session-hooks
description: v1 原型：多会话并行与钩子归户；已被工作项模型取代；代码未提交
metadata:
  type: project
---

2026-12-10 后续：本 v1 已被 [[pending-work-item-model]] 的四对象模型取代。本件只作原型与底层件（原子写、文件锁、会话锚定、三重锚定）的参考，不再按其声明模型继续。

2026-12-10 改造：执行纪律支持多个对话各编一份文档，同一文档同时只许一个会话持有。

已落地点：

- `02-脚本底座/脚本底座.py` 增运行态件：`session_id()`、`atomic_write_text()`、`文件锁`、`work_root/runtime_dir`、`state_at`、`active_states`、`active_state(anchor, session_id)`、`marker_at`、`marker_for_session`，以及文档占用 `read_claims`、`document_conflict`、`claim_document`、`release_documents`、`purge_claims`、`concrete_outputs`。
- 五个钩子与 `00-会话启动` 改按三重锚定取批次：目标路径最近的任务根、当前会话归属、全仓唯一无主批次；不再按 mtime 取最新。收工只核本会话名下的批次，无批次不碰别人。
- `11-批次开工` 写 `owner.session_id`，同任务根第二会话拒绝，任务根嵌套拒绝，同一文档跨根拒绝，一个会话同时只开一个任务根；`--takeover --confirmer --reason` 可接管并记开关台账。`12-路由发卡` 核占用者并续登记。`15-取证工具 发布` 按文档占用拒写并登记。
- 新脚本 `01-工作脚本/02-开工发卡/30-占用管理.py`，子命令 `查看`、`释放`。占用登记在 `.ai-agent/work/.运行态/占用.json`，条目随任务根状态失效。
- 说明文档 §六、§七、§八与 `CLAUDE.md` §十一已同步。回归新增 `06-试样回归/07-多会话组/01-多会话回归.py`，17 项；总回归纳入为第 11 项。全绿。

未提交。待做：真实两会话冒烟；提交与双推。毒样回归另有一处**既有**红：干净件 `12手册重写-优秀/收口补做/第1关/1.2` 记的指纹 `afa4c11b` 与实际 `4d315af0` 不符，与本次改动无关，未动。

**Why:** 状态是会话私有事实，按全仓时间序选会把"最近改动"当成"当前会话"；文档身份要按路径登记，任务根身份要按占用者登记。

**How to apply:** 两会话各用各的任务根，各跑 11。撞占用时先跑 `30-占用管理.py 查看`；确认人签字后 `30-占用管理.py 释放`，或 11 加 `--takeover`。相关：[[feedback-run-gates-before-action]]、[[progress-anti-laziness-protocol]]、[[pending-hook-gate-mechanism]]。
