"""weft init:把 kit 投影进目标仓的 .workflow/,建后端技能入口与 hook,写本地忽略规则。重跑即升级。"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from weft import KIT, SEED

BEGIN = "# —— ai-workflow BEGIN(.workflow 投影 + 后端入口,本地忽略;weft init 生成,勿手改)——"
END = "# —— ai-workflow END ——"
ENTRY_DIRS = {"cc": ".claude", "codex": ".agents"}
BACKENDS = "# backends: "  # 忽略块里记录已装后端的那一行


def _target(link: Path) -> str:
    return Path(os.readlink(link)).as_posix()


def _skills_entry(root: Path, dirname: str) -> None:
    """<dirname>/skills 是项目自己的目录:kit 技能与 .workflow/skills 里的项目技能各有一条相对软链。

    weft 只管指向这两处的软链:补上新技能,删掉源头已没有的;其余条目不动,与它们同名时提示。
    """
    entry = root / dirname / "skills"
    sources = {"../../.workflow/kit/skills": root / ".workflow/kit/skills",
               "../../.workflow/skills": root / ".workflow/skills"}
    if entry.is_symlink():
        print(f"⚠ {entry} 是软链,未改动;需要时改为目录,再重跑 weft init")
        return
    entry.mkdir(parents=True, exist_ok=True)
    for link in entry.iterdir():
        if link.is_symlink() and _target(link).startswith(tuple(f"{s}/" for s in sources)) and not link.exists():
            link.unlink()
            print(f"✓ {dirname}/skills/{link.name} 已移除(源头已没有)")
    for prefix, src in sources.items():
        for skill in sorted(p.name for p in src.iterdir() if p.is_dir()) if src.is_dir() else []:
            link, target = entry / skill, f"{prefix}/{skill}"
            if link.is_symlink() and _target(link) == target:
                continue
            if link.exists() or link.is_symlink():
                print(f"⚠ {dirname}/skills/{skill} 已被占用,{target} 未链接")
                continue
            link.symlink_to(Path(target))
            print(f"✓ {dirname}/skills/{skill} → {target}")


def _command(exe: str, arg: str, codex: bool) -> str:
    """hook 里的命令行。Claude Code 用 bash 执行它(Windows 上是 Git Bash);Codex 在 Windows 上用 PowerShell,带引号的路径前要加 &。"""
    if codex and os.name == "nt":
        return f'& "{exe}" hook {arg}'
    return f"{shlex.quote(exe)} hook {arg}"


def _ours(command: str, arg: str) -> bool:
    """是不是本工具登记的条目。"""
    try:
        words = shlex.split(command.removeprefix("& "))
    except ValueError:
        return False
    return len(words) == 3 and Path(words[0]).stem == "weft" and words[1:] == ["hook", arg]


def _hooks(root: Path, rel: str, exe: str, codex: bool) -> None:
    """在后端的 hook 配置里登记 weft hook 的两条命令。

    重跑时原位替换已有的 weft hook 条目,其他条目的位置与内容不动(Codex 按位置记录对 hook 的信任)。
    配置文件已被 git 跟踪时不写:那是团队共享的文件,写进去的是本机路径。
    """
    path = root / rel
    if subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=root, capture_output=True).returncode == 0:
        print(f"⚠ {rel} 已被 git 跟踪,未登记 hook;需要时手动在本机配置里加上 `{_command(exe, 'session-start', codex)}`"
              f" 与 `{_command(exe, 'prompt', codex)}`")
        return
    cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    hooks = cfg.setdefault("hooks", {})
    for event, arg in (("SessionStart", "session-start"), ("UserPromptSubmit", "prompt")):
        cmd = {"type": "command", "command": _command(exe, arg, codex)}
        if codex and arg == "session-start":
            cmd["additionalContextLimit"] = 5000  # 默认 2500 token;中文的 discipline 约两千 token,留出余量
        groups, placed = [], False
        for g in hooks.get(event, []):
            entries = []
            for h in g.get("hooks", []):
                if not _ours(h.get("command", ""), arg):
                    entries.append(h)
                elif not placed:
                    entries.append(cmd)
                    placed = True
            if entries or not g.get("hooks"):
                groups.append({**g, "hooks": entries})
        if not placed:
            groups.append({"hooks": [cmd]})
        hooks[event] = groups
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ hook → {rel}")


def _exclude_file(root: Path) -> Path:
    """位置由 git 给出:git worktree 建的工作树里 .git 是文件,忽略规则在主仓、各工作树共用。"""
    p = subprocess.run(["git", "rev-parse", "--git-path", "info/exclude"], cwd=root, capture_output=True, encoding="utf-8", check=True)
    return root / p.stdout.strip()


def _exclude(root: Path, track: bool, backends: list[str], paths: list[str]) -> None:
    path = _exclude_file(root)
    path.parent.mkdir(exist_ok=True)
    kept, inside = [], False
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if "ai-workflow BEGIN" in line:
            inside = True
        elif "ai-workflow END" in line:
            inside = False
        elif not inside:
            kept.append(line)
    ours = (["/.workflow/kit/", "/.workflow/workflow.env", "/.workflow/scratchpad/", "/.workflow/TODO.md"]
            if track else ["/.workflow/", "/AGENTS.md"])
    head = f"{BACKENDS}{','.join(backends)}"
    path.write_text("\n".join([*kept, BEGIN, head, *ours, *paths, END]) + "\n", encoding="utf-8")


def _block(root: Path) -> list[str]:
    path = _exclude_file(root)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return text.partition("ai-workflow BEGIN")[2].partition("ai-workflow END")[0].splitlines()[1:]


def installed_track(root: Path) -> bool:
    """重跑沿用原模式:忽略块里有整个 /.workflow/ 即 no-track。没装过时为 track。"""
    return "/.workflow/" not in _block(root)


def installed_backends(root: Path) -> list[str]:
    """重跑沿用忽略块里记下的后端。没装过时为 cc。"""
    for line in _block(root):
        if line.startswith(BACKENDS):
            return [b for b in line[len(BACKENDS):].split(",") if b]
    return ["cc"]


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

    # cursor 借 .claude 或 .agents,仅在缺少二者时建 .claude;pi 由扩展动态发现技能,不建软链和 hook
    dirs = [ENTRY_DIRS[b] for b in backends if b in ENTRY_DIRS]
    if not dirs and "cursor" in backends:
        dirs = [".claude"]
    for d in dirs:
        _skills_entry(root, d)
    excluded = [f"/{d}/" for d in dirs]
    exe = Path(shutil.which("weft") or "weft").as_posix()
    if "cc" in backends:
        _hooks(root, ".claude/settings.local.json", exe, codex=False)
    if "codex" in backends:
        _hooks(root, ".codex/hooks.json", exe, codex=True)
        excluded.append("/.codex/hooks.json")
        print("  Codex 首次使用前在 /hooks 里审阅并信任这两条 hook,项目也须是受信任项目")
    if "cursor" in backends:
        excluded.append("/.cursor/")
    # 切换后端后,磁盘上仍留着的旧入口继续保留忽略,避免把本地软链或含本机路径的 hook 配置误提交
    for line in _block(root):
        if line in ("/.claude/", "/.agents/", "/.codex/hooks.json", "/.cursor/") and line not in excluded and (root / line.strip("/")).exists():
            excluded.append(line)
    _exclude(root, track, backends, excluded)
    print(f"✓ 忽略规则写入 .git/info/exclude({'track' if track else 'no-track'})")
    print("下一步:在 .workflow/workflow.env 填测试命令与模型档;在 AGENTS.md「项目工具约定」填技术栈;"
          "需要每轮提醒(如交流语言)时填 WF_REMINDER。")
    return 0
