---
name: feedback-whitebox-documentation
description: 白盒化与文档化是总机制，是可审计的必要条件；AI 每步的读、提示词、写、审、发都要落纸
metadata:
  type: feedback
---

2026-12-14 用户定：作业指南运行机制的总机制是白盒化与文档化。AI 的每一步行为都要在文档上留下可核的痕迹：读了什么、提炼成什么写作提示词、写出什么、按什么审、何时发布。白盒化与文档化是可审计的必要条件；不白盒，不可审。

**Why:** 只靠事后审查，分不出“先读后写”与“先写后补”；把行为落成读据、写作提示词、产出、审核记录与发布事件五件互指的文档链，才能事后核“读在写之前”。

**How to apply:** 每一步开工先读规则与按类型范例，读完在 D-1-1 写「本步写作提示词」，逐条写依据条款、read_id 与落实位置；内容发布前由 08 发布代理核 D-1-1 的规则、提示词、读据与审核依据；发布事件记 `read_basis`，即 D-1-1 指纹与所用 read_id。相关：[[progress-read-before-write-whitebox]]、[[feedback-pre-step-anti-laziness-warning]]、[[pending-anti-laziness-ruleset]]。
