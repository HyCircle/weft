"""派单与审查:worker 在当前工作树施工,之后可选跑测试与独立审查;负责人读到的就是各外呼的完整回复。

每次运行的产物放 .workflow/scratchpad/runs/<时间戳>/:brief.md 快照、提示词、报告、审查单、日志,
以及 models.json(各外呼用的模型,供 --resume 续接)。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from wf import KIT
from wf.agent import call, last_steps, read_events, session_id

# 负责人著作的文件;worker 改动它们属越界
PROTECTED = (".workflow/decisions", ".workflow/architecture.md", ".workflow/skills", ".workflow/patterns", "AGENTS.md")
TIMEOUT_WORKER, TIMEOUT_REVIEW, TIMEOUT_TEST = 1800, 1200, 600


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


def _run_dir(root: Path, run: str) -> Path:
    """run 目录:路径,或 runs/ 下的目录名。"""
    return Path(run) if Path(run).is_dir() else root / ".workflow/scratchpad/runs" / run


def progress(root: Path, run: str) -> str:
    """一次运行进行到哪:多久了、最近一次动静在多久前、最近 10 个动作。"""
    d = _run_dir(root, run)
    logs = [log for name in ("report", "review") if (log := d / f"{name}.log").is_file()]
    if not logs:
        sys.exit(f"✗ {run} 没有外呼日志")
    log, now = logs[-1], time.time()
    if (d / ".done").is_file():
        state = "已结束"
    else:
        started, touched = (d / "brief.md").stat().st_mtime, log.stat().st_mtime
        state = f"已运行 {(now - started) / 60:.0f} 分钟,最近一次动静在 {(now - touched) / 60:.0f} 分钟前"
    return f"{state}\n{last_steps(read_events(log), 10)}"


def load_session(root: Path, previous: str, name: str) -> tuple[str, str]:
    """从上一次运行取出某个外呼的 (模型, 会话 ID)。"""
    d = _run_dir(root, previous)
    models, log = d / "models.json", d / f"{name}.log"
    session = session_id(read_events(log)) if models.is_file() and log.is_file() else ""
    if not session:
        sys.exit(f"✗ {previous} 没有可续接的{'审查' if name == 'review' else '施工'}会话;去掉 --resume 重新开始")
    return json.loads(models.read_text(encoding="utf-8"))[name], session


class Run:
    def __init__(self, root: Path, brief_path: Path, cfg: dict[str, str]):
        self.root, self.cfg = root, cfg
        runs = root / ".workflow/scratchpad/runs"
        runs.mkdir(parents=True, exist_ok=True)
        self.dir = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=runs))
        shutil.copyfile(brief_path, self.dir / "brief.md")
        self.brief = (self.dir / "brief.md").read_text(encoding="utf-8")
        print(f"run: {self.dir.name}(续接用 --resume)", flush=True)
        self.sections: list[tuple[str, str]] = []
        self.models: dict[str, str] = {}
        self.failed = False

    def _agent(self, name: str, spec: str, *, write: bool, timeout: int, resume: str) -> str:
        """新会话附 discipline 与开场白;续接的会话里已经有了,只发续接说明。"""
        role = "worker" if name == "report" else name
        text = (KIT / f"skills/planner/{role}-{'resume' if resume else 'preamble'}.md").read_text(encoding="utf-8")
        text = text.replace("__TEST_CMD__", self.cfg.get("WF_TEST_CMD") or "(未配置)")
        prompt = text + self.brief
        if not resume:
            prompt = f"{(KIT / 'discipline.md').read_text(encoding='utf-8')}\n\n{prompt}"
        (self.dir / f"{name}-prompt.md").write_text(prompt, encoding="utf-8")
        self.models[name] = spec  # 外呼前就写下,中途被停掉也能续接
        (self.dir / "models.json").write_text(json.dumps(self.models) + "\n", encoding="utf-8")
        rc, text = call(spec, prompt, log=self.dir / f"{name}.log", cwd=self.root, timeout=timeout, write=write, resume=resume)
        (self.dir / f"{name}.md").write_text(text + "\n", encoding="utf-8")
        self.failed |= rc != 0
        return text

    def work(self, spec: str, resume: str = "") -> None:
        before = _protected_state(self.root)
        self.sections.append(("worker 报告", self._agent("report", spec, write=True, timeout=TIMEOUT_WORKER, resume=resume)))
        after = _protected_state(self.root)
        if touched := sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p)):
            self.sections.append(("越界:worker 改了负责人的文件", "\n".join(touched)))

    def test(self) -> None:
        cmd = self.cfg.get("WF_TEST_CMD")
        if not cmd:
            self.sections.append(("测试", "未配置 WF_TEST_CMD,未运行"))
            return
        try:
            p = subprocess.run(cmd, shell=True, cwd=self.root, capture_output=True, text=True, timeout=TIMEOUT_TEST)
            rc, out = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            rc, out = 124, f"{e.stdout or ''}{e.stderr or ''}\n<<<超时 {TIMEOUT_TEST} 秒>>>"
        (self.dir / "test.log").write_text(out, encoding="utf-8")
        result = f"`{cmd}` 通过" if rc == 0 else f"`{cmd}` 失败(退出码 {rc}),全文见 test.log\n" + "\n".join(out.splitlines()[-30:])
        self.sections.append(("测试", result))

    def review(self, spec: str, resume: str = "") -> None:
        self.sections.append(("独立审查", self._agent("review", spec, write=False, timeout=TIMEOUT_REVIEW, resume=resume)))

    def finish(self) -> int:
        for title, body in self.sections:
            print(f"\n## {title}\n\n{body}" if len(self.sections) > 1 else f"\n{body}")
        (self.dir / ".done").touch()
        return 2 if self.failed else 0
