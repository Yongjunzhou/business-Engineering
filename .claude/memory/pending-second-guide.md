---
name: pending-second-guide
description: 第二份试点改用 10 号；五件契约核过一件、半过两件、未过两件；先补增量步骤表再冻结开跑
metadata:
  node_type: memory
  type: project
  originSessionId: 8d816872-e82d-4b07-93c4-95680244e7ce
  modified: 2026-12-07T14:51:19.246Z
---

2026-12-07 决定第二份试点改用 10 号《报告编制手册编制指南》（原拟 51 号）。五件契约核对：层归属过；证据格式、停点与抽检半过；步骤表、档型未过。`guide-parse.py` 对 10 号返回「未找到步骤表」，退出码 1。51 号同缺步骤表（第三章是散文、附录 A 是类型档案），退回 51 不解决。

**Why:** 防偷懒机制的步骤层检查挂在原子步上；没有步骤表，清单冻结不了、档型绑不上、五查无从跑。10 号是增量手册（只写本类增补，通用过程回 00 号），不该重抄 49 步；按 00 号 9.1 表一「只列本类有特有产出的步骤」补一张增量步骤表。

**How to apply:** 下一会话按 `.ai-agent/work/10手册-第二份/提示词.md` 开工。第一件是补表（八列，只收 5.1–5.7 的特有产出，表注指回 00 号第 6 章与附录 C），先交用户审，点头后落 10 号并升版；再 `guide-parse.py --confirm` 冻结、`begin-batch.py` 开工。环境已备：工作现场 `.ai-agent/work/10手册-第二份/`（入口文件、层归属、冻结快照、提示词、空台账）、档型 `00-文档编制工具/05-执行纪律/profiles/10-报告编制手册.json`（草稿，待回填指纹与计数）。不改 11–16 号与 00 号。

**2026-12-08 变更。** 00 号正本已升 v3.3（登记时是 v3.2、`7d987c40`），`冻结快照.md` 第一节的 00 号指纹与行数已过期，补完步骤表重冻时同批换掉。另见 [[fingerprint-newline-mismatch]]：本机工作树是 CRLF，快照记的是 LF 指纹，跨机核对前先读那条，否则会把换行差当成改版。

相关：[[progress-general-guide-v3-pilot]]、[[reference-subagent-split-scheme]]、[[feedback-no-ask-to-continue]]、[[fingerprint-newline-mismatch]]。
