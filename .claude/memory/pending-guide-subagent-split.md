---
name: pending-guide-subagent-split
description: 2026-12-14 收口：子代理三模式与口径已齐；清单 fp 7f5f4853
metadata:
  node_type: memory
  type: pending
  originSessionId: 43f88290-3758-43f0-a9c6-54f52e456ef1
  modified: 2026-12-14T03:19:19.339Z
---

2026-12-14 收口。子代理分拆分、单件、助力三模式，口径与代码同批对齐：

1. 检查项下限。`04-子代理闸.py` 由 `min_checks=1` 改为 3；回归用例改「拆分每路不足三条」期望拒。与 00 号 §8.2、P-09、`04-回执核对.py` 一致。
2. 单路理由。00 号 6.1、8.2 与表C-4 的「三条拆分特征」改「五条」，与 `SPLIT_SINGLE_FEATURES` 一致。
3. 落点。P-09 的正文落点由 7.2 改 6.1、8.2。
4. 05 号说明文档「每路至少一个完整项」改「每路至少三条检查项」。
5. 助力模式。04-子代理闸核任务来源与产出类型，不核拆分单、路次与回执；带路次、回执或产出越界即拒。05-子代理收工记 done，不核回执，转录含判断词记告警。助力不得充当审查路，不得出判断。正本落 00 号 6.1、02 号 P-09、03 号、04 号 E-13；见 [[feedback-assist-subagent-mode]]。
6. 指纹。指南 raw `7f5f4853`、2505 行，LF 归一 `582b26b2`；两份清单同步，确认时刻 2026-12-14T11:16:54，机械重签待确认人复核。跨机核指纹先读 [[fingerprint-newline-mismatch]]。

回归：子代理闸 25/25；全量 37/37。回归器补 `PYTHONIOENCODING=utf-8` 的环境传播，修掉 Windows cp936 下的假失败。

**Why:** 三处口径此前各说一套，起跑能过、回执才被卡；统一后闸、正本与试样用同一把尺子。非审查任务一律要回执会制造空件，故另开助力模式。

**How to apply:** 审查任务照 6.1 写五条单路理由、每路至少三条检查项；取材料、探查、跑命令走助力，写模式、任务来源与产出类型。改口径时三处同改：闸的 `min_checks`、00 号的三处「拆分特征」、P-09 落点。相关：[[feedback-subagent-parallel-split]]、[[reference-subagent-split-scheme]]、[[progress-anti-laziness-protocol]]。
