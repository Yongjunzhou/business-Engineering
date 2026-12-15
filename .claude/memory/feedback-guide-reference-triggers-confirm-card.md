---
name: feedback-guide-reference-triggers-confirm-card
description: 凡提示词以「依据某某手册、指南、作业指南、编制手册、编制指南、通用指南」等名义编制文档，都要出开工确认卡并问是否严格按照指南运行
metadata:
  node_type: memory
  type: feedback
  originSessionId: 1e1a3df9-d5ae-45f8-867c-f976c3f55f72
  modified: 2026-12-15T12:02:11.934Z
---

2026-12-15 用户定：只要提示词是「依据某某手册、指南、作业指南、编制手册、编制指南、通用指南等编制文档」的，都要给出提示，问「是否严格按照指南运行」。

**Why:** 提示词前置钩子原先只认若干类型手册关键词与固定文档词，认不出编号引用（10 号、14 号）、元手册与「作业指南」等泛称，也把 IDE 已打开文件当成任务文档；用户要求这类任务一律先出确认卡，不许静默开工。

**How to apply:** `06-提示词前置.py` 先剥掉 IDE 注入上下文，再按「依据类词 + 手册/指南/规范等」加「编制类动词」判新编制任务；指南与文档按编号扫 `00-指南手册` 目录解析，认不出的指南在卡上写原称谓并标「未对应到文件」。相关：[[feedback-confirm-card-visible-question]]、[[pending-authoring-guide-chain]]。
