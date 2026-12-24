---
name: change-weft
description: 修改 weft 本身：改 kit 或 seed 里的提示词、改 weft/ 代码、在 Windows 或真实 CLI 上验证、更新本机和各项目、发版本时使用。
---

# 改 weft

改之前读相关的 ADR：提示词看 ADR-0001，代码看 ADR-0002。增删机制前先查真实会话，看每个产物和步骤有没有人用。

## 写提示词(`weft/kit/`、`weft/seed/`)

- **改法是替换，不是追加。** 先找是哪句话让模型做错，改掉或删掉它；没有任何一句话管到这件事时才加新句子。
- **一条规则只写一处。** 普适的进 discipline，某个角色的进它的技能，外呼角色的进它的开场白，别处引用。
- **写目标、判断标准、何时停和输出格式，少写步骤。** 反复提醒自查和测试只会让模型做过头。
- **「必须 / 禁止」只留给真正的底线**(授权、不可逆操作、只读)，其余写成判断标准，让模型遇到没列出的情形也能推出做法。
- **不点名个例**，句子要对这一类情形都成立。通用常识不写；给便宜模型的 worker 可以具体一些。
- **技能描述只写做什么、什么时候用**：每次会话都会读到，越短越好。
- **只引用装好后项目里真实存在的路径**(`.workflow/*`、`AGENTS.md`)，正文用文档路由里的简写；不引用 `README.md` 等只有本仓有的文件。
- 改完整篇重读，删掉重复和矛盾；提交说明写明删掉或合并了哪些要求。

## 验证代码

1. 提交前跑 `uv run --group dev pytest tests -q`，全绿再提交。
2. 改了外呼参数或事件解析：受影响的后端用真实 CLI 跑一次最小的 `uv run weft ask`，确认取得到最终回复；动到会话的再跑一次 `--resume`。
3. 动到进程、路径、编码或 hook 命令：在 Windows 上也跑一遍。把受版本管理的文件拷到 `%TEMP%` 下的新目录，运行 `cmd.exe /c "uv run --group dev --with pytest-xdist pytest tests -n 6"`，约 80 秒；并行开太多，限时的测试会误报失败。

读写文件和子进程都写明 `encoding="utf-8"`：中文 Windows 默认不是它。

## 更新与发版

- 改了 kit：在本仓跑 `uv run weft init` 更新副本。
- 改了用法：`README.md` 和 `README.en.md` 一起改。
- 装到本机：`uv tool install --reinstall .`，再到各项目重跑 `weft init`。Codex 的 hook 内容变了，要在 `/hooks` 里重新信任。
- `weft init` 不改项目的 `AGENTS.md`：`weft/seed/AGENTS.md` 的路由表变了，要逐个项目手工对齐。
- 会影响项目行为的改动递增 `pyproject.toml` 的版本号并打 tag；变更记录就是 git 历史。
