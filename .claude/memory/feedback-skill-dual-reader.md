---
name: feedback-skill-dual-reader
description: 人类与AI共用 skill 的双读者判据（2026-12-04 用户定）
metadata:
  type: feedback
---

2026-12-04 用户定：所谓“人类与AI共用”，是同一份 skill 既要便于人类阅读和理解，也便于AI执行，不能偏颇。

**Why:** 只顾人类，会写成说明文，AI 无法按步执行；只顾 AI，会写成命令清单，人类读不懂判断依据，无法维护。两边失衡都会让 skill 在实际使用中失效。

**How to apply:** 编 skill 时按《人类与AI共用skill编制手册》办理。每个部件同时问两件事：人类用它判断什么，AI 用它做什么；两边都不改变动作的段落删去。描述只写何时用与做什么，不概括流程；正文给步骤与完成判据；判断点补一句为什么。相关：[[doc-tooling-layout]]。
