# weft

English | [中文](README.md)

A multi-agent development workflow you install into a git project. The agent you talk to (Claude Code or Codex) is the owner: it does the work itself or hands it to a cheaper model, and when the work is complex or mistakes would be costly, it has a model from another vendor review the result before it reaches you. You make the decisions; the owner takes care of the rest.

weft is a command-line tool plus a set of skills written in Markdown, with no background service. It calls models through each vendor's own command-line tool, so it uses the logins and quotas you already have. The skills, the prompts, and weft's own messages are in Chinese.

## What it does

- **The reviewer is not the author.** Work that is complex, or where a mistake would be costly and hard to notice, is reviewed once by another vendor's model. The owner deals with each finding before handing you the result. You can also ask for a review at any time.
- **Expensive models focus on judgment.** Understanding the goal, breaking it down, and verifying results stay with the main agent. Writing code and running experiments can be handed off.
- **Decisions and lessons stay in the repo.** Design decisions become ADRs (architecture decision records), recurring tasks become project skills, and every session leaves an archive. A new session, or a different agent, can pick up from there.
- **A short set of rules.** Less is more, fix the root cause, no silent fallbacks: six in all, injected at the start of every session.

## Install

You need:

- Linux, macOS, or Windows (read [the notes below](#windows) first), git, [uv](https://docs.astral.sh/uv/), and Python 3.10+
- Claude Code, Codex, or Pi as the main agent. Cursor works too, but without hooks
- To hand off work or run reviews: the matching command-line tools, installed and logged in: `claude`, `codex`, `cursor-agent`, `pi`, `agy` (Antigravity CLI)

```bash
uv tool install git+https://github.com/HyCircle/weft
cd your-project
weft init                        # Claude Code only
weft init --backends cc,codex    # both Claude Code and Codex
weft init --backends pi          # Pi only (no .claude/.agents symlinks or hooks)
```

When using Pi (`@earendil-works/pi-coding-agent` 1.11+) as the main agent, also install the Pi package from this repo once (activates only inside trusted git repos initialized with `.workflow/`):

```bash
pi install git:github.com/HyCircle/weft
```

This adds automatic skill discovery, incremental rule & per-turn `WF_REMINDER` injection, post-compaction `notes.md` recovery, `/lead` `/grill` `/finishing` `/cleaning` `/holistic` and `/weft` commands, `weft_run` / `weft_review` / `weft_ask` tools that run in the background and hand their results back to the conversation (progress in the footer, `/weft stop` to stop one; quitting Pi or switching sessions stops them too), and `/grill` selection cards that take comments. Upgrade with `pi update`, remove with `pi remove git:github.com/HyCircle/weft`.

Then do three things:

1. **Choose the models.** Edit `.workflow/workflow.env` to match the tools you have, in the form `tool/model`. The part before the slash only picks the tool that makes the call; the models themselves should come from different vendors. What the main agent writes is reviewed too, so ideally the reviewer differs from it as well; if they match, the main agent switches to another reviewer for that call.

   ```bash
   WF_TEST_CMD="uv run pytest"              # how this project runs its tests
   WF_WORKER_MODEL="cursor/grok-4.7-high"   # does the work
   WF_REVIEW_MODEL="codex/gpt-6.2-sol"      # reviews it
   ```

2. **Write down the project's conventions.** Fill in the stack and your requirements in `AGENTS.md` at the repo root. If there is a `CLAUDE.md` or `CLAUDE.local.md` in the project or above it, or your Claude Code is an older version, it won't read `AGENTS.md` on its own: put the line `@AGENTS.md` in the project's `CLAUDE.md`.
3. **If you use Codex,** mark the project as trusted, then trust weft's two hooks under `/hooks`. To let it decide for itself when to use a skill, set `omit_skill_descriptions = false` under `[features]` in `~/.codex/config.toml`.

## Using it

In Claude Code, call a skill as a slash command, such as `/lead`. In Codex, write `$lead` or pick it from `/skills`. Day to day you only need the first three:

| Skill | When to use it |
|---|---|
| `/grill` | Something has to be decided: an approach, a trade-off, a design. It checks the facts first, then lists numbered questions, each with a recommendation, so you can just answer "agree". Writes no code |
| `/lead` | Something has to be done. It does the work or hands it off, verifies it, has it reviewed when that is called for, and comes back to you with the result |
| `/finishing` | The session is ending. Writes the archive, updates the TODO, and gives you an opening prompt for next time |
| `/cleaning` | About 10 archives have piled up, or the docs are out of date. Tidies docs and skills and deletes session directories and run records that are no longer needed |
| `/holistic` | The project has grown complex. A strong model reads the whole design and the key code to find what can be merged or deleted |

A typical round:

```text
/grill How should we do caching?               → you settle it together, recorded as ADR-0001
/lead Implement the cache as in ADR-0001    → work, tests, a review if needed; you decide whether to commit
/finishing                                     → archive, and an opening prompt for next time
```

For small changes go straight to `/lead`, or just talk as usual. The agent commits only when you agree. If a problem is still there after two rounds of fixes, it stops and explains instead of carrying on.

## Commands

The main agent normally runs these for you, but you can run them yourself:

```bash
weft run <brief>                  # have a worker do the work
weft run <brief> --review         # work, tests, independent review
weft review <brief>               # review only: whatever the brief names, or the uncommitted changes
weft ask <file>                   # any other question, read-only
weft log <run>                    # see how far a run has got
weft init                         # install into or upgrade the current project
```

- **A brief** is a file that states the goal, the basis and limits, and the evidence you want. Say who will use the result and when: the reviewer uses that to decide which problems are worth reporting. [Template (Chinese)](weft/kit/skills/lead/WO-TEMPLATE.md)
- **To continue an earlier session** for rework, a second review, or a follow-up question: `weft review --resume <run> <note-file>`, and likewise for `run` and `ask`. It works even if the run was stopped midway, and keeps the same model.
- **To switch the model for one call:** `--model tool/model`.
- **Time limits:** an hour per call and 10 minutes for the tests; after that the process and its children are ended.
- **Exit codes:** 0 only means the calls finished normally. It is also 0 when tests fail or the review finds problems, so read the output. 2 means a call failed; if the worker fails, tests and review are skipped.
- **Records:** the prompts, raw output, and replies of every run are in `.workflow/scratchpad/runs/<run>/`.

**Calls are not sandboxed.** Workers and reviewers run in your working tree with your permissions and can execute commands. For reviews and questions, "read-only" relies on each tool's own limits: claude, pi, and agy have their editing tools disabled; cursor uses its read-only mode (it can't run `git diff`, so it makes a poor reviewer); codex is only told so in the prompt. Workers don't commit. If one changes a file that belongs to the owner, such as an ADR or `AGENTS.md`, the output lists it.

## Where things live

| Location | Contents | In git |
|---|---|---|
| `AGENTS.md` | Project conventions, and which document to read when | Yes |
| `.workflow/decisions/` | ADRs: the current design decisions and the reasons for them | Yes |
| `.workflow/architecture.md` | A map of the whole system | Yes |
| `.workflow/skills/` | The project's own skills | Yes |
| `.workflow/TODO.md` | Next steps and known issues | No |
| `.workflow/workflow.env` | Settings for this machine | No |
| `.workflow/scratchpad/` | Session notes and run records; session archives are in `_archive/` | No |
| `.workflow/kit/` | The skills and rules that come with weft. Overwritten on upgrade, so don't edit them here | No |

`weft init` also creates symlinks to the skills in `.claude/` and `.agents/`, and registers two hooks. At session start one injects the rules and the session directory. On every prompt the other injects `WF_REMINDER` from `workflow.env`, a good place for something long sessions tend to forget, such as which language to use.

To keep all of this out of version control, use `weft init --no-track`. The ignore rules go into `.git/info/exclude`; your `.gitignore` is not touched. ADRs and `AGENTS.md` then exist only on your machine; files you have already committed stay tracked. Archives and the TODO are never in git in either mode, so back them up yourself if you need them.

## Optional tools

`weft add` lists the optional tools. `weft add doc-review` installs [doc-review](https://github.com/HyCircle/doc-review), for reviewing documents on a web page with comments.

## Windows

- Turn on Developer Mode in the system settings; symlinks can't be created without it.
- Use Git for Windows: Claude Code runs hooks in the bash that comes with it.
- For calls use `claude`, `codex`, `agy`, or `pi`, all tested on Windows with the real programs, though `pi` only with `weft ask`. `cursor-agent` is not supported; the default worker is a cursor model, so change it.
- Don't share one project directory between Windows and WSL. Clone it once for each.
- To stop a running weft by hand, use `taskkill /T /F /PID <pid>`. If you end only `weft.exe`, the model it called keeps running.

## Upgrading and removing

```bash
uv tool upgrade weft      # then run weft init again in every project
```

`weft init` keeps the options you chose before. It updates only `.workflow/kit/`, the symlinks, and the hooks, and leaves the files you wrote alone. Codex may ask you to trust the hooks again. If a hook settings file is committed to git, `weft init` leaves it alone and prints the commands to add by hand.

**Removing it from a project:** there is no command for this. Delete `.workflow/kit/`, the symlinks into `.workflow` from `.claude/skills` and `.agents/skills`, the `weft hook` entries in `.claude/settings.local.json` and `.codex/hooks.json`, and the part of `.git/info/exclude` from `ai-workflow BEGIN` to `END`. The rest of `.workflow/` is your own ADRs, TODO, project skills, and archives; delete it only if you no longer need it.

## Development

This repo manages itself with weft: [architecture.md](.workflow/architecture.md) describes the system, the [ADRs](.workflow/decisions/) explain why it is designed this way, and the [change-weft skill](.workflow/skills/change-weft/SKILL.md) covers how to make changes (all in Chinese). Run the tests with `uv run --group dev pytest tests -q`.

## License

[MIT](LICENSE)
