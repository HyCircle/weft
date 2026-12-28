import { execFile, spawn } from "node:child_process";
import { type ExtensionAPI, getMarkdownTheme, type ToolDefinition } from "@earendil-works/pi-coding-agent";
import { Box, Container, Markdown, Spacer, Text } from "@earendil-works/pi-tui";
import { type Static, Type } from "typebox";
import { formatDuration, resolveWeftCommand, type WeftJob, type WorkflowState } from "./workflow.ts";

type WeftSubcommand = WeftJob["subcommand"];

interface WeftDetails {
	subcommand: WeftSubcommand;
	runId?: string;
	/** 已转入后台:结果稍后由 weft-result 消息送达。 */
	background?: boolean;
	stopped?: boolean;
	exitCode?: number | null;
	elapsedSec?: number;
}

const RESULT_MESSAGE = "weft-result";
const PROGRESS_INTERVAL_MS = 5000;

const WeftRunParams = Type.Object({
	brief: Type.String({
		description: "Path to the brief file (e.g. .workflow/scratchpad/<uuid>/WO-current.md)",
	}),
	model: Type.Optional(
		Type.String({
			description: "Override model as backend/model (omit when using resume)",
		}),
	),
	resume: Type.Optional(
		Type.String({
			description: "Previous run directory name to resume",
		}),
	),
	review: Type.Optional(
		Type.Union([Type.Boolean(), Type.String()], {
			description:
				"Run WF_TEST_CMD and independent review after worker finishes; true uses WF_REVIEW_MODEL or pass backend/model",
		}),
	),
});

const WeftReadOnlyParams = Type.Object({
	brief: Type.String({
		description: "Path to the brief / prompt file",
	}),
	model: Type.Optional(
		Type.String({
			description: "Override model as backend/model (omit when using resume)",
		}),
	),
	resume: Type.Optional(
		Type.String({
			description: "Previous run directory name to resume",
		}),
	),
});

/** 结束 weft 进程。POSIX 上 weft 收到 SIGTERM 会自己清理外呼的进程树;Windows 没有这一步,连同子进程一起结束。 */
function stopProcess(pid: number | undefined): void {
	if (!pid) return;
	if (process.platform === "win32") {
		execFile("taskkill", ["/T", "/F", "/PID", String(pid)], () => {});
		return;
	}
	try {
		process.kill(-pid, "SIGTERM");
	} catch {
		// 进程已经退出
	}
}

function formatArgs(args: Partial<Static<typeof WeftRunParams>>): string {
	const parts: string[] = [];
	if (args.brief) parts.push(args.brief);
	if (args.resume) parts.push(`--resume ${args.resume}`);
	if (args.model) parts.push(`--model ${args.model}`);
	if (args.review === true) parts.push("--review");
	else if (typeof args.review === "string" && args.review) parts.push(`--review ${args.review}`);
	return parts.join(" ");
}

function resultHeader(details: WeftDetails, theme: { fg(color: any, text: string): string; bold(text: string): string }): string {
	const ok = !details.stopped && details.exitCode === 0;
	const icon = details.stopped ? theme.fg("warning", "⊘") : ok ? theme.fg("success", "✓") : theme.fg("error", "✗");
	const label = details.stopped ? "已停止" : ok ? "完成" : `失败（退出码 ${details.exitCode ?? "?"}）`;
	return (
		`${icon} ${theme.fg("toolTitle", theme.bold(`weft ${details.subcommand}`))} ${label}` +
		theme.fg("dim", ` · ${formatDuration(details.elapsedSec ?? 0)}${details.runId ? ` · ${details.runId}` : ""}`)
	);
}

function renderReport(details: WeftDetails, text: string, expanded: boolean, theme: any): Container {
	const out = new Container();
	out.addChild(new Text(resultHeader(details, theme), 0, 0));
	if (expanded) {
		out.addChild(new Spacer(1));
		out.addChild(new Markdown(text, 0, 0, getMarkdownTheme()));
	} else {
		out.addChild(new Text(theme.fg("dim", "  (Ctrl+O 展开完整报告)"), 0, 0));
	}
	return out;
}

