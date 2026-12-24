# weft

English | [中文](README.md)

A **semi-automated multi-agent development workflow** you can install into any git project. The agent you are chatting with (Claude Code, Codex, or Cursor) acts as the *owner*. When it pays off, it hands implementation to cheaper external models and sends the result to a model from another family for independent review. Long-lived design goes into ADRs, each session is archived by the agent that did the work, and lessons for recurring kinds of tasks become project skills.

This repository is the **single source** of the workflow. It installs as a command-line tool, `weft`, and `weft init` sets it up in the project you want to work on.

---

## What it's for

- **Spend expensive-model time on judgment.** The main agent understands the goal, breaks down the problem, and rules on results. Writing code and running experiments can go to cheaper models.
- **No model grades its own work.** Reviews go by default to a different model family from the one that did the work: for example, Grok writes and GPT reviews.
- **Context on demand.** The root instructions in `AGENTS.md` are a router that says what to read when; agents don't preload the whole doc set. The discipline file, the session UUID, and where the working notes are are injected by hooks at session start and after compaction, so nothing depends on the agent remembering to read them.
- **Design stays coherent.** ADRs are one per topic and record the current design as a slow-changing layer that can still be revised. When the project grows complex, `/holistic` reviews the whole design and merges or removes what's redundant.
- **Another model checks it before you do.** Changes to behavior, experimental claims, plans that would be costly to get wrong, and documents about to be finalized all go through one independent `weft review` before they reach you. The owner settles each finding and sends it along with the result, so you don't have to remember to ask for a review.
- **Lessons have a home.** What a session learns is sorted by kind: practices for recurring tasks go into project skills, this project's collaboration requirements into `AGENTS.md`, your cross-project personal preferences into each agent's user-level preferences file, project facts into project docs. Project knowledge lives in the repo, where every agent can read it.

## Core concepts

### Five roles (skills you run as slash commands in the main agent)

