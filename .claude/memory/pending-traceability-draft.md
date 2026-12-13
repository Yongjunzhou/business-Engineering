---
name: pending-traceability-draft
description: 追溯边表与节点冻结已落并接入 28/10；只剩 10/11 合成清单旧基线待重跑
metadata:
  node_type: memory
  type: project
  originSessionId: b58dc774-0853-418b-b989-9b8289b53a9b
  modified: 2026-12-13T03:37:54.677Z
---

2026-12-13 追溯边表与节点冻结二至四步已落，见 [[progress-traceability]]。草案仍在 `.ai-agent/work/追溯边表/01-追溯边表与节点冻结草案.md`。四种边：条款到步、步到件、件到检测器、检测器到证据；节点身份用内容锚与步号，不用行号；第一版只生成边表与 64 号核对器，不改清单格式、不改 11、13、28；第二步给清单加 criteria.anchor，第三步把整份指南哈希降为区段锚与条款锚，第四步用一次小修订试点。

**Why:** 改一行文案整份清单重签的根，是冻结单位是整份文件、依赖没有图。边表让影响分析可计算，节点锚让冻结按节点做。

**How to apply:** 64 已接入 28/10；只剩 10、11 的合成清单等各自指南修订时重跑 13/28，换掉旧基线 `2e2da234`。下一步可开 v3.11 试跑验证。

关联：[[progress-rule-model]]、[[progress-mechanism-doc-v114]]。