/** 启动 weft。started 在拿到 run 目录名时兑现;还没拿到就退出(如 brief 不存在)时为 undefined。 */
function launch(root: string, subcommand: WeftSubcommand, args: string[], state: WorkflowState) {
	const weft = resolveWeftCommand(root);
	const child = spawn(weft.cmd, [...weft.prefixArgs, subcommand, ...args], {
		cwd: root,
		stdio: ["ignore", "pipe", "pipe"],
		detached: process.platform !== "win32",
	});
	const startedAt = Date.now();
	let stdout = "";
	let stderr = "";
	let timer: ReturnType<typeof setInterval> | undefined;
	let resolveStarted: (job: WeftJob | undefined) => void;
	const started = new Promise<WeftJob | undefined>((resolve) => {
		resolveStarted = resolve;
	});
	let job: WeftJob | undefined;
	let stopped = false;
	const stop = () => {
		stopped = true;
		stopProcess(child.pid);
	};

	const pollProgress = (running: WeftJob) => {
		execFile(weft.cmd, [...weft.prefixArgs, "log", running.runId], { cwd: root, encoding: "utf-8", timeout: 5000 }, (err, out) => {
			if (!err) running.lastStep = out.match(/^- (.*)$/gm)?.pop()?.slice(2);
			state.updateStatus?.();
		});
	};

	child.stdout.setEncoding("utf-8");
	child.stdout.on("data", (chunk: string) => {
		stdout += chunk;
		const runId = job ? undefined : stdout.match(/^run: ([\w-]+)\(/m)?.[1];
		if (!runId) return;
		const running: WeftJob = { subcommand, runId, startedAt, stop };
		job = running;
		state.jobs.add(running);
		state.updateStatus?.();
		timer = setInterval(() => pollProgress(running), PROGRESS_INTERVAL_MS);
		resolveStarted(running);
	});
	child.stderr.setEncoding("utf-8");
	child.stderr.on("data", (chunk: string) => {
		stderr += chunk;
	});

	const finished = new Promise<{ text: string; details: WeftDetails }>((resolve) => {
		const finish = (exitCode: number | null) => {
			clearInterval(timer);
			if (job) state.jobs.delete(job);
			state.updateStatus?.();
			const parts = [stdout.trim(), stderr.trim() && `[stderr]\n${stderr.trim()}`];
			if (stopped) parts.push(`weft ${subcommand} 已被停止。${job ? `可用 resume="${job.runId}" 续接。` : ""}`);
			resolve({
				text: parts.filter(Boolean).join("\n\n") || `(weft ${subcommand} 退出码 ${exitCode ?? "未知"}，无输出)`,
				details: { subcommand, runId: job?.runId, stopped, exitCode, elapsedSec: (Date.now() - startedAt) / 1000 },
			});
			resolveStarted(undefined);
		};
		child.on("error", (err) => {
			stderr += err.message;
			finish(null);
		});
		child.on("close", finish);
	});

	return { started, finished, stop };
}

function createWeftTool(
	pi: ExtensionAPI,
	name: "weft_run" | "weft_review" | "weft_ask",
	subcommand: WeftSubcommand,
	description: string,
	promptSnippet: string,
	promptGuidelines: string[],
	state: WorkflowState,
): ToolDefinition<any, WeftDetails> {
	return {
		name,
		label: `weft ${subcommand}`,
		description: `${description} Runs in the background: returns as soon as it has started, and the full report arrives later as a message that wakes you up.`,
		promptSnippet,
		promptGuidelines,
		parameters: subcommand === "run" ? WeftRunParams : WeftReadOnlyParams,

		async execute(_toolCallId, input, signal, _onUpdate, ctx) {
			const params = input as Static<typeof WeftRunParams>;
			const root = state.root;
			if (!root || !ctx.isProjectTrusted()) {
				return {
					content: [{ type: "text", text: "✗ 当前目录未初始化 weft 工作流或未受信任。" }],
					details: { subcommand, exitCode: 1 },
				};
			}
			const args = [params.brief];
			if (params.model) args.push("--model", params.model);
			if (params.resume) args.push("--resume", params.resume);
			if (params.review) args.push("--review", ...(params.review === true ? [] : [params.review]));

			const { started, finished, stop } = launch(root, subcommand, args, state);
			if (signal?.aborted) stop();
			signal?.addEventListener("abort", stop, { once: true });
			try {
				const job = await started;
				// 一次性模式(pi -p)答完就退出,等不到后台结果,所以在前台等完
				if (!job || ctx.mode === "print" || ctx.mode === "json") {
					const { text, details } = await finished;
					return { content: [{ type: "text", text }], details };
				}
				void finished.then(({ text, details }) => {
					if (state.closed) return;
					// 用户主动停的不唤醒模型,只留下记录
					const send = () =>
						pi.sendMessage(
							{ customType: RESULT_MESSAGE, content: `【weft】后台的 weft ${subcommand} 结束了。\n\n${text}`, display: true, details },
							{ triggerTurn: !details.stopped },
						);
					// 模型在忙时不进 Pi 的消息队列:用户按 Esc 会清空那个队列,报告就丢了
					if (state.busy) state.outbox.push(send);
					else send();
				});
				const busy = subcommand === "ask" ? "" : "在它结束前不要改动工作树。";
				return {
					content: [
						{
							type: "text",
							text: `已在后台启动，run 目录名 ${job.runId}。完整回复会作为消息自动送达，不用等待或轮询：没有别的事就告诉用户在跑什么，然后结束这一轮。${busy}`,
						},
					],
					details: { subcommand, runId: job.runId, background: true },
				};
			} finally {
				// 转入后台后,Esc 只中断对话,不影响外呼
				signal?.removeEventListener("abort", stop);
			}
		},

		renderCall(args, theme) {
			return new Text(theme.fg("toolTitle", theme.bold(`${name} `)) + theme.fg("muted", formatArgs(args as Static<typeof WeftRunParams>)), 0, 0);
		},

		renderResult(result, { expanded }, theme) {
			const details = result.details;
			const text = result.content[0]?.type === "text" ? result.content[0].text : "";
			if (details?.background) return new Text(theme.fg("dim", `⏳ 后台运行 · ${details.runId} · /weft stop 停止`), 0, 0);
			return details ? renderReport(details, text, expanded, theme) : new Text(text, 0, 0);
		},
	};
}

export function registerDispatchTools(pi: ExtensionAPI, state: WorkflowState): void {
	pi.registerMessageRenderer(RESULT_MESSAGE, (message, { expanded, outputPad }, theme) => {
		const box = new Box(outputPad, 1, (t) => theme.bg("customMessageBg", t));
		box.addChild(renderReport(message.details as WeftDetails, String(message.content), expanded, theme));
		return box;
	});

	pi.registerTool(
		createWeftTool(
			pi,
			"weft_run",
			"run",
			"Dispatch a worker via weft CLI to implement a brief, with overreach detection and optional tests + independent review.",
			"Dispatch a worker in the background via weft CLI (supports review and resume)",
			["Use weft_run instead of running `weft run` via bash when delegating work to a worker."],
			state,
		),
	);
	pi.registerTool(
		createWeftTool(
			pi,
			"weft_review",
			"review",
			"Run an independent read-only review via weft CLI against a review brief (supports model and resume).",
			"Run an independent review in the background via weft CLI",
			["Use weft_review instead of running `weft review` via bash when requesting an independent review."],
			state,
		),
	);
	pi.registerTool(
		createWeftTool(
			pi,
			"weft_ask",
			"ask",
			"Ask another model a read-only question via weft CLI using a prompt file.",
			"Ask another model (read-only) in the background via weft CLI",
			["Use weft_ask instead of running `weft ask` via bash for read-only consultations."],
			state,
		),
	);
}
