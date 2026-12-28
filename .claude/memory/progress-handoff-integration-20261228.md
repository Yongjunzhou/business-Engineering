---
name: progress-handoff-integration-20261228
description: 跨机交接：2026-12-29 在另一台电脑接着办 09-实现之集成，按集成方案四步走，先接收核对单，第 2 步带办路径切换挂账
metadata:
  node_type: memory
  type: project
  originSessionId: d052f7d2-b62c-4ba6-8ec8-159586890bee
  modified: 2026-12-28T13:27:05.439Z
---

# 跨机交接：09-实现之集成

交接基线提交 `1763cea07726599056c4ba32f93d5c806adede80`（构件清单开发状态列改版文档提交），随后记忆提交在其上，已双推 GitHub 与 Gitee，工作区干净。新机先 `git pull --ff-only`、`git rev-parse HEAD`、`git cat-file -e 1763cea07726599056c4ba32f93d5c806adede80`、`node .ai-agent/tools/check-handoff.js --require 00-文档编制工具-pro/09-实现之集成/01-文档编制工具集成方案.md` 与 `node .ai-agent/tools/setup-memory.js`，再读本记忆、`progress-component-generation-batch5.md` 与 `pending-path-registry-switch.md`。

## 已办

构件生成五批 GJ-01 至 GJ-36 已全部生成并确认；构件清单开发状态列改版已完成（提交 `1763cea0`）：构件清单 v1.5 的 36 行状态填已确认，构件生成方案 v1.6、构件生成方案编制方案 v0.8、04 生产层撤销方案 v0.12、09 集成方案 v1.3、10 至 15 方案 v1.3 指针同步；六项扫描与基线 `1dffcd5e` 比零新增，两路复核通过。见 [[pending-list-status-revision]]。

## 下一步：办 09-实现之集成

按 `00-文档编制工具-pro/09-实现之集成/01-文档编制工具集成方案.md` v1.3 第 4 章四步办：

1. 接收构件与接口约定，交出接收核对单（表6-1），凭构件生成确认记录核对确认状态与构件版本。
2. 集成一版工具，带办路径切换挂账：GJ-04 路径登记表、GJ-05 通用步骤表与判据摘录、十二份类型绑定里的路径改指 `08-构件生成/20-构件/GJ-xx 构件名称/`；GJ-04 命令映射补登记 GJ-22、GJ-21、GJ-25、GJ-27 至 GJ-35 的新命令；`sign.templates_dir` 改指 GJ-19；`.claude/settings.json` 六条钩子改挂 GJ-18 新目录。切换后按「清单接入」「类型绑定」重出受影响派生件并逐件重算指纹，处理受影响的旧自测与确认记录，另立改版记录。挂账细节见 [[pending-path-registry-switch]]。
3. 核对接口与文件落点，交出集成记录（表6-2），含 IF-37、IF-38、IF-39。
4. 登记待发布版本清单（表6-3），经确认人确认后交 10-实现之测试。

其余挂账（旧模型清退、文档版本记录收口、系统需求质量三条、架构清单基本概念表、上游设计文档重构）不挡集成，另排。

## 必需文件

- `00-文档编制工具-pro/09-实现之集成/01-文档编制工具集成方案.md`
- `00-文档编制工具-pro/08-构件生成/10-构件清单/01-文档编制工具构件清单.md`
- `.claude/memory/pending-path-registry-switch.md`
- `.claude/memory/progress-component-generation-batch5.md`
- `.ai-agent/work/构件生成-20261228/改版记录-构件清单.md`（本地工作现场，不入库）
