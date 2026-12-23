"""外呼原语:把提示词交给某个后端 CLI,返回退出码与最终回复,原始输出流实时写进日志(可 tail -f)。

后端写法「后端/模型」,省前缀 = cursor。退出码:0 正常;124 超时;3 后端报错或找不到;4 没拿到最终回复。
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

TIMEOUT_RC = 124
BACKENDS = ("cursor", "codex", "claude")
CHILD_ENV = "WF_CHILD"  # 外呼的进程带上它,wf hook 看到就不注入给负责人用的上下文


def split_spec(spec: str) -> tuple[str, str]:
    backend, _, model = spec.partition("/")
    return (backend, model) if model else ("cursor", spec)


def _argv(backend: str, model: str, prompt: str, write: bool, last_msg: Path, resume: str) -> tuple[list[str], bool]:
    """返回 (命令行, 提示词是否走标准输入)。只读靠 CLI 自带模式或提示词约束,不启用沙箱。"""
    if backend == "cursor":
        mode = ["--force"] if write else ["--mode", "ask"]
        return ["cursor-agent", "-p", prompt, *(["--resume", resume] if resume else []), "--model", model,
                "--output-format", "stream-json", "--trust", *mode], False
    if backend == "claude":
        argv = ["claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
                "--dangerously-skip-permissions"]
        if resume:
            argv += ["--resume", resume]
        if not write:
            argv += ["--disallowedTools", "Edit,Write,NotebookEdit"]
        return argv, True
    return ["codex", "exec", *(["resume"] if resume else []), "--dangerously-bypass-approvals-and-sandbox", "-m", model,
            "--json", "-o", str(last_msg), *([resume] if resume else []), "-"], True


def read_events(log: Path) -> list[dict]:
    out = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def session_id(events: list[dict]) -> str:
    """后端的会话 ID,一开始就在事件流里;没有时为空。"""
    return next((s for e in events if (s := e.get("thread_id") or e.get("session_id"))), "")


def _step(e: dict) -> str:
    """事件对应的一个动作:模型说的话,或「工具名 第一个文字参数」;其余事件为空。"""
    kind, item = e.get("type"), e.get("item") or {}
    if kind == "item.started" and item.get("type") == "command_execution":  # codex
        return item["command"].removeprefix("/bin/bash -lc ")
    if kind == "item.completed":
        return item.get("text") or item.get("query") or ""
    if kind == "tool_call" and e.get("subtype") == "started":  # cursor
        calls = [(name, call["args"]) for name, call in e["tool_call"].items() if isinstance(call, dict) and "args" in call]
    elif kind == "assistant":  # claude 与 cursor
        blocks = e["message"]["content"]
        if said := " ".join(b["text"] for b in blocks if b.get("type") == "text"):
            return said
        calls = [(b["name"], b["input"]) for b in blocks if b.get("type") == "tool_use"]
    else:
        return ""
    return " ".join(f"{name} {next((v for v in args.values() if v and isinstance(v, str)), '')}" for name, args in calls)


def last_steps(events: list[dict], n: int) -> str:
    """最后 n 个动作,每个一行。"""
    steps = [s[:200] for e in events if (s := " ".join(_step(e).split()))]
    return "\n".join(f"- {s}" for s in steps[-n:])


def _parse(backend: str, events: list[dict], last_msg: Path) -> tuple[int, str]:
    """从事件流与 codex 的末条消息文件提取 (rc, 回复)。"""
    if backend == "codex":
        text = last_msg.read_text(encoding="utf-8").strip() if last_msg.is_file() else ""
        if text:
            return 0, text
        err = next((e for e in reversed(events) if e.get("type") in ("turn.failed", "error")), None)
        if err is None:
            return 4, ""
        message = err.get("message") or (err.get("error") or {}).get("message") or json.dumps(err, ensure_ascii=False)
        return 3, f"<<<AGENT-ERROR: {message}>>>"
    # cursor 与 claude 的流都以 type=result 事件收尾
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if result is None:
        return 4, ""
    if result.get("subtype") == "success" and not result.get("is_error") and result.get("result"):
        return 0, result["result"]
    reason = result.get("result") or "; ".join(result.get("errors") or []) or result.get("error") or result.get("subtype")
    return 3, f"<<<AGENT-ERROR: {reason}>>>"


def call(spec: str, prompt: str, *, log: Path, cwd: Path, timeout: int = 0, write: bool = False,
         resume: str = "") -> tuple[int, str]:
    """跑一次外呼;resume 给出会话 ID 时接着那个会话。失败时回复里写原因和最后几个动作。"""
    backend, model = split_spec(spec)
    if backend not in BACKENDS:
        return 3, f"<<<AGENT-ERROR: 未知后端 {backend}(支持 {'|'.join(BACKENDS)})>>>"
    log.parent.mkdir(parents=True, exist_ok=True)
    last_msg = log.with_suffix(".last.txt")
    argv, via_stdin = _argv(backend, model, prompt, write, last_msg, resume)
    if not shutil.which(argv[0]):
        return 3, f"<<<AGENT-ERROR: 找不到 {argv[0]}>>>"

    with tempfile.TemporaryFile() as stdin, open(log, "wb") as out:
        if via_stdin:
            stdin.write(prompt.encode("utf-8"))
            stdin.seek(0)
        proc = subprocess.Popen(argv, cwd=cwd, stdin=stdin if via_stdin else subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=True, env={**os.environ, CHILD_ENV: "1"})
        timed_out = False
        try:
            proc.wait(timeout=timeout or None)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:  # 超时或 wf 自己被终止时,连同它派生的进程一起结束
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()

    events = read_events(log)
    rc, text = (TIMEOUT_RC, f"<<<AGENT-TIMEOUT: {timeout} 秒>>>") if timed_out else _parse(backend, events, last_msg)
    last_msg.unlink(missing_ok=True)
    if rc == 4:
        tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
        text = f"<<<AGENT-NO-RESULT: 进程退出码 {proc.returncode},未拿到最终回复。日志尾部:>>>\n{tail}"
    if rc != 0 and (steps := last_steps(events, 5)):
        text += f"\n最后几个动作:\n{steps}"
    return rc, text
