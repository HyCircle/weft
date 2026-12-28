import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

export interface WeftCommand {
	cmd: string;
	prefixArgs: string[];
}

export interface RunSummary {
	id: string;
	dir: string;
	models: Record<string, string>;
	lastRole: string;
	hasReport: boolean;
}

/** 一次正在后台跑的外呼。 */
export interface WeftJob {
	subcommand: "run" | "review" | "ask";
	runId: string;
	startedAt: number;
	lastStep?: string;
	stop: () => void;
}

export interface WorkflowState {
	root: string | null;
	jobs: Set<WeftJob>;
	/** 模型正在回答;这期间结束的外呼先放进 outbox,答完再送。 */
	busy: boolean;
	outbox: Array<() => void>;
	/** 会话已关闭,pi 接口不能再用。 */
	closed: boolean;
	updateStatus?: () => void;
}

export function isChildProcess(): boolean {
	return Boolean(process.env.WF_CHILD);
}

export function findGitRoot(cwd: string): string | null {
	try {
		const out = execFileSync("git", ["rev-parse", "--show-toplevel"], {
			cwd,
			encoding: "utf-8",
			stdio: ["ignore", "pipe", "ignore"],
		}).trim();
		return out || null;
	} catch {
		return null;
	}
}

export function findWorkflowRoot(cwd: string): string | null {
	const root = findGitRoot(cwd);
	if (!root) return null;
	return existsSync(join(root, ".workflow", "kit")) ? root : null;
}

/** 与 weft/cli.py _config 同口径解析 .workflow/workflow.env。 */
export function readWorkflowEnv(root: string): Record<string, string> {
	const envPath = join(root, ".workflow", "workflow.env");
	if (!existsSync(envPath)) return {};
	const cfg: Record<string, string> = {};
	const lines = readFileSync(envPath, "utf-8").split(/\r?\n/);
	for (const line of lines) {
		const idx = line.indexOf("=");
		if (idx === -1) continue;
		const key = line.slice(0, idx);
		if (key.trimStart().startsWith("#")) continue;
		let value = line.slice(idx + 1).trim();
		const quote = value[0];
		if ((quote === '"' || quote === "'") && value.indexOf(quote, 1) !== -1) {
			value = value.slice(1, value.indexOf(quote, 1));
		} else {
			value = value.split(" #")[0].trim();
		}
		cfg[key.trim()] = value;
	}
	return cfg;
}

export function sessionRelDir(sessionId: string): string {
	return `.workflow/scratchpad/${sessionId}`;
}

export function notesFilePath(root: string, sessionId: string): string {
	return join(root, ".workflow", "scratchpad", sessionId, "notes.md");
}

export function countPendingArchives(root: string): number {
	const archiveDir = join(root, ".workflow", "scratchpad", "_archive");
	if (!existsSync(archiveDir)) return 0;
	try {
		return readdirSync(archiveDir, { withFileTypes: true }).filter(
			(e) => e.isFile() && e.name.endsWith(".md") && !e.name.startsWith("."),
		).length;
	} catch {
		return 0;
	}
}

export function listRecentRuns(root: string, limit = 15): RunSummary[] {
	const runsDir = join(root, ".workflow", "scratchpad", "runs");
	if (!existsSync(runsDir)) return [];
	let entries: string[];
	try {
		entries = readdirSync(runsDir, { withFileTypes: true })
			.filter((e) => e.isDirectory())
			.map((e) => e.name)
			.sort()
			.reverse();
	} catch {
		return [];
	}

	const out: RunSummary[] = [];
	for (const id of entries) {
		if (out.length >= limit) break;
		const dir = join(runsDir, id);
		const infoPath = join(dir, "run.json");
		if (!existsSync(infoPath)) continue;
		try {
			const info = JSON.parse(readFileSync(infoPath, "utf-8")) as {
				models?: Record<string, string>;
			};
			const models = info.models ?? {};
			const roles = Object.keys(models);
			const lastRole = roles[roles.length - 1] ?? "unknown";
			out.push({
				id,
				dir,
				models,
				lastRole,
				hasReport: existsSync(join(dir, `${lastRole}.md`)),
			});
		} catch {
			// Skip unreadable run directory
		}
	}
	return out;
}

/** 优先允许 WEFT_CMD 覆盖；在 weft 源码仓内自动用 uv run weft，避免误调全局旧版。 */
export function resolveWeftCommand(root: string): WeftCommand {
	if (process.env.WEFT_CMD) {
		return { cmd: process.env.WEFT_CMD, prefixArgs: [] };
	}
	if (existsSync(join(root, "weft", "cli.py")) && existsSync(join(root, "pyproject.toml"))) {
		try {
			const pyproject = readFileSync(join(root, "pyproject.toml"), "utf-8");
			if (/^name\s*=\s*"weft"/m.test(pyproject)) {
				return { cmd: "uv", prefixArgs: ["run", "weft"] };
			}
		} catch {
			// Fall back to global weft
		}
	}
	return { cmd: "weft", prefixArgs: [] };
}

export function formatDuration(seconds: number): string {
	const s = Math.max(0, Math.round(seconds));
	if (s < 60) return `${s}s`;
	const m = Math.floor(s / 60);
	const rem = s % 60;
	return rem > 0 ? `${m}m${rem}s` : `${m}m`;
}
