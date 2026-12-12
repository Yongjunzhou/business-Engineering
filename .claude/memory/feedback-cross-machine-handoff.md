---
name: feedback-cross-machine-handoff
description: 跨机接续才核远端同哈希；交付物须可跟踪；新机先核基线哈希
metadata:
  type: feedback
---

2026-12-11 换机前只把审查报告移进 `90-设计/`、写了记忆，没有提交推送。另一台停在 `1088d2d5`，缺本地 `9900b708` 与审查报告，新对话无法开工。

**Why:** 工作区、本地提交、远端是三处状态；只看工作区干净，不等于远端有这些改动。被 `.gitignore` 忽略的目录里的报告，移进跟踪目录后还要 `git add` 与推送，否则等于没交。这个核对只服务换机接续，不服务普通本机收工。

**How to apply:** 只在换一台电脑接着干活时跑 `node .ai-agent/tools/check-handoff.js --require <交付物路径>`。四项全过才算可接续：工作区 `git status --porcelain` 为空；`HEAD` 与 `origin/<branch>`、`gitee/<branch>` 同哈希；`MEMORY.md` 本地链接无断链；交付物存在、被跟踪、未被忽略。跨机交接把基线哈希写进交接记忆；新机先 `git cat-file -e <哈希>`，缺失即停，不按旧材料猜写。普通本机收工不以此为准。完整步骤与提示词模板在 `REPO-MAINTENANCE.md` §八，随仓库走。

相关：[[feedback-run-gates-before-action]]、[[feedback-closeout-dialog-and-cleanup]]、[[pending-multidoc-two-reports]]。
