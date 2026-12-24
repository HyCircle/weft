# weft

[English](README.en.md) | 中文

一套可以装进任何 git 项目的**半自动多 agent 开发工作流**。由你正在对话的主 agent（Claude Code、Codex 或 Cursor）当"负责人"，按需把施工派给便宜的外部模型，再交给另一家模型独立审查。长期设计记成 ADR，每次会话由亲历者写成归档，同类任务的经验沉淀成项目技能。

这个仓库是这套机制的**唯一源头**，以命令行工具 `weft` 的形式安装，再用 `weft init` 装进要开发的项目。

---

## 它解决什么问题

- **贵模型的时间花在判断上**：主 agent 负责理解目标、拆解问题、裁决结果；写代码、跑实验可以派给便宜模型。
- **不让同一个模型给自己打分**：审查默认交给和执行者不同家族的模型，比如 Grok 写、GPT 审。
- **上下文按需读取**：根指令 `AGENTS.md` 只是一张路由表，写明什么情况读什么文档，agent 不预读整套文档。纪律、本会话 UUID 和工作笔记的位置由 hook 在会话开始、压缩后自动注入，不靠 agent 记得去读。
- **设计保持全局自洽**：ADR 每个主题一份，记录当前设计，是可以修改的慢层；项目变复杂时用 `/holistic` 整体审查、合并和删减。
- **交出去之前先过另一家模型**：会改变行为的改动、实验结论、做错了代价高的方案和要定稿的文档，交给你之前由负责人用 `weft review` 独立审一次，逐条结算后和结果一起给你。你不用自己记得去请审查。
- **经验有去处**：会话里学到的东西按性质归位——同类任务的做法进项目技能，本项目的协作要求进 `AGENTS.md`，跨项目的个人偏好进各 agent 的用户级偏好文件，项目事实进项目文档；项目知识都放在仓内，所有 agent 都读得到。

## 核心概念

### 五个角色（以 skill 形式提供，在主 agent 里用斜杠命令调用）

| 命令 | 角色 | 做什么 |
|---|---|---|
| `/grill` | 问清楚再定 | 凡是要你拍板的事（系统设计、方案取舍、文档结构）：先记下你的意图和原话，自己查清能查的事实，再每轮把待定问题编号列出、各附推荐答案，你答「同意」就采纳；没有待定问题后落到 ADR、TODO 或派单。不写代码。 |
| `/planner` | 负责人 | 对任务结果负责：读现状，判断不确定性、风险和委派是否划算，然后自己做或写短 brief 派出去，最后核实结果、裁决是否完成；边做边维护工作笔记，交出改动或结论前用 `weft review` 独立审一次。 |
| `/finishing` | 收尾 | 本轮亲历者写一份会话归档（用户原话、决定与依据、已验证与未验证的结论、未完成项、学到的东西该进哪里），按格式更新 TODO，回复交棒和开场提示词，并提醒还有几份归档没清理。不改技能、约定等慢层文档。 |
| `/cleaning` | 清理 | 按需运行（攒到 10 份左右归档，或文档明显过时时）：把多个会话的候选放在一起取舍，以改写和合并为主更新项目技能、协作约定；核对近期改动有没有落地，逐条整理 TODO，在项目可写范围内全仓巡检，清掉占地方的旧 scratch（归档、笔记等文字材料全部保留）；有依据的直接改，判断项出一份清单，你确认后执行。 |
| `/holistic` | 整体审 | 项目变复杂或一个大阶段结束时用强模型执行：通读 architecture、全部 ADR 和关键代码，找跨 ADR 的冲突、重叠、接缝问题和多余复杂度，给出合并、删除、简化的整体方案，你确认后执行。 |

另外两类角色由 `weft` 外呼，你不直接和它们对话：

- **worker**：外部 CLI（`cursor-agent`、`codex`、`claude`、`pi` 或 `agy`）里的模型，按 brief 在当前工作树改代码，不 commit，最终回复就是报告。
- **reviewer**：只读的外部模型，按 brief 审查改动、现有代码、方案、结论或文档，判断能不能放心用于 brief 说的用途，并列出问题。

### 文档各有其家

