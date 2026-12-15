---
name: feedback-confirm-card-visible-question
description: 开工确认卡必须给用户看见并问「是否严格按照指南运行」，用户看见提示才回答
metadata:
  node_type: memory
  type: feedback
  originSessionId: 8e7a4830-64fd-4203-a221-8096d4289070
  modified: 2026-12-15T06:22:47.574Z
---

2026-12-15 用户定：提示词前置钩子的开工确认卡要作为给用户看的提示出现，并明写一问「是否严格按照指南运行？」；用户看见这个提示才回答。

**Why:** 卡原先只把普通 stdout 写进模型上下文，用户看不见；卡上也没有这句问话。用户没看到提示，就不会回「是」或「不是」。

**How to apply:** `06-提示词前置.py` 出确认卡时用 `systemMessage` 给用户看、用 `hookSpecificOutput.additionalContext` 进模型上下文，两份同文；用户没看见提示前不视为已收到开工授权。相关：[[feedback-affirmative-words]]、[[feedback-no-substitute-decisions]]。
