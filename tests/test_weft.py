"""weft 的端到端测试:真实代码路径,只把模型 CLI 换成受控假程序(tests/fake_cli.py)。"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from weft.agent import call
from weft.cli import main

FAKE = Path(__file__).parent / "fake_cli.py"
START = 15 if os.name == "nt" else 1  # 秒,够假 CLI 启动并写出第一个动作


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """把各模型 CLI 指向假程序;返回读取其调用记录的函数。"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("cursor-agent", "claude", "codex", "pi", "agy"):
        if os.name == "nt":
            (bin_dir / f"{name}.cmd").write_text(f'@"{sys.executable}" "{FAKE}" {name} %*\n', encoding="utf-8")
        else:
            (bin_dir / name).symlink_to(FAKE)
    record = tmp_path / "record.json"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_RECORD", str(record))
    return lambda: json.loads(record.read_text(encoding="utf-8"))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    for cmd in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", *cmd], cwd=root, check=True)
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)
    monkeypatch.chdir(root)
    return root


@pytest.mark.parametrize("backend", ["cursor", "claude", "codex", "pi", "agy"])
def test_call_returns_final_reply(fake, tmp_path, monkeypatch, backend):
    monkeypatch.setenv("FAKE_TEXT", "最终报告")
    rc, text = call(f"{backend}/m1", "提示词全文", log=tmp_path / "a.log", cwd=tmp_path)
    assert (rc, text) == (0, "最终报告")
    rec = fake()
    assert rec["child"] == "1"
    prompt_seen = rec["stdin"] if backend != "cursor" else rec["argv"][rec["argv"].index("-p") + 1]
    if backend == "agy":
        prompt_seen = json.loads(prompt_seen)["message"]["content"]
    assert prompt_seen == "提示词全文"


