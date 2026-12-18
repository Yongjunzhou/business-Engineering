---
name: progress-three-docs-refactor-handoff
description: 三正本与类型手册重构跨机交接：基线哈希、必读方案与下一步
metadata:
  node_type: memory
  type: project
  originSessionId: a3b0045b-e8bc-4cc5-a8b5-cf5994a1d87c
  modified: 2026-12-18T10:00:22.929Z
---

2026-12-18 在设备 A 收工，换设备 B 继续「三正本与类型手册重构」。基线提交 `6e75b773`，它是方案 v0.1 立稿并纳入追踪的提交；本交接记忆另有一笔提交，最终以设备 B 上 `git rev-parse HEAD` 为准。方案当前只立稿，五份正本与脚本都还没有动，方案末尾五项待签事项等用户签认。

交付物：[90-三正本与类型手册重构方案与计划.md](../../00-文档编制工具/00-指南手册/90-三正本与类型手册重构方案与计划.md)。同目录 [README.md](../../00-文档编制工具/00-指南手册/README.md) 已加方案指针。必读材料：`.claude/memory/MEMORY.md`、本交接记忆、上述方案全文；方案涉及的三份正本 `00-文档编制通用指南.md`、`05-文档编制通用模型.md`、`07-作业指南落地方案.md`，以及十本 xxx 类判据本按阶段 0 再展开。

设备 B 到达后先做：`git pull --ff-only`；`git rev-parse HEAD` 不低于 `6e75b773`；`git cat-file -e 6e75b773` 缺失即停；再跑 `node .ai-agent/tools/check-handoff.js --require 00-文档编制工具/00-指南手册/90-三正本与类型手册重构方案与计划.md`，退出码不是 0 即停；新设备先跑 `node .ai-agent/tools/setup-memory.js` 并重启会话。缺件不按旧材料猜写。

下一步：先向用户复述方案末尾五项待签事项并等签认，再按方案从阶段 0 冻结与盘点开工；签认前不改任何正本与脚本。另记 2026-12-18 前序定案：钩子 `06-提示词前置.py` 每轮注入文风提示块，已提交 `c5cb0fc5` 并双推；本次重构不改变该机制。
