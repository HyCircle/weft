# ai-workflow

English | [中文](README.md)

A **semi-automated multi-agent development workflow** you can install into any git project. The agent you are chatting with (Claude Code, Codex, or Cursor) acts as the *owner*. When it pays off, it hands implementation to cheaper external models and sends the result to a model from another family for independent review. Long-lived design goes into ADRs, each session is archived by the agent that did the work, and lessons for recurring kinds of tasks become project skills.

This repository is the **single source** of the workflow. It installs as a command-line tool, `wf`, and `wf init` sets it up in the project you want to work on.

---

## What it's for

- **Spend expensive-model time on judgment.** The main agent understands the goal, breaks down the problem, and rules on results. Writing code and running experiments can go to cheaper models.
- **No model grades its own work.** Reviews go by default to a different model family from the one that did the work: for example, Grok writes and GPT reviews.
- **Context on demand.** The root instructions in `AGENTS.md` are a router that says what to read when; agents don't preload the whole doc set. The discipline file, the session UUID, and where the working notes are are injected by hooks at session start and after compaction, so nothing depends on the agent remembering to read them.
- **Design stays coherent.** ADRs are one per topic and record the current design as a slow-changing layer that can still be revised. When the project grows complex, `/holistic` reviews the whole design and merges or removes what's redundant.
- **Changes and claims both pass another model.** Before asking you to approve a commit that changes behavior, the owner runs `wf review` once and hands you the settled findings together with the commit request. Experimental claims, important plans, and documents for others go through `/challenge`.
- **Lessons have a home.** What a session learns is sorted by kind: practices for recurring tasks go into project skills, this project's collaboration requirements into `AGENTS.md`, your cross-project personal preferences into each agent's user-level preferences file, project facts into project docs. Project knowledge lives in the repo, where every agent can read it.

## Core concepts

### Six roles (skills you run as slash commands in the main agent)

