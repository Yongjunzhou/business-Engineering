---
name: feedback-assist-subagent-mode
description: 非审查子代理走助力模式：只核任务来源与产出类型，不核回执；不得充当审查路
metadata:
  node_type: memory
  type: feedback
  originSessionId: c40c7e07-a305-4e72-ad90-5060b141b33c
  modified: 2026-12-14T03:19:10.404Z
---

2026-12-14 用户定：子代理分三模式——拆分、单件、助力。取材料、探查、跑命令这类非审查任务走助力：提示词写 `模式: 助力`、`任务: <工作项/批次/用户指令>`、`产出: <材料/探索/命令输出/读数>`，不写拆分单、路次与回执。拆分与单件仍管审查任务。

**Why:** 审查任务的判据是判断、独立与回执；非审查任务没有这些责任。一律要回执会让 AI 为过闸编空件，正是 04 号规则集要打的过程造假与空转。按产出类型切口，比按 agent 类型或关键词豁免更难被反向利用。

**How to apply:** 助力起跑由 `04-子代理闸.py` 核任务来源与产出类型，带路次、回执或产出越界即拒；收工由 `05-子代理收工.py` 记 done，不核回执，转录含判断词记告警。助力产出不得充当审查路，不得出判断；审查步仍按拆分单或单件闭合。正本落点：00 号 6.1、02 号 P-09、03 号子代理闸、04 号 E-13。相关：[[feedback-subagent-parallel-split]]、[[reference-subagent-split-scheme]]、[[pending-anti-laziness-ruleset]]。
