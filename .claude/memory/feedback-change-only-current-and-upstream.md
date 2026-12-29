---
name: feedback-change-only-current-and-upstream
description: 每次只改当前过程和上游过程文档，下游文档等编制或修订它时再同步
metadata:
  node_type: memory
  type: feedback
  originSessionId: 0399c74a-b16c-43fe-a29d-2f8bfcd5c5cf
  modified: 2026-12-29T07:04:28.650Z
---

2026-12-29 用户定：从现在开始，每次只改当前过程及其上序过程的文档，下序过程的文档等修改后编制它们的时候再做。

**Why:** 每次改当前文档就顺手改下游指针、验收项与版本引用，会把尚未编制的下游文档提前牵动，改动面失控，也容易出现下游写下游还没有的内容。

**How to apply:** 当前过程完成修订后，只同步当前过程与上游文档；下游文档中的版本指针、章号引用与验收抄录留到编制或修订该下游文档时一并改。回复中可列出下游待同步项，但不改文件。相关：[[progress-requirement-test-plan]]。
