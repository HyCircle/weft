import { execFile } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { ExtensionAPI, ExtensionCommandContext } from "@earendil-works/pi-coding-agent";
import type { AutocompleteItem } from "@earendil-works/pi-tui";
import {
	countPendingArchives,
	findGitRoot,
	listRecentRuns,
	notesFilePath,
	readWorkflowEnv,
	resolveWeftCommand,
	sessionRelDir,
	type WorkflowState,
} from "./workflow.ts";

const WORKFLOW_SKILLS: Array<{ name: string; description: string }> = [
	{ name: "lead", description: "工作流：负责任务落地、派单、核实与独立审查" },
	{ name: "grill", description: "工作流：查清事实并逐轮提问拍板方案" },
	{ name: "finishing", description: "工作流：写会话归档、更新 TODO 并交棒" },
	{ name: "cleaning", description: "工作流：整理文档、技能、TODO 与历史临时文件" },
	{ name: "holistic", description: "工作流：整体审视 architecture、ADR 与关键代码" },
];

const WEFT_SUBCOMMANDS: AutocompleteItem[] = [
	{ value: "status", label: "status", description: "查看工作流、会话笔记、模型档与归档状态" },
	{ value: "notes", label: "notes", description: "查看或编辑本会话的 notes.md" },
	{ value: "runs", label: "runs", description: "浏览最近的外呼 runs，查看报告或续接" },
	{ value: "stop", label: "stop", description: "停止正在后台运行的外呼" },
	{ value: "init", label: "init", description: "在当前 git 仓初始化或升级 weft 工作流，可带 weft init 的参数" },
];

async function handleStatus(ctx: ExtensionCommandContext, state: WorkflowState): Promise<void> {
	if (!state.root) {
		ctx.ui.notify("当前仓库尚未初始化 weft（运行 /weft init 初始化）。", "info");
		return;
	}
	const cfg = readWorkflowEnv(state.root);
	const sessionId = ctx.sessionManager.getSessionId();
	const hasNotes = Boolean(sessionId && existsSync(notesFilePath(state.root, sessionId)));
	const archives = countPendingArchives(state.root);
	const runs = listRecentRuns(state.root, 3);
	const lines = [
		`仓库: ${state.root}`,
		`会话: ${sessionId ? `${sessionRelDir(sessionId)}/ (notes.md ${hasNotes ? "✓" : "暂无"})` : "(ephemeral)"}`,
		`worker: ${cfg.WF_WORKER_MODEL || "(未配置)"} | review: ${cfg.WF_REVIEW_MODEL || "(未配置)"}`,
		`test: ${cfg.WF_TEST_CMD || "(未配置)"} | reminder: ${cfg.WF_REMINDER || "(空)"}`,
		`待清理归档: ${archives} 份${archives >= 10 ? "（建议跑 /cleaning）" : ""}`,
		`最近 run: ${runs.length > 0 ? runs.map((r) => `${r.id}(${r.lastRole}${r.hasReport ? "✓" : "…"})`).join(", ") : "无"}`,
	];
	ctx.ui.notify(lines.join("\n"), "info");
}

async function handleNotes(ctx: ExtensionCommandContext, state: WorkflowState): Promise<void> {
	if (!state.root) {
		ctx.ui.notify("当前仓库未初始化 weft。", "warning");
		return;
	}
	const sessionId = ctx.sessionManager.getSessionId();
	if (!sessionId) {
		ctx.ui.notify("当前是临时会话（--no-session），没有会话目录。", "warning");
		return;
	}
	const file = notesFilePath(state.root, sessionId);
	const initial = existsSync(file)
		? readFileSync(file, "utf-8")
		: "# 工作笔记\n\n- 目标：\n- 已确认事实：\n- 下一步：\n";
	if (!ctx.hasUI) {
		ctx.ui.notify(initial, "info");
		return;
	}
	const edited = await ctx.ui.editor(`编辑 ${sessionRelDir(sessionId)}/notes.md`, initial);
	if (edited === undefined) return;
	mkdirSync(dirname(file), { recursive: true });
	writeFileSync(file, edited.endsWith("\n") ? edited : `${edited}\n`, "utf-8");
	state.updateStatus?.();
	ctx.ui.notify(`已保存 ${sessionRelDir(sessionId)}/notes.md`, "info");
}

