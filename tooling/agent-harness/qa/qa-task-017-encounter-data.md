# QA — Task 017: Encounter, Action, and Participant Data

- **Task:** `tooling/agent-harness/tasks/task-017-encounter-data.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Verdict:** `Pass`
- **Date:** 2026-12-30

## Scope Reviewed

`data/actions.json`, `data/encounters.json`, `data/allies.json`, `data/maps/{forest,cavern_entrance,practice}.json`, `core/models.py`, `core/maps.py`, `data_loader/loader.py`, `data_loader/map_loader.py`, `ui/app.py`, `tests/test_encounter_data.py`, and the related test updates. `core/sight.py`, `core/pathfinding.py`, and their tests belong to task-018 and were not reviewed here.

## Acceptance Criteria

| Item | Result |
| --- | --- |
| Actions declare `range` and `cost` (enemy actions included); listed values match; only `second_wind` is `bonus` | Met (both fields are required by the loader) |
| Maps declare encounters, placements, and participants (`helper` with flag, `coward`); NPC `immortal` flag | Met |
| Validation with clear errors, including event combat ids without an encounter on the starting map (all outcome branches covered) | Met |
| Crossroads (3, with goblins), cavern gate (3), practice map with drill (2), merchant helper with data stats | Met |
| Additive only; current combat still works | Met (random group fields kept) |
| `pytest` passes; no `pygame` in `core/` or `data_loader/`; English content | Met |

Spec criteria 1, 4, 7-9 and 15 are only covered at the data level here; their behavior belongs to later tasks.

## Verification (run independently)

- `python -m pytest`: 445 passed (includes task-018 tests); `tests/test_encounter_data.py`: 33 passed.
- Search for `pygame` imports in `core/` and `data_loader/`: none.
- Headless smoke (`SDL_VIDEODRIVER=dummy`, `GameApp().run(max_frames=5)`): loads and exits cleanly.
- No playtest needed: no visible change. The test-first order reported by the coder cannot be verified from the tree.

## Findings (non-blocking)

1. **Surrender enemy not cross-checked.** Nothing verifies that a fight's `surrender_enemy_id` (`encounters.json`) is in the map encounter's enemy list, so a data edit could silently disable the surrender branch. The shipped data is correct and tested. Consider adding the check in task-020 or task-022.
2. **Training skirmish pool changed.** `core/combat.py` picks a random group from all of `encounters.json` when no pool id is given, so the current training skirmish can now draw `training_drill`. Harmless and temporary (task-022), as the coder noted.
3. **For task-020:** fixed-tile members are not occupants before the fight, so the leader or a companion may stand on such a tile at fight start. The loader also does not compare fixed tiles with NPC patrol waypoints (no shipped encounter map has patrols). Nothing sets `merchant_recruited` yet.
4. No shipped NPC is `immortal` and no shipped participant is a `coward`; the spec assumptions allow this, and parsing is covered by tests.

## Required Fixes

None.
