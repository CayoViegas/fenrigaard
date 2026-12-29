# Agent Harness — Fenrigaard (`pygame-ce` RPG)

Spec-driven agent harness for **Claude Code** and **Antigravity**, built for a **2D turn-based RPG built with Python and `pygame-ce`**, focused on a functional and highly extensible prototype (data-driven story, encounters, items, and enemies).

## Daily Workflow

The `/harness-*` commands work the same in both runtimes. Runtime adapters are listed in [`AGENTS.md`](AGENTS.md#supported-runtimes).

1. **Create spec + proposed plan**
   - `/harness-spec-create <what you want>` or `harness spec create <what you want>`
   - Creates `tooling/agent-harness/specs/spec-<id>-<slug>.md` in `Draft`, classifies it as **`lite`** or **`full`**, and includes a concise **Proposed Plan** for review.
2. **Review and refine (if needed)**
   - `/harness-spec-update <spec-id> <revisions>` (including switching `lite ↔ full`).
   - Optional (most useful for `full`): `/harness-spec-review <spec-id>` for independent review.
3. **Explicit approval**
   - `harness spec approve <spec-id>` (or explicit approval in chat).
4. **Implement**
   - `/harness-implement <spec-id>` or `harness implement <spec-id>`

---

## `lite` vs `full` Modes

| Aspect | `lite` (default for contained / iterative work) | `full` (core systems & architecture) |
|---|---|---|
| **When to use** | UI/HUD tweaks, balancing, visual polish, bugfixes, adding enemies/items/story using existing schemas (1–3 files). | Turn/combat engine, grid/pathfinding, dialogue/story engine, new data schemas, save/load, multi-module refactors. |
| **Execution** | Direct single-pass execution by `spec-implementer`. | Orchestrated via independent subagents: `task-coder` → `qa-reviewer` → `spec-auditor`. |
| **Artifacts** | Spec file only (with `## Delivery & Verification` appended). | Spec + Plan + Tasks + QA + Audit + Completion Report under `tooling/agent-harness/`. |

---

## Technical Rules (`pygame-ce-rpg`)

- **Strict pure-logic vs. Pygame separation:** combat rules, turns, grid, injectable RNG, story state, and data loaders live in pure Python (zero `pygame` imports).
- **Data-driven content:** enemies, abilities, items, encounters, and dialogues live in validated external JSON files so expanding story and enemies does not require rewriting engine code.
- **Pragmatic game testing:**
  - **Pure logic & data loaders:** strict Red-Green-Refactor TDD with `pytest`.
  - **Rendering, UI, audio, and controls (`pygame-ce`):** no brittle `Surface` mocks; verify with headless smoke checks (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) plus a manual **Playtest Checklist**.
- **Repository language & Git policy:** all repository files, code, comments, tests, harness artifacts, and Conventional Commit messages are written in **English**. Agents never run `git commit` or `git push`; instead, they provide the suggested Conventional Commit message and exact files/folders for manual commits.