async function handleRuns(ctx: ExtensionCommandContext, state: WorkflowState): Promise<void> {
	if (!state.root) {
		ctx.ui.notify("当前仓库未初始化 weft。", "warning");
		return;
	}
	const runs = listRecentRuns(state.root, 15);
	if (runs.length === 0) {
		ctx.ui.notify("还没有外呼运行记录。", "info");
		return;
	}
	if (!ctx.hasUI) {
		ctx.ui.notify(runs.map((r) => `${r.id} (${r.lastRole})`).join("\n"), "info");
		return;
	}
	const labels = runs.map((r) => {
		const roles = Object.entries(r.models)
			.map(([k, v]) => `${k}:${v}`)
			.join(", ");
		const status = r.hasReport ? "✓" : "…";
		return `${status} ${r.id}  [${roles}]`;
	});
	const picked = await ctx.ui.select("选择一次 weft run：", labels);
	if (!picked) return;
	const run = runs[labels.indexOf(picked)];
	if (!run) return;

	const action = await ctx.ui.select(`run ${run.id}`, [
		"查看最新报告",
		"填入续接提示词到输入框",
		"取消",
	]);
	if (action === "查看最新报告") {
		const reportPath = join(run.dir, `${run.lastRole}.md`);
		if (!existsSync(reportPath)) {
			ctx.ui.notify(`还没有 ${run.lastRole}.md（可能还在跑或中途停掉了）。`, "warning");
			return;
		}
		await ctx.ui.editor(`${run.id}/${run.lastRole}.md`, readFileSync(reportPath, "utf-8"));
	} else if (action === "填入续接提示词到输入框") {
		ctx.ui.setEditorText(`请续接上次 ${run.lastRole} 运行（resume: ${run.id}）：`);
	}
}

async function handleStop(ctx: ExtensionCommandContext, state: WorkflowState): Promise<void> {
	const jobs = [...state.jobs];
	if (jobs.length === 0) {
		ctx.ui.notify("没有正在运行的外呼。", "info");
		return;
	}
	const labels = jobs.map((j) => `weft ${j.subcommand} ${j.runId}`);
	const picked = jobs.length === 1 ? labels[0] : await ctx.ui.select("停止哪一个？", labels);
	jobs[labels.indexOf(picked ?? "")]?.stop();
}

async function handleInit(ctx: ExtensionCommandContext, args: string[]): Promise<void> {
	const gitRoot = findGitRoot(ctx.cwd);
	if (!gitRoot) {
		ctx.ui.notify("当前目录不在 git 仓库内，无法运行 weft init。", "error");
		return;
	}
	// 首次安装默认只用 Pi;其他组合直接写参数,如 /weft init --backends cc,pi --no-track
	const firstTime = !existsSync(join(gitRoot, ".workflow", "kit"));
	const initArgs = ["init", gitRoot, ...(args.length > 0 ? args : firstTime ? ["--backends", "pi"] : [])];

	const weftBin = resolveWeftCommand(gitRoot);
	const out = await new Promise<{ ok: boolean; text: string }>((resolve) => {
		execFile(
			weftBin.cmd,
			[...weftBin.prefixArgs, ...initArgs],
			{ cwd: gitRoot, encoding: "utf-8" },
			(err, stdout, stderr) => {
				const text = [stdout, stderr].filter(Boolean).join("\n").trim();
				resolve({ ok: !err, text: text || (err ? err.message : "done") });
			},
		);
	});

	if (!out.ok) {
		ctx.ui.notify(`weft init 失败：\n${out.text}`, "error");
		return;
	}
	ctx.ui.notify(out.text, "info");
	await ctx.reload();
}

export function registerSkillCommands(pi: ExtensionAPI, state: WorkflowState): void {
	for (const skill of WORKFLOW_SKILLS) {
		pi.registerCommand(skill.name, {
			description: skill.description,
			handler: async (args, ctx) => {
				if (!state.root) {
					ctx.ui.notify("当前仓库未初始化 weft（运行 /weft init 初始化）。", "warning");
					return;
				}
				const text = args.trim() ? `/skill:${skill.name} ${args.trim()}` : `/skill:${skill.name}`;
				if (ctx.isIdle()) {
					pi.sendUserMessage(text, { expandPromptTemplates: true });
				} else {
					pi.sendUserMessage(text, { expandPromptTemplates: true, deliverAs: "followUp" });
				}
			},
		});
	}
}

export function registerWeftCommand(pi: ExtensionAPI, state: WorkflowState): void {
	pi.registerCommand("weft", {
		description: "工作流运维：status / notes / runs / stop / init",
		getArgumentCompletions: (prefix: string) => {
			const clean = prefix.trim().toLowerCase();
			const matches = WEFT_SUBCOMMANDS.filter((item) => item.value.startsWith(clean));
			return matches.length > 0 ? matches : null;
		},
		handler: async (args, ctx) => {
			const [first, ...rest] = args.trim().split(/\s+/);
			const sub = (first || "status").toLowerCase();
			if (sub === "status") return handleStatus(ctx, state);
			if (sub === "notes") return handleNotes(ctx, state);
			if (sub === "runs") return handleRuns(ctx, state);
			if (sub === "stop") return handleStop(ctx, state);
			if (sub === "init") return handleInit(ctx, rest);
			ctx.ui.notify(`未知子命令: ${sub}（可选: status, notes, runs, stop, init）`, "warning");
		},
	});
}
