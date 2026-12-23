# TODO

## 下一步
- [ ] **试用 doc-review**：agent 会不会主动用它请用户审文档；常漏就在 kit 里加一句不点名工具的话。安装见 `wf/tools.py`。
- [ ] **接 pi 当 worker 和 reviewer**(deepseek-flash)：连同查 cursor worker 9 次失败 3 次的原因，可选 `wf run --worktree`。归档 01。
- [ ] **试用 v0.6 后回看**：审查是否过于频繁，finishing 与 cleaning 的新写法是否好用。本仓已装，是第一个试用项目。
- [ ] **更新本机 `wf`(现为 0.4.0)和各项目**：试用满意后再做。项目清单见归档 01。
- [ ] **Windows 支持**：放在最后，动手前先和用户确认还要不要。归档 01。

## 等别人
- [ ] **用户把审查发现带到 MLM 和 QuantLab**：两个项目的数值问题和复现方法见归档 01 末节。

## 已知问题
- Codex 在本仓首次使用前，要在 `/hooks` 里信任两条 hook。
