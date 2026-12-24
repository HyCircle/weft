# TODO

## 下一步
- [ ] **用 `/holistic` 把 `docs/` 三份文件并入 workflow 文档系统**(新会话，先出方案)：`design.md` → architecture 加几份 ADR，`MAINTAINERS.md` → 协作约定加一个项目技能，`failure-modes.md` 逐条取舍。
  原因：越界检查不保护 `docs/design.md`，grill、planner、holistic 都按 ADR 和 architecture 写。重在取舍，不原样搬；README 和 AGENTS 的引用一起改。
- [ ] **试用 doc-review**：agent 会不会主动用它请用户审文档，常漏就在 kit 里加一句不点名工具的话；要不要快捷键也等试用后定。归档 02。
- [ ] **试用 pi 和 agy 后端**(`pi/deepseek/deepseek-flash`、`agy/gemini-helium-high`)：施工和审查各积累几次真实任务，再定要不要换默认档；agy 试审漏过问题，先不单独当审查员。归档 03。
- [ ] **可选 `weft run --worktree`**：默认关，等真有两个 worker 要同时改同一个仓时再做。做法见归档 01。
- [ ] **验收 pi-arxiv 的返工**(`~/projects/pi-arxiv` 分支 `expand-testset`，返工提交到 `0dbcb0b`，测试脚本还有未提交改动)：比较新旧版本的公式编号和摘要，再抽新论文，通过才合并。做法见归档 05。
- [ ] **pi 的下一个工具**：建议先做三台机器的健康检查(定时任务、服务、网站)，等用户定。归档 05。
- [ ] **试用 v0.7 后回看**：审查频率是否合适(过频，或换成按判断送审后漏审)，finishing 与 cleaning 的新写法是否好用。各项目首次 cleaning 的顺序见归档 05。
- [ ] **清理旧版兼容代码**(`weft/install.py`：识别旧命令名 `wf`、推断 0.3 的后端、转换整目录软链)：等 Mac 的 findata、mfb 确认没有旧配置再删，README 的旧版升级说明一起改。`patterns`、`.last-cleaning` 的兼容还有项目在用，保留。

## 等别人
- [ ] **用户把审查发现带到 MLM 和 QuantLab**：两个项目的数值问题和复现方法见归档 01 末节。

## 已知问题
- Codex 首次在本仓、MLM、evengrade、hubpage 使用前，要在 `/hooks` 里信任两条 hook。
