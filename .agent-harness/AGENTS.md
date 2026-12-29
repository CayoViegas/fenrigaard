# Fenrigaard — Agent Harness Bootstrap

Harness root: `.agent-harness`
Artifact root: `tooling/agent-harness`

Resolve both paths relative to the project root, not the current shell directory.
Use harness root for harness instructions.
Use artifact root for specs, plans, tasks, research, QA, audits, and completion reports.

Do not create root-level `specs/`, `tasks/`, `plans/`, `qa/`, `research/`, `audits/`, or `completion/`.

## Project Context

This repository is **Fenrigaard**, a **2D turn-based RPG built with Python and `pygame-ce`**, designed as a functional and highly extensible prototype (especially for expanding story, encounters, items, and enemies through data).

The repository was formerly called `dnd-2d`.

## Supported Runtimes

The harness runs on **Claude Code** and **Antigravity**. Everything under `.agent-harness/` is runtime-neutral and is the single source of truth. Each runtime only has thin adapters that point back here; never copy harness rules into an adapter.

| Concept | Claude Code | Antigravity |
|---|---|---|
| Entry point | `CLAUDE.md` | `.agents/rules/harness.md` |
| Workflow commands (`/harness-*`) | `.claude/skills/` | `.agents/skills/` |
| Spawn an independent subagent | `Agent` tool, using the role's definition in `.claude/agents/` | `invoke_subagent`, passing the role's agent file |

Wherever harness files say **spawn a subagent**, use the row above for the active runtime. When adding or renaming a workflow, update both adapter sets.

Artifacts are shared: a spec started in one runtime may be continued in the other. Read the spec `Status` and existing artifacts before resuming.

## Game Design Source of Truth

`docs/game-design.md` defines what the game is. It is **private**: ignored by Git, kept only on the user's machine, and never committed, pushed, or copied wholesale into versioned files. If it is missing, ask the user for it. Read it before creating, reviewing, or implementing a spec. Specs implement slices of it; if a spec or request contradicts it, raise the conflict with the user and update the document once decided.

## Global Repository Rules

- **English-only repository content:** All files committed to the repository — source code, comments, docstrings, tests, data files, specs, plans, tasks, QA reports, audits, completion reports, and Conventional Commit messages — must be written in **English**. (Chat responses follow the user's conversation language.)
- **Manual Git only:** Agents must **not** run Git commands that change the repository or the remote (`add`, `commit`, `branch`, `switch`, `merge`, `rebase`, `pull`, `push`, etc.); read-only commands are fine. Whenever a Git step is needed, give the user the exact commands in order, the files/folders to stage, and a suggested **Conventional Commits** message (in English).
- **Branch-based workflow:** work never happens directly on `master`. Each spec or contained change gets a `<type>/<short-slug>` branch (e.g., `feat/cavern-dungeon`, `refactor/rename-package`), reaches `master` through a pull request, and is followed by a local `pull` before the next branch starts. Before editing files, check the current branch and, if it is `master`, give the user the command to create the branch.

## Execution Modes: `lite` vs `full`

Every specification explicitly declares `Mode: lite` or `Mode: full`. The user may override the mode at any point before implementation.

### `lite` Mode (Default for Contained / Iterative Work)

Use `lite` for:
- Small to medium gameplay tweaks, balancing, or bugfixes
- Adding new enemies, items, skills, encounters, or story nodes using existing data schemas
- UI/HUD layout adjustments, visual polish, sprite/animation updates, or audio tweaks
- Tightly scoped changes (typically 1–3 files / single logical task) with low architectural risk

`lite` workflow:
1. `create-spec.md` drafts a concise spec (including a brief **Proposed Plan**) in `Draft`.
2. User reviews the spec/plan, requests updates via `update-spec.md` if needed, and explicitly approves (`Draft → Approved`).
3. `implement-spec.md` executes directly in one streamlined pass (no separate plan/task/QA/audit artifacts or subagent spawns required), runs `pytest` on pure logic + headless smoke check where practical, records **Delivery & Verification** (including a manual Playtest Checklist if visuals/UI/input changed) directly in the spec, and marks it `Complete`.

### `full` Mode (Core Systems & Extensible Architecture)

Use `full` for:
- Core engine systems (combat/turn system, grid/movement/pathfinding, scene manager, dialogue/story engine, AI framework, save/load)
- New or modified data schemas for extensible content (enemies, story, items, maps)
- Multi-module features or cross-cutting refactors

`full` workflow:
1. `create-spec.md` drafts the spec (including a high-level **Proposed Plan**) in `Draft`.
2. Optional: `review-spec.md` independently reviews the spec if requested by the user.
3. User reviews, requests updates via `update-spec.md` if needed, and explicitly approves (`Draft → Approved`).
4. `implement-spec.md` creates a plan and small tasks, and spawns independent subagents for these roles:
   - `spec-researcher` (only when genuine uncertainty exists)
   - `task-coder` (per task)
   - `qa-reviewer` (independent verification per task)
   - `spec-auditor` (final consistency check before writing the completion report)

## Workflow Agent Map

Load only the relevant agent definition from `.agent-harness/agents/`:

- Spec creation or approval recording → `create-spec.md`
- Spec review (optional, mostly `full`) → `review-spec.md`
- Spec update (including mode switch `lite ↔ full`) → `update-spec.md`
- Research → `research-spec.md`
- Implementation (`lite` direct execution or `full` orchestration) → `implement-spec.md`
- Task coding (`full` mode) → `code-task.md`
- Task QA (`full` mode) → `review-task.md`
- Spec audit (`full` mode) → `audit-spec.md`

For each workflow, load the matching definition, `.agent-harness/state/state-machine.md`, and the skills assigned in `.agent-harness/skills/skill-assignment.md`.

On explicit approval of a draft spec (e.g., `harness spec approve <spec-id>` or clear approval in chat), use `create-spec.md` rules to record the approval and change the spec status to `Approved`; never approve implicitly.

## Role Boundaries & Delegation

- In **`lite` mode**, `implement-spec.md` is authorized to plan, code, test, and record verification directly without spawning separate roles.
- In **`full` mode**, each workflow runs under one active role, and `implement-spec.md` coordinates only — it must spawn independent subagents for `spec-researcher`, `task-coder`, `qa-reviewer`, and `spec-auditor`.
- When spawning a subagent, pass the subagent its role definition path, required skill paths, state machine path, relevant spec/task context, and exact expected output artifact path.
- Never self-approve a `full` spec or task. If spawning is unavailable in the active runtime during a `full` workflow, stop and report a handoff containing:
  - active role
  - required role & agent file
  - input artifact & expected output artifact
  - next user command needed
