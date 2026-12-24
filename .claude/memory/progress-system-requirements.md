---
name: progress-system-requirements
description: 2026-12-24 系统需求编制方案经三轮专家评审修订至 v0.5，待确认人确认后进批零样条
metadata:
  node_type: memory
  type: project
  originSessionId: 1fffd89f-c39a-4d8a-8331-2db16b666c7f
  modified: 2026-12-24T13:11:18.085Z
---

2026-12-24 系统需求编制方案已写入 `00-文档编制工具-pro/03-系统需求/00-系统需求编制方案.md`，经三轮专家评审修订至 v0.5。方案记三类需求的编制口径、功能性需求去重与功能树、功能点分解、生命周期概念补业务场景与系统用例性能指标、系统用例异常与业务场景异常转系统需求、质量特性需求与易实现性需求直接由相关方需求转换，以及文档改动与分批安排。

接续工作先读该方案，再读 [[pending-refactor-upstream-docs]]。基线提交 `feaa43d9f88134079433cdfc4e4e5e773661fa06`（文档改动提交为 `c3e6324a`）。开工前跑 `git cat-file -e feaa43d9f88134079433cdfc4e4e5e773661fa06`。

专家评审工作现场在 `.ai-agent/work/专家评审-系统需求编制方案-20261224/`：第一轮回执「有条件通过」12 必改；复核一对 v0.2 判 4 项部分到位、新增 5 必改；复核二对 v0.3 判上轮九项全部到位、新增 3 必改；复核三对 v0.4 判上轮三项全部到位、新增 3 必改（§3.1 表号加文件限定、§5 指标限定语、表8-1 00 号行四处条款定位），均已按 v0.5 修改。三轮均未直接判「通过」，均以确认人确认为进门条件。

方案 v0.5 要点：三类需求八项要素；表3-1 编号规则（FD/FG/SF/SR-F/SR-Q/SR-E、指标 M-…、异常 EP-序号-X## 与 EP-序号-S##、IX/RO/OB）；承接矩阵表4-1 五值来源类别、约束影响矩阵表4-2；§3.5 表3-2 新增术语定义；批零点名 EP-03 用例1、STR-15、STR-39；批一改 00 号 v0.11 与 01 号 v1.12。

当前只改方案文件与记忆，未改任何产品数据文件。方案 v0.5 与记忆已提交 `7004d3ef7b49ac4e28d785b7d2ec7b8e81d04efc` 并双推 GitHub 与 Gitee。跨机交接基线 `fb8dc650ff5b3125855ea34f582874db469b247f`（记忆提交），新机先 `git pull --ff-only`、`git rev-parse HEAD`、`git cat-file -e fb8dc650ff5b3125855ea34f582874db469b247f`、`node .ai-agent/tools/check-handoff.js --require 00-文档编制工具-pro/03-系统需求/00-系统需求编制方案.md` 与 `node .ai-agent/tools/setup-memory.js`，再读本记忆与方案，按表9-1 从批零样条开始。先前提交 `dcaf7d219a277fdcae449fdab42185467b29f6d4` 为方案初稿与接续记忆。
