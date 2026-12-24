# MAINTAINERS —— 怎么改本仓(weft)

> 本仓 = 半自动多 agent 工作流的**机制单一事实源(SOT)**,以 Python 包 `weft` 分发,命令入口 `weft`。
> 机制文件在 `weft/kit/`,由 `weft init` 整包复制进消费仓 `.workflow/kit/`。**方向单一(本仓 → 项目)**,
> 不在项目里的副本上改再回抓。

## 冷启动读什么
`weft/kit/discipline.md`(六条纪律)→ `weft/seed/AGENTS.md`(文档路由)→ `README.md`(用法)→ `docs/design.md`(设计权威)→
`docs/failure-modes.md`(改 `weft/` 代码前必扫)。

## 文档职责(一类信息一个家)
- `weft/kit/discipline.md` —— 六条纪律 + 脊椎。投影进 `.workflow/kit/`,会话开始时由 hook 注入。
- `weft/kit/adr.md` —— ADR 判断标准与写法的唯一一处;grill、planner、holistic 引用它。
- `weft/seed/AGENTS.md` —— 消费仓根指令模板;**文档路由 + 路径简写真源**。`weft init` 首次放到仓根。
- `docs/design.md` —— 设计权威 / 蓝图(给人 / 维护者读)。**不投影进消费项目,agent 不引用**。
- `README.md` / `README.en.md` —— 给使用者看的:是什么、怎么装、怎么用,中英两份同步;仓库结构与维护流程不写在那里。
- `docs/failure-modes.md` —— 已知失效模式;改 `weft/` 代码前必扫。**维护者面向,不投影**。
- `docs/MAINTAINERS.md`(本文)—— 维护流程。

## 书写纪律(路径)
- **消费仓运行时文档**(skills、seed/AGENTS):正文用 **AGENTS 文档路由** 里的简写;命令示例写 `weft` 命令与全路径。
- **`weft/kit/` 投影纪律**:只引用安装后消费仓**真实存在**的路径(`.workflow/*`、`AGENTS.md` 等),不引用 `docs/`、`README.md` 等仅本仓有的文件。
- **文档不写具体消费仓名**。

## 写提示词(kit、seed 里给模型读的文字)
- **改法是替换,不是追加。** 发现模型做错时,先找是哪句话导致的,改掉或删掉它;多个问题出自同一处就只改那一处。只有没有任何一句话管到这件事时才加新句子。
- **一条规则只写一处。** 普适的进 discipline,某个角色的进它的技能,外呼角色的进它的开场白;别处需要时引用。两处说法不一致比少写一条更糟。
- **写目标、判断标准、何时停和输出格式,少写步骤。** 模型会自己安排步骤、自查和跑测试,反复提醒只会让它做过头。
- **「必须 / 禁止」只留给真正的底线**(授权、不可逆操作、只读);其余写成判断标准,让模型遇到没列出的情形也能推出做法。
- **不点名个例。** 句子对这一类情形都成立,不引用触发这次修改的项目、用例或事故。
- **假设读者已经很聪明**:通用常识不写,只写它不知道的(路径、命令、本工作流的约定、用户的取舍)。给便宜模型的 worker 可以具体一些。
- **技能描述只写做什么、什么时候用**,触发情形写具体;每次会话都会读到它,越短越好。
- 改完整篇重读一遍,找重复、矛盾和可删的句子;提交说明里写明删掉或合并了哪些要求。

## 改机制的门禁
1. 改 `weft/` 代码 → 提交前跑 `uv run --group dev pytest tests -q`,绿了再提交。测试用假 CLI(`tests/fake_cli.py`)替代各模型 CLI,其余走真实代码路径。动到进程、路径、编码或 hook 命令时,在 Windows 上也跑一遍:把受版本管理的文件拷到 `%TEMP%` 下的新目录,运行 `cmd.exe /c "uv run --group dev --with pytest-xdist pytest tests -n 6"`,约 80 秒;并行开太多,限时的测试会误报失败。一个人维护,不上 CI。
2. 改外呼、越界检查或仓根定位前,先读 `docs/failure-modes.md` 对应条目。
3. 新代码别写疤痕注释(纪律⑥):历史教训进 `docs/failure-modes.md`,代码里只留正面契约。
4. 改了外呼参数时,各后端用真实 CLI 跑一次最小 `weft ask`,确认最终回复能提取;动到会话的,再跑一次 `--resume`。

## 本机更新与投影
- 本机装当前工作树:`uv tool install --reinstall .`;从远端装:`uv tool install git+<仓地址>`。
- 消费项目里重跑 `weft init` 推新版本:覆盖 `.workflow/kit/`、更新技能链接与 hook 条目,设计资产与本机配置不动。Codex 的 hook 内容变了要在 `/hooks` 里重新信任。**不 symlink 单源**(避免所有消费仓被动跟版本)。
- `weft init` 不改项目的 `AGENTS.md`;`weft/seed/AGENTS.md` 的路由表变了,要逐个项目手工对齐。
- track / no-track:同一 `.workflow/` 布局,只差 `.git/info/exclude` 粒度(见 README)。

## 版本化
- 版本号在 `pyproject.toml`,`weft --version` 显示。改了会影响消费项目的行为时递增版本并打 tag;changelog = git 历史。

## roadmap
- 不接各家 SDK、不做 MCP 服务;保持「一个命令行工具 + Markdown」。标准库没有跨平台做法时用成熟的库,不为某个系统自己写一套(纪律③)。
