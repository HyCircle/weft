#!/usr/bin/env python3
"""假的 cursor-agent / claude / codex / pi / agy:按环境变量产出各自格式的输出,并记录收到的命令行与标准输入。

FAKE_MODE: ok(默认)| error | none(流截断)| sleep(派生另起会话的子进程后挂起)
FAKE_SESSION: 新会话的 ID(默认 s-new;续接时沿用传入的 ID);FAKE_TEXT: 最终回复;FAKE_TOUCH: 逗号分隔的相对路径,运行时追加一行内容(模拟施工)。
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

if os.name == "nt":  # .cmd 启动:第一个参数是名字
    del sys.argv[0]
name = Path(sys.argv[0]).name
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
mode = os.environ.get("FAKE_MODE", "ok")
text = os.environ.get("FAKE_TEXT", "OK")
stdin = sys.stdin.read() if name != "cursor-agent" else ""
Path(os.environ["FAKE_RECORD"]).write_text(json.dumps({"argv": sys.argv, "stdin": stdin, "child": os.environ.get("WF_CHILD")}), encoding="utf-8")

for rel in filter(None, os.environ.get("FAKE_TOUCH", "").split(",")):
    with open(rel, "a", encoding="utf-8") as f:
        f.write("worker 改动\n")

if name == "codex":
    session = sys.argv[-2] if "resume" in sys.argv else os.environ.get("FAKE_SESSION", "s-new")
    print(json.dumps({"type": "thread.started", "thread_id": session}), flush=True)
else:
    flag = {"pi": "--session", "agy": "--conversation"}.get(name, "--resume")
    session = sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else os.environ.get("FAKE_SESSION", "s-new")
    print(json.dumps({"type": "session", "id": session} if name == "pi" else
                     {"event": "init", "conversation_id": session} if name == "agy" else
                     {"type": "system", "subtype": "init", "session_id": session}), flush=True)
step = "看 app.py\n再说"
print(json.dumps({"type": "item.started", "item": {"type": "command_execution", "command": f"/bin/bash -lc '{step}'"}}
                 if name == "codex" else
                 {"type": "tool_call", "subtype": "started", "tool_call": {"shellToolCall": {"args": {"command": step}}}}
                 if name == "cursor-agent" else
                 {"type": "tool_execution_start", "toolName": "bash", "args": {"command": step}}
                 if name == "pi" else
                 {"event": "step_update", "step_update": {"state": "ACTIVE", "step_type": "tool", "tool_info": {
                     "name": "run_command", "parameters": {"CommandLine": step}}}}
                 if name == "agy" else
                 {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": step}}]}}),
      flush=True)
print("half-line not json")
if mode == "sleep":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    Path(os.environ["FAKE_CHILD_PIDFILE"]).write_text(str(child.pid), encoding="utf-8")
    time.sleep(60)
elif mode == "none":
    sys.exit(1)
elif name == "codex":
    if mode == "error":
        print(json.dumps({"type": "turn.failed", "error": {"message": "boom"}}))
        sys.exit(1)
    Path(sys.argv[sys.argv.index("-o") + 1]).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 2}}))
elif name == "pi":  # 出错时退出码也是 0
    end = {"content": [], "stopReason": "error", "errorMessage": "boom"} if mode == "error" else {
        "content": [{"type": "text", "text": text}], "stopReason": "stop"}
    print(json.dumps({"type": "message_end", "message": {"role": "assistant", **end}}))
elif name == "agy":
    end = {"status": "ERROR", "response": "", "error": "boom"} if mode == "error" else {"status": "SUCCESS", "response": text + "\n"}
    print(json.dumps({"event": "result", "result": end}))
else:
    ok = mode == "ok"
    print(json.dumps({"type": "result", "subtype": "success" if ok else "error", "is_error": not ok,
                      "result": text if ok else "boom", "usage": {"inputTokens": 1}}))
