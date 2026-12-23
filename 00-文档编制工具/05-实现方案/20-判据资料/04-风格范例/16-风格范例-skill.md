# 风格范例 · skill（人类与AI共用）

> 用途：人类与AI共用 skill 的版式与写法范例。借六样：触发描述写出做什么与何时用、开篇给能力与边界、正文按任务分流、步骤给命令与完成判据、判断点讲为什么、纪律型按失效形态编写。不借选题，不借业务结论，不借具体句式。
>
> 文风：描述只写触发；开篇给范围；步骤给动作与判据；判断点讲为什么；双读者共用一份文字。
>
> 原型：Anthropic `anthropics/skills` 仓库的 pdf、docx、brand-guidelines、skill-creator、webapp-testing；Jesse Vincent `obra/superpowers` 仓库的 writing-skills。
>
> 版权与边界：以下为短篇引用，仅用于本项目内部的写作分析，不随库分发；转公开或出版前删去原文与中译，只留技法、判据与来源。许可状态见 §七。
>
> 出处与证据等级：原文于 2026-12-04 自 `raw.githubusercontent.com` 直接取件，逐字转录，标一手；转载副本标二手。页码不适用，引文后标文件名与节题。中译为本项目译本。
>
> 分层与分工：按 skill 的部件分三层，入口层取触发描述与开篇，正文层取任务分流与步骤，判断与纪律层取理由与失效形态。整体版式见 §一，分层范例见 §二，完整样例见 §三，两条读法见 §四，指标见 §五，参考书用法见 §六，来源见 §七。

## 一 整体版式

表1-1 人类与AI共用 skill 版式

| 位置 | 部件 | 交什么 | 人类怎么用 | AI 怎么用 | 原型 |
|---|---|---|---|---|---|
| 前置 | frontmatter | `name`、`description` | 判断该不该用 | 决定是否加载 | pdf、docx |
| 前置 | 标题 | 技能名 | 识别 | 识别 | brand-guidelines |
| 开篇 | 概述 | 能力、理由、不做什么 | 判断边界与维护成本 | 建立任务模型 | pdf、webapp-testing |
| 适用 | 何时使用与不使用 | 正例、近义负例 | 判断该不该交办 | 判断是否误触发 | internal-comms、superpowers |
| 契约 | 输入与输出 | 文件、字段、格式、位置、样例 | 准备材料、验收 | 建立输入输出契约 | skill-creator |
| 正文 | 步骤 | 动作、命令、输出、完成判据 | 审阅流程 | 按序执行 | webapp-testing、pdf |
| 正文 | 判断规则 | 谓词、阈值、正反例、理由 | 判断规则站不站得住 | 在分支处决策 | superpowers |
| 正文 | 验证与收口 | 命令、检查表、确认门 | 验收 | 自检与收口 | docx |
| 后置 | 引用与脚本 | 一层链接、脚本契约 | 深入阅读、审计 | 按需加载、黑盒运行 | pdf、webapp-testing |

## 二 分层范例

六例分三层：入口层两例，正文层两例，判断与纪律层两例。每例按原文、中译、技法、好在哪、照此写、出处排；原文逐字照录并附本项目译本。

### 入口层

#### 范例一 · 触发描述写能力与时机

原文：

> A skill's `description` says only when to use it: triggering conditions and symptoms, starting with "Use when...". It never summarizes the skill's workflow, because an agent that reads a workflow summary follows it instead of reading the skill.

> Use this skill whenever the user wants to do anything with PDF files. This includes reading or extracting text/tables from PDFs, combining or merging multiple PDFs into one, splitting PDFs apart, rotating pages, adding watermarks, creating new PDFs, filling PDF forms, encrypting/decrypting PDFs, extracting images, and OCR on scanned PDFs to make them searchable. If the user mentions a .pdf file or asks to produce one, use this skill.

中译：

> 一份 skill 的 `description` 只写何时使用：触发条件与症状，以 "Use when..." 开头。它绝不概括 skill 的工作流程，因为读到流程摘要的代理会照着摘要做，而不去读 skill 本身。

