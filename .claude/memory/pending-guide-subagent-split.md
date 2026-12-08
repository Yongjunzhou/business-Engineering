---
name: pending-guide-subagent-split
description: 2026-12-08 第一关盲审未先拆分子代理任务；待把 P-09 五特征、拆分单与拆分核对写进 00 号 5.1／7.2 并加脚本
metadata:
  node_type: memory
  type: pending
  originSessionId: 43f88290-3758-43f0-a9c6-54f52e456ef1
  modified: 2026-12-08T03:23:58.289Z
---

2026-12-08 第一关语义盲审第一次起跑只发一路子代理，提示只给两个文件路径，未写拆分单。路 C 对照三路同批，单路四十三秒完成；第一次那一路在发现未拆后停止。事实、原因与方案见 `.ai-agent/work/通用指南v3.5-优加/第一关/拆分失败复盘.md`。

**Why:** P-09 五特征中「提示写不出精确行段」与「审查范围超过一类任务」两条成立；00 号 7.2 只有步末三条件，5.1 只有路由卡，没有审查任务拆分单；05 没有拆分核对脚本。照 5.1 与 7.2 办，仍然可以合法地起一路。记忆里的「先写拆分单」没有落地。

**How to apply:** 第二关把五件写进正本：R-14a 7.2 补 P-09 五特征与每路三条下限，写明关末同样适用；R-14b 5.1 加审查任务拆分单模板；R-14c 7.1 加拆分核对行；R-14d 05 新增拆分核对脚本；S7 加拆分样本。没有拆分单不起跑；按判据维度拆，不按产出件拆；每路一处毒样，缺一路不闭合。相关：[[feedback-subagent-parallel-split]]、[[progress-guide-codeification]]、[[feedback-review-three-layers]]。
