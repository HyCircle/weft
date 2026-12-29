"""Pi 原生扩展包的端到端测试:走本机 @earendil-works/pi-coding-agent 运行时与 fake_cli.py。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FAKE_CLI = Path(__file__).resolve().parent / "fake_cli.py"


def _find_pi_index_js() -> Path | None:
    if not shutil.which("node"):
        return None
    pi_bin = shutil.which("pi")
    if not pi_bin:
        return None
    cur = Path(pi_bin).resolve()  # npm 在 Linux、macOS 上建软链,在 Windows 上建 .cmd,包在旁边的 node_modules 里
    for parent in (cur, *cur.parents, cur.parent / "node_modules/@earendil-works/pi-coding-agent"):
        pkg = parent / "package.json"
        if pkg.is_file():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if data.get("name") == "@earendil-works/pi-coding-agent":
                entry = parent / "dist" / "index.js"
                return entry if entry.is_file() else None
    return None


PI_INDEX = _find_pi_index_js()

JS_HARNESS = r"""
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const pi = await import(pathToFileURL(process.env.PI_INDEX_JS).href);
pi.initTheme();
const repoRoot = process.env.WEFT_REPO_ROOT;
const work = process.env.TEST_WORK_DIR;
const agentDir = join(work, "agent");
mkdirSync(agentDir, { recursive: true });

// 1. 非工作流 git 仓:扩展保持静默
{
  const plainRepo = join(work, "plain");
  mkdirSync(plainRepo);
  execFileSync("git", ["init", "-q"], { cwd: plainRepo });
  const sm = pi.SettingsManager.inMemory({ packages: [repoRoot] });
  const loader = new pi.DefaultResourceLoader({ cwd: plainRepo, agentDir, settingsManager: sm });
  await loader.reload();
  assert.deepEqual(loader.getExtensions().errors, []);
  const { session } = await pi.createAgentSession({
    cwd: plainRepo, agentDir, resourceLoader: loader,
    sessionManager: pi.SessionManager.inMemory(plainRepo), settingsManager: sm,
  });
  await session.bindExtensions({});
  assert.deepEqual(session.getActiveToolNames().filter((n) => n.startsWith("weft_") || n === "grill_ask"), []);
  assert.deepEqual(session.extensionRunner.getRegisteredCommands().map((c) => c.name), ["weft"]);
}

