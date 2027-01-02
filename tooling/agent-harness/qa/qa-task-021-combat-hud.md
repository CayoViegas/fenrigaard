# QA — Task 021 Combat Presentation and Input

- **Task:** `tooling/agent-harness/tasks/task-021-combat-hud.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md` (criteria 20, 26, 27)
- **Date:** 2026-12-30
- **Verdict:** **Pass**

## Criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 20 — resolution rules and animated d20 kept | Pass | Resolution moved to `resolve_action` with zero-default positional modifiers; `perform_action` behaves as before. Rolls, auto-hits, heals, and defends go through `DiceShowcase`; effects appear at impact; `target_ac` includes cover. |
| 26 — mouse, highlights, path and cost, action bar, targets, number keys, `Space` | Pass | Code review, event-driven smoke tests, and a rendered frame showing reach, path, cost, provoking step, target brackets, and action bar. |
| 27 — turn order, HP, movement, log with rejection reasons | Pass | Same frame; rejection reasons come from `turns.target_error`, `action_error`, `revive_error` and are logged and shown in the tooltip. |

## Checks Run Independently

- `python -m pytest -q`: 523 passed.
- No `pygame` import in `core/` or `data_loader/`.
- Headless random-input run: 60 fights (20 with a coward bystander), mouse and key events. All ended (all in defeat, as expected from random play), no exception, and the drawn HP, presence, and tile matched the simulation whenever the HUD was idle. Victory is exercised only by the task's own whole-fight tests.
- `provoking_steps` shares `_strike_against` with the real opportunity attacks and changes no state.
- `draw_battle` and the `_draw_sorted` extraction leave exploration drawing order unchanged.
- No content hardcoded by id in the HUD; action bar and reach labels come from data.
- The Playtest Checklist states correctly that the HUD is reachable only after task 022.

## Findings (non-blocking)

1. `combat_hud.py` `_beat_done`/`update`: there is one idle frame between consecutive walk beats, where the actor is not moving, so the walk animation may show the standing frame once per tile. Check in playtest.
2. `_draw_log` re-wraps the whole log every frame; the cost grows with the length of the fight.
3. `_blocked_reason` repeats the Dash and Disengage "action already used" rule and message from `core/turns.py`.
4. Preview, tooltip, and target brackets have no direct test assertions (presentation; covered by smoke runs and playtest).

## Pending User Verification

The task's Playtest Checklist, after task 022 wires the HUD into the game.
