# failure-modes —— 机制已知失效模式(留作纪律)

> **这是什么**:本机制历次翻车的蒸馏登记册。每条 = 症状 → 根因 → 现行规则(+ 在哪强制)。
> 改 `weft/` 代码前先扫一遍:别把已经填过的坑重新踩一遍。
>
> **面向谁**:维护者。**不投影进消费项目** —— 消费者面向的常驻纪律是 `discipline.md`,那份不带这里的维护教训。
>
> **和纪律⑥(刻疤清理)的关系**:纪律⑥ 禁的是**代码/文档里的疤痕注释**。一份专门的复盘登记册是前瞻规则,
> 写这里、别写进代码。原始证据见 `docs/history/`。

---

## FM-1 · 越界检查依赖 git 看改动 —— no-track 模式下看不见

- **症状**:用 git 列改动文件时,no-track 模式下 `.workflow/` 与 `AGENTS.md` 被 git 忽略,worker 改了 ADR 也检测不到;从 `git status` 文本截取路径还会解析错改名与特殊文件名。
- **规则**:受保护路径直接读文件系统,对其下全部文件算内容哈希,前后对比,不经 git。
- **在哪强制**:`weft/dispatch.py` 的 `_protected_state`;`tests/test_weft.py` 覆盖 git 忽略与带空格文件名。

## FM-2 · 越界检查把派单前已有的改动算到 worker 头上

- **症状**:负责人刚写完 ADR 未提交就派单,越界检查按「当前工作树相对 HEAD」判定,把负责人自己的改动报成 worker 越界。
- **规则**:越界 = worker 前后受保护文件内容的变化,派单前已有的改动不计入。
- **在哪强制**:`weft/dispatch.py` 的 `Run.work`;`tests/test_weft.py` 的派单前改动用例。

## FM-3 · 独立台账文件(dispositions.md / handoff.md)是多余机制

- **症状**:为「裁决记录」「交棒」各建一个 md 台账,与 git 和会话归档双重记账、易漂移。
- **规则**:**裁决/驳回的理由随 commit message 落库**;**交棒在 finishing 的回复与会话归档里**。不建独立台账。
- **在哪强制**:`docs/design.md` 的文档职责、`planner/SKILL.md`、`finishing/SKILL.md`。

## FM-4 · worker 自述与机器检查混为一谈

- **症状**:worker 报告里带自测结果,与 `weft` 亲跑的测试重复、且可被 worker 粉饰。
- **规则**:测试由 `weft` 亲跑并单独报告;worker 报告给出结果与证据、重要偏离、矛盾与待定,作为待核实证据回传。只施工的 run 不输出测试结果。
- **在哪强制**:`planner/worker-preamble.md`、`weft/dispatch.py` 的 `Run`。

## FM-5 · 测试全文灌进输出 —— 淹没信号

- **规则**:输出只给通过与否;失败时附输出最后 30 行,全文留 `test.log`。
- **在哪强制**:`weft/dispatch.py` 的 `Run.test`。

## FM-6 · 非 git 环境静默兜底 —— 定位漂到错仓

- **症状**:仓根在非 git 目录下静默回退到当前目录或脚本所在目录,错误延后爆发。
- **规则**:**非 git 直接报错退出**;仓根一律取 git toplevel,不用 `__file__` 相对定位(包装在 uv 工具目录里,与项目无关)。
- **在哪强制**:`weft/cli.py` 的 `_root`。

## FM-7 · 同一秒内两次运行的产物目录撞车

- **症状**:运行目录只按秒级时间戳命名,负责人并行启动两个审查时第二个报错退出。
- **规则**:运行目录用时间戳前缀加随机后缀,由 `tempfile.mkdtemp` 保证唯一。
- **在哪强制**:`weft/dispatch.py` 的 `Run.__init__`;`tests/test_weft.py` 连续两次运行用例。

## FM-8 · 配置值的引号被多剥一层

- **症状**:`WF_TEST_CMD='Rscript -e "f()"'` 这类外层单引号、内层双引号的值,按「两端所有引号字符」剥掉后变成 `Rscript -e "f()`,测试命令跑不起来;agent 只好把命令改写成转义形式绕开。
- **规则**:值以引号开头时,取到同种闭合引号为止,引号内原样保留(含另一种引号与 `#`),闭合引号之后是注释;不带引号的值,行尾 ` #` 之后是注释。
- **在哪强制**:`weft/cli.py` 的 `_config`;`tests/test_weft.py` 的引号用例。