> 只要用户要对 PDF 文件做任何事，就用这个 skill。包括读取或提取文本与表格、合并多份 PDF、拆分、旋转页面、加水印、新建 PDF、填写 PDF 表单、加密解密、提取图像，以及对扫描件做 OCR 使其可检索。用户提到 .pdf 文件或要求生成 PDF 时，也用这个 skill。

技法：第一段强调后半句，描述不概括流程。官方指南同时要求写做什么与何时用；两说合起来，描述是一句能力加触发条件，不含步骤。它只承担一件事，让代理判断该不该加载。写法用第三人称，取用户会说的词，必要时把触发条件写得主动一些，覆盖用户没直说但确实需要的情形。第二段把这一点做全：第一句给总触发，第二句列全动作词，第三句给文件扩展名这一条硬触发，没有一句讲怎么做。

好在哪：人类读第二段也能立刻判断边界；AI 读第一段就知道不该把流程摘要当 skill。两边都不需要额外解释。

照此写：描述分两段，第一段一句能力，第二段列触发。触发词覆盖动作、对象、文件扩展名与症状四类。近义任务写成“不用于……”，放在描述末尾，不放进正文才说。

出处：`obra/superpowers` 的 writing-skills，§ Writing SKILL.md；`anthropics/skills` 的 pdf，frontmatter。

---

#### 范例二 · 开篇给能力范围与下一步

原文：

> This guide covers essential PDF processing operations using Python libraries and command-line tools. For advanced features, JavaScript libraries, and detailed examples, see REFERENCE.md. If you need to fill out a PDF form, read FORMS.md and follow its instructions.

中译：

> 本指南覆盖用 Python 库与命令行工具做 PDF 处理的基本操作。高级功能、JavaScript 库与详细示例见 REFERENCE.md。需要填写 PDF 表单时，读 FORMS.md 并按其中的说明做。

技法：开篇三句话，做了三件事，说清覆盖什么、把深入材料指向哪里、把条件分支指向哪里。它不写 PDF 是什么，也不写这份文件分几章。读者读完就知道范围与下一步。

好在哪：人类读三句就能判断这份 skill 值不值得用；AI 读三句就知道正文只讲基本操作，遇到表单要去读另一份文件。两边都不需要额外解释。

照此写：开篇三到五句。第一句写能力与工具，第二句写深入材料的去向，第三句写条件分支的去向。不写来历、版本与“本 skill 分为几章”。

出处：`anthropics/skills` 的 pdf，§ Overview。

---

### 正文层

#### 范例三 · 正文按任务分流

原文：

> | Task | Approach |
> |---|---|
> | **Create** a new document | Write a `docx` (npm) script — see gotchas below |
> | **Edit** an existing document | unpack → edit `word/document.xml` → `zip` (docx-js cannot open existing files) |
> | **Read** content | `pandoc -t markdown file.docx` |

中译：

> | 任务 | 做法 |
> |---|---|
> | **新建**文档 | 写一个 `docx`（npm）脚本，注意下面的坑 |
> | **编辑**既有文档 | 解包 → 改动 `word/document.xml` → 打包（docx-js 打不开既有文件） |
> | **读取**内容 | `pandoc -t markdown file.docx` |

技法：开头不按“docx 是什么、OOXML 有哪些部分”讲知识，而按用户要做的三件事分流。每一行给一个动作与一个下一步；下一步要么指向正文的坑，要么给一条可复制的命令。

好在哪：人类一眼看出三条路，AI 一眼选中一条，不必先读完整篇再判断。知识性内容让位给任务路由。

照此写：正文第一节先给任务分流表。行数控制在三到六行；每行写任务、做法、下一步。分流之后才写各条路的细节。

出处：`anthropics/skills` 的 docx，开篇。

---

#### 范例四 · 步骤给命令与完成判据

原文：

> **Always run scripts with `--help` first** to see usage. DO NOT read the source until you try running the script first and find that a customized solution is abslutely necessary. These scripts can be very large and thus pollute your context window. They exist to be called directly as black-box scripts rather than ingested into your context window.

