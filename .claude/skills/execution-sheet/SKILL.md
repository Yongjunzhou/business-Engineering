---
name: execution-sheet
description: 当任务要求按 41/42/43 规则集逐条执行、填写执行回执、核对执行单时使用——从规则集第二部分生成执行单，把整份单子交给子代理逐行填写，运行核对脚本，回报第一页结论；不人工复制表格。规则符合性审查用 rule-conformance-review，需求符合性审查用 requirements-conformance-review，不归本技能。
---

# 执行单

本技能的正文在 `00-文档编制通用工具/00-执行单/00-操作说明.md`。开工先读那一份，按里面的步骤做；这里只留发现入口与用法。

```text
/execution-sheet <规则集路径> <件名> <受审文件> [输出路径] [--note "本轮参数"]
```
