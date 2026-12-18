---
name: feedback-conversation-follows-style-ruleset
description: 所有产出与对话都要符合 01 号文风规则集；对话按表外散文判
metadata:
  node_type: memory
  type: feedback
  originSessionId: d43ae443-efa6-4e94-9440-063d0852699e
  modified: 2026-12-09T00:09:08.088Z
---

2026-12-09 用户纠正：第一阶段的内容与对话没有按《01 · 规则集 · 文风优化》写。用户要求重做，并问这条规则放在哪里。

**Why:** 01 号规则集只判文档。它的 §1.1 把管辖对象限定为五类产出和人指定的其他文档，没有把对话列入。要让规则对仓库内所有工作生效，必须把适用性写在项目指令层。把对话写进规则集的管辖范围，会让文档判据去判说话。

**How to apply:** 根目录 `CLAUDE.md` 第十节「工作风格」已加一条。所有产出与对话都用符合 01 号规则集的文字。对话按表外散文判，口头说明不放宽。2026-12-18 按规则集执行单重构改口径：每一适用环节由工具把原样提示词块贴进上下文，主笔与审查代理按块执行并交执行单回执。写回复前先过 3.1 至 3.6。不用对偶。不用破折号引总结。括号只放指针。单字名词与单字动词写全。量词补出量名。不先报数再填空。相关：[[feedback-plain-language]]、[[feedback-write-full-sentences]]、[[feedback-avoid-content-parentheses]]。
