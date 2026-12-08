---
name: pending-antilazy-pilot
description: 下一机任务：继续优化通用指南，再以新版跑一次试跑，量防偷懒措施的实际效果；起点 v3.6
metadata:
  node_type: memory
  type: project
  originSessionId: 4531b538-6cbc-4f05-8b7e-d301b84cedc8
  modified: 2026-12-08T10:18:16.009Z
---

2026-12-08 通用指南 v3.5／v3.6 收工，用户转到另一台电脑继续。下一任务两段：先按需优化 00 号，再以新版跑一次试跑，看防偷懒措施的效果。

**起点。** 00 号 v3.6、`d9c2693f`；架构清单 v1.17（P-01 至 P-14）。提交 `6eeda1b2`（v3.6）、`1e1dd4c2`（记忆）、`b1bea85c`（收口记忆）；GitHub `business-Engineering` 与 Gitee `business-engineering` 同哈希。v3.5 基线 `408bb3ba` 在 `2bf5aa9e`。

**上一轮留下的东西。** P-14 文档内输出已生效：过程件内容只写文档，对话只报件名、路径、行段、指纹与结论；要看内容从文档照贴。防偷懒的机器：3.4 四类偷懒表、5.5 五查、6.6 四张挂指纹长表、7.1 脚本分配、7.2 盲审与毒样、7.3 20% 条目抽检、05 的 16-覆盖核对／09 抽检抽取／08 毒样核对／04 回执核对、06-试样回归 8 项。

**未决与判留。** 7.1 三段全路径、附录 D 空表连排两条判留（留 v3.6 之后）；数字名 503 条理由列未逐行重核；13 条款加步骤名与 10 号清单重绑随 05 同步件；阶段专业件容器关系一件待议；04 毒样凭证保留为盲审可选。工作现场 `.ai-agent/work/通用指南v3.5-优加/` 只在本机，未入库；`临时/` 已归档到 `.ai-agent/work/_archive/20261208-181658/`，归档区留一轮。

**试跑要量的东西。** 选一类文档按 v3.6 走七阶（等级取优秀或优加，让停点与审查都跑到），逐项记：四类偷懒（跳步、浅做、假做、表演做）各被哪种手段检出（工具、钩子、审查、人抽检）；20% 条目抽检抽中几件、退回几次；16-覆盖核对三档首跑是否一次过；04 拆分单与覆盖核对是否被拦；08 毒样 T1 至 T8 的结果；检查耗时与漏检各一件复盘（P-06 成本线）。试跑本身按 P-14 办，产出入文档，对话只报指针。

**换机开工。** 先 `git pull`；每台设备一次 `node .ai-agent/tools/setup-memory.js`（`--check` 先看）；读 `.claude/memory/MEMORY.md` 再展开本条与 [[progress-general-guide-v35]]、[[pending-guide-v35-laziness]]、[[feedback-no-substitute-decisions]]。上一轮入口文件与工作现场不带过去，正文与记忆以 Git 为准。

相关：[[progress-general-guide-v35]]、[[pending-guide-v35-laziness]]、[[reference-subagent-split-scheme]]、[[feedback-subagent-parallel-split]]。
