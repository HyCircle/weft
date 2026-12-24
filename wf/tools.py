"""weft add:把可选工具装到本机。工具各在自己的仓,这里只记名字和地址。

约定:工具是一个 Python 包,提供命令,包内 skill/ 目录是它的技能。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TOOLS = {
    "doc-review": ("在本地网页上审阅文档:评论、修订标记、逐条接受", "git+ssh://git@github.com/HyCircle/doc-review.git"),
}


def listing() -> str:
    return "\n".join(f"{name}  {about}" for name, (about, _) in TOOLS.items()) + "\n安装或更新:weft add <名字>"


def _uv(*args: str) -> str:
    try:
        p = subprocess.run(["uv", "tool", *args], stdout=subprocess.PIPE, encoding="utf-8")
    except FileNotFoundError:
        sys.exit("✗ 没有找到 uv")
    if p.returncode:
        sys.exit(f"✗ uv tool {args[0]} 失败")
    return p.stdout.strip()


def add(name: str, source: str | None) -> int:
    """安装或更新工具,再把技能链接给本机有的 agent。技能随命令一起更新,所以用软链,不复制。"""
    if not source and name not in TOOLS:
        sys.exit(f"✗ 目录里没有 {name};用 --from 指定它的地址或本机目录\n{listing()}")
    _uv("install", "--reinstall", source or TOOLS[name][1])
    tools = _uv("dir")
    skill = next(Path(tools, name).glob("**/site-packages/*/skill/SKILL.md"), None)
    if not skill:
        sys.exit(f"✗ {name} 的命令已装好,但包里没有 skill/SKILL.md,技能未链接")
    homes = [h for h in (Path.home() / ".claude", Path.home() / ".codex") if h.is_dir()]
    if not homes:
        sys.exit("✗ 命令已装好,但本机还没有 ~/.claude 或 ~/.codex,技能未链接;启动过 Claude Code 或 Codex 后重跑")
    for home in homes:
        link = home / "skills" / name
        if link.is_symlink() and link.resolve().is_relative_to(Path(tools).resolve()):
            link.unlink()
        elif link.exists() or link.is_symlink():
            print(f"⚠ {link} 已被占用,技能未链接;移走它再重跑")
            continue
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(skill.parent)
        print(f"✓ {link} → {skill.parent}")
    print("技能在新会话生效。")
    return 0
