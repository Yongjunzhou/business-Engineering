---
name: progress-stage-prep
description: 2026-12-22 阶段备料三项：开工写首阶段骨架、取引句 --all-required 批读必读、停点议单骨架；回归 43/43
metadata:
  type: project
---

2026-12-22 用户同意查到的三处阶段备料优化，已落：
- `开工` 与 `发卡` 共用 `_write_stage_scaffold`（02-批次管理引擎.py）：按 `stage_precheck` 等级刷新入口渲染块、写模板骨架（研读记录、生成说明、审查拆分方案、阶段产出件）；停点步另写 `停点议单.md` 空骨架（`模板骨架.write_agenda_skeleton`，按 02-文档模板.json D-4-11 铺，已有不覆盖）。首阶段不再无骨架。
- `取证发布 取引句` 加 `--all-required`：从任务根 `批次状态.json` 的 manifest 取本步 `required_reading`，逐条取引句、写读事件并打印 read_id 与引句；单条模式保留 `--file --lines --for`。
- 回归补测：`00-回归测试.py` 的 `开工备料` 项加批读取引句与议单骨架检查；`16-模型4.0回归` 的开工关加断言首阶段 `研读记录.md` 与 `停点议单.md` 已写。
- `00-说明文档` 阶段小段补开工与发卡同写骨架、停点议单骨架、`--all-required` 用法；全量回归仍 43 项。

读数：全量回归 43/43（模型 3.0 34/34、模型 4.0 33/33、十一命令直调全过）；清单审计 12 本现行、待办 0；判据摘录校验、类型绑定 11/11、规则模型与追溯边表闭合；三集哈希 4.0 `3c524c18d36eedcc`、3.0 `3695e0daf963b363`、2.0 `ab85cf3e5bfa5306` 已写回。提交 `e04b325a` 并双推。相关：[[progress-prep-kit]]、[[progress-regression-rename]]。
