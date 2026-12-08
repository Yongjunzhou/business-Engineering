---
name: fingerprint-newline-mismatch
description: 读据与快照指纹按原始字节算，两台设备换行不同（LF／CRLF）即算出不同指纹，跨机核对必 FAIL；三处哈希未做换行归一
metadata:
  node_type: memory
  type: project
  originSessionId: 90afc6dc-bc52-4ec8-a22a-bc8ba0ef4949
  modified: 2026-12-08T01:17:11.667Z
---

2026-12-08 查明：读据与冻结快照的指纹按工作树**原始字节**算 sha256，两机换行不同，同一文件算出的指纹不同，跨机核对必然 FAIL。

证据：`00-文档编制工具/02-规则集/03-规则集-代理审查.md` 工作树 `5cebc629`、git blob `7a2a43c9`、去掉 CR 后 `7a2a43c9`；字节差恰等于行数（10 号 38253−37590＝663，即 663 行）。本机 `core.autocrlf=true`，工作树是 CRLF；已入库的试点证据（`.ai-agent/work/通用指南v3-优加/第一关/阅读记录.md` 的 `9039b22c`、`a0999877`，10 号试点 `冻结快照.md` 的 `7d987c40`）记的都是 LF 值，即另一台设备的记录。

**Why:** `05-执行纪律/引擎/共用.py` 的 `sha8()`、`03-形式扫描/09-读据核对.py:122`、`05-执行纪律/工具/02-形式核对.py` 都用 `read_bytes()` 直接哈希，没有换行归一；判据随设备变，而本仓库证据要在两机之间来回核。2026-12-08 重构后，入口仍是 `05-执行纪律/02-形式核对.py`，实现移到 `工具/02-形式核对.py`。

**How to apply:** 跨机沿用旧证据前先核这一条，别急着判「指纹不符」。要根治，在三处哈希前把 `\r\n` 归一为 `\n`（结果等于 git blob，已入库的 LF 证据照旧成立，本机也过），只改判据、不重录证据。判据已报文用户，未改。

相关：[[pending-second-guide]]、[[progress-general-guide-v3-pilot]]。
