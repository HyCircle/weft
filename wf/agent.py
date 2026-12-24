"""外呼原语:把提示词交给某个后端 CLI,返回退出码与最终回复,原始输出流实时写进日志(可 tail -f)。

后端写法「后端/模型」,省前缀 = cursor。退出码:0 正常;124 超时;3 后端报错或找不到;4 没拿到最终回复。
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

import psutil

TIMEOUT_RC = 124
BACKENDS = ("cursor", "codex", "claude", "pi", "agy")
CHILD_ENV = "WF_CHILD"  # 外呼的进程带上它,weft hook 看到就不注入给负责人用的上下文


def split_spec(spec: str) -> tuple[str, str]:
    backend, _, model = spec.partition("/")
    return (backend, model) if model else ("cursor", spec)


def _argv(backend: str, model: str, prompt: str, write: bool, last_msg: Path, resume: str) -> tuple[list[str], str]:
    """返回 (命令行, 标准输入的内容)。只读靠 CLI 自带模式或提示词约束,不启用沙箱。"""
    if backend == "cursor":
        mode = ["--force"] if write else ["--mode", "ask"]
        return ["cursor-agent", "-p", prompt, *(["--resume", resume] if resume else []), "--model", model,
                "--output-format", "stream-json", "--trust", *mode], ""
    if backend == "claude":
        argv = ["claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
                "--dangerously-skip-permissions"]
        if resume:
            argv += ["--resume", resume]
        if not write:
            argv += ["--disallowedTools", "Edit,Write,NotebookEdit"]
        return argv, prompt
    if backend == "pi":
        return ["pi", "-p", "--mode", "json", "--model", model, *(["--session", resume] if resume else []),
                *([] if write else ["--exclude-tools", "edit,write"])], prompt
    if backend == "agy":
        argv = ["agy", "--model", model, "--input-format", "stream-json", "--output-format", "stream-json",
                "--dangerously-skip-permissions"]
        if resume:
            argv += ["--conversation", resume]
        if not write:  # write_file 权限管着它所有的改文件工具
            argv += ["--settings", json.dumps({"permissions": {"deny": ["write_file(*)"]}})]
        return [*argv, "--print="], json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    return ["codex", "exec", *(["resume"] if resume else []), "--dangerously-bypass-approvals-and-sandbox", "-m", model,
            "--json", "-o", str(last_msg), *([resume] if resume else []), "-"], prompt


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
    return next((s for e in events if (s := e.get("thread_id") or e.get("session_id") or e.get("conversation_id")
                                       or (e.get("type") == "session" and e["id"]))), "")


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
    elif kind == "tool_execution_start":  # pi
        calls = [(e["toolName"], e["args"])]
    elif kind == "message_end" and e["message"]["role"] == "assistant":
        return " ".join(b["text"] for b in e["message"]["content"] if b["type"] == "text")
    elif (step := e.get("step_update") or {}).get("tool_info") and step["state"] == "ACTIVE":  # agy
        calls = [(step["tool_info"]["name"], step["tool_info"].get("parameters") or {})]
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
    if backend == "pi":  # 出错时退出码也是 0,看最后一条模型消息的 stopReason
        last = next((e["message"] for e in reversed(events)
                     if e.get("type") == "message_end" and e["message"]["role"] == "assistant"), {})
        text = "".join(b["text"] for b in last.get("content", []) if b["type"] == "text").strip()
        if last.get("stopReason") == "stop" and text:
            return 0, text
        if last.get("stopReason") in ("error", "length"):
            return 3, f"<<<AGENT-ERROR: {last.get('errorMessage') or last['stopReason']}>>>"
        return 4, ""
    if backend == "agy":
        result = next((e["result"] for e in reversed(events) if e.get("event") == "result"), {})
        if result.get("status") == "SUCCESS":
            return (0, text) if (text := result["response"].strip()) else (4, "")
        return (3, f"<<<AGENT-ERROR: {result.get('error') or result['status']}>>>") if result else (4, "")
    # cursor 与 claude 的流都以 type=result 事件收尾
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if result is None:
        return 4, ""
    if result.get("subtype") == "success" and not result.get("is_error") and result.get("result"):
        return 0, result["result"]
    reason = result.get("result") or "; ".join(result.get("errors") or []) or result.get("error") or result.get("subtype")
    return 3, f"<<<AGENT-ERROR: {reason}>>>"


def _stop(proc: subprocess.Popen) -> None:
    """结束命令和此刻还能按父子关系找到的子孙。有的 CLI 让执行的命令另起会话,不在同一个进程组里,所以趁父子关系还在先列出来。"""
    try:
        top = psutil.Process(proc.pid)
        tree = [top, *top.children(recursive=True)]
    except psutil.NoSuchProcess:
        tree = []
    for force in (False, True):
        if os.name == "posix":  # 父进程已退出、仍留在进程组里的也一起结束
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
        for p in tree:
            with contextlib.suppress(psutil.NoSuchProcess):
                p.kill() if force else p.terminate()
        psutil.wait_procs(tree, timeout=5)
    proc.wait()


def run_logged(cmd: list[str] | str, *, log: Path, cwd: Path, timeout: int, **popen) -> int | None:
    """跑一条命令,输出实时写进日志,返回退出码;超时为 None。超时或 weft 自己被终止时,连同它派生的进程一起结束。"""
    with open(log, "wb") as out:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True, **popen)
        try:
            return proc.wait(timeout=timeout or None)
        except subprocess.TimeoutExpired:
            return None
        finally:
            if proc.poll() is None:
                _stop(proc)


def call(spec: str, prompt: str, *, log: Path, cwd: Path, timeout: int = 0, write: bool = False,
         resume: str = "") -> tuple[int, str]:
    """跑一次外呼;resume 给出会话 ID 时接着那个会话。失败时回复里写原因和最后几个动作。"""
    backend, model = split_spec(spec)
    if backend not in BACKENDS:
        return 3, f"<<<AGENT-ERROR: 未知后端 {backend}(支持 {'|'.join(BACKENDS)})>>>"
    log.parent.mkdir(parents=True, exist_ok=True)
    last_msg = log.with_suffix(".last.txt")
    argv, stdin_text = _argv(backend, model, prompt, write, last_msg, resume)
    if not (exe := shutil.which(argv[0])):
        return 3, f"<<<AGENT-ERROR: 找不到 {argv[0]}>>>"
    argv[0] = exe

    with tempfile.TemporaryFile() as stdin:
        stdin.write(stdin_text.encode("utf-8"))
        stdin.seek(0)
        code = run_logged(argv, log=log, cwd=cwd, timeout=timeout, stdin=stdin, env={**os.environ, CHILD_ENV: "1"})

    events = read_events(log)
    rc, text = (TIMEOUT_RC, f"<<<AGENT-TIMEOUT: {timeout} 秒>>>") if code is None else _parse(backend, events, last_msg)
    last_msg.unlink(missing_ok=True)
    if rc == 4:
        tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
        text = f"<<<AGENT-NO-RESULT: 进程退出码 {code},未拿到最终回复。日志尾部:>>>\n{tail}"
    if rc != 0 and (steps := last_steps(events, 5)):
        text += f"\n最后几个动作:\n{steps}"
    return rc, text
