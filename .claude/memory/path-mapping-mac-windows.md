---
name: path-mapping-mac-windows
description: 两台设备的仓库路径与 Windows 机目录联接映射；任务根台账记 Mac 绝对路径，本机以仓库根为当前目录时经 E:\Users\... 联接解析
metadata:
  type: reference
---

两台设备仓库位置：Mac 机为 `/Users/iproyongjunzhou/claude/business-Engineering`，Windows 机（本机）为 `e:\mywork\business-engineering`。2026-12-31 用户确认另一台机器是 Mac。

系统测试任务根 `EP-01-01-重做5` 有 19 个文件记的是 Mac 绝对路径，包括 批次状态.json、依赖登记.jsonl、取证事件.jsonl、发布回执.jsonl、五查运行台账.jsonl、审查台账.jsonl、开关台账.jsonl、步骤进度.json、工作项状态.json、快照索引.jsonl、文档登记.jsonl、提交历史.jsonl 与路由卡、停点卡。这些台账有哈希链，不改写，路径映射在文件系统层做。

2026-12-31 本机建 NTFS 目录联接：`E:\Users\iproyongjunzhou\claude\business-Engineering` 指向 `E:\mywork\business-engineering`。Windows 上以斜杠开头的绝对路径按当前盘锚定，故命令以仓库根（E 盘）为当前目录运行时，`/Users/...` 落到该联接，`Path.resolve()` 得到 `E:\mywork\business-engineering\...` 真实路径，与新建的 Windows 路径记录归一到同一路径。实测：结构核对 依赖核对 退 0（29 件，不通过 0 条）；证据核对 读据核对 1/事实句表.md 8 行全 PASS。

边界：C 盘建同名联接无权限（`C:\Users\iproyongjunzhou` Permission denied）；当前目录在 C 盘时 `/Users/...` 解析不到。命令按规程以仓库根为当前目录运行即不受影响。Mac 机自身用原生路径，无需映射。关联 [[progress-test-jz02-redo]]、[[feedback-cross-machine-handoff]]。