// 2. 工作流仓(含未信任仓检查 + 按 frontmatter name 去重 + L1/L2 全链路)
{
  const wfRepo = join(work, "wf");
  mkdirSync(wfRepo);
  execFileSync("git", ["init", "-q"], { cwd: wfRepo });
  execFileSync("git", ["config", "user.email", "t@t"], { cwd: wfRepo });
  execFileSync("git", ["config", "user.name", "t"], { cwd: wfRepo });
  writeFileSync(join(wfRepo, "app.py"), "x = 1\n");
  execFileSync("git", ["add", "."], { cwd: wfRepo });
  execFileSync("git", ["commit", "-qm", "init"], { cwd: wfRepo });
  execFileSync(process.env.WEFT_CMD, ["init", wfRepo, "--backends", "codex,pi"], { cwd: wfRepo });
  writeFileSync(
    join(wfRepo, ".workflow/workflow.env"),
    'WF_TEST_CMD="true"\nWF_WORKER_MODEL="claude/w1"\nWF_REVIEW_MODEL="codex/r1"\nWF_REMINDER="用中文回答"\n',
  );

  // 在 .agents/skills 下放一个目录名与声明 name 不同的技能，验证按 frontmatter name 去重不漏技能、不报重名
  const customDir = join(wfRepo, ".agents/skills/custom-alias");
  mkdirSync(customDir, { recursive: true });
  writeFileSync(join(customDir, "SKILL.md"), "---\nname: custom-alias\ndescription: demo\n---\nbody\n");

  // 2a. 未获项目信任时保持静默
  {
    const smUntrusted = pi.SettingsManager.inMemory({ packages: [repoRoot] });
    smUntrusted.setProjectTrusted(false);
    const loaderU = new pi.DefaultResourceLoader({
      cwd: wfRepo, agentDir, settingsManager: smUntrusted,
    });
    await loaderU.reload();
    const { session: su } = await pi.createAgentSession({
      cwd: wfRepo, agentDir, resourceLoader: loaderU,
      sessionManager: pi.SessionManager.inMemory(wfRepo), settingsManager: smUntrusted,
    });
    await su.bindExtensions({});
    assert.deepEqual(su.getActiveToolNames().filter((n) => n.startsWith("weft_") || n === "grill_ask"), []);
    const basU = await su.extensionRunner.emitBeforeAgentStart(
      { messageType: "user", prompt: "hi" },
      { cwd: wfRepo, selectedTools: [], sections: {} },
    );
    assert.equal(basU.systemPromptOptions.sections.weft, undefined);
    assert.equal(basU.messages?.length ?? 0, 0);
  }

  // 2b. 受信任工作流仓
  const sm = pi.SettingsManager.inMemory({ packages: [repoRoot] });
  const loader = new pi.DefaultResourceLoader({ cwd: wfRepo, agentDir, settingsManager: sm });
  await loader.reload();
  assert.deepEqual(loader.getExtensions().errors, []);
  assert.deepEqual(loader.getSkills().diagnostics, []);
  const skillNames = loader.getSkills().skills.map((s) => s.name);
  for (const expected of ["lead", "grill", "finishing", "cleaning", "holistic", "custom-alias"]) {
    assert.ok(skillNames.includes(expected), `missing skill ${expected}`);
  }

  const { session } = await pi.createAgentSession({
    cwd: wfRepo, agentDir, resourceLoader: loader,
    sessionManager: pi.SessionManager.inMemory(wfRepo), settingsManager: sm,
  });
  await session.bindExtensions({});
  const runner = session.extensionRunner;
  const activeTools = session.getActiveToolNames();
  for (const name of ["weft_run", "weft_review", "weft_ask", "grill_ask"]) {
    assert.ok(activeTools.includes(name), `missing tool ${name}`);
  }
  const cmdNames = runner.getRegisteredCommands().map((c) => c.name);
  for (const name of ["weft", "lead", "grill", "finishing", "cleaning", "holistic"]) {
    assert.ok(cmdNames.includes(name), `missing command ${name}`);
  }

  const sessionId = session.sessionManager.getSessionId();
  const notesDir = join(wfRepo, ".workflow/scratchpad", sessionId);
  mkdirSync(notesDir, { recursive: true });
  writeFileSync(join(notesDir, "notes.md"), "# notes\n");

  // before_agent_start 注入 sections.weft 与当轮不可见 WF_REMINDER（不改写旧消息）
  const bas = await runner.emitBeforeAgentStart(
    { messageType: "user", prompt: "hello" },
    { cwd: wfRepo, selectedTools: [], sections: {} },
  );
  assert.ok(bas.systemPromptOptions.sections.weft?.includes(sessionId));
  assert.ok(bas.systemPromptOptions.sections.weft?.includes("少即是多"));
  assert.ok(bas.systemPromptOptions.sections.weft?.includes("notes.md"));
  assert.ok(
    bas.messages?.some((m) => m.customType === "weft-reminder" && m.display === false && String(m.content).includes("用中文回答")),
    "WF_REMINDER should be attached as hidden custom message on user turn",
  );

  // 一次性模式(print):在前台等完,直接返回完整回复
  const briefPath = join(notesDir, "WO-current.md");
  writeFileSync(briefPath, "目标：测试改 app.py\n");
  const weftRunTool = runner.getToolDefinition("weft_run");
  const toolCtx = {
    cwd: wfRepo, hasUI: false, mode: "print", sessionManager: session.sessionManager,
    isProjectTrusted: () => true,
  };
  const runRes = await weftRunTool.execute("tc1", { brief: briefPath, review: true }, undefined, undefined, toolCtx);
  assert.ok(runRes.details.runId);
  assert.equal(runRes.details.exitCode, 0);
  assert.ok(runRes.content[0].text.includes("## worker 报告") && runRes.content[0].text.includes("## 独立审查"));

  const fakeTheme = { fg: (_c, s) => s, bg: (_c, s) => s, bold: (s) => s };
  assert.ok(weftRunTool.renderCall({ brief: briefPath, review: true }, fakeTheme, {}).render(80).length > 0);
  assert.ok(weftRunTool.renderResult(runRes, { expanded: false, isPartial: false }, fakeTheme, {}).render(80).length > 0);
  assert.ok(weftRunTool.renderResult(runRes, { expanded: true, isPartial: false }, fakeTheme, {}).render(80).length > 0);

  // AbortSignal 取消并清理子进程树
  process.env.FAKE_MODE = "sleep";
  const pidfile = join(work, "child.pid");
  process.env.FAKE_CHILD_PIDFILE = pidfile;
  const alive = (pid) => { try { process.kill(pid, 0); return true; } catch { return false; } };
  const waitFor = async (what, check) => {
    for (let i = 0; i < 100; i++) {
      if (check()) return;
      await new Promise((r) => setTimeout(r, 100));
    }
    assert.fail(`等不到: ${what}`);
  };
  const childStarted = () => existsSync(pidfile) && readFileSync(pidfile, "utf-8") !== "";
  const ac = new AbortController();
  const aborting = weftRunTool.execute("tc2", { brief: briefPath }, ac.signal, undefined, toolCtx);
  await waitFor("外呼的子进程启动", childStarted);
  ac.abort();
  const abortRes = await aborting;
  delete process.env.FAKE_MODE;
  assert.equal(abortRes.details.stopped, true);
  assert.ok(abortRes.content[0].text.includes("已被停止"));
  await waitFor("取消后外呼的子进程退出", () => !alive(Number(readFileSync(pidfile, "utf-8"))));

  // 后台派单与压缩恢复:真实的 agent 循环,只把模型换成 Pi 自带的假模型
  const faux = await import(pathToFileURL(process.env.PI_FAUX_JS).href);
  const openWithModel = async (contextWindow, settings) => {
    const provider = faux.fauxProvider({ provider: "faux", models: [{ id: "m", contextWindow, maxTokens: 1000 }] });
    const modelRuntime = await pi.ModelRuntime.create({ agentDir });
    modelRuntime.registerNativeProvider(provider.provider);
    const settingsManager = pi.SettingsManager.inMemory({ packages: [repoRoot], ...settings });
    const resourceLoader = new pi.DefaultResourceLoader({ cwd: wfRepo, agentDir, settingsManager });
    await resourceLoader.reload();
    const opened = await pi.createAgentSession({
      cwd: wfRepo, agentDir, resourceLoader, modelRuntime, model: provider.getModel(),
      sessionManager: pi.SessionManager.inMemory(wfRepo), settingsManager,
    });
    await opened.session.bindExtensions({ mode: "rpc" });
    return { session: opened.session, provider };
  };
  const callTool = (name, args) => faux.fauxAssistantMessage(faux.fauxToolCall(name, args), { stopReason: "toolUse" });

  // 派单立刻结束这一轮;worker 跑完后完整回复自动送达并唤醒模型
  {
    const { session: s, provider } = await openWithModel(200000, {});
    const requests = [];
    const answer = (context) => {
      requests.push(JSON.stringify(context.messages));
      return requests.length === 1 ? callTool("weft_run", { brief: briefPath }) : faux.fauxAssistantMessage("好");
    };
    provider.setResponses(Array(10).fill(answer));
    process.env.FAKE_TEXT = "后台报告正文";
    await s.prompt("派单");
    delete process.env.FAKE_TEXT;
    assert.equal(requests.length, 2);
    assert.ok(requests[1].includes("已在后台启动") && !requests[1].includes("后台报告正文"));
    await waitFor("后台回复唤醒模型", () => requests.length === 3);
    assert.ok(requests[2].includes("后台报告正文"));
    await waitFor("唤醒的这一轮结束", () => s.isIdle);

    // 模型在忙时外呼结束,用户又按 Esc 中断:报告不丢,答完后照样送达
    requests.length = 0;
    let turn = 0;
    provider.setResponses(Array(10).fill((context) => {
      requests.push(JSON.stringify(context.messages));
      turn += 1;
      if (turn === 1) return callTool("weft_run", { brief: briefPath });
      if (turn === 2) return callTool("bash", { command: "sleep 30" });
      return faux.fauxAssistantMessage("好");
    }));
    process.env.FAKE_TEXT = "忙时完成的报告";
    const busyTurn = s.prompt("派单后接着干");
    await waitFor("模型在跑长命令", () => turn === 2);
    delete process.env.FAKE_TEXT;
    await new Promise((r) => setTimeout(r, 2500));
    s.clearQueue();
    await s.abort();
    await busyTurn;
    await waitFor("中断后报告送达", () => requests.at(-1).includes("忙时完成的报告"));
    await waitFor("唤醒的这一轮结束", () => s.isIdle);
    provider.setResponses(Array(10).fill(answer));

    // 会话关闭时停掉还在跑的外呼
    process.env.FAKE_MODE = "sleep";
    writeFileSync(pidfile, "");
    requests.length = 0;
    await s.prompt("再派一单");
    await waitFor("外呼的子进程启动", childStarted);
    delete process.env.FAKE_MODE;
    await s.extensionRunner.emit({ type: "session_shutdown", reason: "quit" });
    await waitFor("关闭后外呼的子进程退出", () => !alive(Number(readFileSync(pidfile, "utf-8"))));
  }

  // 长任务中途自动压缩后,紧接着的那次请求就带上恢复提示
  {
    const { session: s, provider } = await openWithModel(16000, {
      compaction: { enabled: true, reserveTokens: 3000, keepRecentTokens: 300 },
    });
    const dir = join(wfRepo, ".workflow/scratchpad", s.sessionManager.getSessionId());
    const requests = [];
    let compactedAt = -1;
    s.subscribe((e) => { if (e.type === "compaction_end" && e.result && compactedAt < 0) compactedAt = requests.length; });
    provider.setResponses(Array(20).fill((context) => {
      const text = JSON.stringify(context.messages);
      if (!text.includes("少即是多")) return faux.fauxAssistantMessage("摘要"); // 压缩用的摘要请求
      requests.push(text);
      if (requests.length > 1) return faux.fauxAssistantMessage("完成");
      mkdirSync(dir, { recursive: true });
      writeFileSync(join(dir, "notes.md"), "# notes\n");
      return callTool("read", { path: join(work, "big.txt") });
    }));
    writeFileSync(join(work, "big.txt"), `${"x".repeat(80)}\n`.repeat(600));
    await s.prompt("开始长任务");
    assert.equal(compactedAt, 1, "应在第一次请求之后压缩");
    assert.ok(requests[1].includes("会话刚完成压缩"));
  }

  // grill_ask: 非 TUI 降级 + TUI 交互（含缺 recommended 时 A 键不得误选首项）
  const grillTool = runner.getToolDefinition("grill_ask");
  const sampleQuestions = [
    {
      id: "1", title: "路线", question: "选哪个方案？",
      options: [
        { id: "a", label: "同仓薄包", recommended: true },
        { id: "b", label: "独立重写" },
      ],
      recommendation: "避免双份维护",
    },
    {
      id: "2", title: "状态栏", question: "是否显示归档数？",
      options: [{ id: "y", label: "显示", recommended: true }, { id: "n", label: "不显示" }],
    },
  ];
  const fallbackRes = await grillTool.execute("g0", { questions: sampleQuestions }, undefined, undefined, toolCtx);
  assert.ok(fallbackRes.content[0].text.includes("plain text"));

  const runTuiKeys = async (questions, keys) => {
    const tuiCtx = {
      cwd: wfRepo, hasUI: true, mode: "tui", sessionManager: session.sessionManager,
      isProjectTrusted: () => true,
      ui: {
        custom: (factory) => new Promise((resolve) => {
          const fakeTui = { requestRender() {}, terminal: { rows: 40, columns: 80 } };
          const comp = factory(fakeTui, fakeTheme, {}, resolve);
          assert.ok(comp.render(80).length > 0);
          for (const k of keys) {
            comp.handleInput(k);
            comp.render(80);
          }
        }),
      },
    };
    return grillTool.execute("g1", { questions }, undefined, undefined, tuiCtx);
  };

  const acceptedAll = await runTuiKeys(sampleQuestions, ["A"]);
  assert.equal(acceptedAll.details.cancelled, false);
  assert.equal(acceptedAll.details.answers.length, 2);
  assert.equal(acceptedAll.details.answers[0].optionId, "a");

  // 第 1 题改选 b 并附评价,再按 A:只有没选的第 2 题采纳推荐,评价原样交给模型
  const mixed = await runTuiKeys(sampleQuestions, ["\x1b[B", "c", ..."先试两周", "\r", "A"]);
  assert.match(mixed.content[0].text, /选择 \[b\] 独立重写；用户评价：先试两周/);
  assert.match(mixed.content[0].text, /选择 \[y\] 显示（推荐项）/);

  // 提交页写总评;中途退出时已填的内容不丢,并说明没有提交
  const overall = await runTuiKeys(sampleQuestions, ["\r", "\r", "c", ..."整体可以", "\r", "\r"]);
  assert.match(overall.content[0].text, /用户总评：整体可以/);
  const quit = await runTuiKeys(sampleQuestions, ["\r", "c", ..."先试试", "\x1b", "\x1b"]);
  assert.equal(quit.details.cancelled, true);
  assert.match(quit.content[0].text, /没有提交[\s\S]*选择 \[a\] 同仓薄包[\s\S]*用户评价：先试试/);

  // 缺 recommended 字段时按 A 不得提交，按 Esc 才取消
  const noRecQuestions = [
    {
      id: "1", title: "节奏", question: "现在执行还是先等？",
      options: [{ id: "now", label: "执行" }, { id: "wait", label: "等一轮" }],
      recommendation: "建议等一轮",
    },
  ];
  const noRecRes = await runTuiKeys(noRecQuestions, ["A", "\x1b"]);
  assert.equal(noRecRes.details.cancelled, true);

  // 3. WF_CHILD=1 完全静默
  process.env.WF_CHILD = "1";
  const smChild = pi.SettingsManager.inMemory({ packages: [repoRoot] });
  const loaderChild = new pi.DefaultResourceLoader({ cwd: wfRepo, agentDir, settingsManager: smChild });
  await loaderChild.reload();
  const { session: childSession } = await pi.createAgentSession({
    cwd: wfRepo, agentDir, resourceLoader: loaderChild,
    sessionManager: pi.SessionManager.inMemory(wfRepo), settingsManager: smChild,
  });
  await childSession.bindExtensions({});
  assert.deepEqual(childSession.getActiveToolNames().filter((n) => n.startsWith("weft_") || n === "grill_ask"), []);
  assert.deepEqual(childSession.extensionRunner.getRegisteredCommands().map((c) => c.name), []);
}
"""


@pytest.mark.skipif(PI_INDEX is None, reason="本机未安装 npm 版 @earendil-works/pi-coding-agent 或 node")
def test_pi_package_end_to_end(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("cursor-agent", "claude", "codex", "pi", "agy"):
        if os.name == "nt":
            (bin_dir / f"{name}.cmd").write_text(f'@"{sys.executable}" "{FAKE_CLI}" {name} %*\n', encoding="utf-8")
        else:
            (bin_dir / name).symlink_to(FAKE_CLI)

    weft_exe = Path(sys.executable).parent / ("weft.exe" if os.name == "nt" else "weft")
    assert weft_exe.is_file(), f"找不到 venv 里的 weft: {weft_exe}"

    work = tmp_path / "work"
    work.mkdir()
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "PI_INDEX_JS": str(PI_INDEX),
        "PI_FAUX_JS": str(PI_INDEX.parents[1] / "node_modules/@earendil-works/pi-ai/dist/providers/faux.js"),
        "WEFT_REPO_ROOT": str(REPO_ROOT),
        "WEFT_CMD": str(weft_exe),
        "TEST_WORK_DIR": str(work),
        "FAKE_RECORD": str(tmp_path / "record.json"),
    }
    env.pop("WF_CHILD", None)

    proc = subprocess.run(
        ["node", "--input-type=module", "-e", JS_HARNESS],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, f"Pi E2E 失败:\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