> User task → Is it static HTML?
>     ├─ Yes → Read HTML file directly to identify selectors
>     │         ├─ Success → Write Playwright script using selectors
>     │         └─ Fails/Incomplete → Treat as dynamic (below)
>     │
>     └─ No (dynamic webapp) → Is the server already running?
>         ├─ No → Run: python scripts/with_server.py --help
>         │        Then use the helper + write simplified Playwright script
>         │
>         └─ Yes → Reconnaissance-then-action:
>             1. Navigate and wait for networkidle
>             2. Take screenshot or inspect DOM
>             3. Identify selectors from rendered state
>             4. Execute actions with discovered selectors

中译：

> 脚本一律先跑 `--help` 看用法。先试着运行；只有在确有必要做定制方案时，才去读源码。这些脚本可能很大，读进来会污染上下文窗口。它们的设计用途是作为黑盒直接调用，而不是读进上下文。

> 用户任务 → 是不是静态 HTML？
>     ├─ 是 → 直接读 HTML 文件找选择器
>     │         ├─ 成功 → 用这些选择器写 Playwright 脚本
>     │         └─ 失败或不完整 → 按动态应用处理，见下
>     │
>     └─ 否，是动态应用 → 服务器是否已在运行？
>         ├─ 否 → 运行：python scripts/with_server.py --help
>         │        然后用助手脚本，并写简化的 Playwright 脚本
>         │
>         └─ 是 → 先侦察再操作：
>             1. 导航并等待 networkidle
>             2. 截图或检查 DOM
>             3. 从渲染后的状态识别选择器
>             4. 用找到的选择器执行动作

技法：第一段一条规则给三样，动作、理由、边界。动作是先跑 `--help`，理由是脚本很大、会污染上下文，边界是确有必要定制时才读源码。它没有只写“建议先看帮助”，而是把理由写到让人能自己判断例外。第二段决策树把完成判据落到可观察处，每一步的出口是一个可观察的判断，不是“视情况处理”。

好在哪：AI 不必猜，人类也能复核分支是否穷尽。

照此写：每个步骤写四件，即动作、命令、输出、完成判据。有分支的，分支条件写成可观察谓词；有循环的，写退出条件与最多轮数。

出处：`anthropics/skills` 的 webapp-testing，开篇与 § Decision Tree。

---

### 判断与纪律层

#### 范例五 · 判断点讲为什么

原文：

> **Explain the why.** Try hard to explain the **why** behind everything you're asking the model to do. Today's LLMs are *smart*. They have good theory of mind and when given a good harness can go beyond rote instructions and really make things happen.

> If you find yourself writing ALWAYS or NEVER in all caps, or using super rigid structures, that's a yellow flag — if possible, reframe and explain the reasoning so that the model understands why the thing you're asking for is important. That's a more humane, powerful, and effective approach.

中译：

> **解释为什么。** 尽力解释你要求模型做的每件事背后的为什么。今天的模型很聪明，有很好的心智理论；给一个好的执行框架，它们能超越死记硬背的指令，真正把事情做成。

> 如果发现自己用全大写写 ALWAYS 或 NEVER，或用极其僵硬的结构，那是一盏黄灯。可以的话，换一种说法，解释其中的道理，让模型理解为什么这件事重要。这种做法更有人情味，也更有力、更有效。

技法：判断点不只给规则，还给规则背后的因果。理由是给 AI 泛化用的，也是给人类维护用的；两边共用同一句理由，不必各写一套。第二段把堆大写禁令明确列为黄灯。

好在哪：人类读得懂规则为什么成立，改规则时知道哪一条不能动；AI 遇到规则没覆盖的新情形，能按理由推断，而不是死等一条更细的清单。

照此写：每个判断点补一句“为什么这样分”。理由只写改变做法的那一层，不写教科书铺垫。能用陈述句说清的，不用全大写禁令；确实不能让步的红线，才用禁止句，并写明失效后果。

出处：`anthropics/skills` 的 skill-creator，§ Improving the skill · How to think about improvements。

---

#### 范例六 · 纪律型按失效形态

原文：

> | Baseline failure | Right form | Wrong form |
> |---|---|---|
> | Skips/violates a rule under pressure (knows better, does it anyway) | Prohibition + rationalization table + red flags (see references/bulletproofing.md) | Soft guidance ("prefer...", "consider...") |
> | Complies, but output has the wrong shape (bloated prompt, buried verdict, restated spec) | Positive recipe or contract: state what the output IS — its parts, in order | Prohibition list ("don't restate", "never narrate") |
> | Omits a required element from something they already produce | Structural: REQUIRED field or slot in the template they fill in | Prose reminders near the template |
> | Behavior should depend on a condition | Conditional keyed to an observable predicate ("if the brief exists, reference it") | Unconditional rule + exemption clauses |