| 位置（安装后） | 放什么 | 是否进 git |
|---|---|---|
| `AGENTS.md`（仓根） | 项目工具约定、协作约定、文档路由（什么情况读什么）与项目技能清单，三种 harness 共用的根指令 | track 模式下进 |
| `.workflow/kit/discipline.md` | 六条常驻纪律（少即是多、别打补丁叠补丁、别乱加兜底……），会话开始时由 hook 注入 | 否（机制副本） |
| `.workflow/kit/adr.md` | ADR 的判断标准、格式与写法 | 否（机制副本） |
| `.workflow/decisions/NNNN-slug.md` | ADR：当前设计，每个主题一份；设计变了直接改正文，整体变了整篇重写 | track 模式下进 |
| `.workflow/architecture.md` | 系统现状的全局图；和 ADR 冲突时以 ADR 为准 | track 模式下进 |
| `.workflow/TODO.md` | 下一步、等别人的事和已知问题；每条最多两行，不写进展，做完即删 | track 模式下进 |
| `.workflow/skills/<名>/` | 项目技能：按任务类型的步骤、坑、验证清单；`weft init` 链进各 agent 的技能入口，清单列在 `AGENTS.md` | track 模式下进 |
| `.workflow/scratchpad/` | 会话目录（`<会话 UUID>/`，放工作笔记和 brief）、run 产物等临时文件 | 否 |
| `.workflow/scratchpad/_archive/` | finishing 写的会话归档，本机长期保留，清理不删 | 否 |

---

## 前置依赖

