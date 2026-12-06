"""wf 的端到端测试:真实 wf 代码路径,只把三个模型 CLI 换成受控假程序(tests/fake_cli.py)。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from wf.agent import call
from wf.cli import main

FAKE = Path(__file__).parent / "fake_cli.py"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """把 cursor-agent / claude / codex 指向假程序;返回读取其调用记录的函数。"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("cursor-agent", "claude", "codex"):
        (bin_dir / name).symlink_to(FAKE)
    record = tmp_path / "record.json"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_RECORD", str(record))
    return lambda: json.loads(record.read_text())


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    for cmd in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", *cmd], cwd=root, check=True)
    (root / "app.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)
    monkeypatch.chdir(root)
    return root


@pytest.mark.parametrize("backend", ["cursor", "claude", "codex"])
def test_call_returns_final_reply(fake, tmp_path, monkeypatch, backend):
    monkeypatch.setenv("FAKE_TEXT", "最终报告")
    rc, text, usage = call(f"{backend}/m1", "提示词全文", log=tmp_path / "a.log", cwd=tmp_path)
    assert (rc, text) == (0, "最终报告")
    assert usage
    rec = fake()
    prompt_seen = rec["stdin"] if backend != "cursor" else rec["argv"][rec["argv"].index("-p") + 1]
    assert prompt_seen == "提示词全文"


def test_read_only_and_write_flags(fake, tmp_path):
    call("claude/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert "--disallowedTools" in fake()["argv"]
    call("claude/m", "p", log=tmp_path / "a.log", cwd=tmp_path, write=True)
    assert "--disallowedTools" not in fake()["argv"]
    call("cursor/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert "ask" in fake()["argv"] and "--force" not in fake()["argv"]


@pytest.mark.parametrize("backend", ["cursor", "codex"])
def test_agent_error_and_missing_result(fake, tmp_path, monkeypatch, backend):
    monkeypatch.setenv("FAKE_MODE", "error")
    rc, text, _ = call(f"{backend}/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 3 and "AGENT-ERROR" in text
    monkeypatch.setenv("FAKE_MODE", "none")
    rc, text, _ = call(f"{backend}/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 4 and "AGENT-NO-RESULT" in text and "half-line" in text


def test_timeout_kills_process_tree(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "sleep")
    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CHILD_PIDFILE", str(pidfile))
    start = time.time()
    rc, _, _ = call("cursor/m", "p", log=tmp_path / "a.log", cwd=tmp_path, timeout=1)
    assert rc == 124 and time.time() - start < 10
    child = int(pidfile.read_text())
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)


def test_unknown_backend_and_missing_cli(tmp_path, monkeypatch):
    assert call("gemini/m", "p", log=tmp_path / "a.log", cwd=tmp_path)[0] == 3
    monkeypatch.setenv("PATH", str(tmp_path))
    rc, text, _ = call("codex/m", "p", log=tmp_path / "a.log", cwd=tmp_path)
    assert rc == 3 and "找不到 codex" in text


def _setup_workflow(repo: Path, test_cmd: str) -> Path:
    wf = repo / ".workflow"
    (wf / "decisions").mkdir(parents=True)
    (wf / "workflow.env").write_text(
        f'WF_TEST_CMD="{test_cmd}"\nWF_WORKER_MODEL="cursor/w"   # 注释\nWF_REVIEW_MODEL="claude/r"\n')
    brief = wf / "brief.md"
    brief.write_text("目标：改 app.py\n")
    return brief


def test_run_with_review_reports_overreach_and_tests(fake, repo, monkeypatch, capsys):
    brief = _setup_workflow(repo, "exit 3")
    # 派单前就存在的 ADR 改动不算 worker 越界
    (repo / ".workflow/decisions/0001-a.md").write_text("负责人刚写的\n")
    (repo / ".workflow/decisions/ab c.md").write_text("也是派单前就有的\n")
    monkeypatch.setenv("FAKE_TEXT", "报告正文")
    monkeypatch.setenv("FAKE_TOUCH", "app.py,AGENTS.md,.workflow/decisions/ab c.md")
    rc = main(["run", str(brief), "--review"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "越界改动(负责人著作的文件): .workflow/decisions/ab c.md, AGENTS.md\n" in out
    assert "失败(退出码 3)" in out
    assert "report: cursor/w · 退出码 0" in out and "review: claude/r · 退出码 0" in out
    run_dir = next((repo / ".workflow/scratchpad/runs").iterdir())
    for name in ("brief.md", "report.md", "review.md", "test.log", "summary.md", ".done", "report.log"):
        assert (run_dir / name).exists(), name
    prompt = (run_dir / "review-prompt.md").read_text()
    assert "少即是多" in prompt and prompt.endswith("目标：改 app.py\n")
    assert "exit 3" in (run_dir / "report-prompt.md").read_text()


def test_run_failure_exit_code_and_review_only(fake, repo, monkeypatch, capsys):
    brief = _setup_workflow(repo, "true")
    monkeypatch.setenv("FAKE_MODE", "error")
    assert main(["run", str(brief)]) == 2
    monkeypatch.delenv("FAKE_MODE")
    out = capsys.readouterr().out
    assert "测试与审查: 未运行" in out
    assert main(["review", str(brief), "--model", "codex/x"]) == 0
    out = capsys.readouterr().out
    assert "review: codex/x" in out and "wf review 不跑测试" in out and "report:" not in out.split("═══")[-1]
    run_dir = sorted((repo / ".workflow/scratchpad/runs").iterdir())[-1]
    assert not (run_dir / "test.log").exists()


def test_config_keeps_inner_quotes(repo):
    from wf.cli import _config
    (repo / ".workflow").mkdir()
    (repo / ".workflow/workflow.env").write_text(
        "WF_TEST_CMD='Rscript -e \"devtools::test()\"'  # 注释\n"
        'WF_WORKER_MODEL="cursor/w"\nWF_REVIEW_MODEL=claude/r  # 注释\n# WF_X="y"\n'
        'WF_REMINDER="搜 #123 前先说结论"  # 注释\nWF_EMPTY=""\n')
    cfg = _config(repo)
    assert cfg == {"WF_TEST_CMD": 'Rscript -e "devtools::test()"', "WF_WORKER_MODEL": "cursor/w",
                   "WF_REVIEW_MODEL": "claude/r", "WF_REMINDER": "搜 #123 前先说结论", "WF_EMPTY": ""}


def test_ask_role_alias_and_out(fake, repo, monkeypatch):
    _setup_workflow(repo, "true")
    (repo / "p.md").write_text("问题")
    monkeypatch.setenv("FAKE_TEXT", "回答")
    assert main(["ask", "review", "p.md", "--out", "o/r.md"]) == 0
    assert (repo / "o/r.md").read_text() == "回答\n"
    assert fake()["argv"][0].endswith("claude")


def test_init_projects_kit_entries_and_exclude(repo, capsys):
    (repo / ".agents/skills/mine").mkdir(parents=True)  # 项目自有技能
    (repo / ".agents/skills/mine/SKILL.md").write_text("项目技能\n")
    (repo / ".agents/skills/grill").mkdir()  # 与 kit 技能同名
    (repo / ".claude").mkdir()
    (repo / ".claude/skills").symlink_to("../.workflow/kit/skills")  # 旧版整目录入口
    (repo / ".claude/settings.local.json").write_text(json.dumps(
        {"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "other"}]}]}}))
    (repo / ".workflow/skills/eval-run").mkdir(parents=True)  # 项目技能
    (repo / ".workflow/skills/eval-run/SKILL.md").write_text("评测技能\n")
    assert main(["init", str(repo), "--backends", "cc,codex,cursor"]) == 0
    (repo / ".claude/skills/gone").symlink_to("../../.workflow/kit/skills/gone")  # kit 里已删掉的技能
    assert main(["init", str(repo), "--backends", "cc,codex,cursor"]) == 0
    assert (repo / ".workflow/kit/skills/planner/SKILL.md").is_file()
    assert (repo / ".workflow/workflow.env").is_file() and (repo / "AGENTS.md").is_file()
    claude = repo / ".claude/skills"
    assert not claude.is_symlink() and not (claude / "gone").is_symlink()
    assert os.readlink(claude / "holistic") == "../../.workflow/kit/skills/holistic"
    assert (claude / "holistic/SKILL.md").is_file()
    agents = repo / ".agents/skills"
    assert (agents / "mine/SKILL.md").read_text() == "项目技能\n"
    assert not (agents / "grill").is_symlink() and (agents / "planner/SKILL.md").is_file()
    for entry in (claude, agents):
        assert os.readlink(entry / "eval-run") == "../../.workflow/skills/eval-run"
        assert (entry / "eval-run/SKILL.md").read_text() == "评测技能\n"
    out = capsys.readouterr().out
    assert "grill 已被占用" in out and "gone 已移除" in out
    # hook 登记:重跑不重复,配置里原有内容保留
    cc = json.loads((repo / ".claude/settings.local.json").read_text())
    assert cc["permissions"] == {"allow": ["Bash(ls)"]}
    starts = [h["command"] for g in cc["hooks"]["SessionStart"] for h in g["hooks"]]
    assert starts[0] == "other" and len(starts) == 2 and starts[1].endswith(" hook session-start")
    assert [h["command"] for g in cc["hooks"]["UserPromptSubmit"] for h in g["hooks"]][0].endswith(" hook prompt")
    codex = json.loads((repo / ".codex/hooks.json").read_text())
    (start,) = [h for g in codex["hooks"]["SessionStart"] for h in g["hooks"]]
    assert start["command"].endswith(" hook session-start") and start["additionalContextLimit"] > 2500
    exclude = (repo / ".git/info/exclude").read_text()
    assert exclude.count("ai-workflow BEGIN") == 1
    for line in ("/.workflow/kit/", "/.workflow/workflow.env", "/.cursor/", "/.codex/hooks.json", "/.claude/"):
        assert f"{line}\n" in exclude, line
    assert main(["init", str(repo), "--no-track", "--backends", "cc,codex,cursor"]) == 0
    (repo / ".workflow/skills/new-one").mkdir()
    assert main(["init", str(repo)]) == 0  # 裸跑沿用已装的模式与后端
    exclude = (repo / ".git/info/exclude").read_text()
    assert "/.workflow/\n" in exclude and "/.workflow/kit/" not in exclude and "/.codex/hooks.json\n" in exclude
    assert (agents / "new-one").is_symlink() and (claude / "new-one").is_symlink()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout
    assert status == ""


def test_module_entry_point():
    out = subprocess.run([sys.executable, "-m", "wf", "--help"], capture_output=True, text=True,
                         cwd=Path(__file__).parent.parent)
    assert out.returncode == 0 and "review" in out.stdout


def test_overreach_detected_when_workflow_files_are_git_ignored(fake, repo, monkeypatch, capsys):
    """no-track 模式下 .workflow/ 与 AGENTS.md 被 git 忽略,越界检查仍要看到 worker 的改动。"""
    brief = _setup_workflow(repo, "true")
    (repo / ".workflow/decisions/0001-a.md").write_text("已有决定\n")
    (repo / ".git/info/exclude").write_text("/.workflow/\n/AGENTS.md\n")
    monkeypatch.setenv("FAKE_TOUCH", ".workflow/decisions/0001-a.md")
    main(["run", str(brief)])
    assert "越界改动(负责人著作的文件): .workflow/decisions/0001-a.md\n" in capsys.readouterr().out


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
    (session / "notes.md").write_text("目标:修缓存\n")
    out = _hook(monkeypatch, capsys, "session-start", data)
    assert f"先读 `.workflow/scratchpad/{sid}/notes.md`" in out and "目标:修缓存" not in out  # 只给路径,不贴全文
    assert out.rstrip().endswith((repo / ".workflow/kit/discipline.md").read_text().rstrip())
    # 每轮提醒:模板里 WF_REMINDER 为空,不输出
    assert _hook(monkeypatch, capsys, "prompt", {"cwd": str(repo), "prompt": "hi"}) == ""
    env = repo / ".workflow/workflow.env"
    env.write_text(env.read_text().replace('WF_REMINDER=""', 'WF_REMINDER="全程用中文交流；先说结论。"  # 注释'))
    assert _hook(monkeypatch, capsys, "prompt", {"cwd": str(repo), "prompt": "hi"}) == "全程用中文交流；先说结论。\n"


def test_hook_registration_keeps_other_hooks_and_quotes_path(repo, tmp_path):
    from wf.install import _hooks
    path = repo / "settings.json"
    other = {"type": "command", "command": "project-tool hook session-start"}
    path.write_text(json.dumps({"hooks": {"SessionStart": [
        {"matcher": "resume", "hooks": [other, {"type": "command", "command": "/old/bin/wf hook session-start"}]}]}}))
    wf = tmp_path / "my tools/wf"  # 安装路径带空格
    wf.parent.mkdir()
    wf.write_text('#!/bin/sh\necho "$@"\n')
    wf.chmod(0o755)
    _hooks(repo, "settings.json", str(wf), codex=False)
    _hooks(repo, "settings.json", str(wf), codex=False)
    later = {"type": "command", "command": "later-tool"}  # 排在 wf 之后的条目
    cfg = json.loads(path.read_text())
    cfg["hooks"]["UserPromptSubmit"].append({"hooks": [later]})
    path.write_text(json.dumps(cfg))
    _hooks(repo, "settings.json", str(wf), codex=False)
    assert json.loads(path.read_text())["hooks"]["UserPromptSubmit"][1] == {"hooks": [later]}
    groups = json.loads(path.read_text())["hooks"]["SessionStart"]
    # 原位替换:wf 条目留在原来的位置,其他条目位置不变
    assert groups[0]["matcher"] == "resume" and groups[0]["hooks"][0] == other and len(groups) == 1
    out = subprocess.run(["bash", "-c", groups[0]["hooks"][1]["command"]], capture_output=True, text=True).stdout
    assert out == "hook session-start\n"


def test_overreach_covers_legacy_patterns(fake, repo, monkeypatch, capsys):
    """未迁移成项目技能的旧手册仍属负责人著作的文件。"""
    brief = _setup_workflow(repo, "true")
    (repo / ".workflow/patterns").mkdir()
    (repo / ".workflow/skills/b").mkdir(parents=True)
    monkeypatch.setenv("FAKE_TOUCH", ".workflow/patterns/a.md,.workflow/skills/b/SKILL.md")
    main(["run", str(brief)])
    assert "越界改动(负责人著作的文件): .workflow/patterns/a.md, .workflow/skills/b/SKILL.md\n" in capsys.readouterr().out


def test_init_skips_tracked_hook_config_and_remembers_backends(repo, capsys):
    (repo / ".codex").mkdir()
    (repo / ".codex/hooks.json").write_text('{"hooks": {}}\n')
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "team hooks"], cwd=repo, check=True)
    assert main(["init", str(repo), "--no-track", "--backends", "codex,cursor"]) == 0
    assert "已被 git 跟踪,未登记 hook" in capsys.readouterr().out
    assert (repo / ".codex/hooks.json").read_text() == '{"hooks": {}}\n'
    assert main(["init", str(repo)]) == 0
    exclude = (repo / ".git/info/exclude").read_text()
    assert "# backends: codex,cursor\n" in exclude and "/.cursor/\n" in exclude and "/.workflow/\n" in exclude
    assert not (repo / ".claude/settings.local.json").exists()


def test_backends_inferred_from_legacy_block(repo):
    from wf.install import installed_backends, installed_track
    (repo / ".git/info/exclude").write_text(
        "# —— ai-workflow BEGIN(旧版)——\n/.workflow/\n/AGENTS.md\n/.claude/\n/.agents/\n# —— ai-workflow END ——\n")
    assert installed_backends(repo) == ["cc", "codex"] and installed_track(repo) is False
