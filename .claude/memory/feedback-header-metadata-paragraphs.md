---
name: feedback-header-metadata-paragraphs
description: 文首版本、证据等级、边界、读法逐项成段（2026-12-03 用户定）
metadata:
  type: feedback
---

用户指出，文首的版本、证据等级、边界、读法四行挤在一个引用块里，渲染后并成一段；应逐项成段。这类问题出现多次。

**Why:** 连续引用行在 Markdown 里是一个段落，PDF 渲染后看不出分项；逐项成段，读者才能一眼分清版本、证据、边界与读法。

**How to apply:** 文首元信息一项一段，段间空行；不写成一个引用块里的连续四行。交付前跑 `00-文档编制工具/03-形式扫描/07-文首元信息-形式关.py`，命中的先拆段再复算。该关已覆盖标题后的第一个引用块，无“摘要”标题的手册与风格范例同样会查；列表项不按合并段计。正文的其他并列要点按原结构写，不因这条规则硬拆；确需并列时优先用列表或表格。相关：[[feedback-write-full-sentences]]、[[feedback-avoid-content-parentheses]]。
