import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { registerSkillCommands, registerWeftCommand } from "./commands.ts";
import { registerContextHooks, updateWorkflowStatus } from "./context.ts";
import { registerDispatchTools } from "./dispatch.ts";
import { registerGrillTool } from "./grill.ts";
import { findWorkflowRoot, isChildProcess, type WorkflowState } from "./workflow.ts";

export default function piWeftExtension(pi: ExtensionAPI): void {
	// 被 weft 外呼作为 worker / review / ask 子进程时完全静默
	if (isChildProcess()) return;

	const state: WorkflowState = {
		root: null,
		jobs: new Set(),
		busy: false,
		outbox: [],
		closed: false,
	};

	let workflowRegistered = false;

	registerContextHooks(pi, state);
	registerWeftCommand(pi, state);

	pi.on("session_start", (_event, ctx) => {
		state.root = ctx.isProjectTrusted() ? findWorkflowRoot(ctx.cwd) : null;
		state.updateStatus = () => updateWorkflowStatus(ctx, state);

		if (state.root && !workflowRegistered) {
			workflowRegistered = true;
			registerDispatchTools(pi, state);
			registerGrillTool(pi);
			registerSkillCommands(pi, state);
		}

		updateWorkflowStatus(ctx, state);
	});

	pi.on("session_shutdown", () => {
		// 会话关闭后结果无处可送,停掉外呼;run 目录还在,可以续接
		state.closed = true;
		state.updateStatus = undefined;
		for (const job of state.jobs) job.stop();
	});
}
