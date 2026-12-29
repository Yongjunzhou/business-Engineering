---
name: progress-handoff-20261229
description: 跨机交接：2026-12-29 JZ-01 五步与路径切换已办，基线 31f8eea8；新机先 pull、cat-file、check-handoff 再读；下一步 JZ-02 至 JZ-07 待用户定
metadata:
  node_type: memory
  type: project
  modified: 2026-12-29T13:45:23.544Z
  originSessionId: 88f25b32-de5b-4eb5-a080-d10954004bd1
---

# 跨机交接：09-实现之集成（JZ-01 已办，待 JZ-02 起）

交接基线提交 `31f8eea85ea0a2dbc4f54aae1a9dceff2a897699`（JZ-01 五步与路径切换提交）。新机先 `git pull --ff-only`、`git rev-parse HEAD`、`git cat-file -e 31f8eea85ea0a2dbc4f54aae1a9dceff2a897699`、`node .ai-agent/tools/check-handoff.js --require 00-文档编制工具-pro/09-实现之集成/01-文档编制工具集成方案.md`，再读本记忆、`.claude/memory/MEMORY.md`、[[progress-integration-hierarchy-and-easy-integration]] 与 [[pending-path-registry-switch]]。

## 已办

JZ-01 基础装配体五步通过：接收 JS-01、集成装配体（GJ-04、GJ-30、GJ-36，3 构件 145 文件，交接物摘要 `3bc7eecd9e8ba909040a1618f80262e9960a23ce60cb75b649211c9b7b4dc40b`）、核对 JC-01 不通过项 0、待发布版本清单 v1.0、层验证 CY-01 放行（4 检查项全过）、回执放行。路径切换已完成主体：GJ-04 路径登记表 38 条路径、命令映射 18 命令 164 子命令、步骤规则表、形式扫描参数、红线登记、两份读件范围、GJ-30 读件范围、GJ-05 步骤清单、类型绑定 11 份、判据摘录 80 份、GJ-07 46 张步骤卡与索引、`.claude/settings.json` 六条钩子。重出派生件与逐件 SHA-256 见作业根 `.ai-agent/work/集成-20261229/`（本地任务根，跨机不随库；若需原样记录可按 `改版记录-路径切换-20261229.md` 与 `重算记录-路径切换.md` 重看，但该目录只在本机）。

## 下一步

按《文档编制工具集成方案》v2.5 第 4 章四步办 JZ-02 规则与类型装配体：直接下级 GJ-01、GJ-02、GJ-03、GJ-05、GJ-24，对外接口 IF-05、IF-07、IF-20、IF-21、IF-38，作业规程 `09-实现之集成/10-集成作业规程/02-JZ-02 规则与类型装配体集成作业规程.md`。是否继续 JZ-02 至 JZ-07 由用户定。挂账余项见 [[pending-path-registry-switch]]：旧设计正本五项保留旧路径待定；GJ-35 无脚本，命令映射不立其命令；GJ-34 与 GJ-25 个别旧目录测试夹具常量未改。

## 必需文件

- `00-文档编制工具-pro/09-实现之集成/01-文档编制工具集成方案.md`（v2.5）
- `00-文档编制工具-pro/09-实现之集成/10-集成作业规程/02-JZ-02 规则与类型装配体集成作业规程.md`（v1.3）
- `00-文档编制工具-pro/09-实现之集成/10-集成作业规程/01-JZ-01 基础装配体集成作业规程.md`（v1.3，照其作业根写法）
- `.claude/memory/pending-path-registry-switch.md`
