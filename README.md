# cheloassistant

A personal ticket-to-branch assistant for Claude Code. You give it a ticket inside any project. It reads that project's own Claude context, writes a spec, builds the change on its own branch, reviews it, and then asks you whether to commit and push. Your session is the orchestrator; specialist agents do the reading, writing and judging, and a small script owns the state and refuses illegal moves.

Status: personal project, in progress. Private repository, no license.

## Requirements

- Claude Code 2.1.91 or newer, for the plugin's `bin/` to be on the shell path. Developed on 2.1.332.
- `python3` 3.10 or newer, and `git`. The engine uses only the Python standard library.
- `npm` or any other package manager only if you let it install a project's declared dependencies.

## Install

The repository is both a plugin and a marketplace:

```bash
claude plugin marketplace add mateofalco0/cheloassistant
claude plugin install cheloassistant@cheloassistant-marketplace
```

For a private repository, Claude Code uses the GitHub credentials you already have (`gh auth login` followed by `gh auth setup-git`). To try it from a local clone without installing: `claude --plugin-dir <path>`.

## Commands

```
/cheloassistant ticket <text>    take a ticket through context, branch, spec, build, review and approval, then offer to commit and push
/cheloassistant run context      read this project's Claude context and report it
```

Not built yet: `start`, `stop`, `run` for other agents, `dashboard`, and opening the pull request.

## How a ticket moves

```
context -> worktree -> spec -> build -> review -> approve -> ready -> committed -> pushed
                                  ^         |
                                  +---------+   changes requested, at most 3 rounds
```

| Step | Agent | Model | What it does |
|---|---|---|---|
| context | `context` | `claude-sonnet-5-5` | Read-only. Reads the project's instructions, stack, architecture and conventions. Cites the project's own `CLAUDE.md` rules verbatim and first. |
| worktree | none | none | The script creates a git worktree and a new branch, named by the project's convention, from the branch the project is on. |
| spec | `spec-writer` | `claude-opus-4-8` | Writes `spec.md`: goal, scope, testable acceptance criteria, approach, tests, risks and assumptions. |
| build | `builder` | `claude-sonnet-5-5` | Implements the spec inside the worktree and leaves the changes uncommitted. |
| review | `reviewer` | `claude-haiku-5-5` | Judges the changes against the spec and the project's rules. Verdict `PASS` or `CHANGES`. |
| approve | `approver` | `claude-sonnet-5-5` | Final gate. `APPROVE` or `ESCALATE`, and a suggested commit message. |

After approval the orchestrator stops and asks what you want: add and commit, and whether to push. It runs only what your answer confirms.

## Where things live

State is kept outside your repositories, in `~/.cheloassistant/` (override with `CHELOASSISTANT_HOME`):

```
jobs/<id>/job.json        the job's stage, branch, worktree and round
jobs/<id>/ticket.md       your ticket, verbatim
jobs/<id>/context.md      the context report
jobs/<id>/spec.md         the spec
jobs/<id>/build.md        the builder's report; earlier rounds are archived as build-<n>.md
jobs/<id>/review-<n>.md   one review per round
jobs/<id>/decision.md     the approver's decision and suggested commit message
worktrees/<id>/           the job's worktree, on its own branch
```

Agents read and write there, and in the worktree, which are outside the project folder. Claude Code will ask for permission for those paths unless you add a permission rule for `~/.cheloassistant/`.

## Rules the engine enforces

Agents are told these rules in their prompts, and the engine also enforces them, because the engine's own git calls do not pass through shell hooks:

- A stage can only move to the next legal stage. A refused move changes nothing.
- The builder must not commit. A build that contains a commit, has no changes, or is not marked `STATUS: READY` is refused.
- A spec marked `BLOCKED:` is refused.
- At most 3 build rounds; after that the job goes to a human.
- Commits need explicit file paths that are really changed, a `type: summary` subject of at most 72 characters, a body that explains why, and no attribution of any kind.
- Pushes use `git push -u origin <branch>` and are never forced. They are refused for `main` or `master`, for a worktree that left its branch, for a project with no `origin`, and when the base branch is not on `origin` yet.
- Nothing is ever staged with `-A` or `.`.

## Development

```bash
uv venv && uv pip install pytest pytest-cov ruff mypy
.venv/bin/python -m pytest        # 100% coverage required
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy
```

The engine is `lib/cheloassistant_engine/`. `bin/cheloassistant-job` is a thin wrapper around it. The agents are in `agents/` and the orchestrating skill is `skills/cheloassistant/SKILL.md`.

## Known limits

- The commit and push steps are covered by unit tests with real git repositories, but have not yet been run end to end through the agents.
- With a one-line ticket the spec can read the ticket differently from run to run. Its "Risks and assumptions" section lists every guess.
- A project with no test tooling gets no tests: the flow never adds a framework or a dependency. The builder verifies with the checks the project has and says so.