中译：

> | 基线失效 | 对的形态 | 错的形态 |
> |---|---|---|
> | 在压力下跳过或违反规则，明知故犯 | 禁止句加合理化对照表与红旗清单（见 references/bulletproofing.md） | 软性提示（"优先……""考虑……"） |
> | 照做了，但输出形状不对（提示词臃肿、结论被埋、规格被重述） | 正面配方或契约：写清输出是什么、有哪些部分、按什么序 | 禁止清单（"不要重述""不要叙述"） |
> | 从已经会做的东西里漏掉必需元素 | 结构性要求：在它要填的模板里设必填字段或槽位 | 模板旁边的散文提醒 |
> | 行为应随条件变化 | 以可观察谓词为键的条件句（"如果简报存在，就引用它"） | 无条件规则加豁免条款 |

技法：先分类基线失效，再选写法。纪律失效用禁止句加合理化对照；形状失效用正面配方；遗漏用结构槽位；条件行为用可观察谓词。作者不凭喜好选“温柔”或“强硬”。

好在哪：人类看得出每条规则对应哪一种真实失效，不会把“形状问题”误写成“态度问题”；AI 拿到的是与失效匹配的形态，不会被软提示放过，也不会被无关禁令捆住。

照此写：纪律型 skill 先跑基线，记下失败原话；正文按失效类型选形态。每条禁令配一条常见自我说服与回答；每条配方写清输出的部分与顺序。不加“除非确实重要”一类松动条款。

出处：`obra/superpowers` 的 writing-skills，§ Match the Form to the Failure。

---

## 三 完整样例 · 会议纪要整理

下面是一份按本范例写成的小型 skill。它同时给人类看边界与理由，给 AI 看触发、契约、步骤与判据。

````markdown
---
name: meeting-minutes
description: 把会议录音转写稿整理成结构化纪要，分开决议、待办与未决。用户提到会议纪要、会议记录、录音转写稿、待办清单，或要求从会议材料中提炼结论时使用。不用于纯文字润色。
---

# 会议纪要整理

## 解决的问题

会议转写稿按说话顺序记录，决议、待办与未决混在一起。本 skill 把三类信息分开，输出可直接分发的纪要，并标出每条待办的负责人与截止日。它不评价会议，不替人补未说出口的结论。

## 何时使用

- 用户给出一份会议录音转写稿，要求整理成纪要。
- 用户要求从会议记录中提取待办或决议。
- 用户提到"会后纪要""会议结论""行动项"。

## 何时不使用

- 用户要写公文、通知或新闻稿：由公文写作 skill 或人接。
- 用户要更新项目管理系统的状态：由项目工具接。
- 用户只要求润色文字：由文字编辑 skill 接。

## 输入

| 项 | 要求 |
|---|---|
| 文件 | 一份 `.md` 或 `.txt` 转写稿 |
| 格式 | 每段以说话人或时间戳开头；无说话人也可 |
| 必填字段 | 会议主题、日期；缺失时先问 |
| 缺件处置 | 缺日期按文件名推断，并在输出标注"日期待核" |

## 输出

| 项 | 要求 |
|---|---|
| 文件 | `minutes.md` |
| 格式 | Markdown |
| 命名 | `YYYY-MM-DD-<主题>.md` |
| 位置 | 与输入同目录 |

样例：

```text
# 2026-12-04 产品周会纪要

## 决议
- 12 月 15 日前冻结 v2 范围。

## 待办
| 事项 | 负责人 | 截止日 |
|---|---|---|
| 补齐风控需求清单 | 张三 | 2026-12-08 |

## 未决
- 是否接入外部支付通道，待财务评估。
```

## 步骤

- [ ] Step 1：读全稿，标出三类句子
- [ ] Step 2：把三类句子归入决议、待办、未决
- [ ] Step 3：补齐待办的负责人与截止日
- [ ] Step 4：按模板写 `minutes.md`
- [ ] Step 5：核对每条待办都有负责人与截止日

