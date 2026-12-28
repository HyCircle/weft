# weft 系统现状

> 只写现在是什么样；为什么这样、哪些事不做见 ADR-0001(工作流)和 ADR-0002(`weft` 命令)。用法见 `README.md`。

## 组成

本仓是工作流的唯一源头，以 Python 包 `weft` 分发，用 `uv tool install` 安装，支持 Linux、macOS 和 Windows，运行依赖只有 `psutil`。

| 位置 | 内容 |
|---|---|
| `weft/kit/` | 复制进每个项目 `.workflow/kit/` 的机制：纪律 `discipline.md`、ADR 写法 `adr.md`、五个技能、worker 与审查员的开场白、`workflow.env` 模板 |
| `weft/seed/AGENTS.md` | 项目根指令的模板，文档路由和简写以它为准；只在项目还没有 `AGENTS.md` 时放入 |
| `weft/cli.py` | 命令入口，读 `workflow.env` |
| `weft/agent.py` | 外呼一次模型 CLI：拼命令行、解析事件流、超时后结束进程树 |
| `weft/dispatch.py` | 一次运行：施工、越界检查、测试、审查、提问、续接、查进度 |
| `weft/install.py`、`weft/hook.py`、`weft/tools.py` | 安装与升级；hook 注入；可选工具的名字和地址 |
| `package.json`、`pi/extensions/` | Pi 宿主原生适配包(ADR-0003)：动态发现技能、无缓存损耗注入、压缩恢复、后台运行的 `weft_*` 工具、`grill_ask` 卡片、斜杠命令与状态栏 |
| `tests/` | 走真实入口的端到端测试，只把模型 CLI 换成 `fake_cli.py` |

## 工作闭环

```text
grill      查清事实 → 逐轮编号提问、各附推荐 → ADR / TODO / 交 lead
lead       读目标和实况 → 自做或写 brief 派单 → 核实 → 需要时独立审查 → 把结果和逐条审查处理一起交用户
finishing  写归档(学到的记成候选)→ 更新 TODO → 交棒
cleaning   (按需)取舍多个会话的候选 → 技能、约定与 TODO → 全仓巡检 → 旧临时文件
holistic   (按需)通读 architecture、ADR 与关键代码 → 整体方案 → 确认后执行
```

和用户对话的主 agent 是负责人；worker 和审查员由 `weft` 外呼，看不到主会话，只拿到纪律、开场白和 brief。

## 一次运行

`weft run`、`review`、`ask` 共用同一条路径和 `.workflow/scratchpad/runs/<run>/` 目录：

1. 写下完整提示词，在 `run.json` 记进程号和模型，再启动后端 CLI，原始输出实时进日志。
2. 从事件流取最终回复(codex 从它写的末条消息文件取)，存成 `worker.md`、`review.md` 或 `ask.md`；`--resume` 从旧日志取会话 ID，所以超时或中途停掉的也能续接。
3. `run` 在施工前后对比负责人文件的内容哈希(`dispatch.py` 的 `PROTECTED`)，变了就在输出里列出；直接读文件系统，被 git 忽略的文件也看得到。
4. `run --review` 接着跑 `WF_TEST_CMD` 并审查；worker 失败就停在施工。
5. 输出只有 run 目录名、各外呼的完整回复，以及越界、测试结果和失败原因。外呼失败退出码为 2。

运行状态不另存：进程还在就是运行中，不在了就看回复有没有写出来；最近的动作由 `weft log` 从日志现算。

## 安装与注入

`weft init` 做四件事，重跑即升级，不带选项时沿用已装的模式和后端(首次默认只装 Claude Code)：

- 整个覆盖 `.workflow/kit/`；`workflow.env` 和 `AGENTS.md` 只在缺少时新建。
- 按所选后端，在 `.claude/skills`(Claude Code)、`.agents/skills`(Codex)里给 kit 技能和项目技能各建一条相对软链，其他条目不动。
- 在 `.claude/settings.local.json`、`.codex/hooks.json` 登记两条 `weft hook`；配置文件已被 git 跟踪时跳过并提示。Cursor 不登记，靠 `AGENTS.md` 开头那句话读纪律。Pi 宿主用同仓 Pi Package（`pi install`）动态发现 `.workflow/kit/skills` 与 `.workflow/skills` 并注入上下文，`weft init --backends pi` 不建技能软链和 hook。
- 把忽略规则写进 `.git/info/exclude`；track 与 no-track 只差忽略的范围。

会话开始、恢复和压缩后，hook 注入会话 UUID、会话目录、纪律全文，以及已有工作笔记的路径；每轮提问注入 `WF_REMINDER`。

`weft add` 把可选工具装到整台机器，并把工具自带的技能链接给 Claude Code 和 Codex，不进项目。
