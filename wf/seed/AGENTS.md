# AGENTS.md — 本项目 agent 指令(常驻)

> 本文件 = 项目工具约定 + 协作约定 + 文档路由，CC / Codex / Cursor 共用的根指令入口。只放指向，不放状态与设计内容。
> **discipline**(`.workflow/kit/discipline.md`,六条纪律 + 脊椎)由 hook 在会话开始时注入；没看到注入就先手动读它。其余文档按下表在任务需要时读，不预读。

## 项目工具约定

具体命令与模型档位是**单机 / 项目级配置**,唯一改 workflow.env(本地忽略,换项目 / 换模型只动那一处)。`wf` 命令从它取默认值。**当前项目栈:`<填,如 Python + uv>`**——在 `.workflow/workflow.env` 填 `WF_TEST_CMD`。

**派单模型两档**(写法「后端/模型」,后端 `cursor|codex|claude`,省前缀=cursor;`wf` 命令里可用 `worker` / `review` 指代):
- `WF_WORKER_MODEL` — 施工。
- `WF_REVIEW_MODEL` — 审查、外审与结论质疑，选择与 worker 不同的模型家族。

换型号 / 换厂就改这两个值,不要在 skill 里写死具体型号。

## 协作约定

<用户对本项目所有 agent 都适用的要求，每条一句，如提交规范、项目内分工。跨项目的个人偏好(交流方式、汇报格式)放用户级文件(Codex `~/.codex/AGENTS.md`，Claude Code `~/.claude/CLAUDE.md`)，不在这里重复。>

## 文档路由(skills 正文用简写,以此为准)

项目知识只放在下表各处，所有 agent 都读得到；不写进某个 agent 私有的记忆。

| 简写 | 真路径 | 装什么 | 什么时候读 |
|---|---|---|---|
| discipline | `.workflow/kit/discipline.md` | 六条纪律 + 脊椎(kit 维护) | 每次 |
| architecture | `.workflow/architecture.md` | 系统现状全局图：模块边界、数据模型、关键不变量、已能用的功能 | 跨模块改动、改设计、需要全局判断时 |
| decisions | `.workflow/decisions/` | ADR：每个主题一份当前设计，引用 `ADR-NNNN` | 动到某个决定涉及的边界时，按文件名挑相关的读 |
| TODO | `.workflow/TODO.md` | 下一步、等别人的事、已知问题。每条最多两行：做什么，卡在哪或为什么，加一个指针；不写进展和历史，状态变了重写这一条 | 接续之前的工作、找下一步时 |
| 项目技能 | `.workflow/skills/<名>/SKILL.md` | 按任务类型的做法：步骤、坑、验证清单。`wf init` 链进各 agent 的技能入口，清单见下节 | 当前任务属于某个技能的类型时 |
| adr.md | `.workflow/kit/adr.md` | ADR 判断标准、格式与写法(kit 维护) | 著作或改写 ADR 时 |
| reminder | `.workflow/reminder.md` | 每轮提问时由 hook 注入的短提醒(本机，忽略)，几行以内 | — |
| 会话归档 | `.workflow/scratchpad/_archive/` | finishing 写的历史会话记录(本机保留、忽略) | 用户要求或需要追溯某次会话时 |
| workflow.env | `.workflow/workflow.env` | 本机命令 / 模型档(忽略) | 跑命令、派单时 |
| scratchpad | `.workflow/scratchpad/` | 临时产物(忽略) | — |

局部修改直接读相关代码、测试和数据。

## 项目技能

<每个一行：做什么任务时用 `<技能名>`。cleaning 新建或删除技能时同步这里。>
