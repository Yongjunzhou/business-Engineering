---
name: feedback-run-gates-before-action
description: 动前先过闸；规矩当闸门跑，不当参考资料
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3c176840-41e6-40ed-a33f-3ae59fb8863f
  modified: 2026-12-09T05:54:13.037Z
---

2026-12-09 用户问「为什么每次都需要我提醒你」。这一轮里，子代理拆分、开关、缺省监视、出口审计、分层抽检，都是用户先提醒，我才补。规矩已经写在记忆里，问题不在不知道，在动作前没跑。

**Why:** 我把已记的规矩当参考资料，先做任务，再等用户指出。子代理拆分那条写得最清楚：先写拆分单，至少两路，单路超 90 秒或 50k 或承担两类以上任务必须拆，还附了两次复现的教训。我起 A1478、A512、A1622 三路时，都用「只抽一条」把它绕过去。开关、出口、审计同样：规矩在，闸门没在动作前跑。

**How to apply:** 动作前先过五道闸，过不了不动。第一，起子代理前写拆分单，P-09 五条逐条写答案，不写不启动。第二，阶段收口前跑 `17 出口`，不跑不宣布完成。第三，开关前问确认人，不问不动。第四，声称通过前跑脚本，不跑不报。第五，每轮开工先读对应 feedback 的正文，不只读索引。用户发现跳过，可直接说「过闸」；停手重来。相关：[[feedback-subagent-parallel-split]]、[[feedback-no-substitute-decisions]]、[[reference-subagent-split-scheme]]。
