---
name: feedback-track-temp-docs
description: 临时文档纳入追踪范围（2026-12-07 人类定）
metadata:
  type: feedback
---

2026-12-07 收口 51 号手册重写时，人类先答「可以」删工作现场，随即改定：「要把临时文档纳入追踪范围」。按后一句办，`.ai-agent/work/51手册重写/` 18 件过程文档保留并入库。

**Why:** 过程文档是审查与回查的依据。删掉只留结论，下一轮改同一份手册时，停点怎么停的、审查发现了什么、读数从哪来，都查不到。

**How to apply:** 新任务收口时先问一句是否纳入追踪。纳入的，在 `.gitignore` 加 `!/.ai-agent/work/<任务名>/`，同步 `.ai-agent/README.md` 的白名单清单，随正本同批提交；不纳入的，按 00 6.7.4 删除或记为未完成并挂账。相关：[[doc-tooling-layout]]。