### Step 1 · 读全稿，标出三类句子

- 动作：通读全文，给每句标"决议""待办""未决"或"背景"。
- 输入：转写稿。
- 输出：带标记的工作稿。
- 完成判据：每个出现"决定""定了""下周""谁来""再议"的句子都有标记。

### Step 2 · 归类

- 动作：把标记句归入三节；背景句不入纪要。
- 完成判据：三节各至少一条，或写明"无"。

### Step 3 · 补齐待办字段

- 动作：为每条待办找负责人与截止日；找不到的标注"待定"。
- 完成判据：每条待办都有负责人与截止日两列，空值写"待定"。

### Step 4 · 写文件

- 动作：按输出样例写 `minutes.md`。
- 完成判据：文件存在，三节齐。

### Step 5 · 核对

- 动作：逐条核对待办。
- 完成判据：无空单元格；"待定"不超过待办总数的三分之一。

## 判断规则

表1：三类句子的归属

| 判断点 | 条件 | 做法甲 | 做法乙 | 失败处置 |
|---|---|---|---|---|
| 一句话既像决议又像待办 | 有"决定"且有"谁去做" | 归决议，待办另列 | 只归待办 | 两处都列，用同一编号互指 |
| 待办没有截止日 | 原话无日期 | 标注"待定" | 按会议日期加两周 | 默认标注"待定"，不猜 |

## 验证

- [ ] `minutes.md` 存在且三节齐。
- [ ] 每条待办有负责人与截止日。
- [ ] 决议每条能在转写稿中找到原句。

## 失败与退路

| 失败 | 识别 | 退回 | 何时问人 |
|---|---|---|---|
| 转写稿无说话人 | 全文无姓名或时间戳 | Step 1 重读 | 无法判断谁负责时问用户 |
| 待办过多 | 超过二十条 | Step 2 合并同类 | 合并会丢信息时问用户 |

## 引用

- 无。
````

拆解：描述只写做什么、何时用与不用于什么，不写五步流程。开篇四句给能力与边界。输入输出各一张表加一份完整样例，人类照着准备材料，AI 照着建契约。步骤每一步四件齐，人类能审流程，AI 能执行。判断表用可观察条件，失败退路写明何时问人。全文没有一句“本 skill 分为几章”。

## 四 人类读法与 AI 读法

同一份 skill，两条读法走的是不同路径。表4-1 给出两条路径的停靠点与判据。

表4-1 两条读法

| 路径 | 停靠点 | 读什么 | 判据 |
|---|---|---|---|
| 人类 | 描述 | 做什么、何时用、不用于什么 | 一眼判断该不该用 |
| 人类 | 开篇 | 能力、理由、不做什么 | 三句内说出边界 |
| 人类 | 步骤与判断 | 先后、出口、理由 | 能审流程，能改规则 |
| 人类 | 验证与退路 | 怎么验收、出错回哪 | 敢照着维护 |
| AI | 描述 | 触发词与症状 | 该不该加载 |
| AI | 开篇与契约 | 任务模型、输入输出 | 知道要什么、交什么 |
| AI | 步骤 | 动作、命令、完成判据 | 不需追问即可执行 |
| AI | 引用与脚本 | 何时读、怎么调 | 按需取用，不污染上下文 |

两条路径共用同一份文字，不各写一份。人类独有的背景与论证，只有在改变判断时才留；AI 独有的命令与字段，只有人类也要验收时才留。两边都不改变动作的段落，删去。

## 五 指标

表5-1 给出每项指标的判据，右列是本范例的查看处。指标只核对一份 skill 交没交齐东西，写得好不好另按《01 · 规则集 · 文风与表达》判定。

表5-1 人类与AI共用 skill 指标

