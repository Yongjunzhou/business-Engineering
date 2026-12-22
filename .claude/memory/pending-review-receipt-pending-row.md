---
name: pending-review-receipt-pending-row
description: 审查回执核对项表末「待裁」行被 review_closure 判为非法动作编号，待审查卡死；待机制修正
metadata:
  node_type: memory
  type: pending
  originSessionId: fa61173e-ac12-41e3-ba61-2fa6c40c7abf
  modified: 2026-12-22T11:43:43.126Z
---

2026-12-22 走路报告步 3 遇到：C3 审查回执的核对项表末单立一行编号「待裁」。模型 30.review_closure 的核对项编号校验只认本路视图动作表编号（01-22 至 01-31），报「D-5-3 核对项动作编号不在本路视图动作表：待裁」，该路留在 pending；Stop 阻断，子代理闸又不许同路次同轮次重派，主笔不能改回执，只能由确认人删掉该行或释放批次。

**Why:** 03 号规则允许在核对项表末标「用户抽查可翻转」的待裁行，但 review_closure 的 bad_ids 过滤未排除该行，把待裁事项当成非法动作编号，导致自动流程死锁。

**How to apply:** 待机制修正时，核对项表末待裁行应单独解析并跳过动作编号校验（或在 03 号规则与 D-5-3 模板写明待裁行写法）。另：子代理闸台账去重已在 2026-12-22 按回执路径区分步并完成修改（04-子代理闸.py，回归 41/43，未过两项为存量指纹漂移），避免同一路次 C9 至 C11 跨步撞号。相关：[[progress-handoff-walk-method-report]]。
