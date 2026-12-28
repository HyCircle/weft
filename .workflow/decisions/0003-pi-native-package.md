---
id: 0003
title: Pi 宿主用同仓薄适配包原生接入，外呼与提示词仍以 weft 为唯一源头
date: 2026-12-25
status: accepted
tags: [pi, extension]
---

# ADR-0003: Pi 宿主用同仓薄适配包原生接入，外呼与提示词仍以 weft 为唯一源头

## 意图

让 Pi 作为主 agent 时获得原生体验（增量系统提示注入、压缩后恢复、后台外呼、交互式 `/grill` 卡片、斜杠命令与状态栏），同时继续支持各家原生 CLI 互为主 agent，不产生双份外呼代码或双份提示词。范围是仓库根目录的 `package.json` 与 `pi/`。

## 背景与约束

- 用户会并行使用 Claude Code、Codex、Cursor 与 Pi 当主 agent，并用各家原生 CLI 互为 worker 与审查员。
- Pi 通过 TypeScript 扩展、Pi Package（由仓库根 `package.json` 声明）和 `ctx.ui` 提供原生宿主能力，且可直接加载 `.ts` 源文件、无需构建产物。
- `weft/kit/` 是机制提示词唯一源头，`weft` CLI 是跨后端外呼唯一入口（ADR-0001、ADR-0002）。

## 决策

**同仓薄包与单一事实源**

- 在本仓根目录放 `package.json`、扩展源码放 `pi/`，以 Pi Package 分发；与 `pyproject.toml` 各自打包、互不干扰。
- `package.json` 只声明扩展，不静态声明技能：由扩展在 `resources_discover` 按当前项目动态发现 `.workflow/kit/skills` 与 `.workflow/skills`；与 `.agents/skills` 软链重复的由 Pi 按真实路径去重。提示词不复制进 `pi/`。
- 边界静默规则：外呼子进程（环境带 `WF_CHILD`）下扩展完全跳过；未获 Pi 项目信任或缺少 `.workflow/kit/` 的仓不注入上下文、不发现技能、不注册工作流工具，普通仓仅保留 `/weft` 初始化入口。
- `weft init --backends` 接受 `pi`：仅初始化 `.workflow/` 与忽略规则，不强制生成 `.claude/` 技能软链或 hook 配置文件；切换后端时，磁盘上仍存在的旧本地入口保留在忽略列表里。

**上下文注入与压缩恢复**

- 纪律、会话 UUID、会话目录与 `notes.md` 提示通过 `before_agent_start` 写入 `systemPromptOptions.sections`，利用 Pi 的段落 diff 避免每轮重复注入；`WF_REMINDER` 在用户提问触发时通过 `before_agent_start` 以不可见消息附在当轮，不改写旧消息。
- 压缩完成后由 `session_compact` 检查 `notes.md`，存在时用 `sendMessage` 的默认方式发送恢复提示：长任务中途自动压缩也很常见，默认方式能赶上紧接着的那次模型请求，`nextTurn` 要等到用户下次发言。不接管 Pi 的摘要生成。

**原生外呼工具与交互**

- 提供 `weft_run`、`weft_review`、`weft_ask` 工具，底层调用本机 `weft` CLI，在后台跑：拿到 run 目录名就返回，结束后把输出原文作为消息送回并唤醒模型，等待期间用户可以继续对话。模型正在回答时，等它答完再送：进 Pi 的消息队列虽然能更早送达，但用户按 Esc 会清空队列，报告就丢了。`pi -p` 这类一次性模式答完就退出，仍在前台等完。
- 页脚显示用时和最近一个动作，定时取自 `weft log`，不向 TS 复制各后端的 JSONL 解析。`/weft stop` 停止外呼；退出、重载或切换会话时结果无处可送，也一并停掉，之后可用 `--resume` 续接。停止时只通知 `weft`，由它清理子进程树(Windows 上直接结束整棵树)。
- 提供 `grill_ask` 工具：TUI 模式下用原生交互卡片呈现编号问题，用户可以选项、附评价、自由回答，或让没选的题采纳推荐（仅当全部问题标明推荐项时启用）；中途退出时已填的内容照样交给模型，注明没有提交。非 TUI 模式下退回文本提问，不改坏通用 `grill` 技能在其他宿主上的用法。
- 注册 `/lead`、`/grill`、`/finishing`、`/cleaning`、`/holistic` 直接触发对应技能，以及 `/weft` 运维命令（状态、笔记、运行记录、停止、初始化）；页脚状态栏通过 `setStatus` 轻量展示，不替换用户整个 footer。

**不做**：用 TS 重写 `weft` 的多后端外呼与越界检查、把 `weft` CLI 本身打包发 npm、通过 `tool_call` 拦截强制执行工作流步骤或门禁、捆绑与工作流正交的通用 Pi 插件（如 LSP、git checkpoint、权限弹窗）。

## 备选与失效模式

- 拆掉 Python CLI，用 TS 重写外呼并单独建仓：只要还在多主 agent 并行（Python 与 TS 两套实现并存），各家 CLI 参数与事件流改动就要维护两遍、测两遍，提示词和 `run.json` 契约也会漂移。
- 在 `package.json` 静态声明 `weft/kit/skills`：非工作流项目也会被注入全部工作流技能，且与项目内 `weft init` 锁定的 `.workflow/kit/` 版本冲突。
- 在 TS 里直读各后端 `.log` 渲染进度：等于在 TS 里再维护一套 5 家 CLI 的事件流解析器，任何后端改流格式都要同步改两边。

## 后果

- Pi 侧仍需本机已安装 `weft` CLI 才能派单、审查和查进度。
- 后台外呼施工时主 agent 仍能动手，不改同一棵工作树靠工具返回里的提醒，不做拦截。
- 在 Pi 中调用原生工具的引导通过扩展的 `promptGuidelines` 与系统提示段落提供，不污染 `weft/kit/` 的通用技能正文。