| 指标 | 判据 | 本范例在哪查看 |
|---|---|---|
| 触发描述 | 做什么与何时用齐；第三人称；不超过一千零二十四字符；不概括流程 | 范例一；完整样例的 frontmatter |
| 正文长度 | `SKILL.md` 不超过五百行；超出部分拆进引用文件 | 范例二；完整样例 |
| 步骤可执行 | 每步有动作、输入、输出与完成判据 | 范例四；完整样例的 Step 1 至 Step 5 |
| 判断可解释 | 每个判断点有可观察谓词、阈值、正例与反例 | 范例五；完整样例的判断表 |
| 双读者 | 人类读得懂理由与边界；AI 读不出歧义 | §四 两条读法 |
| 确定性 | 校验、转换、排序、打包下沉到脚本；脚本有参数、退出码与输出契约 | 范例四 |
| 引用深度 | 引用只深一层；超过一百行的引用文件有目录 | 范例二；完整样例的引用节 |
| 术语一致 | 一个动作一个词；触发词取用户原话 | 范例一；完整样例 |
| 安全边界 | 最小权限；无密钥与个人数据；破坏性动作有确认门 | 完整样例的失败与退路 |
| 测试证据 | 三条以上场景通过；触发测试正负分明；人类回执在手 | 16 号手册 5.4 |

## 六 参考书用法

写一层之前先认它属于哪层，再按表6-1 取学什么与不学什么。最后一列收的是容易学偏的地方；业务结论、具体产品与品牌、示例中的专有名词与路径三样不取。范例里的 PDF、DOCX、会议纪要都只是载体，换领域时换材料与术语，版式不变。

表6-1 参考书用法对照

| 对象 | 看哪一层 | 学哪一样 | 不学什么 |
|---|---|---|---|
| 触发描述 | 入口层 | 做什么、何时用、不概括流程 | 流程摘要 |
| 开篇 | 入口层 | 能力、深入材料、条件分支 | 来历与章目 |
| 任务分流 | 正文层 | 按用户任务分行，每行给下一步 | 按知识分章 |
| 步骤 | 正文层 | 动作、命令、输出、完成判据 | “视情况处理” |
| 判断点 | 判断与纪律层 | 讲为什么，用陈述句 | 全大写禁令 |
| 纪律型 | 判断与纪律层 | 按失效形态选形态 | 软提示或无关禁令 |
| 双读者 | 全篇 | 同一份文字两用，只有改变判断才留 | 人类与AI各写一份 |

## 七 来源

`anthropics/skills` 仓库说明其多数技能以 Apache 2.0 开放，文档处理类 pdf、docx、pptx、xlsx 同为此许可。`obra/superpowers` 以 MIT 许可发布。本范例只作短篇引用与技法分析，不复制整份技能文件；转公开或出版前删去原文与中译，只留技法、判据与来源。

表7-1 样本来源

| 样本 | 取件方式 | 授权状态 | 证据等级 |
|---|---|---|---|
| `anthropics/skills` 的 `skills/pdf/SKILL.md` | `raw.githubusercontent.com`，frontmatter 与 § Overview，2026-12-04 取件 | Apache 2.0（仓库说明） | 一手 |
| `anthropics/skills` 的 `skills/docx/SKILL.md` | `raw.githubusercontent.com`，开篇任务分流表，2026-12-04 取件 | Apache 2.0（仓库说明） | 一手 |
| `anthropics/skills` 的 `skills/webapp-testing/SKILL.md` | `raw.githubusercontent.com`，开篇与 § Decision Tree，2026-12-04 取件 | Apache 2.0（仓库说明） | 一手 |
| `anthropics/skills` 的 `skills/skill-creator/SKILL.md` | `raw.githubusercontent.com`，§ Improving the skill，2026-12-04 取件 | Apache 2.0（仓库说明） | 一手 |
| `obra/superpowers` 的 `skills/writing-skills/SKILL.md` | `raw.githubusercontent.com`，§ Writing SKILL.md 与 § Match the Form to the Failure，2026-12-04 取件 | MIT | 一手 |

引用只作写法分析；字段约束与加载机制以运行时官方文档为准。

## 八 双读者目标态复核

双读者共用一份文字，只有会改变判断的地方才分写。复核见表8-1。

表8-1 双读者复核

| 读者 | 看什么 | 判定 |
|---|---|---|
| 人类 | 触发描述、能力与边界、维护成本 | 判断该不该交办 |
| AI | 加载条件、任务分流、步骤、判据 | 判断是否误触发、能否按序执行 |

目标态再加五项：工作项号、焦点、步骤卡、nonce、发布回执。两项读者都读得懂，字段都指得出，skill 范例才算对齐目标态。
