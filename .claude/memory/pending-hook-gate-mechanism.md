---
name: pending-hook-gate-mechanism
description: 待落地「一表两闸一出口」：清单必做、子代理必拆；交接在 50-监视机制改进/02
metadata:
  node_type: memory
  type: project
  originSessionId: 3c176840-41e6-40ed-a33f-3ae59fb8863f
  modified: 2026-12-09T06:32:05.680Z
---

2026-12-09 设计定：钩子是绑定事件的代码；不靠 AI 理解指南。把指南编译成步骤执行清单，清单的产出与证据是闸门；AI 只交产出，不解释。一表：清单，加 `split`、`work_dir`、`gate`、`monitor`；`gate` 把 7.1 必跑脚本编成命令，03 代跑。一账：`步骤进度.json`，只脚本写，12 发卡只认上一步 passed。三闸：开工闸，11 只开第一个未过步、写状态与进度，01 只许写 work_dir 与临时；子代理闸，Agent 钩子核拆分单路数、每路三条、行段、覆盖与单路签字，SubagentStop 核回执路次，03 核每路 done；收工闸，gate、回执、监视、分路、出口全绿才 passed。常驻用自动标记，不用常驻进程；开关分域，人写 `off`，AI 不能清。

设计稿在 `.ai-agent/work/通用指南v3.7-优化试跑/50-监视机制改进/03-机制设计.md`。13 只解析单份指南，新增 28 把调用者与本类来源按绑定表合成，插入与叠加两类，11 核双指纹但不跑 28。四件待点头：状态文件维持 `批次状态.json` 还是改名 `运行态.json`；00 号改动时机；Bash matcher 范围；分批提交。

**How to apply:** 新会话先读设计稿 `03-机制设计.md` 与交接件 `02-机制落地交接.md`；用户 2026-12-09 已定「机制与方案落地，不再考虑之前的工作」，A512/A1622 判定与单路回执三问作废。未对四件点头前不改脚本、不提交、不推送。相关：[[feedback-run-gates-before-action]]、[[feedback-subagent-parallel-split]]、[[pending-guide-subagent-split]]、[[progress-general-guide-v37]]、[[pending-step-table-ownership]]。
