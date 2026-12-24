# TODO

## 下一步
- [ ] **试用 doc-review**：agent 会不会主动用它请用户审文档，常漏就在 kit 里加一句不点名工具的话；要不要快捷键也等试用后定。归档 02。
- [ ] **试用 pi 和 agy 后端**(`pi/deepseek/deepseek-flash`、`agy/gemini-helium-high`)：施工和审查各积累几次真实任务，再定要不要换默认档；agy 试审漏过问题，先不单独当审查员。归档 03。
- [ ] **可选 `weft run --worktree`**：默认关，等真有两个 worker 要同时改同一个仓时再做。做法见归档 01。
- [ ] **试用 v0.7 后回看**：审查频率是否合适(过频，或换成按判断送审后漏审)，finishing 与 cleaning 的新写法是否好用。WSL 六个项目和 Mac 上的 findata、mfb 都已升级，各项目首次 cleaning 会一次处理积压。

## 等别人
- [ ] **用户把 doc-review 仓库改成公开**：历史已换成 HyCircle 身份并推到重建的仓库，现在还是私有。公开后改两份 README「可选工具」那句，并把 `weft/tools.py` 的地址换成 https。
- [ ] **用户把审查发现带到 MLM 和 QuantLab**：两个项目的数值问题和复现方法见归档 01 末节。

## 已知问题
- Codex 在本仓首次使用前，要在 `/hooks` 里信任两条 hook。
