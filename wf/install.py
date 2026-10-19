"""wf init:把 kit 投影进目标仓的 .workflow/,建后端技能入口,写本地忽略规则。重跑即升级。"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from wf import KIT, SEED

BEGIN = "# —— ai-workflow BEGIN(.workflow 投影 + 后端入口,本地忽略;wf init 生成,勿手改)——"
END = "# —— ai-workflow END ——"
ENTRY_DIRS = {"cc": ".claude", "codex": ".agents"}


def _skills_entry(root: Path, dirname: str) -> None:
    """<dirname>/skills 是项目自己的目录:kit 每个技能在里面有一条相对软链,项目自有的技能与它们并存。

    wf 只管指向 kit 的软链:补上新技能,删掉 kit 里已没有的;其余条目不动,与 kit 技能同名时提示。
    """
    entry, kit = root / dirname / "skills", "../../.workflow/kit/skills"
    if entry.is_symlink():
        if os.readlink(entry) != "../.workflow/kit/skills":
            print(f"⚠ {entry} 是指向别处的软链,未改动;需要时改为目录,再重跑 wf init")
            return
        entry.unlink()
    entry.mkdir(parents=True, exist_ok=True)
    for link in entry.iterdir():
        if link.is_symlink() and os.readlink(link).startswith(f"{kit}/") and not link.exists():
            link.unlink()
            print(f"✓ {dirname}/skills/{link.name} 已移除(kit 里没有了)")
    for skill in sorted(p.name for p in (root / ".workflow/kit/skills").iterdir() if p.is_dir()):
        link, target = entry / skill, f"{kit}/{skill}"
        if link.is_symlink() and os.readlink(link) == target:
            continue
        if link.exists() or link.is_symlink():
            print(f"⚠ {dirname}/skills/{skill} 已被项目占用,kit 的同名技能未链接")
            continue
        link.symlink_to(target)
        print(f"✓ {dirname}/skills/{skill} → {target}")


def _exclude(root: Path, track: bool, dirs: list[str]) -> None:
    path = root / ".git/info/exclude"
    path.parent.mkdir(exist_ok=True)
    kept, inside = [], False
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if "ai-workflow BEGIN" in line:
            inside = True
        elif "ai-workflow END" in line:
            inside = False
        elif not inside:
            kept.append(line)
    ours = ["/.workflow/kit/", "/.workflow/workflow.env", "/.workflow/scratchpad/"] if track else ["/.workflow/", "/AGENTS.md"]
    path.write_text("\n".join([*kept, BEGIN, *ours, *(f"/{d}/" for d in dirs), END]) + "\n", encoding="utf-8")


def init(root: Path, track: bool, backends: list[str]) -> int:
    wf = root / ".workflow"
    wf.mkdir(exist_ok=True)
    shutil.rmtree(wf / "kit", ignore_errors=True)
    shutil.copytree(KIT, wf / "kit")
    print(f"✓ 机制副本 → {wf / 'kit'}")

    for src, dst in [(KIT / "workflow.env.example", wf / "workflow.env"),
                     (SEED / "AGENTS.md", root / "AGENTS.md")]:
        if not dst.exists():
            dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(src, dst)
            print(f"✓ 新建 {dst.relative_to(root)}")

    # cursor 能读 .claude 与 .agents,只在它是唯一后端时借 .claude 入口
    dirs = [ENTRY_DIRS[b] for b in backends if b in ENTRY_DIRS] or [".claude"]
    for d in dirs:
        _skills_entry(root, d)
    if "cursor" in backends:
        dirs.append(".cursor")
    _exclude(root, track, dirs)
    print(f"✓ 忽略规则写入 .git/info/exclude({'track' if track else 'no-track'})")
    print("下一步:在 .workflow/workflow.env 填测试命令与模型档;在 AGENTS.md「项目工具约定」填技术栈。")
    return 0
