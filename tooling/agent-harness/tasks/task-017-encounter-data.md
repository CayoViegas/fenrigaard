# Task 017 — Encounter, Action, and Participant Data

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pure logic and data — `pytest` TDD

Spec criteria: 1-4, 7-10, 15, 28. Depends on: none.

## Scope
- `data/actions.json`: `range` (tiles) and `cost` (`action`|`bonus`); models and loader. Melee 1, fire_bolt and magic_missile 24, sacred_flame 12, cure_wounds 1; second_wind is `bonus`. Enemy actions too.
- Maps declare `encounters`: id (matching a combat id used by events) -> enemies, each `{enemy_id, npc}` or `{enemy_id, position}`, and participants with behavior `helper` (with required story flag) or `coward`. NPC `immortal` flag. Validate everything with clear errors, including event combat ids that have no encounter on the map that starts the event.
- Crossroads (3 enemies, at least one goblin for the surrender rule), cavern gate (3), and a new practice map with a drill encounter (2). The merchant helper (stats in data) in the crossroads encounter.
- Additive only: keep the random encounter fields and the current combat working until task-022.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### Implementation (task-coder, 2026-12-30)

**What was added**
- `Action.range` / `Action.cost` (`ActionCost`), both required in `data/actions.json`. Self-targeted actions use range 0, others at least 1. `second_wind` is the only `bonus` action.
- `core/maps.py`: `Behavior`, `EnemyPlacement`, `ParticipantDef`, `EncounterDef`, `MapData.encounters`, `NpcDef.immortal`.
- `data/allies.json` -> `GameData.allies` (same schema as enemies); holds the merchant.
- `load_maps(data_dir, events, game_data)` validates encounter, enemy, creature, and NPC ids, tiles (walkable, no overlap with NPCs, spawn, exits, or other members), duplicates, `required_flag`, and that every event combat id has an encounter on the map that starts the event.
- Encounters: `goblin_ambush` (forest; merchant helper needs flag `merchant_recruited`), `raider_warband` (cavern gate), `training_drill` (new `data/maps/practice.json`).

**Notes for later tasks**
- Nothing sets `merchant_recruited` yet (task-020 adds the dialogue choice).
- A participant is a map NPC (`npc`) or a fight-only creature on a tile (`position`); `ParticipantDef.id` is the NPC id or else the creature id.
- Fixed-tile members are not map occupants before the fight, so the leader may be standing on such a tile when it starts.
- No NPC is marked `immortal` in the shipped data.
- `training_drill` also has random-group fields in `encounters.json`, so the current training skirmish can pick it until task-022.

**Verification**
- Automated (`pytest`): the new tests in `tests/test_encounter_data.py` were written before the implementation; `python -m pytest` -> 445 passed (includes the concurrent task-018 work in the same tree).
- No `pygame` import in `core/` or `data_loader/` (searched).
- Headless Smoke (`SDL_VIDEODRIVER=dummy`): `GameApp().run(max_frames=5)` loaded all data and maps and exited cleanly.
- User Playtest Needed: none for this task (no visible change).