## FM-9 · 重跑 weft init 不带选项,把已装的模式和后端改回默认

- **症状**:no-track 仓裸跑 `weft init`,忽略块改成 track,`.workflow/` 和 `AGENTS.md` 出现在团队仓的待提交范围;装过 codex 的仓裸跑后 `.codex/hooks.json` 不再被忽略,`.agents/skills` 也不再更新。
- **规则**:不带 `--track`/`--no-track`、`--backends` 时沿用已装的状态:模式看忽略块里有没有整个 `/.workflow/`,后端看忽略块里 `# backends:` 那一行(旧版的块按其中的入口目录推断),没装过才用默认。
- **在哪强制**:`weft/install.py` 的 `installed_track`、`installed_backends`;`tests/test_weft.py` 的裸跑用例。

## FM-10 · 重写 hook 配置让 Codex 失去信任,或把本机路径写进团队仓

- **症状**:重跑时把 weft 的 hook 条目删掉再追加到末尾,排在后面的其他 hook 位置前移;Codex 按位置记录信任,它们变成未信任。团队已跟踪 `.codex/hooks.json` 时,写进去的本机 `weft` 绝对路径出现在待提交改动里,exclude 对已跟踪文件无效。
- **规则**:原位替换 weft 自己的条目,其他条目位置不动;配置文件已被 git 跟踪时不写,只提示手动添加。
- **在哪强制**:`weft/install.py` 的 `_hooks`;`tests/test_weft.py` 的 hook 登记用例。

## FM-11 · 代码/文档里的「疤痕叙述」(纪律⑥)

- **症状**:注释写成「不再手搓 X——那套有 Y 竞态」这类记录旧伤的负面叙述,或情绪化旁注。
- **规则**:删疤痕注释,改**正面陈述当前契约**。历史教训写进**本文件**,不写进代码。
- **在哪强制**:新代码 review 时照此把关。

## FM-12 · 外呼的模型收到给负责人的 hook 注入

- **症状**:消费仓登记了 hook 后,`weft` 外呼的 codex、claude 也触发它,审查员被告知「你的会话目录和工作笔记在这里」,discipline 重复一遍。
- **规则**:外呼进程带 `WF_CHILD`,`weft hook` 看到就不输出。
- **在哪强制**:`weft/agent.py` 的 `call`、`weft/hook.py` 的 `run`;`tests/test_weft.py` 的 hook 用例。

## FM-13 · 超时后外呼启动的命令还在跑

- **症状**:`weft` 报超时,外呼执行的长命令仍在同一个工作树里运行。agy 上偶发(约二十次里两次),多数时候它退出前自己清理了。
- **根因**:有的 CLI(实测 agy)让执行的命令另起会话,不在外呼的进程组里,只结束进程组管不到它,全靠 CLI 自己清理。agy 偶尔漏掉的内部原因未查明。
- **规则**:结束外呼前先按父子关系列出子孙,连同进程组一起结束。已脱离父子关系、又另起会话的后台任务仍管不到;Windows 上直接结束 `weft.exe` 时它没有机会清理,外呼会留下。
- **在哪强制**:`weft/agent.py` 的 `run_logged`、`_stop`,外呼和测试命令都走它;`tests/test_weft.py` 的超时与终止用例(假 CLI 的子进程另起会话)。

## FM-14 · 依赖系统默认编码,中文 Windows 上读写就崩

- **症状**:Windows 默认用本地编码(如 gbk),`weft init` 打印「✓」就退出;子进程的 UTF-8 输出解不出来,`stdout` 变成 `None`。
- **规则**:读写文件和子进程都写明 `encoding="utf-8"`;标准输入输出在命令入口统一设成 UTF-8。
- **在哪强制**:`weft/cli.py` 的 `entry`;`tests/test_weft.py` 用 gbk 环境跑真实入口,并把漏写编码的警告当错误。

## FM-15 · 命令名和系统自带的程序重名

- **症状**:命令原名 `wf`,在 Windows 的 PowerShell、cmd 和 `shutil.which` 里先找到的是防火墙控制台 `System32\WF.msc`。
- **规则**:命令名在 Linux、macOS、Windows 上都不与系统自带程序重名(Windows 要连同 `PATHEXT` 里的扩展名一起查)。

---

## 有意保留的能力

- cursor / codex / claude / pi / agy **五后端**:跨厂异构的第二双眼,也让 worker 可选各家模型。
- `.git/info/exclude` 的 `/.cursor/` `/.agents/` 忽略项。
