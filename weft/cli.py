"""weft 命令入口:init / add / ask / run / review / log / hook。"""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROLES = {"worker": "WF_WORKER_MODEL", "review": "WF_REVIEW_MODEL"}


def _root(start: Path) -> Path:
    p = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start, capture_output=True, encoding="utf-8")
    if p.returncode != 0:
        sys.exit(f"✗ {start} 不在 git 仓库内")
    return Path(p.stdout.strip())


def _config(root: Path) -> dict[str, str]:
    """读 .workflow/workflow.env 的 KEY=值 行。"""
    cfg = {}
    path = root / ".workflow/workflow.env"
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        key, sep, value = line.partition("=")
        if sep and not key.lstrip().startswith("#"):
            value = value.strip()
            quote = value[:1]
            if quote in ("\"", "'") and quote in value[1:]:
                value = value[1:value.index(quote, 1)]  # 引号内原样保留(含 # 与另一种引号),闭合引号后是注释
            else:
                value = value.split(" #")[0].strip()
            cfg[key.strip()] = value
    return cfg


def _model(spec: str, cfg: dict[str, str]) -> str:
    """worker / review 取 workflow.env 中对应档位,其余原样当「后端/模型」。"""
    if spec in ROLES:
        if not cfg.get(ROLES[spec]):
            sys.exit(f"✗ workflow.env 未配置 {ROLES[spec]}")
        return cfg[ROLES[spec]]
    return spec


def _terminated(*_) -> None:
    """被终止时走正常退出,外呼进程得到清理。只认第一次:uv run 会把信号再转发一遍,第二次会打断清理。"""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.exit(143)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="weft", description="半自动多 agent 开发工作流")
    ap.add_argument("--version", action="version", version=f"weft {version('weft')}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="安装或升级到目标 git 仓")
    p.add_argument("path", nargs="?", default=".")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--track", dest="track", action="store_true", default=None,
                      help="ADR 等设计文件进 git(首次安装的默认)")
    mode.add_argument("--no-track", dest="track", action="store_false", help="整个 .workflow/ 与 AGENTS.md 都不进 git")
    p.add_argument("--backends", help="逗号分隔:cc,codex,cursor,pi(默认沿用已装的后端,首次为 cc)")

    p = sub.add_parser("add", help="把可选工具和它的技能装到本机,重跑即更新;不带名字时列出")
    p.add_argument("name", nargs="?")
    p.add_argument("--from", dest="source", help="工具的地址或本机目录(默认取目录里的地址)")

    for cmd, role, about in (
            ("run", "worker", "派 worker 施工,可选跑测试与独立审查"),
            ("review", "review", "独立审查 brief 指定的对象(改动、现有代码、方案、结论、文档),没指定就审当前改动"),
            ("ask", "review", "审查以外的提问,只读")):
        p = sub.add_parser(cmd, help=about)
        p.add_argument("brief", type=Path, help="说明文件;续接时写接下来要做什么,复审时写上轮每条意见怎么处理的")
        p.add_argument("--model", help=f"「后端/模型」,默认取 workflow.env 的 {ROLES[role]}")
        p.add_argument("--resume", metavar="RUN", help="接着上次运行(run 目录名)的会话")
        if cmd == "run":
            p.add_argument("--review", nargs="?", const="review", metavar="MODEL", help="施工后跑测试与独立审查")

    p = sub.add_parser("log", help="查一次运行进行到哪:状态、最近一次动静和最近 10 个动作")
    p.add_argument("run", help="run 目录名,一开始就输出")

    p = sub.add_parser("hook", help="供 agent 的 hook 调用:向会话注入上下文")
    p.add_argument("event", choices=["session-start", "prompt"])

    a = ap.parse_args(argv)
    if a.cmd == "init":
        from weft.install import init, installed_backends, installed_track
        root = _root(Path(a.path))
        backends = [b for b in a.backends.split(",") if b] if a.backends else installed_backends(root)
        if bad := set(backends) - {"cc", "codex", "cursor", "pi"}:
            sys.exit(f"✗ 未知后端: {', '.join(bad)}")
        track = installed_track(root) if a.track is None else a.track
        return init(root, track, backends)

    if a.cmd == "add":
        from weft.tools import add, listing
        if a.name:
            return add(a.name, a.source)
        print(listing())
        return 0

    if a.cmd == "hook":
        from weft.hook import run as hook
        return hook(a.event)

    root = _root(Path.cwd())
    if a.cmd == "log":
        from weft.dispatch import progress
        print(progress(root, a.run))
        return 0

    from weft.dispatch import Run, load_session
    cfg = _config(root)
    if not a.brief.is_file():
        sys.exit(f"✗ 说明文件不存在: {str(a.brief)[:80]}(参数是文件路径,不是正文)")
    role = "worker" if a.cmd == "run" else a.cmd
    if a.resume:
        if a.model:
            sys.exit("✗ --resume 沿用上次的模型,不能再指定 --model")
        model, session = load_session(root, a.resume, role)
    else:
        model, session = _model(a.model or ("worker" if role == "worker" else "review"), cfg), ""
    signal.signal(signal.SIGTERM, _terminated)
    run = Run(root, a.brief, cfg)
    if role == "worker":
        run.work(model, session)
        if a.review and not run.failed:  # worker 没做完时,测试和审查只会对着半成品
            run.test()
            run.review(_model(a.review, cfg))
    elif role == "review":
        run.review(model, session)
    else:
        run.ask(model, session)
    return run.finish()


def entry() -> int:
    """命令行入口。输入输出固定用 UTF-8:Windows 接到管道时默认是本地编码,写不出「✓」,也读错 hook 传来的中文。"""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    return main()
