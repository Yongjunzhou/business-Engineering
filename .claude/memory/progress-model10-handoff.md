---
name: progress-model10-handoff
description: 模型 1.0 自审整改跨机交接：基线哈希、必读交付物、新机前置步骤与下一步
metadata:
  node_type: memory
  type: project
  originSessionId: daa91744-b5b6-4492-9612-81e64a222bf5
  modified: 2026-12-15T13:49:54.327Z
---

2026-12-15 在设备 A 收工，明天换设备 B 继续。基线提交 `1f3553df`（整改主体）；随后记忆提交 `7abd2a3b`；本次交接环境提交以最终 `git rev-parse HEAD` 为准。新机先 `git pull --ff-only`，再 `git cat-file -e 1f3553df`，缺失即停；再跑 `node .ai-agent/tools/check-handoff.js --require .ai-agent/work/通用模型改法-20261215/阶段6-自审整改记录.md --require .ai-agent/work/模型1.0试跑-复跑-20261215/1.1/正文.md --require 00-文档编制工具/05-执行纪律/90-设计文档/40-模型1.0迁移说明.md`，退出码不是 0 即停。

新机一次性配置：在仓库根跑 `node .ai-agent/tools/setup-memory.js`，重启会话，让自动记忆加载点指向本仓库 `.claude/memory/`；`--check` 可先查看。本轮把 `.ai-agent/work/模型1.0试跑-20261215/` 与 `.ai-agent/work/模型1.0试跑-复跑-20261215/` 纳入白名单入库，跨机共享，已同步 `.ai-agent/README.md` 白名单清单。

必读材料：`.claude/memory/MEMORY.md`；`.claude/memory/progress-model10-selfreview-remediation.md`；`.ai-agent/work/通用模型改法-20261215/阶段6-自审整改记录.md`；同一目录的 `阶段4-试点记录.md`、`阶段6-试跑记录.md`；`00-文档编制工具/05-执行纪律/90-设计文档/40-模型1.0迁移说明.md`；试点任务根 `40-试点-四角色与型号总师/` 的 `主张表-核心主张.md`、`缺口登记.md`、`确认人决策单.md`、`独立审查/04-同源边界说明.md`；复跑任务根 `模型1.0试跑-复跑-20261215/`。

下一步先做：等确认人答复两件事，一是阶段 5 重出步骤清单的 `confirmed_by` 写「用户」未走 37 号实名登记如何处理，二是是否补办 37 实名登记或维持 AI 审过稿口径；在此之前不改确认口径、不补造确认事件。D-04 真实使用测验仍按确认人意见暂缓，C-11 阈值与方案不改。未闭合项另有：04 全表主张表放行未做，试点仅 12 条样本（G-05）；独立审查为独立进程但模型底座同源；7 本手册旧章节号交叉引用待下次改版；写入前查非沙箱有已知边界；试跑仅单步最小链。任何新会话先读交接记忆与整改记录再动笔；缺件不按旧材料猜写。交接后本文件与 `progress-model10-selfreview-remediation.md` 一并并入正式记忆或删除。
