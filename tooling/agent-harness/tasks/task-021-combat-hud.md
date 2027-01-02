# Task 021 — Combat Presentation and Input

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pygame presentation — headless smoke + Playtest Checklist

Spec criteria: 20, 26, 27. Depends on: 020.

## Scope
- New `ui/combat_hud.py` over the map view: highlighted reachable tiles, path preview with cost, action bar (number keys), valid targets and the reason a target is invalid, end turn (`Space`), turn order, HP, remaining movement, log, animated d20, paced computer turns, tween of movement. Revive as a bonus action.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### 2026-12-30 — task-coder

**Delivered**
- `src/fenrigaard/ui/combat_hud.py` (new): `CombatHud`, combat drawn over the map view (reachable tiles, path preview with cost and provoking steps, target markers, rejection reasons, action bar, turn order, HP, movement and action budget, log, animated d20, popups, paced computer turns, step tween, result banner).
- `src/fenrigaard/ui/exploration_scene.py`: `draw_battle` draws the same map art with a fight's characters; `_Actor` renamed to `Actor`. Exploration behavior is unchanged.
- `src/fenrigaard/core/turns.py`: `provoking_steps` preview, sharing its reaction rule with the opportunity attacks.
- `src/fenrigaard/core/models.py`, `core/combat.py`: `CombatEvent.target_ac`, so the die shows the armor class with cover included.
- `tests/test_combat_hud.py` (new), `tests/test_turns.py`.

**Automated (pytest)**
- Red: `tests/test_turns.py` failed at collection (no `provoking_steps`) before the core change.
- Green: `python -m pytest -q`, 523 passed.
- No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke** (`SDL_VIDEODRIVER=dummy`)
- `tests/test_combat_hud.py` drives the HUD with mouse and keyboard events: move, rejected target, Dash, cancel, self action, revive, opportunity attack, fleeing coward, and whole fights to the result.
- `GameApp().run(max_frames=5)` exited cleanly.
- Frames of the crossroads (with and without the merchant), cavern gate, and drill were rendered to PNG outside the repository and inspected.

**User playtest needed**
The HUD is not reachable from the running game until task 022, so this checklist applies after it. Launch with `python -m fenrigaard`.
1. Start the crossroads, cavern gate, and drill fights: the companions appear beside the leader and blue tiles show the reach.
2. Hover tiles: the path and "Move N of M" follow the mouse; provoking steps show a red "!".
3. Click an enemy with the first attack preselected: the d20 rolls, HP changes only after it settles, Continue closes it.
4. Click an ally with an attack selected: the reason appears beside the cursor and in the log.
5. Press `1`-`9` for actions (self actions need a second press), `Space` to end the turn, right-click to cancel, `WASD`/arrows to look around.
6. Watch enemy turns: pace, walk animation, camera following, die on the side away from the target.
7. Let a hero fall, then revive it from an adjacent ally (bonus action).
8. Win and lose a fight: the result banner appears and Continue leaves it.

**Notes for task 022**
- Build it with `CombatHud(view, map_battle, map_data, data, on_finished=..., rng=..., screen_size=...)` right after `start_map_battle`, and call its `handle_event`, `update`, and `render` instead of the view's. Do not call the view's `update` or `handle_event` during the fight.
- `on_finished(outcome)` fires once; then call `finish_map_battle` before resuming the event, and `view.resync()`.
- Escape: pass it to the HUD while `wants_escape` is true; otherwise it is free for the pause menu.
- `WorldScene` was not touched; the old combat screen is still in use.

**Choices to judge in playtest**
- A turn starts with the first attack selected.
- Dash and Disengage happen on one press; self actions need a second one.
- Map NPC fighters keep their map sprite, so a fixed enemy of the same kind can look different from an NPC one (placeholder art).

