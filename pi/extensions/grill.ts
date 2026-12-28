import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import {
	Editor,
	type EditorTheme,
	Key,
	matchesKey,
	Text,
	visibleWidth,
	wrapTextWithAnsi,
} from "@earendil-works/pi-tui";
import { Type } from "typebox";

interface GrillOption {
	id: string;
	label: string;
	tradeoff?: string;
	recommended?: boolean;
}

interface GrillQuestion {
	id: string;
	title: string;
	question: string;
	options: GrillOption[];
	recommendation?: string;
	allowOther: boolean;
}

interface GrillAnswer {
	id: string;
	title: string;
	optionId: string;
	label: string;
	wasCustom: boolean;
	recommended?: boolean;
	comment?: string;
}

interface GrillResult {
	questions: GrillQuestion[];
	answers: GrillAnswer[];
	cancelled: boolean;
	overallComment?: string;
}

/** 正在输入的内容:某题的自定义回答、某题所选项的评价,或对整组问题的总评。 */
type InputTarget = { kind: "custom"; q: GrillQuestion } | { kind: "comment"; q: GrillQuestion; option: GrillOption } | { kind: "overall" };

const GrillOptionSchema = Type.Object({
	id: Type.String({ description: "Short option id, e.g. 'a', 'b'" }),
	label: Type.String({ description: "Concise option description" }),
	tradeoff: Type.Optional(Type.String({ description: "When this option breaks or its tradeoff" })),
	recommended: Type.Optional(Type.Boolean({ description: "Mark true if this is the recommended option" })),
});

const GrillQuestionSchema = Type.Object({
	id: Type.String({ description: "Question number or id, e.g. '1', '2'" }),
	title: Type.Optional(Type.String({ description: "Short tab title (defaults to Q1, Q2)" })),
	question: Type.String({ description: "What needs to be decided and why (1 sentence)" }),
	options: Type.Array(GrillOptionSchema, { description: "Distinct options to choose from" }),
	recommendation: Type.Optional(Type.String({ description: "Why the recommended option is preferred" })),
	allowOther: Type.Optional(Type.Boolean({ description: "Allow custom free-text response (default: true)" })),
});

const GrillAskParams = Type.Object({
	questions: Type.Array(GrillQuestionSchema, { description: "Pending numbered decision questions for the user" }),
});

type RenderOption = GrillOption & { isOther?: boolean };

function pickOption(q: GrillQuestion, option: GrillOption, comment?: string): GrillAnswer {
	return {
		id: q.id,
		title: q.title,
		optionId: option.id,
		label: option.label,
		wasCustom: false,
		recommended: option.recommended,
		comment,
	};
}

function answerText(a: GrillAnswer): string {
	const head = `${a.id} (${a.title}): `;
	if (a.wasCustom) return `${head}用户自定义回答：${a.label}`;
	return `${head}选择 [${a.optionId}] ${a.label}${a.recommended ? "（推荐项）" : ""}${a.comment ? `；用户评价：${a.comment}` : ""}`;
}

function recommendedOption(q: GrillQuestion): GrillOption | undefined {
	return q.options.find((o) => o.recommended);
}

