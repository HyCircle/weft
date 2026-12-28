"""一次运行:施工(worker,可选跑测试与审查)、独立审查(review)或随意提问(ask);负责人读到的就是外呼的完整回复。

产物放 .workflow/scratchpad/runs/<时间戳>/:每个角色的提示词(含 brief)、日志与回复,
以及 run.json(weft 的进程号和各角色用的模型,供 --resume 续接与 weft log 判断状态)。
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import psutil

from weft import KIT
from weft.agent import call, last_steps, read_events, run_logged, session_id

# 负责人著作的文件;worker 改动它们属越界
PROTECTED = (".workflow/decisions", ".workflow/architecture.md", ".workflow/skills", ".workflow/patterns", "AGENTS.md")
TIMEOUT, TIMEOUT_TEST = 3600, 600


def _protected_state(root: Path) -> dict[str, str]:
    """受保护路径下全部文件 → 内容哈希,直接读文件系统(no-track 模式下这些文件被 git 忽略)。
    前后对比得出 worker 动过的文件;消失的文件在前后差集里体现。"""
    state = {}
    for rel in PROTECTED:
        top = root / rel
        for f in sorted(top.rglob("*")) if top.is_dir() else [top]:
            if f.is_file():
                state[f.relative_to(root).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return state


def _load(root: Path, run: str) -> tuple[Path, dict]:
    """run 目录(路径,或 runs/ 下的目录名)与其中的 run.json。"""
    d = Path(run) if Path(run).is_dir() else root / ".workflow/scratchpad/runs" / run
    if not (d / "run.json").is_file():
        sys.exit(f"✗ 找不到这次运行: {run}")
    return d, json.loads((d / "run.json").read_text(encoding="utf-8"))


def progress(root: Path, run: str) -> str:
    """一次运行进行到哪:状态、最近一次动静在多久前、最近 10 个动作。"""
    d, info = _load(root, run)
    role = list(info["models"])[-1]
    log, now = d / f"{role}.log", time.time()
    if psutil.pid_exists(info["pid"]):
        if role == "worker" and (d / "worker.md").is_file() and (d / "test.log").is_file():
            return f"test 运行中:最近一次动静在 {(now - (d / 'test.log').stat().st_mtime) / 60:.0f} 分钟前"
        started = (d / f"{role}-prompt.md").stat().st_mtime
        state = f"运行中:已 {(now - started) / 60:.0f} 分钟,最近一次动静在 {(now - log.stat().st_mtime) / 60:.0f} 分钟前"
    else:
        state = "已结束" if (d / f"{role}.md").is_file() else "中途被停掉,可用 --resume 续接"
    return f"{role} {state}\n{last_steps(read_events(log), 10)}"


def load_session(root: Path, previous: str, role: str) -> tuple[str, str]:
    """从上一次运行取出某个角色的 (模型, 会话 ID)。"""
    d, info = _load(root, previous)
    session = session_id(read_events(d / f"{role}.log")) if role in info["models"] else ""
    if not session:
        sys.exit(f"✗ {previous} 没有可续接的 {role} 会话;去掉 --resume 重新开始")
    return info["models"][role], session


class Run:
    def __init__(self, root: Path, brief_path: Path, cfg: dict[str, str]):
        self.root, self.cfg = root, cfg
        runs = root / ".workflow/scratchpad/runs"
        runs.mkdir(parents=True, exist_ok=True)
        self.dir = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=runs))
        self.brief = brief_path.read_text(encoding="utf-8")
        print(f"run: {self.dir.name}(续接用 --resume)", flush=True)
        self.sections: list[tuple[str, str]] = []
        self.models: dict[str, str] = {}
        self.failed = False

    def _agent(self, role: str, spec: str, resume: str) -> str:
        """新会话附 discipline 与开场白;续接的会话里已经有了,只发续接说明。ask 只在开头加一句只读。"""
        prompt = f"只读：不改动仓库里的文件。\n\n{self.brief}"
        if role != "ask":
            text = (KIT / f"skills/lead/{role}-{'resume' if resume else 'preamble'}.md").read_text(encoding="utf-8")
            prompt = text.replace("__TEST_CMD__", self.cfg.get("WF_TEST_CMD") or "(未配置)") + self.brief
            if not resume:
                prompt = f"{(KIT / 'discipline.md').read_text(encoding='utf-8')}\n\n{prompt}"
        (self.dir / f"{role}-prompt.md").write_text(prompt, encoding="utf-8")
        self.models[role] = spec
        (self.dir / "run.json").write_text(json.dumps({"pid": os.getpid(), "models": self.models}) + "\n", encoding="utf-8")
        rc, text = call(spec, prompt, log=self.dir / f"{role}.log", cwd=self.root, timeout=TIMEOUT,
                        write=role == "worker", resume=resume)
        (self.dir / f"{role}.md").write_text(text + "\n", encoding="utf-8")
        self.failed |= rc != 0
        return text

    def work(self, spec: str, resume: str = "") -> None:
        before = _protected_state(self.root)
        self.sections.append(("worker 报告", self._agent("worker", spec, resume)))
        after = _protected_state(self.root)
        if touched := sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p)):
            self.sections.append(("越界:worker 改了负责人的文件", "\n".join(touched)))

    def review(self, spec: str, resume: str = "") -> None:
        self.sections.append(("独立审查", self._agent("review", spec, resume)))

    def ask(self, spec: str, resume: str = "") -> None:
        self.sections.append(("回复", self._agent("ask", spec, resume)))

    def test(self) -> None:
        cmd = self.cfg.get("WF_TEST_CMD")
        if not cmd:
            self.sections.append(("测试", "未配置 WF_TEST_CMD,未运行"))
            return
        log = self.dir / "test.log"
        rc = run_logged(cmd, log=log, cwd=self.root, timeout=TIMEOUT_TEST, shell=True)
        raw = log.read_bytes()
        try:
            out = raw.decode("utf-8")
        except UnicodeDecodeError:  # Windows 上 cmd 和不少程序按本地编码输出
            out = raw.decode("mbcs" if os.name == "nt" else "utf-8", errors="replace")
        why = f"超时 {TIMEOUT_TEST} 秒" if rc is None else f"退出码 {rc}"
        result = f"`{cmd}` 通过" if rc == 0 else f"`{cmd}` 失败({why}),全文见 test.log\n" + "\n".join(out.splitlines()[-30:])
        self.sections.append(("测试", result))

    def finish(self) -> int:
        for title, body in self.sections:
            print(f"\n## {title}\n\n{body}" if len(self.sections) > 1 else f"\n{body}")
        return 2 if self.failed else 0
