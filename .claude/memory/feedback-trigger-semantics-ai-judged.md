---
name: feedback-trigger-semantics-ai-judged
description: 提示词语义归主模型判；依据、使用、按照作业指南等说法同义，钩子只记原话不判语义，拟案不以正则拦原话
metadata:
  type: feedback
---

2026-12-22 用户定（试跑走路报告时暴露）：提示词是否在要求「按作业指南编制文档」由主模型判语义，不由钩子正则判；「依据、使用、按照作业指南」在此处同义；钩子只记原话（待拟案），拟案不拿句式正则拦原话。2026-12-18 的收窄口径（feedback-guide-reference-triggers-confirm-card）被本条取代。

**Why:** 12-17 的 e7949991 已落地「模型先分析后拟案」，12-18 的 2b6699b4 把「用户明确说明」实现成了 `EXPLICIT_GUIDE_TRIGGER` 正则并让钩子与拟案共用，等于让代码做语义判断；同义说法（如「使用文档编制作业指南……编制」）被判不中，机制落不了盘。防误启靠的是拟案卡 + 用户答「是」，不是句式正则。

**How to apply:** `06-提示词前置.py` 无批次只写 `write_analysis_pending`，不判句式、不写机制启用；`批次管理 拟案` 去掉 `is_guide_authoring_trigger` 拦截，登记时写机制启用状态与工作区基线；`提示词模型.py` 的 `EXPLICIT_GUIDE_TRIGGER` 只留作句式提示。相关：[[feedback-guide-reference-triggers-confirm-card]]、[[feedback-confirm-card-visible-question]]。
