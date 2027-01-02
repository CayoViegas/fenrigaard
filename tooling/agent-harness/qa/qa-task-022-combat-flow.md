# QA Review — Task 022: Game Flow and Old Screen Removal

- **Task:** `tooling/agent-harness/tasks/task-022-combat-flow.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md` (criteria 1, 4, 10, 22-24, 28)
- **Reviewer:** qa-reviewer
- **Date:** 2026-12-30
- **Verdict:** **Pass**

## Criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 1 Story fights on the current map | Met | Crossroads and gate fights start on their own map with the companions deployed; the fight-start frame was rendered and inspected. |
| 4 Drill on the practice map and back | Met | Teleport and return to the same tile, repeatable; drill defeat leads to Game Over. |
| 10 Recruit the merchant | Met | Recruited through the tavern dialogue with input events; he appears at the crossroads. See finding 1. |
| 22 After victory | Met | After every finished fight the grid held only the leader and the living NPCs, and the view matched the state. |
| 23 Four heroes down | Met | Game Over reached from forest and gate fights and from the drill; the new campaign had no story flags and started in the tavern. |
| 24 Surrender and story branches | Met | Surrender node follows the crossroads fight; the gate victory node and journey summary follow. |
| 28 Tests and boundaries | Met | `python -m pytest -q`: 518 passed. `core/` and `data_loader/` mention `pygame` only in docstrings. |

## Scope and architecture

- `ui/combat_scene.py` is removed. No reference to `roll_encounter`, `get_valid_targets`, `choose_enemy_action`, the old `perform_action` of `core.combat`, `EncounterPool`, or the random pool fields remains in `src`, `tests`, `data`, or `README.md`. The `perform_action` in `core.turns` is the new one.
- `finish_map_battle` runs once, before Game Over, the drill return, or the event continuation.
- The README combat section matches the input handling.

## Headless playthrough (`SDL_VIDEODRIVER=dummy`)

Independent scripts outside the repository drove the game with input events across 40 seeds, without forcing hit points or outcomes: tavern (with and without recruiting), crossroads, back to the tavern, drill, forest again, shrine, cavern gate, journey restart, and New Hero from the pause menu during a fight. Some seeds paused during walks and dice (nothing advanced while paused) and some added random keys and clicks.

Early runs stalled or stopped on some seeds. Each case was traced to the script (clicking a target that was off screen, or a pan key left held), and the seeds completed once the script was corrected. No exception or soft lock in the game was found.

## Findings

No blocking findings.

1. **Minor — a dead merchant can still be recruited on a later journey** (`data/events.json`, choice `recruit_merchant`). The choice has no `forbidden_flags` for `died_merchant`. If the merchant dies and the journey restarts, the tavern still describes him by the fire and offers to recruit him, and after a success he does not appear (`start_map_battle` correctly leaves the dead out). Found by reading the data and code, not played. A fix is data only; note that the current locked-choice text would show the raw flag name. `merchant_recruited` also carries over to later journeys, like other story flags.

## Observations for the playtest

- Long-range targets (range 24) can be off screen or behind the turn order bar or action panel at the start of a turn; the player has to pan with WASD to click them.
- The crossroads fight starts with the goblins adjacent to the party, so ranged heroes there begin with the -1 penalty.
- A surrendered goblin is drawn back at its original post during the surrender dialogue, even if it yielded elsewhere.

## Verification status

- **Automated (`pytest`):** passed.
- **Headless smoke:** passed; two frames inspected (fight start, surrender dialogue).
- **User playtest needed:** the consolidated checklist in the task file. Visuals, pacing, and feel were not verified in a live window.

## Re-review: rework for criterion 8 (2026-12-30)

- **Reviewer:** qa-reviewer
- **Scope:** finding 1 only (`data/events.json`, `ui/menus.py`, `core/battle.py::is_death_flag`, `tests/test_dialogue_overlay.py`)
- **Verdict:** **Pass** (finding 1 resolved)

| Check | Result |
| --- | --- |
| Dead merchant cannot be recruited | `recruit_merchant` forbids `died_merchant`. It is the only choice that sets `merchant_recruited`. The overlay lists only available choices, so the raw flag name is not shown, and `set_out` remains available. |
| Journey summary | `intel_lines` leaves `died_<id>` flags out. No other UI code displays story flags. |
| Data-driven and boundaries | The gate is data only. The prefix test sits next to `death_flag` in `core/`. No `pygame` import in `core/` or `data_loader/`. |
| Automated | `python -m pytest -q`: 521 passed. The new tests cover both the alive and dead cases and the summary filter. |
| Headless smoke | `GameApp().run(max_frames=5)` with dummy drivers exited cleanly. |

Non-blocking, for the playtest: the tavern narrative and the first "Question the trembling merchant" choice still refer to the merchant after he has died.

**User playtest needed:** the consolidated checklist and the rework item in the task file. No live window was checked.
