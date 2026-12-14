---
name: feedback-subagent-parallel-split
description: 交给子代理的任务先拆成可并行的多路，再在同一批启动多个子代理；不再整包发一个子代理
metadata:
  node_type: memory
  type: feedback
  originSessionId: 8d816872-e82d-4b07-93c4-95680244e7ce
  modified: 2026-12-14T03:19:11.157Z
---

2026-12-07 用户定：以后交给子代理的任务，先拆成可并行的多个任务，再启动多个子代理。整包交给一个子代理的做法不再使用。

**Why:** 第一关审查单路跑了 4 分 1 秒、118k token，越过 90 秒与 50k 的拆分线；整包发一路既慢，又让形式、过程、内容三类发现混在一份回执里，归因与复审都难。拆分省墙钟，不省 token；读入是固定成本。

**How to apply:** 发子代理前先写拆分单：每路一行，写范围、读入行段、禁止读项、产出上限、脚本安排；至少两路，能并行的同一批启动。按 `reference-subagent-split-scheme` 的两层拆法办：关末按维度三路，步末按文档拆只在三条件同时成立时做；单路超 90 秒、50k token、10 次调用，或同时承担两类以上任务，必须拆。每路各出回执，缺一路不算闭合；合并只汇总，不重判；两路结论相抵报确认人。审查前先冻结工作现场，代理只读冻结快照。

**2026-12-08 两次复现。** 第一关盲审第一次起跑整包发一路，发现后停、改三路。同日第三关定点复核又起单路，理由是「只改十几处」；实际仍要读 00 号多章，被停后改三路。两次根因相同：起代理前没先写拆分单、没过五条特征，凭「量小」或「怕重复读」选单路。2026-12-14 已落成正本与起跑闸；非审查子代理另走助力模式，见 [[feedback-assist-subagent-mode]]。相关：[[reference-subagent-split-scheme]]、[[progress-anti-laziness-protocol]]、[[feedback-pre-step-anti-laziness-warning]]。
