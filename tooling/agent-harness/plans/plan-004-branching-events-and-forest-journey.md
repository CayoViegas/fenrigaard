# Plan 004 — Data-Driven Branching Events Engine, In-Combat Surrender & Tavern-to-Cavern Journey

- **Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Mode:** `full`
- **Environment:** Windows, Python 3.14.4, `pygame-ce 2.5.8`, `pytest 9.2.0`

## Architecture Overview

Strict separation between pure Python simulation/data and `pygame-ce` presentation:
- `data/events.json` & `data/encounters.json` — Event Builder-ready 4-stage journey (`tavern_rumors` → `forest_crossroads` → `wayside_shrine` → `cavern_gate`) with Fallout: New Vegas / BG3-style multi-path resolutions and `surrender_enemy_id: "goblin"` on `goblin_ambush`.
- `src/dnd2d/core/` — Pure Python `models.py` (event dataclasses + surrender fields), `party.py` (`story_flags: set[str]`), `combat.py` (last-standing enemy surrender at `1 HP` + `enemy_surrender` event + Victory), and `events.py` (`get_available_choices`, `get_check_mode`, `resolve_choice`, `JourneyState`). Zero `pygame` imports.
- `src/dnd2d/data_loader/loader.py` — Validates `events.json` and `surrender_enemy_id` cross-references. Zero `pygame` imports.
- `src/dnd2d/ui/` — New `scene_art.py` (`SceneArtProvider` with disk PNG lookup + animated procedural backdrops), extended `dice_showcase.py` (`start_skill_check` + `SURRENDERED!`), new `event_scene.py`, and updated `tavern_scene.py`, `combat_scene.py`, `app.py`.

## Task Sequence

1. **`task-006-events-engine-and-surrender-core`** (`tooling/agent-harness/tasks/task-006-events-engine-and-surrender-core.md`)
   - Event dataclasses, `story_flags`, last-standing surrender in `combat.py`, 4-stage `data/events.json` + `surrender_enemy_id` in `data/encounters.json`, loader validation, `events.py`, and `pytest` TDD unit tests.
2. **`task-007-scene-art-event-ui-and-journey-flow`** (`tooling/agent-harness/tasks/task-007-scene-art-event-ui-and-journey-flow.md`)
   - `scene_art.py`, `dice_showcase.py` skill-check/surrender updates, `event_scene.py`, `tavern_scene.py`, `combat_scene.py`, `app.py` Event ↔ Combat surrender routing, and headless smoke tests (`SDL_VIDEODRIVER=dummy`) + Playtest Checklist.

## Spawn Log

| Task / Step | Role | Agent File | Input Artifact | Expected Output Artifact | Status |
|---|---|---|---|---|---|
| task-006 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-006-events-engine-and-surrender-core.md` | Source/data/tests + task update | Complete (122 passed) |
| task-006 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-006-events-engine-and-surrender-core.md` | `tooling/agent-harness/qa/qa-task-006-events-engine-and-surrender-core.md` | Pass |
| task-007 | task-coder | `.agent-harness/agents/code-task.md` | `tooling/agent-harness/tasks/task-007-scene-art-event-ui-and-journey-flow.md` | Source/smoke tests + task update | Complete (125 passed) |
| task-007 QA | qa-reviewer | `.agent-harness/agents/review-task.md` | `tooling/agent-harness/tasks/task-007-scene-art-event-ui-and-journey-flow.md` | `tooling/agent-harness/qa/qa-task-007-scene-art-event-ui-and-journey-flow.md` | Pass |
| spec-004 Audit | spec-auditor | `.agent-harness/agents/audit-spec.md` | Spec, plan, tasks, QA reports | `tooling/agent-harness/audits/audit-spec-004-branching-events-and-forest-journey.md` | Pass |
