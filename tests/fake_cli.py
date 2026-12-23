#!/usr/bin/env python3
"""假的 cursor-agent / claude / codex:按环境变量产出各自格式的输出,并记录收到的命令行与标准输入。

FAKE_MODE: ok(默认)| error | none(流截断)| sleep(派生子进程后挂起)
FAKE_SESSION: 新会话的 ID(默认 s-new;续接时沿用传入的 ID);FAKE_TEXT: 最终回复;FAKE_TOUCH: 逗号分隔的相对路径,运行时追加一行内容(模拟施工)。
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

name = Path(sys.argv[0]).name
mode = os.environ.get("FAKE_MODE", "ok")
text = os.environ.get("FAKE_TEXT", "OK")
stdin = sys.stdin.read() if name != "cursor-agent" else ""
Path(os.environ["FAKE_RECORD"]).write_text(json.dumps({"argv": sys.argv, "stdin": stdin, "child": os.environ.get("WF_CHILD")}))

for rel in filter(None, os.environ.get("FAKE_TOUCH", "").split(",")):
    with open(rel, "a") as f:
        f.write("worker 改动\n")

if name == "codex":
    session = sys.argv[-2] if "resume" in sys.argv else os.environ.get("FAKE_SESSION", "s-new")
    print(json.dumps({"type": "thread.started", "thread_id": session}), flush=True)
else:
    session = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else os.environ.get("FAKE_SESSION", "s-new")
    print(json.dumps({"type": "system", "subtype": "init", "session_id": session}), flush=True)
step = "看 app.py\n再说"
print(json.dumps({"type": "item.started", "item": {"type": "command_execution", "command": f"/bin/bash -lc '{step}'"}}
                 if name == "codex" else
                 {"type": "tool_call", "subtype": "started", "tool_call": {"shellToolCall": {"args": {"command": step}}}}
                 if name == "cursor-agent" else
                 {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": step}}]}}),
      flush=True)
print("half-line not json")
if mode == "sleep":
    child = subprocess.Popen(["sleep", "60"])
    Path(os.environ["FAKE_CHILD_PIDFILE"]).write_text(str(child.pid))
    time.sleep(60)
elif mode == "none":
    sys.exit(1)
elif name == "codex":
    if mode == "error":
        print(json.dumps({"type": "turn.failed", "error": {"message": "boom"}}))
        sys.exit(1)
    Path(sys.argv[sys.argv.index("-o") + 1]).write_text(text + "\n")
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 2}}))
else:
    ok = mode == "ok"
    print(json.dumps({"type": "result", "subtype": "success" if ok else "error", "is_error": not ok,
                      "result": text if ok else "boom", "usage": {"inputTokens": 1}}))
