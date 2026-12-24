"""weft hook:由 agent 的 hook 调用,把工作流上下文打印到标准输出,宿主把它加进会话。

session-start(会话开始、恢复、压缩后):本会话 UUID 与会话目录、已有工作笔记的路径、discipline 全文。
prompt(每轮提问):workflow.env 里的每轮提醒 WF_REMINDER。
不在装了工作流的 git 仓里、或在 weft 外呼的 worker / 审查员进程里时什么也不打印。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from weft.agent import CHILD_ENV


def _input() -> dict:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    raw = sys.stdin.read()
    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return {}


def _root(cwd: str | None) -> Path | None:
    p = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd or None, capture_output=True, encoding="utf-8")
    root = Path(p.stdout.strip()) if p.returncode == 0 else None
    return root if root and (root / ".workflow/kit").is_dir() else None


def session_start(root: Path, session_id: str | None) -> str:
    discipline = (root / ".workflow/kit/discipline.md").read_text(encoding="utf-8")
    if not session_id:
        return discipline
    rel = f".workflow/scratchpad/{session_id}"
    head = (f"【工作流】本会话 UUID:{session_id}。本会话的产物(工作笔记 notes.md、brief、审查结果等)"
            f"都放会话目录 `{rel}/`。")
    if (root / rel / "notes.md").is_file():
        head += f"本会话已有工作笔记,先读 `{rel}/notes.md` 再继续。"
    return f"{head}\n\n{discipline}"


def run(event: str) -> int:
    if os.environ.get(CHILD_ENV):
        return 0
    data = _input()
    root = _root(data.get("cwd"))
    if root is None:
        return 0
    if event == "session-start":
        print(session_start(root, data.get("session_id")))
    else:
        from weft.cli import _config
        if reminder := _config(root).get("WF_REMINDER"):
            print(reminder)
    return 0
