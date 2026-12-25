# Plan 001 — Core Foundation, D&D 5e Dice/Rules Engine & Playable Combat Prototype

- **Spec:** `tooling/agent-harness/specs/spec-001-core-foundation-and-dice-combat.md`
- **Mode:** `full`
- **Environment:** Windows, Python 3.14.4, `pygame-ce 2.5.8`, `pytest`

## Architecture Overview

Strict separation between pure Python simulation/data and `pygame-ce` presentation:
- `src/dnd2d/core/` — Pure Python D&D 5e dice, ability/skill rules, domain models, and distance-free turn-based combat engine (zero `pygame` imports).
- `src/dnd2d/data_loader/` — JSON registry loader and cross-reference validator using stdlib `json` and `pathlib.Path` (zero `pygame` imports).
- `data/` — External JSON registries (`races.json`, `classes.json`, `actions.json`, `enemies.json`, `encounters.json`), each visual entity carrying a `sprite_id`.
- `src/dnd2d/ui/` — Thin `pygame-ce` presentation layer: `assets.py` (image loader/cache with geometric placeholder fallback by `sprite_id`), `combat_scene.py`, and `app.py`.
- `src/dnd2d/main.py` — Application entry point (`python -m dnd2d`).

## Task Sequence

1. **`task-001-bootstrap-and-dice-rules`** (`tooling/agent-harness/tasks/task-001-bootstrap-and-dice-rules.md`)
   - Project bootstrap (`pyproject.toml`, `.gitignore`, package layout) + pure Python `dice.py`, `rules.py`, and `models.py` with `pytest` TDD.
2. **`task-002-data-loader-and-combat-engine`** (`tooling/agent-harness/tasks/task-002-data-loader-and-combat-engine.md`)
   - Starter JSON data files (`races`, `classes`, `actions`, `enemies` including Giant Rat, `encounters`), `loader.py` with schema/cross-reference validation, and `combat.py` (initiative, turns, attack/damage/heal/defend, crits, enemy AI, combat log) with `pytest` TDD.
3. **`task-003-pygame-combat-arena`** (`tooling/agent-harness/tasks/task-003-pygame-combat-arena.md`)
   - `assets.py` (geometric placeholder provider ready for real sprites), `combat_scene.py`, `app.py`, `main.py`, and headless smoke test (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) + manual Playtest Checklist.

## Spawn Log

| Task / Step | Role | Agent File | Input Artifact | Expected Output Artifact | Status |
|---|---|---|---|---|---|
| task-001 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-001-bootstrap-and-dice-rules.md` | Source/tests + task update | Complete (53 passed) |
| task-001 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-001-bootstrap-and-dice-rules.md` | `tooling/agent-harness/qa/qa-task-001-bootstrap-and-dice-rules.md` | Pass |
| task-002 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-002-data-loader-and-combat-engine.md` | Source/data/tests + task update | Complete (80 passed) |
| task-002 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-002-data-loader-and-combat-engine.md` | `tooling/agent-harness/qa/qa-task-002-data-loader-and-combat-engine.md` | Pass |
| task-003 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-003-pygame-combat-arena.md` | Source/smoke test + task update | Complete (85 passed) |
| task-003 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-003-pygame-combat-arena.md` | `tooling/agent-harness/qa/qa-task-003-pygame-combat-arena.md` | Pass |
| spec-001 Audit | spec-auditor | `.agent-harness/agents/audit-spec.md` | Spec, plan, tasks, QA reports | `tooling/agent-harness/audits/audit-spec-001-core-foundation-and-dice-combat.md` | Pass |
