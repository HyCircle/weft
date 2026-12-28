import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { truncateToWidth } from "@earendil-works/pi-tui";
import {
	countPendingArchives,
	findWorkflowRoot,
	formatDuration,
	notesFilePath,
	readWorkflowEnv,
	sessionRelDir,
	type WorkflowState,
} from "./workflow.ts";

const PI_TOOL_ROUTING_NOTE = [
	"【Pi 宿主工具】在本会话里派单、独立审查、只读提问请优先调用原生工具 `weft_run`、`weft_review`、`weft_ask`：它们在后台跑，结束时把完整回复作为消息送达并唤醒你。用户问起进度时才用 bash 跑 `weft log <run 目录名>`；要停掉就结束该 run 目录 `run.json` 里的 pid。",
	"在 `/grill` 交互模式下向用户提出编号决策问题时，优先调用 `grill_ask` 工具弹出选项卡片。",
].join("\n");

function buildWorkflowSection(root: string, sessionId: string | undefined): string {
	const disciplinePath = join(root, ".workflow", "kit", "discipline.md");
	const discipline = existsSync(disciplinePath) ? readFileSync(disciplinePath, "utf-8").trim() : "";

	const parts: string[] = [];
	if (sessionId) {
		const rel = sessionRelDir(sessionId);
		let head = `【工作流】本会话 UUID:${sessionId}。本会话的产物(工作笔记 notes.md、brief、审查结果等)都放会话目录 \`${rel}/\`。`;
		if (existsSync(notesFilePath(root, sessionId))) {
			head += `本会话已有工作笔记,先读 \`${rel}/notes.md\` 再继续。`;
		}
		parts.push(head);
	}
	parts.push(PI_TOOL_ROUTING_NOTE);
	if (discipline) parts.push(discipline);
	return parts.join("\n\n");
}

export function updateWorkflowStatus(ctx: ExtensionContext, state: WorkflowState): void {
	if (!ctx.hasUI) return;
	if (!state.root) {
		ctx.ui.setStatus("weft", undefined);
		return;
	}
	if (state.jobs.size > 0) {
		const labels = [...state.jobs].map((job) => {
			const elapsed = formatDuration((Date.now() - job.startedAt) / 1000);
			return `⏳ weft ${job.subcommand} ${elapsed}${job.lastStep ? ` · ${truncateToWidth(job.lastStep, 50, "…")}` : ""}`;
		});
		ctx.ui.setStatus("weft", ctx.ui.theme.fg("accent", labels.join(" | ")));
		return;
	}
	const parts = ["weft"];
	const sessionId = ctx.sessionManager.getSessionId();
	if (sessionId && existsSync(notesFilePath(state.root, sessionId))) {
		parts.push("notes✓");
	}
	const archives = countPendingArchives(state.root);
	if (archives >= 8) {
		parts.push(ctx.ui.theme.fg("warning", `archive:${archives}`));
	}
	ctx.ui.setStatus("weft", ctx.ui.theme.fg("dim", parts.join(" · ")));
}

export function registerContextHooks(pi: ExtensionAPI, state: WorkflowState): void {
	pi.on("resources_discover", (event, ctx) => {
		if (!ctx.isProjectTrusted()) return undefined;
		const root = findWorkflowRoot(event.cwd);
		if (!root) return undefined;
		// 与 .agents/skills 里的软链重复时,Pi 按真实路径去重
		const skillPaths = [".workflow/kit/skills", ".workflow/skills"].map((rel) => join(root, rel)).filter((p) => existsSync(p));
		return skillPaths.length > 0 ? { skillPaths } : undefined;
	});

	pi.on("before_agent_start", (event, ctx) => {
		if (!state.root || !ctx.isProjectTrusted()) {
			delete event.systemPromptOptions.sections.weft;
			return undefined;
		}
		const sessionId = ctx.sessionManager.getSessionId();
		event.systemPromptOptions.sections.weft = buildWorkflowSection(state.root, sessionId);

		// WF_REMINDER 只在用户提问触发时以不可见消息附加在当轮，不改写旧消息，避免破坏前缀缓存
		if (event.messageType === "user") {
			const reminder = readWorkflowEnv(state.root).WF_REMINDER?.trim();
			if (reminder) {
				return {
					message: {
						customType: "weft-reminder",
						content: reminder,
						display: false,
					},
				};
			}
		}
		return undefined;
	});

	pi.on("session_compact", (_event, ctx) => {
		if (!state.root || !ctx.isProjectTrusted()) return;
		const sessionId = ctx.sessionManager.getSessionId();
		if (sessionId && existsSync(notesFilePath(state.root, sessionId))) {
			const rel = sessionRelDir(sessionId);
			// 默认投递方式:运行中插进下一次模型请求,空闲时直接接在对话末尾
			pi.sendMessage({
				customType: "weft-post-compact",
				content: `【工作流】会话刚完成压缩。先读 \`${rel}/notes.md\` 恢复上下文再继续。`,
				display: true,
			});
		}
		updateWorkflowStatus(ctx, state);
	});

	pi.on("agent_start", () => {
		state.busy = true;
	});

	pi.on("agent_settled", (_event, ctx) => {
		state.busy = false;
		for (const send of state.outbox.splice(0)) send();
		updateWorkflowStatus(ctx, state);
	});
}