def test_read_only_and_write_flags(fake, tmp_path):
    call("claude/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert "--disallowedTools" in fake()["argv"]
    call("claude/m", "p", log=tmp_path / "a.log", cwd=tmp_path, write=True)
    assert "--disallowedTools" not in fake()["argv"]
    call("cursor/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert "ask" in fake()["argv"] and "--force" not in fake()["argv"]
    for spec, rule in (("pi/m", "edit,write"), ("agy/m", '{"permissions": {"deny": ["write_file(*)"]}}')):
        call(spec, "p", log=tmp_path / "a.log", cwd=tmp_path)
        assert rule in fake()["argv"]
        call(spec, "p", log=tmp_path / "a.log", cwd=tmp_path, write=True)
        assert rule not in fake()["argv"]


@pytest.mark.parametrize("backend", ["cursor", "codex", "pi", "agy"])
def test_agent_error_and_missing_result(fake, tmp_path, monkeypatch, backend):
    monkeypatch.setenv("FAKE_MODE", "error")
    rc, text = call(f"{backend}/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 3 and "AGENT-ERROR: boom" in text and "看 app.py" in text
    monkeypatch.setenv("FAKE_MODE", "none")
    rc, text = call(f"{backend}/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 4 and "AGENT-NO-RESULT" in text and "half-line" in text


def test_timeout_kills_process_tree(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "sleep")
    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CHILD_PIDFILE", str(pidfile))
    start = time.time()
    rc, text = call("cursor/m", "p", log=tmp_path / "a.log", cwd=tmp_path, timeout=START)
    assert text.endswith("最后几个动作:\n- shellToolCall 看 app.py 再说")
    assert rc == 124 and time.time() - start < START + 9
    child = int(pidfile.read_text(encoding="utf-8"))
    time.sleep(0.2)
    assert not psutil.pid_exists(child)


def test_unknown_backend_and_missing_cli(tmp_path, monkeypatch):
    assert call("gemini/m", "p", log=tmp_path / "a.log", cwd=tmp_path)[0] == 3
    monkeypatch.setenv("PATH", str(tmp_path))
    rc, text = call("codex/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 3 and "找不到 codex" in text


def _setup_workflow(repo: Path, test_cmd: str) -> Path:
    wf = repo / ".workflow"
    (wf / "decisions").mkdir(parents=True)
    (wf / "workflow.env").write_text(
        f'WF_TEST_CMD="{test_cmd}"\nWF_WORKER_MODEL="cursor/w"   # 注释\nWF_REVIEW_MODEL="claude/r"\n', encoding="utf-8")
    brief = wf / "brief.md"
    brief.write_text("目标：改 app.py\n", encoding="utf-8")
    return brief


def test_run_with_review_reports_overreach_and_tests(fake, repo, monkeypatch, capsys):
    brief = _setup_workflow(repo, "exit 3")
    # 派单前就存在的 ADR 改动不算 worker 越界
    (repo / ".workflow/decisions/0001-a.md").write_text("负责人刚写的\n", encoding="utf-8")
    (repo / ".workflow/decisions/ab c.md").write_text("也是派单前就有的\n", encoding="utf-8")
    monkeypatch.setenv("FAKE_TEXT", "报告正文")
    monkeypatch.setenv("FAKE_TOUCH", "app.py,AGENTS.md,.workflow/decisions/ab c.md")
    rc = main(["run", str(brief), "--review"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "## 越界:worker 改了负责人的文件\n\n.workflow/decisions/ab c.md\nAGENTS.md\n" in out
    assert "失败(退出码 3)" in out
    assert "## worker 报告\n\n报告正文\n" in out and "## 独立审查\n\n报告正文\n" in out
    run_dir = next((repo / ".workflow/scratchpad/runs").iterdir())
    for name in ("worker.md", "review.md", "test.log", "run.json", "worker.log"):
        assert (run_dir / name).exists(), name
    prompt = (run_dir / "review-prompt.md").read_text(encoding="utf-8")
    assert "少即是多" in prompt and prompt.endswith("目标：改 app.py\n")
    assert "`git diff HEAD`" in prompt and "__" not in prompt
    assert "exit 3" in (run_dir / "worker-prompt.md").read_text(encoding="utf-8")


def test_run_failure_exit_code_and_review_only(fake, repo, monkeypatch, capsys):
    brief = _setup_workflow(repo, "true")
    monkeypatch.setenv("FAKE_MODE", "error")
    assert main(["run", str(brief), "--review"]) == 2
    monkeypatch.delenv("FAKE_MODE")
    out = capsys.readouterr().out
    assert "AGENT-ERROR: boom" in out and "独立审查" not in out
    assert not list((repo / ".workflow/scratchpad/runs").glob("*/review*"))
    assert main(["review", str(brief), "--model", "codex/x"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[1:] == ["", "OK"]  # 只有 run 目录名和回复
    run_dir = sorted((repo / ".workflow/scratchpad/runs").iterdir())[-1]
    assert not (run_dir / "test.log").exists()


def test_config_keeps_inner_quotes(repo):
    from weft.cli import _config
    (repo / ".workflow").mkdir()
    (repo / ".workflow/workflow.env").write_text(
        "WF_TEST_CMD='Rscript -e \"devtools::test()\"'  # 注释\n"
        'WF_WORKER_MODEL="cursor/w"\nWF_REVIEW_MODEL=claude/r  # 注释\n# WF_X="y"\n'
        'WF_REMINDER="搜 #123 前先说结论"  # 注释\nWF_EMPTY=""\n', encoding="utf-8")
    cfg = _config(repo)
    assert cfg == {"WF_TEST_CMD": 'Rscript -e "devtools::test()"', "WF_WORKER_MODEL": "cursor/w",
                   "WF_REVIEW_MODEL": "claude/r", "WF_REMINDER": "搜 #123 前先说结论", "WF_EMPTY": ""}


def test_ask_is_read_only_and_resumes(fake, repo, monkeypatch, capsys):
    _setup_workflow(repo, "true")
    (repo / "p.md").write_text("问题", encoding="utf-8")
    monkeypatch.setenv("FAKE_TEXT", "回答")
    assert main(["ask", "p.md"]) == 0
    first, out = _output(capsys)
    assert out.splitlines()[1:] == ["", "回答"]
    assert fake()["argv"][0].endswith("claude") and fake()["stdin"] == "只读：不改动仓库里的文件。\n\n问题" and "--disallowedTools" in fake()["argv"]
    (repo / "p.md").write_text("追问", encoding="utf-8")
    assert main(["ask", "p.md", "--resume", first.name]) == 0
    assert "s-new" in fake()["argv"] and fake()["stdin"].endswith("追问")


def test_init_projects_kit_entries_and_exclude(repo, capsys):
    (repo / ".agents/skills/mine").mkdir(parents=True)  # 项目自有技能
    (repo / ".agents/skills/mine/SKILL.md").write_text("项目技能\n", encoding="utf-8")
    (repo / ".agents/skills/grill").mkdir()  # 与 kit 技能同名
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.local.json").write_text(json.dumps(
        {"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "other"}]}]}}), encoding="utf-8")
    (repo / ".workflow/skills/eval-run").mkdir(parents=True)  # 项目技能
    (repo / ".workflow/skills/eval-run/SKILL.md").write_text("评测技能\n", encoding="utf-8")
    assert main(["init", str(repo), "--backends", "cc,codex,cursor"]) == 0
    (repo / ".claude/skills/gone").symlink_to(Path("../../.workflow/kit/skills/gone"))  # kit 里已删掉的技能
    assert main(["init", str(repo), "--backends", "cc,codex,cursor"]) == 0
    assert (repo / ".workflow/kit/skills/lead/SKILL.md").is_file()
    assert (repo / ".workflow/workflow.env").is_file() and (repo / "AGENTS.md").is_file()
    claude = repo / ".claude/skills"
    assert not claude.is_symlink() and not (claude / "gone").is_symlink()
    assert Path(os.readlink(claude / "holistic")).as_posix() == "../../.workflow/kit/skills/holistic"
    assert (claude / "holistic/SKILL.md").is_file()
    agents = repo / ".agents/skills"
    assert (agents / "mine/SKILL.md").read_text(encoding="utf-8") == "项目技能\n"
    assert not (agents / "grill").is_symlink() and (agents / "lead/SKILL.md").is_file()
    for entry in (claude, agents):
        assert Path(os.readlink(entry / "eval-run")).as_posix() == "../../.workflow/skills/eval-run"
        assert (entry / "eval-run/SKILL.md").read_text(encoding="utf-8") == "评测技能\n"
    out = capsys.readouterr().out
    assert "grill 已被占用" in out and "gone 已移除" in out
    # hook 登记:重跑不重复,配置里原有内容保留
    cc = json.loads((repo / ".claude/settings.local.json").read_text(encoding="utf-8"))
    assert cc["permissions"] == {"allow": ["Bash(ls)"]}
    starts = [h["command"] for g in cc["hooks"]["SessionStart"] for h in g["hooks"]]
    assert starts[0] == "other" and len(starts) == 2 and starts[1].endswith(" hook session-start")
    assert [h["command"] for g in cc["hooks"]["UserPromptSubmit"] for h in g["hooks"]][0].endswith(" hook prompt")
    codex = json.loads((repo / ".codex/hooks.json").read_text(encoding="utf-8"))
    (start,) = [h for g in codex["hooks"]["SessionStart"] for h in g["hooks"]]
    assert start["command"].endswith(" hook session-start") and start["additionalContextLimit"] > 2500
    exclude = (repo / ".git/info/exclude").read_text(encoding="utf-8")
    assert exclude.count("ai-workflow BEGIN") == 1
    for line in ("/.workflow/kit/", "/.workflow/workflow.env", "/.workflow/TODO.md", "/.cursor/", "/.codex/hooks.json", "/.claude/"):
        assert f"{line}\n" in exclude, line
    assert main(["init", str(repo), "--no-track", "--backends", "cc,codex,cursor"]) == 0
    (repo / ".workflow/skills/new-one").mkdir()
    assert main(["init", str(repo)]) == 0  # 裸跑沿用已装的模式与后端
    exclude = (repo / ".git/info/exclude").read_text(encoding="utf-8")
    assert "/.workflow/\n" in exclude and "/.workflow/kit/" not in exclude and "/.codex/hooks.json\n" in exclude
    assert (agents / "new-one").is_symlink() and (claude / "new-one").is_symlink()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, encoding="utf-8").stdout
    assert status == ""


def test_command_line_reads_and_writes_utf8_whatever_the_local_encoding(repo):
    """Windows 的本地编码写不出「✓」,也读不对 UTF-8 的输入;漏写 encoding 的读写在这里报错。"""
    env = {**os.environ, "PYTHONIOENCODING": "gbk", "PYTHONPATH": str(Path(__file__).parents[1])}
    wf = [sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning", "-m", "weft"]
    out = subprocess.run([*wf, "init"], cwd=repo, env=env, capture_output=True)
    assert out.returncode == 0 and "✓ 机制副本" in out.stdout.decode("utf-8")
    data = json.dumps({"session_id": "会话", "cwd": str(repo)}, ensure_ascii=False).encode("utf-8")
    out = subprocess.run([*wf, "hook", "session-start"], cwd=repo, env=env, input=data, capture_output=True)
    assert "本会话 UUID:会话。" in out.stdout.decode("utf-8")


def test_hanging_test_command_is_stopped(fake, repo, monkeypatch, capsys):
    import weft.dispatch
    brief = _setup_workflow(repo, f"'{sys.executable}' -c 'import time; print(1, flush=True); time.sleep(60)'"
                            if os.name != "nt" else "ping -n 60 127.0.0.1")
    monkeypatch.setattr(weft.dispatch, "TIMEOUT_TEST", 1)
    start = time.time()
    assert main(["run", str(brief), "--review"]) == 0
    assert "失败(超时 1 秒)" in capsys.readouterr().out and time.time() - start < 30


def test_overreach_detected_when_workflow_files_are_git_ignored(fake, repo, monkeypatch, capsys):
    """no-track 模式下 .workflow/ 与 AGENTS.md 被 git 忽略,越界检查仍要看到 worker 的改动。"""
    brief = _setup_workflow(repo, "true")
    (repo / ".workflow/decisions/0001-a.md").write_text("已有决定\n", encoding="utf-8")
    (repo / ".git/info/exclude").write_text("/.workflow/\n/AGENTS.md\n", encoding="utf-8")
    monkeypatch.setenv("FAKE_TOUCH", ".workflow/decisions/0001-a.md")
    main(["run", str(brief)])
    assert "越界:worker 改了负责人的文件\n\n.workflow/decisions/0001-a.md\n" in capsys.readouterr().out


def _hook(monkeypatch, capsys, event: str, data: dict) -> str:
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    assert main(["hook", event]) == 0
    return capsys.readouterr().out


def test_hook_injects_session_context(repo, monkeypatch, capsys):
    sid = "11111111-2222-3333-4444-555555555555"
    data = {"session_id": sid, "cwd": str(repo), "hook_event_name": "SessionStart"}
    # 不在装了工作流的仓里:什么都不注入
    assert _hook(monkeypatch, capsys, "session-start", data) == ""
    main(["init", str(repo)])
    capsys.readouterr()
    out = _hook(monkeypatch, capsys, "session-start", data)
    assert sid in out and f".workflow/scratchpad/{sid}/" in out and "少即是多" in out
    assert "已有工作笔记" not in out
    session = repo / ".workflow/scratchpad" / sid
    session.mkdir(parents=True)
    (session / "notes.md").write_text("目标:修缓存\n", encoding="utf-8")
    out = _hook(monkeypatch, capsys, "session-start", data)
    assert f"先读 `.workflow/scratchpad/{sid}/notes.md`" in out and "目标:修缓存" not in out  # 只给路径,不贴全文
    assert out.rstrip().endswith((repo / ".workflow/kit/discipline.md").read_text(encoding="utf-8").rstrip())
    # weft 外呼的 worker / 审查员不注入给负责人用的上下文
    monkeypatch.setenv("WF_CHILD", "1")
    assert _hook(monkeypatch, capsys, "session-start", data) == ""
    monkeypatch.delenv("WF_CHILD")
    # 每轮提醒:模板里 WF_REMINDER 为空,不输出
    assert _hook(monkeypatch, capsys, "prompt", {"cwd": str(repo), "prompt": "hi"}) == ""
    env = repo / ".workflow/workflow.env"
    env.write_text(env.read_text(encoding="utf-8").replace('WF_REMINDER=""', 'WF_REMINDER="全程用中文交流；先说结论。"  # 注释'), encoding="utf-8")
    assert _hook(monkeypatch, capsys, "prompt", {"cwd": str(repo), "prompt": "hi"}) == "全程用中文交流；先说结论。\n"


@pytest.mark.parametrize("codex", [False, True])
def test_hook_registration_keeps_other_hooks_and_runs_in_the_hosts_shell(repo, tmp_path, codex):
    from weft.install import _hooks
    path = repo / "settings.json"
    other = {"type": "command", "command": "project-tool hook session-start"}
    path.write_text(json.dumps({"hooks": {"SessionStart": [
        {"matcher": "resume", "hooks": [other, {"type": "command", "command": "/old/bin/weft hook session-start"}]}]}}), encoding="utf-8")
    exe = tmp_path / ("my tools/weft.cmd" if os.name == "nt" else "my tools/weft")  # 安装路径带空格
    exe.parent.mkdir()
    exe.write_text("@echo %*\n" if os.name == "nt" else '#!/bin/sh\necho "$@"\n', encoding="utf-8")
    exe.chmod(0o755)
    _hooks(repo, "settings.json", exe.as_posix(), codex=codex)
    _hooks(repo, "settings.json", exe.as_posix(), codex=codex)
    later = {"type": "command", "command": "later-tool"}  # 排在 weft 之后的条目
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["hooks"]["UserPromptSubmit"].append({"hooks": [later]})
    path.write_text(json.dumps(cfg), encoding="utf-8")
    _hooks(repo, "settings.json", exe.as_posix(), codex=codex)
    assert json.loads(path.read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"][1] == {"hooks": [later]}
    groups = json.loads(path.read_text(encoding="utf-8"))["hooks"]["SessionStart"]
    # 原位替换:旧路径的条目留在原来的位置,其他条目位置不变
    assert groups[0]["matcher"] == "resume" and groups[0]["hooks"][0] == other and len(groups) == 1
    if os.name != "nt":
        shell = ["bash", "-c"]
    elif codex:
        shell = ["powershell", "-NoProfile", "-Command"]
    else:
        shell = [Path(shutil.which("git")).parents[1] / "bin/bash.exe", "-c"]
    out = subprocess.run([*shell, groups[0]["hooks"][1]["command"]], capture_output=True, encoding="utf-8").stdout
    assert out == "hook session-start\n"


def test_overreach_covers_legacy_patterns(fake, repo, monkeypatch, capsys):
    """未迁移成项目技能的旧手册仍属负责人著作的文件。"""
    brief = _setup_workflow(repo, "true")
    (repo / ".workflow/patterns").mkdir()
    (repo / ".workflow/skills/b").mkdir(parents=True)
    monkeypatch.setenv("FAKE_TOUCH", ".workflow/patterns/a.md,.workflow/skills/b/SKILL.md")
    main(["run", str(brief)])
    assert "越界:worker 改了负责人的文件\n\n.workflow/patterns/a.md\n.workflow/skills/b/SKILL.md\n" in capsys.readouterr().out


def test_init_skips_tracked_hook_config_and_remembers_backends(repo, capsys):
    (repo / ".codex").mkdir()
    (repo / ".codex/hooks.json").write_text('{"hooks": {}}\n', encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "team hooks"], cwd=repo, check=True)
    assert main(["init", str(repo), "--no-track", "--backends", "codex,cursor"]) == 0
    assert "已被 git 跟踪,未登记 hook" in capsys.readouterr().out
    assert (repo / ".codex/hooks.json").read_text(encoding="utf-8") == '{"hooks": {}}\n'
    assert main(["init", str(repo)]) == 0
    exclude = (repo / ".git/info/exclude").read_text(encoding="utf-8")
    assert "# backends: codex,cursor\n" in exclude and "/.cursor/\n" in exclude and "/.workflow/\n" in exclude
    assert not (repo / ".claude/settings.local.json").exists()


def test_init_in_a_linked_worktree(repo, tmp_path):
    tree = tmp_path / "tree"
    subprocess.run(["git", "worktree", "add", "-q", str(tree)], cwd=repo, check=True)
    assert main(["init", str(tree), "--no-track", "--backends", "cc,codex"]) == 0
    assert main(["init", str(tree)]) == 0  # 裸跑沿用已装的模式与后端
    status = subprocess.run(["git", "status", "--porcelain"], cwd=tree, capture_output=True, encoding="utf-8").stdout
    assert status == "" and (tree / ".agents/skills/lead/SKILL.md").is_file()


def test_init_pi_backend_skips_symlinks_and_hooks(repo):
    assert main(["init", "--backends", "pi"]) == 0
    assert (repo / ".workflow/kit/discipline.md").is_file()
    assert not (repo / ".claude").exists() and not (repo / ".agents").exists() and not (repo / ".codex").exists()
    assert main(["init"]) == 0  # 裸跑沿用 pi 后端,不冒出 .claude
    assert not (repo / ".claude").exists()


def test_switching_to_pi_keeps_existing_local_entries_excluded(repo):
    assert main(["init", "--backends", "cc,codex,cursor"]) == 0
    assert main(["init", "--backends", "pi"]) == 0
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, encoding="utf-8").stdout
    assert ".claude" not in status and ".agents" not in status and ".codex/hooks.json" not in status


def _output(capsys) -> tuple[Path, str]:
    out = capsys.readouterr().out
    return Path.cwd() / ".workflow/scratchpad/runs" / out.split("run: ")[1].split("(")[0], out


@pytest.mark.parametrize("backend", [
    pytest.param("cursor", marks=pytest.mark.skipif(os.name == "nt", reason="提示词走命令行参数,Windows 上不支持")),
    "claude", "codex", "pi", "agy"])
def test_resume_continues_recorded_session(fake, repo, monkeypatch, capsys, backend):
    brief = _setup_workflow(repo, "true")
    assert main(["review", str(brief), "--model", f"{backend}/m9"]) == 0
    first, _ = _output(capsys)
    note = repo / "note.md"
    note.write_text("第 1 条已改\n", encoding="utf-8")
    assert main(["review", str(note), "--resume", first.name]) == 0  # 目录名也可以
    second, out = _output(capsys)
    argv = fake()["argv"]
    assert "s-new" in argv and "m9" in argv
    prompt = (second / "review-prompt.md").read_text(encoding="utf-8")
    assert "复审" in prompt and prompt.endswith("第 1 条已改\n") and "少即是多" not in prompt
    assert main(["review", str(note), "--resume", str(second)]) == 0  # 续接过的还能再续接


def test_resume_worker_after_timeout_or_stop(fake, repo, monkeypatch, capsys):
    import weft.dispatch
    brief = _setup_workflow(repo, "true")
    monkeypatch.setattr(weft.dispatch, "TIMEOUT", START)
    monkeypatch.setenv("FAKE_MODE", "sleep")
    monkeypatch.setenv("FAKE_CHILD_PIDFILE", str(repo.parent / "pid"))
    assert main(["run", str(brief), "--model", "claude/w"]) == 2
    first, out = _output(capsys)
    assert "AGENT-TIMEOUT" in out
    monkeypatch.delenv("FAKE_MODE")
    assert main(["run", str(brief), "--resume", str(first)]) == 0
    assert "s-new" in fake()["argv"] and "接下来要做的" in fake()["stdin"]
    (first / "worker.md").unlink()  # 中途被停掉,没有写出回复,仍能续接
    assert main(["run", str(brief), "--resume", str(first)]) == 0


@pytest.mark.skipif(os.name == "nt", reason="Windows 上结束进程不给它清理的机会,见 ADR-0002")
def test_terminating_wf_stops_the_agent(fake, repo, monkeypatch):
    brief = _setup_workflow(repo, "true")
    pidfile = repo.parent / "pid"
    monkeypatch.setenv("FAKE_MODE", "sleep")
    monkeypatch.setenv("FAKE_CHILD_PIDFILE", str(pidfile))
    # 连同进程组一起结束时,uv run 会把信号再转发一遍,第二次不能打断清理
    p = subprocess.Popen(["uv", "run", "--project", str(Path(__file__).parents[1]), "weft", "run", str(brief)],
                         start_new_session=True, stdout=subprocess.DEVNULL)
    while not (pidfile.exists() and pidfile.read_text(encoding="utf-8")):
        time.sleep(0.05)
    os.killpg(p.pid, signal.SIGTERM)
    p.wait(timeout=10)
    time.sleep(0.2)
    assert not psutil.pid_exists(int(pidfile.read_text(encoding="utf-8")))


def test_resume_refuses_unusable_input(fake, repo, capsys):
    brief = _setup_workflow(repo, "true")
    assert main(["review", str(brief)]) == 0
    run_dir, _ = _output(capsys)
    for argv, message in ((["review", str(brief), "--resume", "no-such"], "找不到这次运行"),
                          (["run", str(brief), "--resume", str(run_dir)], "没有可续接的 worker 会话"),
                          (["review", str(brief), "--resume", str(run_dir), "--model", "codex/x"], "不能再指定")):
        with pytest.raises(SystemExit, match=message):
            main(argv)


def test_review_in_repo_without_commits(fake, tmp_path, monkeypatch, capsys):
    root = tmp_path / "new"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    monkeypatch.chdir(root)
    brief = _setup_workflow(root, "true")
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=root, check=True)
    assert main(["review", str(brief)]) == 0
    run_dir, out = _output(capsys)
    assert (run_dir / "review.md").is_file()


def test_log_tells_running_finished_and_stopped(fake, repo, capsys):
    brief = _setup_workflow(repo, "true")
    main(["review", str(brief)])
    run_dir, _ = _output(capsys)

    def log() -> str:
        assert main(["log", run_dir.name]) == 0
        return capsys.readouterr().out

    old = time.time() - 600
    os.utime(run_dir / "review.log", (old, old))
    assert "review 运行中" in (out := log()) and "最近一次动静在 10 分钟前" in out  # 记的是本测试进程,还活着
    # worker 已写完且 test.log 正在跑时显示 test 运行中
    assert main(["run", str(brief)]) == 0
    work_dir, _ = _output(capsys)
    (work_dir / "test.log").write_text("running pytest\n", encoding="utf-8")
    assert main(["log", work_dir.name]) == 0 and capsys.readouterr().out.startswith("test 运行中:")
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    (run_dir / "run.json").write_text(json.dumps({**info, "pid": gone.pid}), encoding="utf-8")
    assert log().startswith("review 已结束\n- Bash 看 app.py 再说")
    (run_dir / "review.md").unlink()
    assert log().startswith("review 中途被停掉")
    with pytest.raises(SystemExit, match="找不到这次运行"):
        main(["log", "no-such"])


def test_add_installs_a_tool_and_keeps_a_skill_that_is_not_ours(tmp_path, monkeypatch, capsys):
    """真实的 uv 安装一个最小工具:重跑后技能跟着更新,用户自己的同名技能不动。"""
    src, home = tmp_path / "src", tmp_path / "home"
    (src / "demo/skill").mkdir(parents=True)
    (src / "demo/__init__.py").write_text("def main():\n    print('demo')\n", encoding="utf-8")
    (src / "demo/skill/SKILL.md").write_text("one", encoding="utf-8")
    (src / "pyproject.toml").write_text(
        '[project]\nname = "demo-tool"\nversion = "0.1.0"\n[project.scripts]\ndemo-tool = "demo:main"\n'
        '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'
        '[tool.hatch.build.targets.wheel]\npackages = ["demo"]\n', encoding="utf-8")
    (home / ".claude").mkdir(parents=True)
    own = home / ".codex/skills/demo-tool"
    own.mkdir(parents=True)
    cache = subprocess.run(["uv", "cache", "dir"], capture_output=True, encoding="utf-8").stdout.strip()
    for key, value in {"HOME": home, "USERPROFILE": home, "UV_CACHE_DIR": cache, "UV_TOOL_DIR": tmp_path / "tools", "UV_TOOL_BIN_DIR": tmp_path / "bin"}.items():
        monkeypatch.setenv(key, str(value))

    assert main(["add", "demo-tool", "--from", str(src)]) == 0
    skill = home / ".claude/skills/demo-tool/SKILL.md"
    assert skill.read_text(encoding="utf-8") == "one"
    assert own.is_dir() and not own.is_symlink() and "已被占用" in capsys.readouterr().out

    (src / "demo/skill/SKILL.md").write_text("two", encoding="utf-8")
    assert main(["add", "demo-tool", "--from", str(src)]) == 0
    assert skill.read_text(encoding="utf-8") == "two"
    assert subprocess.run([tmp_path / "bin/demo-tool"], capture_output=True, encoding="utf-8").stdout == "demo\n"

    with pytest.raises(SystemExit):
        main(["add", "unknown"])