| Command | Role | What it does |
|---|---|---|
| `/grill` | Settle it with you | For anything you have to decide (system design, trade-offs, document structure): records your intent and your own words, checks every fact it can itself, then each round lists the open questions, numbered, each with a recommended answer, so "agree" accepts it. When nothing is open, the result goes into an ADR, TODO, or a brief. No code. |
| `/planner` | Owner | Owns the outcome of the task. Reads the current state and weighs uncertainty, risk, and whether delegating pays off. Then either does the work itself or writes a short brief and dispatches it. Finally it verifies the result and decides whether the task is done. Keeps working notes as it goes, and runs `wf review` before asking you to commit. |
| `/finishing` | Wrap-up | The agent that did the work writes a session archive (the user's own words, decisions and reasons, verified vs. unverified conclusions, open items), sorts what was learned to where it belongs (skill candidates: none by default, at most two; feedback on the workflow itself is recorded separately), rewrites the relevant TODO items in the standard format, and replies with a handoff and an opening prompt for the next session. |
| `/cleaning` | Cleanup | Run on demand (every few sessions, or when docs look stale). Screens skill candidates from recent archives and collects workflow feedback; reviews project skills, collaboration conventions, and agent-private memory; reads and tidies TODO item by item; sweeps everything inside the project's writable scope; prunes old scratch and old archives. Mechanical fixes are applied directly; judgment calls go into one confirmation list you tick off. |
| `/holistic` | Overall review | Run on a strong model when the project grows complex or a major phase ends. Reads architecture, every ADR, and the key code; finds cross-ADR conflicts, overlap, seam bugs, and needless complexity; proposes an overall plan to merge, delete, and simplify, then executes what you confirm. |
| `/challenge` | Outside review | A strong model from another family looks only for problems in one piece of work: experimental and numerical claims (it seeks counter-evidence and reproduces it, at most two rounds), plans and design drafts (checked against your intent), and documents about to be finalized (cold read). Each point is settled. Ordinary code changes use the pre-commit `wf review` instead. |

Two more roles are called by `wf`. You don't talk to them directly:

- **worker**: a model in an external CLI (`cursor-agent`, `codex`, or `claude`). It edits code in the current working tree according to the brief, never commits, and its final reply is its report.
- **reviewer**: a read-only external model. It reads the changes and the brief, judges whether they are safe to commit, and lists problems.

### Where each kind of document lives

| Location (after install) | Contents | Committed? |
|---|---|---|
| `AGENTS.md` (repo root) | Project tool conventions, collaboration conventions, the doc router (what to read when), and the project skill list. The root instructions shared by all three harnesses. | Yes, in track mode |
| `.workflow/kit/discipline.md` | Six standing rules (less is more, no patch-on-patch, no reflexive fallbacks, …), injected by hook at session start | No (copy of the kit) |
| `.workflow/kit/adr.md` | When an ADR is worth writing, its format, and how to write it | No (copy of the kit) |
| `.workflow/decisions/NNNN-slug.md` | ADRs: the current design, one per topic. When the design changes, edit the text; when it changes wholesale, rewrite the ADR. | Yes, in track mode |
| `.workflow/architecture.md` | Global map of the current system. When it conflicts with an ADR, the ADR wins. | Yes, in track mode |
| `.workflow/TODO.md` | Next steps, things waiting on others, and known issues. At most two lines per item, no progress notes; deleted when done. | Yes, in track mode |
| `.workflow/skills/<name>/` | Project skills per task type: steps, pitfalls, verification checklist. `wf init` links them into each agent's skill entry; listed in `AGENTS.md` | Yes, in track mode |
| `.workflow/scratchpad/` | Session directories (`<session-UUID>/`, with working notes and briefs), run outputs, and other temporary files | No |
| `.workflow/scratchpad/_archive/` | Session archives written by finishing, kept long-term on this machine and skipped by routine cleanup | No |

---

## Prerequisites

| Dependency | Used for |
|---|---|
| Linux, macOS, or WSL; git | Runtime environment |
| [uv](https://docs.astral.sh/uv/) (or pipx), Python 3.10+ | Installing `wf`; `wf` uses only the standard library |
| At least one main agent: Claude Code / Codex / Cursor | Running the `/grill`, `/planner`, … skills |
| Dispatch CLIs: any of `cursor-agent`, `codex`, `claude`, logged in | Calling workers, reviewers, and outside reviews |

> If you don't dispatch work or run reviews, you can skip the dispatch CLIs.

---

## Quick start

### 1. Install `wf` and set up your project

```bash
uv tool install git+<this-repo-url>   # installs the wf command; upgrade with: uv tool upgrade ai-workflow
cd /path/to/your-project
wf init                               # track mode, Claude Code entry only, by default
```

Common options:

```bash
wf init --backends cc,codex           # entries for both Claude Code and Codex
wf init --no-track                    # keep all workflow files out of version control
```

`wf init` also registers two hooks for the chosen backends (Claude Code: `.claude/settings.local.json`; Codex: `.codex/hooks.json`). At session start, resume, and after compaction they inject the discipline file, the session UUID, and the path of the working notes (not their full text); on every prompt they inject the one-line reminder `WF_REMINDER` from `workflow.env`. Before first use in Codex, review and trust them under `/hooks`; the project must also be trusted.

Re-running `wf init` is how you upgrade; without options it keeps the mode and backends already installed. It overwrites `.workflow/kit/` and refreshes skill links and hook entries. ADRs, architecture, TODO, project skills, `workflow.env`, and an existing `AGENTS.md` are left alone.

Upgrading from 0.3: models are now two tiers. Remove `WF_REVIEW_MODEL_STRONG` from `workflow.env` and change the model tiers in the project tool conventions of `AGENTS.md` to `worker` / `review` (or just delete the `strong` line). The next `/cleaning` proposes moving old playbooks in `.workflow/patterns/` to project skills.

### 2. Fill in local config

The first `wf init` creates `.workflow/workflow.env`. Edit it for your project:

```bash
WF_TEST_CMD="uv run pytest"                      # how wf run --review runs tests, e.g. "npm test", "go test ./..."

# Dispatch models, written as "backend/model". Backend is cursor | codex | claude; cursor if omitted.
WF_WORKER_MODEL="cursor/grok-4.7-high"           # implementation
WF_REVIEW_MODEL="codex/gpt-6.2-sol"              # reviews, outside reviews, claim challenges: a different family from the worker
```

`cursor/`, `codex/`, and `claude/` name **which CLI makes the call**, not which company the model comes from. The reviewer must be from a different model family than the worker. In `wf` commands, `worker` and `review` refer to these two settings.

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

In the next session, paste the "opening prompt for the next session" from the handoff and carry on. Every few sessions, run `/cleaning`; when the project grows complex, run `/holistic` on a strong one.

---

## How a cycle works

```text
grill      record intent → check facts → numbered questions with recommendations, round by round → nothing open
           → write or merge ADR (cold read before freezing) / TODO / hand to planner
planner    read goal and current state → triage → do it yourself OR write a brief and dispatch (keeping working notes)
           → read results, verify the key call paths → rule → rework if needed
           → wf review before commit → settled findings sent with the commit request
worker     implement within the brief's goal and boundaries; report results, deviations, contradictions
reviewer   read-only review of the actual changes; list of problems
finishing  write archive → sort what was learned → rewrite TODO items → hand off
cleaning   (on demand) screen skill candidates, collect workflow feedback → knowledge layer and TODO → repo-wide sweep
           → prune scratch and archives → fix mechanical items, list judgment calls
holistic   (on demand) read the whole design → find cross-ADR problems → overall plan → execute after user confirms
challenge  (on demand) claim challenge / plan review / cold read → settle each → design points to user
```

Not every task needs the full cycle. The planner makes small local fixes itself. `/grill` is only for things you need to decide. Implementation reviews are added only when the risk justifies them; the pre-commit review covers only changes to behavior: one round, plus one follow-up if a blocking problem was fixed. If the same problem survives two rounds of fixes, the agent stops and explains instead of trying a third.

### Dispatching: write a brief

Briefs go in the session directory, `.workflow/scratchpad/<session-UUID>/WO-current.md`. The template is `.workflow/kit/skills/planner/WO-TEMPLATE.md`:

```markdown
# Add a TTL to the cache layer

Goal: cache entries expire 10 minutes after they are written; reading an expired entry falls through to the source; every page load reads the cache

Basis and boundaries: ADR-0003; only touch src/cache/, leave the public interface alone

Deliverables and evidence: unit tests for expiry and fall-through; a log excerpt from one real call
```

### `wf` commands

```bash
wf run <brief>                      # the worker implements; results go back to the planner
wf run <brief> --review             # implement + tests + independent review
wf run --resume <run-dir> <note>    # continue that run's worker session: rework, or finish after a timeout
wf review <brief> [--model MODEL]   # independent review (no tests); by default all changes in the working tree against HEAD
                                    # to review only part of it, or committed code, state the scope in the brief
wf review --resume <run-dir> <note> # follow-up review: the same reviewer only checks last round's problems
wf ask <model> <prompt-files...> [--out FILE] [--write]
                                    # the call primitive, read-only by default: outside reviews, plan reviews, cold reads, and claim challenges use it
wf log <run-dir-name>               # when a run seems stuck: time since its last activity and its last 10 actions
wf init [--track|--no-track] [--backends cc,codex,cursor]
wf hook session-start|prompt        # called by the agents' hooks; you don't run it by hand
```

`run` / `review` print only the run directory name and each call's full reply. A failed or timed-out call adds the reason and its last few actions; files of the owner that the worker changed are listed.

Model arguments are `worker` / `review` or `backend/model`. Worker and reviewer prompts start with the discipline file. The reviewer reports a problem only if all three hold: this change introduced it (or the change doesn't really solve the problem), it can happen in the usage scenario the brief describes, and the wrong result can be named. Needless mechanisms, simpler fixes, and pre-existing issues go at the end, one line each. That is why a commit-review brief states the usage scenario.

`--resume` continues the backend's own session, so there is no background to repeat. The model and session ID come from that run directory, so a run you stopped can be continued too.

Each `run` / `review` keeps its outputs in `.workflow/scratchpad/runs/<timestamp>-<random-suffix>/`:

| File | Contents |
|---|---|
| `brief.md` | Snapshot of this round's input |
| `report.md` | The worker's report (its own account; the planner verifies it) |
| `review.md` | The review sheet |
| `test.log` | Test output (with `run --review`) |
| `models.json` | Model of each call, used by `--resume` |
| `*-prompt.md`, `*.log` | The prompts actually sent and the raw output streams (you can `tail -f` them) |
| `.done` | Outputs are final and can be cleaned up by age |

Exit codes: 0 means every call finished normally (not that the work passed); 2 means a call failed. The planner makes the final call: green tests only prove that the assertions that ran hold.

**Overreach check**: before and after the worker runs, `wf` compares the owner-authored files (`.workflow/decisions/`, `architecture.md`, `.workflow/skills/`, `AGENTS.md`); anything the worker changed is listed in the output. Changes that existed before dispatch don't count.

**Read-only**: cursor uses its read-only mode; claude has editing tools disabled; codex is constrained by the prompt. None of them run in a sandbox.

### Wrap-up and archiving

`/finishing` has the main agent of the session write the archive itself: `.workflow/scratchpad/_archive/NN-YYYYMMDD-<slug>.md`, whose first line records the backend, session UUID, branch, and HEAD. The writer is the agent that did the work and saw the tool output and the failed attempts, so nothing has to be extracted and compacted afterwards. The user's constraints, corrections, and decisions are quoted verbatim; verified and unverified conclusions are listed separately.

Archives are cold storage: not read by default, only when you need to trace something back. Experience that should be picked up next time you do the same kind of task belongs in a project skill. `/cleaning` lists old archives that can go, for you to confirm. Archives are kept long-term on your machine, but git ignores them. **They are not a backup.**

---

## Project layout after install

```text
your-project/
├── AGENTS.md                    # root instructions: tool conventions + doc router
├── .workflow/
│   ├── kit/                     # copy of the kit (overwritten on every wf init)
│   │   ├── discipline.md  adr.md
│   │   ├── skills/{grill,planner,finishing,cleaning,holistic,challenge}/
│   │   └── workflow.env.example
│   ├── decisions/                   # ADRs, created when the first one is written per adr.md
│   ├── architecture.md  TODO.md     # you create these
│   ├── skills/<name>/SKILL.md       # project skills, created when cleaning merges the first one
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

In no-track mode your ADRs exist only on your machine; if you lose them, they're gone. To switch modes, re-run `wf init` with `--track` or `--no-track`. The exclude block is rewritten every time.

### Backend entries (`--backends`)

| Value | What it creates |
|---|---|
| `cc` (default) | one symlink per skill under `.claude/skills/`; hooks in `.claude/settings.local.json` |
| `codex` | one symlink per skill under `.agents/skills/`; hooks in `.codex/hooks.json` |
| `cursor` | Cursor reads `.claude`/`.agents`, so no entry of its own; if cursor is the only backend, it borrows `.claude/skills` |

Skills come from two sources: the kit's `.workflow/kit/skills` and the project's `.workflow/skills`. The entry directory belongs to the project: each skill from either source gets a relative symlink in it, and you can still put other skills there directly. Rerunning `wf init` only manages the symlinks that point into those two sources: it adds new skills and removes ones whose source is gone, and leaves other entries alone; on a name clash the existing entry wins and `wf init` tells you. In hook config files, other entries keep their content and position; only the `wf hook` entries are replaced in place. If a hook config file is tracked by git (shared with a team), `wf init` leaves it alone and tells you how to add the hooks locally. The installed backends are recorded in the exclude block and reused on rerun.

There's no uninstall command. To remove it by hand, delete `.workflow/kit/` (or all of `.workflow/`), the symlinks into `.workflow` under `.claude/skills` and `.agents/skills`, and the `wf hook` entries in the hook config. Then remove the lines from `ai-workflow BEGIN` to `END` in `.git/info/exclude`.

---

## Repository layout (for maintainers)

```text
ai-workflow/
├── pyproject.toml    # package definition; wf entry point
├── wf/               # the command-line tool (standard library only)
│   ├── cli.py        # command entry and config loading
│   ├── agent.py      # call primitive: three backends, timeout kills the process tree, extracts the final reply
│   ├── dispatch.py   # run / review: implement, overreach check, tests, review
│   ├── install.py    # init: project the kit, skill links, hook entries, ignore rules
│   ├── hook.py       # hook: inject context at session start and on each prompt
│   ├── kit/          # the workflow itself; wf init copies it into the project's .workflow/kit/
│   │   ├── discipline.md  adr.md
│   │   ├── skills/   # grill / planner / finishing / cleaning / holistic / challenge (with brief template, worker and reviewer preambles and resume notes, challenger, red-team, and cold-read prompts)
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
2. Before changing code in `wf/`, read `docs/failure-modes.md`.
3. Run the tests before committing: `uv run --group dev pytest tests -q`.
4. To update your machine: `uv tool install --reinstall .`, then re-run `wf init` in each project.
