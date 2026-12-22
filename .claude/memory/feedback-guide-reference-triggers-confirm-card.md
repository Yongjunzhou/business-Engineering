---
name: feedback-guide-reference-triggers-confirm-card
description: （已废止，2026-12-22 起由 feedback-trigger-semantics-ai-judged 取代）本机制只在用户明确说明依据作业指南编制文档时启用
metadata:
  node_type: memory
  type: feedback
  originSessionId: 1e1a3df9-d5ae-45f8-867c-f976c3f55f72
  modified: 2026-12-22T00:00:00.000Z
---

**2026-12-22 起本口径被 [feedback-trigger-semantics-ai-judged](feedback-trigger-semantics-ai-judged.md) 取代：语义归主模型判，钩子只记原话不判语义，拟案不拿正则拦原话。** 以下为 12-18 当时的原文，留档备查。

2026-12-18 用户定：本机制的适用场景只有一个——用户原话明确说明依据作业指南编制文档，例如「依据作业指南编制xxx」；其他情况一律不用本机制，不拟案、不开批次、不拦仓库文件写入，也不做收工对账。此说收窄并取代 2026-12-15「凡依据某某手册、指南等编制文档都出确认卡」的宽口径。

**Why:** 宽口径落到拟案审批、批准清单拦仓库文件写入与收工对账上，会把普通修改与维护挡在门外；用户要求只在明确话术下启用。

**How to apply:** `提示词模型.py` 的 `EXPLICIT_GUIDE_TRIGGER` 判原话，`is_guide_authoring_trigger` 供钩子与命令共用；`06-提示词前置.py` 命中才写待拟案、工作区基线与机制启用状态并提示主模型运行 `批次管理 拟案`，不中不启用；`02-批次管理引擎.py` 的拟案同条件校验，不中退 2；`01-写入前查.py` 的未申请拦与 `03-收工检查.py` 的工作区对账只在 `mechanism_enabled(sid)` 为真时生效。相关：[[feedback-confirm-card-visible-question]]、[[feedback-no-option-interaction]]。
