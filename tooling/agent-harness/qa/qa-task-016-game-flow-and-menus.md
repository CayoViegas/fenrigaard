# QA Review — Task 016: Game Flow, Party Sheet, Pause Menu, Game Over

- **Task:** `tooling/agent-harness/tasks/task-016-game-flow-and-menus.md`
- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md` (criteria 9, 14-21)
- **Verdict:** **Pass** (after re-review; the first review failed on finding 1, now fixed)

## Finding 1 (resolved, from the first review): a movement key can stay held after a message dialogue

`ExplorationScene` calls `stop()` when a step queues a request, but the request is only dispatched when the step ends (about 0.17 s later). A movement key pressed in that window is added to `_held`; its `KEYUP` is then consumed by the dialogue overlay, so the key is never released. `WorldScene._on_request` does not stop the view again, and messages (unlike events) never call `resync()`.

Reproduced headlessly through `GameApp`:

1. In the tavern, stand on `(9, 10)` and click the locked door `(9, 11)`.
2. While the leader is still stepping, press `W`.
3. The locked message opens. Release `W`, then close the message with `Space`.
4. With no key down, the leader walks from `(9, 11)` to `(9, 1)`; `_held` still contains `W`.

This breaks spec criterion 9 (leaving a dialogue returns the leader to the same tile) and the task's claim that held keys stop on every request. The same path applies to the forest's locked exit.

**Fix requested:** drop movement input when the request is dispatched (for example `self.view.stop()` at the start of `WorldScene._on_request`) and add a regression test that presses a key mid-step onto a locked exit. Applying that one call at runtime in the reproduction kept the leader on `(9, 11)` with no held keys.

## Verified

- `python -m pytest -q`: 342 passed at the first review. No `pygame` import in `core/` or `data_loader/`.
- No remaining reference to the removed scenes, `JourneyState`, recruit/dismiss, or the test map outside the test fixture.
- Headless driving of `GameApp` with synthetic input:
  - Two consecutive journeys on foot, including backtracking through every exit, both reaching the summary and returning to the tavern spawn with NPCs restored.
  - Twelve crossroads fights played to the end with real rolls: return to the same tile, surrender or victory node as appropriate, all members at 1 HP or more. All twelve were wins.
  - Defeat (decided by the script) from an event fight: Game Over ignores `Escape`, `Space`, `R`, `C`; the new run has fresh flags and world.
  - HP stays at its pre-roll value while the die spins (six seeds, shrine check); map portraits hidden; `Escape`/`C` ignored; mouse Continue works.
  - `Escape` during events, combat, and combat result does nothing; closes sheet, pause, and summary; on creation it quits, as before.
  - Pause menu by keyboard (New Hero) and party sheet rendering at 1280x720, legible.
- README matches the new flow. No conflict found with the game design document.

## Test coverage compared with `HEAD`

Removed tests mostly covered removed features; surviving behavior is covered by `test_game_flow.py`, `test_dialogue_overlay.py`, and the remaining smoke tests. The two gaps found in the first review (Escape quitting from character creation, mouse path through the dice) now have tests.

## Re-review (2026-12-30)

- `WorldScene._on_request` now stops the view before handling any request.
- `python -m pytest -q`: 345 passed. No `pygame` import in `core/` or `data_loader/`.
- The new locked-exit regression test fails when the added stop is disabled at runtime.
- No stuck key or drift in any of these headless runs, with keys released or still down when the overlay closes: locked door with each of W/A/S/D pressed mid-step; keyboard walk with a second key; pause menu and party sheet opened while walking; a movement key right after talking; training combat; a trigger event followed by combat.
- Journey, Game Over, combat-return, and dice checks from the first review were repeated with the same results.

## Notes (not blocking)

- The long rest is applied as soon as the innkeeper is talked to, with no way to decline. It is harmless and documented in the task.
- There is no pause or quit from a campaign fight other than closing the window.
- Manual playtest (visual readability, movement feel) remains with the user; the task's checklist is honest about this.
