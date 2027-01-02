# Task 019 — Turn Engine

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pure logic — `pytest` TDD

Spec criteria: 5, 11-22. Depends on: 017, 018.

## Scope
- Turn state on the grid in `core/combat.py` (or a new module beside it): movement budget 6 split around actions, one action, one bonus action, Dash, Disengage, opportunity attacks (one per creature per round), range/sight/cover/elevation/-1 rules, downed state, revive (bonus action, adjacent, 1 HP), healing, defeat when the four heroes are down, surrender rule.
- The current distance-free API keeps working until task-022.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### 2026-12-30 — task-coder

**Delivered**
- `src/fenrigaard/core/turns.py` (new): `Battle`, `Unit`, `start_battle`, `move`, `reachable`, `perform_action`, `dash`, `disengage`, `revive`, `end_turn`, `remove_creature`, and the queries `action_error`, `target_error`, `revive_error`, `valid_targets`.
- `src/fenrigaard/core/combat.py`: rolling and applying an action is now `resolve_action`, shared with the new engine; `_update_outcome` is now `update_outcome`. The distance-free API behaves as before.
- `src/fenrigaard/core/models.py`: optional `CombatEvent.position` (tile being left when a move provokes).
- `tests/test_turns.py` (new).

**Automated (pytest)**
- Red: `python -m pytest tests/test_turns.py -q` failed at collection (no `fenrigaard.core.turns`).
- Green: `python -m pytest -q`, 475 passed.
- No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke** (`SDL_VIDEODRIVER=dummy`): `GameApp().run(max_frames=5)` exited cleanly. Nothing in the running game uses the new engine yet.

**User playtest needed:** none for this task.

**Rule choices (for QA and tasks 020-021)**
- Criterion 14 is read literally: any step out of a tile adjacent to a hostile provokes, even if the mover stays adjacent. This is stricter than "leaving the reach".
- Reactions reset when the round number advances.
- "Adjacent" for opportunity attacks and the -1 penalty means `melee_reaches`. Actions with range 1 (touch heals included) use it; longer ones use range and line of sight.
- Elevation applies to every rolled attack; half cover and the -1 only to rolled attacks with range above 1.
- A downed friend can be passed through by either side but not ended on. A creature struck down while passing through a friend ends on the last free tile.
- The turn never ends by itself, except when the active creature is downed or removed.

**Notes for task-020**
- `start_battle` places every unit, so map NPC occupants that take part must be taken off the grid first. Other occupants block movement.
- A coward is `Unit(fights=False)`: it may move, Dash, and Disengage, but not act or react. `targetable=False` also protects it from enemies. Enemies can otherwise attack it.
- `remove_creature` is for a creature that fled; it is listed in `Battle.gone`.
- `target_error` and `valid_targets` accept `origin` to evaluate a tile before moving there.
