# Task 020 — Deployment, Participants, AI, and Outcomes

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pure logic — `pytest` TDD

Spec criteria: 1-4, 6-10, 22-25. Depends on: 019.

## Scope
- New `core/battle.py`: build a battle from a map encounter; place companions on the closest free reachable tiles; helpers join if their flag is set; cowards flee toward a map exit, leave, and return after victory; other NPCs stay put.
- Computer control for enemies and allies (criterion 25), returning steps the presentation can animate.
- Outcome: downed heroes and fighting allies to 1 HP, civilians not revived die permanently (recorded for the story) unless immortal, immortals get up; map occupants restored; practice-map teleport and return in `core/world.py`.
- Recruit choice in the tavern dialogue (`data/events.json`), on the node after the first choice.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### 2026-12-30 — task-coder

**Delivered**
- `src/fenrigaard/core/battle.py` (new): `start_map_battle`, `computer_turn` (yields `ComputerStep`: `move`, `action`, `dash`, `leave`), `is_computer_controlled`, `finish_map_battle`, `MapBattle`, `BattleAftermath`, `death_flag`.
- `core/world.py`: `teleport` / `return_from_teleport` (fresh side map each time); fallen NPCs stay gone across journeys.
- `core/exploration.py`: `lift_npc`, `put_npc`, public `free_tile_near`, `fallen_npcs`.
- `core/turns.py`: `reachable` takes an optional `budget` for planning beyond the turn.
- `data_loader/map_loader.py`: rejects a fight whose surrender enemy is not in the encounter (QA 017 finding 1).
- `data/events.json`: `tavern_prepared` now offers `recruit_merchant` (CHA 12, sets `merchant_recruited`) or `set_out`.
- `tests/test_battle.py` (new); `tests/test_encounter_data.py` and `tests/test_dialogue_overlay.py` updated.

**Automated (pytest)**
- Red: `tests/test_battle.py` failed at collection (no `fenrigaard.core.battle`) before the implementation.
- Green: `python -m pytest -q`, 509 passed.
- No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke** (`SDL_VIDEODRIVER=dummy`): `GameApp().run(max_frames=5)` exited cleanly.

**User playtest needed**
Map fights are not wired into the running game until tasks 021-022. Only the tavern dialogue changes now:
1. `python -m fenrigaard`, create a hero, talk to Innkeeper Martha.
2. Pick any first choice except leaving immediately; confirm "Ask the merchant..." and "Set out..." appear.
3. Try the recruit check; confirm the success and failure texts read well and the event closes.

**Rule choices (for QA)**
- Every listed bystander (helper or coward) counts as a civilian, so the recruited merchant can die. "Fighting allies" raised to 1 HP (criterion 22) is read as the companions; no defender exists yet. Only map NPCs can be immortal.
- A death is recorded as the story flag `died_<participant id>`; that bystander joins no later fight, and a dead NPC leaves its map.
- "Too far away" is decided by data: only listed participants react.
- Computer creatures do not revive anyone, and enemies do not Dash. "Closest" target is by tile distance when attacking and by walking cost when approaching.

**Notes for tasks 021-022**
- `computer_turn` must be exhausted; it mutates the battle as it is consumed and ends the turn after the last step.
- Call `finish_map_battle` once, before resuming the event. It already calls `apply_combat_results`, so the app must not call it again (nor `WorldScene.after_combat` as it is today).
- While a fight runs, grid occupants are combatant ids and exploration must not step or interact. `MapBattle.npc_ids` maps combatants to map NPCs (for sprites).
- Drill: `world.teleport("practice")`, fight `training_drill` with `world.current` / `world.current_map`, then `world.return_from_teleport()`.

