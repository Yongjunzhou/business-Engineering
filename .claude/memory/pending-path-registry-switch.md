---
name: pending-path-registry-switch
description: 挂账：GJ-04 路径登记表、GJ-05 步骤清单、判据摘录与类型绑定路径已切新构件目录（2026-12-29 JZ-01 带办）；保留旧路径设计正本五项与 00-通用清单副本待定
metadata:
  node_type: memory
  type: project
  originSessionId: 07a700fe-45d0-4819-88c9-89e25a926995
  modified: 2026-12-29T13:45:09.866Z
---

2026-12-29 JZ-01 集成步骤 2 带办路径切换，已完成主体切换。GJ-04 `00-路径登记表.json` 38 条路径改指 `00-文档编制工具-pro/08-构件生成/20-构件/GJ-xx 构件名称/`，`sign.templates_dir` 改指 GJ-19，增 `rules.rule_set_dir`、`examples.dir`、`templates.dir`、`design.manuals_dir`、`design.routing` 五条逻辑名；GJ-04 命令映射改为 18 命令 164 子命令，入口与实现均指新构件文件，新增证据查询、部署升级、退役归档、授权管理、敏感材料、集成核对、回归，收口维护增改版与回归，发布代理增 7 子命令；GJ-04 步骤规则表、形式扫描参数、红线登记、GJ-04 与 GJ-30 读件范围改指新目录；`.claude/settings.json` 六条钩子改挂 GJ-18 九只钩子脚本目录。GJ-05 步骤清单（通用步骤表、3 份类型来源清单、11 份执行清单、11 份有效档型、12 份准入签认表、追溯关系表）、GJ-04 11 份类型绑定与 80 份判据摘录、GJ-07 46 张步骤卡与索引已重出，逐件 SHA-256 重算见 `.ai-agent/work/集成-20261229/重算记录-路径切换.md`；ZC-04、ZC-05 复跑全过，改版记录在 `.ai-agent/work/集成-20261229/改版记录-路径切换-20261229.md`。

**Why:** 原先派生件与钩子指旧实现目录，新工具跑起来读不到新构件；切换把表与钩子统一指到新构件目录，并补齐新命令登记与入口导入错误。

**How to apply:** 后续改版或部署按新路径引用；改路径或改名只改 GJ-04 路径登记表。残留旧路径五项待用户定：`00-文档编制工具/04-概要设计/`（design.types_dir、design.overview）、`03-系统架构/05-文档编制通用模型.md`（design.model）、`03-系统架构/04-分层与调用接口.md`、`05-实现方案/40-代码化评估/01-代码化评估表.md`（steplist.assessment）、`00-文档编制工具/README.md`；这些在新构件目录没有对应件。`GJ-05/02-步骤清单/00-通用清单.json` 为旧路径副本未动。GJ-35 为记录与数据类无脚本入口，命令映射不立其命令，交付四步由 GJ-21 发布代理子命令承担。GJ-34 与 GJ-25 代码中仍有个别旧目录测试夹具常量（GJ-34 00-回归测试.py、00-夹具生成.py），未改。关联 [[progress-integration-hierarchy-and-easy-integration]]、[[progress-handoff-20261229]]。
