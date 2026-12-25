# Plan 003 — D&D 5e Character Creation & Tavern Party Hub

- **Spec:** `tooling/agent-harness/specs/spec-003-character-creation-and-tavern-hub.md`
- **Mode:** `full`
- **Environment:** Windows, Python 3.14.4, `pygame-ce 2.5.8`, `pytest 9.2.0`

## Architecture Overview

Strict separation between pure Python simulation/data and `pygame-ce` presentation:
- `data/` — Expanded external JSON registries: `races.json` (16 combat-relevant BG3 races/subraces with optional `hp_bonus`), `actions.json` (iconic actions for all 12 classes + existing enemies), `classes.json` (all 12 core D&D 5e classes), and new `companions.json` (12 recruitable companions, 1 per class).
- `src/dnd2d/core/` — Pure Python `models.py` (`Race.hp_bonus`, `CompanionTemplate`, `GameData.companions`), `character_creation.py` (Point Buy 27 pts default, Feeling Lucky 4d6-drop-lowest, `build_player_character`), and `party.py` (`CampaignState`, 11-companion tavern roster, recruit/dismiss, strict `4/4` `can_embark()`, `long_rest()`, `apply_combat_results()`). Zero `pygame` imports.
- `src/dnd2d/data_loader/loader.py` — Validates `hp_bonus` and `companions.json` cross-references. Zero `pygame` imports.
- `src/dnd2d/ui/` — Expanded `assets.py` (geometric emblems for all 12 classes), new `char_creation_scene.py`, new `tavern_scene.py`, updated `combat_scene.py` (external party + Return to Tavern), and updated `app.py` (scene manager).

## Task Sequence

1. **`task-004-character-creation-and-party-core`** (`tooling/agent-harness/tasks/task-004-character-creation-and-party-core.md`)
   - Expanded JSON registries (`races`, `actions`, `classes`, `companions`), loader updates, `character_creation.py`, `party.py`, and `pytest` TDD unit tests.
2. **`task-005-character-creation-and-tavern-ui`** (`tooling/agent-harness/tasks/task-005-character-creation-and-tavern-ui.md`)
   - 12-class geometric sprites in `assets.py`, `char_creation_scene.py`, `tavern_scene.py`, `combat_scene.py` integration, `app.py` scene manager, and end-to-end headless smoke tests (`SDL_VIDEODRIVER=dummy`) + Playtest Checklist.

## Spawn Log

| Task / Step | Role | Agent File | Input Artifact | Expected Output Artifact | Status |
|---|---|---|---|---|---|
| task-004 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-004-character-creation-and-party-core.md` | Source/data/tests + task update | Complete (104 passed) |
| task-004 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-004-character-creation-and-party-core.md` | `tooling/agent-harness/qa/qa-task-004-character-creation-and-party-core.md` | Pass |
| task-005 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-005-character-creation-and-tavern-ui.md` | Source/smoke tests + task update | Complete (105 passed) |
| task-005 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-005-character-creation-and-tavern-ui.md` | `tooling/agent-harness/qa/qa-task-005-character-creation-and-tavern-ui.md` | Pass |
| spec-003 Audit | spec-auditor | `.agent-harness/agents/audit-spec.md` | Spec, plan, tasks, QA reports | `tooling/agent-harness/audits/audit-spec-003-character-creation-and-tavern-hub.md` | Pass |
