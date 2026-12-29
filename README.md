# weft

[English](README.en.md) | 中文

装进 git 项目的多 agent 开发工作流。和你对话的 agent（Claude Code 或 Codex）当负责人：它自己做，或把施工派给更便宜的模型；复杂或错了代价大的，交给你之前再请另一家的模型独立审一遍。要拍板的事由你定，其余它负责到底。

weft 是一个命令行工具加一组 Markdown 写的技能，没有后台服务。它通过各家的命令行工具调用模型，直接用你已有的登录和额度。技能和提示词都是中文写的。

## 它做什么

- **审查的不是写的那家**：复杂的任务，或者错了代价大、又不容易发现的，交给你之前先由另一家模型审一次，负责人逐条处理后连同结果一起给你。你也可以随时要求审。
- **贵的模型只做判断**：理解目标、拆解任务、核实结果留给主 agent；写代码、跑实验可以派出去。
- **决定和经验留在仓里**：设计决定写成 ADR（架构决策记录），常做的任务写成项目技能，每次会话留一份归档。换一个会话、换一家 agent 都接得上。
- **一套不长的纪律**：少即是多、修根因、不加静默兜底等六条，每次会话开始时自动注入。

## 安装

需要：

- Linux、macOS 或 Windows（Windows 先看[下面的说明](#windows)），git，[uv](https://docs.astral.sh/uv/)，Python 3.10+
- Claude Code、Codex 或 Pi，用来当主 agent；Cursor 也能用，但没有 hook
- 要派单或审查的话，装好并登录对应的命令行工具：`claude`、`codex`、`cursor-agent`、`pi`、`agy`（Antigravity CLI）

```bash
uv tool install git+https://github.com/HyCircle/weft
cd your-project
weft init                        # 只用 Claude Code
weft init --backends cc,codex    # Claude Code 和 Codex 都用
weft init --backends pi          # 只用 Pi（不建 .claude/.agents 软链与 hook）
```

用 Pi（`@earendil-works/pi-coding-agent` 1.11+）当主 agent 时，再装一次本仓的 Pi 原生包（全局装一次即可，只在受信任且初始化过 `.workflow/` 的仓库里激活）：

```bash
pi install git:github.com/HyCircle/weft
```

装好后在 Pi 里获得：自动发现技能、增量注入纪律与每轮 `WF_REMINDER`、压缩后提醒续读 `notes.md`、`/lead` `/grill` `/finishing` `/cleaning` `/holistic` 与 `/weft` 命令、在后台跑、完成后自动把结果交回对话的 `weft_run` / `weft_review` / `weft_ask` 工具（页脚看进度，`/weft stop` 停止；退出 Pi 或切换会话时会一并停掉），以及可以附评价的 `/grill` 选择卡片。升级用 `pi update`，卸载用 `pi remove git:github.com/HyCircle/weft`。

然后做三件事：

1. **选模型**：编辑 `.workflow/workflow.env`，按你装了哪些工具填，格式是「命令行工具/模型名」。斜杠前面只决定用哪个工具调用；两个模型本身要出自不同厂家。主 agent 自己写的东西也会送审，所以审查模型最好和它也不同家，相同时它会临时换一家。

   ```bash
   WF_TEST_CMD="uv run pytest"              # 项目怎么跑测试
   WF_WORKER_MODEL="cursor/grok-4.7-high"   # 施工
   WF_REVIEW_MODEL="codex/gpt-6.2-sol"      # 审查
   ```

2. **写项目约定**：在仓根的 `AGENTS.md` 里填技术栈和协作要求。项目或上级目录里有 `CLAUDE.md`、`CLAUDE.local.md`，或者 Claude Code 版本较旧时，它不会直接读 `AGENTS.md`，要在项目的 `CLAUDE.md` 里写一行 `@AGENTS.md`。
3. **用 Codex 的**：把项目设为受信任，再在 `/hooks` 里信任 weft 的两条 hook。想让它自己判断何时用技能，在 `~/.codex/config.toml` 的 `[features]` 下加 `omit_skill_descriptions = false`。

## 怎么用

技能在 Claude Code 里用 `/lead` 这样的斜杠命令调用，在 Codex 里写 `$lead`，或从 `/skills` 里选。平时只用前三个：

| 技能 | 什么时候用 |
|---|---|
| `/grill` | 有事要拍板：方案、取舍、设计。它先查清事实，再把问题编号列出、各附推荐，你答「同意」就行。不写代码 |
| `/lead` | 有事要做。它自己做或派出去，核实结果，该审的送审，最后带着结果来找你 |
| `/finishing` | 会话要结束。写归档、更新 TODO，给你下次的开场提示词 |
| `/cleaning` | 归档攒到 10 份左右，或文档过时了。整理文档和技能，清掉用完的会话目录和运行记录 |
| `/holistic` | 项目变复杂了。用强模型通读全部设计和关键代码，找能合并、删掉的 |

一轮通常是这样：

```text
/grill 缓存层用什么方案？          → 一起定下来，记成 ADR-0001
/lead 按 ADR-0001 实现缓存层    → 施工、测试，必要时独立审查，交给你决定是否提交
/finishing                        → 归档，拿到下次的开场提示词
```

小改动直接用 `/lead`，或者照常对话。agent 只在你同意后提交；同一个问题修了两轮还没好，它会停下来说明，不会一直改下去。

## 命令

派单和审查平时由主 agent 调用，你也可以自己跑：

```bash
weft run <brief>                  # 派 worker 施工
weft run <brief> --review         # 施工、跑测试、独立审查
weft review <brief>               # 只审查：brief 说审什么就审什么，没说就审未提交的改动
weft ask <文件>                   # 其他提问，只读
weft log <run>                    # 看一次运行进行到哪
weft init                         # 安装或升级到当前项目
```

- **brief** 是一个说明文件：目标、依据与边界、要什么证据。写清「谁在什么情况下用」，审查员据此判断哪些问题值得报。[模板](weft/kit/skills/lead/WO-TEMPLATE.md)
- **接着上次的会话**返工、复审或追问：`weft review --resume <run> <说明文件>`，`run`、`ask` 同理。中途停掉的也行，沿用上次的模型。
- **临时换模型**：`--model 工具/模型`。
- **时限**：一次外呼最长 1 小时，测试最长 10 分钟，到时连子进程一起结束。
- **退出码**：0 只表示外呼正常结束，测试失败或审查发现问题时也是 0，要看输出；2 是有外呼失败。施工失败时不再测试和审查。
- **记录**：每次运行的提示词、原始输出和回复都在 `.workflow/scratchpad/runs/<run>/`。

**外呼没有沙箱。** worker 和审查员以你的权限在当前工作树里运行，能执行命令。审查和提问的「只读」靠各家工具自己的限制：claude、pi、agy 禁用编辑工具，cursor 用只读模式（跑不了 `git diff`，不太适合当审查员），codex 只靠提示词。worker 不提交代码；它改了 ADR、`AGENTS.md` 这类该由负责人写的文件时，输出里会列出来。

## 文件放在哪

| 位置 | 内容 | 进 git |
|---|---|---|
| `AGENTS.md` | 项目约定，以及什么情况读什么文档 | 是 |
| `.workflow/decisions/` | ADR：当前的设计决定和理由 | 是 |
| `.workflow/architecture.md` | 系统全局图 | 是 |
| `.workflow/skills/` | 项目自己的技能 | 是 |
| `.workflow/TODO.md` | 下一步和已知问题 | 否 |
| `.workflow/workflow.env` | 本机配置 | 否 |
| `.workflow/scratchpad/` | 会话笔记、运行记录；`_archive/` 里是会话归档 | 否 |
| `.workflow/kit/` | weft 自带的技能和纪律，升级时整个覆盖，不要在这里改 | 否 |

`weft init` 还会在 `.claude/`、`.agents/` 里建技能软链，并登记两条 hook：会话开始时注入纪律和会话目录；每轮提问时注入 `workflow.env` 里的 `WF_REMINDER`，适合放「用中文交流」这类长会话里容易忘的要求。

不想让这些文件进版本库，用 `weft init --no-track`：忽略规则写在 `.git/info/exclude`，不动你的 `.gitignore`。这时 ADR 和 `AGENTS.md` 只在你的机器上；已经提交过的文件不受影响，仍由 git 跟踪。归档和 TODO 在两种模式下都不进 git，需要的话自己备份。

## 可选工具

`weft add` 列出可选工具，`weft add doc-review` 安装 [doc-review](https://github.com/HyCircle/doc-review)，在网页上审文档、逐条评论。

## Windows

- 在系统设置里打开「开发者模式」，否则建不了软链。
- git 用 Git for Windows，Claude Code 靠它自带的 bash 执行 hook。
- 外呼用 `claude`、`codex`、`agy` 或 `pi`，都用真实程序测过，其中 `pi` 只测过 `weft ask`。`cursor-agent` 不支持；默认的施工模型是 cursor，记得换掉。
- 同一个项目目录不要在 Windows 和 WSL 里混用，各克隆一份。
- 手动停止运行中的 weft 用 `taskkill /T /F /PID <进程号>`。只结束 `weft.exe`，它调用的模型还会继续跑。

## 升级与卸载

```bash
uv tool upgrade weft      # 然后在每个项目里重跑 weft init
```

`weft init` 沿用上次的选项，只更新 `.workflow/kit/`、软链和 hook，不动你写的文件。Codex 可能要重新信任 hook。hook 配置文件如果已提交进 git，`weft init` 不会改它，会把要手动加的命令打印出来。

**从项目里卸载**：没有专门的命令。删掉 `.workflow/kit/`、`.claude/skills` 和 `.agents/skills` 里指向 `.workflow` 的软链、`.claude/settings.local.json` 和 `.codex/hooks.json` 里的 `weft hook` 条目，以及 `.git/info/exclude` 里 `ai-workflow BEGIN` 到 `END` 的部分。`.workflow/` 里其余的是你的 ADR、TODO、项目技能和归档，不要了再删。

## 参与开发

本仓用 weft 管理自己：系统现状见 [architecture.md](.workflow/architecture.md)，为什么这样设计见 [ADR](.workflow/decisions/)，怎么改见 [change-weft 技能](.workflow/skills/change-weft/SKILL.md)。跑测试：`uv run --group dev pytest tests -q`。

## 许可证

[MIT](LICENSE)
