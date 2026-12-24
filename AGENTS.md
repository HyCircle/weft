# AGENTS.md — 本项目 agent 指令(常驻)

> 本文件 = 项目工具约定 + 协作约定 + 文档路由，CC / Codex / Cursor 共用的根指令入口。只放指向，不放状态与设计内容。
> **discipline**(`.workflow/kit/discipline.md`,六条纪律 + 脊椎)由 hook 在会话开始时注入；没看到注入就先手动读它。其余文档按下表在任务需要时读，不预读。

## 项目工具约定

具体命令与模型档位是**单机 / 项目级配置**,唯一改 workflow.env(本地忽略,换项目 / 换模型只动那一处)。`weft` 命令从它取默认值。**当前项目栈:Python 3.10+ + uv,运行依赖只有 psutil**,测试 `uv run --group dev pytest tests -q`。

本仓就是工作流的源头，运行时用的是自己的源码：

- 命令一律写 `uv run weft …`。直接写 `weft` 用的是全局安装的版本，可能是旧版。
- 机制只改 `weft/kit/`、`weft/seed/`；`.workflow/kit/` 是副本，改完源头后跑 `uv run weft init` 更新。

## 协作约定

- 改机制(提示词或代码)用项目技能 `change-weft`。
- 机制保持「一个命令行工具 + Markdown」，新增角色、状态或步骤前先说出真实用处。
- `README.md` 与 `README.en.md` 同步改，只写给使用者看的内容。
- 提示词、ADR、architecture 和 README 不写具体消费项目的名字。

## 文档路由(skills 正文用简写,以此为准)

项目知识只放在下表各处，所有 agent 都读得到；不写进某个 agent 私有的记忆。

| 简写 | 真路径 | 装什么 | 什么时候读 |
|---|---|---|---|
| discipline | `.workflow/kit/discipline.md` | 六条纪律 + 脊椎(kit 维护) | 每次 |
| architecture | `.workflow/architecture.md` | 系统现状全局图：模块边界、数据模型、关键不变量、已能用的功能 | 跨模块改动、改设计、需要全局判断时 |
| decisions | `.workflow/decisions/` | ADR：每个主题一份当前设计，引用 `ADR-NNNN` | 动到某个决定涉及的边界时，按文件名挑相关的读 |
| TODO | `.workflow/TODO.md` | 下一步、等别人的事、已知问题。每条最多两行：做什么，卡在哪或为什么，加一个指针；不写进展和历史，状态变了重写这一条 | 接续之前的工作、找下一步时 |
| 项目技能 | `.workflow/skills/<名>/SKILL.md` | 按任务类型的做法：步骤、坑、验证清单。`weft init` 链进各 agent 的技能入口，清单见下节 | 当前任务属于某个技能的类型时 |
| adr.md | `.workflow/kit/adr.md` | ADR 判断标准、格式与写法(kit 维护) | 著作或改写 ADR 时 |
| 会话归档 | `.workflow/scratchpad/_archive/` | finishing 写的历史会话记录(本机保留、忽略)；`old/` 是 cleaning 处理过的。都是当时的说法，与现状不一致时以现状为准 | 接续某次会话、用户要求或需要追溯时 |
| workflow.env | `.workflow/workflow.env` | 本机命令、模型档与每轮提醒 `WF_REMINDER`(忽略) | 跑命令、派单时 |
| 会话目录 | `.workflow/scratchpad/<会话 UUID>/` | 本会话的工作笔记、brief、审查结果等(忽略)；UUID 由 hook 注入，没有就用宿主给的会话 ID | — |
| scratchpad | `.workflow/scratchpad/` | 其余临时产物(忽略) | — |

局部修改直接读相关代码、测试和数据。

## 项目技能

- 修改 weft 本身(提示词、代码、验证、更新各项目、发版)时用 `change-weft`。