| 依赖 | 用途 |
|---|---|
| Linux、macOS 或 Windows；git | 运行环境；Windows 另见下文 |
| [uv](https://docs.astral.sh/uv/)（或 pipx）、Python 3.10+ | 安装 `weft` |
| 至少一个主 agent：Claude Code / Codex / Cursor | 运行 `/grill` `/planner` 等 skill |
| 派单 CLI：`cursor-agent`、`codex`、`claude`、`pi`、`agy` 任选，需已登录 | 外呼 worker 与 reviewer |

> 不派单、不做审查时，可以不装派单 CLI。

**原生 Windows**：

- 先打开系统设置里的「开发者模式」，否则建不了技能软链；git 用 Git for Windows，Claude Code 靠它带的 bash 执行 hook。
- 外呼实测过 `claude`、`codex`、`agy`；`pi` 只用假 CLI 测过，`cursor-agent` 不支持。默认施工模型是 cursor，要在 `workflow.env` 里换掉。
- 一个项目目录只归 Windows 或 WSL 一边用，两边都要就各克隆一份：hook 里写的是本机路径，会互相覆盖。
- 由 Claude Code 或 Codex 停掉后台的 `weft`，外呼会一起结束；自己手动停时用 `taskkill /T`，只结束 `weft.exe` 的话外呼的模型会继续跑。

---

## 快速上手

### 1. 安装 `weft` 并装进项目

```bash
uv tool install git+<本仓地址>        # 全局装上 weft 命令；升级用 uv tool upgrade weft
cd /path/to/your-project
weft init                               # 默认 track 模式、只建 Claude Code 入口
```

常用选项：

```bash
weft init --backends cc,codex           # 同时给 Claude Code 和 Codex 建入口
weft init --no-track                    # 工作流文件完全不进版本库
```

`weft init` 还会给所选后端登记两条 hook（Claude Code 写进 `.claude/settings.local.json`，Codex 写进 `.codex/hooks.json`）：会话开始、恢复、压缩后注入 discipline、本会话 UUID 和工作笔记的位置（不贴笔记全文）；每轮提问时注入 `workflow.env` 里的一行提醒 `WF_REMINDER`。Codex 首次使用前要在 `/hooks` 里审阅并信任它们，项目也须是受信任项目。Codex 0.176 起默认只把技能名给模型，不给简介；要让它自己判断何时用技能，在 `~/.codex/config.toml` 的 `[features]` 下加 `omit_skill_descriptions = false`。

重跑 `weft init` 就是升级，不带选项时沿用已装的模式和后端：覆盖 `.workflow/kit/`、更新技能链接和 hook 条目；ADR、architecture、TODO、项目技能、`workflow.env` 和已有的 `AGENTS.md` 都不动。

从 0.6 及更早升级：包名和命令名由 `ai-workflow`、`wf` 改为 `weft`。装好新版后在每个项目重跑一次 `weft init`，把 hook 换到新命令，再用 `uv tool uninstall ai-workflow` 卸掉旧版；`AGENTS.md` 里写到的 `wf` 命令自己改。`WF_` 开头的配置名不变。

从 0.3 升级：还有，模型改为两档，自己删掉 `workflow.env` 里的 `WF_REVIEW_MODEL_STRONG`，把 `AGENTS.md`「项目工具约定」里的模型分档改成 `worker` / `review` 两档（删掉 `strong` 那行即可）；旧手册 `.workflow/patterns/` 由下一次 `/cleaning` 提议迁成项目技能。

**可选工具**：各在自己的仓里，也能脱离本工作流单独使用。每台机器装一次，不用逐个项目装：

```bash
weft add                                # 列出可选工具
weft add doc-review                     # 装命令，并把技能链接给 Claude Code 和 Codex；重跑即更新
```

### 2. 填本机配置

`weft init` 首次运行会生成 `.workflow/workflow.env`，按项目编辑：

```bash
WF_TEST_CMD="uv run pytest"                      # weft run --review 怎么跑测试，比如 "npm test"、"go test ./..."

# 派单模型，写法为「后端/模型」，后端 cursor | codex | claude | pi | agy，省略前缀时默认 cursor
WF_WORKER_MODEL="cursor/grok-4.7-high"           # 施工
WF_REVIEW_MODEL="codex/gpt-6.2-sol"              # 独立审查：和 worker 不同家族
```

前缀指的是**用哪个 CLI 外呼**，和模型属于哪家无关。`pi` 的模型名自带供应商，如 `pi/deepseek/deepseek-flash`；`agy` 是 Antigravity CLI，如 `agy/gemini-helium-high`，可用的名字分别看 `pi --list-models` 和 `agy models`。审查模型要和 worker 属于不同的模型家族。`weft` 命令里可以用 `worker`、`review` 指代这两档。

### 3. 补项目信息

- 在 `AGENTS.md` 的「项目工具约定」里写清本项目技术栈。
- 按需新建 `.workflow/architecture.md` 和 `.workflow/TODO.md`。
- 长会话里容易被忘掉的一两条要求（如交流语言），写进 `workflow.env` 的 `WF_REMINDER`，每轮提问时注入。
- **Claude Code 用户**：项目里没有 `CLAUDE.md` 时，Claude Code 直接读仓根 `AGENTS.md`；有 `CLAUDE.md` 时在里面写一行 `@AGENTS.md`。
- **跨项目的个人偏好**（交流语言、汇报格式）写进各 agent 的用户级文件：Codex 是 `~/.codex/AGENTS.md`，Claude Code 是 `~/.claude/CLAUDE.md`。它们在你的用户目录下，不在项目里。

### 4. 跑第一轮

```text
/grill 我们的缓存层该用什么方案？       # 要拍板的事：问清楚再定，产出 ADR
/planner 按 ADR-0001 实现缓存层          # 落地：planner 自己做或派单
/finishing                               # 收尾：写归档、更新 TODO、交棒
```

下次会话把交棒里的「下 session 开场提示词」贴进去，继续干活。收尾时会提醒还有几份归档没清理，满 10 份左右跑一次 `/cleaning`；项目变复杂时用强模型跑 `/holistic`。

---

## 一轮工作是怎么转的

```text
grill      记下意图 → 查清事实 → 逐轮编号提问、各附推荐 → 没有待定问题
           → 写或并入 ADR（定稿前独立审查）/ 进 TODO / 交 planner
planner    读目标和现状 → 分诊 → 自己做 或 写 brief 派单（边做边记工作笔记）
           → 读结果、核实关键调用链 → 裁决 → 按需返工
           → 交出改动或结论前 weft review → 结算表和结果一起交用户
worker     在 brief 目标和边界内实现，回报结果、偏离和矛盾
reviewer   只读审查 brief 指定的对象，输出问题清单
finishing  写归档（学到的东西记成候选）→ 按格式更新 TODO → 交棒
cleaning   （按需）多个会话的候选一起取舍 → 知识层与 TODO → 全仓巡检 → 清旧 scratch
           → 直接修机械项、判断项出确认清单
holistic   （按需）通读全局 → 找跨 ADR 问题 → 整体方案 → 用户确认后执行
```

不是每项任务都要走完整流程。简单的局部修改，planner 直接自己改；要你拍板的事才需要 `/grill`；独立审查默认一轮，改完由负责人自己核对，改动变大时先问你再复审；纯措辞和格式的改动不审。同一个问题修两轮还没好，agent 会停下向你说明，不接着修第三轮。

### planner 派单：写一份 brief

brief 放在会话目录 `.workflow/scratchpad/<会话 UUID>/WO-current.md`，模板见 `.workflow/kit/skills/planner/WO-TEMPLATE.md`：

```markdown
# 给缓存层加 TTL

目标：缓存条目在写入 10 分钟后自动过期，读到过期条目时回源；网页每次打开都会读缓存

依据与边界：ADR-0003；只改 src/cache/，不动公共接口

交付与证据：单测覆盖过期与回源；一次真实调用的日志片段
```

### `weft` 命令

```bash
weft run <brief>                      # worker 施工，结果交回 planner 判断
weft run <brief> --review             # 施工 + 测试 + 独立审查
weft run --resume <run 目录> <说明>   # 接着那次的 worker 会话返工，或做完超时的活
weft review <brief>                   # 独立审查 brief 指定的对象：改动、现有代码、方案、实验结论、文档
                                      # 没指定就审工作树相对 HEAD 的全部改动；不跑测试
weft review --resume <run 目录> <说明> # 复审：同一个审查员只核对上一轮的问题
weft ask <提示词文件>                 # 审查以外的提问，只读；也可以 --resume 追问
weft log <run 目录名>                 # 怀疑卡住时查一次：在运行还是已停掉、最近的动静和 10 个动作
weft init [--track|--no-track] [--backends cc,codex,cursor]
weft add [名字] [--from 地址]           # 装可选工具，不带名字时列出
weft hook session-start|prompt        # 供 agent 的 hook 调用，平时不用手动跑
```

`run` / `review` / `ask` 只输出 run 目录名和各外呼的完整回复；失败或超时时加上原因和最后几个动作，worker 改了负责人的文件时列出来。

三者都可以用 `--model 后端/模型` 临时换模型，单次外呼最长 1 小时。worker 与 reviewer 的提示词开头都附上 discipline。reviewer 判断审查对象能不能放心用于 brief 说的用途，只报同时满足三条的问题：属于审查对象本身、正常使用中会碰到、说得出错误结果。极少见的边缘情形不算，除非一旦发生就无法挽回；多余的机制和更简单的做法放在末尾，每条一句。所以 brief 要写用途和使用场景。

`--resume` 用后端自己的会话续接，不用重新交代背景；模型和会话 ID 取自那次 run 目录，中途停掉的也能续接。

每次 `run` / `review` / `ask` 在 `.workflow/scratchpad/runs/<时间戳>-<随机后缀>/` 下留档：

| 文件 | 内容 |
|---|---|
| `worker.md` | worker 报告（自述，需要 planner 核实） |
| `review.md`、`ask.md` | 审查单、提问的回复 |
| `test.log` | 测试输出（`run --review` 时） |
| `run.json` | `weft` 的进程号和各外呼用的模型，供 `--resume` 和 `weft log` 使用 |
| `*-prompt.md`、`*.log` | 实际发出的提示词（含 brief）与原始输出流（可 `tail -f`） |

命令退出码：0 表示各外呼正常结束（不代表通过），2 表示有外呼失败。是否放行由 planner 判断：测试全绿只能说明跑过的断言成立。

**越界检查**：worker 施工前后对比负责人著作的文件（`.workflow/decisions/`、`architecture.md`、`.workflow/skills/`、`AGENTS.md`），worker 动过的会列在输出里。派单前已有的改动不算。

**只读**：cursor 用它的只读模式；claude、pi 和 agy 禁用编辑类工具，命令行仍可用；codex 靠提示词约束。都不启用沙箱。

### 会话收尾与归档

`/finishing` 由本轮的主 agent 直接写归档：`.workflow/scratchpad/_archive/NN-YYYYMMDD-<slug>.md`，首行记录后端、会话 UUID、分支与 HEAD。写的人就是做事的人，看过工具输出和中途的失败，不需要事后再从日志提取和压缩。用户的约束、纠正和拍板按原句引用；结论分开写已验证和未验证。

接着上次的工作时，下一个会话从读那份归档开始；其余归档平时不读，需要追溯时再看；`/cleaning` 处理过的移进 `_archive/old/`，内容不变。下次做同类任务会用到的经验，放进项目技能。归档在本机长期保留、`/cleaning` 不删，但被 git 忽略，**不等于备份**。

---

## 安装后的项目布局

```text
your-project/
├── AGENTS.md                    # 根指令：工具约定 + 文档路由
├── .workflow/
│   ├── kit/                     # 机制副本（每次 weft init 整体覆盖）
│   │   ├── discipline.md  adr.md
│   │   ├── skills/{grill,planner,finishing,cleaning,holistic}/
│   │   └── workflow.env.example
│   ├── decisions/                   # ADR，按 adr.md 著作时创建
│   ├── architecture.md  TODO.md     # 自己建
│   ├── skills/<名>/SKILL.md         # 项目技能，cleaning 经你同意后创建
│   ├── workflow.env                 # 本机配置（含每轮提醒 WF_REMINDER）
│   └── scratchpad/                  # 临时产物（含 <会话 UUID>/、runs/、_archive/）
├── .claude/skills/<技能> → ../../.workflow/{kit/skills,skills}/<技能>   # --backends cc
├── .claude/settings.local.json      # hook 条目                         # --backends cc
├── .agents/skills/<技能> → ../../.workflow/{kit/skills,skills}/<技能>   # --backends codex
└── .codex/hooks.json                # hook 条目                         # --backends codex
```

### track 和 no-track

两种模式的物理布局完全相同，区别只在写进 `.git/info/exclude` 的内容。不会动你已提交的 `.gitignore`。

| 模式 | 本地忽略 | 进 git |
|---|---|---|
| track（默认） | `.workflow/kit/`、`workflow.env`、`scratchpad/`、后端入口目录、`.codex/hooks.json` | `AGENTS.md`、`decisions/`、`architecture.md`、`TODO.md`、`.workflow/skills/` |
| `--no-track` | 整个 `.workflow/`、`AGENTS.md`、后端入口目录、`.codex/hooks.json` | 无 |

no-track 模式下 ADR 只存在本机，丢了就没了。换模式时带 `--track` 或 `--no-track` 重跑 `weft init`，exclude 块每次都会重写。

### 后端入口 `--backends`

| 值 | 建什么 |
|---|---|
| `cc`（默认） | `.claude/skills/` 下每个技能一条软链；hook 写进 `.claude/settings.local.json` |
| `codex` | `.agents/skills/` 下每个技能一条软链；hook 写进 `.codex/hooks.json` |
| `cursor` | Cursor 能读 `.claude`/`.agents`，不单独建入口；只选 cursor 时借用 `.claude/skills` |

技能真源有两处：kit 的 `.workflow/kit/skills` 和项目的 `.workflow/skills`。入口目录归项目所有，两处的每个技能在里面各有一条相对软链；也可以直接把别的技能放进入口目录。重跑 `weft init` 只管指向这两处的软链：补上新技能、删掉源头已没有的，其余条目不动；同名时保留已有的并提示。hook 配置文件里的其他条目原样保留、位置不变，只原位替换 `weft hook` 的条目；配置文件已被 git 跟踪（团队共享）时不写入，只提示你在本机手动添加。已装的后端记在 exclude 块里，重跑时沿用。

没有卸载命令。手动卸载：删 `.workflow/kit/`（或整个 `.workflow/`）、`.claude/skills`、`.agents/skills` 里指向 `.workflow` 的软链，删掉 hook 配置里的 `weft hook` 条目，再删掉 `.git/info/exclude` 里 `ai-workflow BEGIN` 到 `END` 之间的内容。

---

## 本仓结构（维护者）

```text
weft/
├── pyproject.toml    # 包定义，命令入口 weft
├── weft/             # 命令行工具
│   ├── cli.py        # 命令入口与配置读取
│   ├── agent.py      # 外呼原语：五个后端、超时杀进程树、提取最终回复
│   ├── dispatch.py   # run / review / ask / log：施工、越界检查、测试、审查、提问、查进度
│   ├── install.py    # init：投影 kit、技能链接、hook 登记、忽略规则
│   ├── tools.py      # add：可选工具的目录与安装
│   ├── hook.py       # hook：会话开始与每轮提问时注入上下文
│   ├── kit/          # 机制本体，weft init 整包复制成目标项目的 .workflow/kit/
│   │   ├── discipline.md  adr.md
│   │   ├── skills/   # grill / planner / finishing / cleaning / holistic（含 brief 模板，worker 与审查员的开场白和续接说明）
│   │   └── workflow.env.example
│   └── seed/         # 首次安装时放进目标项目：AGENTS.md
├── tests/            # 用假 CLI 替代模型的端到端测试
└── docs/             # 只给维护者看，不会装进目标项目
    ├── design.md             # 设计蓝图与取舍
    ├── failure-modes.md      # 已知失效模式（改机制前必读）
    ├── MAINTAINERS.md        # 维护流程
    └── history/              # 已实施提案的证据与推理，不是现行规范
```

### 修改机制

1. 只改本仓，不要在目标项目的 `.workflow/kit/` 副本上改。
2. 改 `weft/` 的代码之前，先读 `docs/failure-modes.md`。
3. 提交前跑测试：`uv run --group dev pytest tests -q`。
4. 本机更新：`uv tool install --reinstall .`，再在目标项目里重跑 `weft init`。
