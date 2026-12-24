# TODO

## 下一步
- [ ] **试用 doc-review**：agent 会不会主动用它请用户审文档，常漏就在 kit 里加一句不点名工具的话；要不要快捷键也等试用后定。归档 02。
- [ ] **试用 pi 和 agy 后端**(`pi/deepseek/deepseek-flash`、`agy/gemini-helium-high`)：施工和审查各积累几次真实任务，再定要不要换默认档；agy 试审漏过问题，先不单独当审查员。归档 03。
- [ ] **可选 `weft run --worktree`**：默认关，等真有两个 worker 要同时改同一个仓时再做。做法见归档 01。
- [ ] **试用 v0.6 后回看**：审查是否过于频繁，finishing 与 cleaning 的新写法是否好用。本仓已装，是第一个试用项目。
- [ ] **更新本机命令(现为 `wf` 0.4.0，新版改名 `weft`)和各项目**：试用满意后再做；要逐个重跑 `weft init` 并改 `AGENTS.md` 里的命令名。项目清单见归档 01。

## 等别人
- [ ] **用户把审查发现带到 MLM 和 QuantLab**：两个项目的数值问题和复现方法见归档 01 末节。

## 已知问题
- `weft init` 在 `git worktree` 建的工作树里会报错退出：`.git` 在那里是文件，`weft/install.py` 却直接写 `.git/info/exclude`；改用 `git rev-parse --git-path`。
- Codex 在本仓首次使用前，要在 `/hooks` 里信任两条 hook。