| Command | Role | What it does |
|---|---|---|
| `/grill` | Settle it with you | For anything you have to decide (system design, trade-offs, document structure): records your intent and your own words, checks every fact it can itself, then each round lists the open questions, numbered, each with a recommended answer, so "agree" accepts it. When nothing is open, the result goes into an ADR, TODO, or a brief. No code. |
| `/planner` | Owner | Owns the outcome of the task. Reads the current state and weighs uncertainty, risk, and whether delegating pays off. Then either does the work itself or writes a short brief and dispatches it. Finally it verifies the result and decides whether the task is done. Keeps working notes as it goes, and runs `weft review` before handing you a change or a conclusion. |
| `/finishing` | Wrap-up | The agent that did the work writes a session archive (the user's own words, decisions and reasons, verified vs. unverified conclusions, open items, where the lessons belong), rewrites the relevant TODO items, and replies with a handoff, an opening prompt, and how many archives await cleanup. It leaves slow-changing documents such as skills and conventions alone. |
| `/cleaning` | Cleanup | Run on demand (at around 10 pending archives, or when docs look stale). Weighs the candidates of several sessions together and updates project skills and collaboration conventions mainly by rewriting and merging; checks that recent changes landed; tidies TODO item by item; sweeps everything inside the project's writable scope; prunes bulky old scratch (archives, notes, and other text are all kept). Fixes backed by evidence are applied directly; judgment calls go into one list for you to confirm. |
| `/holistic` | Overall review | Run on a strong model when the project grows complex or a major phase ends. Reads architecture, every ADR, and the key code; finds cross-ADR conflicts, overlap, seam bugs, and needless complexity; proposes an overall plan to merge, delete, and simplify, then executes what you confirm. |

Two more roles are called by `weft`. You don't talk to them directly:

- **worker**: a model in an external CLI (`cursor-agent`, `codex`, `claude`, `pi`, or `agy`). It edits code in the current working tree according to the brief, never commits, and its final reply is its report.
- **reviewer**: a read-only external model. It reviews whatever the brief names (changes, existing code, a plan, conclusions, or a document), judges whether it can be relied on for the purpose the brief states, and lists problems.

### Where each kind of document lives

| Location (after install) | Contents | Committed? |
|---|---|---|
| `AGENTS.md` (repo root) | Project tool conventions, collaboration conventions, the doc router (what to read when), and the project skill list. The root instructions shared by all three harnesses. | Yes, in track mode |
| `.workflow/kit/discipline.md` | Six standing rules (less is more, no patch-on-patch, no reflexive fallbacks, …), injected by hook at session start | No (copy of the kit) |
| `.workflow/kit/adr.md` | When an ADR is worth writing, its format, and how to write it | No (copy of the kit) |
| `.workflow/decisions/NNNN-slug.md` | ADRs: the current design, one per topic. When the design changes, edit the text; when it changes wholesale, rewrite the ADR. | Yes, in track mode |
| `.workflow/architecture.md` | Global map of the current system. When it conflicts with an ADR, the ADR wins. | Yes, in track mode |
| `.workflow/TODO.md` | Next steps, things waiting on others, and known issues. At most two lines per item, no progress notes; deleted when done. | Yes, in track mode |
| `.workflow/skills/<name>/` | Project skills per task type: steps, pitfalls, verification checklist. `weft init` links them into each agent's skill entry; listed in `AGENTS.md` | Yes, in track mode |
| `.workflow/scratchpad/` | Session directories (`<session-UUID>/`, with working notes and briefs), run outputs, and other temporary files | No |
| `.workflow/scratchpad/_archive/` | Session archives written by finishing, kept long-term on this machine; cleanup never deletes them | No |

---

## Prerequisites

| Dependency | Used for |
|---|---|
| Linux, macOS, or Windows; git | Runtime environment; see below for Windows |
| [uv](https://docs.astral.sh/uv/) (or pipx), Python 3.10+ | Installing `weft` |
| At least one main agent: Claude Code / Codex / Cursor | Running the `/grill`, `/planner`, … skills |
| Dispatch CLIs: any of `cursor-agent`, `codex`, `claude`, `pi`, `agy`, logged in | Calling workers and reviewers |

> If you don't dispatch work or run reviews, you can skip the dispatch CLIs.

**Native Windows**:

- Turn on Developer Mode in the system settings first; the skill symlinks can't be created without it. Use Git for Windows: Claude Code runs hooks in the bash that comes with it.
- Calls have been tested with the real `claude`, `codex`, and `agy`; `pi` only with a fake CLI; `cursor-agent` is not supported. The default worker model is a cursor one, so change it in `workflow.env`.
- Use a project directory from either Windows or WSL, not both; clone it twice if you need both. The hooks contain paths of one system, and each side would overwrite the other's.
- When Claude Code or Codex stops a background `weft`, the call it made ends too. If you stop it by hand, use `taskkill /T`: ending only `weft.exe` leaves the model running.

---

## Quick start

### 1. Install `weft` and set up your project

```bash
uv tool install git+<this-repo-url>   # installs the weft command; upgrade with: uv tool upgrade weft
cd /path/to/your-project
weft init                               # track mode, Claude Code entry only, by default
```

Common options:

```bash
weft init --backends cc,codex           # entries for both Claude Code and Codex
weft init --no-track                    # keep all workflow files out of version control
```

`weft init` also registers two hooks for the chosen backends (Claude Code: `.claude/settings.local.json`; Codex: `.codex/hooks.json`). At session start, resume, and after compaction they inject the discipline file, the session UUID, and the path of the working notes (not their full text); on every prompt they inject the one-line reminder `WF_REMINDER` from `workflow.env`. Before first use in Codex, review and trust them under `/hooks`; the project must also be trusted. Since 0.176, Codex gives the model only skill names by default, not their descriptions; to let it decide for itself when to use a skill, set `omit_skill_descriptions = false` under `[features]` in `~/.codex/config.toml`.

Re-running `weft init` is how you upgrade; without options it keeps the mode and backends already installed. It overwrites `.workflow/kit/` and refreshes skill links and hook entries. ADRs, architecture, TODO, project skills, `workflow.env`, and an existing `AGENTS.md` are left alone.

Upgrading from 0.6 or earlier: the package `ai-workflow` and its command `wf` are now both called `weft`. After installing the new version, re-run `weft init` in every project to point its hooks at the new command, then remove the old version with `uv tool uninstall ai-workflow`; change any `wf` commands in `AGENTS.md` yourself. Settings that start with `WF_` keep their names.

Upgrading from 0.3, in addition: models are now two tiers. Remove `WF_REVIEW_MODEL_STRONG` from `workflow.env` and change the model tiers in the project tool conventions of `AGENTS.md` to `worker` / `review` (or just delete the `strong` line). The next `/cleaning` proposes moving old playbooks in `.workflow/patterns/` to project skills.

**Optional tools** live in repositories of their own and also work without this workflow. Install them once per machine, not per project:

```bash
weft add                                # list the optional tools
weft add doc-review                     # install the command and link its skill for Claude Code and Codex; re-run to update
```

### 2. Fill in local config

The first `weft init` creates `.workflow/workflow.env`. Edit it for your project:

```bash
WF_TEST_CMD="uv run pytest"                      # how weft run --review runs tests, e.g. "npm test", "go test ./..."

# Dispatch models, written as "backend/model". Backend is cursor | codex | claude | pi | agy; cursor if omitted.
WF_WORKER_MODEL="cursor/grok-4.7-high"           # implementation
WF_REVIEW_MODEL="codex/gpt-6.2-sol"              # independent reviews: a different family from the worker
```

The prefix names **which CLI makes the call**, not which company the model comes from. `pi` model names include the provider, as in `pi/deepseek/deepseek-flash`; `agy` is the Antigravity CLI, as in `agy/gemini-helium-high` (list names with `pi --list-models` and `agy models`). The reviewer must be from a different model family than the worker. In `weft` commands, `worker` and `review` refer to these two settings.

### 3. Add project info

- In `AGENTS.md`, under the project tool conventions, describe this project's stack.
- Create `.workflow/architecture.md` and `.workflow/TODO.md` as needed.
- Put the one or two requirements that long sessions tend to forget (e.g. the language to use) in `WF_REMINDER` in `workflow.env`; it is injected on every prompt.
- **Claude Code users**: with no `CLAUDE.md` in the project, Claude Code reads the root `AGENTS.md` directly; if you have a `CLAUDE.md`, add the line `@AGENTS.md` to it.
- **Cross-project personal preferences** (language, report format) go in each agent's user-level file: `~/.codex/AGENTS.md` for Codex, `~/.claude/CLAUDE.md` for Claude Code. These live in your home directory, not in the project.

### 4. Run a first cycle

```text
/grill What caching approach should we use?  # something to decide: settle it, produce an ADR
/planner Implement the cache per ADR-0001    # delivery: planner does it or dispatches
/finishing                                   # wrap-up: archive, update TODO, hand off
```

In the next session, paste the "opening prompt for the next session" from the handoff and carry on. The wrap-up tells you how many archives are pending; at around 10, run `/cleaning`; when the project grows complex, run `/holistic` on a strong one.

---

## How a cycle works

```text
grill      record intent → check facts → numbered questions with recommendations, round by round → nothing open
           → write or merge ADR (independent review before freezing) / TODO / hand to planner
planner    read goal and current state → triage → do it yourself OR write a brief and dispatch (keeping working notes)
           → read results, verify the key call paths → rule → rework if needed
           → weft review before handing over a change or conclusion → settled findings sent with the result
worker     implement within the brief's goal and boundaries; report results, deviations, contradictions
reviewer   read-only review of whatever the brief names; list of problems
finishing  write archive (lessons recorded as candidates) → rewrite TODO items → hand off
cleaning   (on demand) weigh candidates from several sessions → knowledge layer and TODO → repo-wide sweep
           → prune old scratch → fix mechanical items, list judgment calls
holistic   (on demand) read the whole design → find cross-ADR problems → overall plan → execute after user confirms
```

Not every task needs the full cycle. The planner makes small local fixes itself. `/grill` is only for things you need to decide. Independent review is one round, after which the owner checks its own fixes; if the change has grown, it asks you before a follow-up review; pure wording and formatting changes are not reviewed. If the same problem survives two rounds of fixes, the agent stops and explains instead of trying a third.

### Dispatching: write a brief

Briefs go in the session directory, `.workflow/scratchpad/<session-UUID>/WO-current.md`. The template is `.workflow/kit/skills/planner/WO-TEMPLATE.md`:

```markdown
# Add a TTL to the cache layer

Goal: cache entries expire 10 minutes after they are written; reading an expired entry falls through to the source; every page load reads the cache

Basis and boundaries: ADR-0003; only touch src/cache/, leave the public interface alone

Deliverables and evidence: unit tests for expiry and fall-through; a log excerpt from one real call
```

### `weft` commands

```bash
weft run <brief>                      # the worker implements; results go back to the planner
weft run <brief> --review             # implement + tests + independent review
weft run --resume <run-dir> <note>    # continue that run's worker session: rework, or finish after a timeout
weft review <brief>                   # independent review of whatever the brief names: changes, existing code, a plan, experimental claims, a document
                                      # nothing named: all changes in the working tree against HEAD; runs no tests
weft review --resume <run-dir> <note> # follow-up review: the same reviewer only checks last round's problems
weft ask <prompt-file>                # any question that isn't a review, read-only; --resume asks a follow-up
weft log <run-dir-name>               # when a run seems stuck: running or stopped, its latest activity, and its last 10 actions
weft init [--track|--no-track] [--backends cc,codex,cursor]
weft add [name] [--from source]         # install an optional tool; lists them without a name
weft hook session-start|prompt        # called by the agents' hooks; you don't run it by hand
```

`run` / `review` / `ask` print only the run directory name and each call's full reply. A failed or timed-out call adds the reason and its last few actions; files of the owner that the worker changed are listed.

All three take `--model backend/model` to switch models for one call; a single call runs for at most an hour. Worker and reviewer prompts start with the discipline file. The reviewer judges whether the thing under review can be relied on for the purpose the brief states, and reports a problem only if all three hold: it belongs to the thing under review, normal use will run into it, and the wrong result can be named. Rare edge cases don't count unless the damage could not be undone; needless mechanisms and simpler approaches go at the end, one line each. That is why the brief states the purpose and the usage scenario.

`--resume` continues the backend's own session, so there is no background to repeat. The model and session ID come from that run directory, so a run you stopped can be continued too.

Each `run` / `review` / `ask` keeps its outputs in `.workflow/scratchpad/runs/<timestamp>-<random-suffix>/`:

| File | Contents |
|---|---|
| `worker.md` | The worker's report (its own account; the planner verifies it) |
| `review.md`, `ask.md` | The review sheet; the reply to a question |
| `test.log` | Test output (with `run --review`) |
| `run.json` | The `weft` process ID and the model of each call, used by `--resume` and `weft log` |
| `*-prompt.md`, `*.log` | The prompts actually sent (including the brief) and the raw output streams (you can `tail -f` them) |

Exit codes: 0 means every call finished normally (not that the work passed); 2 means a call failed. The planner makes the final call: green tests only prove that the assertions that ran hold.

**Overreach check**: before and after the worker runs, `weft` compares the owner-authored files (`.workflow/decisions/`, `architecture.md`, `.workflow/skills/`, `AGENTS.md`); anything the worker changed is listed in the output. Changes that existed before dispatch don't count.

**Read-only**: cursor uses its read-only mode; claude, pi, and agy have editing tools disabled but keep the shell; codex is constrained by the prompt. None of them run in a sandbox.

### Wrap-up and archiving

`/finishing` has the main agent of the session write the archive itself: `.workflow/scratchpad/_archive/NN-YYYYMMDD-<slug>.md`, whose first line records the backend, session UUID, branch, and HEAD. The writer is the agent that did the work and saw the tool output and the failed attempts, so nothing has to be extracted and compacted afterwards. The user's constraints, corrections, and decisions are quoted verbatim; verified and unverified conclusions are listed separately.

When you continue earlier work, the next session starts by reading that session's archive; the others are read only when you need to trace something back; `/cleaning` moves processed ones, unchanged, to `_archive/old/`. Experience that should be picked up next time you do the same kind of task belongs in a project skill. Archives are kept long-term on your machine and `/cleaning` never deletes them, but git ignores them. **They are not a backup.**

---

## Project layout after install

```text
your-project/
├── AGENTS.md                    # root instructions: tool conventions + doc router
├── .workflow/
│   ├── kit/                     # copy of the kit (overwritten on every weft init)
│   │   ├── discipline.md  adr.md
│   │   ├── skills/{grill,planner,finishing,cleaning,holistic}/
│   │   └── workflow.env.example
│   ├── decisions/                   # ADRs, created when the first one is written per adr.md
│   ├── architecture.md  TODO.md     # you create these
│   ├── skills/<name>/SKILL.md       # project skills, created by cleaning once you agree
│   ├── workflow.env                 # local config (including the per-prompt WF_REMINDER)
│   └── scratchpad/                  # scratch outputs (including <session-UUID>/, runs/, and _archive/)
├── .claude/skills/<skill> → ../../.workflow/{kit/skills,skills}/<skill>   # --backends cc
├── .claude/settings.local.json      # hook entries                       # --backends cc
├── .agents/skills/<skill> → ../../.workflow/{kit/skills,skills}/<skill>   # --backends codex
└── .codex/hooks.json                # hook entries                       # --backends codex
```

### track vs. no-track

Both modes produce the same files. The only difference is what's written to `.git/info/exclude`. Your committed `.gitignore` is never touched.

| Mode | Ignored locally | Committed |
|---|---|---|
| track (default) | `.workflow/kit/`, `workflow.env`, `scratchpad/`, backend entry dirs, `.codex/hooks.json` | `AGENTS.md`, `decisions/`, `architecture.md`, `TODO.md`, `.workflow/skills/` |
| `--no-track` | All of `.workflow/`, `AGENTS.md`, backend entry dirs, `.codex/hooks.json` | Nothing |

In no-track mode your ADRs exist only on your machine; if you lose them, they're gone. To switch modes, re-run `weft init` with `--track` or `--no-track`. The exclude block is rewritten every time.

### Backend entries (`--backends`)

| Value | What it creates |
|---|---|
| `cc` (default) | one symlink per skill under `.claude/skills/`; hooks in `.claude/settings.local.json` |
| `codex` | one symlink per skill under `.agents/skills/`; hooks in `.codex/hooks.json` |
| `cursor` | Cursor reads `.claude`/`.agents`, so no entry of its own; if cursor is the only backend, it borrows `.claude/skills` |

Skills come from two sources: the kit's `.workflow/kit/skills` and the project's `.workflow/skills`. The entry directory belongs to the project: each skill from either source gets a relative symlink in it, and you can still put other skills there directly. Rerunning `weft init` only manages the symlinks that point into those two sources: it adds new skills and removes ones whose source is gone, and leaves other entries alone; on a name clash the existing entry wins and `weft init` tells you. In hook config files, other entries keep their content and position; only the `weft hook` entries are replaced in place. If a hook config file is tracked by git (shared with a team), `weft init` leaves it alone and tells you how to add the hooks locally. The installed backends are recorded in the exclude block and reused on rerun.

There's no uninstall command. To remove it by hand, delete `.workflow/kit/` (or all of `.workflow/`), the symlinks into `.workflow` under `.claude/skills` and `.agents/skills`, and the `weft hook` entries in the hook config. Then remove the lines from `ai-workflow BEGIN` to `END` in `.git/info/exclude`.

---

## Repository layout (for maintainers)

```text
weft/
├── pyproject.toml    # package definition; weft entry point
├── weft/             # the command-line tool
│   ├── cli.py        # command entry and config loading
│   ├── agent.py      # call primitive: five backends, timeout kills the process tree, extracts the final reply
│   ├── dispatch.py   # run / review / ask / log: implementation, overreach check, tests, review, questions, progress
│   ├── install.py    # init: project the kit, skill links, hook entries, ignore rules
│   ├── tools.py      # add: the list of optional tools and their installation
│   ├── hook.py       # hook: inject context at session start and on each prompt
│   ├── kit/          # the workflow itself; weft init copies it into the project's .workflow/kit/
│   │   ├── discipline.md  adr.md
│   │   ├── skills/   # grill / planner / finishing / cleaning / holistic (with brief template, worker and reviewer preambles and resume notes)
│   │   └── workflow.env.example
│   └── seed/         # placed in the project on first install: AGENTS.md
├── tests/            # end-to-end tests with fake CLIs in place of models
└── docs/             # for maintainers only; not installed into projects
    ├── design.md             # design blueprint and trade-offs
    ├── failure-modes.md      # known failure modes (read before changing the mechanism)
    ├── MAINTAINERS.md        # maintenance process
    └── history/              # evidence and reasoning behind implemented proposals, not current policy
```

### Changing the workflow

1. Change this repo only, never the `.workflow/kit/` copy inside a project.
2. Before changing code in `weft/`, read `docs/failure-modes.md`.
3. Run the tests before committing: `uv run --group dev pytest tests -q`.
4. To update your machine: `uv tool install --reinstall .`, then re-run `weft init` in each project.