export function registerGrillTool(pi: ExtensionAPI): void {
	pi.registerTool({
		name: "grill_ask",
		label: "Grill Questions",
		description:
			"Present numbered /grill decision questions with options and recommendations in an interactive TUI card. The user can pick an option, attach a comment to it, answer in free text, or accept the recommendation for every question left open. Falls back gracefully in non-TUI mode.",
		promptSnippet: "Ask structured /grill decision questions with recommended options in an interactive card",
		promptGuidelines: [
			"During /grill in interactive sessions, prefer grill_ask to present pending numbered decision questions with their options and recommendation.",
		],
		parameters: GrillAskParams,

		async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
			if (params.questions.length === 0) {
				return {
					content: [{ type: "text", text: "Error: No questions provided." }],
					details: { questions: [], answers: [], cancelled: true } as GrillResult,
				};
			}
			if (ctx.mode !== "tui") {
				return {
					content: [
						{
							type: "text",
							text: "Interactive TUI is not available in this mode. Present the numbered questions and recommendations in plain text instead.",
						},
					],
					details: { questions: [], answers: [], cancelled: true } as GrillResult,
				};
			}

			const questions: GrillQuestion[] = params.questions.map((q, idx) => ({
				id: q.id,
				title: q.title || `Q${idx + 1}`,
				question: q.question,
				options: q.options,
				recommendation: q.recommendation,
				allowOther: q.allowOther !== false,
			}));

			const isMulti = questions.length > 1;
			const totalTabs = questions.length + 1;

			const result = await ctx.ui.custom<GrillResult>((tui, theme, _kb, done) => {
				let currentTab = 0;
				let optionIndex = 0;
				let input: InputTarget | null = null;
				let overallComment: string | undefined;
				let cachedLines: string[] | undefined;
				const answers = new Map<string, GrillAnswer>();

				const editorTheme: EditorTheme = {
					borderColor: (s) => theme.fg("accent", s),
					selectList: {
						selectedPrefix: (t) => theme.fg("accent", t),
						selectedText: (t) => theme.fg("accent", t),
						description: (t) => theme.fg("muted", t),
						scrollInfo: (t) => theme.fg("dim", t),
						noMatch: (t) => theme.fg("warning", t),
					},
				};
				const editor = new Editor(tui, editorTheme);

				function defaultOptionIndex(tab: number): number {
					const q = questions[tab];
					if (!q) return 0;
					const existing = answers.get(q.id);
					if (existing) {
						if (existing.wasCustom) return q.options.length;
						const found = q.options.findIndex((o) => o.id === existing.optionId);
						if (found >= 0) return found;
					}
					const recIdx = q.options.findIndex((o) => o.recommended);
					return recIdx >= 0 ? recIdx : 0;
				}

				optionIndex = defaultOptionIndex(0);

				function refresh() {
					cachedLines = undefined;
					tui.requestRender();
				}

				function submit(cancelled: boolean) {
					const ordered = questions
						.map((q) => answers.get(q.id))
						.filter((a): a is GrillAnswer => Boolean(a));
					done({ questions, answers: ordered, cancelled, overallComment });
				}

				function currentOptions(): RenderOption[] {
					const q = questions[currentTab];
					if (!q) return [];
					const opts: RenderOption[] = [...q.options];
					if (q.allowOther) {
						opts.push({ id: "__other__", label: "自定义 / 补充说明…", isOther: true });
					}
					return opts;
				}

				function allAnswered(): boolean {
					return questions.every((q) => answers.has(q.id));
				}

				function moveTab(nextTab: number) {
					currentTab = Math.max(0, Math.min(totalTabs - 1, nextTab));
					optionIndex = defaultOptionIndex(currentTab);
					refresh();
				}

				function advanceAfterAnswer() {
					if (!isMulti) {
						submit(false);
						return;
					}
					if (currentTab < questions.length - 1) {
						moveTab(currentTab + 1);
					} else {
						moveTab(questions.length); // Submit tab
					}
				}

				const allHaveRecommendation = questions.every((q) => Boolean(recommendedOption(q)));

				/** 没选的题采纳推荐并提交;已经选过的保持用户的选择。 */
				function acceptRemaining() {
					for (const q of questions) {
						const rec = recommendedOption(q);
						if (rec && !answers.has(q.id)) answers.set(q.id, pickOption(q, rec));
					}
					submit(false);
				}

				function openInput(target: InputTarget) {
					input = target;
					const saved = target.kind === "overall" ? undefined : answers.get(target.q.id);
					editor.setText(
						(target.kind === "overall"
							? overallComment
							: target.kind === "custom"
								? saved?.wasCustom && saved.label
								: saved?.optionId === target.option.id && saved.comment) || "",
					);
					refresh();
				}

				function closeInput() {
					input = null;
					editor.setText("");
					refresh();
				}

				/** 收下输入框里的内容;返回这一题是否有了答案。 */
				function saveInput(value: string): boolean {
					const text = value.trim();
					const target = input;
					closeInput();
					if (!target) return false;
					if (target.kind === "overall") {
						overallComment = text || undefined;
						return false;
					}
					if (target.kind === "comment") {
						answers.set(target.q.id, pickOption(target.q, target.option, text || undefined));
						return true;
					}
					if (!text) return false;
					const { id, title } = target.q;
					answers.set(id, { id, title, optionId: "__other__", label: text, wasCustom: true });
					return true;
				}

				editor.onSubmit = (value) => {
					if (saveInput(value)) advanceAfterAnswer();
				};

				function handleInput(data: string) {
					if (input) {
						if (matchesKey(data, Key.escape)) {
							// 已经写了字就留下,免得接着退出时丢掉
							if (editor.getText().trim()) saveInput(editor.getExpandedText());
							else closeInput();
							return;
						}
						editor.handleInput(data);
						refresh();
						return;
					}

					if (matchesKey(data, Key.escape)) {
						submit(true);
						return;
					}

					// 仅当全部问题都标明了 recommended 选项时启用一键采纳推荐
					if (allHaveRecommendation && (data === "a" || data === "A")) {
						acceptRemaining();
						return;
					}

					if (isMulti) {
						if (matchesKey(data, Key.tab) || matchesKey(data, Key.right)) {
							moveTab((currentTab + 1) % totalTabs);
							return;
						}
						if (matchesKey(data, Key.shift("tab")) || matchesKey(data, Key.left)) {
							moveTab((currentTab - 1 + totalTabs) % totalTabs);
							return;
						}
					}

					const isSubmitTab = isMulti && currentTab === questions.length;
					const wantsComment = data === "c" || data === "C";
					if (isSubmitTab) {
						if (wantsComment) {
							openInput({ kind: "overall" });
						} else if (matchesKey(data, Key.enter)) {
							if (allAnswered()) {
								submit(false);
							} else {
								const firstMissing = questions.findIndex((q) => !answers.has(q.id));
								if (firstMissing >= 0) moveTab(firstMissing);
							}
						}
						return;
					}

					const opts = currentOptions();
					if (matchesKey(data, Key.up)) {
						optionIndex = Math.max(0, optionIndex - 1);
						refresh();
						return;
					}
					if (matchesKey(data, Key.down)) {
						optionIndex = Math.min(opts.length - 1, optionIndex + 1);
						refresh();
						return;
					}
					const enter = matchesKey(data, Key.enter);
					if (enter || wantsComment) {
						const q = questions[currentTab];
						const opt = opts[optionIndex];
						if (!q || !opt) return;
						if (opt.isOther) {
							openInput({ kind: "custom", q });
						} else if (wantsComment) {
							openInput({ kind: "comment", q, option: opt });
						} else {
							// 重新确认同一项时保留已写的评价
							const saved = answers.get(q.id);
							answers.set(q.id, pickOption(q, opt, saved?.optionId === opt.id ? saved.comment : undefined));
							advanceAfterAnswer();
						}
					}
				}

				function render(width: number): string[] {
					if (cachedLines) return cachedLines;
					const w = Math.max(20, width);
					const lines: string[] = [];

					const addWrapped = (prefix: string, content: string) => {
						const pWidth = visibleWidth(prefix);
						const wrapped = wrapTextWithAnsi(content, Math.max(10, w - pWidth));
						const indent = " ".repeat(pWidth);
						wrapped.forEach((line, idx) => {
							lines.push((idx === 0 ? prefix : indent) + line);
						});
					};

					lines.push(theme.fg("accent", "─".repeat(w)));

					if (isMulti) {
						const tabs: string[] = [];
						for (let i = 0; i < questions.length; i++) {
							const q = questions[i];
							const active = i === currentTab;
							const doneMark = answers.has(q.id) ? "✓" : "○";
							const label = ` ${doneMark} ${q.id}.${q.title} `;
							tabs.push(
								active
									? theme.bg("selectedBg", theme.fg("text", theme.bold(label)))
									: theme.fg(answers.has(q.id) ? "success" : "muted", label),
							);
						}
						const submitActive = currentTab === questions.length;
						const submitLabel = allAnswered() ? " ✓ 提交 " : " 提交 ";
						tabs.push(
							submitActive
								? theme.bg("selectedBg", theme.fg("text", theme.bold(submitLabel)))
								: theme.fg(allAnswered() ? "success" : "dim", submitLabel),
						);
						addWrapped(" ", tabs.join(" "));
						lines.push("");
					}

					const isSubmitTab = isMulti && currentTab === questions.length;
					if (isSubmitTab) {
						lines.push(` ${theme.fg("accent", theme.bold("确认决定"))}`);
						lines.push("");
						for (const q of questions) {
							const ans = answers.get(q.id);
							if (ans) {
								const tag = ans.wasCustom ? theme.fg("muted", "(自定义) ") : "";
								addWrapped(" ", `${theme.fg("success", "✓")} ${q.id}.${q.title}: ${tag}${ans.label}`);
								if (ans.comment) addWrapped("     ", theme.fg("muted", `评价：${ans.comment}`));
							} else {
								addWrapped(" ", `${theme.fg("warning", "○")} ${q.id}.${q.title}: ${theme.fg("dim", "未选")}`);
							}
						}
						if (overallComment) addWrapped(" ", theme.fg("muted", `总评：${overallComment}`));
						lines.push("");
						addWrapped(
							" ",
							allAnswered()
								? theme.fg("success", "按 Enter 提交全部决定")
								: theme.fg(
										"warning",
										allHaveRecommendation
											? "还有未选问题：按 Enter 跳到下一题，或按 A 其余采纳推荐"
											: "还有未选问题：按 Enter 跳到下一题",
									),
						);
					} else {
						const q = questions[currentTab];
						addWrapped(" ", theme.fg("text", theme.bold(`${q.id}. ${q.question}`)));
						if (q.recommendation) {
							addWrapped(" ", theme.fg("muted", `推荐理由：${q.recommendation}`));
						}
						lines.push("");

						const opts = currentOptions();
						const currentAns = answers.get(q.id);
						for (let i = 0; i < opts.length; i++) {
							const opt = opts[i];
							const focused = i === optionIndex;
							const picked =
								currentAns &&
								((opt.isOther && currentAns.wasCustom) || (!opt.isOther && currentAns.optionId === opt.id));
							const cursor = focused ? theme.fg("accent", "▸ ") : "  ";
							const badge = opt.recommended ? theme.fg("success", " ★推荐") : "";
							const check = picked ? theme.fg("success", " ✓") : "";
							const titleText = focused
								? theme.fg("accent", theme.bold(opt.label))
								: theme.fg("text", opt.label);
							addWrapped(` ${cursor}`, `${titleText}${badge}${check}`);
							if (opt.tradeoff) {
								addWrapped("     ", theme.fg("dim", opt.tradeoff));
							}
							if (picked && currentAns.comment) {
								addWrapped("     ", theme.fg("muted", `评价：${currentAns.comment}`));
							}
						}
					}

					if (input) {
						const what =
							input.kind === "custom" ? "输入自定义决定" : input.kind === "overall" ? "对整组问题的评价" : `选「${input.option.label}」，并附评价`;
						lines.push("");
						addWrapped(" ", theme.fg("accent", `${what}（Enter 确认，Esc 收起并保留）：`));
						for (const edLine of editor.render(Math.max(16, w - 2))) {
							lines.push(` ${edLine}`);
						}
					}

					lines.push("");
					if (!input) {
						const recHint = allHaveRecommendation ? (isMulti ? " • A 其余采纳推荐" : " • A 采纳推荐") : "";
						const help = isMulti
							? isSubmitTab
								? `Enter 提交 • C 写总评 • Tab/←→ 切题${recHint} • Esc 退出`
								: `↑↓ 选项 • Enter 确认 • C 选中并评价 • Tab/←→ 切题${recHint} • Esc 退出`
							: `↑↓ 选项 • Enter 确认 • C 选中并评价${recHint} • Esc 退出`;
						addWrapped(" ", theme.fg("dim", help));
					}
					lines.push(theme.fg("accent", "─".repeat(w)));

					cachedLines = lines;
					return lines;
				}

				return {
					render,
					invalidate: () => {
						cachedLines = undefined;
					},
					handleInput,
				};
			});

			const lines = result.answers.map(answerText);
			if (result.overallComment) lines.push(`用户总评：${result.overallComment}`);
			if (result.cancelled) {
				const kept = lines.length > 0 ? `退出前已填、但没有提交的内容：\n${lines.join("\n")}` : "没有填任何内容。";
				return {
					content: [{ type: "text", text: `用户退出了提问卡片，这些问题还没有定。${kept}` }],
					details: result,
				};
			}
			return {
				content: [{ type: "text", text: lines.join("\n") }],
				details: result,
			};
		},

		renderCall(args, theme) {
			const qs = (args.questions as GrillQuestion[]) || [];
			const labels = qs.map((q) => `${q.id}.${q.title || ""}`).join(", ");
			const text =
				theme.fg("toolTitle", theme.bold("grill_ask ")) +
				theme.fg("muted", `${qs.length} 题`) +
				(labels ? theme.fg("dim", ` (${labels})`) : "");
			return new Text(text, 0, 0);
		},

		renderResult(result, _options, theme) {
			const details = result.details as GrillResult | undefined;
			if (!details) {
				const text = result.content[0];
				return new Text(text?.type === "text" ? text.text : "", 0, 0);
			}
			if (details.cancelled) {
				const kept = details.answers.length > 0 ? `（已填 ${details.answers.length} 题，未提交）` : "";
				return new Text(theme.fg("warning", `已退出提问${kept}`), 0, 0);
			}
			const lines = details.answers.map((a) => {
				const custom = a.wasCustom ? theme.fg("muted", "(自定义) ") : "";
				return `${theme.fg("success", "✓ ")}${theme.fg("accent", `${a.id}.${a.title}`)}: ${custom}${a.label}${a.comment ? theme.fg("muted", `（评价：${a.comment}）`) : ""}`;
			});
			if (details.overallComment) lines.push(theme.fg("muted", `总评：${details.overallComment}`));
			return new Text(lines.join("\n"), 0, 0);
		},
	});
}
