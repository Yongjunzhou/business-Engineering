---
name: progress-engines-opt-handoff
description: 其余引擎优化第一批 legacy20 边界整理与清单指纹重出完成（提交 42fd87f3、09e0142d）；全量回归 41/41；下一步跨引擎重复小函数收拢与超大引擎拆分
metadata:
  node_type: memory
  type: project
  originSessionId: c70e61ae-cdea-4ed9-86ef-bf5889226cc6
  modified: 2026-12-21T12:44:13.278Z
---

2026-12-21 其余引擎优化第一批完成，提交 `42fd87f3`、`09e0142d`，已双推；工作树干净。

- 本批 legacy20 边界整理：新建 `02-脚本底座/子代理共用.py`，把 `_deny`、`single_mode`、`split_mode` 与 `legacy_subagent_closeout`（改名 `subagent_closeout`）从 `legacy20.py` 迁入；`04-子代理闸.py` 与 `05-子代理收工.py` 改从新模块导入；`01-清单接入引擎.py`、`02-批次管理引擎.py`、`10-发布代理引擎.py`、`03-收工检查.py` 删顶层导入，改 2.0 分支内延迟导入；03 删 `segment_gate` 死导入；13-连续性回归改直接导入 legacy20，22-模型4.0回归改从 批次共用 导入 grade_stop_gate；`legacy20.py` 删迁出函数与无用导入，留 969 行。六件模块导入检查均不载入 `legacy20`。
- 清单与绑定指纹重出：确认人 用户，`09e0142d`，共 38 文件（00 号 4.0 来源清单、10/11/14 三类类型来源清单、11 个类型绑定、11 份执行清单、11 份有效档型、追溯边表）；根因是 7d63cb18 与 1401dd67 重出后指南、手册与绑定源件又有改动，且 1401dd67 未刷新绑定 manual.fp 与 binding_source.fp。重出后清单审计 12 本现行 0 待办、类型绑定 11/11、追溯边表闭合，全量回归 41/41，20-模型3.0回归 34/34，22-模型4.0回归 15/15。记录在 `.ai-agent/work/其余引擎优化-20261221/04-指纹重出记录.md`。
- 哈希：4.0 `0ea6942e3339e53d`、3.0 `8c335aa52a155de6`、2.0 `eb9520160b68551a`；`00-说明文档.md` 5.1 与旧版兼容已同步；存量批次 `00-文档编制通用指南-20261219` 已回写并记 hash_migrate（台账哈希 `a73532f0062d78fb`）。
- 2026-12-21 另定：`.ai-agent/work/` 整体改为非追踪，删去 `.gitignore` 全部入库白名单，提交 `5dadcb00`。
- 下一步：第二优先跨引擎重复小函数收拢，候选 `table_with`、`find_file`、`prose_lines`、`read_rows`、`load_json`、`stage_of`、`_section_span`、`_rel`、`_resolve`、`cell`、`col`、`norm`，合并前逐对核语义；第三优先超大引擎按子命令家族拆分，规模前列 `08-审查抽检引擎.py` 2139 行、`09-收口维护引擎.py` 1793 行、`04-五查总跑引擎.py` 1598 行、`01-清单接入引擎.py` 1579 行、`07-形式扫描引擎.py` 1572 行、`06-结构核对引擎.py` 1545 行、`05-证据核对引擎.py` 1457 行。另：`model_version` 缺省口径 01、02、03、10 不一致，建议另立一批。
- 开工前读 `.claude/memory/MEMORY.md` 与 `.claude/memory/progress-engines-opt-handoff.md`，再读 `00-文档编制工具/05-执行纪律/00-说明文档.md`。
